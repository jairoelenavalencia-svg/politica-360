# Montar Política 360 en Windows

Guía completa, pensada para quien no programa. Son cuatro programas que
instalar y luego un solo comando.

Tiempo aproximado: media hora, casi toda esperando descargas.

---

## Lo que vas a instalar

| Programa | Para qué | ¿Obligatorio? |
|---|---|---|
| **Python** | Ejecuta la recopilación de datos | Sí |
| **Docker Desktop** | La base de datos | Sí |
| **Node.js** | La página web | Solo para ver la web |
| **Ollama** | El asistente de IA | No |

> **¿Por qué Docker y no PostgreSQL a secas?** Porque el proyecto necesita
> una extensión llamada `pgvector`, y en Windows instalarla a mano obliga a
> compilarla, que es un suplicio. Docker trae una imagen que ya la incluye:
> una orden y está lista.

---

## Paso 1 · Python

Si ya escribiste `python --version` y te respondió con un número, sáltate
esto.

Abre el **Símbolo del sistema** (tecla Windows → escribe `cmd` → Enter):

```bash
winget install Python.Python.3.12
```

Cierra la ventana, abre una nueva y comprueba:

```bash
python --version
```

> Si se abre la Microsoft Store en lugar de responder, usa `py` en vez de
> `python` en todos los comandos de esta guía.

---

## Paso 2 · Docker Desktop

Descárgalo de **https://www.docker.com/products/docker-desktop/** e
instálalo (es un instalador normal, «siguiente, siguiente»).

Luego **ábrelo** y espera a que en la esquina inferior izquierda ponga
**«Running»** en verde. La primera vez tarda un par de minutos.

⚠️ Docker tiene que estar **abierto** siempre que uses el proyecto. Si lo
cierras, la base de datos se para.

---

## Paso 3 · Node.js (solo si quieres ver la web)

Descarga la versión **LTS** de **https://nodejs.org** e instálala.

Comprueba en una ventana nueva:

```bash
node --version
```

---

## Paso 4 · Descargar el proyecto

Si ya lo tienes de antes, bórralo y empieza de cero para no mezclar
versiones.

```bash
cd %USERPROFILE%\Desktop
```

```bash
curl -L -o politica360.zip https://github.com/jairoelenavalencia-svg/politica-360/archive/refs/heads/main.zip
```

```bash
tar -xf politica360.zip
```

```bash
cd politica-360-main
```

---

## Paso 5 · El comando que lo monta todo

```bash
python preparar.py --instalar
```

Esto hace, por ti y en este orden:

1. Comprueba que tienes lo necesario
2. Arranca la base de datos en Docker
3. Crea el entorno de Python del proyecto y descarga sus librerías
4. Crea las 17 tablas
5. Trae los primeros datos: INE, BOE, Congreso y Senado
6. Prepara el buscador

**Tarda varios minutos.** Consulta a los organismos oficiales despacio, a
propósito, para no sobrecargar unos servidores que pagamos entre todos.

Si prefieres montar todo sin descargar datos todavía:

```bash
python preparar.py --instalar --sin-datos
```

---

## Paso 6 · Comprobar que está

```bash
python preparar.py
```

Deberías ver algo así:

```
  [OK] Python 3.12.7
  [OK] Docker en marcha
  [OK] Node.js v22.x
  OK — PostgreSQL 16.x
       Tablas: 17
       pgvector: sí
```

---

## Paso 7 · Ver la web

En una ventana **nueva** del Símbolo del sistema:

```bash
cd %USERPROFILE%\Desktop\politica-360-main\web
```

```bash
npm install
```

(La primera vez tarda unos minutos.)

```bash
npm run dev
```

Y abre **http://localhost:3000** en tu navegador.

Deja esa ventana abierta mientras uses la web. Para pararla, `Ctrl + C`.

---

## Paso 8 · El asistente de IA (opcional)

Descarga **https://ollama.com** e instálalo. Luego, en una ventana del
Símbolo del sistema:

```bash
ollama pull bge-m3
```

```bash
ollama pull qwen2.5:7b
```

Son unos 5 GB entre los dos. Después, genera los vectores de búsqueda:

```bash
cd %USERPROFILE%\Desktop\politica-360-main\ingesta
```

```bash
..\.venv\Scripts\python -m politica360.cli vectorizar
```

Y arranca el servicio de IA, en una ventana aparte:

```bash
..\.venv\Scripts\python -m uvicorn politica360.api:app --port 8000
```

Con eso, el **Asistente político** y el **Verificador de información** de la
web pasan a funcionar.

> Necesitas unos 8 GB de memoria libres. Sin tarjeta gráfica, una respuesta
> puede tardar entre 20 segundos y un par de minutos. **Sin Ollama todo lo
> demás funciona igual**: la web avisa de que el asistente no está
> disponible y muestra los documentos oficiales relacionados.

---

## Uso diario

Desde `politica-360-main`:

**Ver el estado de todo**

```bash
cd ingesta && ..\.venv\Scripts\python -m politica360.cli estado
```

**Traer lo último del BOE**

```bash
cd ingesta && ..\.venv\Scripts\python -m politica360.cli boe --dias 3
```

**Actualizar el Congreso y el Senado**

```bash
cd ingesta && ..\.venv\Scripts\python -m politica360.cli congreso
```

```bash
cd ingesta && ..\.venv\Scripts\python -m politica360.cli senado
```

**Preparar el buscador tras traer datos nuevos**

```bash
cd ingesta && ..\.venv\Scripts\python -m politica360.cli fragmentar
```

**Comprobar qué fuentes responden**

```bash
python comprobar-fuentes.py
```

---

## Si algo falla

**«No se puede conectar con la base de datos»**
Docker Desktop no está abierto, o el contenedor está parado:

```bash
docker compose up -d
```

**«python no se reconoce como un comando»**
Abre una ventana **nueva** del Símbolo del sistema. Si sigue, prueba con
`py` en lugar de `python`.

**El Congreso o el Senado dan error 403**
Sus servidores rechazan ciertas conexiones. Desde una conexión doméstica
suelen funcionar; si aun así fallan, no es culpa tuya ni del programa.
Ejecuta `python comprobar-fuentes.py` para ver el estado real.

**Quiero empezar de cero**

```bash
docker compose down -v
```

```bash
python preparar.py --instalar
```

(El `-v` borra también los datos descargados.)
