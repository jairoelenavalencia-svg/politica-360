#!/usr/bin/env python3
"""Pone en marcha Política 360 en tu ordenador.

Qué hace y qué no
-----------------
NO instala programas en tu sistema por su cuenta. Comprueba qué tienes, te
dice qué falta y de dónde descargarlo. Lo que sí hace, cuando se lo pides con
`--instalar`, es lo que solo afecta al proyecto: crear su entorno de Python,
descargar sus librerías, crear las tablas y traer los primeros datos
oficiales.

Uso
---
    python preparar.py              mira qué tienes y qué falta
    python preparar.py --instalar   prepara el proyecto y carga datos

Funciona en Windows, Mac y Linux.
"""
from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ES_WINDOWS = platform.system() == "Windows"
# En Windows el entorno virtual coloca los ejecutables en Scripts\ y no en bin/
PYTHON_VENV = RAIZ / ".venv" / ("Scripts" if ES_WINDOWS else "bin") / (
    "python.exe" if ES_WINDOWS else "python")

USA_COLOR = not ES_WINDOWS or bool(os.environ.get("WT_SESSION"))
VERDE, ROJO, AMBAR, AZUL, FIN = (
    ("\033[92m", "\033[91m", "\033[93m", "\033[94m", "\033[0m")
    if USA_COLOR else ("", "", "", "", ""))

OK, FALTA, AVISO = f"{VERDE}[OK]{FIN}", f"{ROJO}[FALTA]{FIN}", f"{AMBAR}[AVISO]{FIN}"


def titulo(texto: str) -> None:
    print(f"\n{AZUL}{texto}{FIN}")
    print("-" * 64)


def correr(orden: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(orden, capture_output=True, text=True, **kw)


def cli(*argumentos: str) -> int:
    """Lanza un comando del proyecto con el Python de su entorno."""
    return subprocess.run([str(PYTHON_VENV), "-m", "politica360.cli",
                           *argumentos], cwd=str(RAIZ / "ingesta")).returncode


# ---------------------------------------------------------------------------
# Comprobaciones
# ---------------------------------------------------------------------------

def hay_programa(orden: str) -> bool:
    return shutil.which(orden) is not None


def comprobar_python() -> bool:
    v = sys.version_info
    if (v.major, v.minor) >= (3, 11):
        print(f"  {OK} Python {v.major}.{v.minor}.{v.micro}")
        return True
    print(f"  {FALTA} Python {v.major}.{v.minor} — hace falta 3.11 o superior")
    print("         https://www.python.org/downloads/")
    return False


def comprobar_docker() -> bool:
    if not hay_programa("docker"):
        print(f"  {FALTA} Docker Desktop")
        print("         https://www.docker.com/products/docker-desktop/")
        print("         Es la forma más sencilla de tener la base de datos:")
        print("         trae PostgreSQL con pgvector ya incluido.")
        return False
    r = correr(["docker", "info"])
    if r.returncode != 0:
        print(f"  {AVISO} Docker está instalado pero no arrancado.")
        print("         Abre Docker Desktop y espera a que diga 'Running'.")
        return False
    print(f"  {OK} Docker en marcha")
    return True


def comprobar_node() -> bool:
    if not hay_programa("node"):
        print(f"  {AVISO} Node.js — hace falta solo para la web")
        print("         https://nodejs.org  (versión LTS)")
        return False
    r = correr(["node", "--version"])
    print(f"  {OK} Node.js {r.stdout.strip()}")
    return True


def comprobar_base_de_datos() -> bool:
    """Pregunta a la base de datos usando el propio proyecto."""
    if not PYTHON_VENV.exists():
        print(f"  {AVISO} El entorno de Python aún no está creado.")
        print("         Ejecuta:  python preparar.py --instalar")
        return False
    r = correr([str(PYTHON_VENV), "-c",
                "from politica360 import db; print(db.comprobar_conexion())"],
               cwd=str(RAIZ / "ingesta"))
    salida = (r.stdout or r.stderr).strip()
    if r.returncode != 0 or salida.startswith("ERROR"):
        print(f"  {AVISO} La base de datos no responde.")
        print("         Arráncala con:  docker compose up -d")
        return False
    for linea in salida.splitlines():
        print(f"  {linea}" if linea.startswith("OK") else f"    {linea}")
    return True


def comprobar_ollama() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags",
                                    timeout=4) as r:
            import json
            modelos = [m["name"] for m in json.load(r).get("models", [])]
    except (urllib.error.URLError, OSError, ValueError):
        print(f"  {AVISO} Ollama no responde — el asistente de IA no funcionará")
        print("         https://ollama.com  (gratis, se ejecuta en tu equipo)")
        print("         Todo lo demás funciona sin él.")
        return False

    faltan = [m for m in ("bge-m3", "qwen2.5")
              if not any(x.split(":")[0] == m for x in modelos)]
    if faltan:
        print(f"  {AVISO} Ollama funciona, pero faltan modelos:")
        for m in faltan:
            print(f"           ollama pull {m}{':7b' if m == 'qwen2.5' else ''}")
        return False
    print(f"  {OK} Ollama listo ({len(modelos)} modelos)")
    return True


# ---------------------------------------------------------------------------
# Instalación
# ---------------------------------------------------------------------------

def arrancar_base_de_datos() -> bool:
    titulo("Arrancando la base de datos")
    r = correr(["docker", "compose", "up", "-d"], cwd=str(RAIZ))
    if r.returncode != 0:
        print(f"  {FALTA} No se pudo arrancar:\n{(r.stderr or '')[:400]}")
        return False
    print(f"  {OK} Contenedor en marcha. Esperando a que acepte conexiones…")

    import time
    for intento in range(30):
        time.sleep(2)
        c = correr(["docker", "exec", "politica360-bd",
                    "pg_isready", "-U", "p360", "-d", "politica360"])
        if c.returncode == 0:
            print(f"  {OK} Base de datos lista ({(intento + 1) * 2} segundos)")
            return True
    print(f"  {AVISO} Tarda más de lo normal. Comprueba: docker compose logs")
    return False


def preparar_python() -> bool:
    titulo("Preparando el entorno de Python")
    if not PYTHON_VENV.exists():
        r = correr([sys.executable, "-m", "venv", str(RAIZ / ".venv")])
        if r.returncode != 0:
            print(f"  {FALTA} No se pudo crear:\n{(r.stderr or '')[:300]}")
            return False
        print(f"  {OK} Entorno creado")

    print("  Descargando las librerías (puede tardar un par de minutos)…")
    r = correr([str(PYTHON_VENV), "-m", "pip", "install", "-q", "-r",
                str(RAIZ / "ingesta" / "requirements.txt")])
    if r.returncode != 0:
        print(f"  {FALTA} {(r.stderr or '')[:400]}")
        return False
    print(f"  {OK} Librerías instaladas")
    return True


def cargar_datos() -> None:
    titulo("Trayendo los primeros datos oficiales")
    print("  Se consulta a los organismos despacio, para no sobrecargarlos.")
    print("  Esto tarda varios minutos.\n")

    pasos = [
        (("ine", "--periodos", "40"), "Indicadores económicos del INE"),
        (("boe", "--dias", "5", "--limite", "20"), "Disposiciones del BOE"),
        (("congreso",), "Datos del Congreso"),
        (("senado",), "Datos del Senado"),
        (("fragmentar",), "Preparando el buscador"),
    ]
    for argumentos, descripcion in pasos:
        print(f"\n  ··· {descripcion}")
        if cli(*argumentos) != 0:
            print(f"  {AVISO} Ese paso no salió bien, pero seguimos.")


def main() -> int:
    p = argparse.ArgumentParser(description="Pone en marcha Política 360.")
    p.add_argument("--instalar", action="store_true",
                   help="Prepara el proyecto y carga los primeros datos.")
    p.add_argument("--sin-datos", action="store_true",
                   help="Con --instalar: prepara todo pero no descarga datos.")
    args = p.parse_args()

    print(f"\n{AZUL}{'=' * 64}{FIN}")
    print(f"{AZUL}  POLÍTICA 360 — puesta en marcha{FIN}")
    print(f"{AZUL}{'=' * 64}{FIN}")
    print(f"  Sistema: {platform.system()} {platform.release()}")

    titulo("Qué tienes instalado")
    hay_python = comprobar_python()
    hay_docker = comprobar_docker()
    comprobar_node()

    if args.instalar:
        if not hay_python:
            print(f"\n{ROJO}  Falta Python. Instálalo y vuelve a empezar.{FIN}\n")
            return 1
        if not hay_docker:
            print(f"\n{ROJO}  Falta Docker Desktop, que es donde vive la base")
            print(f"  de datos. Instálalo, ábrelo y vuelve a empezar.{FIN}\n")
            return 1
        if not arrancar_base_de_datos():
            return 1
        if not preparar_python():
            return 1
        titulo("Creando las tablas")
        if cli("crear-esquema") != 0:
            return 1
        if not args.sin_datos:
            cargar_datos()

    titulo("Base de datos")
    lista = comprobar_base_de_datos()

    titulo("Asistente de IA (opcional)")
    comprobar_ollama()

    titulo("Qué puedes hacer ahora")
    if not args.instalar and not lista:
        print("  Ejecuta:  python preparar.py --instalar")
    else:
        orden = (".venv\\Scripts\\python" if ES_WINDOWS
                 else "./.venv/bin/python")
        print(f"  Ver el estado:")
        print(f"    cd ingesta && {orden} -m politica360.cli estado")
        print(f"\n  Arrancar la web (en otra ventana):")
        print(f"    cd web && npm install && npm run dev")
        print(f"    y abre http://localhost:3000")
        print(f"\n  Arrancar el asistente de IA (en otra ventana más):")
        print(f"    cd ingesta && {orden} -m uvicorn politica360.api:app --port 8000")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
