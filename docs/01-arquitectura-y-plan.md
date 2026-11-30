# POLÍTICA 360 — Fase 1: Análisis, arquitectura y plan de MVP

Documento de planificación. **Nada de código todavía.**
Fecha del análisis: 30/11/2026.

---

## 0. Verificación real de las fuentes (hecha hoy, no supuesta)

Me pediste no inventar conexiones. Esto es lo que he probado **de verdad** contra los servidores:

| Fuente | Estado real | Interfaz | ¿Clave? | Veredicto |
|---|---|---|---|---|
| **BOE** | ✅ Funciona | API REST JSON/XML | No | **Excelente.** La mejor fuente del proyecto |
| **INE** | ✅ Funciona | API REST JSON (Tempus3) | No | **Excelente** |
| **Congreso** | ⚠️ Mixto | Ficheros XML/JSON/CSV + ZIP | No | Datos sí, acceso automático problemático |
| **Senado** | ❌ Bloqueado | Sin verificar | ? | Pendiente |
| **datos.gob.es** | ⚠️ Protegido | API REST | No | Portada sí, catálogo bloqueado por anti-bots |
| **Contratación (PLACSP)** | ⚠️ Dudoso | Ficheros ATOM | No | La URL de sindicación no devolvió el fichero esperado |
| **Banco de España** | ⬜ Sin verificar | — | — | Pendiente |
| **Portal Transparencia** | ⬜ Sin verificar | — | — | Pendiente |
| **Tribunal de Cuentas** | ⬜ Sin verificar | — | — | Pendiente |

### Lo que funciona y cómo (comprobado)

**BOE — API de sumario diario**
```
https://www.boe.es/datosabiertos/api/boe/sumario/AAAAMMDD
```
Devuelve JSON (con cabecera `Accept: application/json`). El sumario del 27/11/2026 pesó **334 KB** y contenía **114 disposiciones** repartidas en 7 secciones. Sin clave, sin registro.

**BOE — Legislación consolidada**
```
https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{ID}/metadatos
```
Probado con la Constitución (`BOE-A-1978-31229`). Devuelve metadatos estructurados e incluye **`fecha_actualizacion`** — justo el campo que necesitamos para detectar cambios y cumplir tu requisito de trazabilidad.

**INE — API Tempus3**
```
https://servicios.ine.es/wstempus/js/ES/OPERACIONES_DISPONIBLES
```
Devuelve JSON con todas las operaciones estadísticas. Sin clave.

**Congreso — qué publica realmente**
No tiene API. Publica **ficheros estáticos** en `/webpublica/opendata/` en XML, JSON y CSV:
- Diputados activos, de baja, históricos por legislatura (I a XV)
- Declaraciones de intereses económicos
- Iniciativas: proyectos de ley, proposiciones de ley, iniciativas aprobadas
- Intervenciones (por iniciativa y cronológicas)
- **Votaciones: solo en ZIP**, una por sesión plenaria

Problema: **el nombre del fichero lleva un sello de tiempo** (`DiputadosActivos__20261130050005.json`). No hay URL estable: hay que leer la página HTML cada vez para descubrir el enlace del día.

---

## 1. Riesgos técnicos (ordenados por gravedad)

### 🟠 R1 — Congreso y Senado filtran por dirección de origen
Ambos están detrás de CDN con protección anti-bot (Akamai). Desde este servidor, toda petición automática a `www.congreso.es` devuelve **403 Access Denied**, incluidos los ficheros de datos abiertos y el propio `robots.txt`. El Senado devuelve 403 siempre.

**ACTUALIZACIÓN (30/11/2026) — hipótesis confirmada y riesgo reevaluado.**

Se ha podido leer el `robots.txt` del Congreso, y **no restringe sus datos
abiertos**: sus únicas reglas `Disallow` apuntan a PDFs concretos de
oposiciones y boletines. Ni `/es/opendata/` ni `/webpublica/opendata/`
aparecen, y no define `Crawl-delay` ni reglas para robots concretos. Su página
de datos abiertos tampoco impone condiciones de frecuencia.

Conclusión: **el Congreso no prohíbe el acceso automatizado a sus datos
abiertos.** El 403 no es una decisión suya, sino su CDN filtrando por
dirección de origen. Se ha comprobado además que un navegador real
(Playwright) recibe el mismo 403 desde este servidor, lo que confirma que el
filtro es por IP de centro de datos y no por el tipo de cliente.

Esto rebaja el riesgo de ALTO a MEDIO: deja de ser un problema legal o ético
y pasa a ser un problema de dónde se ejecuta el conector. Desde una conexión
doméstica normal debería funcionar.

**No se ha intentado esquivar el filtro falsificando identidad, y no debemos
hacerlo**: es exactamente el tipo de práctica que destruiría la credibilidad
de una plataforma que se presenta como transparente. El conector comprueba
`robots.txt` en cada ejecución y se detiene solo si algún día el Congreso
decide restringir estas rutas.

Opciones legítimas, en orden de preferencia:
1. Ejecutar los conectores **desde tu ordenador** (conexión doméstica). Hay que probarlo.
2. Usar un **navegador real automatizado** (Playwright) a ritmo humano y respetando los límites del servidor.
3. Buscar los mismos datos **republicados en `datos.gob.es`**.
4. **Escribir al Congreso** pidiendo acceso para reutilización. Es gratis y es la vía correcta.

**Esto es lo primero que hay que resolver. Sin ello no hay módulo parlamentario automático.**

### 🔴 R2 — El "Verificador de información" es la pieza más peligrosa
Lo que describes es un sistema de *fact-checking* automatizado sobre política. Si se equivoca con una afirmación de un partido, el daño reputacional (y potencialmente legal) es grave e inmediato.

Mitigaciones obligatorias:
- El veredicto lo da **la documentación recuperada**, nunca el criterio del modelo.
- Nunca la etiqueta "falso": usamos tus cinco categorías, que ya están bien planteadas.
- Si hay menos de N documentos relevantes por encima de un umbral de similitud → **"No hay evidencia suficiente"**, sin excepción.
- Mostrar siempre los fragmentos literales citados, para que el usuario juzgue por sí mismo.
- Aviso visible: *"Esto es una búsqueda documental automática, no un dictamen."*

### 🔴 R3 — Alucinación del modelo en terreno político
Un modelo pequeño local (7-8B) **inventará** cifras de votaciones y nombres de leyes si se le deja. Mitigación: respuestas **extractivas** (el modelo redacta solo a partir de los fragmentos recuperados), cita obligatoria, y validación posterior de que cada cifra de la respuesta aparece literalmente en algún fragmento. Si no aparece, se bloquea la respuesta.

### 🟠 R4 — La licencia del Congreso no es estándar
Su aviso legal no usa Creative Commons. Exige cinco condiciones: no alterar el contenido, no desnaturalizar el sentido, citar la fuente, **mencionar la fecha de última actualización**, y uso diligente.

Consecuencia de diseño, no opcional: **cada dato en pantalla debe llevar fuente y fecha de actualización visibles**, y hay que separar tipográficamente el *dato oficial* del *resumen generado por IA*. Tu requisito de "fuentes oficiales visibles en cada información" ya iba en esa dirección: ahora además es una obligación legal.

### 🟠 R5 — Protección de datos (RGPD)
Los cargos públicos tienen menos expectativa de privacidad en su actividad institucional, pero:
- **Nunca** publicar datos de condenas o procesos penales como si fueran un campo más de la ficha (art. 10 RGPD). Es la vía rápida a una demanda.
- Hace falta un procedimiento de rectificación y un contacto visible.
- Tu regla de "no inferir perfiles ideológicos de los usuarios" es correcta: no registramos qué consulta cada usuario más allá de lo imprescindible.

### 🟠 R6 — No existe forma gratuita de servir un LLM 24/7 en internet
Ollama necesita una máquina encendida con RAM. Ningún plan gratuito de hosting sirve modelos de lenguaje. **En local funciona perfectamente; publicado en internet, no.**

Consecuencia: el MVP público nace **sin asistente IA**, o con el asistente disponible solo cuando tu ordenador esté encendido. Es la limitación más seria del presupuesto 0 €, y no tiene solución técnica, solo decisiones de alcance.

### 🟡 R7 — Rendimiento de Ollama sin tarjeta gráfica
Con 16 GB de RAM y sin GPU, un modelo de 7-8B responde a entre 3 y 10 palabras por segundo. Una respuesta con citas puede tardar **de 20 segundos a 2 minutos**. Es usable para ti, es incómodo para un público amplio. Con menos de 8 GB de RAM hay que bajar a un modelo de 3B, con pérdida notable de calidad.

### 🟡 R8 — Volumen de datos
114 disposiciones al día en el BOE ≈ **42.000 al año**. Con texto completo e índices vectoriales, un año de BOE son varios GB. Los planes gratuitos de base de datos en la nube rondan los 500 MB. **El histórico completo no cabe en la nube gratuita.** En tu disco duro, sí.

### 🟡 R9 — Las fuentes cambian de formato sin avisar
Los ficheros del Congreso con sello de tiempo son frágiles por diseño. Necesitamos que cada conector **falle de forma ruidosa y visible** en vez de guardar datos corruptos en silencio.

### 🟡 R10 — Neutralidad: toda agregación es una decisión editorial
Elegir qué 5 noticias van en portada, o qué indicadores comparan a dos comunidades, **ya es una decisión con sesgo**. No existe el "algoritmo neutral". Lo honesto es: criterios de ordenación **explícitos, publicados y mecánicos** (cronológico, por rango normativo), y evitar rankings de partidos.

### 🟡 R11 — Este contenedor es efímero
Estoy trabajando en un servidor temporal en la nube que se borra tras un tiempo de inactividad. **Todo lo que construyamos hay que subirlo a GitHub o se pierde.**

---

## 2. Herramientas gratuitas necesarias

Ya disponibles aquí: Node 22, Python 3.13, PostgreSQL 16 (cliente), Docker, Git, Playwright + Chromium. 4 CPU, 15 GB RAM, 61 GB libres.

| Pieza | Herramienta | Coste | Nota |
|---|---|---|---|
| Base de datos | PostgreSQL 16 + pgvector | 0 € | En tu ordenador vía Docker |
| Backend / ingesta | Python 3.13 + FastAPI | 0 € | Open source |
| Frontend | Next.js + TypeScript + Tailwind | 0 € | Open source |
| IA local | Ollama + `qwen2.5:7b` o `llama3.1:8b` | 0 € | **Falta instalarlo** |
| Embeddings | `bge-m3` (multilingüe, bueno en español) | 0 € | Vía Ollama |
| Navegador automatizado | Playwright + Chromium | 0 € | Ya instalado aquí |
| Control de versiones | Git + GitHub | 0 € | |
| **Programador de tareas** | **GitHub Actions** | 0 € | **Ilimitado en repos públicos** |
| Gráficos | Recharts o Observable Plot | 0 € | |

**El hallazgo útil para el presupuesto:** GitHub Actions es gratis e ilimitado en repositorios públicos. Eso resuelve la automatización periódica sin servidor propio, siempre que la fuente permita el acceso (ver R1).

⚠️ Las cifras de los planes gratuitos de hosting (Neon, Supabase, Vercel, Render) las verificaremos en la Fase 2 **antes** de depender de ellas. Los planes cambian y no los he comprobado hoy.

---

## 3. Arquitectura propuesta

Propongo **simplificar** tu planteamiento. Tenías frontend + backend completo + ingesta. Mi recomendación es **tres piezas**, no cuatro:

```
        FUENTES OFICIALES
   BOE · INE · Congreso · Senado · PLACSP
                 │
                 ▼
┌────────────────────────────────────────┐
│  1. INGESTA  (Python)                  │
│  Un conector por fuente, misma forma   │
│  descarga → valida → versiona → indexa │
│  Ejecutada por GitHub Actions o cron   │
└────────────────────────────────────────┘
                 │ escribe
                 ▼
┌────────────────────────────────────────┐
│  2. POSTGRESQL + PGVECTOR              │
│  Datos + documentos + versiones +      │
│  vectores. Fuente única de verdad.     │
│  Append-only: nada se sobrescribe.     │
└────────────────────────────────────────┘
          │                    │
   lee directo            solo preguntas IA
          ▼                    ▼
┌──────────────────┐  ┌────────────────────┐
│ 3. WEB (Next.js) │→ │ API IA (FastAPI)   │
│ Portada, fichas, │  │ RAG, verificador   │
│ gráficos, buscar │  │ ↕ Ollama (local)   │
└──────────────────┘  └────────────────────┘
```

**Por qué así:** Next.js lee PostgreSQL directamente para listados y fichas (no tiene sentido duplicar cada consulta en una API intermedia). FastAPI existe **solo** para lo que necesita Python y el modelo: RAG, verificador, búsqueda semántica. Una capa menos que mantener, mismo resultado.

**Si el asistente IA no está disponible, la web sigue funcionando entera.** Eso es deliberado: el 90 % del valor (datos oficiales trazables) no depende del LLM.

### Esquema de base de datos — núcleo de trazabilidad

La parte que hace que esto sea Política 360 y no otra web de noticias:

```
fuente              id, nombre, organismo, url_base, licencia,
                    condiciones_reutilizacion, ultima_consulta_ok

ejecucion_ingesta   id, fuente_id, inicio, fin, estado,
                    n_nuevos, n_modificados, mensaje_error
                    → responde a "¿cuándo se consultó por última vez?"

documento           id, fuente_id, identificador_oficial, tipo, titulo,
                    url_original, fecha_publicacion, fecha_disposicion,
                    primera_consulta, ultima_consulta, estado_validacion

documento_version   id, documento_id, hash_contenido, fecha_version,
                    ruta_fichero_original, detectado_en
                    → historial de modificaciones, NUNCA se borra

fragmento           id, documento_id, version_id, orden, texto,
                    embedding vector(1024)
                    → todo fragmento apunta a su documento y versión
```

Encima de eso, las tablas de dominio: `legislatura`, `partido`, `grupo_parlamentario`, `persona`, `cargo`, `iniciativa`, `votacion`, `voto`, `serie_estadistica`, `valor_serie`.

**Regla de oro: append-only.** Cuando una fuente cambia un documento, se añade una versión nueva. Nunca se pisa la anterior. Así se cumple tu requisito 7 (trazabilidad) de forma estructural, no por buena voluntad.

---

## 4. Orden de construcción revisado

Tus 11 fases están bien pensadas. Hago tres cambios por razones prácticas:

| # | Fase | Cambio respecto a tu plan |
|---|---|---|
| 0 | **Resolver R1: acceso al Congreso** | **NUEVO — y va primero.** Si no se resuelve, cambia todo el alcance |
| 1 | Esqueleto del proyecto + Git + GitHub | Antes que nada más: el contenedor es efímero |
| 2 | Base de datos y modelo de trazabilidad | Tu Fase 4, adelantada |
| 3 | Conector BOE (el que sabemos que funciona) | Empezar por la fuente sólida, no por la difícil |
| 4 | Conector INE | |
| 5 | Conector Congreso | Depende de la Fase 0 |
| 6 | Web: portada, buscador, fichas | Tu Fase 7 |
| 7 | Automatización con GitHub Actions | |
| 8 | RAG + asistente con Ollama | |
| 9 | Verificador documental | El último: es el de mayor riesgo |
| 10 | Seguridad, pruebas, accesibilidad | |
| 11 | Publicación | |

La lógica del cambio: **construir primero sobre lo que sé que funciona** (BOE, INE) y dejar lo incierto (Congreso) y lo peligroso (verificador) para cuando haya una base sólida.

---

## 5. Qué funciona 100 % en local

**Todo.** Sin excepción y sin pagar nada: base de datos, ingesta, web, Ollama, RAG y verificador funcionan enteros en tu ordenador.

Requisitos de tu equipo:
- **16 GB de RAM** → cómodo, modelo de 7-8B
- **8 GB de RAM** → justo, modelo de 3B, calidad menor
- **Menos de 8 GB** → el asistente IA no es viable; el resto sí
- **20-50 GB de disco** según cuánto histórico guardemos
- GPU: no necesaria, pero multiplica la velocidad por 10-20

---

## 6. Limitaciones reales del presupuesto 0 €

Lo que **no** se puede hacer gratis, dicho sin rodeos:

1. **Asistente IA publicado en internet 24/7.** No hay plan gratuito que sirva un LLM. Alternativas: solo en local, o encendido cuando tu ordenador lo esté.
2. **Histórico completo en la nube.** Las bases de datos gratuitas rondan 500 MB; un año de BOE con vectores son varios GB. En la nube iría un subconjunto reciente; el histórico completo vive en tu disco.
3. **Alta disponibilidad.** Los servicios web gratuitos se duermen por inactividad (primera visita: 30-50 segundos de espera).
4. **Uso comercial.** Varios planes gratuitos (Vercel Hobby, entre otros) lo prohíben. Si Política 360 nunca monetiza, no hay problema. Si algún día sí, hay que migrar.
5. **Dominio propio.** Un `.es` cuesta ~10 €/año. Gratis se queda en un subdominio tipo `politica360.vercel.app`.

Ninguna de estas impide construir el producto. Solo acotan **hasta dónde llega sin gastar**.

---

## 7. Propuesta de MVP

Principio: **poco alcance, calidad alta, trazabilidad perfecta.** Más vale un módulo impecable que ocho a medias — sobre todo en un proyecto cuya única ventaja competitiva es la credibilidad.

### Dentro del MVP
- ✅ **BOE**: sumario diario + disposiciones de los últimos 3 meses, con versionado
- ✅ **INE**: 6-8 indicadores clave (población, PIB, paro, IPC, deuda)
- ✅ **Congreso**: diputados, grupos e iniciativas de la legislatura actual *(condicionado a la Fase 0)*
- ✅ **Web**: portada, buscador documental, fichas de diputado y de norma, ficha de fuente con fecha de última consulta
- ✅ **Trazabilidad completa** en pantalla: fuente, fecha, enlace al original, versión
- ✅ **Diseño** según tus capturas: azul marino, blanco, detalles amarillos, menú lateral fijo, buscador global, responsive
- ✅ **Automatización** diaria con GitHub Actions

### Fuera del MVP (fases posteriores)
- ❌ Asistente IA *(local primero, publicado después — ver R6)*
- ❌ Verificador *(el más arriesgado; después de que el RAG demuestre precisión)*
- ❌ Senado *(sin verificar aún)*
- ❌ Contratos y subvenciones *(fuente dudosa, ver tabla)*
- ❌ Territorios autonómicos y municipales *(17 + 8.000 fuentes distintas; es un proyecto en sí mismo)*
- ❌ Cuentas de usuario y alertas *(no aportan valor hasta que haya datos que seguir)*

### Hitos
| Hito | Contenido | Estado al terminar |
|---|---|---|
| H0 | Resolver acceso al Congreso | Sabemos el alcance real |
| H1 | Proyecto + Git + GitHub + BD con trazabilidad | Base que no se pierde |
| H2 | Conector BOE funcionando y probado | **Datos oficiales reales en tu base de datos** |
| H3 | Conector INE | Indicadores económicos |
| H4 | Web: portada, buscador, fichas | **Algo que puedes abrir y usar** |
| H5 | Congreso + automatización diaria | Se actualiza solo |
| H6 | RAG + asistente en local | Preguntas con citas |

No doy fechas: dependen de cuánto tiempo le dediques y de cuántas sorpresas den las fuentes. Sí me comprometo a que **al final de cada hito haya algo que funcione y puedas comprobar tú mismo**, no una promesa.

---

## 8. Decisiones que necesito de ti

1. **¿Dónde ejecutamos el proyecto?** Afecta a todo: Ollama no puede correr aquí y el Congreso bloquea este servidor.
2. **¿Alcance del MVP?** ¿Te parece bien empezar por BOE + INE + Congreso, o prefieres otro orden?
3. **¿Qué hacemos con el Verificador?** Es tu idea más potente y la más peligrosa. Mi recomendación: construirlo, pero el último y con las salvaguardas de R2.

---

*Este documento es el resultado de la Fase 1. No se ha escrito código todavía.*
