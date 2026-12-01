"""Verificador documental: ¿qué dicen los documentos oficiales sobre esto?

Esta es la pieza más delicada de Política 360 y por eso se ha construido la
última. Un verificador que se equivoca al juzgar una afirmación de un partido
no comete un error técnico: desinforma, y encima con apariencia de rigor.

QUÉ HACE Y QUÉ NO HACE
----------------------
NO dice si una afirmación es verdadera o falsa. Eso es un juicio, y Política
360 no juzga. Lo que hace es responder a una pregunta mucho más modesta y
mucho más útil: «¿qué dicen sobre esto los documentos oficiales que tenemos?»

De ahí salen cinco resultados posibles, y ninguno es «falso»:

  · CONFIRMADA     — los documentos respaldan la afirmación
  · CONTRADICHA    — los documentos dicen lo contrario
  · PARCIAL        — respaldan una parte, o con matices
  · INSUFICIENTE   — hay documentos, pero no permiten concluir (o se
                     contradicen entre sí)
  · SIN_EVIDENCIA  — no hay documentos suficientes sobre el asunto

LA REGLA QUE NO SE TOCA
-----------------------
No encontrar documentación NUNCA significa que algo sea falso. Significa que
no lo hemos encontrado. Una plataforma que confunde «no me consta» con «es
mentira» es una máquina de difamar. Por eso SIN_EVIDENCIA y CONTRADICHA son
resultados distintos y nunca se mezclan.

La decisión del veredicto NO la toma el modelo de lenguaje. El modelo solo
clasifica cada fragmento por separado (¿apoya, contradice o ni una cosa ni
otra?). El veredicto final lo calcula `decidir_veredicto`, que es una función
con reglas explícitas, auditables y probadas. Así, el criterio queda a la
vista de cualquiera en vez de esconderse dentro de una red neuronal.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import requests

from .. import config
from .recuperador import Fragmento, recuperar

CONFIRMADA = "confirmada"
CONTRADICHA = "contradicha"
PARCIAL = "parcialmente_respaldada"
INSUFICIENTE = "contexto_insuficiente"
SIN_EVIDENCIA = "sin_evidencia"

ETIQUETAS = {
    CONFIRMADA: "Confirmada por la documentación consultada",
    CONTRADICHA: "Contradicha por la documentación consultada",
    PARCIAL: "Parcialmente respaldada por la documentación consultada",
    INSUFICIENTE: "El contexto disponible no permite concluir",
    SIN_EVIDENCIA: "No hay evidencia suficiente en la documentación consultada",
}

EXPLICACIONES = {
    CONFIRMADA: (
        "Los documentos oficiales consultados respaldan esta afirmación. "
        "Revisa igualmente los fragmentos citados: el respaldo puede depender "
        "del contexto completo del documento."
    ),
    CONTRADICHA: (
        "Los documentos oficiales consultados dicen algo distinto de lo que "
        "afirma el enunciado. Esto no es un juicio sobre la intención de quien "
        "lo dijo: es lo que consta en la documentación."
    ),
    PARCIAL: (
        "Los documentos respaldan una parte de la afirmación, pero no toda, o "
        "lo hacen con matices importantes. Conviene leer los fragmentos."
    ),
    INSUFICIENTE: (
        "Se han encontrado documentos relacionados, pero no permiten confirmar "
        "ni descartar la afirmación. En algunos casos los propios documentos "
        "apuntan en direcciones distintas."
    ),
    SIN_EVIDENCIA: (
        "No se han encontrado documentos oficiales suficientes sobre este "
        "asunto entre los recopilados hasta ahora.\n\n"
        "IMPORTANTE: esto NO significa que la afirmación sea falsa. Significa "
        "únicamente que Política 360 no dispone de documentación para "
        "valorarla. La recopilación todavía cubre un periodo limitado y no "
        "incluye todas las fuentes previstas."
    ),
}

# Mínimo de fragmentos para intentar valorar algo. Con menos, cualquier
# conclusión sería una corazonada disfrazada de análisis.
MINIMO_FRAGMENTOS = 3


@dataclass
class Evaluacion:
    """Qué dice UN fragmento concreto sobre la afirmación."""
    fragmento: Fragmento
    postura: str  # 'apoya' | 'contradice' | 'neutral'
    motivo: str = ""


MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre")
TRIMESTRES = ("1.er", "2.º", "3.er", "4.º")


def _periodo_legible(periodo: str, periodicidad: str | None) -> str:
    """'2026-07-01' + trimestral -> '3.er trimestre de 2026'.

    Una fecha en crudo obliga al lector a traducirla mentalmente, y en un
    veredicto sobre una afirmación eso es pedir demasiado.
    """
    try:
        anyo, mes, _ = (int(x) for x in periodo.split("-"))
    except (ValueError, AttributeError):
        return periodo
    # El artículo va dentro para que la frase quede natural: "en el 3.er
    # trimestre de 2026", pero "en noviembre de 2026".
    if periodicidad == "trimestral":
        return f"el {TRIMESTRES[(mes - 1) // 3]} trimestre de {anyo}"
    if periodicidad == "mensual":
        return f"{MESES[mes - 1]} de {anyo}"
    # La población se publica referida a una fecha concreta, no a un periodo.
    dia = int(periodo.split("-")[2])
    return f"los datos a {dia} de {MESES[mes - 1]} de {anyo}"


def _formatear(valor: float, unidad: str | None) -> str:
    if unidad == "Porcentaje":
        return f"{valor:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " %"
    if abs(valor) >= 1000:
        return f"{valor:,.0f}".replace(",", ".")
    return f"{valor:.2f}".rstrip("0").rstrip(".").replace(".", ",")


@dataclass
class Resultado:
    veredicto: str
    etiqueta: str
    explicacion: str
    afirmacion: str
    evaluaciones: list[Evaluacion] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def apoyos(self) -> list[Evaluacion]:
        return [e for e in self.evaluaciones if e.postura == "apoya"]

    @property
    def contradicciones(self) -> list[Evaluacion]:
        return [e for e in self.evaluaciones if e.postura == "contradice"]

    def documentos(self) -> list[dict]:
        vistos: dict[str, dict] = {}
        for e in self.evaluaciones:
            f = e.fragmento
            if f.identificador not in vistos:
                vistos[f.identificador] = {
                    "identificador": f.identificador,
                    "titulo": f.titulo,
                    "url": f.url_original,
                    "fuente": f.fuente,
                    "fecha": f.fecha_publicacion,
                    "postura": e.postura,
                }
        return list(vistos.values())


# ---------------------------------------------------------------------------
# La decisión: reglas explícitas, sin modelo de por medio
# ---------------------------------------------------------------------------

def decidir_veredicto(evaluaciones: list[Evaluacion],
                      minimo: int = MINIMO_FRAGMENTOS) -> str:
    """Calcula el veredicto a partir de las posturas de cada fragmento.

    Función pura y probada: es el criterio del verificador, escrito de forma
    que cualquiera pueda leerlo y discutirlo.
    """
    if len(evaluaciones) < minimo:
        return SIN_EVIDENCIA

    apoyos = sum(1 for e in evaluaciones if e.postura == "apoya")
    contras = sum(1 for e in evaluaciones if e.postura == "contradice")

    # Ningún fragmento se moja: hay documentos del tema, pero no dicen nada
    # concluyente sobre la afirmación.
    if apoyos == 0 and contras == 0:
        return INSUFICIENTE

    # Los documentos se contradicen entre sí. No nos corresponde arbitrar:
    # se muestran ambos lados y se dice que no permite concluir.
    if apoyos and contras:
        return INSUFICIENTE

    if contras:
        # Una sola contradicción aislada no basta para declarar algo
        # contradicho: puede ser un fragmento mal recuperado.
        return CONTRADICHA if contras >= 2 else INSUFICIENTE

    # Solo apoyos. Si son pocos frente al total, el respaldo es parcial.
    return CONFIRMADA if apoyos >= 2 else PARCIAL


# ---------------------------------------------------------------------------
# Clasificación de cada fragmento (esta parte sí usa el modelo)
# ---------------------------------------------------------------------------

INSTRUCCIONES_CLASIFICAR = """\
Eres un clasificador documental. Te doy una AFIRMACIÓN y un FRAGMENTO de un \
documento oficial español.

Tu única tarea es decir qué relación tiene el fragmento con la afirmación:

  "apoya"      — el fragmento respalda lo que dice la afirmación
  "contradice" — el fragmento dice lo contrario
  "neutral"    — el fragmento no permite decidir

REGLAS:
- Si tienes dudas, responde "neutral". Es la respuesta segura.
- Juzga SOLO por el fragmento. No uses nada que creas saber por tu cuenta.
- Que el fragmento hable del mismo tema no significa que apoye la afirmación.
- No valores si la afirmación es buena, mala, justa o injusta.

Responde ÚNICAMENTE con un objeto JSON, sin nada más:
{"postura": "apoya|contradice|neutral", "motivo": "una frase breve"}
"""


def _clasificar(afirmacion: str, fragmento: Fragmento, modelo: str) -> Evaluacion:
    peticion = {
        "model": modelo,
        "prompt": (
            f"{INSTRUCCIONES_CLASIFICAR}\n\n"
            f"AFIRMACIÓN: {afirmacion}\n\n"
            f"FRAGMENTO (de {fragmento.identificador}):\n{fragmento.texto}\n\n"
            f"JSON:"
        ),
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.0},
    }
    try:
        r = requests.post(f"{config.OLLAMA_URL}/api/generate", json=peticion,
                          timeout=180)
        r.raise_for_status()
        bruto = (r.json().get("response") or "").strip()
    except requests.RequestException:
        return Evaluacion(fragmento, "neutral", "no se pudo clasificar")

    postura, motivo = "neutral", ""
    try:
        datos = json.loads(bruto)
        candidata = str(datos.get("postura", "")).lower().strip()
        if candidata in ("apoya", "contradice", "neutral"):
            postura = candidata
        motivo = str(datos.get("motivo", ""))[:300]
    except (ValueError, AttributeError):
        # Si el modelo no devuelve JSON válido, se intenta leer la palabra;
        # y ante cualquier duda, 'neutral'. Nunca se asume 'contradice' por
        # descarte: eso convertiría un fallo técnico en una acusación.
        texto = bruto.lower()
        if re.search(r"\bcontradice\b", texto):
            postura = "contradice"
        elif re.search(r"\bapoya\b", texto):
            postura = "apoya"
        motivo = "respuesta del modelo no estructurada"

    return Evaluacion(fragmento, postura, motivo)


# ---------------------------------------------------------------------------

def _verificar_con_datos(afirmacion: str) -> Resultado | None:
    """Intenta resolver la afirmación comparando cifras, sin modelo.

    Se hace ANTES de recurrir al modelo de lenguaje porque es más fiable:
    comparar dos números da siempre el mismo resultado y se puede explicar
    entero. Si la afirmación no es de ese tipo, devuelve None.
    """
    from ..verificador_datos import comprobar

    try:
        resultado = comprobar(afirmacion)
    except Exception:  # noqa: BLE001
        return None
    if resultado is None:
        return None

    afirmado = _formatear(resultado.afirmado, resultado.unidad)
    oficial = _formatear(resultado.oficial, resultado.unidad)
    donde = ("" if resultado.territorio == "España"
             else f" en {resultado.territorio}")

    comun = (
        f"Dato oficial: {resultado.etiqueta}{donde} es de {oficial} "
        f"según {resultado.fuente}, en "
        f"{_periodo_legible(resultado.periodo, resultado.periodicidad)}.\n\n"
        f"La afirmación dice {afirmado}."
    )

    if resultado.coincide:
        veredicto = CONFIRMADA
        explicacion = (
            f"{comun}\n\nLas dos cifras coinciden dentro del margen propio "
            f"de la precisión con que está escrita la afirmación."
        )
    else:
        veredicto = CONTRADICHA
        explicacion = (
            f"{comun}\n\nLas dos cifras no coinciden. Esto compara "
            f"únicamente el número con el último dato publicado: si la "
            f"afirmación se refería a otro periodo, a otro territorio o a "
            f"otra medida, la discrepancia puede deberse a eso y no a un "
            f"error."
        )

    return Resultado(
        veredicto, ETIQUETAS[veredicto], explicacion, afirmacion,
        evaluaciones=[],
        avisos=[f"Comprobado contra los datos de {resultado.fuente}, "
                f"sin intervención del modelo de lenguaje."],
    )


def verificar(afirmacion: str, modelo: str | None = None,
              limite: int = 8) -> Resultado:
    """Busca qué dicen los documentos oficiales sobre una afirmación."""
    modelo = modelo or config.MODELO_GENERACION
    afirmacion = afirmacion.strip()

    if not afirmacion:
        return Resultado(SIN_EVIDENCIA, ETIQUETAS[SIN_EVIDENCIA],
                         "No se ha indicado ninguna afirmación.", afirmacion)

    # Primero, la vía que no necesita modelo ni interpretación.
    por_datos = _verificar_con_datos(afirmacion)
    if por_datos is not None:
        return por_datos

    fragmentos, avisos = recuperar(afirmacion, limite)

    if len(fragmentos) < MINIMO_FRAGMENTOS:
        return Resultado(
            SIN_EVIDENCIA, ETIQUETAS[SIN_EVIDENCIA], EXPLICACIONES[SIN_EVIDENCIA],
            afirmacion,
            evaluaciones=[Evaluacion(f, "neutral") for f in fragmentos],
            avisos=avisos,
        )

    evaluaciones = [_clasificar(afirmacion, f, modelo) for f in fragmentos]

    # Si el modelo no ha podido clasificar nada, no se finge un veredicto.
    if all(e.motivo == "no se pudo clasificar" for e in evaluaciones):
        return Resultado(
            INSUFICIENTE, ETIQUETAS[INSUFICIENTE],
            "No se ha podido analizar la documentación porque el modelo de "
            "lenguaje local (Ollama) no está disponible.\n\n"
            "Abajo tienes los documentos oficiales relacionados con tu "
            "consulta para que los leas tú mismo.",
            afirmacion, evaluaciones=evaluaciones,
            avisos=avisos + ["El asistente de IA no está disponible."],
        )

    veredicto = decidir_veredicto(evaluaciones)
    return Resultado(veredicto, ETIQUETAS[veredicto], EXPLICACIONES[veredicto],
                     afirmacion, evaluaciones=evaluaciones, avisos=avisos)
