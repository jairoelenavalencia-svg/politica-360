#!/usr/bin/env python3
"""Comprueba qué fuentes oficiales responden DESDE TU ORDENADOR.

Para qué sirve
--------------
Varias webs oficiales (Congreso, Senado) rechazan las peticiones que llegan
desde servidores y centros de datos, pero funcionan con normalidad desde una
conexión doméstica. Este programa lo comprueba de verdad, en lugar de
suponerlo.

Cómo se usa
-----------
Solo necesita Python y la librería `requests`:

    pip install requests
    python comprobar-fuentes.py

No necesita base de datos, ni Node, ni Ollama, ni ninguna clave. Es de solo
lectura: hace una petición por fuente y no descarga datos ni guarda nada.
"""
from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "ingesta"))

try:
    import requests  # noqa: F401
except ImportError:
    print("\n  Falta la librería 'requests'. Instálala con:\n")
    print("      pip install requests\n")
    raise SystemExit(1)

try:
    from politica360.diagnostico import comprobar_todas, informe
except ImportError as e:
    print(f"\n  No se encuentran los archivos del proyecto: {e}")
    print("  Ejecuta este programa desde la carpeta donde está el proyecto,")
    print("  la que contiene las carpetas 'ingesta', 'db' y 'web'.\n")
    raise SystemExit(1)


def main() -> int:
    resultados = comprobar_todas()
    informe(resultados)

    bloqueadas = [r.fuente.nombre for r in resultados if r.codigo_http == 403]
    if bloqueadas:
        print("  Fuentes que te han rechazado a ti también:")
        for nombre in bloqueadas:
            print(f"    · {nombre}")
        print()
    else:
        print("  Ninguna fuente te ha rechazado: se pueden recopilar todas.\n")

    print("  Copia todo este resultado y pégalo en la conversación.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
