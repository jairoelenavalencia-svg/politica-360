"""Conector del Boletín Oficial del Estado.

Fuente verificada el 30/11/2026. API pública, sin clave ni registro:

  * Sumario diario:  https://www.boe.es/datosabiertos/api/boe/sumario/AAAAMMDD
  * Disposición XML: https://www.boe.es/diario_boe/xml.php?id=BOE-A-AAAA-NNNNN

Cada disposición trae `fecha_actualizacion`, que es lo que permite detectar
que el BOE ha tocado un texto ya publicado.

Aviso sobre la estructura del sumario: NO es regular. Un `departamento` puede
ser lista o diccionario, puede contener `epigrafe`, `item` o `texto`, y un
`item` puede ser uno solo o varios. Por eso el recorrido es recursivo y
tolerante en vez de ir por una ruta fija.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from typing import Any, Iterator


from .. import db
from .base import Conector, ErrorFuente

URL_SUMARIO = "https://www.boe.es/datosabiertos/api/boe/sumario/{fecha}"
URL_XML = "https://www.boe.es/diario_boe/xml.php?id={id}"


def _fecha_boe(texto: str | None) -> date | None:
    """Convierte 'AAAAMMDD' en fecha. Devuelve None si no es válida."""
    if not texto or len(texto) < 8 or not texto[:8].isdigit():
        return None
    try:
        return datetime.strptime(texto[:8], "%Y%m%d").date()
    except ValueError:
        return None


def _marca_tiempo_boe(texto: str | None) -> datetime | None:
    """Convierte 'AAAAMMDDHHMMSS' (o con T/Z) en fecha y hora."""
    if not texto:
        return None
    digitos = "".join(c for c in texto if c.isdigit())
    for formato, largo in (("%Y%m%d%H%M%S", 14), ("%Y%m%d", 8)):
        if len(digitos) >= largo:
            try:
                return datetime.strptime(digitos[:largo], formato)
            except ValueError:
                continue
    return None


class ConectorBOE(Conector):
    codigo = "boe"
    nombre = "Boletín Oficial del Estado"
    organismo = "Agencia Estatal Boletín Oficial del Estado"
    url_base = "https://www.boe.es"
    licencia = "Reutilización permitida (Real Decreto 181/2008)"
    condiciones_reutilizacion = (
        "Citar la fuente y la fecha de la última actualización. No desnaturalizar "
        "el sentido de la información. El texto oficial es el publicado en el BOE."
    )
    url_condiciones = "https://www.boe.es/avisos_legales/"

    # -- Recorrido del sumario ---------------------------------------------

    def _recorrer(self, nodo: Any, contexto: dict) -> Iterator[dict]:
        """Recorre el árbol del sumario y va emitiendo las disposiciones.

        Arrastra el contexto (sección, departamento, epígrafe) para no perder
        de dónde cuelga cada disposición.
        """
        if isinstance(nodo, list):
            for hijo in nodo:
                yield from self._recorrer(hijo, contexto)
            return

        if not isinstance(nodo, dict):
            return

        ident = nodo.get("identificador")
        # Solo disposiciones (BOE-A) y anuncios (BOE-B). Se excluye BOE-S,
        # que es el índice del propio sumario y se guarda aparte.
        if isinstance(ident, str) and ident[:6] in ("BOE-A-", "BOE-B-"):
            yield {**nodo, "_contexto": dict(contexto)}
            return

        ctx = dict(contexto)
        for clave, valor in nodo.items():
            nuevo = dict(ctx)
            if clave == "seccion":
                for sec in (valor if isinstance(valor, list) else [valor]):
                    if isinstance(sec, dict):
                        yield from self._recorrer(
                            sec, {**ctx, "seccion_codigo": sec.get("codigo"),
                                  "seccion_nombre": sec.get("nombre")})
            elif clave == "departamento":
                for dep in (valor if isinstance(valor, list) else [valor]):
                    if isinstance(dep, dict):
                        yield from self._recorrer(
                            dep, {**ctx, "departamento_codigo": dep.get("codigo"),
                                  "departamento_nombre": dep.get("nombre")})
            elif clave == "epigrafe":
                for epi in (valor if isinstance(valor, list) else [valor]):
                    if isinstance(epi, dict):
                        yield from self._recorrer(
                            epi, {**ctx, "epigrafe": epi.get("nombre")})
            elif clave in ("item", "diario", "sumario", "data"):
                yield from self._recorrer(valor, nuevo)
            elif isinstance(valor, (dict, list)):
                yield from self._recorrer(valor, nuevo)

    # -- Lectura del XML de una disposición --------------------------------

    def _leer_disposicion(self, identificador: str) -> tuple[bytes, str, dict,
                                                             datetime | None]:
        """Descarga el XML oficial y extrae texto y metadatos."""
        r = self.pedir(URL_XML.format(id=identificador))
        bruto = r.content
        try:
            raiz = ET.fromstring(bruto)
        except ET.ParseError as e:
            raise ErrorFuente(
                f"El XML de {identificador} no se pudo interpretar: {e}") from e

        if raiz.find("error") is not None:
            raise ErrorFuente(f"El BOE informa de error para {identificador}.")

        actualizacion = _marca_tiempo_boe(raiz.get("fecha_actualizacion"))

        meta: dict = {}
        nodo_meta = raiz.find("metadatos")
        if nodo_meta is not None:
            for hijo in nodo_meta:
                if hijo.text and hijo.text.strip():
                    meta[hijo.tag] = hijo.text.strip()
                if hijo.get("codigo"):
                    meta[f"{hijo.tag}_codigo"] = hijo.get("codigo")

        # Materias: muy útiles para clasificar por temática sin inventar nada.
        materias = [m.text.strip() for m in raiz.findall(".//materias/materia")
                    if m.text and m.text.strip()]
        if materias:
            meta["materias"] = materias

        nodo_texto = raiz.find("texto")
        partes: list[str] = []
        if nodo_texto is not None:
            for elem in nodo_texto.iter():
                if elem.text and elem.text.strip():
                    partes.append(elem.text.strip())
                if elem.tail and elem.tail.strip():
                    partes.append(elem.tail.strip())
        texto = "\n".join(partes)

        return bruto, texto, meta, actualizacion

    # -- Punto de entrada ---------------------------------------------------

    def recopilar(self, con: Any, fuente_id: int,
                  ejecucion_id: int, *, fecha: date | None = None,
                  dias: int = 1, limite_por_dia: int | None = None,
                  con_texto: bool = True, saltar_existentes: bool = False,
                  **_: Any) -> dict:
        """Recopila el BOE de uno o varios días.

        fecha              día final (por defecto, hoy)
        dias               cuántos días hacia atrás incluir
        limite_por_dia     tope de disposiciones por día (para pruebas)
        con_texto          si False, no descarga el XML de cada disposición
        saltar_existentes  no vuelve a descargar lo que ya está guardado

        Sobre `saltar_existentes`: una recopilación larga puede cortarse a
        medias (el ordenador se suspende, se va la red). Lo descargado no se
        pierde, pero al reintentarlo se vuelve a descargar todo desde el
        principio, que es media hora tirada. Con esta opción se retoma donde
        se quedó. A cambio NO detecta que el BOE haya modificado algo que ya
        teníamos, así que es para reanudar, no para la actualización diaria.
        """
        self._saltar_existentes = saltar_existentes
        fecha_final = fecha or date.today()
        cuenta = {"examinados": 0, "nuevos": 0, "modificados": 0,
                  "sin_cambios": 0, "errores": 0}

        if dias > 1:
            self.informar(f"  Recopilando {dias} días del BOE, del "
                          f"{(fecha_final - timedelta(days=dias - 1)).isoformat()} "
                          f"al {fecha_final.isoformat()}.")
            self.informar("  Se descarga el texto completo de cada "
                          "disposición, con pausa entre peticiones.\n")

        for desplazamiento in range(dias):
            dia = fecha_final - timedelta(days=desplazamiento)
            self.informar(f"  [{desplazamiento + 1}/{dias}] {dia.isoformat()} ",
                          fin="")
            antes = cuenta["examinados"]
            self._recopilar_dia(con, fuente_id, ejecucion_id, dia, cuenta,
                                limite_por_dia, con_texto)
            nuevas = cuenta["examinados"] - antes
            self.informar(f"· {nuevas} disposiciones "
                          f"(total: {cuenta['examinados']})")
        if dias > 1:
            self.informar("")
        return cuenta

    def _recopilar_dia(self, con, fuente_id, ejecucion_id, dia: date,
                       cuenta: dict, limite: int | None,
                       con_texto: bool) -> None:
        url = URL_SUMARIO.format(fecha=dia.strftime("%Y%m%d"))
        try:
            datos = self.pedir_json(url)
        except ErrorFuente as e:
            # Domingos y festivos no hay BOE: es normal, no es un fallo.
            self.avisos.append(f"{dia.isoformat()}: sin sumario ({e})")
            return

        if str(datos.get("status", {}).get("code")) != "200":
            self.avisos.append(f"{dia.isoformat()}: el BOE devolvió "
                               f"{datos.get('status')}")
            return

        sumario = datos.get("data", {}).get("sumario", {})

        # 1) El sumario del día es en sí mismo un documento con valor.
        bruto_sumario = json.dumps(datos, ensure_ascii=False,
                                   sort_keys=True).encode("utf-8")
        self.guardar_documento(
            con, fuente_id=fuente_id, ejecucion_id=ejecucion_id,
            identificador=f"BOE-S-{dia.isoformat()}", tipo="sumario",
            titulo=f"Sumario del BOE de {dia.isoformat()}",
            url_original=url, contenido=bruto_sumario,
            fecha_publicacion=dia,
            metadatos={"n_diarios": len(sumario.get("diario", []))},
        )

        # 2) Cada disposición.
        vistos: set[str] = set()
        examinados_hoy = 0  # el límite es POR DÍA, no acumulado
        for entrada in self._recorrer(sumario, {}):
            ident = entrada.get("identificador")
            if not ident or ident in vistos:
                continue
            vistos.add(ident)
            if limite is not None and examinados_hoy >= limite:
                break
            examinados_hoy += 1
            cuenta["examinados"] += 1

            if getattr(self, "_saltar_existentes", False):
                ya_guardado = db.uno(con, """
                    SELECT 1 AS existe FROM documento d
                     JOIN documento_version v ON v.documento_id = d.id
                     WHERE d.fuente_id = %s AND d.identificador_oficial = %s
                     LIMIT 1
                """, (fuente_id, ident))
                if ya_guardado:
                    cuenta["sin_cambios"] += 1
                    continue

            ctx = entrada.get("_contexto", {})
            url_html = entrada.get("url_html") or URL_XML.format(id=ident)

            try:
                if con_texto:
                    bruto, texto, meta, actualizacion = self._leer_disposicion(ident)
                else:
                    bruto = json.dumps(entrada, ensure_ascii=False,
                                       sort_keys=True).encode("utf-8")
                    texto, meta, actualizacion = None, {}, None
            except ErrorFuente as e:
                cuenta["errores"] += 1
                self.avisos.append(f"{ident}: {e}")
                continue

            metadatos = {**ctx, **meta}
            url_pdf = entrada.get("url_pdf")
            if isinstance(url_pdf, dict):
                metadatos["url_pdf"] = url_pdf.get("texto")

            resultado = self.guardar_documento(
                con, fuente_id=fuente_id, ejecucion_id=ejecucion_id,
                identificador=ident, tipo="disposicion",
                titulo=entrada.get("titulo") or meta.get("titulo"),
                url_original=url_html, contenido=bruto, texto=texto,
                fecha_publicacion=_fecha_boe(meta.get("fecha_publicacion")) or dia,
                fecha_disposicion=_fecha_boe(meta.get("fecha_disposicion")),
                fecha_actualizacion_origen=actualizacion,
                metadatos=metadatos,
            )
            clave_cuenta = "nuevos" if resultado == "nuevo" else resultado
            cuenta[clave_cuenta] = cuenta.get(clave_cuenta, 0) + 1

            # Un punto cada diez disposiciones: señal de vida barata.
            if examinados_hoy % 10 == 0:
                self.informar(".", fin="")
