"""Pruebas de la extracción de nombramientos y ceses.

Estas pruebas son especialmente importantes porque aquí se atribuyen cargos
públicos a PERSONAS CON NOMBRE Y APELLIDOS. Equivocarse no es tener un dato
feo: es afirmar que alguien ocupa un puesto que no ocupa.

El criterio es preferir no extraer antes que extraer mal. Buena parte de las
pruebas comprueban justamente eso: que ante un título que no encaja con
claridad, el resultado sea None.

Los títulos de ejemplo son reales, tomados del BOE de noviembre de 2026.
"""
from __future__ import annotations

import pytest

from politica360.gobierno import _clave, _parece_cargo, _parece_nombre, extraer


# ---------------------------------------------------------------------------
# Títulos reales del BOE
# ---------------------------------------------------------------------------

def test_cese_real():
    titulo = ("Real Decreto 1027/2026, de 17 de noviembre, por el que se "
              "dispone el cese de doña María Marcos Salvador como Directora "
              "del Departamento de Seguridad de la Presidencia del Gobierno.")
    tipo, nombre, cargo = extraer(titulo)
    assert tipo == "cese"
    assert nombre == "María Marcos Salvador"
    assert cargo.startswith("Directora del Departamento de Seguridad")


def test_nombramiento_real_con_cargo_larguisimo():
    titulo = ("Real Decreto 1028/2026, de 17 de noviembre, por el que se "
              "nombra Gobernadora Alterna por España en el Banco Africano de "
              "Desarrollo, el Fondo Africano de Desarrollo, el Banco Asiático "
              "de Desarrollo, el Fondo Asiático de Desarrollo, la Corporación "
              "Interamericana de Inversiones y el Banco Interamericano de "
              "Desarrollo a doña Paula Conthe Calvo.")
    tipo, nombre, cargo = extraer(titulo)
    assert tipo == "nombramiento"
    assert nombre == "Paula Conthe Calvo"
    assert "Gobernadora Alterna" in cargo
    assert "Banco Interamericano de Desarrollo" in cargo


def test_suplencia_no_es_designacion():
    """REGRESIÓN: 'se dispone la suplencia' no nombra ni cesa a nadie."""
    titulo = ("Real Decreto 1078/2026, de 25 de noviembre, por el que se "
              "dispone la suplencia en la Secretaría General de Movilidad "
              "Sostenible.")
    assert extraer(titulo) is None


def test_nombramiento_con_don():
    titulo = ("Real Decreto 900/2026, de 3 de noviembre, por el que se nombra "
              "Secretario de Estado de Justicia a don Manuel Olmedo Palacios.")
    tipo, nombre, cargo = extraer(titulo)
    assert tipo == "nombramiento"
    assert nombre == "Manuel Olmedo Palacios"
    assert cargo == "Secretario de Estado de Justicia"


# ---------------------------------------------------------------------------
# Lo que NO debe extraerse
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("titulo", [
    "",
    "Real Decreto 1/2026, por el que se aprueba el Reglamento de la Ley X.",
    "Resolución de 17 de noviembre, por la que se convoca concurso.",
    "Real Decreto 5/2026, por el que se modifica el Real Decreto 3/2020.",
    "Real Decreto 9/2026, por el que se crea la Comisión Asesora.",
])
def test_titulos_que_no_son_designaciones(titulo):
    assert extraer(titulo) is None


def test_nombramiento_sin_persona_no_se_extrae():
    """Nombrar un órgano, no a alguien, no debe producir una persona."""
    titulo = ("Real Decreto 7/2026, por el que se nombra la comisión "
              "encargada de la evaluación.")
    assert extraer(titulo) is None


def test_no_se_inventa_persona_si_falta_el_tratamiento():
    """Sin 'don' o 'doña' no hay certeza de dónde empieza el nombre."""
    titulo = ("Real Decreto 8/2026, por el que se nombra Director General a "
              "la persona designada por el Ministerio.")
    assert extraer(titulo) is None


# ---------------------------------------------------------------------------
# Salvaguardas de forma
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("texto,esperado", [
    ("María Marcos Salvador", True),
    ("Paula Conthe Calvo", True),
    ("Ana", False),                                  # una sola palabra
    ("A B", False),                                  # demasiado corto
    ("Juan Pérez 2026", False),                      # lleva cifras
    ("x" * 120, False),                              # demasiado largo
    ("el Ministerio de Hacienda y Función Pública", False),
    ("Real Decreto por el que se nombra", False),
])
def test_criterio_de_nombre(texto, esperado):
    assert _parece_nombre(texto) is esperado


@pytest.mark.parametrize("texto,esperado", [
    ("Secretario de Estado de Justicia", True),
    ("abc", False),      # demasiado corto
    ("12345", False),    # solo cifras
    ("x" * 500, False),  # demasiado largo
])
def test_criterio_de_cargo(texto, esperado):
    assert _parece_cargo(texto) is esperado


# ---------------------------------------------------------------------------
# Identificación de personas
# ---------------------------------------------------------------------------

def test_la_clave_ignora_tildes_y_mayusculas():
    """La misma persona escrita de dos formas no debe duplicarse."""
    assert _clave("María Marcos Salvador") == _clave("MARIA MARCOS SALVADOR")
    assert _clave("José Núñez") == _clave("jose nunez")


def test_la_clave_normaliza_los_espacios():
    assert _clave("  Ana   Gómez  Ruiz ") == _clave("Ana Gómez Ruiz")


def test_personas_distintas_dan_claves_distintas():
    assert _clave("Ana Gómez Ruiz") != _clave("Ana Gómez Ruíz Pérez")
