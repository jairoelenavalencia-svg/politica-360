"""Gobierno y administraciones, a partir de lo publicado en el BOE.

De dónde sale
-------------
No hace falta una fuente nueva: los nombramientos y ceses de altos cargos se
publican en el BOE por Real Decreto, y cada disposición trae el departamento
que la firma. Con lo que ya está recopilado se puede reconstruir quién ocupa
qué y qué organismos publican normativa.

POR QUÉ ESTE MÓDULO ES CONSERVADOR
----------------------------------
Aquí se atribuyen cargos públicos a PERSONAS CON NOMBRE Y APELLIDOS. Un error
no es un dato mal puesto: es decir que alguien ocupa un puesto que no ocupa,
o que fue cesado cuando no lo fue.

Por eso:

  * Solo se extrae cuando el patrón del título encaja de forma inequívoca.
    Ante la duda, no se extrae nada y se deja constancia.
  * Nunca se deduce el cargo por aproximación ni se completa lo que falta.
  * Todo queda enlazado al Real Decreto del que sale, y la web enseña
    siempre el título original junto al dato.
  * Los registros nacen con estado de validación «pendiente».

Los títulos del BOE siguen dos formas fijas:

    ... por el que se nombra CARGO a doña NOMBRE APELLIDOS.
    ... por el que se dispone el cese de don NOMBRE APELLIDOS como CARGO.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from . import db

# Tratamiento que precede al nombre en los títulos oficiales.
TRATAMIENTO = r"(?:don|doña|dº|dª|d\.|sr\.|sra\.)"

PATRON_NOMBRAMIENTO = re.compile(
    rf"\bse\s+nombra\s+(?P<cargo>.+?)\s+a\s+{TRATAMIENTO}\s+(?P<nombre>[^.;]+?)\s*\.?\s*$",
    re.IGNORECASE | re.DOTALL,
)

PATRON_CESE = re.compile(
    rf"\bse\s+dispone\s+el\s+cese\s+(?:de\s+)?{TRATAMIENTO}\s+"
    rf"(?P<nombre>.+?)\s+como\s+(?P<cargo>[^.;]+?)\s*\.?\s*$",
    re.IGNORECASE | re.DOTALL,
)

# Longitudes que delatan una extracción mal hecha.
MIN_NOMBRE, MAX_NOMBRE = 5, 90
MIN_CARGO, MAX_CARGO = 4, 400


@dataclass
class Designacion:
    """Un nombramiento o cese extraído de un Real Decreto."""
    tipo: str                 # 'nombramiento' | 'cese'
    nombre: str
    cargo: str
    documento_id: int
    identificador: str
    titulo: str
    url: str
    fecha: Any


def _limpiar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip().strip(".,;")


def _parece_nombre(texto: str) -> bool:
    """Descarta lo que claramente no es el nombre de una persona.

    Sin esto, un título con una estructura distinta de la esperada colaría
    media frase como si fuera una persona.
    """
    if not (MIN_NOMBRE <= len(texto) <= MAX_NOMBRE):
        return False
    if any(c.isdigit() for c in texto):
        return False
    # Un nombre completo tiene al menos dos palabras y no demasiadas.
    palabras = texto.split()
    if not (2 <= len(palabras) <= 8):
        return False
    # Palabras que indican que hemos cortado por donde no era.
    for sospechosa in (" por el que ", " ministerio ", " real decreto ",
                       " secretaría de ", " en el ", " de la presidencia "):
        if sospechosa in f" {texto.lower()} ":
            return False
    return True


def _parece_cargo(texto: str) -> bool:
    return MIN_CARGO <= len(texto) <= MAX_CARGO and not texto.isdigit()


def extraer(titulo: str) -> tuple[str, str, str] | None:
    """Saca (tipo, nombre, cargo) del título de un Real Decreto.

    Devuelve None cuando el título no encaja con claridad, que es lo que debe
    pasar la mayoría de las veces: casi todas las disposiciones no son
    nombramientos.
    """
    if not titulo:
        return None
    limpio = _limpiar(titulo)

    for tipo, patron in (("cese", PATRON_CESE),
                         ("nombramiento", PATRON_NOMBRAMIENTO)):
        casa = patron.search(limpio)
        if not casa:
            continue
        nombre = _limpiar(casa.group("nombre"))
        cargo = _limpiar(casa.group("cargo"))
        if _parece_nombre(nombre) and _parece_cargo(cargo):
            return tipo, nombre, cargo
    return None


def _clave(nombre: str) -> str:
    """Identificador estable de una persona: sin tildes y en minúsculas.

    El BOE escribe los nombres de forma consistente, pero no siempre con las
    mismas mayúsculas. Esto evita duplicar a la misma persona.
    """
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", nombre)
        if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()


def procesar(limite: int | None = None) -> dict:
    """Recorre los Reales Decretos del BOE y extrae designaciones."""
    cuenta = {"examinados": 0, "nombramientos": 0, "ceses": 0,
              "sin_patron": 0, "personas_nuevas": 0}

    with db.conexion() as con:
        fuente = db.uno(con, "SELECT id FROM fuente WHERE codigo='boe'")
        if fuente is None:
            raise RuntimeError(
                "No hay datos del BOE. Recopílalos primero con: "
                "python -m politica360.cli boe")
        fuente_id = fuente["id"]

        documentos = db.todos(con, """
            SELECT id, identificador_oficial, titulo, url_original,
                   fecha_disposicion, fecha_publicacion
              FROM documento
             WHERE fuente_id = %s
               AND metadatos->>'rango' = 'Real Decreto'
               AND (titulo ILIKE '%%se nombra%%'
                    OR titulo ILIKE '%%se designa%%'
                    OR titulo ILIKE '%%se dispone el cese%%'
                    OR titulo ILIKE '%%se declara el cese%%')
             ORDER BY fecha_publicacion DESC
             LIMIT %s
        """, (fuente_id, limite) if limite else (fuente_id, None))

        if not documentos:
            # Sin esto, un "0 examinados" deja sin saber si es que no hay
            # nombramientos en lo recopilado o si el filtro está mal puesto.
            contexto = db.uno(con, """
                SELECT COUNT(*)::int AS disposiciones,
                       COUNT(*) FILTER (
                           WHERE metadatos->>'rango' = 'Real Decreto')::int
                           AS reales_decretos,
                       MIN(fecha_publicacion)::text AS desde,
                       MAX(fecha_publicacion)::text AS hasta
                  FROM documento
                 WHERE fuente_id = %s AND tipo = 'disposicion'
            """, (fuente_id,))
            cuenta["contexto"] = contexto or {}

        for doc in documentos:
            cuenta["examinados"] += 1
            resultado = extraer(doc["titulo"] or "")
            if resultado is None:
                cuenta["sin_patron"] += 1
                continue

            tipo, nombre, cargo = resultado
            fecha = doc["fecha_disposicion"] or doc["fecha_publicacion"]
            clave = _clave(nombre)

            persona = db.uno(con, """
                SELECT id FROM persona
                 WHERE fuente_id=%s AND identificador_origen=%s
            """, (fuente_id, clave))

            if persona is None:
                persona = db.uno(con, """
                    INSERT INTO persona (fuente_id, identificador_origen,
                                         nombre_completo, metadatos)
                    VALUES (%s,%s,%s,'{}'::jsonb) RETURNING id
                """, (fuente_id, clave, nombre))
                cuenta["personas_nuevas"] += 1

            persona_id = persona["id"]

            if tipo == "nombramiento":
                ya = db.uno(con, """
                    SELECT id FROM cargo
                     WHERE persona_id=%s AND denominacion=%s
                       AND fecha_alta IS NOT DISTINCT FROM %s
                """, (persona_id, cargo, fecha))
                if ya is None:
                    db.ejecutar(con, """
                        INSERT INTO cargo (persona_id, denominacion,
                                           fecha_alta, documento_id)
                        VALUES (%s,%s,%s,%s)
                    """, (persona_id, cargo, fecha, doc["id"]))
                cuenta["nombramientos"] += 1
            else:
                # Si consta el nombramiento previo, se le pone fecha de baja.
                # Si no, se deja constancia del cese sin inventarse el alta.
                abierto = db.uno(con, """
                    SELECT id FROM cargo
                     WHERE persona_id=%s AND denominacion=%s AND fecha_baja IS NULL
                     ORDER BY fecha_alta DESC NULLS LAST LIMIT 1
                """, (persona_id, cargo))
                if abierto is not None:
                    db.ejecutar(con,
                                "UPDATE cargo SET fecha_baja=%s WHERE id=%s",
                                (fecha, abierto["id"]))
                else:
                    existe = db.uno(con, """
                        SELECT id FROM cargo
                         WHERE persona_id=%s AND denominacion=%s
                           AND fecha_baja IS NOT DISTINCT FROM %s
                    """, (persona_id, cargo, fecha))
                    if existe is None:
                        db.ejecutar(con, """
                            INSERT INTO cargo (persona_id, denominacion,
                                               fecha_baja, documento_id)
                            VALUES (%s,%s,%s,%s)
                        """, (persona_id, cargo, fecha, doc["id"]))
                cuenta["ceses"] += 1

        con.commit()
    return cuenta
