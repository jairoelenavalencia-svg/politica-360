"""Línea de comandos de Política 360.

Ejemplos:

    python -m politica360.cli estado
    python -m politica360.cli boe --dias 3
    python -m politica360.cli boe --fecha 2026-11-27 --limite 10
    python -m politica360.cli ine --periodos 40
    python -m politica360.cli reiniciar --si-estoy-seguro
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime

from . import db
from .conectores.base import ErrorFuente
from .conectores.boe import ConectorBOE
from .conectores.ine import ConectorINE

CONECTORES = {"boe": ConectorBOE, "ine": ConectorINE}


def _fecha(texto: str) -> date:
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"'{texto}' no es una fecha válida. Usa el formato AAAA-MM-DD.")


def _informe(nombre: str, cuenta: dict, avisos: list[str]) -> None:
    print(f"\n  Resultado de {nombre}")
    print(f"  {'-' * 46}")
    print(f"  Estado .............. {cuenta.get('estado', '?')}")
    print(f"  Examinados .......... {cuenta.get('examinados', 0)}")
    print(f"  Nuevos .............. {cuenta.get('nuevos', 0)}")
    print(f"  Modificados ......... {cuenta.get('modificados', 0)}")
    print(f"  Sin cambios ......... {cuenta.get('sin_cambios', 0)}")
    print(f"  Errores ............. {cuenta.get('errores', 0)}")
    if avisos:
        print(f"\n  Avisos ({len(avisos)}):")
        for a in avisos[:10]:
            print(f"    · {a[:200]}")
        if len(avisos) > 10:
            print(f"    ... y {len(avisos) - 10} más")
    print()


def cmd_estado(_args) -> int:
    print("\n  POLÍTICA 360 — estado del sistema")
    print(f"  {'=' * 46}\n")
    print("  Base de datos:")
    for linea in db.comprobar_conexion().splitlines():
        print(f"    {linea}")

    try:
        with db.conexion() as con:
            filas = db.todos(con, "SELECT * FROM v_estado_fuentes")
            if not filas:
                print("\n  Fuentes: ninguna registrada todavía.")
                return 0
            print("\n  Fuentes registradas:")
            for f in filas:
                ultima = f["ultima_consulta_ok"]
                ultima_txt = (ultima.strftime("%Y-%m-%d %H:%M")
                              if ultima else "nunca")
                print(f"    · {f['codigo']:10s} {f['n_documentos']:>7} docs  "
                      f"última consulta OK: {ultima_txt}  "
                      f"[{f['ultimo_estado'] or 'sin ejecuciones'}]")

            series = db.uno(con, """
                SELECT COUNT(*) AS n_series,
                       (SELECT COUNT(*) FROM valor_serie WHERE es_vigente) AS n_valores
                  FROM serie_estadistica
            """)
            print(f"\n  Series estadísticas: {series['n_series']} "
                  f"({series['n_valores']} valores vigentes)")
    except Exception as e:  # noqa: BLE001
        print(f"\n  No se pudo leer el estado: {e}")
        return 1
    print()
    return 0


def cmd_boe(args) -> int:
    conector = ConectorBOE()
    try:
        cuenta = conector.ejecutar(
            fecha=args.fecha, dias=args.dias,
            limite_por_dia=args.limite, con_texto=not args.sin_texto,
            saltar_existentes=args.reanudar)
    except ErrorFuente as e:
        print(f"\n  ERROR con la fuente BOE: {e}\n", file=sys.stderr)
        return 1
    _informe("BOE", cuenta, conector.avisos)
    return 0


def cmd_ine(args) -> int:
    conector = ConectorINE()
    try:
        cuenta = conector.ejecutar(periodos=args.periodos, claves=args.clave)
    except ErrorFuente as e:
        print(f"\n  ERROR con la fuente INE: {e}\n", file=sys.stderr)
        return 1
    _informe("INE", cuenta, conector.avisos)
    return 0


def cmd_fragmentar(args) -> int:
    from .fragmentador import fragmentar_pendientes

    cuenta = fragmentar_pendientes(limite=args.limite)
    print("\n  Troceado de documentos")
    print(f"  {'-' * 46}")
    print(f"  Documentos troceados . {cuenta['documentos']}")
    print(f"  Fragmentos creados ... {cuenta['fragmentos']}")
    print(f"  Sin texto ............ {cuenta['sin_texto']}")
    print()
    return 0


def cmd_crear_esquema(_args) -> int:
    """Aplica db/schema.sql sin necesitar la herramienta psql.

    En Windows, instalar los programas de línea de comandos de PostgreSQL es
    un trámite extra que nadie debería tener que hacer. Como el proyecto ya
    usa psycopg para todo lo demás, el esquema se aplica con él.
    """
    from pathlib import Path

    esquema = Path(__file__).resolve().parents[2] / "db" / "schema.sql"
    if not esquema.exists():
        print(f"\n  No se encuentra el esquema en {esquema}\n", file=sys.stderr)
        return 1

    sql = esquema.read_text(encoding="utf-8")
    try:
        with db.conexion() as con:
            with con.cursor() as cur:
                cur.execute(sql)
            con.commit()
    except Exception as e:  # noqa: BLE001
        print(f"\n  No se pudo aplicar el esquema:\n  {e}\n", file=sys.stderr)
        print("  Comprueba que la base de datos está arrancada:")
        print("    docker compose up -d\n")
        return 1

    with db.conexion() as con:
        n = db.uno(con, """
            SELECT COUNT(*) AS n FROM information_schema.tables
             WHERE table_schema = 'public'
        """)
        vector = db.uno(con, """
            SELECT COUNT(*) AS n FROM pg_extension WHERE extname = 'vector'
        """)
    print(f"\n  Esquema aplicado: {n['n']} tablas, "
          f"pgvector {'activo' if vector['n'] else 'NO DISPONIBLE'}.\n")
    return 0


def cmd_senado(args) -> int:
    from .conectores.senado import ConectorSenado

    conector = ConectorSenado()
    try:
        cuenta = conector.ejecutar(legislatura=args.legislatura, tipos=args.tipo)
    except ErrorFuente as e:
        print(f"\n  ERROR con la fuente Senado: {e}\n", file=sys.stderr)
        _ayuda_bloqueo("El Senado")
        return 1
    _informe("Senado", cuenta, conector.avisos)
    if cuenta.get("errores") and not cuenta.get("nuevos"):
        _ayuda_bloqueo("El Senado")
    return 0


def cmd_gobierno(args) -> int:
    """Extrae nombramientos y ceses de altos cargos del BOE ya recopilado."""
    from .gobierno import procesar

    try:
        cuenta = procesar(limite=args.limite)
    except RuntimeError as e:
        print(f"\n  {e}\n", file=sys.stderr)
        return 1

    print("\n  Gobierno y administraciones")
    print(f"  {'-' * 46}")
    print(f"  Reales Decretos examinados . {cuenta['examinados']}")
    print(f"  Nombramientos .............. {cuenta['nombramientos']}")
    print(f"  Ceses ...................... {cuenta['ceses']}")
    print(f"  Personas nuevas ............ {cuenta['personas_nuevas']}")
    print(f"  Sin patrón reconocible ..... {cuenta['sin_patron']}")
    if cuenta["sin_patron"]:
        print("\n  Los títulos sin patrón reconocible NO se interpretan:")
        print("  es preferible no extraer a atribuir un cargo por error.")

    contexto = cuenta.get("contexto")
    if contexto is not None:
        disposiciones = contexto.get("disposiciones", 0)
        decretos = contexto.get("reales_decretos", 0)
        print("\n  No se ha encontrado ningún nombramiento ni cese.")
        plural_d = "disposición" if disposiciones == 1 else "disposiciones"
        plural_r = ("1 es Real Decreto" if decretos == 1
                    else f"{decretos} son Reales Decretos")
        periodo = (f" (del {contexto['desde']} al {contexto['hasta']})"
                   if contexto.get("desde") else "")
        print(f"  Entre lo recopilado hay {disposiciones} {plural_d} del BOE,")
        print(f"  de las cuales {plural_r}{periodo}.")
        if not disposiciones:
            print("\n  No hay nada del BOE todavía. Recopílalo con:")
            print("    python -m politica360.cli boe --dias 15")
        else:
            print("\n  Los nombramientos de altos cargos no se publican a")
            print("  diario. Con unos pocos días puede no haber ninguno.")
            print("  Prueba a recopilar más:")
            print("    python -m politica360.cli boe --dias 20")
    print()
    return 0


def cmd_progreso(args) -> int:
    """Vigila una recopilación que está en marcha en otra ventana.

    Existe porque una recopilación larga se lanza en una ventana y deja a
    quien la ejecuta sin saber si avanza. Esto lo mira desde fuera, contando
    documentos en la base de datos.
    """
    import time

    anterior: int | None = None
    inicio = time.time()
    primero: int | None = None

    while True:
        with db.conexion() as con:
            fila = db.uno(con, """
                SELECT f.codigo,
                       (SELECT COUNT(*) FROM documento d
                         WHERE d.fuente_id = f.id)::int AS documentos,
                       e.estado, e.inicio::text AS desde,
                       e.parametros,
                       (SELECT MIN(d.fecha_publicacion)::text FROM documento d
                         WHERE d.fuente_id = f.id) AS dia_mas_antiguo
                  FROM ejecucion_ingesta e
                  JOIN fuente f ON f.id = e.fuente_id
                 WHERE e.estado = 'en_curso'
                 ORDER BY e.inicio DESC LIMIT 1
            """)

        if fila is None:
            print("\n  No hay ninguna recopilación en marcha.")
            if anterior is not None:
                print(f"  La última terminó con {anterior} documentos.")
            print()
            return 0

        documentos = fila["documentos"]
        if primero is None:
            primero, inicio = documentos, time.time()

        linea = f"  {fila['codigo']}: {documentos} documentos"
        # El BOE recorre los días del más reciente al más antiguo, así que
        # la fecha más vieja que haya entrado dice por dónde va. Es una
        # medida real del avance, a diferencia de estimar cuántas
        # disposiciones publica el BOE al día, que varía mucho.
        if fila.get("dia_mas_antiguo"):
            linea += f"  ·  va por el {fila['dia_mas_antiguo']}"
        if anterior is not None:
            linea += f"  (+{documentos - anterior} en {args.cada}s)"
            transcurrido = time.time() - inicio
            ritmo = (documentos - primero) / transcurrido if transcurrido else 0
            if ritmo > 0 and args.objetivo:
                faltan = max(args.objetivo - documentos, 0)
                minutos = faltan / ritmo / 60
                linea += f"  ·  quedan ~{minutos:.0f} min para {args.objetivo}"
        print(linea, flush=True)

        anterior = documentos
        if args.una_vez:
            return 0
        time.sleep(args.cada)


def cmd_diagnostico(_args) -> int:
    """Comprueba, desde ESTA máquina, qué fuentes oficiales responden."""
    from .diagnostico import comprobar_todas, informe

    informe(comprobar_todas())
    return 0


def cmd_congreso(args) -> int:
    from .conectores.congreso import ConectorCongreso

    conector = ConectorCongreso()
    try:
        cuenta = conector.ejecutar(secciones=args.seccion)
    except ErrorFuente as e:
        print(f"\n  ERROR con la fuente Congreso: {e}\n", file=sys.stderr)
        _ayuda_bloqueo("El Congreso")
        return 1
    _informe("Congreso de los Diputados", cuenta, conector.avisos)
    if cuenta.get("errores") and not cuenta.get("nuevos"):
        _ayuda_bloqueo("El Congreso")
    return 0


def _ayuda_bloqueo(organismo: str = "Esta fuente") -> None:
    print(f"  {organismo} rechaza las peticiones que llegan desde centros de")
    print("  datos y servidores en la nube. Desde una conexión doméstica")
    print("  normal suele funcionar sin problema.")
    print("  Sus datos abiertos NO prohíben el acceso automatizado: su")
    print("  robots.txt no restringe estas rutas.\n")


def cmd_ia(args) -> int:
    """Comprueba si el asistente puede funcionar en esta máquina."""
    from .ia.embeddings import comprobar_ollama

    print("\n  POLÍTICA 360 — estado del asistente")
    print(f"  {'=' * 46}\n")
    listo, mensaje = comprobar_ollama()
    print(f"  {'✓' if listo else '✗'} {mensaje}\n")

    with db.conexion() as con:
        datos = db.uno(con, """
            SELECT COUNT(*) AS total,
                   COUNT(embedding) AS con_vector
              FROM fragmento
        """)
    print(f"  Fragmentos ................ {datos['total']}")
    print(f"  Con vector generado ....... {datos['con_vector']}")
    if datos["total"] and not datos["con_vector"]:
        print("\n  La búsqueda por sentido necesita vectores. Genéralos con:")
        print("    python -m politica360.cli vectorizar")
    print()
    return 0 if listo else 1


def cmd_vectorizar(args) -> int:
    from .ia.embeddings import OllamaNoDisponible, vectorizar_fragmentos

    try:
        cuenta = vectorizar_fragmentos(limite=args.limite)
    except OllamaNoDisponible as e:
        print(f"\n  No se pueden generar los vectores.\n\n  {e}\n",
              file=sys.stderr)
        return 1
    print(f"\n  Vectores generados: {cuenta['vectorizados']} "
          f"(errores: {cuenta['errores']})\n")
    return 0


def cmd_preguntar(args) -> int:
    from .ia.asistente import preguntar

    r = preguntar(" ".join(args.pregunta), limite=args.fragmentos)

    print(f"\n  {'=' * 60}")
    print(f"  {r.texto}")
    print(f"  {'=' * 60}")

    if r.cifras_sin_respaldo:
        print(f"\n  Cifras sin respaldo documental: "
              f"{', '.join(r.cifras_sin_respaldo)}")

    documentos = r.documentos_citados()
    if documentos:
        print(f"\n  Documentos consultados ({len(documentos)}):")
        for d in documentos:
            print(f"    · {d['identificador']} — {(d['titulo'] or '')[:62]}")
            print(f"      {d['fuente']} · {d['fecha'] or 'sin fecha'}")
            print(f"      {d['url']}")

    for aviso in r.avisos:
        print(f"\n  Aviso: {aviso}")
    print()
    return 0


def cmd_verificar(args) -> int:
    from .ia.verificador import CONTRADICHA, SIN_EVIDENCIA, verificar

    r = verificar(" ".join(args.afirmacion), limite=args.fragmentos)

    print(f"\n  Afirmación: «{r.afirmacion}»")
    print(f"  {'=' * 60}")
    print(f"  {r.etiqueta.upper()}")
    print(f"  {'=' * 60}\n")
    for linea in r.explicacion.split("\n"):
        print(f"  {linea}")

    if r.apoyos:
        print(f"\n  Fragmentos que la respaldan ({len(r.apoyos)}):")
        for e in r.apoyos[:3]:
            print(f"    · {e.fragmento.identificador}: {e.motivo[:80]}")
    if r.contradicciones:
        print(f"\n  Fragmentos que dicen lo contrario ({len(r.contradicciones)}):")
        for e in r.contradicciones[:3]:
            print(f"    · {e.fragmento.identificador}: {e.motivo[:80]}")

    documentos = r.documentos()
    if documentos:
        print(f"\n  Documentos consultados ({len(documentos)}):")
        for d in documentos:
            print(f"    · {d['identificador']} — {(d['titulo'] or '')[:58]}")
            print(f"      {d['url']}")
    elif r.veredicto == SIN_EVIDENCIA:
        print("\n  No se ha encontrado ningún documento relacionado.")

    for aviso in r.avisos:
        print(f"\n  Aviso: {aviso[:160]}")
    print()
    return 0


def cmd_reiniciar(args) -> int:
    """Vacía los datos. SOLO para desarrollo.

    Existe porque el histórico está protegido por triggers: en desarrollo hay
    que poder empezar de cero tras corregir un conector.
    """
    if not args.si_estoy_seguro:
        print("\n  Este comando BORRA todos los datos recopilados.")
        print("  Si es lo que quieres, repítelo con --si-estoy-seguro\n")
        return 1
    with db.conexion() as con:
        db.ejecutar(con, "ALTER TABLE documento_version DISABLE TRIGGER USER")
        for tabla in ("fragmento", "documento_version", "documento",
                      "valor_serie", "serie_estadistica",
                      "voto", "votacion", "iniciativa", "cargo",
                      "ejecucion_ingesta", "fuente"):
            db.ejecutar(con, f"DELETE FROM {tabla}")
        db.ejecutar(con, "ALTER TABLE documento_version ENABLE TRIGGER USER")
        con.commit()
    print("\n  Base de datos vaciada. El esquema sigue intacto.\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="politica360",
        description="Recopilación de información oficial para Política 360.")
    sub = p.add_subparsers(dest="comando", required=True)

    sub.add_parser("estado", help="Comprobar la base de datos y las fuentes"
                   ).set_defaults(func=cmd_estado)

    b = sub.add_parser("boe", help="Recopilar el Boletín Oficial del Estado")
    b.add_argument("--fecha", type=_fecha, default=None,
                   help="Día final (AAAA-MM-DD). Por defecto, hoy.")
    b.add_argument("--dias", type=int, default=1,
                   help="Cuántos días hacia atrás recopilar.")
    b.add_argument("--limite", type=int, default=None,
                   help="Tope de disposiciones por día (para pruebas).")
    b.add_argument("--sin-texto", action="store_true",
                   help="No descargar el texto completo de cada disposición.")
    b.add_argument("--reanudar", action="store_true",
                   help="Saltar lo ya descargado (para retomar una "
                        "recopilación interrumpida).")
    b.set_defaults(func=cmd_boe)

    i = sub.add_parser("ine", help="Recopilar indicadores del INE")
    i.add_argument("--periodos", type=int, default=60,
                   help="Cuántos periodos recientes pedir de cada serie.")
    i.add_argument("--clave", action="append", default=None,
                   help="Limitar a una clave del catálogo (repetible).")
    i.set_defaults(func=cmd_ine)

    fr = sub.add_parser("fragmentar",
                        help="Trocear los documentos para el buscador")
    fr.add_argument("--limite", type=int, default=None,
                    help="Número máximo de documentos a trocear.")
    fr.set_defaults(func=cmd_fragmentar)

    sub.add_parser("crear-esquema",
                   help="Crear las tablas en la base de datos"
                   ).set_defaults(func=cmd_crear_esquema)

    se = sub.add_parser("senado", help="Recopilar datos del Senado")
    se.add_argument("--legislatura", type=int, default=15,
                    help="Número de legislatura (15 es la actual).")
    se.add_argument("--tipo", type=int, action="append", default=None,
                    help="Tipos de fichero concretos (repetible).")
    se.set_defaults(func=cmd_senado)

    go = sub.add_parser("gobierno",
                        help="Extraer nombramientos y ceses del BOE")
    go.add_argument("--limite", type=int, default=None,
                    help="Número máximo de disposiciones a examinar.")
    go.set_defaults(func=cmd_gobierno)

    pr2 = sub.add_parser("progreso",
                         help="Vigilar una recopilación en marcha")
    pr2.add_argument("--cada", type=int, default=15,
                     help="Segundos entre comprobaciones.")
    pr2.add_argument("--objetivo", type=int, default=None,
                     help="Documentos esperados, para estimar lo que falta.")
    pr2.add_argument("--una-vez", action="store_true",
                     help="Comprobar una sola vez y salir.")
    pr2.set_defaults(func=cmd_progreso)

    sub.add_parser("diagnostico",
                   help="Comprobar qué fuentes responden desde esta máquina"
                   ).set_defaults(func=cmd_diagnostico)

    cg = sub.add_parser("congreso", help="Recopilar datos del Congreso")
    cg.add_argument("--seccion", action="append", default=None,
                    choices=["diputados", "iniciativas", "intervenciones"],
                    help="Secciones a recopilar (repetible).")
    cg.set_defaults(func=cmd_congreso)

    sub.add_parser("ia", help="Comprobar si el asistente puede funcionar"
                   ).set_defaults(func=cmd_ia)

    v = sub.add_parser("vectorizar",
                       help="Generar los vectores para la búsqueda por sentido")
    v.add_argument("--limite", type=int, default=None,
                   help="Número máximo de fragmentos a vectorizar.")
    v.set_defaults(func=cmd_vectorizar)

    pr = sub.add_parser("preguntar", help="Preguntar al asistente documental")
    pr.add_argument("pregunta", nargs="+", help="La pregunta, entre comillas.")
    pr.add_argument("--fragmentos", type=int, default=6,
                    help="Cuántos fragmentos recuperar como contexto.")
    pr.set_defaults(func=cmd_preguntar)

    ve = sub.add_parser("verificar",
                        help="Ver qué dicen los documentos sobre una afirmación")
    ve.add_argument("afirmacion", nargs="+", help="La afirmación, entre comillas.")
    ve.add_argument("--fragmentos", type=int, default=8,
                    help="Cuántos fragmentos analizar.")
    ve.set_defaults(func=cmd_verificar)

    r = sub.add_parser("reiniciar", help="Vaciar los datos (solo desarrollo)")
    r.add_argument("--si-estoy-seguro", action="store_true")
    r.set_defaults(func=cmd_reiniciar)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
