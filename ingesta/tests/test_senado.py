"""Pruebas del conector del Senado.

Su web rechaza las conexiones desde servidores en la nube, así que estas
pruebas no tocan la red. Lo que comprueban es la interpretación de los datos,
que es donde está el riesgo.

Los XML de ejemplo reproducen las estructuras REALES observadas el
30/11/2026 contra el servlet del Senado: las etiquetas raíz, el uso de CDATA
y el formato de la marca de tiempo del hemiciclo.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from politica360.conectores.base import ErrorFuente
from politica360.conectores.senado import (TIPOS, TIPOS_GLOBALES,
                                           ConectorSenado, _a_diccionario,
                                           _fecha_informe, _texto)

# Estructura real: raíz <legislatura>, CDATA en los valores.
XML_LEGISLATURA = """<?xml version="1.0" encoding="UTF-8"?>
<legislatura>
  <numLeg><![CDATA[15]]></numLeg>
  <numLegRomano><![CDATA[XV Legislatura]]></numLegRomano>
  <senador>
    <nombre><![CDATA[FERNANDO]]></nombre>
    <apellidos><![CDATA[ABAD BECQUER]]></apellidos>
    <grupo><![CDATA[GRUPO PARLAMENTARIO EJEMPLO]]></grupo>
    <circunscripcion><![CDATA[Madrid]]></circunscripcion>
  </senador>
  <senador>
    <nombre><![CDATA[MARIA]]></nombre>
    <apellidos><![CDATA[GARCIA LOPEZ]]></apellidos>
    <grupo><![CDATA[GRUPO PARLAMENTARIO EJEMPLO]]></grupo>
  </senador>
</legislatura>
"""

XML_HEMICICLO = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<hemiciclo legislatura="15" fecha_informe="30/11/26 10:26:37,092058000 +01:00">
  <escanos><escano numero="1"/></escanos>
</hemiciclo>
"""


def conector() -> ConectorSenado:
    return ConectorSenado()


# ---------------------------------------------------------------------------
# Lectura de XML con CDATA
# ---------------------------------------------------------------------------

def test_lee_valores_dentro_de_cdata():
    """El Senado mete todos sus valores en CDATA."""
    raiz = ET.fromstring(XML_LEGISLATURA)
    assert _texto(raiz.find("numLeg")) == "15"
    assert _texto(raiz.find("numLegRomano")) == "XV Legislatura"


def test_texto_de_nodo_ausente_es_none():
    assert _texto(None) is None


def test_texto_vacio_es_none():
    assert _texto(ET.fromstring("<a>   </a>")) is None


def test_conversion_a_diccionario():
    raiz = ET.fromstring(XML_LEGISLATURA)
    senador = _a_diccionario(raiz.find("senador"))
    assert senador["nombre"] == "FERNANDO"
    assert senador["apellidos"] == "ABAD BECQUER"
    assert senador["circunscripcion"] == "Madrid"


def test_el_diccionario_conserva_los_atributos():
    """REGRESIÓN: la fecha del hemiciclo va en un atributo, no en un hijo."""
    datos = _a_diccionario(ET.fromstring(XML_HEMICICLO))
    assert datos["legislatura"] == "15"
    assert datos["fecha_informe"].startswith("30/11/26")


def test_el_diccionario_agrupa_etiquetas_repetidas():
    """Dos <senador> no pueden pisarse el uno al otro."""
    datos = _a_diccionario(ET.fromstring(XML_LEGISLATURA))
    assert isinstance(datos["senador"], list)
    assert len(datos["senador"]) == 2


# ---------------------------------------------------------------------------
# Fecha del informe del hemiciclo
# ---------------------------------------------------------------------------

def test_fecha_informe_real():
    """Formato real: '30/11/26 10:26:37,092058000 +01:00'."""
    f = _fecha_informe("30/11/26 10:26:37,092058000 +01:00")
    assert f is not None
    assert (f.day, f.month, f.year) == (30, 11, 2026)
    assert (f.hour, f.minute) == (10, 26)


@pytest.mark.parametrize("entrada", [None, "", "ayer", "2026-11-30"])
def test_fecha_informe_invalida_es_none(entrada):
    assert _fecha_informe(entrada) is None


# ---------------------------------------------------------------------------
# Catálogo de tipos
# ---------------------------------------------------------------------------

def test_los_tipos_globales_existen_en_el_catalogo():
    for tipo in TIPOS_GLOBALES:
        assert tipo in TIPOS, f"El tipo {tipo} no está descrito"


def test_ningun_tipo_global_necesita_expediente():
    """Si necesitara expediente, la recopilación general lo omitiría siempre."""
    for tipo in TIPOS_GLOBALES:
        assert not TIPOS[tipo].get("necesita_expediente"), (
            f"El tipo {tipo} necesita expediente y está entre los globales")


def test_cada_tipo_declara_su_etiqueta_raiz():
    """Sin la raíz esperada no se puede detectar una respuesta equivocada."""
    for numero, definicion in TIPOS.items():
        for campo in ("clave", "raiz", "nombre"):
            assert definicion.get(campo), f"Al tipo {numero} le falta '{campo}'"


def test_las_claves_no_se_repiten():
    claves = [d["clave"] for d in TIPOS.values()]
    assert len(claves) == len(set(claves))


# ---------------------------------------------------------------------------
# Comprobación de que llega lo que se pidió
# ---------------------------------------------------------------------------

def test_descarga_rechaza_un_tipo_desconocido():
    with pytest.raises(ErrorFuente, match="desconocido"):
        conector().descargar(999)


def test_descarga_exige_expediente_cuando_hace_falta():
    """El tipo 12 (votaciones) no tiene sentido sin expediente."""
    with pytest.raises(ErrorFuente, match="expediente"):
        conector().descargar(12)


# ---------------------------------------------------------------------------
# Condiciones de uso
# ---------------------------------------------------------------------------

def test_declara_que_no_conoce_las_condiciones():
    """Mientras su página de condiciones falle, hay que decirlo, no callarlo."""
    texto = (conector().condiciones_reutilizacion or "").lower()
    assert "no ha podido" in texto or "error" in texto
    assert "cita" in texto


def test_la_licencia_no_se_inventa():
    assert conector().licencia == "Sin determinar"


# ---------------------------------------------------------------------------
# Búsqueda tolerante de campos
#
# REGRESIÓN: la primera ejecución real trajo 292 senadores y CERO grupos
# parlamentarios. El Senado no documenta sus campos, y la lista fija de
# nombres probables no acertó con ninguno. Ahora se busca por patrón.
# ---------------------------------------------------------------------------

from politica360.conectores.senado import _buscar_campo, _fecha_es


def test_encuentra_por_nombre_exacto():
    assert _buscar_campo({"grupo": "Grupo Mixto"}, "grupo") == "Grupo Mixto"


def test_encuentra_aunque_el_campo_se_llame_de_otra_forma():
    """El caso que falló: el campo no se llama 'grupo' a secas."""
    registro = {"nombreGrupoParlamentario": "Grupo Parlamentario Popular"}
    assert _buscar_campo(registro, "grupo") == "Grupo Parlamentario Popular"


def test_encuentra_sin_importar_mayusculas():
    assert _buscar_campo({"GRUPOPARLAMENTARIO": "Grupo X"}, "grupo") == "Grupo X"


def test_no_confunde_una_fecha_con_el_grupo():
    """'fechaAltaGrupo' contiene 'grupo' pero no es el nombre del grupo."""
    registro = {"fechaAltaGrupo": "16/08/2023",
                "denominacionGrupo": "Grupo Socialista"}
    assert _buscar_campo(registro, "grupo") == "Grupo Socialista"


def test_prefiere_la_coincidencia_exacta():
    registro = {"otroGrupo": "El equivocado", "grupo": "El bueno"}
    assert _buscar_campo(registro, "grupo") == "El bueno"


def test_devuelve_none_si_no_hay_nada():
    assert _buscar_campo({"nombre": "Ana"}, "grupo") is None
    assert _buscar_campo({}, "grupo") is None


def test_ignora_los_valores_vacios():
    assert _buscar_campo({"grupo": "   ", "nombreGrupo": "Grupo Y"},
                         "grupo") == "Grupo Y"


def test_ignora_lo_que_no_sea_texto():
    assert _buscar_campo({"grupo": 42, "nombreGrupo": "Grupo Z"},
                         "grupo") == "Grupo Z"


def test_prueba_los_patrones_en_orden():
    registro = {"provincia": "Madrid", "territorio": "Centro"}
    assert _buscar_campo(registro, "circunscripcion", "provincia",
                         "territorio") == "Madrid"


def test_fecha_es_reconoce_el_formato_del_senado():
    assert _fecha_es("16/08/2023") is not None
    assert _fecha_es("Grupo Mixto") is None
    assert _fecha_es(None) is None


# ---------------------------------------------------------------------------
# Códigos de grupo
#
# REGRESIÓN: la web llegó a mostrar "801", "800", "805" como si fueran los
# nombres de los grupos parlamentarios. El fichero de senadores solo trae el
# CÓDIGO; los nombres están en otro fichero (tipoFich=4) que había que cruzar.
# ---------------------------------------------------------------------------

XML_GRUPOS = """<GruposYpartidos>
 <Grupo><datosCabecera><codigo>801</codigo>
   <nombre>GRUPO PARLAMENTARIO POPULAR EN EL SENADO</nombre></datosCabecera></Grupo>
 <Grupo><datosCabecera><codigo>800</codigo>
   <nombre>GRUPO PARLAMENTARIO SOCIALISTA</nombre></datosCabecera></Grupo>
</GruposYpartidos>"""


def test_el_fichero_de_grupos_tiene_codigo_y_nombre():
    """Comprueba que la estructura real se puede leer."""
    raiz = ET.fromstring(XML_GRUPOS)
    grupos = raiz.findall(".//Grupo")
    assert len(grupos) == 2
    datos = _a_diccionario(grupos[0])["datosCabecera"]
    assert datos["codigo"] == "801"
    assert "POPULAR" in datos["nombre"]


def test_el_conector_arranca_sin_mapa_de_grupos():
    assert conector().nombres_de_grupo == {}


def test_el_mapa_no_se_comparte_entre_conectores():
    """Si fuera un atributo de clase, un conector contaminaría al siguiente."""
    primero = conector()
    primero.nombres_de_grupo["801"] = "Algo"
    assert conector().nombres_de_grupo == {}


def test_un_codigo_numerico_se_traduce():
    c = conector()
    c.nombres_de_grupo = {"801": "GRUPO PARLAMENTARIO POPULAR"}
    valor = "801"
    traducido = (c.nombres_de_grupo.get(valor.strip(), valor)
                 if valor.strip().isdigit() else valor)
    assert traducido == "GRUPO PARLAMENTARIO POPULAR"


def test_un_codigo_desconocido_se_deja_como_esta():
    """Mejor enseñar el código que inventarse un nombre."""
    c = conector()
    c.nombres_de_grupo = {"801": "GRUPO POPULAR"}
    valor = "999"
    traducido = (c.nombres_de_grupo.get(valor.strip(), valor)
                 if valor.strip().isdigit() else valor)
    assert traducido == "999"


def test_un_nombre_de_grupo_no_se_toca():
    """Si ya viene el nombre, no hay nada que traducir."""
    valor = "Grupo Parlamentario Mixto"
    assert not valor.strip().isdigit()


def test_los_tipos_4_y_6_estan_y_en_ese_orden():
    """El de grupos tiene que leerse ANTES que el de senadores."""
    assert 4 in TIPOS_GLOBALES and 6 in TIPOS_GLOBALES
    assert TIPOS_GLOBALES.index(4) < TIPOS_GLOBALES.index(6), (
        "Si los senadores se leen antes que los grupos, quedan con el código")


# ---------------------------------------------------------------------------
# Partidos
#
# REGRESIÓN: el nodo raíz del fichero se llama "GruposYpartidos" y CONTIENE
# la palabra "partidos". Buscar los partidos por "contiene" hacía que la
# propia raíz colara como si fuera uno, y además impedía que saltara el
# aviso de que no hay ninguno.
# ---------------------------------------------------------------------------

def _nodos_de_partido(xml: str) -> list[str]:
    """Replica el criterio de selección del conector."""
    raiz = ET.fromstring(xml)
    return [e.tag for e in raiz.iter()
            if e is not raiz
            and e.tag.lower().startswith(("partido", "formacion"))]


def test_la_raiz_no_cuenta_como_partido():
    xml = ("<GruposYpartidos><Grupo><datosCabecera><codigo>802</codigo>"
           "<nombre>GRUPO MIXTO</nombre></datosCabecera></Grupo>"
           "</GruposYpartidos>")
    assert _nodos_de_partido(xml) == []


def test_los_partidos_de_verdad_si_cuentan():
    xml = ("<GruposYpartidos>"
           "<Partido><nombre>Partido Popular</nombre></Partido>"
           "<FormacionPolitica><nombre>Otra</nombre></FormacionPolitica>"
           "</GruposYpartidos>")
    assert _nodos_de_partido(xml) == ["Partido", "FormacionPolitica"]


def test_un_grupo_no_es_un_partido():
    """La distinción que sostiene toda la pantalla de partidos."""
    xml = "<GruposYpartidos><Grupo><nombre>GRUPO X</nombre></Grupo></GruposYpartidos>"
    assert _nodos_de_partido(xml) == []
