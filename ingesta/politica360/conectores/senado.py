"""Conector del Senado.

CÓMO PUBLICA SUS DATOS
----------------------
El Senado no tiene una API documentada, pero sí un punto de descarga que usa
su propia web y que no aparece en la parte visible de su catálogo:

    https://www.senado.es/web/ficopendataservlet?legis=15&tipoFich=6

`ficopendataservlet` = fichero + opendata + servlet. Se localizó rastreando
el HTML de su página de votaciones, donde aparece incrustado.

Parámetros:
    legis     número de legislatura (15 es la actual)
    tipoFich  qué información se pide (ver TIPOS más abajo)
    tipoEx    tipo de expediente, solo para los ficheros que lo necesitan
    numEx     número de expediente, con ceros a la izquierda

Todo lo de TIPOS está comprobado contra el servidor real el 30/11/2026 desde
una conexión doméstica. Los tipos 1, 2 y 11 existen pero devuelven 0 bytes.

CONDICIONES DE USO
------------------
Su robots.txt permite /web/ficopendataservlet, /legis15/, /opendata/ y
/contratos/. En cambio su página de condiciones de reutilización devuelve un
error 500 de su propio servidor, así que NO se han podido leer. Mientras
sigan sin poder leerse, se aplica la misma prudencia que con el Congreso:
citar fuente y fecha de actualización, y no alterar el contenido.

ACCESO
------
Su web rechaza las peticiones que llegan desde servidores en la nube. No se
intenta esquivar: desde una conexión doméstica funciona con normalidad.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import date, datetime
from typing import Any


from .. import db
from .base import Conector, ErrorFuente

BASE = "https://www.senado.es"
SERVLET = f"{BASE}/web/ficopendataservlet"
LEGISLATURA_ACTUAL = 15

# Qué entrega cada tipo de fichero. La etiqueta raíz sirve para comprobar que
# nos han dado lo que pedíamos y no otra cosa.
TIPOS: dict[int, dict] = {
    3: {"clave": "ficha_expediente", "raiz": "fichaExpediente",
        "nombre": "Ficha de expediente", "necesita_expediente": True},
    4: {"clave": "grupos_partidos", "raiz": "GruposYpartidos",
        "nombre": "Grupos parlamentarios y partidos"},
    5: {"clave": "organigrama", "raiz": "Organigrama",
        "nombre": "Organigrama del Senado"},
    6: {"clave": "legislatura", "raiz": "legislatura",
        "nombre": "Legislatura y senadores"},
    10: {"clave": "senadores_historico", "raiz": "senadores1977",
         "nombre": "Senadores desde 1977"},
    12: {"clave": "votaciones_iniciativa", "raiz": "iniciativaVotaciones",
         "nombre": "Votaciones de una iniciativa", "necesita_expediente": True},
    13: {"clave": "sesion_plenaria", "raiz": "sesionPlenaria",
         "nombre": "Sesión plenaria", "necesita_expediente": True},
    14: {"clave": "sesiones_plenarias", "raiz": "listaSesionesPlenarias",
         "nombre": "Lista de sesiones plenarias"},
    20: {"clave": "hemiciclo", "raiz": "hemiciclo",
         "nombre": "Distribución de escaños"},
}

# Los que se pueden pedir sin indicar expediente: son el grueso del conector.
TIPOS_GLOBALES = [4, 5, 6, 14, 20, 10]


def _texto(nodo: ET.Element | None) -> str | None:
    """Texto de un nodo, ya venga suelto o dentro de CDATA."""
    if nodo is None or nodo.text is None:
        return None
    limpio = nodo.text.strip()
    return limpio or None


def _a_diccionario(nodo: ET.Element) -> dict:
    """Convierte un nodo XML en diccionario, sin perder nada.

    Se hace así, de forma genérica, porque no conocemos de antemano todos los
    campos que trae cada registro del Senado. Mejor recogerlos todos y
    quedarnos luego con los que entendamos, que decidir hoy una lista fija y
    tirar en silencio lo que no esté en ella.
    """
    salida: dict[str, Any] = dict(nodo.attrib)
    # Hace falta recordar qué etiquetas se han repetido: sin esto, un valor
    # que de por sí ya es una lista se confundiría con una etiqueta repetida,
    # y los dos <senador> de un fichero acababan mezclados en una sola lista
    # con los campos sueltos de ambos.
    repetidas: set[str] = set()

    for hijo in nodo:
        valor = _a_diccionario(hijo) if len(hijo) else _texto(hijo)

        if hijo.tag not in salida:
            salida[hijo.tag] = valor
            continue

        if hijo.tag not in repetidas:
            salida[hijo.tag] = [salida[hijo.tag]]
            repetidas.add(hijo.tag)
        salida[hijo.tag].append(valor)

    return salida


def _buscar_campo(registro: dict, *patrones: str) -> str | None:
    """Busca un valor en el registro sin depender de adivinar el nombre exacto.

    Primero prueba coincidencia exacta con los nombres que conocemos; si no
    hay suerte, busca cualquier campo cuyo nombre CONTENGA el patrón. Se hizo
    así después de que el conector trajera 292 senadores y ningún grupo
    parlamentario: el Senado no documenta sus campos, y una lista fija de
    nombres probables falla en silencio.

    Se descartan los valores que parecen fechas, para que un campo como
    `fechaAltaGrupo` no se cuele como si fuera el nombre del grupo.
    """
    def utilizable(valor: object) -> str | None:
        if not isinstance(valor, str):
            return None
        limpio = valor.strip()
        if not limpio or _fecha_es(limpio) is not None:
            return None
        return limpio

    for patron in patrones:
        valor = utilizable(registro.get(patron))
        if valor:
            return valor

    for patron in patrones:
        for clave, valor in registro.items():
            if patron.lower() in str(clave).lower():
                utilizado = utilizable(valor)
                if utilizado:
                    return utilizado
    return None


def _fecha_es(texto: str | None) -> date | None:
    """Convierte 'DD/MM/AAAA' en fecha. Devuelve None si no lo es."""
    if not isinstance(texto, str):
        return None
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def _fecha_informe(texto: str | None) -> datetime | None:
    """Convierte la marca del hemiciclo: '30/11/26 10:26:37,092058000 +01:00'."""
    if not texto:
        return None
    try:
        return datetime.strptime(texto.strip()[:17], "%d/%m/%y %H:%M:%S")
    except ValueError:
        return None


class ConectorSenado(Conector):
    codigo = "senado"
    nombre = "Senado"
    organismo = "Senado de España"
    url_base = BASE
    licencia = "Sin determinar"
    condiciones_reutilizacion = (
        "El Senado no ha podido facilitar sus condiciones: la página que las "
        "recoge devuelve un error de su propio servidor. Mientras tanto se "
        "cita siempre la fuente y la fecha de actualización, y no se altera "
        "el contenido."
    )
    url_condiciones = (f"{BASE}/web/relacionesciudadanos/datosabiertos/"
                       f"catalogodatos/reutilizacion/index.html")

    def __init__(self) -> None:
        super().__init__()
        # Código de grupo -> nombre, que se rellena al leer tipoFich=4. El
        # fichero de senadores solo trae el código, así que sin este mapa la
        # web mostraría "801" en lugar del nombre del grupo.
        self.nombres_de_grupo: dict[str, str] = {}

    # -- Descarga -----------------------------------------------------------

    def descargar(self, tipo_fich: int, *, legislatura: int = LEGISLATURA_ACTUAL,
                  tipo_ex: int | None = None,
                  num_ex: str | None = None) -> tuple[bytes, ET.Element]:
        """Pide un fichero al servlet y comprueba que es el que tocaba."""
        definicion = TIPOS.get(tipo_fich)
        if definicion is None:
            raise ErrorFuente(f"Tipo de fichero desconocido: {tipo_fich}")

        parametros = {"legis": legislatura, "tipoFich": tipo_fich}
        if definicion.get("necesita_expediente"):
            if tipo_ex is None or num_ex is None:
                raise ErrorFuente(
                    f"El tipo {tipo_fich} ({definicion['nombre']}) necesita "
                    f"tipo y número de expediente.")
            parametros.update({"tipoEx": tipo_ex, "numEx": num_ex})

        respuesta = self.pedir(SERVLET, params=parametros)
        bruto = respuesta.content

        if not bruto.strip():
            raise ErrorFuente(
                f"El Senado devolvió un fichero vacío para tipoFich="
                f"{tipo_fich}. Ese tipo puede no estar disponible.")

        try:
            raiz = ET.fromstring(bruto)
        except ET.ParseError as e:
            raise ErrorFuente(
                f"La respuesta para tipoFich={tipo_fich} no es XML válido: {e}"
            ) from e

        esperada = definicion["raiz"]
        if raiz.tag != esperada:
            # Fallo ruidoso: si nos devuelven otra cosa (una página de error,
            # por ejemplo), es mejor enterarse que guardar basura.
            raise ErrorFuente(
                f"Se pidió {definicion['nombre']} (se esperaba <{esperada}>) "
                f"y llegó <{raiz.tag}>. El servlet puede haber cambiado.")

        return bruto, raiz

    # -- Grupos parlamentarios ---------------------------------------------

    def guardar_grupos(self, con: Any, fuente_id: int,
                       raiz: ET.Element, cuenta: dict) -> dict[str, str]:
        """Guarda los grupos y devuelve el mapa código -> nombre.

        Hace falta porque el fichero de senadores (tipoFich=6) solo trae el
        CÓDIGO del grupo (801, 800...). Sin cruzarlo con este, la web
        mostraba "801" donde debería poner el nombre del grupo.
        """
        mapa: dict[str, str] = {}

        for nodo in raiz.findall(".//Grupo"):
            registro = _a_diccionario(nodo)
            # Los datos pueden venir sueltos o dentro de <datosCabecera>.
            cabecera = registro.get("datosCabecera")
            datos = cabecera if isinstance(cabecera, dict) else registro

            codigo = _buscar_campo(datos, "codigo", "id")
            nombre = _buscar_campo(datos, "nombre", "denominacion", "descripcion")
            if not codigo or not nombre:
                continue
            mapa[str(codigo)] = nombre

            # Puede existir ya con el código como nombre, de una pasada
            # anterior a esta corrección: se busca por ambas vías.
            grupo = db.uno(con, """
                SELECT id FROM grupo_parlamentario
                 WHERE camara='senado' AND (siglas=%s OR nombre=%s OR nombre=%s)
                 LIMIT 1
            """, (str(codigo), nombre, str(codigo)))

            if grupo is None:
                db.ejecutar(con, """
                    INSERT INTO grupo_parlamentario (camara, nombre, siglas)
                    VALUES ('senado', %s, %s)
                """, (nombre, str(codigo)))
            else:
                db.ejecutar(con, """
                    UPDATE grupo_parlamentario SET nombre=%s, siglas=%s
                     WHERE id=%s
                """, (nombre, str(codigo), grupo["id"]))

        self._guardar_partidos(con, raiz, cuenta)

        con.commit()
        if not mapa:
            self.avisos.append(
                "El fichero de grupos no trajo ningún código con su nombre. "
                "Los senadores quedarán con el código del grupo.")
            cuenta["errores"] += 1
        return mapa

    def _guardar_partidos(self, con: Any, raiz: ET.Element,
                          cuenta: dict) -> None:
        """Guarda los partidos, que NO son lo mismo que los grupos.

        Un grupo parlamentario puede reunir a varios partidos: el Grupo
        Plural del Senado agrupa a Junts, Coalición Canaria, AHI y BNG.
        Mezclarlos daría una foto falsa de quién representa a quién, así que
        se guardan por separado.

        El fichero se llama "GruposYpartidos", pero no está documentado cómo
        marca unos y otros. Se buscan nodos cuya etiqueta hable de partido o
        de formación, y si no aparece ninguno se deja constancia en vez de
        dar por hecho que no los hay.
        """
        nodos: list[ET.Element] = []
        for elemento in raiz.iter():
            # El nodo raíz se llama "GruposYpartidos" y CONTIENE la palabra
            # "partidos", así que buscar por "contiene" lo colaba como si
            # fuera un partido, y de paso impedía que saltara el aviso de
            # que no hay ninguno. Se compara por el principio de la etiqueta
            # y se excluye la raíz.
            if elemento is raiz:
                continue
            if elemento.tag.lower().startswith(("partido", "formacion")):
                nodos.append(elemento)

        if not nodos:
            self.avisos.append(
                "El fichero de grupos y partidos no contiene ningún nodo de "
                "partido reconocible. Solo se han guardado los grupos "
                f"parlamentarios. Etiquetas presentes: "
                f"{sorted({e.tag for e in raiz.iter()})[:12]}")
            return

        guardados = 0
        for nodo in nodos:
            registro = _a_diccionario(nodo)
            cabecera = registro.get("datosCabecera")
            datos = cabecera if isinstance(cabecera, dict) else registro

            nombre = _buscar_campo(datos, "nombre", "denominacion",
                                   "descripcion")
            if not nombre:
                # A veces el nombre es el propio texto del nodo.
                nombre = _texto(nodo)
            if not nombre:
                continue

            siglas = _buscar_campo(datos, "siglas", "acronimo", "abreviatura")
            # Las siglas son únicas en la tabla; sin ellas se usa el nombre
            # recortado, que es lo único estable que tenemos.
            clave = (siglas or nombre)[:60]

            existe = db.uno(con, "SELECT id FROM partido WHERE siglas=%s",
                            (clave,))
            if existe is None:
                db.ejecutar(con, """
                    INSERT INTO partido (nombre, siglas, metadatos)
                    VALUES (%s,%s,%s)
                """, (nombre, clave,
                      json.dumps({"origen": "senado", **registro},
                                 ensure_ascii=False, default=str)))
                guardados += 1

        if guardados:
            cuenta["nuevos"] = cuenta.get("nuevos", 0) + guardados

    # -- Normalización de senadores ----------------------------------------

    def guardar_senadores(self, con: Any, fuente_id: int,
                          raiz: ET.Element, cuenta: dict) -> None:
        """Vuelca los senadores de la legislatura en personas y cargos.

        Los nombres de los campos internos del Senado no están documentados,
        así que se buscan por varias etiquetas posibles y se guarda el
        registro completo en metadatos. Si no se encuentra el nombre, se
        avisa en lugar de inventarlo.
        """
        senadores = raiz.findall(".//senador")
        if not senadores:
            self.avisos.append(
                "El fichero de legislatura no contiene ningún <senador>. "
                "Puede que hayan cambiado la estructura.")
            cuenta["errores"] += 1
            return

        sin_grupo = 0
        campos_vistos: set[str] = set()

        for nodo in senadores:
            registro = _a_diccionario(nodo)
            campos_vistos.update(str(c) for c in registro)

            nombre = _buscar_campo(registro, "nombre", "NOMBRE")
            apellidos = _buscar_campo(registro, "apellidos", "APELLIDOS")

            if not (nombre or apellidos):
                cuenta["errores"] += 1
                self.avisos.append(
                    f"Un senador llegó sin nombre reconocible. "
                    f"Campos presentes: {sorted(registro)[:8]}")
                continue

            completo = " ".join(x for x in (nombre, apellidos) if x).strip()
            # El Senado tampoco da un identificador propio; se usa el nombre,
            # con la misma limitación que en el Congreso ante homónimos.
            identificador = next(
                (str(registro[c]) for c in ("codigo", "id", "idSenador")
                 if registro.get(c)), completo)

            persona = db.uno(con, """
                SELECT id FROM persona
                 WHERE fuente_id=%s AND identificador_origen=%s
            """, (fuente_id, identificador))

            metadatos = json.dumps(registro, ensure_ascii=False, default=str)

            if persona is None:
                persona = db.uno(con, """
                    INSERT INTO persona (fuente_id, identificador_origen, nombre,
                                         apellidos, nombre_completo, metadatos)
                    VALUES (%s,%s,%s,%s,%s,%s) RETURNING id
                """, (fuente_id, identificador, nombre or "", apellidos or "",
                      completo, metadatos))
                cuenta["nuevos"] += 1
            else:
                db.ejecutar(con, """
                    UPDATE persona SET nombre=%s, apellidos=%s,
                           nombre_completo=%s, metadatos=%s WHERE id=%s
                """, (nombre or "", apellidos or "", completo, metadatos,
                      persona["id"]))
                cuenta["sin_cambios"] += 1

            grupo_nombre = _buscar_campo(registro, "grupo", "Grupo", "GRUPO")
            # El fichero de senadores trae el código; el nombre está en el de
            # grupos. Si lo que llega es un número, se traduce.
            if grupo_nombre and grupo_nombre.strip().isdigit():
                codigo = grupo_nombre.strip()
                grupo_nombre = self.nombres_de_grupo.get(codigo, codigo)

            grupo_id = None
            if grupo_nombre:
                grupo = db.uno(con, """
                    SELECT id FROM grupo_parlamentario
                     WHERE camara='senado' AND (nombre=%s OR siglas=%s)
                     LIMIT 1
                """, (grupo_nombre, grupo_nombre))
                if grupo is None:
                    grupo = db.uno(con, """
                        INSERT INTO grupo_parlamentario (camara, nombre)
                        VALUES ('senado', %s) RETURNING id
                    """, (grupo_nombre,))
                grupo_id = grupo["id"]
            else:
                sin_grupo += 1

            circunscripcion = _buscar_campo(
                registro, "circunscripcion", "provincia", "territorio",
                "procedencia")

            ya = db.uno(con, """
                SELECT id FROM cargo
                 WHERE persona_id=%s AND camara='senado'
                   AND denominacion='Senador/a'
            """, (persona["id"],))
            if ya is None:
                db.ejecutar(con, """
                    INSERT INTO cargo (persona_id, grupo_id, camara,
                                       denominacion, circunscripcion)
                    VALUES (%s,%s,'senado','Senador/a',%s)
                """, (persona["id"], grupo_id, circunscripcion))
            else:
                # Al reejecutar, se completa lo que faltara la vez anterior.
                db.ejecutar(con, """
                    UPDATE cargo SET grupo_id=COALESCE(%s, grupo_id),
                           circunscripcion=COALESCE(%s, circunscripcion)
                     WHERE id=%s
                """, (grupo_id, circunscripcion, ya["id"]))

        # Fallo ruidoso: que NINGÚN senador tenga grupo significa que el campo
        # se llama de otra forma, no que el Senado no tenga grupos.
        if sin_grupo == len(senadores) and senadores:
            self.avisos.append(
                f"Ninguno de los {len(senadores)} senadores traía grupo "
                f"parlamentario reconocible. Campos disponibles: "
                f"{sorted(campos_vistos)}")
            cuenta["errores"] += 1
        elif sin_grupo:
            self.avisos.append(
                f"{sin_grupo} de {len(senadores)} senadores sin grupo.")

        con.commit()

    # -- Punto de entrada ---------------------------------------------------

    def recopilar(self, con: Any, fuente_id: int,
                  ejecucion_id: int, *, legislatura: int = LEGISLATURA_ACTUAL,
                  tipos: list[int] | None = None, **_: Any) -> dict:
        cuenta = {"examinados": 0, "nuevos": 0, "modificados": 0,
                  "sin_cambios": 0, "errores": 0}

        elegidos = tipos or TIPOS_GLOBALES

        for tipo_fich in elegidos:
            definicion = TIPOS.get(tipo_fich)
            if definicion is None:
                self.avisos.append(f"Tipo desconocido: {tipo_fich}")
                cuenta["errores"] += 1
                continue
            if definicion.get("necesita_expediente"):
                self.avisos.append(
                    f"{definicion['nombre']} necesita un expediente concreto; "
                    f"se omite en la recopilación general.")
                continue

            cuenta["examinados"] += 1
            try:
                bruto, raiz = self.descargar(tipo_fich, legislatura=legislatura)
            except ErrorFuente as e:
                cuenta["errores"] += 1
                self.avisos.append(f"{definicion['nombre']}: {e}")
                continue

            actualizacion = _fecha_informe(raiz.get("fecha_informe"))

            resultado = self.guardar_documento(
                con, fuente_id=fuente_id, ejecucion_id=ejecucion_id,
                identificador=f"SENADO-L{legislatura}-{definicion['clave']}",
                tipo=f"datos_{definicion['clave']}",
                titulo=f"{definicion['nombre']} — Senado, legislatura "
                       f"{legislatura}",
                url_original=(f"{SERVLET}?legis={legislatura}&"
                              f"tipoFich={tipo_fich}"),
                contenido=bruto,
                fecha_publicacion=(actualizacion.date() if actualizacion
                                   else date.today()),
                fecha_actualizacion_origen=actualizacion,
                metadatos={"tipo_fich": tipo_fich, "raiz": raiz.tag,
                           "legislatura": legislatura,
                           "n_elementos": len(list(raiz))},
            )
            clave = "nuevos" if resultado == "nuevo" else resultado
            cuenta[clave] = cuenta.get(clave, 0) + 1

            if tipo_fich == 4:
                self.nombres_de_grupo = self.guardar_grupos(
                    con, fuente_id, raiz, cuenta)
            elif tipo_fich == 6:
                if not self.nombres_de_grupo:
                    self.avisos.append(
                        "Se leyeron los senadores sin haber leído antes los "
                        "grupos: quedarán con el código en vez del nombre.")
                self.guardar_senadores(con, fuente_id, raiz, cuenta)

        return cuenta
