# El Senado: qué publica y cómo

Registro de lo averiguado sobre los datos abiertos del Senado, todo
**comprobado desde una conexión doméstica** (desde servidores en la nube su
web devuelve 403).

Fecha de la comprobación: 30/11/2026.

---

## Lo que permite

Su `robots.txt` (2.622 caracteres, legible desde una conexión normal):

| Ruta | Estado |
|---|---|
| `/web/relacionesciudadanos/` | permitido |
| `/legis15/` | permitido |
| `/opendata/` | permitido |
| `/contratos/` | permitido |

**No restringe ninguna de las rutas que nos interesan.**

⚠️ Su página de condiciones de reutilización
(`.../catalogodatos/reutilizacion/index.html`) **devuelve error 500**, igual
que `.../informaciodatosabiertos/index.html`. Es decir: sabemos que su
`robots.txt` permite el acceso, pero **no hemos podido leer las condiciones
de uso que declara**. Hasta que se puedan leer, conviene tratar sus datos con
la misma prudencia que los del Congreso: citar siempre fuente y fecha, y no
alterar el contenido.

---

## Direcciones que funcionan y que no

| Dirección | Resultado |
|---|---|
| `.../datosabiertos/index.html` | **500** |
| `.../datosabiertos/` | **500** |
| `.../datosabiertos/catalogodatos/index.html` | **200**, 39 KB ✅ |
| `.../catalogodatos/reutilizacion/index.html` | **500** |
| `.../catalogodatos/sesionesplenariascd/votacionescd/index.htm` | **404** |
| `https://www.senado.es/` | **200**, 38 KB |

La puerta de entrada buena es **`catalogodatos/index.html`**.

---

## Qué hay en cada sección

| Sección | Tamaño | Ficheros enlazados |
|---|---|---|
| Enmiendas y vetos | 93 KB | **39** ✅ |
| Votaciones | 344 KB | 0 |
| Iniciativas | 413 KB | 0 |
| Mociones | **3,7 MB** | 0 |
| Votaciones de mociones | 583 KB | 0 |
| Interpelaciones | 228 KB | 0 |
| Sesiones plenarias | 92 KB | 0 |

**Enmiendas y vetos** es la única que enlaza ficheros directamente, con un
patrón regular:

```
https://www.senado.es/legis15/expedientes/621/enmiendas/global_enmiendas_vetos_15_621000001.xml
https://www.senado.es/legis15/expedientes/621/enmiendas/global_enmiendas_vetos_15_621000002.xml
```

Estructura: `/legis{N}/expedientes/{tipo}/enmiendas/global_enmiendas_vetos_{N}_{expediente}.xml`

Las demás devuelven páginas grandes sin enlaces a ficheros. Que la de
mociones pese 3,7 MB indica que los datos **sí están ahí**, pero servidos de
otra forma (probablemente generados con JavaScript). Pendiente de averiguar
cómo.

---

## Otros puntos de acceso

**`https://www.senado.es/opendata/chis1.xml`** — responde con 22,3 MB de XML
válido:

```xml
<docCollection BASE="CHIS" DOCS="35692">
  <doc DOCN="000000001"><NUMO>1</NUMO><SIGN>39544</SIGN>
  <AUTO>A</AUTO><TITU>A FERNANDO VII EL DESEADO. HIMNO CANTADO...
```

Son 35.692 documentos, pero del **fondo histórico y bibliográfico**, no de
actividad parlamentaria. Útil para investigación histórica; no sirve para el
seguimiento de la política actual.

**Contratos**, enlazados desde el catálogo y también registrados en
`datos.gob.es` (10 conjuntos):

```
https://www.senado.es/contratos/xml/mayores/Listacontmayor_2017.xml  … hasta 2025
https://www.senado.es/contratos/xml/menores/lista_menores_2024.xml  … y 2025
```

**Senadores**: `/legis15/senadores/csv/SenadoresRedesSociales.csv`

**Presupuesto y ejecución**, en `/web/wcm/idc/groups/public/@cta_trans/...`:
`presupuesto_csv_2023.csv` y `ejecucion_csv_2022.csv`

---

## Estado y qué falta

**Se puede construir ya:** contratos (2017-2025) y enmiendas y vetos de la
legislatura XV. Ambos en XML, con patrón de direcciones regular.

**Falta averiguar:** cómo se sirven votaciones, iniciativas y mociones, que
es lo que de verdad interesa para seguir la actividad parlamentaria.

**Falta leer:** sus condiciones de reutilización, bloqueadas por un error de
su propio servidor.

**No sirve para el proyecto:** `chis1.xml`, por ser fondo histórico.
