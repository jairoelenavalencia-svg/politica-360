"""Pruebas de las barreras del asistente.

Estas pruebas NO necesitan Ollama ni red: comprueban la lógica que impide que
una respuesta inventada llegue al usuario.

Son las pruebas más importantes del proyecto. El resto del código, si falla,
muestra menos información de la que debería. Esto, si falla, muestra
información FALSA sobre política española con el sello de la plataforma.
"""
from __future__ import annotations

import pytest

from politica360.ia.asistente import (MINIMO_FRAGMENTOS, _normalizar_numero,
                                      cifras_sin_respaldo)
from politica360.ia.recuperador import Fragmento, combinar


def frag(texto: str, ident: str = "BOE-A-2026-24906", **extra) -> Fragmento:
    base = dict(
        id=extra.pop("id", 1),
        documento_id=1,
        texto=texto,
        titulo=extra.pop("titulo", "Real Decreto de prueba"),
        identificador=ident,
        url_original="https://www.boe.es/x",
        fuente="Boletín Oficial del Estado",
        fecha_publicacion="2026-11-27",
        numero_version=1,
    )
    base.update(extra)
    return Fragmento(**base)


# ---------------------------------------------------------------------------
# Normalización de cifras
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "entrada,esperado",
    [
        ("1.034", "1034"),      # separador de miles español
        ("1034", "1034"),
        ("4,1", "4.1"),         # decimal español
        ("4.1", "4.1"),         # decimal inglés
        ("49.618.622", "49618622"),
        ("10,18", "10.18"),
        ("2026", "2026"),
    ],
)
def test_normalizacion_de_numeros(entrada, esperado):
    assert _normalizar_numero(entrada) == esperado


# ---------------------------------------------------------------------------
# Barrera 3: ninguna cifra puede salir de la nada
# ---------------------------------------------------------------------------

def test_acepta_cifras_que_estan_en_los_documentos():
    fragmentos = [frag("El plazo será de 30 días desde la publicación.")]
    respuesta = "La norma fija un plazo de 30 días."
    assert cifras_sin_respaldo(respuesta, fragmentos) == []


def test_detecta_una_cifra_inventada():
    """El caso que esta barrera existe para evitar."""
    fragmentos = [frag("El plazo será de 30 días desde la publicación.")]
    respuesta = "La norma fija un plazo de 30 días y una multa de 5.000 euros."
    huerfanas = cifras_sin_respaldo(respuesta, fragmentos)
    assert "5.000" in huerfanas


def test_detecta_una_votacion_inventada():
    fragmentos = [frag("La Comisión estará compuesta por sus miembros.")]
    respuesta = "Se aprobó con 176 votos a favor y 167 en contra."
    huerfanas = cifras_sin_respaldo(respuesta, fragmentos)
    assert "176" in huerfanas
    assert "167" in huerfanas


def test_acepta_cifras_del_identificador():
    """Citar [BOE-A-2026-24906] no debe contar como inventarse cifras."""
    fragmentos = [frag("Texto cualquiera sin números.")]
    respuesta = "Según el documento [BOE-A-2026-24906], se regula la Comisión."
    assert cifras_sin_respaldo(respuesta, fragmentos) == []


def test_acepta_la_fecha_de_publicacion():
    fragmentos = [frag("Texto cualquiera.")]
    respuesta = "Fue publicado el 2026-11-27."
    assert cifras_sin_respaldo(respuesta, fragmentos) == []


def test_ignora_numeros_de_un_digito():
    """Las enumeraciones ('1.', '2.') no deben disparar falsas alarmas."""
    fragmentos = [frag("Texto sin cifras relevantes.")]
    respuesta = "Hay tres puntos: 1. el primero, 2. el segundo, 3. el tercero."
    assert cifras_sin_respaldo(respuesta, fragmentos) == []


def test_reconoce_el_mismo_numero_escrito_de_otra_forma():
    """'1.034' en el documento y '1034' en la respuesta son el mismo número."""
    fragmentos = [frag("Real Decreto 1.034/2026 de la Comisión.")]
    respuesta = "El Real Decreto 1034/2026 regula la Comisión."
    assert cifras_sin_respaldo(respuesta, fragmentos) == []


def test_reconoce_decimales_con_punto_o_coma():
    fragmentos = [frag("La tasa de paro se situó en el 10,18 %.")]
    respuesta = "La tasa de paro fue del 10.18 %."
    assert cifras_sin_respaldo(respuesta, fragmentos) == []


def test_busca_en_todos_los_fragmentos():
    fragmentos = [
        frag("Primer documento sin cifras.", id=1),
        frag("El importe asciende a 5.000 euros.", id=2),
    ]
    respuesta = "El importe es de 5.000 euros."
    assert cifras_sin_respaldo(respuesta, fragmentos) == []


# ---------------------------------------------------------------------------
# Barrera 1: umbral de evidencia
# ---------------------------------------------------------------------------

def test_el_minimo_de_fragmentos_es_al_menos_dos():
    """Con un solo fragmento, responder sería aventurar."""
    assert MINIMO_FRAGMENTOS >= 2


# ---------------------------------------------------------------------------
# Fusión de resultados
# ---------------------------------------------------------------------------

def test_lo_que_aparece_en_ambas_busquedas_sube():
    a = frag("texto a", id=1)
    a.puntuacion = 1 / 61
    a.origen = {"texto"}

    b = frag("texto b", id=2)
    b.puntuacion = 1 / 61
    b.origen = {"texto"}

    a_bis = frag("texto a", id=1)
    a_bis.puntuacion = 1 / 62
    a_bis.origen = {"sentido"}

    resultado = combinar([[a, b], [a_bis]], limite=2)
    assert resultado[0].id == 1, "el que sale en las dos búsquedas va primero"
    assert resultado[0].origen == {"texto", "sentido"}


def test_combinar_no_repite_fragmentos():
    a = frag("texto", id=7)
    a.puntuacion = 0.5
    otro = frag("texto", id=7)
    otro.puntuacion = 0.5
    assert len(combinar([[a], [otro]], limite=10)) == 1


def test_combinar_respeta_el_limite():
    lista = []
    for i in range(20):
        f = frag(f"texto {i}", id=i)
        f.puntuacion = 1 / (60 + i)
        lista.append(f)
    assert len(combinar([lista], limite=5)) == 5
