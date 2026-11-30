"""Asistente político: responde SOLO a partir de documentos oficiales.

Este módulo existe para que un modelo de lenguaje pueda ayudar a entender
documentación oficial sin convertirse en una fuente de bulos. En política, una
cifra inventada sobre una votación o una ley no es un error simpático: es
desinformación con el sello de una plataforma que presume de rigor.

Tres barreras, en este orden:

  1. Si no se recuperan suficientes documentos relevantes, NO se pregunta al
     modelo. Se responde «no hay evidencia suficiente».
  2. El modelo recibe instrucciones de responder solo con lo que tiene delante
     y de citar siempre.
  3. Después de generar, se comprueba que TODAS las cifras de la respuesta
     aparecen en los documentos recuperados. Si alguna no aparece, la respuesta
     se bloquea.

La tercera barrera es la importante: las dos primeras dependen de que el
modelo obedezca, y los modelos pequeños no siempre obedecen. La tercera no
depende de él.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import requests

from .. import config
from .recuperador import Fragmento, recuperar

# Mínimo de fragmentos relevantes para intentar responder. Con menos, la
# respuesta sería una conjetura con aspecto de respuesta.
MINIMO_FRAGMENTOS = 2

INSTRUCCIONES = """\
Eres el asistente documental de Política 360, una plataforma española de \
información política independiente.

REGLAS QUE NO PUEDES SALTARTE:

1. Responde ÚNICAMENTE con lo que aparece en los documentos que te paso. No \
uses nada que creas saber por tu cuenta.
2. Si los documentos no contienen la respuesta, di exactamente: "Los \
documentos consultados no permiten responder a esta pregunta."
3. No inventes NUNCA cifras, fechas, nombres, votaciones ni artículos. Si una \
cifra no está en los documentos, no la escribas.
4. Cita los documentos por su identificador, así: [BOE-A-2026-24906].
5. Sé neutral. No valores si una norma es buena o mala, ni favorezcas o \
perjudiques a ningún partido, gobierno o institución.
6. Si los documentos se contradicen o están incompletos, dilo abiertamente.
7. Escribe en castellano claro, para alguien sin formación jurídica.
8. Sé breve: tres párrafos como máximo.
"""


@dataclass
class Respuesta:
    estado: str  # 'respondida' | 'sin_evidencia' | 'bloqueada' | 'sin_modelo'
    texto: str
    fragmentos: list[Fragmento]
    avisos: list[str]
    cifras_sin_respaldo: list[str]

    def documentos_citados(self) -> list[dict]:
        """Documentos únicos usados, para enseñarlos bajo la respuesta."""
        vistos: dict[str, dict] = {}
        for f in self.fragmentos:
            if f.identificador not in vistos:
                vistos[f.identificador] = {
                    "identificador": f.identificador,
                    "titulo": f.titulo,
                    "url": f.url_original,
                    "fuente": f.fuente,
                    "fecha": f.fecha_publicacion,
                    "version": f.numero_version,
                }
        return list(vistos.values())


# ---------------------------------------------------------------------------
# Comprobación de cifras
# ---------------------------------------------------------------------------

# Números de dos o más dígitos, con separadores de miles y decimales. Se dejan
# fuera los de un solo dígito: aparecen en enumeraciones ("1.", "2.") y darían
# falsas alarmas constantes.
PATRON_NUMERO = re.compile(r"\d[\d.,]*\d|\d{2,}")


def _normalizar_numero(bruto: str) -> str:
    """Deja el número en una forma comparable.

    '1.034', '1034' y '1 034' deben considerarse el mismo número, y '4,1' debe
    poder compararse con '4.1'.
    """
    limpio = bruto.strip().rstrip(".,")
    # Si hay coma, se asume decimal español: el punto es separador de miles.
    if "," in limpio:
        limpio = limpio.replace(".", "").replace(",", ".")
    else:
        # Sin coma, los puntos pueden ser separadores de miles (1.034) o un
        # decimal (4.1). Si tras el último punto hay 3 dígitos, era de miles.
        partes = limpio.split(".")
        if len(partes) > 1 and all(len(p) == 3 for p in partes[1:]):
            limpio = "".join(partes)
    try:
        valor = float(limpio)
    except ValueError:
        return limpio
    return str(int(valor)) if valor.is_integer() else str(valor)


def _texto_comparable(texto: str) -> set[str]:
    """Todos los números que aparecen en un texto, ya normalizados."""
    return {_normalizar_numero(n) for n in PATRON_NUMERO.findall(texto)}


def cifras_sin_respaldo(respuesta: str, fragmentos: list[Fragmento]) -> list[str]:
    """Cifras de la respuesta que NO aparecen en ningún documento recuperado."""
    respaldadas: set[str] = set()
    for f in fragmentos:
        respaldadas |= _texto_comparable(f.texto)
        respaldadas |= _texto_comparable(f.identificador)
        if f.titulo:
            respaldadas |= _texto_comparable(f.titulo)
        if f.fecha_publicacion:
            respaldadas |= _texto_comparable(f.fecha_publicacion)

    huerfanas: list[str] = []
    for bruto in PATRON_NUMERO.findall(respuesta):
        normalizado = _normalizar_numero(bruto)
        if len(normalizado.replace(".", "")) < 2:
            continue  # un solo dígito: casi siempre una enumeración
        if normalizado not in respaldadas and bruto not in huerfanas:
            huerfanas.append(bruto)
    return huerfanas


# ---------------------------------------------------------------------------
# Generación
# ---------------------------------------------------------------------------

def _montar_contexto(fragmentos: list[Fragmento]) -> str:
    partes = []
    for i, f in enumerate(fragmentos, 1):
        partes.append(
            f"--- DOCUMENTO {i} ---\n"
            f"Identificador: {f.identificador}\n"
            f"Título: {f.titulo or '(sin título)'}\n"
            f"Fuente: {f.fuente}\n"
            f"Fecha de publicación: {f.fecha_publicacion or 'desconocida'}\n"
            f"Texto:\n{f.texto}\n"
        )
    return "\n".join(partes)


def _preguntar_al_modelo(consulta: str, contexto: str, modelo: str) -> str:
    peticion = {
        "model": modelo,
        "prompt": (
            f"{INSTRUCCIONES}\n\n"
            f"DOCUMENTOS OFICIALES RECUPERADOS:\n\n{contexto}\n\n"
            f"PREGUNTA: {consulta}\n\nRESPUESTA:"
        ),
        "stream": False,
        # Temperatura baja: no queremos creatividad, queremos fidelidad.
        "options": {"temperature": 0.1},
    }
    r = requests.post(f"{config.OLLAMA_URL}/api/generate", json=peticion,
                      timeout=300)
    r.raise_for_status()
    return (r.json().get("response") or "").strip()


def preguntar(consulta: str, modelo: str | None = None,
              limite: int = 6) -> Respuesta:
    """Responde a una pregunta usando solo documentación oficial."""
    modelo = modelo or config.MODELO_GENERACION
    fragmentos, avisos = recuperar(consulta, limite)

    # Barrera 1: sin documentos suficientes, no se pregunta al modelo.
    if len(fragmentos) < MINIMO_FRAGMENTOS:
        return Respuesta(
            estado="sin_evidencia",
            texto=(
                "No hay evidencia suficiente para responder a esta pregunta.\n\n"
                "Entre los documentos oficiales recopilados hasta ahora no se "
                "han encontrado los necesarios. Esto NO significa que la "
                "respuesta no exista ni que la afirmación sea falsa: significa "
                "únicamente que Política 360 todavía no dispone de la "
                "documentación que permitiría responder."
            ),
            fragmentos=fragmentos,
            avisos=avisos,
            cifras_sin_respaldo=[],
        )

    contexto = _montar_contexto(fragmentos)

    try:
        texto = _preguntar_al_modelo(consulta, contexto, modelo)
    except requests.RequestException as e:
        return Respuesta(
            estado="sin_modelo",
            texto=(
                "El asistente no está disponible porque no se puede contactar "
                "con el modelo de lenguaje local (Ollama).\n\n"
                "Aun así, abajo tienes los documentos oficiales que coinciden "
                "con tu consulta: puedes leerlos directamente."
            ),
            fragmentos=fragmentos,
            avisos=avisos + [str(e)],
            cifras_sin_respaldo=[],
        )

    # Barrera 3: ninguna cifra puede salir de la nada.
    huerfanas = cifras_sin_respaldo(texto, fragmentos)
    if huerfanas:
        return Respuesta(
            estado="bloqueada",
            texto=(
                "La respuesta generada se ha bloqueado por seguridad.\n\n"
                "El sistema ha detectado cifras que no aparecen en los "
                "documentos oficiales consultados, lo que indica que el modelo "
                "las ha podido inventar. Política 360 prefiere no responder "
                "antes que dar un dato que no puede respaldar.\n\n"
                "Abajo tienes los documentos encontrados para que los consultes "
                "directamente."
            ),
            fragmentos=fragmentos,
            avisos=avisos,
            cifras_sin_respaldo=huerfanas,
        )

    return Respuesta(
        estado="respondida",
        texto=texto,
        fragmentos=fragmentos,
        avisos=avisos,
        cifras_sin_respaldo=[],
    )
