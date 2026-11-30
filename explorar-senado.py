#!/usr/bin/env python3
"""Mapea el servlet de datos abiertos del Senado.

El hallazgo
-----------
Rastreando el HTML de la página de votaciones apareció esto:

    /web/ficopendataservlet?legis=15&tipoFich=12&tipoEx=610&numEx=000001

`ficopendataservlet` = fichero + opendata + servlet. Es el punto por el que
el Senado entrega sus datos, y no está documentado en la parte visible de su
catálogo: solo aparece dentro del HTML de las páginas.

Los parámetros parecen ser:
    legis     legislatura (15 = actual)
    tipoFich  qué tipo de fichero se pide (12 aparece en votaciones)
    tipoEx    tipo de expediente (600, 610, 621…)
    numEx     número de expediente, con ceros a la izquierda

Este programa prueba varios valores de `tipoFich` para averiguar qué
devuelve cada uno, y así poder construir el conector sobre algo conocido.

Cómo se usa
-----------
    python explorar-senado.py

Solo necesita Python y `requests`. Es de solo lectura. Hace unas 16
peticiones con pausa entre ellas, nada más.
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

BASE = "https://www.senado.es"
SERVLET = "/web/ficopendataservlet"
AGENTE = ("Politica360/0.1 (plataforma ciudadana de informacion politica; "
          "+https://github.com/jairoelenavalencia-svg/politica-360)")
PAUSA = 1.5

# Combinaciones vistas en el HTML del propio Senado.
CONOCIDAS = [
    {"legis": 15, "tipoFich": 12, "tipoEx": 610, "numEx": "000001"},
    {"legis": 15, "tipoFich": 12, "tipoEx": 600, "numEx": "000002"},
]

# Tipos de fichero a tantear. El 12 es el único confirmado.
TIPOS_FICHERO = [1, 2, 3, 4, 5, 6, 10, 11, 12, 13, 14, 20]


def pedir(parametros: dict):
    time.sleep(PAUSA)
    try:
        return requests.get(BASE + SERVLET, params=parametros, timeout=45,
                            headers={"User-Agent": AGENTE})
    except requests.RequestException as e:
        return f"no se pudo conectar ({type(e).__name__})"


def describir(r) -> str:
    """Resume qué ha devuelto el servidor sin volcar medio fichero."""
    tipo = r.headers.get("Content-Type", "?").split(";")[0]
    tam = len(r.content)
    muestra = r.text[:200].replace("\n", " ").replace("\r", " ")
    muestra = re.sub(r"\s+", " ", muestra).strip()

    if "<html" in r.text[:600].lower():
        titulo = re.search(r"<title[^>]*>(.*?)</title>", r.text[:3000],
                           re.IGNORECASE | re.DOTALL)
        etiqueta = titulo.group(1).strip()[:70] if titulo else "sin título"
        return f"HTML ({tam} bytes) — «{etiqueta}» — probablemente no hay datos"

    etiqueta = re.search(r"<\s*([A-Za-z_][\w:.-]*)", r.text[:600])
    raiz = etiqueta.group(1) if etiqueta else "?"
    return (f"{tipo} ({tam} bytes) — raíz <{raiz}>\n"
            f"        {muestra[:150]}")


def titulo(texto: str) -> None:
    print(f"\n{texto}")
    print("-" * 68)


def main() -> int:
    print("\n" + "=" * 68)
    print("  POLÍTICA 360 — mapa del servlet de datos del Senado")
    print("=" * 68)
    print("  Solo lectura. Unas 16 peticiones, con pausa entre ellas.")

    titulo("robots.txt")
    try:
        r = requests.get(f"{BASE}/robots.txt", timeout=30,
                         headers={"User-Agent": AGENTE})
    except requests.RequestException as e:
        print(f"  No se pudo leer: {e}. No se continúa.")
        return 1
    if r.status_code != 200:
        print(f"  No se pudo leer (código {r.status_code}). No se continúa.")
        return 1

    robots = urllib.robotparser.RobotFileParser()
    robots.parse(r.text.splitlines())
    permitido = robots.can_fetch(AGENTE, BASE + SERVLET)
    print(f"  {SERVLET}  {'permitido' if permitido else 'PROHIBIDO'}")
    if not permitido:
        print("\n  robots.txt no permite este servlet. No se consulta.")
        return 1

    titulo("1. Combinaciones que aparecen en su propio HTML")
    for parametros in CONOCIDAS:
        r = pedir(parametros)
        etiqueta = (f"tipoFich={parametros['tipoFich']} "
                    f"tipoEx={parametros['tipoEx']} "
                    f"numEx={parametros['numEx']}")
        if isinstance(r, str):
            print(f"  [{etiqueta}] {r}")
        elif r.status_code != 200:
            print(f"  [{etiqueta}] código {r.status_code}")
        else:
            print(f"  [{etiqueta}] {describir(r)}")

    titulo("2. Qué devuelve cada tipo de fichero")
    print("  (mismo expediente, cambiando solo tipoFich)\n")
    for tipo_fich in TIPOS_FICHERO:
        parametros = {"legis": 15, "tipoFich": tipo_fich,
                      "tipoEx": 610, "numEx": "000001"}
        r = pedir(parametros)
        if isinstance(r, str):
            print(f"  tipoFich={tipo_fich:<3} {r}")
        elif r.status_code != 200:
            print(f"  tipoFich={tipo_fich:<3} código {r.status_code}")
        else:
            print(f"  tipoFich={tipo_fich:<3} {describir(r)}")

    print("\n" + "=" * 68)
    print("  Copia todo este resultado y pégalo en la conversación.")
    print("=" * 68 + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
