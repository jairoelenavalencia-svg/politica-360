"""Diagnóstico de fuentes oficiales.

Para qué sirve: varias fuentes (Congreso, Senado) filtran las peticiones según
desde dónde lleguen. Lo que está bloqueado desde un servidor en la nube puede
funcionar perfectamente desde una conexión doméstica.

Este módulo comprueba, una por una, si cada fuente responde DESDE ESTA
MÁQUINA, y qué dice su robots.txt. Así, en lugar de suponer, se puede saber.

Ejecútalo en tu ordenador:

    python -m politica360.cli diagnostico

Es solo lectura: no descarga datos ni toca la base de datos. Hace una
petición por fuente, con pausa entre ellas.
"""
from __future__ import annotations

import urllib.robotparser
from dataclasses import dataclass

import requests

from . import config


@dataclass
class Fuente:
    codigo: str
    nombre: str
    url_prueba: str
    url_robots: str | None
    ruta_datos: str | None  # ruta concreta cuyo permiso queremos comprobar
    notas: str = ""
    # Algunas APIs exigen cabeceras concretas: la del BOE devuelve 400 si no
    # se le pide explícitamente JSON.
    cabeceras: dict[str, str] | None = None


FUENTES = [
    Fuente("boe", "Boletín Oficial del Estado",
           "https://www.boe.es/datosabiertos/api/boe/sumario/20261127",
           "https://www.boe.es/robots.txt", "/datosabiertos/",
           "API pública, sin clave.",
           cabeceras={"Accept": "application/json"}),
    Fuente("ine", "Instituto Nacional de Estadística",
           "https://servicios.ine.es/wstempus/js/ES/OPERACIONES_DISPONIBLES",
           None, None,
           "API pública, sin clave."),
    Fuente("congreso", "Congreso de los Diputados",
           "https://www.congreso.es/es/opendata/diputados",
           "https://www.congreso.es/robots.txt", "/webpublica/opendata/",
           "Filtra por dirección de origen. Su robots.txt NO restringe "
           "los datos abiertos (comprobado el 30/11/2026)."),
    Fuente("senado", "Senado",
           # La página .../datosabiertos/index.html devuelve error 500 en su
           # propio servidor. La buena es la del catálogo, comprobada el
           # 30/11/2026 desde una conexión doméstica.
           "https://www.senado.es/web/relacionesciudadanos/datosabiertos/"
           "catalogodatos/index.html",
           "https://www.senado.es/robots.txt", "/web/relacionesciudadanos/",
           "Su robots.txt permite /web/relacionesciudadanos/ (comprobado el "
           "30/11/2026). Publica contratos en XML y datos de senadores en CSV."),
    Fuente("datos_gob", "datos.gob.es (catálogo del Estado)",
           "https://datos.gob.es/apidata/catalog/dataset?_pageSize=1",
           "https://datos.gob.es/robots.txt", "/apidata/",
           "Catálogo oficial. Puede republicar datos de otros organismos."),
    Fuente("contratacion", "Plataforma de Contratación del Sector Público",
           "https://contrataciondelestado.es/wps/portal/dataOpen",
           None, None,
           "Pendiente de localizar la vía de descarga correcta."),
]


@dataclass
class Resultado:
    fuente: Fuente
    alcanzable: bool
    codigo_http: int | None
    detalle: str
    robots_legible: bool | None = None
    robots_permite: bool | None = None


def _comprobar_robots(fuente: Fuente, agente: str) -> tuple[bool | None, bool | None]:
    """Devuelve (se_pudo_leer, permite_la_ruta)."""
    if not fuente.url_robots or not fuente.ruta_datos:
        return None, None
    try:
        r = requests.get(fuente.url_robots, timeout=20,
                         headers={"User-Agent": agente})
        if r.status_code != 200:
            return False, None
        lector = urllib.robotparser.RobotFileParser()
        lector.parse(r.text.splitlines())
        base = fuente.url_prueba.split("/", 3)[:3]
        url = "/".join(base) + fuente.ruta_datos
        return True, lector.can_fetch(agente, url)
    except requests.RequestException:
        return False, None


def comprobar(fuente: Fuente, agente: str | None = None) -> Resultado:
    agente = agente or config.USER_AGENT
    cabeceras = {"User-Agent": agente, **(fuente.cabeceras or {})}
    try:
        r = requests.get(fuente.url_prueba, timeout=30, headers=cabeceras)
    except requests.RequestException as e:
        return Resultado(fuente, False, None, f"No se pudo conectar: {e}")

    legible, permite = _comprobar_robots(fuente, agente)

    if r.status_code == 200:
        detalle = f"Responde correctamente ({len(r.content)} bytes)."
        return Resultado(fuente, True, 200, detalle, legible, permite)

    if r.status_code == 403:
        detalle = ("Acceso denegado (403). Suele deberse a un filtro por "
                   "dirección de origen: desde una conexión doméstica puede "
                   "funcionar.")
    elif r.status_code == 404:
        detalle = "No existe (404). La dirección puede haber cambiado."
    else:
        detalle = f"Respondió con el código {r.status_code}."

    return Resultado(fuente, False, r.status_code, detalle, legible, permite)


def comprobar_todas(agente: str | None = None) -> list[Resultado]:
    return [comprobar(f, agente) for f in FUENTES]


def informe(resultados: list[Resultado]) -> int:
    """Imprime el diagnóstico de forma legible. Devuelve cuántas responden."""
    print("\n  POLÍTICA 360 — diagnóstico de fuentes oficiales")
    print(f"  {'=' * 62}")
    print("  Comprobando desde esta máquina y esta conexión.\n")

    accesibles = 0
    for r in resultados:
        marca = "OK  " if r.alcanzable else "FALLA"
        print(f"  [{marca}] {r.fuente.nombre}")
        print(f"      {r.detalle}")
        if r.robots_legible is False:
            print("      robots.txt: no se ha podido leer.")
        elif r.robots_permite is True:
            print(f"      robots.txt: permite {r.fuente.ruta_datos}")
        elif r.robots_permite is False:
            print(f"      robots.txt: NO permite {r.fuente.ruta_datos}"
                  f" — no se debe descargar.")
        if r.fuente.notas:
            print(f"      Nota: {r.fuente.notas}")
        print()
        if r.alcanzable:
            accesibles += 1

    print(f"  {'=' * 62}")
    print(f"  Accesibles desde aquí: {accesibles} de {len(resultados)}\n")

    if any(r.codigo_http == 403 for r in resultados):
        print("  Las fuentes con 403 filtran por dirección de origen. Si estás")
        print("  ejecutando esto en tu ordenador y aun así fallan, la vía")
        print("  correcta es escribir al organismo pidiendo acceso para")
        print("  reutilización. No se deben esquivar sus controles.\n")
    return accesibles
