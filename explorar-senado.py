#!/usr/bin/env python3
"""Recorre el catálogo de datos abiertos del Senado y lo inventaría.

De dónde sale esto
------------------
Una ejecución anterior desde una conexión doméstica reveló que el Senado
publica mucho más de lo que parecía: además de contratos, tiene subsecciones
de votaciones, iniciativas, mociones, interpelaciones y enmiendas. Este
programa entra en cada una y anota qué ficheros ofrece.

También lee su página de condiciones de reutilización, que es lo que falta
para poder usar sus datos con la conciencia tranquila.

Comprobado: su robots.txt permite /web/relacionesciudadanos/, /web/ y
/legis15/.

Cómo se usa
-----------
    python explorar-senado.py

Solo necesita Python y `requests`. Es de solo lectura, con pausa entre
peticiones. Tarda alrededor de un minuto.
"""
from __future__ import annotations

import html
import re
import sys
import time
import urllib.robotparser

try:
    import requests
except ImportError:
    print("\n  Falta la librería 'requests'. Instálala con:\n")
    print("      python -m pip install requests\n")
    raise SystemExit(1)

BASE = "https://www.senado.es"
AGENTE = ("Politica360/0.1 (plataforma ciudadana de informacion politica; "
          "+https://github.com/jairoelenavalencia-svg/politica-360)")
PAUSA = 1.0

CATALOGO = "/web/relacionesciudadanos/datosabiertos/catalogodatos"

# Subsecciones halladas en el propio catálogo del Senado.
SECCIONES = [
    ("Votaciones", f"{CATALOGO}/votaciones/index.html"),
    ("Votaciones (sesiones plenarias)",
     f"{CATALOGO}/sesionesplenariascd/votacionescd/index.htm"),
    ("Sesiones plenarias", f"{CATALOGO}/sesionesplenariascd/index.html"),
    ("Iniciativas", f"{CATALOGO}/iniciativas/index.html"),
    ("Mociones", f"{CATALOGO}/mociones/index.html"),
    ("Votaciones de mociones", f"{CATALOGO}/votacionesmociones/index.html"),
    ("Interpelaciones", f"{CATALOGO}/interpelaciones/index.html"),
    ("Enmiendas y vetos", f"{CATALOGO}/enmiendasvetos/index.html"),
    ("Enmiendas, vetos y mociones",
     f"{CATALOGO}/enmiendasvetosmociones/index.html"),
    ("Información sobre datos abiertos",
     f"{CATALOGO}/informaciodatosabiertos/index.html"),
]

PAGINA_CONDICIONES = f"{CATALOGO}/reutilizacion/index.html"

# Punto de acceso suelto que apareció en el catálogo.
SUELTOS = ["/opendata/chis1.xml"]

# Captura la ruta hasta la extensión y descarta lo que venga detrás (un
# ancla "#" o una consulta "?"). En el catálogo del Senado hay enlaces como
# ".../SenadoresRedesSociales.csv#", que con un patrón más estricto se
# perdían.
PATRON_DATOS = re.compile(
    r'href="([^"]*?\.(?:xml|json|csv|zip|xlsx?))(?:[?#][^"]*)?"',
    re.IGNORECASE)


def pedir(ruta_o_url: str):
    url = ruta_o_url if ruta_o_url.startswith("http") else BASE + ruta_o_url
    time.sleep(PAUSA)
    try:
        return requests.get(url, timeout=30, headers={"User-Agent": AGENTE})
    except requests.RequestException as e:
        return f"no se pudo conectar ({type(e).__name__})"


def texto_plano(bruto: str, limite: int = 1400) -> str:
    """Quita el HTML para poder leer un texto legal."""
    sin_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", bruto,
                         flags=re.DOTALL | re.IGNORECASE)
    sin_etiquetas = re.sub(r"<[^>]+>", " ", sin_scripts)
    limpio = html.unescape(sin_etiquetas)
    return re.sub(r"\s+", " ", limpio).strip()[:limite]


def titulo(texto: str) -> None:
    print(f"\n{texto}")
    print("-" * 68)


def comprobar_robots():
    titulo("1. robots.txt del Senado")
    r = pedir("/robots.txt")
    if isinstance(r, str) or r.status_code != 200:
        estado = r if isinstance(r, str) else f"código {r.status_code}"
        print(f"  No se ha podido leer ({estado}). No se descargará nada.")
        return None
    lector = urllib.robotparser.RobotFileParser()
    lector.parse(r.text.splitlines())
    print(f"  Leído ({len(r.text)} caracteres).")
    for ruta in ("/web/relacionesciudadanos/", "/legis15/", "/opendata/",
                 "/contratos/"):
        ok = lector.can_fetch(AGENTE, BASE + ruta)
        print(f"  {ruta:30s} {'permitido' if ok else 'PROHIBIDO'}")
    return lector


def condiciones(robots) -> None:
    titulo("2. Condiciones de reutilización que declara el Senado")
    if robots is not None and not robots.can_fetch(AGENTE,
                                                   BASE + PAGINA_CONDICIONES):
        print("  robots.txt no permite esta página. No se consulta.")
        return
    r = pedir(PAGINA_CONDICIONES)
    if isinstance(r, str) or r.status_code != 200:
        estado = r if isinstance(r, str) else f"código {r.status_code}"
        print(f"  No disponible ({estado}).")
        return
    print(f"  {texto_plano(r.text)}")


def recorrer_secciones(robots) -> None:
    titulo("3. Qué publica cada sección del catálogo")
    total = 0
    for nombre, ruta in SECCIONES:
        if robots is not None and not robots.can_fetch(AGENTE, BASE + ruta):
            print(f"\n  [{nombre}] robots.txt no lo permite. Saltada.")
            continue
        r = pedir(ruta)
        if isinstance(r, str):
            print(f"\n  [{nombre}] {r}")
            continue
        if r.status_code != 200:
            print(f"\n  [{nombre}] código {r.status_code}")
            continue

        ficheros = sorted(set(PATRON_DATOS.findall(r.text)))
        total += len(ficheros)
        print(f"\n  [{nombre}] {len(ficheros)} ficheros "
              f"({len(r.content)} bytes)")
        for f in ficheros[:14]:
            print(f"      {f[:94]}")
        if len(ficheros) > 14:
            print(f"      ... y {len(ficheros) - 14} más")
        if not ficheros:
            # Puede que los enlaces los genere JavaScript. Se anota en vez de
            # dar por hecho que la sección está vacía.
            print("      (sin enlaces directos: quizá se cargan con JavaScript)")
    print(f"\n  Total de ficheros encontrados: {total}")


def puntos_sueltos(robots) -> None:
    titulo("4. Puntos de acceso sueltos")
    for ruta in SUELTOS:
        if robots is not None and not robots.can_fetch(AGENTE, BASE + ruta):
            print(f"  [{ruta}] robots.txt no lo permite. Saltado.")
            continue
        r = pedir(ruta)
        if isinstance(r, str):
            print(f"  [{ruta}] {r}")
            continue
        if r.status_code != 200:
            print(f"  [{ruta}] código {r.status_code}")
            continue
        print(f"  [{ruta}] OK — {len(r.content)} bytes, "
              f"tipo {r.headers.get('Content-Type', '?')}")
        print(f"      empieza por: {r.text[:260]!r}")


def main() -> int:
    print("\n" + "=" * 68)
    print("  POLÍTICA 360 — inventario de datos abiertos del Senado")
    print("=" * 68)
    print("  Solo lectura, con pausa entre peticiones. Tarda ~1 minuto.")

    robots = comprobar_robots()
    condiciones(robots)
    recorrer_secciones(robots)
    puntos_sueltos(robots)

    print("\n" + "=" * 68)
    print("  Copia todo este resultado y pégalo en la conversación.")
    print("=" * 68 + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
