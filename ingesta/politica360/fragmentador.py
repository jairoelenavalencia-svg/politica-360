"""Troceado de documentos en fragmentos.

Para qué sirve: un real decreto puede tener 160.000 caracteres. Ni el buscador
ni (más adelante) el asistente de IA pueden trabajar con un bloque así. Se
parte en trozos manejables que conservan el enlace con su documento Y su
versión, porque sin eso no se puede citar con honestidad.

Criterio del troceado: se respetan los párrafos. Cortar a mitad de frase
produciría citas incomprensibles y respuestas peores.

Los vectores (`embedding`) se quedan a NULL por ahora: generarlos requiere
Ollama, que es el hito siguiente. Mientras tanto el buscador funciona con la
búsqueda de texto completo de PostgreSQL, que es literal y explicable.
"""
from __future__ import annotations

import psycopg

from . import db

# Tamaño objetivo de cada fragmento, en caracteres. Unos 1.200 caracteres son
# aproximadamente 300 palabras: suficiente para que un párrafo tenga sentido
# por sí solo, y poco para que quepan varios en la ventana de un modelo.
TAMANO_OBJETIVO = 1200
TAMANO_MINIMO = 120


def trocear(texto: str, objetivo: int = TAMANO_OBJETIVO) -> list[str]:
    """Parte un texto en fragmentos respetando los párrafos."""
    parrafos = [p.strip() for p in texto.split("\n") if p.strip()]
    fragmentos: list[str] = []
    actual: list[str] = []
    largo = 0

    for parrafo in parrafos:
        # Un párrafo enorme (tablas, listados) se parte por frases.
        if len(parrafo) > objetivo * 2:
            if actual:
                fragmentos.append("\n".join(actual))
                actual, largo = [], 0
            frases = parrafo.replace(". ", ".\n").split("\n")
            trozo: list[str] = []
            largo_trozo = 0
            for frase in frases:
                if largo_trozo + len(frase) > objetivo and trozo:
                    fragmentos.append(" ".join(trozo))
                    trozo, largo_trozo = [], 0
                trozo.append(frase)
                largo_trozo += len(frase)
            if trozo:
                fragmentos.append(" ".join(trozo))
            continue

        if largo + len(parrafo) > objetivo and actual:
            fragmentos.append("\n".join(actual))
            actual, largo = [], 0

        actual.append(parrafo)
        largo += len(parrafo)

    if actual:
        fragmentos.append("\n".join(actual))

    return [f for f in fragmentos if len(f) >= TAMANO_MINIMO]


def fragmentar_pendientes(limite: int | None = None) -> dict:
    """Trocea las versiones vigentes que aún no tienen fragmentos."""
    cuenta = {"documentos": 0, "fragmentos": 0, "sin_texto": 0}

    with db.conexion() as con:
        pendientes = db.todos(con, """
            SELECT v.id AS version_id, v.documento_id, v.contenido_texto
              FROM documento_version v
             WHERE v.es_vigente
               AND NOT EXISTS (SELECT 1 FROM fragmento f
                                WHERE f.version_id = v.id)
             ORDER BY v.id
             LIMIT %s
        """, (limite,) if limite else (None,))

        for fila in pendientes:
            texto = fila["contenido_texto"]
            if not texto or not texto.strip():
                cuenta["sin_texto"] += 1
                continue

            trozos = trocear(texto)
            if not trozos:
                cuenta["sin_texto"] += 1
                continue

            with con.cursor() as cur:
                cur.executemany("""
                    INSERT INTO fragmento
                        (documento_id, version_id, orden, texto, n_caracteres)
                    VALUES (%s,%s,%s,%s,%s)
                    ON CONFLICT (version_id, orden) DO NOTHING
                """, [(fila["documento_id"], fila["version_id"], i, t, len(t))
                      for i, t in enumerate(trozos)])

            cuenta["documentos"] += 1
            cuenta["fragmentos"] += len(trozos)
            con.commit()

    return cuenta


def crear_indice_vectorial(con: psycopg.Connection) -> None:
    """Crea el índice HNSW cuando ya hay vectores.

    No se crea en el esquema inicial porque un índice vectorial sobre una
    tabla vacía no sirve de nada y ralentiza las inserciones.
    """
    db.ejecutar(con, """
        CREATE INDEX IF NOT EXISTS idx_fragmento_embedding
            ON fragmento USING hnsw (embedding vector_cosine_ops)
    """)
    con.commit()
