"""Pruebas del criterio del verificador documental.

El veredicto NO lo decide el modelo de lenguaje: lo calcula `decidir_veredicto`
a partir de cómo se ha clasificado cada fragmento. Esa función es el criterio
del verificador, y aquí queda fijado por escrito y comprobado.

Si alguna de estas pruebas se pone en rojo, el verificador ha cambiado de
criterio sin que nadie lo haya decidido conscientemente.
"""
from __future__ import annotations

import pytest

from politica360.ia.recuperador import Fragmento
from politica360.ia.verificador import (CONFIRMADA, CONTRADICHA, INSUFICIENTE,
                                        PARCIAL, SIN_EVIDENCIA, ETIQUETAS,
                                        EXPLICACIONES, Evaluacion,
                                        decidir_veredicto)


def ev(postura: str, n: int = 1) -> list[Evaluacion]:
    """Crea n evaluaciones con la misma postura."""
    salida = []
    for i in range(n):
        f = Fragmento(
            id=i, documento_id=i, texto=f"texto {i}", titulo="Doc",
            identificador=f"BOE-A-2026-{i:05d}", url_original="https://x",
            fuente="BOE", fecha_publicacion="2026-11-27", numero_version=1,
        )
        salida.append(Evaluacion(f, postura))
    return salida


# ---------------------------------------------------------------------------
# La regla que no se toca: no encontrar nada NO es desmentir
# ---------------------------------------------------------------------------

def test_sin_documentos_es_sin_evidencia_no_contradicha():
    """La regla más importante de todo el proyecto."""
    assert decidir_veredicto([]) == SIN_EVIDENCIA
    assert decidir_veredicto(ev("neutral", 2)) == SIN_EVIDENCIA


def test_sin_evidencia_no_usa_vocabulario_de_desmentido():
    """Ninguna salida puede sonar a desmentido.

    Ojo: 'falso' y 'falsa' NO se comprueban aquí, porque la explicación dice
    justamente «NO significa que la afirmación sea falsa», que es la frase que
    queremos que esté. De esas dos palabras se encarga la prueba siguiente,
    que busca la forma afirmativa.
    """
    texto = (ETIQUETAS[SIN_EVIDENCIA] + EXPLICACIONES[SIN_EVIDENCIA]).lower()
    for palabra in ("mentira", "bulo", "desmentid", "engaño"):
        assert palabra not in texto, (
            f"La explicación de SIN_EVIDENCIA contiene '{palabra}'. "
            f"No encontrar documentación no es desmentir nada."
        )


def test_ningun_veredicto_declara_algo_falso():
    """Ninguna de las cinco salidas puede AFIRMAR que algo es falso.

    Se buscan las formas afirmativas ('es falso', 'resulta falsa'…), no la
    palabra suelta: decir «esto no significa que sea falsa» es justo lo que
    queremos que diga.
    """
    afirmaciones = ("es falso", "es falsa", "son falsos", "son falsas",
                    "resulta falso", "resulta falsa", "queda desmentid")
    for clave, etiqueta in ETIQUETAS.items():
        texto = (etiqueta + " " + EXPLICACIONES[clave]).lower()
        for forma in afirmaciones:
            assert forma not in texto, \
                f"El veredicto '{clave}' declara algo falso: «{forma}»"


def test_la_explicacion_avisa_de_que_no_implica_falsedad():
    assert "NO significa que la afirmación sea falsa" in EXPLICACIONES[SIN_EVIDENCIA]


# ---------------------------------------------------------------------------
# Confirmación
# ---------------------------------------------------------------------------

def test_varios_apoyos_confirman():
    assert decidir_veredicto(ev("apoya", 3)) == CONFIRMADA


def test_apoyos_con_neutrales_confirman():
    assert decidir_veredicto(ev("apoya", 2) + ev("neutral", 3)) == CONFIRMADA


def test_un_solo_apoyo_es_respaldo_parcial():
    """Un único fragmento favorable no basta para confirmar."""
    assert decidir_veredicto(ev("apoya", 1) + ev("neutral", 3)) == PARCIAL


# ---------------------------------------------------------------------------
# Contradicción
# ---------------------------------------------------------------------------

def test_varias_contradicciones_contradicen():
    assert decidir_veredicto(ev("contradice", 2) + ev("neutral", 2)) == CONTRADICHA


def test_una_sola_contradiccion_no_basta():
    """Un fragmento aislado puede estar mal recuperado: no se condena por uno."""
    assert decidir_veredicto(ev("contradice", 1) + ev("neutral", 3)) == INSUFICIENTE


# ---------------------------------------------------------------------------
# Documentos que se contradicen entre sí
# ---------------------------------------------------------------------------

def test_apoyos_y_contradicciones_no_permiten_concluir():
    """No nos toca arbitrar entre documentos oficiales."""
    assert decidir_veredicto(ev("apoya", 2) + ev("contradice", 2)) == INSUFICIENTE


def test_mayoria_de_apoyos_con_una_contradiccion_tampoco_concluye():
    assert decidir_veredicto(ev("apoya", 5) + ev("contradice", 1)) == INSUFICIENTE


# ---------------------------------------------------------------------------
# Umbral de evidencia
# ---------------------------------------------------------------------------

def test_pocos_fragmentos_dan_sin_evidencia_aunque_apoyen():
    """Con dos fragmentos favorables no se confirma: son pocos."""
    assert decidir_veredicto(ev("apoya", 2), minimo=3) == SIN_EVIDENCIA


def test_el_umbral_es_configurable():
    assert decidir_veredicto(ev("apoya", 2), minimo=2) == CONFIRMADA


@pytest.mark.parametrize("postura", ["apoya", "contradice", "neutral"])
def test_un_unico_fragmento_nunca_concluye(postura):
    assert decidir_veredicto(ev(postura, 1)) == SIN_EVIDENCIA


# ---------------------------------------------------------------------------
# Todos los veredictos posibles están contemplados
# ---------------------------------------------------------------------------

def test_cada_veredicto_tiene_etiqueta_y_explicacion():
    for clave in (CONFIRMADA, CONTRADICHA, PARCIAL, INSUFICIENTE, SIN_EVIDENCIA):
        assert ETIQUETAS.get(clave), f"Falta la etiqueta de '{clave}'"
        assert EXPLICACIONES.get(clave), f"Falta la explicación de '{clave}'"


def test_decidir_veredicto_solo_devuelve_valores_conocidos():
    conocidos = {CONFIRMADA, CONTRADICHA, PARCIAL, INSUFICIENTE, SIN_EVIDENCIA}
    for apoyos in range(4):
        for contras in range(4):
            for neutrales in range(4):
                veredicto = decidir_veredicto(
                    ev("apoya", apoyos) + ev("contradice", contras)
                    + ev("neutral", neutrales))
                assert veredicto in conocidos
