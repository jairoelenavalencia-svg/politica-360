-- ============================================================================
-- POLÍTICA 360 — Esquema de base de datos
-- ----------------------------------------------------------------------------
-- REGLA DE ORO: append-only.
-- La información histórica NUNCA se sobrescribe ni se borra. Cuando una fuente
-- oficial modifica un documento, se añade una versión nueva y se conserva la
-- anterior. Esto no es una buena intención: está impuesto por triggers.
--
-- Dimensión de los vectores: 1024 (modelo bge-m3, multilingüe).
-- Si se cambia de modelo de embeddings hay que cambiar la dimensión y
-- regenerar todos los vectores.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- ============================================================================
-- BLOQUE 1 — TRAZABILIDAD
-- Responde a: ¿de dónde salió este dato, cuándo se consultó, qué decía antes?
-- ============================================================================

-- Cada fuente oficial de la que bebemos, con sus condiciones legales.
CREATE TABLE IF NOT EXISTS fuente (
    id                      SMALLSERIAL PRIMARY KEY,
    codigo                  TEXT NOT NULL UNIQUE,   -- 'boe', 'ine', 'congreso'
    nombre                  TEXT NOT NULL,
    organismo               TEXT NOT NULL,
    url_base                TEXT NOT NULL,
    -- Condiciones de reutilización. Obligatorio rellenarlo: el Congreso, por
    -- ejemplo, exige citar fuente Y fecha de última actualización.
    licencia                TEXT,
    condiciones_reutilizacion TEXT,
    url_condiciones         TEXT,
    activa                  BOOLEAN NOT NULL DEFAULT TRUE,
    -- Para mostrar en la web "última consulta: hace X horas"
    ultima_consulta_ok      TIMESTAMPTZ,
    ultima_consulta_error   TIMESTAMPTZ,
    creada_en               TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE fuente IS
    'Fuentes oficiales. Toda la web debe poder citar fuente y fecha.';

-- Registro de cada pasada de recopilación. Sin esto no se puede responder
-- honestamente a "¿cuándo se actualizó esto por última vez?".
CREATE TABLE IF NOT EXISTS ejecucion_ingesta (
    id              BIGSERIAL PRIMARY KEY,
    fuente_id       SMALLINT NOT NULL REFERENCES fuente(id),
    conector        TEXT NOT NULL,
    parametros      JSONB NOT NULL DEFAULT '{}'::jsonb,
    inicio          TIMESTAMPTZ NOT NULL DEFAULT now(),
    fin             TIMESTAMPTZ,
    estado          TEXT NOT NULL DEFAULT 'en_curso'
                    CHECK (estado IN ('en_curso','ok','ok_con_avisos','error')),
    n_examinados    INTEGER NOT NULL DEFAULT 0,
    n_nuevos        INTEGER NOT NULL DEFAULT 0,
    n_modificados   INTEGER NOT NULL DEFAULT 0,
    n_sin_cambios   INTEGER NOT NULL DEFAULT 0,
    n_errores       INTEGER NOT NULL DEFAULT 0,
    mensaje_error   TEXT,
    avisos          JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_ejecucion_fuente_inicio
    ON ejecucion_ingesta (fuente_id, inicio DESC);

-- Un documento oficial (una disposición del BOE, una iniciativa, un acta...).
-- Esta fila es la IDENTIDAD del documento; su contenido vive en las versiones.
CREATE TABLE IF NOT EXISTS documento (
    id                      BIGSERIAL PRIMARY KEY,
    fuente_id               SMALLINT NOT NULL REFERENCES fuente(id),
    identificador_oficial   TEXT NOT NULL,       -- 'BOE-A-2026-12345'
    tipo                    TEXT NOT NULL,       -- 'disposicion','sumario',...
    titulo                  TEXT,
    url_original            TEXT NOT NULL,       -- enlace al documento original
    fecha_publicacion       DATE,
    fecha_disposicion       DATE,
    -- Fecha de actualización DECLARADA POR LA FUENTE (no la nuestra).
    -- El BOE la da en legislación consolidada; es oro para detectar cambios.
    fecha_actualizacion_origen TIMESTAMPTZ,
    primera_consulta        TIMESTAMPTZ NOT NULL DEFAULT now(),
    ultima_consulta         TIMESTAMPTZ NOT NULL DEFAULT now(),
    estado_validacion       TEXT NOT NULL DEFAULT 'pendiente'
                            CHECK (estado_validacion IN
                                ('pendiente','validado','con_incidencia','retirado')),
    metadatos               JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (fuente_id, identificador_oficial)
);

CREATE INDEX IF NOT EXISTS idx_documento_fecha_pub
    ON documento (fecha_publicacion DESC NULLS LAST);
CREATE INDEX IF NOT EXISTS idx_documento_tipo ON documento (tipo);
CREATE INDEX IF NOT EXISTS idx_documento_titulo_trgm
    ON documento USING gin (titulo gin_trgm_ops);

-- Cada versión del contenido. APPEND-ONLY: se insertan, nunca se tocan.
CREATE TABLE IF NOT EXISTS documento_version (
    id                      BIGSERIAL PRIMARY KEY,
    documento_id            BIGINT NOT NULL REFERENCES documento(id),
    numero_version          INTEGER NOT NULL,
    hash_contenido          TEXT NOT NULL,       -- sha256 del original
    fecha_version           TIMESTAMPTZ,         -- según la fuente
    detectado_en            TIMESTAMPTZ NOT NULL DEFAULT now(),
    ejecucion_id            BIGINT REFERENCES ejecucion_ingesta(id),
    ruta_fichero_original   TEXT,                -- copia literal en disco
    bytes                   INTEGER,
    contenido_texto         TEXT,                -- texto extraído
    es_vigente              BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (documento_id, numero_version),
    UNIQUE (documento_id, hash_contenido)
);

CREATE INDEX IF NOT EXISTS idx_version_documento
    ON documento_version (documento_id, numero_version DESC);

COMMENT ON COLUMN documento_version.hash_contenido IS
    'sha256 del contenido original. Si no cambia, no hay versión nueva.';

-- Fragmentos de texto para búsqueda semántica (RAG).
-- Cada fragmento sabe de qué documento Y de qué versión viene: sin eso no se
-- puede citar con honestidad.
CREATE TABLE IF NOT EXISTS fragmento (
    id              BIGSERIAL PRIMARY KEY,
    documento_id    BIGINT NOT NULL REFERENCES documento(id),
    version_id      BIGINT NOT NULL REFERENCES documento_version(id),
    orden           INTEGER NOT NULL,
    texto           TEXT NOT NULL,
    n_caracteres    INTEGER NOT NULL,
    embedding       vector(1024),
    tsv             tsvector GENERATED ALWAYS AS
                        (to_tsvector('spanish', texto)) STORED,
    UNIQUE (version_id, orden)
);

CREATE INDEX IF NOT EXISTS idx_fragmento_tsv ON fragmento USING gin (tsv);
CREATE INDEX IF NOT EXISTS idx_fragmento_documento ON fragmento (documento_id);
-- Índice vectorial HNSW (se crea cuando haya datos; con tabla vacía es inútil)
-- CREATE INDEX idx_fragmento_embedding ON fragmento
--     USING hnsw (embedding vector_cosine_ops);

-- ---------------------------------------------------------------------------
-- Triggers que imponen el append-only.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION impedir_borrado_historico()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION
        'POLÍTICA 360: la tabla % es de solo-añadir. No se borra el histórico.',
        TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS tr_no_borrar_versiones ON documento_version;
CREATE TRIGGER tr_no_borrar_versiones
    BEFORE DELETE ON documento_version
    FOR EACH ROW EXECUTE FUNCTION impedir_borrado_historico();

-- El contenido de una versión tampoco se reescribe. Solo se permite cambiar
-- la marca de vigencia (cuando llega una versión más nueva).
CREATE OR REPLACE FUNCTION impedir_reescritura_version()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.hash_contenido IS DISTINCT FROM OLD.hash_contenido
       OR NEW.contenido_texto IS DISTINCT FROM OLD.contenido_texto
       OR NEW.documento_id   IS DISTINCT FROM OLD.documento_id
       OR NEW.numero_version IS DISTINCT FROM OLD.numero_version THEN
        RAISE EXCEPTION
            'POLÍTICA 360: el contenido de una versión no se modifica. '
            'Inserta una versión nueva.';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS tr_no_reescribir_version ON documento_version;
CREATE TRIGGER tr_no_reescribir_version
    BEFORE UPDATE ON documento_version
    FOR EACH ROW EXECUTE FUNCTION impedir_reescritura_version();

-- ============================================================================
-- BLOQUE 2 — DATOS ESTADÍSTICOS (INE, Banco de España)
-- ============================================================================

CREATE TABLE IF NOT EXISTS serie_estadistica (
    id              BIGSERIAL PRIMARY KEY,
    fuente_id       SMALLINT NOT NULL REFERENCES fuente(id),
    codigo_origen   TEXT NOT NULL,          -- código de la serie en la fuente
    nombre          TEXT NOT NULL,
    unidad          TEXT,
    periodicidad    TEXT,                   -- 'mensual','trimestral','anual'
    ambito          TEXT,                   -- 'nacional','autonomico',...
    territorio      TEXT,
    url_original    TEXT,
    metadatos       JSONB NOT NULL DEFAULT '{}'::jsonb,
    creada_en       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (fuente_id, codigo_origen)
);

-- Los institutos estadísticos REVISAN sus cifras. Guardamos el historial de
-- revisiones en vez de pisar el valor anterior.
CREATE TABLE IF NOT EXISTS valor_serie (
    id              BIGSERIAL PRIMARY KEY,
    serie_id        BIGINT NOT NULL REFERENCES serie_estadistica(id),
    periodo         DATE NOT NULL,
    valor           NUMERIC,
    es_provisional  BOOLEAN NOT NULL DEFAULT FALSE,
    es_vigente      BOOLEAN NOT NULL DEFAULT TRUE,
    detectado_en    TIMESTAMPTZ NOT NULL DEFAULT now(),
    ejecucion_id    BIGINT REFERENCES ejecucion_ingesta(id)
);

CREATE INDEX IF NOT EXISTS idx_valor_serie_periodo
    ON valor_serie (serie_id, periodo DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_valor_serie_vigente
    ON valor_serie (serie_id, periodo) WHERE es_vigente;

-- ============================================================================
-- BLOQUE 3 — DOMINIO PARLAMENTARIO (Congreso y Senado)
-- Definido ahora; se poblará cuando se resuelva el acceso (riesgo R1).
-- ============================================================================

CREATE TABLE IF NOT EXISTS legislatura (
    id              SMALLSERIAL PRIMARY KEY,
    numero_romano   TEXT NOT NULL UNIQUE,   -- 'XV'
    numero          SMALLINT NOT NULL UNIQUE,
    fecha_inicio    DATE,
    fecha_fin       DATE
);

CREATE TABLE IF NOT EXISTS partido (
    id              SERIAL PRIMARY KEY,
    nombre          TEXT NOT NULL,
    siglas          TEXT NOT NULL UNIQUE,
    url_oficial     TEXT,
    metadatos       JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS grupo_parlamentario (
    id              SERIAL PRIMARY KEY,
    camara          TEXT NOT NULL CHECK (camara IN ('congreso','senado')),
    legislatura_id  SMALLINT REFERENCES legislatura(id),
    nombre          TEXT NOT NULL,
    siglas          TEXT,
    UNIQUE (camara, legislatura_id, nombre)
);

-- Personas con cargo público. Ver riesgo R5 (RGPD): aquí NO se almacenan
-- datos de procesos judiciales ni información personal ajena al cargo.
CREATE TABLE IF NOT EXISTS persona (
    id                  BIGSERIAL PRIMARY KEY,
    fuente_id           SMALLINT NOT NULL REFERENCES fuente(id),
    identificador_origen TEXT,
    nombre              TEXT NOT NULL,
    apellidos           TEXT,
    nombre_completo     TEXT NOT NULL,
    url_ficha_oficial   TEXT,
    metadatos           JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (fuente_id, identificador_origen)
);

CREATE INDEX IF NOT EXISTS idx_persona_nombre_trgm
    ON persona USING gin (nombre_completo gin_trgm_ops);

CREATE TABLE IF NOT EXISTS cargo (
    id                  BIGSERIAL PRIMARY KEY,
    persona_id          BIGINT NOT NULL REFERENCES persona(id),
    legislatura_id      SMALLINT REFERENCES legislatura(id),
    grupo_id            INTEGER REFERENCES grupo_parlamentario(id),
    partido_id          INTEGER REFERENCES partido(id),
    camara              TEXT CHECK (camara IN ('congreso','senado')),
    denominacion        TEXT NOT NULL,      -- 'Diputado', 'Ministro de...'
    circunscripcion     TEXT,
    fecha_alta          DATE,
    fecha_baja          DATE,
    documento_id        BIGINT REFERENCES documento(id)  -- de dónde salió
);

CREATE TABLE IF NOT EXISTS iniciativa (
    id                  BIGSERIAL PRIMARY KEY,
    documento_id        BIGINT REFERENCES documento(id),
    legislatura_id      SMALLINT REFERENCES legislatura(id),
    numero_expediente   TEXT,
    tipo                TEXT,
    titulo              TEXT NOT NULL,
    fecha_presentacion  DATE,
    situacion           TEXT,
    url_original        TEXT,
    metadatos           JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS votacion (
    id                  BIGSERIAL PRIMARY KEY,
    documento_id        BIGINT REFERENCES documento(id),
    iniciativa_id       BIGINT REFERENCES iniciativa(id),
    camara              TEXT NOT NULL CHECK (camara IN ('congreso','senado')),
    legislatura_id      SMALLINT REFERENCES legislatura(id),
    sesion              TEXT,
    fecha               DATE NOT NULL,
    titulo              TEXT,
    n_si                INTEGER,
    n_no                INTEGER,
    n_abstencion        INTEGER,
    n_no_vota           INTEGER,
    resultado           TEXT,
    url_original        TEXT
);

CREATE TABLE IF NOT EXISTS voto (
    id              BIGSERIAL PRIMARY KEY,
    votacion_id     BIGINT NOT NULL REFERENCES votacion(id),
    persona_id      BIGINT REFERENCES persona(id),
    grupo_id        INTEGER REFERENCES grupo_parlamentario(id),
    sentido         TEXT NOT NULL
                    CHECK (sentido IN ('si','no','abstencion','no_vota')),
    UNIQUE (votacion_id, persona_id)
);

-- ============================================================================
-- BLOQUE 4 — VISTAS DE APOYO
-- ============================================================================

-- Estado de cada fuente, para mostrarlo en la web con honestidad.
CREATE OR REPLACE VIEW v_estado_fuentes AS
SELECT
    f.codigo,
    f.nombre,
    f.organismo,
    f.licencia,
    f.ultima_consulta_ok,
    f.ultima_consulta_error,
    (SELECT COUNT(*) FROM documento d WHERE d.fuente_id = f.id) AS n_documentos,
    (SELECT e.estado FROM ejecucion_ingesta e
      WHERE e.fuente_id = f.id ORDER BY e.inicio DESC LIMIT 1) AS ultimo_estado
FROM fuente f
ORDER BY f.codigo;

-- Versión vigente de cada documento, que es lo que se enseña por defecto.
CREATE OR REPLACE VIEW v_documento_vigente AS
SELECT
    d.id, d.fuente_id, f.codigo AS fuente, d.identificador_oficial, d.tipo,
    d.titulo, d.url_original, d.fecha_publicacion, d.fecha_actualizacion_origen,
    d.ultima_consulta, d.estado_validacion,
    v.id AS version_id, v.numero_version, v.detectado_en, v.contenido_texto,
    (SELECT COUNT(*) FROM documento_version dv
      WHERE dv.documento_id = d.id) AS n_versiones
FROM documento d
JOIN fuente f ON f.id = d.fuente_id
LEFT JOIN documento_version v
       ON v.documento_id = d.id AND v.es_vigente;

-- ============================================================================
-- BLOQUE 5 — AJUSTES POSTERIORES
-- Cambios sobre el esquema inicial. Se escriben de forma que puedan
-- aplicarse una y otra vez sin romper nada, para que valgan tanto en una
-- instalación nueva como en una que ya existía.
-- ============================================================================

-- El nombre de pila deja de ser obligatorio.
--
-- Por qué: no todas las fuentes separan nombre y apellidos. El Congreso
-- publica "Apellidos, Nombre" y se puede partir; el BOE escribe el nombre
-- completo seguido ("doña María Marcos Salvador") y ahí NO hay forma de
-- saber dónde acaba el nombre y empiezan los apellidos sin adivinar. Como
-- estos son nombres de personas reales a las que se atribuyen cargos
-- públicos, se prefiere dejar el campo vacío antes que rellenarlo a ojo.
-- `nombre_completo` sigue siendo obligatorio y es el que se muestra.
ALTER TABLE persona ALTER COLUMN nombre DROP NOT NULL;
