"""Conector del Congreso de los Diputados.

QUÉ PUBLICA Y CÓMO
------------------
El Congreso no tiene API. Publica ficheros estáticos en CSV, JSON y XML bajo
/webpublica/opendata/, y los enlaza desde páginas HTML. El problema es que el
nombre de cada fichero lleva un sello de tiempo que cambia cada vez que se
regeneran:

    /webpublica/opendata/diputados/DiputadosActivos__20261130050005.json

No hay URL estable, así que hay que leer la página HTML y descubrir el enlace
del día. Es frágil por diseño: si cambian el formato de esas páginas, el
conector deja de encontrar los ficheros. Por eso falla de forma ruidosa.

SOBRE EL ACCESO AUTOMATIZADO
----------------------------
Comprobado el 30/11/2026: el robots.txt del Congreso NO restringe
/es/opendata/ ni /webpublica/opendata/. Sus únicas reglas Disallow apuntan a
PDFs concretos de oposiciones y boletines, y no define Crawl-delay. La página
de datos abiertos tampoco impone condiciones de frecuencia. Los datos se
publican expresamente para ser reutilizados.

Aun así, este conector comprueba robots.txt en cada ejecución antes de
descargar nada, y respeta lo que diga. Si algún día el Congreso decide
restringir estas rutas, el conector se detendrá solo.

Su CDN rechaza las peticiones que llegan desde centros de datos, incluidas
las de un navegador real. Eso NO es una prohibición del Congreso, sino un
filtro por dirección de origen. No se intenta esquivar: desde una conexión
doméstica normal el acceso funciona con normalidad.

CONDICIONES DE REUTILIZACIÓN
----------------------------
Su aviso legal exige citar la fuente Y la fecha de última actualización, no
alterar el contenido y no desnaturalizar su sentido. Por eso la ficha de cada
dato muestra siempre ambas cosas.
"""
from __future__ import annotations

import json
import re
import urllib.robotparser
from datetime import date, datetime
from typing import Any
from urllib.parse import urljoin

import psycopg

from .. import db
from .base import Conector, ErrorFuente

BASE = "https://www.congreso.es"

# Páginas que listan los ficheros de cada materia.
SECCIONES = {
    "diputados": f"{BASE}/es/opendata/diputados",
    "iniciativas": f"{BASE}/es/opendata/iniciativas",
    "intervenciones": f"{BASE}/es/opendata/intervenciones",
}

# Enlace a un fichero de datos: ruta, nombre, sello de 14 dígitos y extensión.
PATRON_FICHERO = re.compile(
    r'href="(/webpublica/opendata/(\w+)/([\w.-]+?)__(\d{14})\.(json|csv|xml))"',
    re.IGNORECASE,
)


def _fecha_es(texto: str | None) -> date | None:
    """Convierte 'DD/MM/AAAA' en fecha. El Congreso usa siempre ese formato."""
    if not texto or not isinstance(texto, str):
        return None
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def _partir_nombre(completo: str) -> tuple[str, str]:
    """'Apellidos, Nombre' -> ('Nombre', 'Apellidos')."""
    if "," in completo:
        apellidos, _, nombre = completo.partition(",")
        return nombre.strip(), apellidos.strip()
    return completo.strip(), ""


class ConectorCongreso(Conector):
    codigo = "congreso"
    nombre = "Congreso de los Diputados"
    organismo = "Congreso de los Diputados"
    url_base = BASE
    licencia = "Reutilización permitida con condiciones (sin licencia estándar)"
    condiciones_reutilizacion = (
        "No alterar el contenido. No desnaturalizar su sentido. Citar la fuente. "
        "Mencionar la fecha de la última actualización. Uso diligente."
    )
    url_condiciones = f"{BASE}/cem/aviso-legal"

    def __init__(self) -> None:
        super().__init__()
        self._robots: urllib.robotparser.RobotFileParser | None = None

    # -- Respeto de robots.txt ---------------------------------------------

    def _cargar_robots(self) -> None:
        """Lee robots.txt. Si no se puede, se avisa y se continúa.

        Un 403 en robots.txt viene del filtro por dirección de origen del CDN,
        no de una decisión del Congreso. Y si el CDN bloquea, la descarga de
        los ficheros fallará igualmente, así que no se gana nada parando aquí.
        """
        lector = urllib.robotparser.RobotFileParser()
        lector.set_url(f"{BASE}/robots.txt")
        try:
            r = self.pedir(f"{BASE}/robots.txt")
            lector.parse(r.text.splitlines())
            self._robots = lector
        except ErrorFuente as e:
            self.avisos.append(
                f"No se pudo leer robots.txt ({e}). Se continúa porque sus "
                f"reglas, comprobadas el 30/11/2026, no restringen las rutas "
                f"de datos abiertos; si la descarga está bloqueada, fallará "
                f"igualmente a continuación."
            )
            self._robots = None

    def _permitido(self, url: str) -> bool:
        if self._robots is None:
            return True
        return self._robots.can_fetch(self.sesion.headers["User-Agent"], url)

    # -- Descubrimiento de ficheros ----------------------------------------

    def descubrir_ficheros(self, html: str, formato: str = "json") -> dict[str, str]:
        """Extrae del HTML los enlaces a ficheros de datos.

        Devuelve {nombre_del_conjunto: url_completa}. Si un conjunto aparece
        varias veces, se queda con el sello de tiempo más alto, que es el más
        reciente.
        """
        encontrados: dict[str, tuple[str, str]] = {}
        for ruta, _materia, nombre, sello, ext in PATRON_FICHERO.findall(html):
            if ext.lower() != formato.lower():
                continue
            anterior = encontrados.get(nombre)
            if anterior is None or sello > anterior[0]:
                encontrados[nombre] = (sello, urljoin(BASE, ruta))
        return {nombre: url for nombre, (_, url) in encontrados.items()}

    # -- Normalización de diputados ----------------------------------------

    def guardar_diputados(self, con: psycopg.Connection, fuente_id: int,
                          registros: list[dict], cuenta: dict) -> None:
        """Vuelca los diputados en las tablas de personas, grupos y cargos.

        AVISO sobre identificación: el Congreso no da un identificador propio
        de cada diputado, solo el nombre. Se usa el nombre como identificador,
        lo que fallaría con dos personas homónimas en la misma legislatura.
        Es una limitación conocida de la fuente, no un descuido.
        """
        for registro in registros:
            completo = (registro.get("NOMBRE") or "").strip()
            if not completo:
                cuenta["errores"] += 1
                self.avisos.append("Un registro de diputado llegó sin NOMBRE.")
                continue

            nombre, apellidos = _partir_nombre(completo)

            persona = db.uno(con, """
                SELECT id FROM persona
                 WHERE fuente_id=%s AND identificador_origen=%s
            """, (fuente_id, completo))

            metadatos = {
                "circunscripcion": registro.get("CIRCUNSCRIPCION"),
                "formacion_electoral": registro.get("FORMACIONELECTORAL"),
                # La biografía es la que publica el propio Congreso sobre el
                # ejercicio del cargo. No se añade ningún dato personal que no
                # venga de la fuente oficial (ver riesgo R5, protección de datos).
                "biografia": registro.get("BIOGRAFIA"),
            }

            if persona is None:
                persona = db.uno(con, """
                    INSERT INTO persona (fuente_id, identificador_origen, nombre,
                                         apellidos, nombre_completo, metadatos)
                    VALUES (%s,%s,%s,%s,%s,%s) RETURNING id
                """, (fuente_id, completo, nombre, apellidos, completo,
                      json.dumps(metadatos, ensure_ascii=False)))
                cuenta["nuevos"] += 1
            else:
                db.ejecutar(con, """
                    UPDATE persona SET nombre=%s, apellidos=%s, metadatos=%s
                     WHERE id=%s
                """, (nombre, apellidos, json.dumps(metadatos, ensure_ascii=False),
                      persona["id"]))
                cuenta["sin_cambios"] += 1

            persona_id = persona["id"]

            # Grupo parlamentario
            grupo_nombre = (registro.get("GRUPOPARLAMENTARIO") or "").strip()
            grupo_id = None
            if grupo_nombre:
                grupo = db.uno(con, """
                    SELECT id FROM grupo_parlamentario
                     WHERE camara='congreso' AND legislatura_id IS NULL AND nombre=%s
                """, (grupo_nombre,))
                if grupo is None:
                    grupo = db.uno(con, """
                        INSERT INTO grupo_parlamentario (camara, nombre)
                        VALUES ('congreso', %s) RETURNING id
                    """, (grupo_nombre,))
                grupo_id = grupo["id"]

            # Cargo de diputado. Se evita duplicar si ya consta el mismo alta.
            alta = _fecha_es(registro.get("FECHAALTA"))
            ya = db.uno(con, """
                SELECT id FROM cargo
                 WHERE persona_id=%s AND camara='congreso'
                   AND denominacion='Diputado/a'
                   AND fecha_alta IS NOT DISTINCT FROM %s
            """, (persona_id, alta))
            if ya is None:
                db.ejecutar(con, """
                    INSERT INTO cargo (persona_id, grupo_id, camara, denominacion,
                                       circunscripcion, fecha_alta)
                    VALUES (%s,%s,'congreso','Diputado/a',%s,%s)
                """, (persona_id, grupo_id, registro.get("CIRCUNSCRIPCION"), alta))

        con.commit()

    # -- Punto de entrada ---------------------------------------------------

    def recopilar(self, con: psycopg.Connection, fuente_id: int,
                  ejecucion_id: int, *, secciones: list[str] | None = None,
                  **_: Any) -> dict:
        cuenta = {"examinados": 0, "nuevos": 0, "modificados": 0,
                  "sin_cambios": 0, "errores": 0}

        self._cargar_robots()
        elegidas = secciones or ["diputados", "iniciativas"]

        for seccion in elegidas:
            url_pagina = SECCIONES.get(seccion)
            if not url_pagina:
                self.avisos.append(f"Sección desconocida: {seccion}")
                cuenta["errores"] += 1
                continue

            if not self._permitido(url_pagina):
                self.avisos.append(
                    f"robots.txt no permite {url_pagina}. No se descarga.")
                cuenta["errores"] += 1
                continue

            try:
                html = self.pedir(url_pagina).text
            except ErrorFuente as e:
                cuenta["errores"] += 1
                self.avisos.append(f"{seccion}: {e}")
                continue

            ficheros = self.descubrir_ficheros(html, "json")
            if not ficheros:
                # Fallo ruidoso: la página respondió pero no encontramos
                # enlaces. O han cambiado el formato, o nos han servido una
                # página de error con código 200.
                cuenta["errores"] += 1
                self.avisos.append(
                    f"{seccion}: la página cargó pero no contiene ningún "
                    f"enlace a ficheros de datos. Puede que hayan cambiado "
                    f"el formato de la página.")
                continue

            for nombre, url in sorted(ficheros.items()):
                if not self._permitido(url):
                    self.avisos.append(f"robots.txt no permite {url}.")
                    continue

                cuenta["examinados"] += 1
                try:
                    respuesta = self.pedir(url)
                    registros = respuesta.json()
                except (ErrorFuente, ValueError) as e:
                    cuenta["errores"] += 1
                    self.avisos.append(f"{nombre}: {e}")
                    continue

                sello = re.search(r"__(\d{14})\.", url)
                fecha_fichero = None
                if sello:
                    try:
                        fecha_fichero = datetime.strptime(sello.group(1),
                                                          "%Y%m%d%H%M%S")
                    except ValueError:
                        pass

                resultado = self.guardar_documento(
                    con, fuente_id=fuente_id, ejecucion_id=ejecucion_id,
                    identificador=f"CONGRESO-{seccion}-{nombre}",
                    tipo=f"datos_{seccion}",
                    titulo=f"{nombre} ({seccion}) — Congreso de los Diputados",
                    url_original=url, contenido=respuesta.content,
                    fecha_publicacion=(fecha_fichero.date() if fecha_fichero
                                       else date.today()),
                    fecha_actualizacion_origen=fecha_fichero,
                    metadatos={"seccion": seccion, "conjunto": nombre,
                               "n_registros": len(registros)
                               if isinstance(registros, list) else None},
                )
                clave = "nuevos" if resultado == "nuevo" else resultado
                cuenta[clave] = cuenta.get(clave, 0) + 1

                # Los diputados en activo, además, se normalizan a tablas.
                if seccion == "diputados" and nombre == "DiputadosActivos" \
                        and isinstance(registros, list):
                    self.guardar_diputados(con, fuente_id, registros, cuenta)

        return cuenta
