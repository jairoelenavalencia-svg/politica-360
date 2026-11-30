"""Pruebas del acceso a la base de datos.

Lo que se comprueba aquí es el troceado de scripts SQL. Hace falta porque el
conector de respaldo (pg8000, el que se usa en Windows cuando el sistema
bloquea la librería binaria de psycopg) solo admite UNA sentencia por
llamada, así que el esquema hay que partirlo antes de aplicarlo.

Partir por ';' a secas no vale: el esquema define funciones cuyo cuerpo va
entre $$ ... $$ y contiene puntos y coma propios. Si se parte mal, el
esquema se aplica a medias y los candados del histórico se quedan fuera.
"""
from __future__ import annotations

from politica360.db import dividir_sentencias


def test_sentencias_simples():
    sql = "CREATE TABLE a (id int); CREATE TABLE b (id int);"
    assert len(dividir_sentencias(sql)) == 2


def test_ignora_el_punto_y_coma_final():
    assert len(dividir_sentencias("SELECT 1;")) == 1


def test_sin_punto_y_coma_final():
    assert len(dividir_sentencias("SELECT 1")) == 1


def test_no_parte_dentro_de_un_bloque_de_dolares():
    """El caso que importa: una función con varios ';' en su cuerpo."""
    sql = """
    CREATE FUNCTION f() RETURNS TRIGGER AS $$
    BEGIN
        RAISE EXCEPTION 'no se borra';
        RETURN NULL;
    END;
    $$ LANGUAGE plpgsql;
    CREATE TABLE despues (id int);
    """
    sentencias = dividir_sentencias(sql)
    assert len(sentencias) == 2, f"Se partió mal: {len(sentencias)} trozos"
    assert "RAISE EXCEPTION" in sentencias[0]
    assert "RETURN NULL" in sentencias[0]
    assert sentencias[1].startswith("CREATE TABLE despues")


def test_no_parte_dentro_de_una_cadena():
    sql = "INSERT INTO t VALUES ('hola; adiós'); SELECT 1;"
    sentencias = dividir_sentencias(sql)
    assert len(sentencias) == 2
    assert "hola; adiós" in sentencias[0]


def test_comilla_simple_escapada():
    sql = "INSERT INTO t VALUES ('no''se; parte'); SELECT 1;"
    assert len(dividir_sentencias(sql)) == 2


def test_no_parte_dentro_de_un_comentario():
    sql = "SELECT 1; -- esto; no; cuenta\nSELECT 2;"
    assert len(dividir_sentencias(sql)) == 2


def test_descarta_los_trozos_vacios():
    assert dividir_sentencias(";;;  ;") == []
    assert dividir_sentencias("") == []
    assert dividir_sentencias("   \n  ") == []


def test_el_esquema_real_se_parte_entero():
    """Comprobación sobre db/schema.sql, no sobre un ejemplo inventado."""
    from pathlib import Path

    esquema = Path(__file__).resolve().parents[2] / "db" / "schema.sql"
    sentencias = dividir_sentencias(esquema.read_text(encoding="utf-8"))

    assert len(sentencias) > 25, "El esquema debería dar bastantes sentencias"

    # Las funciones con $$ tienen que quedar enteras, no cortadas por la mitad.
    funciones = [s for s in sentencias if "CREATE OR REPLACE FUNCTION" in s]
    assert len(funciones) == 2, "Deberían salir las dos funciones de triggers"
    for f in funciones:
        assert f.count("$$") == 2, "Una función quedó partida por la mitad"
        assert "LANGUAGE plpgsql" in f

    # Y los candados del histórico tienen que estar.
    triggers = [s for s in sentencias if s.startswith("CREATE TRIGGER")]
    assert len(triggers) == 2, "Faltan los triggers que protegen el histórico"
