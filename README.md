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
| Conector del INE | ✅ Probado con datos reales | 4 indicadores económicos |
| Troceado para búsqueda | ✅ Funcionando | Respeta los párrafos |
| Pruebas automáticas | ✅ 22 pruebas | Sin tocar la red |
| Web | ✅ 5 pantallas | Portada, buscador, economía, fuentes y ficha |
| Asistente de IA (RAG) | ⬜ Pendiente | Necesita Ollama en local |
| Verificador documental | ⬜ Pendiente | El último, por ser el de más riesgo |
| Conector del Congreso | ⚠️ Bloqueado | Ver riesgo R1 |

---

## Cómo ponerlo en marcha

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

---

## Fuentes y condiciones de uso

| Fuente | Estado | Condiciones |
|---|---|---|
| BOE | ✅ API pública, sin clave | Citar fuente y fecha de actualización |
| INE | ✅ API pública, sin clave | Citar al INE; las cifras pueden revisarse |
| Congreso | ⚠️ Bloqueo automatizado | Citar fuente **y fecha de última actualización** |
| Senado | ❌ Sin verificar | Por determinar |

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
