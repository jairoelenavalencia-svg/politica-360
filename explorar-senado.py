#!/usr/bin/env python3
"""Busca la puerta de entrada a los datos del Senado y del Congreso.

Por qué existe
--------------
El diagnóstico anterior reveló dos cosas desde una conexión doméstica:

  · El Senado responde con un error 500, no con un rechazo. Un 500 es un
    fallo de SU servidor, así que lo más probable es que la dirección que
    teníamos esté obsoleta. Este programa prueba varias direcciones
    alternativas hasta dar con una que funcione.

  · El robots.txt del Senado permite /web/relacionesciudadanos/, de modo que
    consultar esas páginas es legítimo.

  · El Congreso rechaza incluso las conexiones domésticas, pero datos.gob.es
    (el catálogo oficial del Estado, donde los organismos registran sus datos
    abiertos) sí responde. Si el Congreso o el Senado tienen datos
    registrados ahí, tendríamos sus direcciones sin pasar por sus webs.

Cómo se usa
-----------
    python explorar-senado.py

Solo necesita Python y `requests`. Es de solo lectura, hace pocas peticiones
y espera un segundo entre cada una para no molestar a los servidores.
"""
from __future__ import annotations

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

AGENTE = ("Politica360/0.1 (plataforma ciudadana de informacion politica; "
          "+https://github.com/jairoelenavalencia-svg/politica-360)")
PAUSA = 1.0

# Direcciones candidatas del Senado, de más concreta a más general.
CANDIDATAS_SENADO = [
    "https://www.senado.es/web/relacionesciudadanos/datosabiertos/index.html",
    "https://www.senado.es/web/relacionesciudadanos/datosabiertos/catalogodatos/index.html",
    "https://www.senado.es/web/relacionesciudadanos/datosabiertos/",
    "https://www.senado.es/web/relacionesciudadanos/index.html",
    "https://www.senado.es/web/index.html",
    "https://www.senado.es/",
]

# Consultas al catálogo oficial del Estado.
CONSULTAS_CATALOGO = [
    ("Senado", "https://datos.gob.es/apidata/catalog/dataset/title/senado"),
    ("Congreso", "https://datos.gob.es/apidata/catalog/dataset/title/congreso"),
    ("Diputados", "https://datos.gob.es/apidata/catalog/dataset/title/diputados"),
]


def pedir(url: str, cabeceras: dict | None = None) -> requests.Response | str:
    time.sleep(PAUSA)
    try:
        return requests.get(url, timeout=30,
                            headers={"User-Agent": AGENTE, **(cabeceras or {})})
    except requests.RequestException as e:
        return f"no se pudo conectar ({type(e).__name__})"


def titulo(texto: str) -> None:
    print(f"\n{texto}")
    print("-" * 64)


def robots_del_senado() -> urllib.robotparser.RobotFileParser | None:
    titulo("1. Qué permite el robots.txt del Senado")
    r = pedir("https://www.senado.es/robots.txt")
    if isinstance(r, str) or r.status_code != 200:
        estado = r if isinstance(r, str) else f"código {r.status_code}"
        print(f"  No se ha podido leer ({estado}).")
        print("  Sin saber qué permiten, no se descargará nada.")
        return None

    lector = urllib.robotparser.RobotFileParser()
    lector.parse(r.text.splitlines())
    print(f"  Leído correctamente ({len(r.text)} caracteres).")
    for ruta in ("/web/relacionesciudadanos/", "/web/", "/legis15/"):
        permitido = lector.can_fetch(AGENTE, f"https://www.senado.es{ruta}")
        print(f"  {ruta:34s} {'permitido' if permitido else 'PROHIBIDO'}")
    return lector


def buscar_pagina_viva(robots) -> None:
    titulo("2. Qué dirección del Senado responde")
    encontrada = False
    for url in CANDIDATAS_SENADO:
        if robots is not None and not robots.can_fetch(AGENTE, url):
            print(f"  [SALTADA] {url}")
            print("            robots.txt no permite esta ruta.")
            continue

        r = pedir(url)
        if isinstance(r, str):
            print(f"  [FALLA  ] {url}\n            {r}")
            continue

        if r.status_code == 200:
            print(f"  [OK     ] {url}")
            print(f"            {len(r.content)} bytes")
            # Todos los enlaces a ficheros de datos, sin recortar: este
            # listado es el inventario real de lo que publica el Senado.
            enlaces = sorted(set(re.findall(
                r'href="([^"#]*\.(?:xml|json|csv|zip|xlsx?)[^"]*)"',
                r.text, re.IGNORECASE)))
            if enlaces:
                print(f"            FICHEROS DE DATOS ({len(enlaces)}):")
                for e in enlaces:
                    print(f"              {e[:96]}")
            # Y las secciones del catálogo, para saber qué materias cubre.
            secciones = sorted(set(re.findall(
                r'href="(/web/[^"#]*(?:datosabiertos|senadores|iniciativas|'
                r'votaciones|legis)[^"#]*)"', r.text, re.IGNORECASE)))[:25]
            if secciones:
                print(f"            SECCIONES ({len(secciones)}):")
                for s in secciones:
                    print(f"              {s[:96]}")
            encontrada = True
        else:
            print(f"  [FALLA  ] {url}\n            código {r.status_code}")

    if not encontrada:
        print("\n  Ninguna dirección del Senado ha respondido correctamente.")


def consultar_catalogo() -> None:
    titulo("3. Qué hay en datos.gob.es (catálogo oficial del Estado)")
    for etiqueta, url in CONSULTAS_CATALOGO:
        r = pedir(f"{url}?_pageSize=10", {"Accept": "application/json"})
        if isinstance(r, str):
            print(f"  [{etiqueta}] {r}")
            continue
        if r.status_code != 200:
            print(f"  [{etiqueta}] código {r.status_code}")
            continue
        try:
            items = r.json().get("result", {}).get("items", [])
        except ValueError:
            print(f"  [{etiqueta}] la respuesta no era JSON "
                  f"(empieza por: {r.text[:60]!r})")
            continue

        print(f"  [{etiqueta}] {len(items)} conjuntos de datos")
        for it in items[:6]:
            tit = it.get("title")
            if isinstance(tit, list):
                tit = next((x.get("_value") for x in tit
                            if isinstance(x, dict) and x.get("_value")), None)
            print(f"      · {str(tit)[:76]}")
            # El catálogo devuelve a veces una lista de distribuciones y
            # a veces una sola suelta. Se normaliza antes de recorrerla.
            dists = it.get("distribution") or []
            if isinstance(dists, dict):
                dists = [dists]
            for dist in dists[:3]:
                if isinstance(dist, dict) and dist.get("accessURL"):
                    print(f"        {str(dist['accessURL'])[:88]}")


def main() -> int:
    print("\n" + "=" * 64)
    print("  POLÍTICA 360 — búsqueda de acceso a Senado y Congreso")
    print("=" * 64)
    print("  Solo lectura. Pocas peticiones, con pausa entre ellas.")

    robots = robots_del_senado()
    buscar_pagina_viva(robots)
    consultar_catalogo()

    print("\n" + "=" * 64)
    print("  Copia todo este resultado y pégalo en la conversación.")
    print("=" * 64 + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
