"""Pruebas del conector del Congreso.

El Congreso bloquea las peticiones que llegan desde centros de datos, así que
este conector no se ha podido ejecutar contra el servidor real durante su
desarrollo. Lo que SÍ se puede probar, y es donde está casi todo el riesgo,
es cómo interpreta lo que recibe: descubrir los enlaces en el HTML y leer los
campos de los ficheros.

El HTML de ejemplo reproduce la forma real de sus páginas, comprobada el
30/11/2026, incluidos los sellos de tiempo del nombre de cada fichero.
"""
from __future__ import annotations

import pytest

from politica360.conectores.congreso import (ConectorCongreso, _fecha_es,
                                             _partir_nombre)

# Fragmento con la forma real de la página de diputados: cada conjunto
# aparece tres veces (CSV, JSON y XML) y a veces con sellos distintos.
HTML_DIPUTADOS = """
<ul class="listado_1">
  <li><a href="/webpublica/opendata/diputados/DiputadosActivos__20261130050004.csv">CSV</a>
      <a href="/webpublica/opendata/diputados/DiputadosActivos__20261130050005.json">JSON</a>
      <a href="/webpublica/opendata/diputados/DiputadosActivos__20261130050005.xml">XML</a></li>
  <li><a href="/webpublica/opendata/diputados/DiputadosDeBaja__20261130050007.json">JSON</a></li>
  <li><a href="/webpublica/opendata/diputados/odsDiputados14__20261130050141.json">JSON</a></li>
  <li><a href="/webpublica/opendata/diputados/docacteco__20261130050138.json">JSON</a></li>
</ul>
"""


def conector() -> ConectorCongreso:
    return ConectorCongreso()


# ---------------------------------------------------------------------------
# Descubrimiento de enlaces
# ---------------------------------------------------------------------------

def test_encuentra_los_conjuntos_en_json():
    ficheros = conector().descubrir_ficheros(HTML_DIPUTADOS, "json")
    assert set(ficheros) == {"DiputadosActivos", "DiputadosDeBaja",
                             "odsDiputados14", "docacteco"}


def test_las_urls_son_absolutas():
    ficheros = conector().descubrir_ficheros(HTML_DIPUTADOS, "json")
    for url in ficheros.values():
        assert url.startswith("https://www.congreso.es/webpublica/opendata/")


def test_no_mezcla_formatos():
    """Pedir JSON no debe devolver el CSV del mismo conjunto."""
    ficheros = conector().descubrir_ficheros(HTML_DIPUTADOS, "json")
    assert ficheros["DiputadosActivos"].endswith(
        "DiputadosActivos__20261130050005.json")


def test_puede_pedir_csv():
    ficheros = conector().descubrir_ficheros(HTML_DIPUTADOS, "csv")
    assert list(ficheros) == ["DiputadosActivos"]
    assert ficheros["DiputadosActivos"].endswith(".csv")


def test_se_queda_con_el_sello_mas_reciente():
    """REGRESIÓN: si un conjunto aparece dos veces, vale el más nuevo."""
    html = """
      <a href="/webpublica/opendata/diputados/DiputadosActivos__20260101000000.json">viejo</a>
      <a href="/webpublica/opendata/diputados/DiputadosActivos__20261130050005.json">nuevo</a>
    """
    ficheros = conector().descubrir_ficheros(html, "json")
    assert ficheros["DiputadosActivos"].endswith("__20261130050005.json")


def test_html_sin_enlaces_no_inventa_nada():
    """Una página de error servida con código 200 no debe dar falsos enlaces."""
    assert conector().descubrir_ficheros("<html><body>Access Denied</body></html>") == {}
    assert conector().descubrir_ficheros("") == {}


def test_ignora_enlaces_que_no_son_de_datos():
    html = ('<a href="/es/opendata/diputados">Sección</a>'
            '<a href="/webpublica/otracosa/fichero__20261130050005.json">Otro</a>')
    assert conector().descubrir_ficheros(html, "json") == {}


# ---------------------------------------------------------------------------
# Fechas en formato español
# ---------------------------------------------------------------------------

def test_fecha_espanola():
    assert _fecha_es("16/08/2023").isoformat() == "2023-08-16"


def test_fecha_con_espacios():
    assert _fecha_es("  17/08/2023 ").isoformat() == "2023-08-17"


@pytest.mark.parametrize("entrada", [None, "", "2023-08-16", "no es fecha",
                                     "32/13/2023", 12345])
def test_fecha_invalida_devuelve_none(entrada):
    """Nunca debe reventar ni inventarse una fecha."""
    assert _fecha_es(entrada) is None


def test_no_confunde_dia_con_mes():
    """REGRESIÓN: el Congreso usa DD/MM/AAAA, no el formato inglés."""
    f = _fecha_es("03/11/2023")
    assert (f.day, f.month) == (3, 11)


# ---------------------------------------------------------------------------
# Nombres
# ---------------------------------------------------------------------------

def test_separa_apellidos_y_nombre():
    assert _partir_nombre("Álvarez Fanjul, Beatriz") == ("Beatriz", "Álvarez Fanjul")


def test_nombre_sin_coma():
    assert _partir_nombre("Nombre Suelto") == ("Nombre Suelto", "")


def test_nombre_con_varias_comas():
    """Solo parte por la primera coma."""
    nombre, apellidos = _partir_nombre("Pérez, Juan, Jr.")
    assert apellidos == "Pérez"
    assert nombre == "Juan, Jr."


def test_nombre_vacio_no_revienta():
    assert _partir_nombre("") == ("", "")


# ---------------------------------------------------------------------------
# Condiciones de uso declaradas
# ---------------------------------------------------------------------------

def test_declara_las_condiciones_del_congreso():
    """Su aviso legal obliga a citar fuente Y fecha de actualización."""
    c = conector()
    condiciones = (c.condiciones_reutilizacion or "").lower()
    assert "fecha de la última actualización" in condiciones
    assert "citar la fuente" in condiciones
    assert c.url_condiciones
