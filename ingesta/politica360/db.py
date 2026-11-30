"""Acceso a la base de datos.

Dos conectores posibles
-----------------------
El conector preferido es `psycopg`, que es el más rápido y completo. Pero en
Windows 11 con Smart App Control activado, el sistema BLOQUEA la librería
binaria que psycopg necesita (`libpq`), y el error que da no ayuda nada:

    DLL load failed while importing pq:
    Una directiva de Control de aplicaciones bloqueó este archivo.

No se le puede pedir a nadie que desactive la seguridad de su ordenador por
esto, así que el proyecto usa `pg8000` como respaldo: está escrito
íntegramente en Python, no lleva binarios y por tanto no hay nada que
bloquear. Es algo más lento, pero funciona en todas partes.

El resto del código no se entera de cuál se está usando: las clases de abajo
hacen que pg8000 se comporte igual que psycopg (cursores que funcionan con
`with` y filas que llegan como diccionarios).
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from . import config

# --- Elección del conector --------------------------------------------------

MOTOR = None
_psycopg = None
_pg8000 = None

try:
    import psycopg as _psycopg
    from psycopg.rows import dict_row

    MOTOR = "psycopg"
except ImportError:
    try:
        import pg8000.dbapi as _pg8000

        MOTOR = "pg8000"
    except ImportError:  # pragma: no cover
        raise ImportError(
            "No hay ningún conector de base de datos instalado.\n"
            "Instala las librerías del proyecto con:\n"
            "    pip install -r ingesta/requirements.txt"
        ) from None


# --- Capa de compatibilidad para pg8000 -------------------------------------

class _CursorCompatible:
    """Hace que un cursor de pg8000 se comporte como uno de psycopg.

    Dos diferencias que hay que salvar: el cursor de pg8000 no se puede usar
    con `with`, y devuelve las filas como listas en vez de como
    diccionarios.
    """

    def __init__(self, cursor: Any) -> None:
        self._cursor = cursor

    def __enter__(self) -> "_CursorCompatible":
        return self

    def __exit__(self, *_excepcion: object) -> None:
        try:
            self._cursor.close()
        except Exception:  # noqa: BLE001
            pass

    def _nombres(self) -> list[str]:
        descripcion = self._cursor.description or []
        nombres = []
        for columna in descripcion:
            nombre = columna[0]
            nombres.append(nombre.decode() if isinstance(nombre, bytes)
                           else str(nombre))
        return nombres

    def execute(self, sql: str, params: tuple | list | None = None):
        # pg8000 hace len(args) sin comprobar si es None, así que hay que
        # pasarle siempre una secuencia, nunca None.
        self._cursor.execute(sql, () if params is None else params)
        return self

    def executemany(self, sql: str, secuencia):
        self._cursor.executemany(sql, secuencia)
        return self

    def fetchone(self) -> dict | None:
        fila = self._cursor.fetchone()
        return None if fila is None else dict(zip(self._nombres(), fila))

    def fetchall(self) -> list[dict]:
        nombres = self._nombres()
        return [dict(zip(nombres, fila)) for fila in self._cursor.fetchall()]

    @property
    def rowcount(self) -> int:
        return self._cursor.rowcount

    def close(self) -> None:
        self._cursor.close()


class _ConexionCompatible:
    """Conexión de pg8000 con la misma forma que una de psycopg."""

    def __init__(self, conexion: Any) -> None:
        self._conexion = conexion

    def cursor(self) -> _CursorCompatible:
        return _CursorCompatible(self._conexion.cursor())

    def commit(self) -> None:
        self._conexion.commit()

    def rollback(self) -> None:
        self._conexion.rollback()

    def close(self) -> None:
        self._conexion.close()


# --- Conexión ---------------------------------------------------------------

@contextmanager
def conexion() -> Iterator[Any]:
    """Abre una conexión y la cierra al terminar, use el conector que use."""
    if MOTOR == "psycopg":
        con = _psycopg.connect(config.cadena_conexion(), row_factory=dict_row)
    else:
        con = _ConexionCompatible(_pg8000.connect(
            user=config.BD_USUARIO,
            password=config.BD_CLAVE,
            host=config.BD_HOST,
            port=config.BD_PUERTO,
            database=config.BD_NOMBRE,
        ))
    try:
        yield con
    finally:
        con.close()


def uno(con: Any, sql: str, params: tuple = ()) -> dict | None:
    with con.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def todos(con: Any, sql: str, params: tuple = ()) -> list[dict]:
    with con.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def ejecutar(con: Any, sql: str, params: tuple = ()) -> Any:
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
                f"OK — {str(fila['v']).split(',')[0]}\n"
                f"   Conector: {MOTOR}\n"
                f"   Tablas: {n['n']}\n"
                f"   pgvector: {'sí' if vector['n'] else 'NO'}"
            )
    except Exception as e:  # noqa: BLE001
        return f"ERROR — no se pudo conectar: {e}"


# --- Ejecución de scripts SQL -----------------------------------------------

def dividir_sentencias(sql: str) -> list[str]:
    """Parte un script SQL en sentencias sueltas.

    pg8000 solo admite una sentencia por llamada, así que el esquema hay que
    trocearlo. No vale con partir por ';': el esquema tiene funciones cuyo
    cuerpo va entre $$ ... $$ y contiene puntos y coma propios. Aquí se
    lleva la cuenta de si estamos dentro de uno de esos bloques, de un
    comentario o de una cadena de texto.
    """
    sentencias: list[str] = []
    actual: list[str] = []
    i = 0
    dentro_de_dolar = False
    etiqueta_dolar = ""

    while i < len(sql):
        caracter = sql[i]

        # Comentario de línea
        if not dentro_de_dolar and sql.startswith("--", i):
            fin = sql.find("\n", i)
            fin = len(sql) if fin == -1 else fin
            actual.append(sql[i:fin])
            i = fin
            continue

        # Cadena de texto entre comillas simples
        if not dentro_de_dolar and caracter == "'":
            fin = i + 1
            while fin < len(sql):
                if sql[fin] == "'" and not sql.startswith("''", fin):
                    break
                fin += 2 if sql.startswith("''", fin) else 1
            actual.append(sql[i:fin + 1])
            i = fin + 1
            continue

        # Apertura o cierre de bloque $$ (o $etiqueta$)
        if caracter == "$":
            cierre = sql.find("$", i + 1)
            if cierre != -1 and sql[i + 1:cierre].replace("_", "").isalnum() \
                    or (cierre == i + 1):
                marca = sql[i:cierre + 1]
                if not dentro_de_dolar:
                    dentro_de_dolar, etiqueta_dolar = True, marca
                elif marca == etiqueta_dolar:
                    dentro_de_dolar, etiqueta_dolar = False, ""
                actual.append(marca)
                i = cierre + 1
                continue

        if caracter == ";" and not dentro_de_dolar:
            sentencia = "".join(actual).strip()
            if sentencia:
                sentencias.append(sentencia)
            actual = []
            i += 1
            continue

        actual.append(caracter)
        i += 1

    resto = "".join(actual).strip()
    if resto:
        sentencias.append(resto)
    return sentencias


def ejecutar_script(con: Any, sql: str) -> int:
    """Aplica un script SQL completo. Devuelve cuántas sentencias ejecutó."""
    if MOTOR == "psycopg":
        with con.cursor() as cur:
            cur.execute(sql)
        con.commit()
        return 1

    sentencias = dividir_sentencias(sql)
    for sentencia in sentencias:
        with con.cursor() as cur:
            cur.execute(sentencia)
    con.commit()
    return len(sentencias)
