"""Configuración de Política 360.

Todo se controla con variables de entorno para que funcione igual en tu
ordenador y en GitHub Actions, sin tocar el código.
"""
from __future__ import annotations

import os
from pathlib import Path

# Raíz del proyecto (.../politica-360)
RAIZ = Path(__file__).resolve().parents[2]

# --- Base de datos ---------------------------------------------------------
BD_HOST = os.environ.get("P360_BD_HOST", "127.0.0.1")
BD_PUERTO = int(os.environ.get("P360_BD_PUERTO", "5432"))
BD_NOMBRE = os.environ.get("P360_BD_NOMBRE", "politica360")
BD_USUARIO = os.environ.get("P360_BD_USUARIO", "p360")
BD_CLAVE = os.environ.get("P360_BD_CLAVE", "p360_local")


def cadena_conexion() -> str:
    return (
        f"host={BD_HOST} port={BD_PUERTO} dbname={BD_NOMBRE} "
        f"user={BD_USUARIO} password={BD_CLAVE}"
    )


# --- Almacenamiento de documentos originales -------------------------------
# Guardamos copia literal de cada documento descargado. Es lo que permite
# demostrar más tarde qué decía exactamente la fuente y cuándo.
DIR_DATOS = Path(os.environ.get("P360_DIR_DATOS", RAIZ / "datos"))
DIR_ORIGINALES = DIR_DATOS / "originales"

# --- Red -------------------------------------------------------------------
# Identificarse honestamente ante los servidores públicos. No suplantamos a
# un navegador: si una fuente no quiere tráfico automatizado, se respeta y se
# busca otra vía (ver riesgo R1 del documento de arquitectura).
USER_AGENT = os.environ.get(
    "P360_USER_AGENT",
    "Politica360/0.1 (plataforma ciudadana de informacion politica; "
    "+https://github.com/politica-360)",
)
TIMEOUT = int(os.environ.get("P360_TIMEOUT", "60"))

# Pausa entre peticiones a la misma fuente, en segundos. Ser buen ciudadano
# con servidores públicos pagados con dinero público.
PAUSA_ENTRE_PETICIONES = float(os.environ.get("P360_PAUSA", "0.5"))

# --- Embeddings ------------------------------------------------------------
# Dimensión fijada en el esquema SQL. Si se cambia de modelo hay que cambiar
# el esquema y regenerar todos los vectores.
DIMENSION_EMBEDDING = 1024
MODELO_EMBEDDING = os.environ.get("P360_MODELO_EMBEDDING", "bge-m3")
OLLAMA_URL = os.environ.get("P360_OLLAMA_URL", "http://127.0.0.1:11434")

# Modelo de generación para el asistente. Un modelo de 7-8B necesita unos 6 GB
# de memoria; con menos de 8 GB de RAM conviene bajar a uno de 3B, a costa de
# calidad. Sin tarjeta gráfica, una respuesta puede tardar entre 20 segundos y
# un par de minutos.
MODELO_GENERACION = os.environ.get("P360_MODELO_GENERACION", "qwen2.5:7b")
