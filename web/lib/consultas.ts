import { consultar } from "./db";

/**
 * Consultas a la base de datos.
 *
 * Norma del proyecto: toda consulta que devuelva información para enseñar
 * trae SIEMPRE su procedencia (fuente, fecha y enlace al original). No hay
 * funciones que devuelvan cifras sueltas sin contexto, porque un dato sin
 * fuente no se puede publicar.
 */

export type Indicador = {
  clave: string;
  nombre: string;
  unidad: string | null;
  periodicidad: string | null;
  valor: string;
  periodo: string;
  es_provisional: boolean;
  fuente_nombre: string;
  fuente_codigo: string;
  url_original: string | null;
  ultima_consulta: string | null;
};

export type Documento = {
  id: number;
  identificador_oficial: string;
  tipo: string;
  titulo: string | null;
  url_original: string;
  fecha_publicacion: string | null;
  fecha_actualizacion_origen: string | null;
  fuente_codigo: string;
  fuente_nombre: string;
  n_versiones: number;
  departamento?: string | null;
  rango?: string | null;
};

export type EstadoFuente = {
  codigo: string;
  nombre: string;
  organismo: string;
  licencia: string | null;
  condiciones_reutilizacion: string | null;
  url_condiciones: string | null;
  ultima_consulta_ok: string | null;
  n_documentos: number;
  /** Datos estadísticos vigentes. Una fuente como el INE aporta series, no
   *  documentos, y decir "0 documentos" daría a entender que no aporta nada. */
  n_datos: number;
  ultimo_estado: string | null;
};

/** Describe cuánta información aporta una fuente, sea del tipo que sea. */
export function volumenFuente(f: EstadoFuente): string {
  const partes: string[] = [];
  if (f.n_documentos > 0)
    partes.push(`${f.n_documentos} ${f.n_documentos === 1 ? "documento" : "documentos"}`);
  if (f.n_datos > 0)
    partes.push(`${f.n_datos} ${f.n_datos === 1 ? "dato" : "datos"}`);
  return partes.length ? partes.join(" · ") : "sin datos todavía";
}

/** Indicadores económicos con su último valor vigente. */
export async function indicadoresDestacados(): Promise<Indicador[]> {
  return consultar<Indicador>(`
    SELECT DISTINCT ON (s.id)
           s.metadatos->>'clave_catalogo' AS clave,
           s.nombre, s.unidad, s.periodicidad,
           v.valor::text AS valor,
           v.periodo::text AS periodo,
           v.es_provisional,
           f.nombre AS fuente_nombre,
           f.codigo AS fuente_codigo,
           s.url_original,
           f.ultima_consulta_ok::text AS ultima_consulta
      FROM serie_estadistica s
      JOIN valor_serie v ON v.serie_id = s.id AND v.es_vigente
      JOIN fuente f ON f.id = s.fuente_id
     ORDER BY s.id, v.periodo DESC
  `);
}

/** Serie histórica de un indicador, para dibujar su evolución. */
export async function serieHistorica(
  clave: string,
  limite = 40,
): Promise<{ periodo: string; valor: number }[]> {
  const filas = await consultar<{ periodo: string; valor: string }>(
    `
    SELECT v.periodo::text AS periodo, v.valor::text AS valor
      FROM valor_serie v
      JOIN serie_estadistica s ON s.id = v.serie_id
     WHERE s.metadatos->>'clave_catalogo' = $1 AND v.es_vigente
     ORDER BY v.periodo DESC
     LIMIT $2
  `,
    [clave, limite],
  );
  return filas
    .map((f) => ({ periodo: f.periodo, valor: Number(f.valor) }))
    .reverse();
}

/** Últimas disposiciones publicadas. */
export async function ultimasDisposiciones(limite = 12): Promise<Documento[]> {
  return consultar<Documento>(
    `
    SELECT d.id, d.identificador_oficial, d.tipo, d.titulo, d.url_original,
           d.fecha_publicacion::text AS fecha_publicacion,
           d.fecha_actualizacion_origen::text AS fecha_actualizacion_origen,
           f.codigo AS fuente_codigo, f.nombre AS fuente_nombre,
           d.metadatos->>'departamento' AS departamento,
           d.metadatos->>'rango' AS rango,
           (SELECT COUNT(*) FROM documento_version dv
             WHERE dv.documento_id = d.id)::int AS n_versiones
      FROM documento d
      JOIN fuente f ON f.id = d.fuente_id
     WHERE d.tipo = 'disposicion'
     ORDER BY d.fecha_publicacion DESC NULLS LAST, d.id DESC
     LIMIT $1
  `,
    [limite],
  );
}

/**
 * Búsqueda documental por texto.
 *
 * Usa el buscador de texto completo de PostgreSQL en español sobre los
 * fragmentos, y además el título. Cuando esté el asistente de IA se añadirá
 * la búsqueda semántica; de momento esto es búsqueda literal, que tiene la
 * ventaja de ser explicable: encuentra lo que contiene esas palabras.
 */
export async function buscarDocumentos(
  texto: string,
  limite = 30,
): Promise<(Documento & { extracto: string | null })[]> {
  if (!texto.trim()) return [];
  return consultar<Documento & { extracto: string | null }>(
    `
    WITH coincidencias AS (
      SELECT fr.documento_id,
             MAX(ts_rank(fr.tsv, plainto_tsquery('spanish', $1))) AS relevancia,
             (array_agg(
                ts_headline('spanish', fr.texto,
                            plainto_tsquery('spanish', $1),
                            'MaxWords=40, MinWords=18, StartSel=<<, StopSel=>>')
                ORDER BY ts_rank(fr.tsv, plainto_tsquery('spanish', $1)) DESC
             ))[1] AS extracto
        FROM fragmento fr
       WHERE fr.tsv @@ plainto_tsquery('spanish', $1)
       GROUP BY fr.documento_id
    )
    SELECT d.id, d.identificador_oficial, d.tipo, d.titulo, d.url_original,
           d.fecha_publicacion::text AS fecha_publicacion,
           d.fecha_actualizacion_origen::text AS fecha_actualizacion_origen,
           f.codigo AS fuente_codigo, f.nombre AS fuente_nombre,
           d.metadatos->>'departamento' AS departamento,
           d.metadatos->>'rango' AS rango,
           (SELECT COUNT(*) FROM documento_version dv
             WHERE dv.documento_id = d.id)::int AS n_versiones,
           c.extracto
      FROM documento d
      JOIN fuente f ON f.id = d.fuente_id
      LEFT JOIN coincidencias c ON c.documento_id = d.id
     WHERE c.documento_id IS NOT NULL
        OR d.titulo ILIKE '%' || $1 || '%'
     ORDER BY COALESCE(c.relevancia, 0) DESC,
              d.fecha_publicacion DESC NULLS LAST
     LIMIT $2
  `,
    [texto, limite],
  );
}

export type DocumentoFicha = Documento & {
  fecha_disposicion: string | null;
  ultima_consulta: string | null;
  condiciones_reutilizacion: string | null;
  contenido_texto: string | null;
  metadatos: Record<string, unknown>;
};

/** Ficha completa de un documento, con su texto y su historial. */
export async function documentoPorId(id: number) {
  const filas = await consultar<DocumentoFicha>(
    `
    SELECT d.id, d.identificador_oficial, d.tipo, d.titulo, d.url_original,
           d.fecha_publicacion::text AS fecha_publicacion,
           d.fecha_disposicion::text AS fecha_disposicion,
           d.fecha_actualizacion_origen::text AS fecha_actualizacion_origen,
           d.ultima_consulta::text AS ultima_consulta,
           d.metadatos,
           f.codigo AS fuente_codigo, f.nombre AS fuente_nombre,
           f.condiciones_reutilizacion,
           v.contenido_texto,
           (SELECT COUNT(*) FROM documento_version dv
             WHERE dv.documento_id = d.id)::int AS n_versiones
      FROM documento d
      JOIN fuente f ON f.id = d.fuente_id
      LEFT JOIN documento_version v ON v.documento_id = d.id AND v.es_vigente
     WHERE d.id = $1
  `,
    [id],
  );
  return filas[0] ?? null;
}

/** Historial de versiones de un documento: qué cambió y cuándo lo vimos. */
export async function versionesDocumento(id: number) {
  return consultar<{
    numero_version: number;
    detectado_en: string;
    fecha_version: string | null;
    bytes: number;
    hash_contenido: string;
    es_vigente: boolean;
  }>(
    `
    SELECT numero_version, detectado_en::text AS detectado_en,
           fecha_version::text AS fecha_version, bytes, hash_contenido,
           es_vigente
      FROM documento_version
     WHERE documento_id = $1
     ORDER BY numero_version DESC
  `,
    [id],
  );
}

/** Estado de cada fuente: cuándo se consultó y con qué condiciones de uso. */
export async function estadoFuentes(): Promise<EstadoFuente[]> {
  return consultar<EstadoFuente>(`
    SELECT f.codigo, f.nombre, f.organismo, f.licencia,
           f.condiciones_reutilizacion, f.url_condiciones,
           f.ultima_consulta_ok::text AS ultima_consulta_ok,
           (SELECT COUNT(*) FROM documento d WHERE d.fuente_id = f.id)::int
             AS n_documentos,
           (SELECT COUNT(*) FROM valor_serie v
              JOIN serie_estadistica s ON s.id = v.serie_id
             WHERE s.fuente_id = f.id AND v.es_vigente)::int AS n_datos,
           (SELECT e.estado FROM ejecucion_ingesta e
             WHERE e.fuente_id = f.id ORDER BY e.inicio DESC LIMIT 1)
             AS ultimo_estado
      FROM fuente f
     ORDER BY f.codigo
  `);
}

/** Cifras generales para la portada. */
export async function resumenGeneral() {
  const filas = await consultar<{
    n_documentos: string;
    n_series: string;
    n_valores: string;
    ultima_actualizacion: string | null;
  }>(`
    SELECT (SELECT COUNT(*) FROM documento)::text AS n_documentos,
           (SELECT COUNT(*) FROM serie_estadistica)::text AS n_series,
           (SELECT COUNT(*) FROM valor_serie WHERE es_vigente)::text AS n_valores,
           (SELECT MAX(ultima_consulta_ok)::text FROM fuente) AS ultima_actualizacion
  `);
  return filas[0];
}

// --- Cámaras: Congreso y Senado --------------------------------------------

export type Camara = "congreso" | "senado";

export type ResumenCamara = {
  camara: Camara;
  n_representantes: number;
  n_grupos: number;
  fuente_nombre: string | null;
  ultima_consulta: string | null;
  n_documentos: number;
};

export type GrupoConMiembros = {
  id: number;
  nombre: string;
  siglas: string | null;
  n_miembros: number;
};

export type Representante = {
  id: number;
  nombre_completo: string;
  denominacion: string;
  circunscripcion: string | null;
  grupo: string | null;
  fecha_alta: string | null;
  fuente_nombre: string;
  url_ficha: string | null;
};

/** Cuántos representantes y grupos hay por cámara, y de dónde salen. */
export async function resumenCamaras(): Promise<ResumenCamara[]> {
  return consultar<ResumenCamara>(`
    SELECT c.camara,
           COUNT(DISTINCT c.persona_id)::int AS n_representantes,
           COUNT(DISTINCT c.grupo_id)::int AS n_grupos,
           MAX(f.nombre) AS fuente_nombre,
           MAX(f.ultima_consulta_ok)::text AS ultima_consulta,
           (SELECT COUNT(*) FROM documento d
             WHERE d.fuente_id = MAX(f.id))::int AS n_documentos
      FROM cargo c
      JOIN persona p ON p.id = c.persona_id
      JOIN fuente f ON f.id = p.fuente_id
     WHERE c.camara IS NOT NULL
     GROUP BY c.camara
     ORDER BY c.camara
  `);
}

/** Grupos parlamentarios de una cámara, con cuántos miembros tiene cada uno. */
export async function gruposDeCamara(camara: Camara): Promise<GrupoConMiembros[]> {
  return consultar<GrupoConMiembros>(
    `
    SELECT g.id, g.nombre, g.siglas,
           COUNT(DISTINCT c.persona_id)::int AS n_miembros
      FROM grupo_parlamentario g
      LEFT JOIN cargo c ON c.grupo_id = g.id
     WHERE g.camara = $1
     GROUP BY g.id, g.nombre, g.siglas
     ORDER BY n_miembros DESC, g.nombre
  `,
    [camara],
  );
}

/** Representantes de una cámara, opcionalmente filtrados por nombre. */
export async function representantes(
  camara: Camara,
  busqueda = "",
  limite = 400,
): Promise<Representante[]> {
  return consultar<Representante>(
    `
    SELECT p.id, p.nombre_completo, c.denominacion, c.circunscripcion,
           g.nombre AS grupo,
           c.fecha_alta::text AS fecha_alta,
           f.nombre AS fuente_nombre,
           p.url_ficha_oficial AS url_ficha
      FROM cargo c
      JOIN persona p ON p.id = c.persona_id
      JOIN fuente f ON f.id = p.fuente_id
      LEFT JOIN grupo_parlamentario g ON g.id = c.grupo_id
     WHERE c.camara = $1
       AND ($2 = '' OR p.nombre_completo ILIKE '%' || $2 || '%'
            OR COALESCE(c.circunscripcion, '') ILIKE '%' || $2 || '%'
            OR COALESCE(g.nombre, '') ILIKE '%' || $2 || '%')
     ORDER BY p.nombre_completo
     LIMIT $3
  `,
    [camara, busqueda, limite],
  );
}

// --- Gobierno y administraciones -------------------------------------------

export type Organismo = {
  departamento: string;
  n_disposiciones: number;
  ultima: string | null;
  rangos: string | null;
};

export type Designacion = {
  id: number;
  nombre_completo: string;
  denominacion: string;
  fecha_alta: string | null;
  fecha_baja: string | null;
  identificador: string | null;
  titulo: string | null;
  url_original: string | null;
  fuente_nombre: string;
};

/**
 * Organismos que publican normativa, según lo que declara el propio BOE
 * en cada disposición. No es un listado oficial de la Administración: es
 * quién firma lo que se publica, que no es exactamente lo mismo.
 */
export async function organismos(limite = 40): Promise<Organismo[]> {
  return consultar<Organismo>(
    `
    SELECT d.metadatos->>'departamento' AS departamento,
           COUNT(*)::int AS n_disposiciones,
           MAX(d.fecha_publicacion)::text AS ultima,
           string_agg(DISTINCT d.metadatos->>'rango', ', '
                      ORDER BY d.metadatos->>'rango') AS rangos
      FROM documento d
     WHERE d.tipo = 'disposicion'
       AND d.metadatos->>'departamento' IS NOT NULL
     GROUP BY 1
     ORDER BY n_disposiciones DESC
     LIMIT $1
  `,
    [limite],
  );
}

/** Nombramientos y ceses extraídos de los Reales Decretos del BOE. */
export async function designaciones(limite = 60): Promise<Designacion[]> {
  return consultar<Designacion>(
    `
    SELECT c.id, p.nombre_completo, c.denominacion,
           c.fecha_alta::text AS fecha_alta,
           c.fecha_baja::text AS fecha_baja,
           d.identificador_oficial AS identificador,
           d.titulo, d.url_original,
           f.nombre AS fuente_nombre
      FROM cargo c
      JOIN persona p ON p.id = c.persona_id
      JOIN fuente f ON f.id = p.fuente_id
      LEFT JOIN documento d ON d.id = c.documento_id
     WHERE c.camara IS NULL
     ORDER BY COALESCE(c.fecha_alta, c.fecha_baja) DESC NULLS LAST
     LIMIT $1
  `,
    [limite],
  );
}

// --- Fichas de representantes y partidos -----------------------------------

export type FichaPersona = {
  id: number;
  nombre_completo: string;
  fuente_nombre: string;
  fuente_codigo: string;
  url_ficha: string | null;
  metadatos: Record<string, unknown>;
};

export type CargoDePersona = {
  id: number;
  denominacion: string;
  camara: string | null;
  circunscripcion: string | null;
  grupo: string | null;
  fecha_alta: string | null;
  fecha_baja: string | null;
  identificador: string | null;
  titulo: string | null;
  url_original: string | null;
};

export type PartidoConRepresentantes = {
  id: number;
  nombre: string;
  siglas: string | null;
};

/** Ficha de una persona: quién es y de dónde sale ese dato. */
export async function personaPorId(id: number): Promise<FichaPersona | null> {
  const filas = await consultar<FichaPersona>(
    `
    SELECT p.id, p.nombre_completo, p.url_ficha_oficial AS url_ficha,
           p.metadatos, f.nombre AS fuente_nombre, f.codigo AS fuente_codigo
      FROM persona p
      JOIN fuente f ON f.id = p.fuente_id
     WHERE p.id = $1
  `,
    [id],
  );
  return filas[0] ?? null;
}

/** Todos los cargos de una persona, con el documento que los acredita. */
export async function cargosDePersona(id: number): Promise<CargoDePersona[]> {
  return consultar<CargoDePersona>(
    `
    SELECT c.id, c.denominacion, c.camara, c.circunscripcion,
           g.nombre AS grupo,
           c.fecha_alta::text AS fecha_alta,
           c.fecha_baja::text AS fecha_baja,
           d.identificador_oficial AS identificador,
           d.titulo, d.url_original
      FROM cargo c
      LEFT JOIN grupo_parlamentario g ON g.id = c.grupo_id
      LEFT JOIN documento d ON d.id = c.documento_id
     WHERE c.persona_id = $1
     ORDER BY COALESCE(c.fecha_alta, c.fecha_baja) DESC NULLS LAST
  `,
    [id],
  );
}

/** Partidos registrados. Ojo: un partido NO es un grupo parlamentario. */
export async function partidos(): Promise<PartidoConRepresentantes[]> {
  return consultar<PartidoConRepresentantes>(`
    SELECT id, nombre, siglas FROM partido ORDER BY nombre
  `);
}

/** Grupos de todas las cámaras, con su número de miembros. */
export async function todosLosGrupos(): Promise<
  (GrupoConMiembros & { camara: string })[]
> {
  return consultar<GrupoConMiembros & { camara: string }>(`
    SELECT g.id, g.camara, g.nombre, g.siglas,
           COUNT(DISTINCT c.persona_id)::int AS n_miembros
      FROM grupo_parlamentario g
      LEFT JOIN cargo c ON c.grupo_id = g.id
     GROUP BY g.id, g.camara, g.nombre, g.siglas
     ORDER BY n_miembros DESC, g.nombre
  `);
}

/** Personas con cargo, para el listado general. */
export async function todasLasPersonas(
  busqueda = "",
  limite = 300,
): Promise<
  { id: number; nombre_completo: string; n_cargos: number;
    ultimo_cargo: string | null; fuente_nombre: string }[]
> {
  return consultar(
    `
    SELECT p.id, p.nombre_completo, f.nombre AS fuente_nombre,
           COUNT(c.id)::int AS n_cargos,
           (SELECT x.denominacion FROM cargo x
             WHERE x.persona_id = p.id
             ORDER BY COALESCE(x.fecha_alta, x.fecha_baja) DESC NULLS LAST
             LIMIT 1) AS ultimo_cargo
      FROM persona p
      JOIN fuente f ON f.id = p.fuente_id
      LEFT JOIN cargo c ON c.persona_id = p.id
     WHERE ($1 = '' OR p.nombre_completo ILIKE '%' || $1 || '%')
     GROUP BY p.id, p.nombre_completo, f.nombre
     ORDER BY p.nombre_completo
     LIMIT $2
  `,
    [busqueda, limite],
  );
}

// --- España por territorios ------------------------------------------------

export type ValorTerritorial = {
  territorio: string;
  valor: string;
  periodo: string;
  unidad: string | null;
  nombre: string;
  periodicidad: string | null;
  fuente_nombre: string;
  url_original: string | null;
};

export type NormativaTerritorial = {
  departamento: string;
  n_disposiciones: number;
  ultima: string | null;
};

export type CircunscripcionSenado = {
  circunscripcion: string;
  n_senadores: number;
};

/**
 * Último valor de un indicador en cada territorio.
 *
 * Solo sirve para comparar si TODOS los territorios traen el mismo periodo;
 * por eso el periodo viaja con cada valor y la pantalla avisa si no
 * coinciden. Comparar el paro de un trimestre con el de otro sería un error
 * difícil de detectar a simple vista.
 */
export async function comparativaTerritorial(
  clave: string,
): Promise<ValorTerritorial[]> {
  return consultar<ValorTerritorial>(
    `
    SELECT DISTINCT ON (s.territorio)
           s.territorio, v.valor::text AS valor, v.periodo::text AS periodo,
           s.unidad, s.nombre, s.periodicidad,
           f.nombre AS fuente_nombre, s.url_original
      FROM serie_estadistica s
      JOIN valor_serie v ON v.serie_id = s.id AND v.es_vigente
      JOIN fuente f ON f.id = s.fuente_id
     WHERE s.metadatos->>'clave_catalogo' = $1
     ORDER BY s.territorio, v.periodo DESC
  `,
    [clave],
  );
}

/** Comunidades autónomas que publican normativa en el BOE. */
export async function normativaAutonomica(): Promise<NormativaTerritorial[]> {
  return consultar<NormativaTerritorial>(`
    SELECT d.metadatos->>'departamento' AS departamento,
           COUNT(*)::int AS n_disposiciones,
           MAX(d.fecha_publicacion)::text AS ultima
      FROM documento d
     WHERE d.tipo = 'disposicion'
       AND (d.metadatos->>'departamento' ILIKE 'Comunidad%'
            OR d.metadatos->>'departamento' ILIKE 'Comunitat%'
            OR d.metadatos->>'departamento' ILIKE '%Principado%'
            OR d.metadatos->>'departamento' ILIKE 'Ciudad de%'
            OR d.metadatos->>'departamento' ILIKE 'Administración Local%')
     GROUP BY 1
     ORDER BY n_disposiciones DESC
  `);
}

/** Senadores por circunscripción, según los datos del Senado. */
export async function senadoresPorCircunscripcion(): Promise<
  CircunscripcionSenado[]
> {
  return consultar<CircunscripcionSenado>(`
    SELECT c.circunscripcion,
           COUNT(DISTINCT c.persona_id)::int AS n_senadores
      FROM cargo c
     WHERE c.camara = 'senado' AND c.circunscripcion IS NOT NULL
     GROUP BY 1
     ORDER BY n_senadores DESC, c.circunscripcion
  `);
}
