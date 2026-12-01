# POLÍTICA 360

Plataforma ciudadana para consultar la actividad política española a partir de
**información oficial, trazable y verificable**.

Cada dato que se muestra sabe de dónde viene, cuándo se consultó y qué decía
antes. No hay datos inventados ni de relleno: si una cifra está aquí, se puede
seguir el rastro hasta el documento oficial del que salió.

> **Estado: en construcción.** Funcionan la base de datos y los conectores del
> BOE y del INE. La web, el asistente de IA y el verificador documental están
> por hacer. Ver `docs/01-arquitectura-y-plan.md`.

---

## Qué hay construido ahora mismo

| Pieza | Estado | Notas |
|---|---|---|
| Base de datos con trazabilidad | ✅ Funcionando | 15 tablas, histórico protegido |
| Conector del BOE | ✅ Probado con datos reales | Sumario diario + texto de cada disposición |
| Conector del INE | ✅ Probado con datos reales | 4 indicadores nacionales + paro por comunidad |
| Troceado para búsqueda | ✅ Funcionando | Respeta los párrafos |
| Pruebas automáticas | ✅ 42 pruebas | Sin tocar la red |
| Web | ✅ 12 pantallas | Portada, buscador, economía, fuentes, ficha, cámaras, gobierno, partidos, ficha de representante, territorios, asistente y verificador |
| Automatización | ✅ Flujos de GitHub | Pruebas en cada cambio; datos a diario |
| API de IA (FastAPI) | ✅ Funcionando | Asistente y verificador |
| Asistente de IA (RAG) | ⚠️ Escrito, sin probar del todo | Necesita Ollama, ver abajo |
| Verificador documental | ✅ Cifras sin IA · ⚠️ textos sin probar | Las cifras se comprueban contra el INE sin modelo |
| Conector del Congreso | ⚠️ Escrito, sin ejecutar | Su CDN filtra los servidores en la nube; ver abajo |
| Conector del Senado | ⚠️ Escrito, sin ejecutar | Su servlet de datos, mapeado; ver `docs/02-senado-hallazgos.md` |

---

## Cómo ponerlo en marcha

> **¿En Windows y sin experiencia técnica?** Sigue
> [`docs/03-instalacion-windows.md`](docs/03-instalacion-windows.md): cuatro
> programas y un solo comando.

### La vía rápida

```bash
python preparar.py --instalar
```

Arranca la base de datos en Docker, prepara el entorno de Python, crea las
tablas y trae los primeros datos. El resto de esta sección explica cómo
hacerlo a mano.

Necesitas **Python 3.11 o superior** y **PostgreSQL 16** con la extensión
`pgvector`. No hace falta pagar nada.

### 1. Base de datos

```bash
sudo apt install postgresql-16 postgresql-16-pgvector
```

```bash
sudo -u postgres psql -c "CREATE USER p360 WITH PASSWORD 'p360_local';"
```

```bash
sudo -u postgres psql -c "CREATE DATABASE politica360 OWNER p360;"
```

```bash
sudo -u postgres psql -d politica360 -f db/schema.sql
```

### 2. Entorno de Python

```bash
python3 -m venv .venv && ./.venv/bin/pip install -r ingesta/requirements.txt
```

### 3. Comprobar que todo responde

```bash
cd ingesta && ../.venv/bin/python -m politica360.cli estado
```

---

## Uso

Todos los comandos se lanzan desde la carpeta `ingesta/`.

Comprobar el estado del sistema y de cada fuente:

```bash
../.venv/bin/python -m politica360.cli estado
```

Traer el BOE de los últimos 7 días:

```bash
../.venv/bin/python -m politica360.cli boe --dias 7
```

Traer un día concreto, limitando a 10 disposiciones (útil para probar):

```bash
../.venv/bin/python -m politica360.cli boe --fecha 2026-11-27 --limite 10
```

Actualizar los indicadores económicos del INE:

```bash
../.venv/bin/python -m politica360.cli ine --periodos 60
```

Trocear los documentos para que el buscador pueda encontrarlos:

```bash
../.venv/bin/python -m politica360.cli fragmentar
```

Ejecutar las pruebas:

```bash
../.venv/bin/python -m pytest tests/ -q
```

### El asistente de IA

Necesita [Ollama](https://ollama.com) corriendo en tu ordenador. Es gratis, no
envía nada a internet y los modelos se descargan una sola vez.

```bash
ollama pull bge-m3 && ollama pull qwen2.5:7b
```

Comprobar si todo está listo:

```bash
../.venv/bin/python -m politica360.cli ia
```

Generar los vectores (una vez, y luego solo para los documentos nuevos):

```bash
../.venv/bin/python -m politica360.cli vectorizar
```

Preguntar:

```bash
../.venv/bin/python -m politica360.cli preguntar "qué regula el Real Decreto 1034/2026"
```

Extraer nombramientos y ceses de altos cargos del BOE ya recopilado:

```bash
../.venv/bin/python -m politica360.cli gobierno
```

Comprobar qué dicen los documentos sobre una afirmación:

```bash
../.venv/bin/python -m politica360.cli verificar "se ha aprobado un plan de vivienda"
```

Para usar el asistente y el verificador **desde la web**, hay que arrancar
además la API (en otra ventana de terminal):

```bash
cd ingesta && ../.venv/bin/uvicorn politica360.api:app --port 8000
```

**Sin Ollama el sistema no se rompe**: avisa de que el asistente no está
disponible y muestra igualmente los documentos oficiales que coinciden con la
consulta.

⚠️ **Advertencia honesta:** el código del asistente se escribió en un entorno
sin acceso a Ollama, así que las barreras anti-invención están probadas (42
pruebas, incluidas las que detectan cifras inventadas), pero la conversación
real con el modelo **no se ha podido ejecutar todavía**. Hasta que no se
pruebe en una máquina con Ollama, dalo por verificado solo a medias.

### La web

Desde la carpeta `web/`, la primera vez:

```bash
npm install
```

Para trabajar en ella, con recarga automática:

```bash
npm run dev
```

Y se abre en http://localhost:3000

Para la versión optimizada:

```bash
npm run build && npm run start
```

Pantallas disponibles: portada, buscador documental, economía, fuentes y la
ficha de cada documento con su historial de versiones.

---

## Cómo está organizado

```
db/schema.sql          Modelo de datos y candados de trazabilidad
ingesta/politica360/
  config.py            Ajustes por variables de entorno
  db.py                Acceso a la base de datos
  cli.py               Comandos de consola
  conectores/
    base.py            Lógica común: versionado, registro, descargas
    boe.py             Boletín Oficial del Estado
    ine.py             Instituto Nacional de Estadística
  fragmentador.py      Troceado de textos para el buscador
datos/originales/      Copia literal de cada documento descargado
docs/                  Arquitectura, riesgos y plan
web/
  app/                 Páginas (Next.js 16, App Router)
  componentes/         Sello de fuente, menú, buscador, gráficos
  lib/                 Conexión y consultas a la base de datos
```

### Una nota sobre el diseño

El amarillo **no es decorativo**: se reserva para señalar la procedencia de la
información. Si apareciera en cualquier sitio dejaría de significar nada; así,
el ojo aprende que el amarillo quiere decir «de dónde sale este dato».

Los gráficos se dibujan en SVG, sin librería: para una línea con ejes no
compensa añadir cientos de kilobytes de dependencia. Cuando una serie cruza el
cero, el área se rellena desde el cero y no desde el fondo, porque lo contrario
haría que una caída pareciera una subida.

---

## Las tres reglas que no se negocian

**1. El histórico no se toca.** Cuando una fuente modifica un documento se
añade una versión nueva; la anterior se conserva. No es una convención: la
base de datos lo impide con *triggers*. Intentar borrar una versión lanza un
error.

**2. Los fallos se ven.** Si una fuente cambia de formato, renombra una serie
o deja de actualizarse, el conector avisa en vez de guardar datos dudosos en
silencio. Un dato corrupto que nadie detecta es peor que un error visible.

**3. No se esquivan los controles de acceso.** Varias webs oficiales bloquean
el acceso automatizado. No falsificamos identidad para saltarnos esos
controles: buscamos vías legítimas o lo dejamos documentado como limitación.
Una plataforma que presume de transparencia no puede construirse a escondidas.

**4. La IA no puede inventarse una cifra.** Antes de mostrar cualquier
respuesta generada, se comprueba que **todas** las cifras que contiene
aparecen en los documentos recuperados. Si alguna no aparece, la respuesta se
bloquea y se muestran los documentos en su lugar. Las instrucciones al modelo
dependen de que el modelo obedezca; esta comprobación, no.

---

## Fuentes y condiciones de uso

| Fuente | Estado | Condiciones |
|---|---|---|
| BOE | ✅ API pública, sin clave | Citar fuente y fecha de actualización |
| INE | ✅ API pública, sin clave | Citar al INE; las cifras pueden revisarse |
| Congreso | ⚠️ Filtra servidores en la nube | Citar fuente **y fecha de última actualización** |
| Senado | ⚠️ Conector escrito | **Sin poder leer** (su página da error 500) |

El Congreso **no usa una licencia estándar**: exige citar la fuente y la fecha
de última actualización, y no desnaturalizar el contenido. Por eso la interfaz
debe mostrar siempre fuente y fecha, y separar con claridad el dato oficial
del resumen generado automáticamente.

---

## Advertencias importantes

- **Esto no es la fuente oficial.** El texto que da fe es el publicado por el
  organismo correspondiente. Aquí siempre hay un enlace al original.
- **Los organismos revisan sus cifras.** El INE corrige datos publicados. Por
  eso se guarda el historial de revisiones en lugar de pisar el valor anterior.
- **Neutralidad.** Toda forma de ordenar o agregar información es una decisión
  editorial. Los criterios que se usen deben ser mecánicos y estar publicados.

## Licencia

Por decidir. La intención es que sea software libre.


---

## Sobre el Congreso de los Diputados

Su conector está escrito y probado en todo lo que no necesita red, pero **no
se ha podido ejecutar contra sus servidores**.

**Lo que SÍ está comprobado (30/11/2026):** su `robots.txt` no restringe
`/es/opendata/` ni `/webpublica/opendata/`. Sus únicas prohibiciones son PDFs
concretos de oposiciones y boletines, y no define `Crawl-delay`. Su página de
datos abiertos no impone condiciones de frecuencia. Es decir: **el Congreso no
prohíbe el acceso automatizado a sus datos abiertos.**

**Lo que bloquea:** su CDN rechaza las peticiones que llegan desde centros de
datos, incluidas las de un navegador real. Es un filtro por dirección de
origen, no una decisión del Congreso. **Desde una conexión doméstica normal
debería funcionar.**

El conector comprueba `robots.txt` en cada ejecución y se detiene solo si
algún día esas rutas pasan a estar restringidas.

Para probarlo desde tu ordenador:

```bash
cd ingesta && ../.venv/bin/python -m politica360.cli congreso
```

Si funciona, descargará los ficheros de diputados e iniciativas y normalizará
los diputados en activo con su grupo parlamentario y circunscripción.

**Limitación conocida de la fuente:** el Congreso no asigna un identificador
propio a cada diputado, solo el nombre. Se usa el nombre como identificador,
lo que fallaría con dos personas homónimas en la misma legislatura.


## Sobre el Senado

**Ya hay conector del Senado**, escrito sobre su servlet de datos abiertos
una vez localizado y mapeado. El detalle está en
[`docs/02-senado-hallazgos.md`](docs/02-senado-hallazgos.md).

Su web está tras el mismo filtro que la del Congreso y devuelve 403 desde
servidores en la nube, incluido su propio `robots.txt`. La diferencia con el
Congreso es decisiva:

| | Congreso | Senado |
|---|---|---|
| ¿Se pudo leer su `robots.txt`? | Sí | **No** |
| ¿Permite el acceso automatizado? | Sí, comprobado | **No se sabe** |
| ¿Se conocen sus condiciones de uso? | Sí | **No** |

Del Congreso sabemos que no restringe sus datos abiertos, así que su conector
se puede escribir con la conciencia tranquila. Del Senado **no sabemos nada**:
ni qué publica, ni en qué formato, ni bajo qué condiciones, ni si permite el
acceso automatizado.

Escribir un conector en esas circunstancias sería inventarse la fuente y
asumir un permiso que nadie ha comprobado. Así que no se ha escrito.

**Cómo desbloquearlo:** ejecuta el diagnóstico desde tu ordenador. No hace
falta instalar la base de datos ni nada más: solo Python y `requests`.

```bash
pip install requests
```

```bash
python comprobar-fuentes.py
```

Si el Senado responde desde tu conexión, podremos leer sus condiciones y su
catálogo, y entonces sí construir el conector sobre algo real.
