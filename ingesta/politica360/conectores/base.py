"""Conector base: lógica común a todas las fuentes oficiales.

Aquí vive la parte que hace que Política 360 sea trazable:

  * cada pasada queda registrada (cuándo, qué se miró, qué falló)
  * cada documento guarda su enlace original y sus fechas
  * cada cambio en la fuente genera una VERSIÓN NUEVA, nunca pisa la anterior
  * se guarda copia literal del fichero descargado

Un conector concreto (BOE, INE...) solo tiene que saber hablar con su fuente
y llamar a `guardar_documento`. Todo lo demás es igual para todos.
"""
from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from datetime import date, datetime
from pathlib import Path
from typing import Any

import requests

from .. import config, db


class ErrorFuente(Exception):
    """La fuente oficial no respondió como esperábamos.

    Se lanza en vez de guardar datos dudosos: más vale un fallo visible que
    un dato silenciosamente corrupto (riesgo R9).
    """


class Conector(ABC):
    # Identidad de la fuente. Lo rellena cada conector concreto.
    codigo: str
    nombre: str
    organismo: str
    url_base: str
    licencia: str | None = None
    condiciones_reutilizacion: str | None = None
    url_condiciones: str | None = None

    def __init__(self, silencioso: bool = False) -> None:
        # Sin esto, una recopilación de varios días pasa media hora sin dar
        # señales de vida y no hay forma de distinguir "va lento" de "se ha
        # colgado". En GitHub Actions se silencia para no llenar el registro.
        self.silencioso = silencioso
        self.sesion = requests.Session()
        self.sesion.headers["User-Agent"] = config.USER_AGENT
        self._ultima_peticion = 0.0
        self.avisos: list[str] = []

    def informar(self, texto: str, fin: str = "\n") -> None:
        """Escribe el avance en pantalla, al momento."""
        if not self.silencioso:
            print(texto, end=fin, flush=True)

    # -- Red ---------------------------------------------------------------

    def pedir(self, url: str, *, json_esperado: bool = False,
              params: dict | None = None) -> requests.Response:
        """Petición HTTP educada: se identifica y respeta una pausa."""
        espera = config.PAUSA_ENTRE_PETICIONES - (time.time() - self._ultima_peticion)
        if espera > 0:
            time.sleep(espera)

        cabeceras = {"Accept": "application/json"} if json_esperado else {}
        try:
            r = self.sesion.get(url, params=params, headers=cabeceras,
                                timeout=config.TIMEOUT)
        except requests.RequestException as e:
            raise ErrorFuente(f"No se pudo conectar con {url}: {e}") from e
        finally:
            self._ultima_peticion = time.time()

        if r.status_code == 403:
            raise ErrorFuente(
                f"{url} devolvió 403 (acceso denegado). La fuente bloquea el "
                f"acceso automatizado desde esta máquina. No se intenta "
                f"esquivar: ver riesgo R1 del documento de arquitectura."
            )
        if r.status_code == 404:
            raise ErrorFuente(f"{url} no existe (404).")
        if r.status_code != 200:
            raise ErrorFuente(f"{url} devolvió HTTP {r.status_code}.")
        return r

    def pedir_json(self, url: str, params: dict | None = None) -> Any:
        r = self.pedir(url, json_esperado=True, params=params)
        try:
            return r.json()
        except ValueError as e:
            raise ErrorFuente(
                f"{url} no devolvió JSON válido (empieza por: {r.text[:120]!r})"
            ) from e

    # -- Registro de la fuente y de la ejecución ---------------------------

    def asegurar_fuente(self, con: Any) -> int:
        fila = db.uno(con, "SELECT id FROM fuente WHERE codigo = %s", (self.codigo,))
        if fila:
            db.ejecutar(con, """
                UPDATE fuente SET nombre=%s, organismo=%s, url_base=%s,
                       licencia=%s, condiciones_reutilizacion=%s, url_condiciones=%s
                 WHERE id=%s
            """, (self.nombre, self.organismo, self.url_base, self.licencia,
                  self.condiciones_reutilizacion, self.url_condiciones, fila["id"]))
            return fila["id"]

        nueva = db.uno(con, """
            INSERT INTO fuente (codigo,nombre,organismo,url_base,licencia,
                                condiciones_reutilizacion,url_condiciones)
            VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (self.codigo, self.nombre, self.organismo, self.url_base,
              self.licencia, self.condiciones_reutilizacion, self.url_condiciones))
        return nueva["id"]

    def abrir_ejecucion(self, con: Any, fuente_id: int,
                        parametros: dict) -> int:
        fila = db.uno(con, """
            INSERT INTO ejecucion_ingesta (fuente_id, conector, parametros)
            VALUES (%s,%s,%s) RETURNING id
        """, (fuente_id, self.codigo, json.dumps(parametros, default=str)))
        con.commit()
        return fila["id"]

    def cerrar_ejecucion(self, con: Any, ejecucion_id: int,
                         fuente_id: int, estado: str, cuenta: dict,
                         mensaje_error: str | None = None) -> None:
        db.ejecutar(con, """
            UPDATE ejecucion_ingesta
               SET fin=now(), estado=%s, n_examinados=%s, n_nuevos=%s,
                   n_modificados=%s, n_sin_cambios=%s, n_errores=%s,
                   mensaje_error=%s, avisos=%s
             WHERE id=%s
        """, (estado, cuenta.get("examinados", 0), cuenta.get("nuevos", 0),
              cuenta.get("modificados", 0), cuenta.get("sin_cambios", 0),
              cuenta.get("errores", 0), mensaje_error,
              json.dumps(self.avisos), ejecucion_id))

        campo = "ultima_consulta_ok" if estado != "error" else "ultima_consulta_error"
        db.ejecutar(con, f"UPDATE fuente SET {campo}=now() WHERE id=%s", (fuente_id,))
        con.commit()

    # -- Guardado de documentos con versionado -----------------------------

    def guardar_documento(
        self,
        con: Any,
        *,
        fuente_id: int,
        ejecucion_id: int,
        identificador: str,
        tipo: str,
        titulo: str | None,
        url_original: str,
        contenido: bytes,
        texto: str | None = None,
        fecha_publicacion: date | None = None,
        fecha_disposicion: date | None = None,
        fecha_actualizacion_origen: datetime | None = None,
        metadatos: dict | None = None,
    ) -> str:
        """Guarda un documento y devuelve 'nuevo', 'modificado' o 'sin_cambios'.

        El criterio de cambio es el hash del contenido original, no la fecha:
        una fuente puede reescribir un documento sin cambiar la fecha.
        """
        hash_contenido = hashlib.sha256(contenido).hexdigest()
        metadatos = metadatos or {}

        doc = db.uno(con, """
            SELECT id FROM documento
             WHERE fuente_id=%s AND identificador_oficial=%s
        """, (fuente_id, identificador))

        if doc is None:
            doc = db.uno(con, """
                INSERT INTO documento
                    (fuente_id, identificador_oficial, tipo, titulo, url_original,
                     fecha_publicacion, fecha_disposicion,
                     fecha_actualizacion_origen, metadatos)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
            """, (fuente_id, identificador, tipo, titulo, url_original,
                  fecha_publicacion, fecha_disposicion,
                  fecha_actualizacion_origen, json.dumps(metadatos, default=str)))
            documento_id = doc["id"]
            resultado = "nuevo"
        else:
            documento_id = doc["id"]
            db.ejecutar(con, """
                UPDATE documento
                   SET ultima_consulta=now(), titulo=COALESCE(%s,titulo),
                       fecha_actualizacion_origen=COALESCE(%s,fecha_actualizacion_origen)
                 WHERE id=%s
            """, (titulo, fecha_actualizacion_origen, documento_id))

            ya_visto = db.uno(con, """
                SELECT id FROM documento_version
                 WHERE documento_id=%s AND hash_contenido=%s
            """, (documento_id, hash_contenido))
            if ya_visto:
                con.commit()
                return "sin_cambios"
            resultado = "modificado"

        # Copia literal del original en disco, organizada por fuente y fecha.
        ruta = self._guardar_original(identificador, contenido, fecha_publicacion)

        ultima = db.uno(con, """
            SELECT COALESCE(MAX(numero_version),0) AS n
              FROM documento_version WHERE documento_id=%s
        """, (documento_id,))
        numero = ultima["n"] + 1

        if numero > 1:
            # La versión anterior deja de ser la vigente, pero se conserva.
            db.ejecutar(con, """
                UPDATE documento_version SET es_vigente=false
                 WHERE documento_id=%s AND es_vigente
            """, (documento_id,))

        db.ejecutar(con, """
            INSERT INTO documento_version
                (documento_id, numero_version, hash_contenido, fecha_version,
                 ejecucion_id, ruta_fichero_original, bytes, contenido_texto)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (documento_id, numero, hash_contenido, fecha_actualizacion_origen,
              ejecucion_id, str(ruta), len(contenido), texto))

        con.commit()
        return resultado

    def _guardar_original(self, identificador: str, contenido: bytes,
                          fecha: date | None) -> Path:
        sub = fecha.strftime("%Y/%m") if fecha else "sin-fecha"
        carpeta = config.DIR_ORIGINALES / self.codigo / sub
        carpeta.mkdir(parents=True, exist_ok=True)
        seguro = "".join(c if c.isalnum() or c in "-_." else "_"
                         for c in identificador)[:150]
        hash_corto = hashlib.sha256(contenido).hexdigest()[:12]
        ruta = carpeta / f"{seguro}__{hash_corto}.bin"
        if not ruta.exists():
            ruta.write_bytes(contenido)
        return ruta

    # -- Punto de entrada ---------------------------------------------------

    @abstractmethod
    def recopilar(self, con: Any, fuente_id: int,
                  ejecucion_id: int, **params: Any) -> dict:
        """Lógica propia de cada fuente. Devuelve el recuento."""

    def ejecutar(self, **params: Any) -> dict:
        """Ejecuta una pasada completa, registrándola de principio a fin."""
        self.avisos = []
        with db.conexion() as con:
            fuente_id = self.asegurar_fuente(con)
            con.commit()
            ejecucion_id = self.abrir_ejecucion(con, fuente_id, params)
            try:
                cuenta = self.recopilar(con, fuente_id, ejecucion_id, **params)
            except Exception as e:  # noqa: BLE001
                con.rollback()
                self.cerrar_ejecucion(con, ejecucion_id, fuente_id, "error",
                                      {}, str(e))
                raise
            estado = "ok_con_avisos" if self.avisos else "ok"
            if cuenta.get("errores"):
                estado = "ok_con_avisos"
            self.cerrar_ejecucion(con, ejecucion_id, fuente_id, estado, cuenta)
            cuenta["ejecucion_id"] = ejecucion_id
            cuenta["estado"] = estado
            return cuenta
