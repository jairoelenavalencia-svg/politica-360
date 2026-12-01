"""Verificación de cifras contra los datos estadísticos oficiales.

Por qué existe
--------------
El verificador documental necesita un modelo de lenguaje para interpretar
textos. Pero hay un tipo de afirmación que NO necesita interpretación
ninguna: la que da una cifra sobre un indicador que ya tenemos medido.

    «El paro está en el 25%»   →  el INE dice 10,18% (3.er trimestre de 2026)

Comparar esos dos números no requiere inteligencia artificial: requiere
aritmética. Y tiene tres ventajas sobre el camino del modelo: funciona sin
Ollama, da siempre el mismo resultado, y se puede explicar entero.

Este módulo se usa ANTES que el verificador documental. Si la afirmación
encaja aquí, se resuelve aquí.

Qué NO hace
-----------
No interpreta. Si no reconoce con claridad de qué indicador se habla, o qué
cifra se afirma, devuelve None y deja paso al verificador documental. Ante
la duda, no concluye.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from . import db

# Palabras que identifican cada indicador. Se buscan sin tildes y en
# minúsculas, para que "inflacion" encuentre lo mismo que "inflación".
INDICADORES: list[dict] = [
    {
        "clave": "tasa_paro",
        "clave_territorial": "tasa_paro_territorio",
        "palabras": ("tasa de paro", "paro", "desempleo", "desempleados",
                     "parados"),
        "etiqueta": "la tasa de paro",
    },
    {
        "clave": "ipc_variacion_anual",
        "palabras": ("ipc", "inflacion", "indice de precios",
                     "precios al consumo"),
        "etiqueta": "la variación anual del IPC",
    },
    {
        "clave": "pib_variacion_anual",
        "palabras": ("pib", "producto interior bruto",
                     "crecimiento economico"),
        "etiqueta": "la variación anual del PIB",
    },
    {
        "clave": "poblacion",
        "palabras": ("poblacion", "habitantes", "censo"),
        "etiqueta": "la población residente",
    },
]

# Cifras: "10", "10,2", "1.234,5", con el separador de miles español.
PATRON_CIFRA = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?")

MULTIPLICADORES = (
    ("millones", 1_000_000), ("millon", 1_000_000),
    ("mil millones", 1_000_000_000),
)


# Formas corrientes de nombrar a las comunidades, que no coinciden con el
# nombre oficial del INE. Sin esto, "Baleares" no casaba con "Balears,
# Illes" y la comparación se hacía contra el dato nacional: un veredicto
# sobre un territorio distinto del que preguntaba la afirmación.
ALIAS_TERRITORIOS: dict[str, str] = {
    "baleares": "Balears, Illes",
    "islas baleares": "Balears, Illes",
    "illes balears": "Balears, Illes",
    "la rioja": "Rioja, La",
    "asturias": "Asturias, Principado de",
    "principado de asturias": "Asturias, Principado de",
    "madrid": "Madrid, Comunidad de",
    "comunidad de madrid": "Madrid, Comunidad de",
    "murcia": "Murcia, Región de",
    "region de murcia": "Murcia, Región de",
    "navarra": "Navarra, Comunidad Foral de",
    "comunidad foral de navarra": "Navarra, Comunidad Foral de",
    "valencia": "Comunitat Valenciana",
    "comunidad valenciana": "Comunitat Valenciana",
    "pais vasco": "País Vasco",
    "euskadi": "País Vasco",
    "castilla la mancha": "Castilla - La Mancha",
    "castilla-la mancha": "Castilla - La Mancha",
    "cataluna": "Cataluña",
    "catalunya": "Cataluña",
    "andalucia": "Andalucía",
    "aragon": "Aragón",
    "canarias": "Canarias",
    "cantabria": "Cantabria",
    "castilla y leon": "Castilla y León",
    "extremadura": "Extremadura",
    "galicia": "Galicia",
    "ceuta": "Ceuta",
    "melilla": "Melilla",
}

# Provincias que NO son comunidad autónoma. No tenemos datos a ese nivel, y
# si la afirmación habla de una de ellas, compararla con la cifra nacional
# sería responder a otra pregunta. En ese caso no se concluye.
PROVINCIAS_SIN_DATO: frozenset[str] = frozenset({
    "albacete", "alicante", "almeria", "avila", "badajoz", "barcelona",
    "burgos", "caceres", "cadiz", "castellon", "ciudad real", "cordoba",
    "cuenca", "girona", "gerona", "granada", "guadalajara", "guipuzcoa",
    "gipuzkoa", "huelva", "huesca", "jaen", "leon", "lleida", "lerida",
    "lugo", "malaga", "ourense", "orense", "palencia", "las palmas",
    "pontevedra", "salamanca", "santa cruz de tenerife", "tenerife",
    "segovia", "sevilla", "soria", "tarragona", "teruel", "toledo",
    "valladolid", "vizcaya", "bizkaia", "zamora", "zaragoza", "a coruna",
    "la coruna", "alava", "araba",
})


@dataclass
class Comprobacion:
    """Resultado de comparar una cifra con el dato oficial."""
    coincide: bool
    afirmado: float
    oficial: float
    tolerancia: float
    etiqueta: str
    territorio: str
    periodo: str
    periodicidad: str | None
    unidad: str | None
    nombre_serie: str
    fuente: str
    url: str | None


def _sin_tildes(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.lower())
        if unicodedata.category(c) != "Mn")


def _a_numero(bruto: str) -> float | None:
    """Convierte una cifra escrita a la española en número."""
    limpio = bruto.strip()
    if "," in limpio:
        limpio = limpio.replace(".", "").replace(",", ".")
    elif limpio.count(".") >= 1 and all(
            len(p) == 3 for p in limpio.split(".")[1:]):
        limpio = limpio.replace(".", "")
    try:
        return float(limpio)
    except ValueError:
        return None


def _tolerancia(bruto: str, valor: float) -> float:
    """Margen admisible según cómo de precisa sea la cifra afirmada.

    Si alguien dice "10%" está redondeando, y 10,18% confirma lo que dice.
    Si dice "10,18%" está siendo exacto y el margen debe ser mucho menor.
    La precisión de la cifra marca su propia tolerancia: media unidad del
    último decimal escrito.
    """
    decimales = len(bruto.split(",")[1]) if "," in bruto else 0
    margen = 0.5 / (10 ** decimales)
    # En cifras grandes (población), medio habitante no tiene sentido: se
    # admite además un 0,5% de desviación.
    return max(margen, abs(valor) * 0.005)


def detectar_indicador(afirmacion: str) -> dict | None:
    """Qué indicador menciona la afirmación, si es que menciona alguno."""
    texto = _sin_tildes(afirmacion)
    encontrados = [
        ind for ind in INDICADORES
        if any(re.search(rf"\b{re.escape(p)}\b", texto) for p in ind["palabras"])
    ]
    # Si la frase habla de dos indicadores a la vez, no está claro cuál se
    # está afirmando: mejor no decidir.
    return encontrados[0] if len(encontrados) == 1 else None


def detectar_cifra(afirmacion: str) -> tuple[str, float] | None:
    """La cifra que afirma el enunciado, si hay una sola clara."""
    texto = afirmacion.replace("%", " % ")
    brutas = PATRON_CIFRA.findall(texto)
    # Se descartan los años: son contexto, no la cifra afirmada.
    candidatas = [b for b in brutas
                  if not (len(b) == 4 and b.isdigit() and 1900 <= int(b) <= 2100)]
    if len(candidatas) != 1:
        return None

    bruta = candidatas[0]
    valor = _a_numero(bruta)
    if valor is None:
        return None

    # "49,6 millones" son 49.600.000
    sin_tildes = _sin_tildes(afirmacion)
    posicion = sin_tildes.find(_sin_tildes(bruta))
    cola = sin_tildes[posicion + len(bruta): posicion + len(bruta) + 24]
    for palabra, factor in MULTIPLICADORES:
        if palabra in cola:
            return bruta, valor * factor
    return bruta, valor


def detectar_territorio(afirmacion: str) -> str | None:
    """Comunidad autónoma a la que se refiere la afirmación, si hay una."""
    from .conectores.ine import TERRITORIOS

    texto = _sin_tildes(afirmacion)

    # Nombre oficial del INE, tal cual.
    for territorio in sorted(TERRITORIOS, key=len, reverse=True):
        if territorio == "Total Nacional":
            continue
        if _sin_tildes(territorio) in texto:
            return territorio

    # Formas corrientes: "Baleares", "La Rioja", "Euskadi"…
    for alias in sorted(ALIAS_TERRITORIOS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", texto):
            return ALIAS_TERRITORIOS[alias]
    return None


def menciona_provincia(afirmacion: str) -> str | None:
    """Provincia sin datos propios que aparezca en la afirmación."""
    texto = _sin_tildes(afirmacion)
    for provincia in sorted(PROVINCIAS_SIN_DATO, key=len, reverse=True):
        if re.search(rf"\b{re.escape(provincia)}\b", texto):
            return provincia
    return None


def comprobar(afirmacion: str) -> Comprobacion | None:
    """Compara la cifra de la afirmación con el dato oficial.

    Devuelve None si la afirmación no es de las que se pueden comprobar así.
    """
    indicador = detectar_indicador(afirmacion)
    if indicador is None:
        return None

    cifra = detectar_cifra(afirmacion)
    if cifra is None:
        return None
    bruta, afirmado = cifra

    territorio = detectar_territorio(afirmacion)

    # Si habla de una provincia y no de una comunidad, no hay dato
    # equivalente: comparar con la cifra nacional respondería a otra
    # pregunta. Se deja paso al verificador documental.
    if territorio is None and menciona_provincia(afirmacion):
        return None

    clave = indicador["clave"]
    if territorio and indicador.get("clave_territorial"):
        clave = indicador["clave_territorial"]

    with db.conexion() as con:
        parametros: tuple = (clave,)
        filtro_territorio = ""
        if territorio:
            filtro_territorio = "AND s.territorio = %s"
            parametros = (clave, territorio)

        fila = db.uno(con, f"""
            SELECT v.valor, v.periodo::text AS periodo, s.unidad, s.nombre,
                   s.periodicidad, s.url_original, f.nombre AS fuente
              FROM serie_estadistica s
              JOIN valor_serie v ON v.serie_id = s.id AND v.es_vigente
              JOIN fuente f ON f.id = s.fuente_id
             WHERE s.metadatos->>'clave_catalogo' = %s
               {filtro_territorio}
             ORDER BY v.periodo DESC
             LIMIT 1
        """, parametros)

    if fila is None or fila["valor"] is None:
        return None

    oficial = float(fila["valor"])
    margen = _tolerancia(bruta, oficial)

    return Comprobacion(
        coincide=abs(afirmado - oficial) <= margen,
        afirmado=afirmado,
        oficial=oficial,
        tolerancia=margen,
        etiqueta=indicador["etiqueta"],
        territorio=territorio or "España",
        periodo=fila["periodo"],
        periodicidad=fila["periodicidad"],
        unidad=fila["unidad"],
        nombre_serie=fila["nombre"],
        fuente=fila["fuente"],
        url=fila["url_original"],
    )
