"""Recuperación de fragmentos relevantes (la «R» de RAG).

Busca de dos maneras a la vez y combina los resultados:

  · Por texto    — el buscador de PostgreSQL en español. Literal y explicable:
                   encuentra documentos que contienen esas palabras.
  · Por sentido  — comparando vectores. Encuentra documentos que hablan del
                   mismo tema aunque usen otras palabras.

La búsqueda por sentido necesita Ollama. Si no está disponible, se usa solo la
búsqueda por texto y se deja constancia, en vez de devolver menos resultados
sin explicar por qué.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import db


@dataclass
class Fragmento:
    """Un trozo de documento oficial, con todo lo necesario para citarlo."""
    id: int
    documento_id: int
    texto: str
    titulo: str | None
    identificador: str
    url_original: str
    fuente: str
    fecha_publicacion: str | None
    numero_version: int
    puntuacion: float = 0.0
    origen: set[str] = field(default_factory=set)


# Por debajo de esta puntuación, un resultado de texto es ruido. Se ha fijado
# observando que `ts_rank` da valores muy bajos cuando solo coincide una
# palabra suelta y frecuente.
UMBRAL_TEXTO = 0.02


def _fila_a_fragmento(f: dict) -> Fragmento:
    return Fragmento(
        id=f["id"],
        documento_id=f["documento_id"],
        texto=f["texto"],
        titulo=f["titulo"],
        identificador=f["identificador_oficial"],
        url_original=f["url_original"],
        fuente=f["fuente_nombre"],
        fecha_publicacion=str(f["fecha_publicacion"]) if f["fecha_publicacion"] else None,
        numero_version=f["numero_version"],
    )


SELECCION = """
    SELECT fr.id, fr.documento_id, fr.texto,
           d.titulo, d.identificador_oficial, d.url_original,
           d.fecha_publicacion,
           f.nombre AS fuente_nombre,
           v.numero_version
      FROM fragmento fr
      JOIN documento d ON d.id = fr.documento_id
      JOIN fuente f ON f.id = d.fuente_id
      JOIN documento_version v ON v.id = fr.version_id
"""


def buscar_por_texto(con, consulta: str, limite: int = 12) -> list[Fragmento]:
    filas = db.todos(con, f"""
        {SELECCION}
         WHERE fr.tsv @@ plainto_tsquery('spanish', %s)
           AND ts_rank(fr.tsv, plainto_tsquery('spanish', %s)) > %s
         ORDER BY ts_rank(fr.tsv, plainto_tsquery('spanish', %s)) DESC
         LIMIT %s
    """, (consulta, consulta, UMBRAL_TEXTO, consulta, limite))

    resultados = []
    for puesto, fila in enumerate(filas, 1):
        frag = _fila_a_fragmento(fila)
        frag.puntuacion = 1.0 / (60 + puesto)
        frag.origen.add("texto")
        resultados.append(frag)
    return resultados


def buscar_por_sentido(con, vector: list[float], limite: int = 12) -> list[Fragmento]:
    filas = db.todos(con, f"""
        {SELECCION}
         WHERE fr.embedding IS NOT NULL
         ORDER BY fr.embedding <=> %s::vector
         LIMIT %s
    """, (str(vector), limite))

    resultados = []
    for puesto, fila in enumerate(filas, 1):
        frag = _fila_a_fragmento(fila)
        frag.puntuacion = 1.0 / (60 + puesto)
        frag.origen.add("sentido")
        resultados.append(frag)
    return resultados


def combinar(listas: list[list[Fragmento]], limite: int = 8) -> list[Fragmento]:
    """Combina varias listas de resultados por su puesto en cada una.

    Se usa «fusión recíproca de rangos»: cada fragmento suma 1/(60+puesto) por
    cada lista en la que aparece. Lo que sale bien colocado en las dos búsquedas
    sube por encima de lo que solo aparece en una, sin tener que comparar
    puntuaciones de naturalezas distintas (una relevancia de texto y una
    distancia entre vectores no son comparables entre sí).
    """
    acumulado: dict[int, Fragmento] = {}
    for lista in listas:
        for frag in lista:
            if frag.id in acumulado:
                acumulado[frag.id].puntuacion += frag.puntuacion
                acumulado[frag.id].origen |= frag.origen
            else:
                acumulado[frag.id] = frag
    ordenados = sorted(acumulado.values(), key=lambda f: f.puntuacion, reverse=True)
    return ordenados[:limite]


def recuperar(consulta: str, limite: int = 8) -> tuple[list[Fragmento], list[str]]:
    """Devuelve los fragmentos más relevantes y los avisos a mostrar."""
    avisos: list[str] = []
    with db.conexion() as con:
        por_texto = buscar_por_texto(con, consulta, limite * 2)

        por_sentido: list[Fragmento] = []
        try:
            from .embeddings import comprobar_ollama, vectorizar
            listo, mensaje = comprobar_ollama()
            if listo:
                hay = db.uno(con, """
                    SELECT COUNT(*) AS n FROM fragmento WHERE embedding IS NOT NULL
                """)
                if hay["n"]:
                    por_sentido = buscar_por_sentido(
                        con, vectorizar(consulta), limite * 2)
                else:
                    avisos.append(
                        "Búsqueda solo por palabras: todavía no se han "
                        "generado los vectores de los documentos.")
            else:
                avisos.append(
                    "Búsqueda solo por palabras: la búsqueda por sentido "
                    "necesita Ollama, que no está disponible.")
        except Exception as e:  # noqa: BLE001
            avisos.append(f"Búsqueda solo por palabras ({e}).")

        return combinar([por_texto, por_sentido], limite), avisos
