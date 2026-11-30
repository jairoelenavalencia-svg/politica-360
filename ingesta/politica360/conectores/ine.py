"""Conector del Instituto Nacional de Estadística (API Tempus3).

Fuente verificada el 30/11/2026. API pública, sin clave ni registro:

  https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{tabla}?nult={n}

Devuelve una lista de series; cada serie trae COD, Nombre, unidad y sus datos.

Por qué hay un catálogo de indicadores en vez de tragarse tablas enteras:
una sola tabla del INE puede contener centenares de series (la de la tasa de
paro tiene 420). Volcarlas todas sería ruido. El catálogo dice exactamente
qué se trae y por qué, y es auditable de un vistazo.

NOTA HONESTA sobre `FK_TipoDato`: el INE marca con este campo si un dato es
definitivo, provisional o avance. No he encontrado documentación pública que
fije la correspondencia exacta de cada número, así que se guarda el valor tal
cual en los metadatos y solo se marca como provisional cuando NO es 1. Es una
suposición prudente y está pendiente de confirmar con el INE.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import psycopg

# El INE publica sus marcas de tiempo referidas a la hora española.
ZONA_ESPANA = ZoneInfo("Europe/Madrid")

from .. import db
from .base import Conector, ErrorFuente

URL_TABLA = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{tabla}"

# Cuánto puede tardar como mucho un dato en llegar, según su periodicidad.
# Si el dato más reciente es más viejo que esto, la tabla probablemente esté
# descatalogada y hay que avisar (ver nota sobre tablas "zombi" más abajo).
# El margen semestral es amplio (400 días) a propósito: la población referida
# al 1 de enero no se publica hasta bien entrado el año, así que un dato de
# "hace 11 meses" es normal y no debe disparar una alerta. Una alerta que
# salta sin motivo acaba ignorándose, y entonces no sirve para nada.
MARGEN_DIAS = {"mensual": 75, "trimestral": 200, "semestral": 400,
               "anual": 500}

# Catálogo del MVP. Cada entrada dice qué tabla, qué serie buscar dentro y con
# qué nombre la enseñamos.
#
# ATENCIÓN — TABLAS "ZOMBI": el INE conserva tablas antiguas que siguen
# respondiendo con normalidad pero que dejaron de actualizarse hace años. Al
# construir este catálogo caímos en cuatro: la de población devolvía cifras de
# 2021 y la de paro, de 2023, sin dar error alguno. Por eso cada entrada lleva
# la fecha en que se comprobó que estaba viva, y el conector avisa si los datos
# se quedan atrás. No cambies una tabla sin comprobar su último dato real.
CATALOGO_MVP: list[dict] = [
    {
        "clave": "ipc_variacion_anual",
        "tabla": 76125,  # Índices nacionales: general y de grupos ECOICOP ver.2
        "contiene": "Nacional. Índice general. Variación anual.",
        "nombre": "IPC — variación anual (inflación)",
        "unidad": "Porcentaje",
        "periodicidad": "mensual",
        "verificada": "2026-11-30 (último dato: noviembre de 2026)",
    },
    {
        "clave": "tasa_paro",
        "tabla": 65219,  # Tasas de paro por sexo y grupo de edad (EPA)
        "contiene": "Tasa de paro de la población. Ambos sexos. Total.",
        "nombre": "Tasa de paro (EPA, nacional)",
        "unidad": "Porcentaje",
        "periodicidad": "trimestral",
        "verificada": "2026-11-30 (último dato: tercer trimestre de 2026)",
    },
    {
        "clave": "poblacion",
        "tabla": 56934,  # Población residente por fecha, sexo y edad
        "contiene": "Total Nacional. Todas las edades. Total. Población.",
        "nombre": "Población residente en España",
        "unidad": "Personas",
        "periodicidad": "semestral",
        "verificada": "2026-11-30 (último dato: enero de 2026)",
    },
    {
        # Filtro muy específico a propósito: la tabla tiene 140 series (VAB por
        # sectores, datos base, aportaciones...). Esta es la que se cita
        # habitualmente como "crecimiento del PIB".
        "clave": "pib_variacion_anual",
        "tabla": 67822,  # PIB pm Oferta (Índices de volumen encadenado)
        "contiene": ("Datos ajustados de estacionalidad y calendario. "
                     "Producto interior bruto a precios de mercado. "
                     "Variación anual."),
        "nombre": "PIB — variación anual (ajustado de estacionalidad)",
        "unidad": "Porcentaje",
        "periodicidad": "trimestral",
        "verificada": "2026-11-30 (último dato: tercer trimestre de 2026)",
    },
]


class ConectorINE(Conector):
    codigo = "ine"
    nombre = "Instituto Nacional de Estadística"
    organismo = "Instituto Nacional de Estadística"
    url_base = "https://www.ine.es"
    licencia = "Reutilización permitida citando la fuente"
    condiciones_reutilizacion = (
        "Citar al INE como fuente y la fecha de referencia de los datos. "
        "Las cifras pueden ser revisadas por el propio INE."
    )
    url_condiciones = "https://www.ine.es/ss/Satellite?c=Page&cid=1254735849170"

    # -- Utilidades ---------------------------------------------------------

    @staticmethod
    def _fecha_periodo(dato: dict) -> datetime | None:
        """Fecha de inicio del periodo al que corresponde el dato.

        El INE da la fecha en milisegundos desde 1970, pero referida a la hora
        española, no a UTC. Interpretarla como UTC desplaza el dato un mes
        entero hacia atrás (diciembre de 2025 aparecería como noviembre).

        Comprobado contra dos casos reales:
          * IPC: la marca cae en el 1 de diciembre de Madrid y el INE etiqueta
            ese dato como FK_Periodo 12 (diciembre).
          * EPA: las marcas caen en el 1 de julio y el 1 de octubre de 2023,
            con valores 11,84 y 11,76, que son los del tercer y cuarto
            trimestre de 2023 publicados por el INE.

        Por eso NO se interpreta `FK_Periodo` (cuya numeración cambia según la
        periodicidad: 1-12 para meses, 21-24 para trimestres) sino que se usa
        la fecha convertida a hora de Madrid.
        """
        ms = dato.get("Fecha")
        if not isinstance(ms, (int, float)):
            return None
        try:
            return datetime.fromtimestamp(ms / 1000, tz=timezone.utc) \
                           .astimezone(ZONA_ESPANA)
        except (OverflowError, OSError, ValueError):
            return None

    def _guardar_serie(self, con: psycopg.Connection, fuente_id: int,
                       ejecucion_id: int, entrada: dict, serie: dict,
                       cuenta: dict) -> None:
        url = URL_TABLA.format(tabla=entrada["tabla"])
        cod = serie.get("COD")
        if not cod:
            self.avisos.append(f"{entrada['clave']}: una serie llegó sin código")
            cuenta["errores"] += 1
            return

        fila = db.uno(con, """
            SELECT id FROM serie_estadistica
             WHERE fuente_id=%s AND codigo_origen=%s
        """, (fuente_id, cod))

        metadatos = {
            "clave_catalogo": entrada["clave"],
            "tabla_ine": entrada["tabla"],
            "nombre_ine": serie.get("Nombre"),
            "fk_unidad": serie.get("FK_Unidad"),
            "fk_escala": serie.get("FK_Escala"),
            "notas": serie.get("Notas"),
        }

        if fila:
            serie_id = fila["id"]
            db.ejecutar(con, """
                UPDATE serie_estadistica SET nombre=%s, metadatos=%s WHERE id=%s
            """, (entrada["nombre"], json.dumps(metadatos, default=str), serie_id))
        else:
            nueva = db.uno(con, """
                INSERT INTO serie_estadistica
                    (fuente_id, codigo_origen, nombre, unidad, periodicidad,
                     ambito, territorio, url_original, metadatos)
                VALUES (%s,%s,%s,%s,%s,'nacional','España',%s,%s) RETURNING id
            """, (fuente_id, cod, entrada["nombre"], entrada["unidad"],
                  entrada["periodicidad"], url,
                  json.dumps(metadatos, default=str)))
            serie_id = nueva["id"]

        for dato in serie.get("Data", []):
            momento = self._fecha_periodo(dato)
            if momento is None:
                cuenta["errores"] += 1
                continue
            periodo = momento.date()
            valor = dato.get("Valor")
            if valor is None:
                continue  # dato no disponible o sujeto a secreto estadístico

            tipo_dato = dato.get("FK_TipoDato")
            provisional = tipo_dato is not None and tipo_dato != 1

            cuenta["examinados"] += 1

            vigente = db.uno(con, """
                SELECT id, valor FROM valor_serie
                 WHERE serie_id=%s AND periodo=%s AND es_vigente
            """, (serie_id, periodo))

            if vigente is None:
                db.ejecutar(con, """
                    INSERT INTO valor_serie
                        (serie_id, periodo, valor, es_provisional, ejecucion_id)
                    VALUES (%s,%s,%s,%s,%s)
                """, (serie_id, periodo, valor, provisional, ejecucion_id))
                cuenta["nuevos"] += 1
            elif vigente["valor"] is None or float(vigente["valor"]) != float(valor):
                # El INE ha revisado la cifra: se conserva la anterior y se
                # añade la nueva como vigente.
                db.ejecutar(con,
                            "UPDATE valor_serie SET es_vigente=false WHERE id=%s",
                            (vigente["id"],))
                db.ejecutar(con, """
                    INSERT INTO valor_serie
                        (serie_id, periodo, valor, es_provisional, ejecucion_id)
                    VALUES (%s,%s,%s,%s,%s)
                """, (serie_id, periodo, valor, provisional, ejecucion_id))
                cuenta["modificados"] += 1
            else:
                cuenta["sin_cambios"] += 1

        con.commit()

    # -- Punto de entrada ---------------------------------------------------

    def recopilar(self, con: psycopg.Connection, fuente_id: int,
                  ejecucion_id: int, *, periodos: int = 60,
                  claves: list[str] | None = None, **_: Any) -> dict:
        """Trae los indicadores del catálogo.

        periodos  cuántos periodos recientes pedir de cada serie
        claves    limitar a ciertas claves del catálogo (para pruebas)
        """
        cuenta = {"examinados": 0, "nuevos": 0, "modificados": 0,
                  "sin_cambios": 0, "errores": 0}

        seleccion = [e for e in CATALOGO_MVP
                     if claves is None or e["clave"] in claves]
        if not seleccion:
            raise ErrorFuente(f"Ninguna clave del catálogo coincide con {claves}")

        for entrada in seleccion:
            url = URL_TABLA.format(tabla=entrada["tabla"])
            try:
                series = self.pedir_json(url, params={"nult": periodos})
            except ErrorFuente as e:
                cuenta["errores"] += 1
                self.avisos.append(f"{entrada['clave']}: {e}")
                continue

            if not isinstance(series, list):
                cuenta["errores"] += 1
                self.avisos.append(
                    f"{entrada['clave']}: se esperaba una lista de series y "
                    f"llegó {type(series).__name__}")
                continue

            texto = entrada["contiene"]
            coincidencias = [s for s in series
                             if texto.lower() in str(s.get("Nombre", "")).lower()]

            if not coincidencias:
                # Fallo ruidoso: si el INE renombra una serie, hay que
                # enterarse, no guardar silenciosamente otra cosa (riesgo R9).
                cuenta["errores"] += 1
                self.avisos.append(
                    f"{entrada['clave']}: ninguna de las {len(series)} series de "
                    f"la tabla {entrada['tabla']} contiene {texto!r}. "
                    f"Puede que el INE la haya renombrado.")
                continue

            if len(coincidencias) > 1:
                # Igual de importante: si el filtro es ambiguo acabaríamos
                # guardando decenas de series distintas bajo la MISMA etiqueta,
                # que es peor que no tener el dato. Mejor no guardar nada.
                cuenta["errores"] += 1
                self.avisos.append(
                    f"{entrada['clave']}: el filtro {texto!r} casa con "
                    f"{len(coincidencias)} series de la tabla {entrada['tabla']}, "
                    f"y debería casar con una sola. No se guarda nada para no "
                    f"etiquetar datos distintos con el mismo nombre. "
                    f"Ejemplos: {[s.get('Nombre','')[:70] for s in coincidencias[:2]]}")
                continue

            serie = coincidencias[0]
            self._comprobar_frescura(entrada, serie, cuenta)
            self._guardar_serie(con, fuente_id, ejecucion_id, entrada,
                                serie, cuenta)

        return cuenta

    def _comprobar_frescura(self, entrada: dict, serie: dict,
                            cuenta: dict) -> None:
        """Avisa si una tabla parece haber dejado de actualizarse.

        El INE mantiene en línea tablas antiguas que responden con normalidad
        pero cuyos datos llevan años congelados. Sin esta comprobación, la web
        mostraría cifras obsoletas como si fueran actuales, que es exactamente
        el tipo de error que no nos podemos permitir.
        """
        fechas = [self._fecha_periodo(d) for d in serie.get("Data", [])]
        fechas = [f for f in fechas if f is not None]
        if not fechas:
            self.avisos.append(f"{entrada['clave']}: la serie no trae datos.")
            cuenta["errores"] += 1
            return

        mas_reciente = max(fechas).date()
        margen = MARGEN_DIAS.get(entrada.get("periodicidad", ""), 500)
        atraso = (datetime.now(ZONA_ESPANA).date() - mas_reciente).days

        if atraso > margen:
            cuenta["errores"] += 1
            self.avisos.append(
                f"{entrada['clave']}: el dato más reciente es de "
                f"{mas_reciente.isoformat()}, hace {atraso} días, y para una "
                f"serie {entrada.get('periodicidad')} se esperaría algo de "
                f"menos de {margen} días. La tabla {entrada['tabla']} puede "
                f"haber dejado de actualizarse. SE GUARDA IGUALMENTE, pero no "
                f"debería presentarse como dato actual sin revisarlo.")
