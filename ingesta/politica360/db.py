"""Acceso a la base de datos."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from . import config


@contextmanager
def conexion() -> Iterator[psycopg.Connection]:
    """Abre una conexión y la cierra al terminar."""
    con = psycopg.connect(config.cadena_conexion(), row_factory=dict_row)
    try:
        yield con
    finally:
        con.close()


def uno(con: psycopg.Connection, sql: str, params: tuple = ()) -> dict | None:
    with con.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def todos(con: psycopg.Connection, sql: str, params: tuple = ()) -> list[dict]:
    with con.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def ejecutar(con: psycopg.Connection, sql: str, params: tuple = ()) -> Any:
    with con.cursor() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def comprobar_conexion() -> str:
    """Devuelve un mensaje legible sobre el estado de la base de datos."""
    try:
        with conexion() as con:
            fila = uno(con, "SELECT version() AS v")
            n = uno(con, """
                SELECT COUNT(*) AS n FROM information_schema.tables
                 WHERE table_schema = 'public'
            """)
            vector = uno(con, """
                SELECT COUNT(*) AS n FROM pg_extension WHERE extname = 'vector'
            """)
            return (
                f"OK — {fila['v'].split(',')[0]}\n"
                f"   Tablas: {n['n']}\n"
                f"   pgvector: {'sí' if vector['n'] else 'NO'}"
            )
    except Exception as e:  # noqa: BLE001
        return f"ERROR — no se pudo conectar: {e}"
