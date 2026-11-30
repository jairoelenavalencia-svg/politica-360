"""API del asistente y el verificador.

Esta API existe SOLO para lo que necesita Python y el modelo de lenguaje: la
búsqueda semántica, el asistente y el verificador documental. Los listados y
las fichas los lee la web directamente de PostgreSQL, porque duplicarlos aquí
sería mantener el doble de código para el mismo resultado.

Se arranca así:

    uvicorn politica360.api:app --port 8000

Solo escucha en el ordenador donde corre. No se expone a internet: el modelo
de lenguaje es local y no hay nada que publicar.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import db
from .ia.asistente import preguntar
from .ia.embeddings import comprobar_ollama
from .ia.verificador import verificar

app = FastAPI(
    title="Política 360 — API de inteligencia documental",
    description="Asistente y verificador sobre documentación oficial española.",
    version="0.1.0",
)

# Solo se permite el acceso desde la web local. No hay motivo para abrir esto
# a otros orígenes: todo corre en la misma máquina.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class Pregunta(BaseModel):
    texto: str = Field(min_length=3, max_length=500)
    fragmentos: int = Field(default=6, ge=2, le=12)


class Afirmacion(BaseModel):
    texto: str = Field(min_length=3, max_length=500)
    fragmentos: int = Field(default=8, ge=3, le=12)


@app.get("/salud")
def salud() -> dict:
    """Dice si la API puede trabajar y con qué limitaciones."""
    listo, mensaje = comprobar_ollama()
    try:
        with db.conexion() as con:
            datos = db.uno(con, """
                SELECT (SELECT COUNT(*) FROM documento)::int AS documentos,
                       (SELECT COUNT(*) FROM fragmento)::int AS fragmentos,
                       (SELECT COUNT(embedding) FROM fragmento)::int AS vectores
            """)
        bd_ok = True
    except Exception:  # noqa: BLE001
        datos, bd_ok = {}, False

    return {
        "base_de_datos": bd_ok,
        "ollama": listo,
        "mensaje_ollama": mensaje,
        "busqueda_por_sentido": listo and bool(datos.get("vectores")),
        **datos,
    }


@app.post("/preguntar")
def api_preguntar(p: Pregunta) -> dict:
    r = preguntar(p.texto, limite=p.fragmentos)
    return {
        "estado": r.estado,
        "texto": r.texto,
        "documentos": r.documentos_citados(),
        "avisos": r.avisos,
        "cifras_sin_respaldo": r.cifras_sin_respaldo,
        "fragmentos": [
            {
                "identificador": f.identificador,
                "titulo": f.titulo,
                "texto": f.texto[:600],
                "url": f.url_original,
                "fuente": f.fuente,
                "fecha": f.fecha_publicacion,
            }
            for f in r.fragmentos
        ],
    }


@app.post("/verificar")
def api_verificar(a: Afirmacion) -> dict:
    r = verificar(a.texto, limite=a.fragmentos)
    return {
        "veredicto": r.veredicto,
        "etiqueta": r.etiqueta,
        "explicacion": r.explicacion,
        "afirmacion": r.afirmacion,
        "documentos": r.documentos(),
        "avisos": r.avisos,
        "evaluaciones": [
            {
                "identificador": e.fragmento.identificador,
                "titulo": e.fragmento.titulo,
                "url": e.fragmento.url_original,
                "fuente": e.fragmento.fuente,
                "postura": e.postura,
                "motivo": e.motivo,
                "texto": e.fragmento.texto[:600],
            }
            for e in r.evaluaciones
        ],
    }
