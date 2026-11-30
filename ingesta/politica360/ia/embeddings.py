"""Generación de vectores (embeddings) con Ollama, en local y gratis.

Ollama corre en el ordenador del usuario y expone una API en el puerto 11434.
No se envía nada a servicios externos ni se paga por uso.

AVISO: este módulo NO se ha podido probar contra un Ollama real durante el
desarrollo, porque el entorno donde se escribió no tiene acceso a ollama.com.
Está escrito con cuidado y comprobado en la parte que no necesita el modelo,
pero hasta que no se ejecute en una máquina con Ollama hay que darlo por
verificado solo a medias.
"""
from __future__ import annotations

import requests

from .. import config, db


class OllamaNoDisponible(Exception):
    """Ollama no responde. Se avisa con claridad en vez de fallar raro."""


def comprobar_ollama() -> tuple[bool, str]:
    """Dice si Ollama está en marcha y si tiene el modelo necesario."""
    try:
        r = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=5)
        r.raise_for_status()
    except requests.RequestException as e:
        return False, (
            f"Ollama no responde en {config.OLLAMA_URL}.\n"
            f"   Instálalo desde https://ollama.com y arráncalo con:\n"
            f"     ollama serve\n"
            f"   Detalle: {e}"
        )

    modelos = [m.get("name", "") for m in r.json().get("models", [])]
    tiene = any(m.split(":")[0] == config.MODELO_EMBEDDING.split(":")[0]
                for m in modelos)
    if not tiene:
        return False, (
            f"Ollama funciona, pero falta el modelo "
            f"'{config.MODELO_EMBEDDING}'.\n"
            f"   Descárgalo con:\n"
            f"     ollama pull {config.MODELO_EMBEDDING}\n"
            f"   Modelos disponibles ahora: {', '.join(modelos) or 'ninguno'}"
        )
    return True, f"Ollama listo con el modelo '{config.MODELO_EMBEDDING}'."


def vectorizar(texto: str) -> list[float]:
    """Convierte un texto en su vector."""
    try:
        r = requests.post(
            f"{config.OLLAMA_URL}/api/embeddings",
            json={"model": config.MODELO_EMBEDDING, "prompt": texto},
            timeout=120,
        )
        r.raise_for_status()
    except requests.RequestException as e:
        raise OllamaNoDisponible(f"No se pudo generar el vector: {e}") from e

    vector = r.json().get("embedding")
    if not isinstance(vector, list) or not vector:
        raise OllamaNoDisponible("Ollama devolvió una respuesta sin vector.")

    if len(vector) != config.DIMENSION_EMBEDDING:
        # Fallo ruidoso: si la dimensión no cuadra con la del esquema, los
        # vectores no se podrían comparar entre sí y las búsquedas darían
        # resultados sin sentido. Mejor parar aquí.
        raise OllamaNoDisponible(
            f"El modelo '{config.MODELO_EMBEDDING}' devuelve vectores de "
            f"{len(vector)} dimensiones, pero la base de datos espera "
            f"{config.DIMENSION_EMBEDDING}. Cambia de modelo o actualiza el "
            f"esquema y regenera todos los vectores."
        )
    return vector


def vectorizar_fragmentos(limite: int | None = None, lote: int = 32) -> dict:
    """Genera los vectores de los fragmentos que aún no los tienen."""
    listo, mensaje = comprobar_ollama()
    if not listo:
        raise OllamaNoDisponible(mensaje)

    cuenta = {"vectorizados": 0, "errores": 0}

    with db.conexion() as con:
        pendientes = db.todos(con, """
            SELECT id, texto FROM fragmento
             WHERE embedding IS NULL
             ORDER BY id
             LIMIT %s
        """, (limite,) if limite else (None,))

        for i, fila in enumerate(pendientes, 1):
            try:
                vector = vectorizar(fila["texto"])
            except OllamaNoDisponible as e:
                cuenta["errores"] += 1
                if cuenta["errores"] > 5:
                    raise
                print(f"   aviso: fragmento {fila['id']}: {e}")
                continue

            db.ejecutar(con, "UPDATE fragmento SET embedding = %s WHERE id = %s",
                        (str(vector), fila["id"]))
            cuenta["vectorizados"] += 1

            if i % lote == 0:
                con.commit()
                print(f"   {i}/{len(pendientes)} fragmentos…")

        con.commit()

        if cuenta["vectorizados"]:
            # El índice vectorial se crea cuando ya hay vectores: sobre una
            # tabla vacía no serviría de nada.
            from ..fragmentador import crear_indice_vectorial
            crear_indice_vectorial(con)

    return cuenta
