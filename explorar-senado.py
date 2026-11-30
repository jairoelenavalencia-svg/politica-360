#!/usr/bin/env python3
"""Averigua cómo sirve el Senado sus datos de votaciones e iniciativas.

De dónde sale esto
------------------
Las ejecuciones anteriores desde una conexión doméstica dejaron esto claro:

  · Su robots.txt permite /web/relacionesciudadanos/, /legis15/, /opendata/
    y /contratos/.
  · La sección de enmiendas y vetos SÍ enlaza ficheros, con este patrón:
    /legis15/expedientes/621/enmiendas/global_enmiendas_vetos_15_621000001.xml
  · Las secciones de votaciones, iniciativas y mociones devuelven páginas
    enormes (hasta 3,7 MB) pero sin un solo enlace a ficheros. Los datos
    están dentro, servidos de otra manera.

Este programa busca cómo. Rastrea en el HTML completo —no solo en los
enlaces— cualquier rastro de rutas de datos: llamadas de JavaScript,
atributos "data-", formularios y direcciones sueltas entre comillas.

Cómo se usa
-----------
    python explorar-senado.py

Solo necesita Python y `requests`. Es de solo lectura y descarga cuatro
páginas, con pausa entre ellas.
"""
from __future__ import annotations

import re
import sys
import time
import urllib.robotparser
from collections import Counter

try:
    import requests
except ImportError:
    print("\n  Falta la librería 'requests'. Instálala con:\n")
    print("      python -m pip install requests\n")
    raise SystemExit(1)

BASE = "https://www.senado.es"
AGENTE = ("Politica360/0.1 (plataforma ciudadana de informacion politica; "
          "+https://github.com/jairoelenavalencia-svg/politica-360)")
PAUSA = 1.5

CATALOGO = "/web/relacionesciudadanos/datosabiertos/catalogodatos"

# Las páginas que tienen los datos escondidos.
PAGINAS = [
    ("Votaciones", f"{CATALOGO}/votaciones/index.html"),
    ("Iniciativas", f"{CATALOGO}/iniciativas/index.html"),
    ("Mociones", f"{CATALOGO}/mociones/index.html"),
    ("Enmiendas y vetos (referencia: esta SÍ funciona)",
     f"{CATALOGO}/enmiendasvetos/index.html"),
]

# Cualquier cadena entrecomillada que parezca una ruta de datos del Senado.
PATRON_RUTAS = re.compile(
    r'["\'(]((?:https?://www\.senado\.es)?/(?:legis\d+|opendata|datosabiertos|'
    r'contratos|web/wcm)[^"\'()\s<>]{4,160})', re.IGNORECASE)

# Ficheros de datos aparezcan donde aparezcan, no solo en href.
PATRON_FICHEROS = re.compile(
    r'((?:https?://[^"\'\s<>]+|/[^"\'\s<>]+)\.(?:xml|json|csv|zip))',
    re.IGNORECASE)

# Llamadas típicas de carga dinámica.
PATRON_AJAX = re.compile(
    r'(?:url|action|src|data-url|href)\s*[:=]\s*["\']([^"\']{6,160})["\']',
    re.IGNORECASE)


def pedir(ruta: str):
    url = ruta if ruta.startswith("http") else BASE + ruta
    time.sleep(PAUSA)
    try:
        return requests.get(url, timeout=60, headers={"User-Agent": AGENTE})
    except requests.RequestException as e:
        return f"no se pudo conectar ({type(e).__name__})"


def titulo(texto: str) -> None:
    print(f"\n{texto}")
    print("-" * 68)


def familia(ruta: str) -> str:
    """Agrupa rutas parecidas: .../621000001.xml y .../621000002.xml juntas."""
    sin_numeros = re.sub(r"\d+", "N", ruta)
    return sin_numeros[:96]


def analizar(nombre: str, ruta: str, robots) -> None:
    titulo(f"Página: {nombre}")
    if robots is not None and not robots.can_fetch(AGENTE, BASE + ruta):
        print("  robots.txt no permite esta página. Saltada.")
        return

    r = pedir(ruta)
    if isinstance(r, str):
        print(f"  {r}")
        return
    if r.status_code != 200:
        print(f"  código {r.status_code}")
        return

    texto = r.text
    print(f"  {len(r.content)} bytes descargados")

    ficheros = sorted(set(PATRON_FICHEROS.findall(texto)))
    if ficheros:
        print(f"\n  FICHEROS DE DATOS ({len(ficheros)}), agrupados por patrón:")
        for patron, veces in Counter(familia(f) for f in ficheros).most_common(10):
            print(f"      {veces:4d} x  {patron}")
        print("\n      Ejemplos reales:")
        for f in ficheros[:3]:
            print(f"        {f[:100]}")
    else:
        print("\n  No hay ficheros de datos en el HTML.")

    rutas = sorted(set(m for m in PATRON_RUTAS.findall(texto)))
    if rutas:
        print(f"\n  RUTAS DEL SENADO ({len(rutas)}), agrupadas:")
        for patron, veces in Counter(familia(x) for x in rutas).most_common(12):
            print(f"      {veces:4d} x  {patron}")

    ajax = sorted(set(a for a in PATRON_AJAX.findall(texto)
                      if not a.startswith(("#", "javascript:", "mailto:"))
                      and not a.endswith((".css", ".png", ".jpg", ".gif",
                                          ".svg", ".ico", ".woff", ".woff2"))))
    interesantes = [a for a in ajax
                    if re.search(r"legis|opendata|dato|xml|json|busqueda|"
                                 r"consulta|ficha|expediente", a, re.IGNORECASE)]
    if interesantes:
        print(f"\n  POSIBLES LLAMADAS DE CARGA ({len(interesantes)}):")
        for a in interesantes[:12]:
            print(f"      {a[:100]}")


def main() -> int:
    print("\n" + "=" * 68)
    print("  POLÍTICA 360 — cómo sirve el Senado sus datos")
    print("=" * 68)
    print("  Solo lectura. Cuatro páginas, con pausa. Tarda ~1 minuto.")

    titulo("robots.txt")
    r = pedir("/robots.txt")
    robots = None
    if isinstance(r, str) or r.status_code != 200:
        estado = r if isinstance(r, str) else f"código {r.status_code}"
        print(f"  No se ha podido leer ({estado}). No se descargará nada.")
        return 1
    robots = urllib.robotparser.RobotFileParser()
    robots.parse(r.text.splitlines())
    print(f"  Leído ({len(r.text)} caracteres). "
          f"/legis15/ {'permitido' if robots.can_fetch(AGENTE, BASE + '/legis15/') else 'PROHIBIDO'}")

    for nombre, ruta in PAGINAS:
        analizar(nombre, ruta, robots)

    print("\n" + "=" * 68)
    print("  Copia todo este resultado y pégalo en la conversación.")
    print("=" * 68 + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
