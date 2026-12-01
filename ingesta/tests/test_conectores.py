"""Pruebas de la lógica de los conectores.

Estas pruebas NO tocan la red ni la base de datos: comprueban la parte que
interpreta los datos, que es donde han aparecido los errores de verdad.

Casi todas son pruebas de regresión: cada una corresponde a un fallo real
detectado durante el desarrollo. Si alguna vuelve a ponerse en rojo, es que
hemos reintroducido un error que ya habíamos pagado una vez.
"""
from __future__ import annotations

from datetime import datetime

import pytest

from politica360.conectores.boe import (ConectorBOE, _fecha_boe,
                                        _marca_tiempo_boe)
from politica360.conectores.ine import CATALOGO_MVP, MARGEN_DIAS, ConectorINE


# ---------------------------------------------------------------------------
# Fechas del BOE
# ---------------------------------------------------------------------------

def test_fecha_boe_valida():
    assert _fecha_boe("20261127") == datetime(2026, 11, 27).date()


@pytest.mark.parametrize("entrada", [None, "", "x", "2026", "00000000"])
def test_fecha_boe_invalida_devuelve_none(entrada):
    """Una fecha ilegible debe dar None, nunca reventar ni inventarse un día."""
    assert _fecha_boe(entrada) is None


def test_marca_tiempo_con_hora():
    assert _marca_tiempo_boe("20261127122601") == datetime(2026, 11, 27, 12, 26, 1)


def test_marca_tiempo_solo_fecha():
    assert _marca_tiempo_boe("20261127") == datetime(2026, 11, 27)


def test_marca_tiempo_con_separadores():
    """El BOE a veces mete T y Z; los dígitos son lo que cuenta."""
    assert _marca_tiempo_boe("2026-11-27T12:26:01Z") == \
        datetime(2026, 11, 27, 12, 26, 1)


# ---------------------------------------------------------------------------
# Recorrido del sumario del BOE
#
# REGRESIÓN: el sumario no tiene una estructura regular. `departamento` puede
# ser lista o diccionario, y por debajo puede colgar `epigrafe`, `item` o
# `texto`. Además el índice del propio sumario (BOE-S-...) se colaba como si
# fuera una disposición.
# ---------------------------------------------------------------------------

SUMARIO_DE_PRUEBA = {
    "diario": [{
        "numero": "295",
        # Esto NO es una disposición: es el índice del propio boletín.
        "sumario_diario": {"identificador": "BOE-S-2026-295"},
        "seccion": [
            {   # Forma 1: departamento es lista y lleva epígrafes
                "codigo": "1", "nombre": "I. Disposiciones generales",
                "departamento": [{
                    "codigo": "9585", "nombre": "Ministerio de Prueba",
                    "epigrafe": [{
                        "nombre": "Subvenciones",
                        "item": [
                            {"identificador": "BOE-A-2026-0001", "titulo": "Uno"},
                            {"identificador": "BOE-A-2026-0002", "titulo": "Dos"},
                        ],
                    }],
                }],
            },
            {   # Forma 2: departamento es lista con items directos
                "codigo": "5A", "nombre": "V. Anuncios",
                "departamento": [{
                    "codigo": "1", "nombre": "Otro Ministerio",
                    "item": {"identificador": "BOE-B-2026-0003", "titulo": "Tres"},
                }],
            },
            {   # Forma 3: departamento es un diccionario suelto con texto
                "codigo": "5C", "nombre": "Anuncios particulares",
                "departamento": {"codigo": "2", "nombre": "Particulares",
                                 "texto": "sin disposiciones"},
            },
        ],
    }]
}


def _identificadores(sumario):
    return [e["identificador"] for e in ConectorBOE()._recorrer(sumario, {})]


def test_recorrido_encuentra_todas_las_disposiciones():
    ids = _identificadores(SUMARIO_DE_PRUEBA)
    assert "BOE-A-2026-0001" in ids
    assert "BOE-A-2026-0002" in ids
    assert "BOE-B-2026-0003" in ids


def test_recorrido_excluye_el_indice_del_sumario():
    """REGRESIÓN: BOE-S-... se guardaba como si fuera una disposición."""
    assert "BOE-S-2026-295" not in _identificadores(SUMARIO_DE_PRUEBA)


def test_recorrido_arrastra_el_contexto():
    """Cada disposición debe saber de qué sección y departamento cuelga."""
    entradas = list(ConectorBOE()._recorrer(SUMARIO_DE_PRUEBA, {}))
    primera = next(e for e in entradas
                   if e["identificador"] == "BOE-A-2026-0001")
    ctx = primera["_contexto"]
    assert ctx["seccion_codigo"] == "1"
    assert ctx["departamento_nombre"] == "Ministerio de Prueba"
    assert ctx["epigrafe"] == "Subvenciones"


def test_recorrido_no_falla_con_estructura_rara():
    """Un departamento sin disposiciones no debe romper nada."""
    assert _identificadores({"diario": [{"seccion": []}]}) == []
    assert _identificadores({}) == []


# ---------------------------------------------------------------------------
# Fechas del INE
#
# REGRESIÓN GRAVE: el INE da las marcas de tiempo en hora española. Al
# interpretarlas como UTC, todos los datos se desplazaban un mes hacia atrás
# (diciembre de 2025 se guardaba como 30 de noviembre de 2025).
# ---------------------------------------------------------------------------

def test_fecha_ine_no_se_desplaza_un_mes():
    """1764543600000 es el 1 de diciembre de 2025 en España, no el 30 de nov."""
    fecha = ConectorINE._fecha_periodo({"Fecha": 1764543600000})
    assert fecha is not None
    assert fecha.date().isoformat() == "2025-12-01"


def test_fecha_ine_coincide_con_el_periodo_declarado():
    """El INE etiqueta ese mismo dato como FK_Periodo 12 (diciembre)."""
    dato = {"Fecha": 1764543600000, "Anyo": 2025, "FK_Periodo": 12}
    fecha = ConectorINE._fecha_periodo(dato)
    assert fecha.month == dato["FK_Periodo"]
    assert fecha.year == dato["Anyo"]


def test_fecha_ine_trimestral():
    """1696111200000 es el inicio del cuarto trimestre de 2023."""
    fecha = ConectorINE._fecha_periodo({"Fecha": 1696111200000})
    assert fecha.date().isoformat() == "2023-10-01"


@pytest.mark.parametrize("dato", [{}, {"Fecha": None}, {"Fecha": "ayer"}])
def test_fecha_ine_invalida_devuelve_none(dato):
    assert ConectorINE._fecha_periodo(dato) is None


# ---------------------------------------------------------------------------
# Catálogo del INE
# ---------------------------------------------------------------------------

def test_catalogo_sin_claves_repetidas():
    claves = [e["clave"] for e in CATALOGO_MVP]
    assert len(claves) == len(set(claves))


def test_catalogo_completo():
    """Cada indicador debe declarar de dónde sale y cuándo se comprobó."""
    for entrada in CATALOGO_MVP:
        for campo in ("clave", "tabla", "contiene", "nombre", "unidad",
                      "periodicidad", "verificada"):
            assert entrada.get(campo), \
                f"Al indicador {entrada.get('clave')} le falta '{campo}'"


def test_catalogo_periodicidades_conocidas():
    """Si una periodicidad no está en MARGEN_DIAS, la alerta de datos
    obsoletos usaría un margen por defecto sin que nadie se entere."""
    for entrada in CATALOGO_MVP:
        assert entrada["periodicidad"] in MARGEN_DIAS, \
            f"Periodicidad '{entrada['periodicidad']}' sin margen definido"


# ---------------------------------------------------------------------------
# Territorios del INE
#
# El orden de las partes del nombre de una serie cambia de una a otra: unas
# veces el territorio va al principio y otras en medio. Por eso se identifica
# buscándolo en una lista conocida, no contando posiciones.
# ---------------------------------------------------------------------------

from politica360.conectores.ine import TERRITORIOS, territorio_de


@pytest.mark.parametrize("nombre,esperado", [
    ("Tasa de paro de la población. Ambos sexos. Andalucía. Total.",
     "Andalucía"),
    ("Total Nacional. Tasa de paro de la población. Ambos sexos. Total.",
     "Total Nacional"),
    ("Tasa de paro de la población. Ambos sexos. Balears, Illes. Total.",
     "Balears, Illes"),
    ("Tasa de paro. Ambos sexos. Navarra, Comunidad Foral de. Total.",
     "Navarra, Comunidad Foral de"),
    ("Tasa de paro. Ambos sexos. Rioja, La. Total.", "Rioja, La"),
])
def test_identifica_el_territorio(nombre, esperado):
    assert territorio_de(nombre) == esperado


def test_el_territorio_puede_ir_en_cualquier_posicion():
    """REGRESIÓN: el INE no coloca el territorio siempre en el mismo sitio."""
    al_principio = "Cataluña. Tasa de paro. Ambos sexos. Total."
    en_medio = "Tasa de paro. Ambos sexos. Cataluña. Total."
    assert territorio_de(al_principio) == territorio_de(en_medio) == "Cataluña"


def test_sin_territorio_reconocible_devuelve_none():
    """Mejor no guardar que atribuir un dato al territorio equivocado."""
    assert territorio_de("Serie sin territorio conocido") is None
    assert territorio_de("") is None


def test_estan_las_diecinueve_comunidades_y_ciudades():
    """17 comunidades + Ceuta + Melilla, más el total nacional."""
    assert len(TERRITORIOS) == 20
    assert "Total Nacional" in TERRITORIOS
    assert "Ceuta" in TERRITORIOS and "Melilla" in TERRITORIOS


def test_no_se_renombran_los_territorios():
    """Se usan los nombres del INE, no versiones 'arregladas'.

    Si se cambiaran por "Islas Baleares" o "La Rioja", dejarían de casar con
    lo que devuelve la fuente.
    """
    assert "Balears, Illes" in TERRITORIOS
    assert "Rioja, La" in TERRITORIOS
    assert "Islas Baleares" not in TERRITORIOS
    assert "La Rioja" not in TERRITORIOS
