#!/usr/bin/env python3
"""Puesta en marcha de Política 360 en tu ordenador.

Este programa no instala nada por su cuenta ni toca tu sistema: solo mira qué
tienes, te dice qué falta y, cuando todo está listo, prepara la base de datos
y descarga los primeros datos oficiales.

Uso:

    python preparar.py              comprueba qué falta
    python preparar.py --instalar   prepara la base de datos y carga datos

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

VERDE, ROJO, AMARILLO, AZUL, FIN = (
    ("", "", "", "", "") if ES_WINDOWS and not os.environ.get("WT_SESSION")
    else ("\033[92m", "\033[91m", "\033[93m", "\033[94m", "\033[0m")
)

OK, FALLO, AVISO = f"{VERDE}[OK]{FIN}", f"{ROJO}[FALTA]{FIN}", f"{AMARILLO}[AVISO]{FIN}"


def titulo(texto: str) -> None:
    print(f"\n{AZUL}{texto}{FIN}")
    print("-" * 62)


def ejecutar(orden: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(orden, capture_output=True, text=True, **kw)


# ---------------------------------------------------------------------------
# Comprobaciones
# ---------------------------------------------------------------------------

def comprobar_python() -> bool:
    v = sys.version_info
    if (v.major, v.minor) >= (3, 11):
        print(f"  {OK} Python {v.major}.{v.minor}.{v.micro}")
        return True
    print(f"  {FALLO} Python {v.major}.{v.minor} — hace falta la 3.11 o superior")
    print("         Descárgalo en https://www.python.org/downloads/")
    return False


def comprobar_programa(orden: str, nombre: str, url: str,
                       argumento: str = "--version") -> bool:
    ruta = shutil.which(orden)
    if not ruta:
        print(f"  {FALLO} {nombre}")
        print(f"         Descárgalo en {url}")
        return False
    r = ejecutar([orden, argumento])
    version = (r.stdout or r.stderr).strip().split("\n")[0]
    print(f"  {OK} {nombre} — {version[:48]}")
    return True


def comprobar_postgres() -> bool:
    """Comprueba que PostgreSQL responde y que tiene pgvector."""
    if not shutil.which("psql"):
        print(f"  {FALLO} PostgreSQL")
        print("         Descárgalo en https://www.postgresql.org/download/")
        print("         Durante la instalación te pedirá una contraseña para")
        print("         el usuario 'postgres': apúntala, la necesitarás.")
        return False

    entorno = {**os.environ, "PGPASSWORD": os.environ.get("P360_BD_CLAVE", "p360_local")}
    r = ejecutar(["psql", "-h", "127.0.0.1", "-U", "p360", "-d", "politica360",
                  "-c", "SELECT 1"], env=entorno)
    if r.returncode != 0:
        print(f"  {AVISO} PostgreSQL está instalado, pero la base de datos de")
        print("         Política 360 todavía no existe.")
        print("         Ejecuta:  python preparar.py --instalar")
        return False

    r = ejecutar(["psql", "-h", "127.0.0.1", "-U", "p360", "-d", "politica360",
                  "-tAc", "SELECT COUNT(*) FROM pg_extension WHERE extname='vector'"],
                 env=entorno)
    if r.stdout.strip() != "1":
        print(f"  {FALLO} Falta la extensión pgvector en la base de datos.")
        return False

    print(f"  {OK} Base de datos lista, con pgvector")
    return True


def comprobar_ollama() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=4) as r:
            import json
            modelos = [m["name"] for m in json.load(r).get("models", [])]
    except (urllib.error.URLError, OSError, ValueError):
        print(f"  {AVISO} Ollama no responde (el asistente de IA no funcionará)")
        print("         Descárgalo en https://ollama.com")
        print("         El resto de la plataforma funciona sin él.")
        return False

    faltan = [m for m in ("bge-m3", "qwen2.5")
              if not any(x.split(":")[0] == m for x in modelos)]
    if faltan:
        print(f"  {AVISO} Ollama funciona, pero faltan modelos: {', '.join(faltan)}")
        for m in faltan:
            print(f"         ollama pull {m}{':7b' if m == 'qwen2.5' else ''}")
        return False

    print(f"  {OK} Ollama listo ({len(modelos)} modelos)")
    return True


# ---------------------------------------------------------------------------
# Instalación
# ---------------------------------------------------------------------------

def crear_base_de_datos() -> bool:
    """Crea el usuario, la base de datos y aplica el esquema."""
    titulo("Preparando la base de datos")

    clave_admin = os.environ.get("PGPASSWORD_ADMIN")
    if not clave_admin:
        print("  Necesito la contraseña del usuario 'postgres' que elegiste")
        print("  al instalar PostgreSQL.")
        try:
            import getpass
            clave_admin = getpass.getpass("  Contraseña de postgres: ")
        except (EOFError, KeyboardInterrupt):
            print("\n  Cancelado.")
            return False

    entorno = {**os.environ, "PGPASSWORD": clave_admin}
    ordenes = [
        "CREATE USER p360 WITH PASSWORD 'p360_local';",
        "CREATE DATABASE politica360 OWNER p360;",
    ]
    for sql in ordenes:
        r = ejecutar(["psql", "-h", "127.0.0.1", "-U", "postgres", "-c", sql],
                     env=entorno)
        if r.returncode != 0 and "already exists" not in r.stderr and \
           "ya existe" not in r.stderr:
            print(f"  {FALLO} {r.stderr.strip()[:200]}")
            return False

    esquema = RAIZ / "db" / "schema.sql"
    r = ejecutar(["psql", "-h", "127.0.0.1", "-U", "postgres", "-d", "politica360",
                  "-v", "ON_ERROR_STOP=1", "-f", str(esquema)], env=entorno)
    if r.returncode != 0:
        print(f"  {FALLO} No se pudo aplicar el esquema:\n{r.stderr[:400]}")
        return False

    # Las tablas las crea 'postgres'; se las pasamos a 'p360'.
    traspaso = """
    DO $$ DECLARE r RECORD; BEGIN
      FOR r IN SELECT tablename FROM pg_tables WHERE schemaname='public' LOOP
        EXECUTE 'ALTER TABLE public.'||quote_ident(r.tablename)||' OWNER TO p360';
      END LOOP;
      FOR r IN SELECT sequencename FROM pg_sequences WHERE schemaname='public' LOOP
        EXECUTE 'ALTER SEQUENCE public.'||quote_ident(r.sequencename)||' OWNER TO p360';
      END LOOP;
      FOR r IN SELECT viewname FROM pg_views WHERE schemaname='public' LOOP
        EXECUTE 'ALTER VIEW public.'||quote_ident(r.viewname)||' OWNER TO p360';
      END LOOP;
    END $$;
    """
    ejecutar(["psql", "-h", "127.0.0.1", "-U", "postgres", "-d", "politica360",
              "-c", traspaso], env=entorno)

    print(f"  {OK} Base de datos creada y esquema aplicado")
    return True


def instalar_dependencias_python() -> bool:
    titulo("Instalando las librerías de Python")
    venv = RAIZ / ".venv"
    if not venv.exists():
        r = ejecutar([sys.executable, "-m", "venv", str(venv)])
        if r.returncode != 0:
            print(f"  {FALLO} No se pudo crear el entorno:\n{r.stderr[:300]}")
            return False

    pip = venv / ("Scripts" if ES_WINDOWS else "bin") / ("pip.exe" if ES_WINDOWS else "pip")
    r = ejecutar([str(pip), "install", "-q", "-r",
                  str(RAIZ / "ingesta" / "requirements.txt")])
    if r.returncode != 0:
        print(f"  {FALLO} {r.stderr[:300]}")
        return False
    print(f"  {OK} Librerías instaladas")
    return True


def cargar_datos_iniciales() -> bool:
    titulo("Descargando los primeros datos oficiales")
    print("  Esto tarda unos minutos. Se conecta al BOE y al INE,")
    print("  despacio y de forma educada, para no sobrecargarlos.\n")

    venv = RAIZ / ".venv"
    python = venv / ("Scripts" if ES_WINDOWS else "bin") / ("python.exe" if ES_WINDOWS else "python")
    ingesta = RAIZ / "ingesta"

    pasos = [
        (["-m", "politica360.cli", "ine", "--periodos", "40"],
         "Indicadores económicos del INE"),
        (["-m", "politica360.cli", "boe", "--dias", "5", "--limite", "20"],
         "Disposiciones del BOE"),
        (["-m", "politica360.cli", "fragmentar"],
         "Preparando el buscador"),
    ]
    for argumentos, descripcion in pasos:
        print(f"  · {descripcion}…")
        r = subprocess.run([str(python)] + argumentos, cwd=str(ingesta))
        if r.returncode != 0:
            print(f"  {AVISO} Ese paso falló, pero seguimos con el resto.")
    return True


# ---------------------------------------------------------------------------

def main() -> int:
    p = argparse.ArgumentParser(description="Pone en marcha Política 360.")
    p.add_argument("--instalar", action="store_true",
                   help="Crea la base de datos y carga los primeros datos.")
    args = p.parse_args()

    print(f"\n{AZUL}{'=' * 62}{FIN}")
    print(f"{AZUL}  POLÍTICA 360 — puesta en marcha{FIN}")
    print(f"{AZUL}{'=' * 62}{FIN}")
    print(f"  Sistema: {platform.system()} {platform.release()}")

    titulo("Comprobando qué tienes instalado")
    hay_python = comprobar_python()
    hay_node = comprobar_programa("node", "Node.js", "https://nodejs.org")
    hay_psql = shutil.which("psql") is not None
    if hay_psql:
        r = ejecutar(["psql", "--version"])
        print(f"  {OK} PostgreSQL — {(r.stdout or '').strip()[:40]}")
    else:
        print(f"  {FALLO} PostgreSQL")
        print("         Descárgalo en https://www.postgresql.org/download/")
        print("         Durante la instalación te pedirá una contraseña para")
        print("         el usuario 'postgres': apúntala, la necesitarás.")

    if args.instalar:
        if not (hay_python and hay_psql):
            print(f"\n{ROJO}  Faltan programas imprescindibles. Instálalos y vuelve "
                  f"a ejecutar esto.{FIN}\n")
            return 1
        if not crear_base_de_datos():
            return 1
        if not instalar_dependencias_python():
            return 1
        cargar_datos_iniciales()

    titulo("Estado de la base de datos")
    bd_lista = comprobar_postgres()

    titulo("Estado del asistente de IA (opcional)")
    comprobar_ollama()

    titulo("Qué puedes hacer ahora")
    if not args.instalar and not bd_lista:
        print("  Ejecuta:  python preparar.py --instalar")
    elif bd_lista:
        arranque = ".venv\\Scripts\\python" if ES_WINDOWS else "./.venv/bin/python"
        print(f"  · Ver el estado:   cd ingesta && {arranque} -m politica360.cli estado")
        print(f"  · Arrancar la web: cd web && npm install && npm run dev")
        print("                     y abre http://localhost:3000")
    if not hay_node:
        print(f"\n  {AVISO} Sin Node.js la web no arranca, pero la recopilación")
        print("         de datos sí funciona.")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
