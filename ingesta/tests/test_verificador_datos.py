"""Pruebas de la verificación de cifras contra datos oficiales.

Esta vía del verificador no usa modelo de lenguaje: compara el número que
afirma alguien con el que publica el INE. Como de esa comparación sale un
veredicto público sobre una afirmación, las pruebas se centran en dos
cosas: que los números se lean bien y que NO se concluya cuando hay dudas.
"""
from __future__ import annotations

import pytest

from politica360.verificador_datos import (ALIAS_TERRITORIOS,
                                           PROVINCIAS_SIN_DATO, _a_numero,
                                           _tolerancia, detectar_cifra,
                                           detectar_indicador,
                                           detectar_territorio,
                                           menciona_provincia)


# ---------------------------------------------------------------------------
# Lectura de números a la española
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("entrada,esperado", [
    ("10", 10.0),
    ("10,18", 10.18),
    ("4,1", 4.1),
    ("49.618.622", 49618622.0),
    ("1.234,5", 1234.5),
])
def test_lectura_de_cifras(entrada, esperado):
    assert _a_numero(entrada) == esperado


def test_cifra_ilegible_es_none():
    assert _a_numero("abc") is None


# ---------------------------------------------------------------------------
# Tolerancia según la precisión de lo afirmado
# ---------------------------------------------------------------------------

def test_quien_redondea_tiene_mas_margen():
    """Decir '10%' es redondear; decir '10,18%' es ser exacto."""
    assert _tolerancia("10", 10.0) > _tolerancia("10,18", 10.18)


def test_diez_por_ciento_admite_diez_coma_dieciocho():
    margen = _tolerancia("10", 10.18)
    assert abs(10 - 10.18) <= margen


def test_diez_por_ciento_no_admite_veinticinco():
    margen = _tolerancia("25", 10.18)
    assert abs(25 - 10.18) > margen


def test_las_cifras_grandes_admiten_desviacion_relativa():
    """Media persona no tiene sentido en una población de 49 millones."""
    assert _tolerancia("49.618.622", 49618622) > 1


# ---------------------------------------------------------------------------
# Qué indicador se menciona
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("frase,clave", [
    ("La tasa de paro es del 10%", "tasa_paro"),
    ("El desempleo está en el 10%", "tasa_paro"),
    ("La inflación es del 4%", "ipc_variacion_anual"),
    ("El IPC subió un 4%", "ipc_variacion_anual"),
    ("El PIB creció un 2%", "pib_variacion_anual"),
    ("La población es de 49 millones", "poblacion"),
])
def test_identifica_el_indicador(frase, clave):
    indicador = detectar_indicador(frase)
    assert indicador is not None and indicador["clave"] == clave


def test_sin_indicador_reconocible_no_concluye():
    assert detectar_indicador("El Gobierno aprobó una ley") is None


def test_dos_indicadores_a_la_vez_no_concluyen():
    """Si la frase habla de paro Y de inflación, no está claro qué afirma."""
    assert detectar_indicador("El paro y la inflación suben") is None


# ---------------------------------------------------------------------------
# Qué cifra se afirma
# ---------------------------------------------------------------------------

def test_detecta_una_cifra():
    bruta, valor = detectar_cifra("La tasa de paro es del 10,18%")
    assert bruta == "10,18" and valor == 10.18


def test_los_anyos_no_son_la_cifra_afirmada():
    """'En 2026 el paro fue del 10%' afirma 10, no 2026."""
    bruta, valor = detectar_cifra("En 2026 el paro fue del 10%")
    assert valor == 10.0


def test_interpreta_millones():
    _, valor = detectar_cifra("La población es de 49,6 millones")
    assert valor == pytest.approx(49_600_000)


def test_dos_cifras_sueltas_no_concluyen():
    """Con dos números no se sabe cuál es el afirmado."""
    assert detectar_cifra("El paro pasó del 12 al 10") is None


def test_sin_cifra_no_concluye():
    assert detectar_cifra("El paro ha bajado") is None


# ---------------------------------------------------------------------------
# Territorios
#
# REGRESIÓN: "Baleares" no casaba con el nombre del INE ("Balears, Illes"),
# así que la comparación se hacía contra el dato NACIONAL y el veredicto
# hablaba de un territorio distinto del que preguntaba la afirmación.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("frase,esperado", [
    ("El paro en Baleares es del 5%", "Balears, Illes"),
    ("El paro en Illes Balears es del 5%", "Balears, Illes"),
    ("El paro en La Rioja es del 8%", "Rioja, La"),
    ("El paro en Euskadi es del 7%", "País Vasco"),
    ("El paro en el País Vasco es del 7%", "País Vasco"),
    ("El paro en Asturias es del 10%", "Asturias, Principado de"),
    ("El paro en Cataluña es del 8%", "Cataluña"),
    ("El paro en Andalucía es del 15%", "Andalucía"),
])
def test_reconoce_el_territorio_como_lo_llama_la_gente(frase, esperado):
    assert detectar_territorio(frase) == esperado


def test_sin_territorio_es_nacional():
    assert detectar_territorio("La tasa de paro es del 10%") is None


def test_detecta_provincias_sin_datos_propios():
    """Comparar el paro de Cuenca con el nacional sería otra pregunta."""
    assert menciona_provincia("El paro en Cuenca es del 20%") == "cuenca"
    assert menciona_provincia("El paro en Sevilla es del 20%") == "sevilla"


def test_una_comunidad_no_se_confunde_con_provincia():
    frase = "El paro en Cataluña es del 8%"
    assert detectar_territorio(frase) == "Cataluña"


def test_los_alias_apuntan_a_nombres_reales_del_ine():
    """Un alias mal escrito no encontraría nunca su serie."""
    from politica360.conectores.ine import TERRITORIOS

    for alias, oficial in ALIAS_TERRITORIOS.items():
        assert oficial in TERRITORIOS, (
            f"El alias '{alias}' apunta a '{oficial}', que no existe en el INE")


def test_ninguna_provincia_es_tambien_comunidad():
    """Madrid o Murcia son las dos cosas: no deben estar en la lista de
    provincias sin datos, porque sí tenemos su dato autonómico."""
    for nombre in ("madrid", "murcia", "navarra", "cantabria", "asturias"):
        assert nombre not in PROVINCIAS_SIN_DATO


# ---------------------------------------------------------------------------
# Cómo se escribe el periodo en el veredicto
#
# Una fecha en crudo ("2026-07-01") obliga al lector a traducirla
# mentalmente, y en un veredicto sobre una afirmación pública eso es pedir
# demasiado.
# ---------------------------------------------------------------------------

from politica360.ia.verificador import _formatear, _periodo_legible


@pytest.mark.parametrize("periodo,periodicidad,esperado", [
    ("2026-07-01", "trimestral", "el 3.er trimestre de 2026"),
    ("2026-01-01", "trimestral", "el 1.er trimestre de 2026"),
    ("2026-10-01", "trimestral", "el 4.º trimestre de 2026"),
    ("2026-11-01", "mensual", "noviembre de 2026"),
    ("2026-01-01", "semestral", "los datos a 1 de enero de 2026"),
])
def test_periodo_legible(periodo, periodicidad, esperado):
    assert _periodo_legible(periodo, periodicidad) == esperado


def test_periodo_ilegible_no_revienta():
    assert _periodo_legible("no es fecha", "mensual") == "no es fecha"


@pytest.mark.parametrize("valor,unidad,esperado", [
    (10.18, "Porcentaje", "10,18 %"),
    (4.1, "Porcentaje", "4,1 %"),
    (25.0, "Porcentaje", "25 %"),
    (49618622.0, "Personas", "49.618.622"),
])
def test_formato_de_cifras(valor, unidad, esperado):
    assert _formatear(valor, unidad) == esperado
