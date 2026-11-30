"""Conector del Senado.

CÓMO PUBLICA SUS DATOS
----------------------
El Senado no tiene una API documentada, pero sí un punto de descarga que usa
su propia web y que no aparece en la parte visible de su catálogo:

    https://www.senado.es/web/ficopendataservlet?legis=15&tipoFich=6

`ficopendataservlet` = fichero + opendata + servlet. Se localizó rastreando
el HTML de su página de votaciones, donde aparece incrustado.

Parámetros:
    legis     número de legislatura (15 es la actual)
    tipoFich  qué información se pide (ver TIPOS más abajo)
    tipoEx    tipo de expediente, solo para los ficheros que lo necesitan
    numEx     número de expediente, con ceros a la izquierda

Todo lo de TIPOS está comprobado contra el servidor real el 30/11/2026 desde
una conexión doméstica. Los tipos 1, 2 y 11 existen pero devuelven 0 bytes.

CONDICIONES DE USO
------------------
Su robots.txt permite /web/ficopendataservlet, /legis15/, /opendata/ y
/contratos/. En cambio su página de condiciones de reutilización devuelve un
error 500 de su propio servidor, así que NO se han podido leer. Mientras
sigan sin poder leerse, se aplica la misma prudencia que con el Congreso:
citar fuente y fecha de actualización, y no alterar el contenido.

ACCESO
------
Su web rechaza las peticiones que llegan desde servidores en la nube. No se
intenta esquivar: desde una conexión doméstica funciona con normalidad.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import date, datetime
from typing import Any

import psycopg

from .. import db
from .base import Conector, ErrorFuente

BASE = "https://www.senado.es"
SERVLET = f"{BASE}/web/ficopendataservlet"
LEGISLATURA_ACTUAL = 15

# Qué entrega cada tipo de fichero. La etiqueta raíz sirve para comprobar que
# nos han dado lo que pedíamos y no otra cosa.
TIPOS: dict[int, dict] = {
    3: {"clave": "ficha_expediente", "raiz": "fichaExpediente",
        "nombre": "Ficha de expediente", "necesita_expediente": True},
    4: {"clave": "grupos_partidos", "raiz": "GruposYpartidos",
        "nombre": "Grupos parlamentarios y partidos"},
    5: {"clave": "organigrama", "raiz": "Organigrama",
        "nombre": "Organigrama del Senado"},
    6: {"clave": "legislatura", "raiz": "legislatura",
        "nombre": "Legislatura y senadores"},
    10: {"clave": "senadores_historico", "raiz": "senadores1977",
         "nombre": "Senadores desde 1977"},
    12: {"clave": "votaciones_iniciativa", "raiz": "iniciativaVotaciones",
         "nombre": "Votaciones de una iniciativa", "necesita_expediente": True},
    13: {"clave": "sesion_plenaria", "raiz": "sesionPlenaria",
         "nombre": "Sesión plenaria", "necesita_expediente": True},
    14: {"clave": "sesiones_plenarias", "raiz": "listaSesionesPlenarias",
         "nombre": "Lista de sesiones plenarias"},
    20: {"clave": "hemiciclo", "raiz": "hemiciclo",
         "nombre": "Distribución de escaños"},
}

# Los que se pueden pedir sin indicar expediente: son el grueso del conector.
TIPOS_GLOBALES = [4, 5, 6, 14, 20, 10]


def _texto(nodo: ET.Element | None) -> str | None:
    """Texto de un nodo, ya venga suelto o dentro de CDATA."""
    if nodo is None or nodo.text is None:
        return None
    limpio = nodo.text.strip()
    return limpio or None


def _a_diccionario(nodo: ET.Element) -> dict:
    """Convierte un nodo XML en diccionario, sin perder nada.

    Se hace así, de forma genérica, porque no conocemos de antemano todos los
    campos que trae cada registro del Senado. Mejor recogerlos todos y
    quedarnos luego con los que entendamos, que decidir hoy una lista fija y
    tirar en silencio lo que no esté en ella.
    """
    salida: dict[str, Any] = dict(nodo.attrib)
    # Hace falta recordar qué etiquetas se han repetido: sin esto, un valor
    # que de por sí ya es una lista se confundiría con una etiqueta repetida,
    # y los dos <senador> de un fichero acababan mezclados en una sola lista
    # con los campos sueltos de ambos.
    repetidas: set[str] = set()

    for hijo in nodo:
        valor = _a_diccionario(hijo) if len(hijo) else _texto(hijo)

        if hijo.tag not in salida:
            salida[hijo.tag] = valor
            continue

        if hijo.tag not in repetidas:
            salida[hijo.tag] = [salida[hijo.tag]]
            repetidas.add(hijo.tag)
        salida[hijo.tag].append(valor)

    return salida


def _fecha_informe(texto: str | None) -> datetime | None:
    """Convierte la marca del hemiciclo: '30/11/26 10:26:37,092058000 +01:00'."""
    if not texto:
        return None
    try:
        return datetime.strptime(texto.strip()[:17], "%d/%m/%y %H:%M:%S")
    except ValueError:
        return None


class ConectorSenado(Conector):
    codigo = "senado"
    nombre = "Senado"
    organismo = "Senado de España"
    url_base = BASE
    licencia = "Sin determinar"
    condiciones_reutilizacion = (
        "El Senado no ha podido facilitar sus condiciones: la página que las "
        "recoge devuelve un error de su propio servidor. Mientras tanto se "
        "cita siempre la fuente y la fecha de actualización, y no se altera "
        "el contenido."
    )
    url_condiciones = (f"{BASE}/web/relacionesciudadanos/datosabiertos/"
                       f"catalogodatos/reutilizacion/index.html")

    # -- Descarga -----------------------------------------------------------

    def descargar(self, tipo_fich: int, *, legislatura: int = LEGISLATURA_ACTUAL,
                  tipo_ex: int | None = None,
                  num_ex: str | None = None) -> tuple[bytes, ET.Element]:
        """Pide un fichero al servlet y comprueba que es el que tocaba."""
        definicion = TIPOS.get(tipo_fich)
        if definicion is None:
            raise ErrorFuente(f"Tipo de fichero desconocido: {tipo_fich}")

        parametros = {"legis": legislatura, "tipoFich": tipo_fich}
        if definicion.get("necesita_expediente"):
            if tipo_ex is None or num_ex is None:
                raise ErrorFuente(
                    f"El tipo {tipo_fich} ({definicion['nombre']}) necesita "
                    f"tipo y número de expediente.")
            parametros.update({"tipoEx": tipo_ex, "numEx": num_ex})

        respuesta = self.pedir(SERVLET, params=parametros)
        bruto = respuesta.content

        if not bruto.strip():
            raise ErrorFuente(
                f"El Senado devolvió un fichero vacío para tipoFich="
                f"{tipo_fich}. Ese tipo puede no estar disponible.")

        try:
            raiz = ET.fromstring(bruto)
        except ET.ParseError as e:
            raise ErrorFuente(
                f"La respuesta para tipoFich={tipo_fich} no es XML válido: {e}"
            ) from e

        esperada = definicion["raiz"]
        if raiz.tag != esperada:
            # Fallo ruidoso: si nos devuelven otra cosa (una página de error,
            # por ejemplo), es mejor enterarse que guardar basura.
            raise ErrorFuente(
                f"Se pidió {definicion['nombre']} (se esperaba <{esperada}>) "
                f"y llegó <{raiz.tag}>. El servlet puede haber cambiado.")

        return bruto, raiz

    # -- Normalización de senadores ----------------------------------------

    def guardar_senadores(self, con: psycopg.Connection, fuente_id: int,
                          raiz: ET.Element, cuenta: dict) -> None:
        """Vuelca los senadores de la legislatura en personas y cargos.

        Los nombres de los campos internos del Senado no están documentados,
        así que se buscan por varias etiquetas posibles y se guarda el
        registro completo en metadatos. Si no se encuentra el nombre, se
        avisa en lugar de inventarlo.
        """
        senadores = raiz.findall(".//senador")
        if not senadores:
            self.avisos.append(
                "El fichero de legislatura no contiene ningún <senador>. "
                "Puede que hayan cambiado la estructura.")
            cuenta["errores"] += 1
            return

        for nodo in senadores:
            registro = _a_diccionario(nodo)

            nombre = next((registro.get(c) for c in
                           ("nombre", "NOMBRE", "Nombre") if registro.get(c)), None)
            apellidos = next((registro.get(c) for c in
                              ("apellidos", "APELLIDOS", "Apellidos")
                              if registro.get(c)), None)

            if not (nombre or apellidos):
                cuenta["errores"] += 1
                self.avisos.append(
                    f"Un senador llegó sin nombre reconocible. "
                    f"Campos presentes: {sorted(registro)[:8]}")
                continue

            completo = " ".join(x for x in (nombre, apellidos) if x).strip()
            # El Senado tampoco da un identificador propio; se usa el nombre,
            # con la misma limitación que en el Congreso ante homónimos.
            identificador = next(
                (str(registro[c]) for c in ("codigo", "id", "idSenador")
                 if registro.get(c)), completo)

            persona = db.uno(con, """
                SELECT id FROM persona
                 WHERE fuente_id=%s AND identificador_origen=%s
            """, (fuente_id, identificador))

            metadatos = json.dumps(registro, ensure_ascii=False, default=str)

            if persona is None:
                persona = db.uno(con, """
                    INSERT INTO persona (fuente_id, identificador_origen, nombre,
                                         apellidos, nombre_completo, metadatos)
                    VALUES (%s,%s,%s,%s,%s,%s) RETURNING id
                """, (fuente_id, identificador, nombre or "", apellidos or "",
                      completo, metadatos))
                cuenta["nuevos"] += 1
            else:
                db.ejecutar(con, """
                    UPDATE persona SET nombre=%s, apellidos=%s,
                           nombre_completo=%s, metadatos=%s WHERE id=%s
                """, (nombre or "", apellidos or "", completo, metadatos,
                      persona["id"]))
                cuenta["sin_cambios"] += 1

            grupo_nombre = next(
                (registro.get(c) for c in ("grupo", "grupoParlamentario",
                                           "GRUPO", "nombreGrupo")
                 if registro.get(c)), None)
            grupo_id = None
            if isinstance(grupo_nombre, str) and grupo_nombre.strip():
                grupo = db.uno(con, """
                    SELECT id FROM grupo_parlamentario
                     WHERE camara='senado' AND legislatura_id IS NULL AND nombre=%s
                """, (grupo_nombre.strip(),))
                if grupo is None:
                    grupo = db.uno(con, """
                        INSERT INTO grupo_parlamentario (camara, nombre)
                        VALUES ('senado', %s) RETURNING id
                    """, (grupo_nombre.strip(),))
                grupo_id = grupo["id"]

            circunscripcion = next(
                (registro.get(c) for c in ("circunscripcion", "provincia",
                                           "territorio") if registro.get(c)), None)

            ya = db.uno(con, """
                SELECT id FROM cargo
                 WHERE persona_id=%s AND camara='senado'
                   AND denominacion='Senador/a'
            """, (persona["id"],))
            if ya is None:
                db.ejecutar(con, """
                    INSERT INTO cargo (persona_id, grupo_id, camara,
                                       denominacion, circunscripcion)
                    VALUES (%s,%s,'senado','Senador/a',%s)
                """, (persona["id"], grupo_id,
                      circunscripcion if isinstance(circunscripcion, str) else None))

        con.commit()

    # -- Punto de entrada ---------------------------------------------------

    def recopilar(self, con: psycopg.Connection, fuente_id: int,
                  ejecucion_id: int, *, legislatura: int = LEGISLATURA_ACTUAL,
                  tipos: list[int] | None = None, **_: Any) -> dict:
        cuenta = {"examinados": 0, "nuevos": 0, "modificados": 0,
                  "sin_cambios": 0, "errores": 0}

        elegidos = tipos or TIPOS_GLOBALES

        for tipo_fich in elegidos:
            definicion = TIPOS.get(tipo_fich)
            if definicion is None:
                self.avisos.append(f"Tipo desconocido: {tipo_fich}")
                cuenta["errores"] += 1
                continue
            if definicion.get("necesita_expediente"):
                self.avisos.append(
                    f"{definicion['nombre']} necesita un expediente concreto; "
                    f"se omite en la recopilación general.")
                continue

            cuenta["examinados"] += 1
            try:
                bruto, raiz = self.descargar(tipo_fich, legislatura=legislatura)
            except ErrorFuente as e:
                cuenta["errores"] += 1
                self.avisos.append(f"{definicion['nombre']}: {e}")
                continue

            actualizacion = _fecha_informe(raiz.get("fecha_informe"))

            resultado = self.guardar_documento(
                con, fuente_id=fuente_id, ejecucion_id=ejecucion_id,
                identificador=f"SENADO-L{legislatura}-{definicion['clave']}",
                tipo=f"datos_{definicion['clave']}",
                titulo=f"{definicion['nombre']} — Senado, legislatura "
                       f"{legislatura}",
                url_original=(f"{SERVLET}?legis={legislatura}&"
                              f"tipoFich={tipo_fich}"),
                contenido=bruto,
                fecha_publicacion=(actualizacion.date() if actualizacion
                                   else date.today()),
                fecha_actualizacion_origen=actualizacion,
                metadatos={"tipo_fich": tipo_fich, "raiz": raiz.tag,
                           "legislatura": legislatura,
                           "n_elementos": len(list(raiz))},
            )
            clave = "nuevos" if resultado == "nuevo" else resultado
            cuenta[clave] = cuenta.get(clave, 0) + 1

            if tipo_fich == 6:
                self.guardar_senadores(con, fuente_id, raiz, cuenta)

        return cuenta
