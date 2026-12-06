# Ofensivo-o-no
Analizador de cadenas de texto que arroja si la cadena es ofensiva o no ofensiva

## Estructura

```
datos/
  recoleccion/               # scripts que juntan textos y léxico
    youtube_comentarios.py   # descarga comentarios con la API oficial de YouTube y los prefiltra
    lexico_mx.csv            # léxico mexicano (termino, categoria, nota) para el prefiltro
    canales_mx.txt           # canales a recolectar (noticieros, deportes, etc.)
    diccionarios_web.py      # descarga "diccionarios de groserías" web y extrae términos + frases
    depurar_candidatos.py    # limpia los términos candidatos (inglés, traducciones, duplicados)
    fuentes_groserias.txt    # URLs de esos diccionarios
    redes_sociales.py        # extrae comentarios de páginas guardadas de X, Reddit y Facebook
  acumulador/                # bookmarklet: junta en un solo HTML lo que ves al hacer scroll
  procesamiento/
    unir_corpus.py           # junta todos los corpus etiquetados (propios y externos) en uno
    construir_dataset.py     # genera datos sintéticos + aumentación ruidosa y junta corpus
modelo/                      # entrenamiento y evaluación de la red (pendiente)
```

## Datos de trabajo: carpeta de Google Drive

Los datos **no** viven en el repo (tienen texto de terceros): todos los CSV y HTML de trabajo están en una
carpeta privada de Google Drive, `Mi unidad/ML/ofensivo_no_ofensivo/` (si la carpeta `ML ` tiene un espacio al
final, quítaselo: Windows no maneja bien esos nombres). Es la única copia que se edita; el notebook `notebooks/etiquetador_colab.ipynb` la usa directamente y,
con Google Drive para escritorio, en Windows aparece como `G:\Mi unidad\ML\ofensivo_no_ofensivo\`.

```
ofensivo_no_ofensivo/
  html_redes/                      # HTML del acumulador (X, Reddit, Facebook)
  html_crudo/                      # caché de los diccionarios web (diccionarios_web.py descargar)
  lexico_mx.csv                    # léxico de trabajo (fuente de verdad; el del repo es solo una copia publicada)
  fuentes_objetivo.csv             # cuentas, subreddits y búsquedas a recolectar (+ avance)
  comentarios_redes.csv            # comentarios extraídos y etiquetados (lo actualiza el notebook)
  comentarios_redes_bitacora.csv   # cada etiqueta al momento (recuperación)
  comentarios_redes_*.csv/.json/.txt  # cachés de los modelos, auditoría y estado: los crea el notebook
  frases_diccionarios.csv          # frases de ejemplo de los diccionarios web
  lexico_candidatos.csv            # términos candidatos para el léxico
  propuesta_lexico.csv             # términos propuestos (formato de `fusionar`)
```

Todos los scripts usan rutas relativas a la carpeta donde los corres, así que para usar los datos de Drive
desde tu laptop **corre los scripts estando en esa carpeta** y llámalos con la ruta del repo (en PowerShell):

```powershell
$REPO = "C:\Users\mende\Music\Ofensivo-o-no\datos"
cd "G:\Mi unidad\ML\ofensivo_no_ofensivo"
python "$REPO\recoleccion\redes_sociales.py" extraer --lexico lexico_mx.csv --fuentes fuentes_objetivo.csv
python "$REPO\recoleccion\diccionarios_web.py" extraer --lexico lexico_mx.csv
python "$REPO\recoleccion\diccionarios_web.py" fusionar --candidatos propuesta_lexico.csv --lexico lexico_mx.csv
```

Los comandos de las secciones siguientes funcionan igual: solo cambia la carpeta desde la que los corres.
Para publicar el léxico en el repo, copia el `lexico_mx.csv` de Drive a `datos/recoleccion/` antes del commit.

## 1. Recolectar comentarios mexicanos (YouTube)

1. Crea un proyecto en Google Cloud Console, habilita **YouTube Data API v3** y genera una API key.
2. Instala dependencias y define la key:
   ```bash
   pip install -r requirements.txt
   export YOUTUBE_API_KEY="tu_api_key"          # Windows: set YOUTUBE_API_KEY=...
   ```
3. Descomenta y verifica los canales en `datos/recoleccion/canales_mx.txt`, luego:
   ```bash
   cd datos/recoleccion
   python youtube_comentarios.py --canales canales_mx.txt --videos-por-canal 10 \
          --max-por-video 300 --lexico lexico_mx.csv --salida comentarios_crudos.csv
   ```
   También puedes pasar videos sueltos: `--videos ID1 ID2` o un `.txt` con IDs.
   Con `--orden time` trae los comentarios más recientes en vez de los más votados: salen más
   comentarios ofensivos, que casi nunca llegan arriba por likes. Puedes correr ambos órdenes.

La cuota gratuita es de 10,000 unidades diarias; cada página de 100 comentarios cuesta 1.
El script no usa `search.list` (cuesta 100) y se detiene al llegar a `--presupuesto`.

### Salida
`comentarios_crudos.csv` con las columnas
`id, texto, video_id, fuente, sugerencia, terminos_lexico, etiqueta`.

- `sugerencia` es solo un **prefiltro** con el léxico: `candidato_ofensivo`, `revisar`
  (groserías de contexto o amistosas) o `candidato_no_ofensivo`.
- `etiqueta` está vacía: se llena a mano (1 = ofensivo, 0 = no ofensivo) siguiendo los criterios
  de Díaz-Torres et al. (2020), *Defining Linguistic Criteria to build a Mexican Spanish Dataset*.

### Privacidad
No se guarda nombre ni ID del autor; el ID del comentario se reemplaza por un hash, y las
menciones y enlaces se sustituyen por `@usuario` y `<URL>`. Los `.csv` están en `.gitignore`:
no subas los comentarios crudos al repo.

## 2. Complementar el léxico y el corpus con diccionarios web

`diccionarios_web.py` baja páginas de "diccionarios de groserías mexicanas", extrae cada
término con su definición y sus **frases de ejemplo**, y propone categoría y etiqueta.

```bash
cd datos/recoleccion
python diccionarios_web.py descargar --urls fuentes_groserias.txt     # -> html_crudo/
python diccionarios_web.py extraer --lexico lexico_mx.csv             # -> 2 CSV de salida
python depurar_candidatos.py --lexico lexico_mx.csv                # quita inglés y traducciones
# revisa lexico_candidatos.csv: escribe "si" o "no" en la columna `aprobar`
# (puedes corregir `categoria` y escribir una `nota`), guarda y luego:
python diccionarios_web.py fusionar --lexico lexico_mx.csv
# alternativa automática, sin revisión manual:
python diccionarios_web.py extraer --lexico lexico_mx.csv --fusionar --min-fuentes 2
```

- **Descarga**: respeta `robots.txt`, espera `--espera` segundos entre peticiones al mismo
  sitio y guarda caché (no vuelve a bajar). Si un sitio bloquea bots, guarda la página desde tu
  navegador ("Guardar como…", solo HTML) dentro de `html_crudo/`: `extraer` procesa todo `.html`.
- **Extracción**: combina `<dl>`, tablas, encabezados numerados ("4. Pinche", "¿Qué significa
  X?") y viñetas "**Término**: definición". Son ejemplos lo que sigue a "Ejemplo:", el texto en
  cursiva/`<blockquote>` y las frases entre comillas que contienen el término.
- **Categoría del término** (`ofensivo | contexto | neutro`): léxico existente →
  reglas sobre la definición → red neuronal pequeña (MLP, TF-IDF de n-gramas de caracteres)
  entrenada con lo anterior para lo que las reglas no deciden. Con baja confianza → `revisar`.
  - `ofensivo`: insulto casi siempre (pendejo, culero).
  - `contexto`: grosería que puede ofender o ser amistosa según la frase (pinche, güey, no mames).
  - `neutro`: mexicanismo que no es grosería (padrísimo, chamba, neta).
  La categoría `amistoso` del esquema anterior se lee como `contexto`; para convertir tu léxico:
  `python diccionarios_web.py migrar --lexico lexico_mx.csv`.
- **Salidas**: `lexico_candidatos.csv` (para revisar) y `frases_diccionarios.csv`
  (`id, texto, fuente, termino, categoria_termino, sugerencia, terminos_lexico, etiqueta`),
  que se puede pasar como `--corpus` a `construir_dataset.py`. Las frases de términos de
  `contexto` quedan con `etiqueta` vacía para que las etiquetes a mano; la `sugerencia` dice
  `candidato_ofensivo` si hay insulto directo o `probable_no_ofensivo` si no.
- `depurar_candidatos.py` limpia `lexico_candidatos.csv`: corta traducciones pegadas
  ("naco -- tacky", "chido = cool", "fresa (snob)" → "naco", "chido", "fresa"), descarta
  términos en inglés y encabezados ("asshole", "mexican slang meaning") y une los duplicados
  que resultan, conservando tus marcas. Reescribe el archivo (respaldo `.bak`) y manda lo
  descartado, con su `motivo`, a `lexico_candidatos_descartados.csv`. Usa `wordfreq` para
  distinguir inglés de español; las groserías que no aparecen en ningún corpus se conservan.
  `extraer` ya aplica la misma limpieza, pero conviene correrlo sobre archivos viejos.
- `fusionar` pasa al léxico solo los candidatos con `aprobar` = `si` (también `x`, `1`, `ok`)
  y categoría `ofensivo`, `contexto` o `neutro`; avisa si aprobaste uno con otra categoría.
  No duplica términos y deja respaldo `.bak`. Si vuelves a correr `extraer`, tus marcas,
  categorías corregidas y notas se conservan. Los marcados `no` tampoco entran con `--fusionar`.
- `--fusionar` agrega al léxico solo términos nuevos con `--min-fuentes` sitios distintos y
  `--min-confianza`; deja respaldo `lexico_mx.csv.bak`. La nota dice solo `web (n fuentes)`:
  no se copian definiciones de terceros al repo. No subas el HTML ni los CSV extraídos.

## 3. X, Reddit y Facebook (páginas guardadas desde el navegador)

`redes_sociales.py` **no hace peticiones a ninguna red**: procesa páginas que guardas tú.
Las tres redes prohíben el scraping automatizado, la API de Reddit requiere aprobación manual
desde noviembre de 2025 y la de Facebook solo da comentarios de páginas que administras.
Sirve para dos cosas: sumar comentarios mexicanos al corpus y **hacer crecer el léxico** con
groserías que todavía no tiene.

1. Abre la página con tu sesión y guárdala con Ctrl+S → "Página web, solo HTML" en
   `datos/recoleccion/html_redes/` (puedes usar subcarpetas). **La red se detecta sola.**
   - **X**: busca algo como `pinche lang:es` o `"no mames" lang:es`, o abre las respuestas a un
     noticiero.
   - **Reddit**: abre el hilo (r/mexico, r/mexicocity, fútbol, política), de preferencia en
     `old.reddit.com`, que da un HTML más limpio, y despliega "load more comments".
   - **Facebook**: abre la publicación (p. ej. de un noticiero), cambia el orden a "Todos los
     comentarios" y despliega las respuestas y los "Ver más".

   Estas redes solo dejan en la página lo cercano a la pantalla: guarda varias veces mientras
   bajas; los duplicados se eliminan solos.

   **Más rápido, con el acumulador:** abre `datos/acumulador/instalar_acumulador.html` y
   arrastra el botón a tu barra de marcadores. En la página de X, Reddit o Facebook da clic al
   marcador, **haz scroll tú** (y despliega respuestas), y al terminar pulsa **Descargar**: baja
   un solo `.html` con todo lo que apareció en pantalla, nombrado
   `red_cuenta_titulo_fecha.html` (p. ej. `x_@noticieroMX_Aprobarían_la_reforma_20261204-1141.html`;
   en búsquedas de X: `x_busqueda_<consulta>_…`). Guárdalo en `datos/recoleccion/html_redes/`. **Descargar vacía
   el acumulador solo**, así que puedes pasar a la siguiente publicación sin recargar y el
   siguiente archivo tendrá su propio nombre y solo sus textos (lo ya descargado no se repite).
   **Vaciar** descarta lo acumulado sin preguntar.

   **Recorrer perfil (X):** abre el perfil de una cuenta (p. ej. `x.com/AccionNacional`),
   activa el acumulador, elige cuántas publicaciones (`máx.`, 20 por defecto) y pulsa
   **Recorrer perfil**. Abre una por una las publicaciones propias de la cuenta (salta reposts),
   baja por sus respuestas hasta el final desplegando "Mostrar respuestas", descarga un `.html`
   por publicación y regresa al perfil. Hace pausas al azar (0.5–2.5 s entre scrolls, 7–19 s entre
   publicaciones); da por terminado un hilo tras ~10 s sin respuestas nuevas. Si X muestra errores, espera 3 minutos y, si siguen, se detiene. Recuerda las
   publicaciones ya hechas, así que al volver a pulsarlo continúa donde se quedó. **Detener**
   lo para en cualquier momento y descarga lo que llevaba.
   - La pestaña de X debe quedar **visible** (en su propia ventana, sin minimizar). Si la ocultas,
     X deja de cargar respuestas y el recorrido se pausa solo hasta que vuelva a verse.
   - **Avisos:** al terminar suenan tres notas que suben y la pestaña se marca con ✅. Si se
     interrumpe por errores de X o se pausa porque la pestaña quedó oculta, suenan notas graves y
     la pestaña se marca con ⚠️. Si al pulsar "Recorrer perfil" Chrome pregunta si x.com puede
     mostrar notificaciones y eliges Permitir, también aparece una notificación de Windows que se
     queda hasta que la cierres. Si lo detienes tú, no avisa.
   - La primera vez, Chrome pregunta si el sitio puede **descargar varios archivos**: elige Permitir.
   - ⚠️ Esto **sí es navegación automatizada**: va contra los términos de X y corre con tu
     sesión, así que X puede limitar o suspender la cuenta. Usa una cuenta secundaria, corridas
     cortas y no lo dejes corriendo todo el día.

   **Recorrer subreddit (Reddit):** abre la portada de un subreddit, de preferencia en
   **old.reddit.com** (p. ej. `old.reddit.com/r/chile`, `/r/argentina/new`, `/r/PERU/top`),
   activa el acumulador, elige `máx.` y pulsa **Recorrer subreddit**. Toma una por una las
   publicaciones del listado (salta anuncios y las ya hechas), lee cada una con una petición
   —como abrirla, pero sin salir de la página— y descarga un `.html` por publicación con su
   texto y comentarios. Al acabar la página del listado sigue con la siguiente.
   - En **old.reddit** cada publicación trae hasta 500 comentarios y el recorrido sigue aunque
     la pestaña quede oculta (más lento). En el Reddit nuevo solo salen los primeros comentarios
     y la pestaña debe quedar visible.
   - Pausas al azar de 5–12 s entre publicaciones. Si Reddit responde con error (p. ej. 429 por
     demasiadas peticiones), espera 3 minutos y, si sigue, se detiene. Mismos avisos que en X.
   - ⚠️ También es acceso automatizado y va contra los términos de Reddit: corridas cortas.

   Fuera de los recorridos, el acumulador no navega ni
   hace scroll ni peticiones; guarda solo texto y fecha, sin nombres de usuario. Si editas
   `acumulador.js`, regenera el instalador con `python datos/acumulador/construir_bookmarklet.py`.
2. Ciclo de trabajo:
   ```bash
   cd datos/recoleccion
   python redes_sociales.py extraer  --lexico lexico_mx.csv   # html_redes/ -> comentarios_redes.csv
   # etiqueta la columna `etiqueta` (1 ofensivo, 0 no ofensivo)
   python redes_sociales.py proponer --lexico lexico_mx.csv   # -> lexico_candidatos_redes.csv
   # marca "si"/"no" en `aprobar` (corrige `categoria` si hace falta)
   python diccionarios_web.py fusionar --candidatos lexico_candidatos_redes.csv --lexico lexico_mx.csv
   python redes_sociales.py extraer  --lexico lexico_mx.csv   # re-prefiltra con el léxico nuevo
   ```
   Con los términos nuevos, busca más páginas que los usen y repite.

- **extraer**: lee publicaciones, comentarios y respuestas, y conserva los emojis, la puntuación
  y los emoticonos.
  - **X**: `<article data-testid="tweet">`, incluidos los tweets citados.
  - **Reddit**: `div.thing.comment` en old.reddit, `<shreddit-comment>` en el Reddit nuevo. Descarta `[deleted]`.
  - **Facebook**: `role="article"` de comentarios y sus `dir="auto"`, sin nombres de autor ni botones.
    Sus clases CSS cambian seguido, así que si una página da 0 textos el script lo avisa.

  Reconstruye el CSV desde **todos** los HTML cada vez, pero **conserva tus etiquetas** (por `id`),
  así que al crecer el léxico se actualiza la `sugerencia` sin perder trabajo. Columnas:
  `id, texto, fuente, tipo, fecha, sugerencia, terminos_lexico, etiqueta`
  (compatible con `construir_dataset.py --corpus`).
- **proponer**: compara palabras y bigramas de los textos etiquetados como 1 contra los
  etiquetados como 0 (log-odds suavizado) y propone los que no están en el léxico, con un texto
  de `ejemplo`. Propone `ofensivo` si nunca aparecen en textos no ofensivos y `contexto` si sí.
  Con menos de `--min-etiquetados` (30) textos etiquetados como 1 usa la `sugerencia` del
  prefiltro, que es menos fiable. Funciona también con `comentarios_crudos.csv` de YouTube
  (`--comentarios comentarios_crudos.csv`). Al volver a proponer conserva tus marcas de `aprobar`.
- **Privacidad**: no se guarda usuario, nombre ni ID original; el `id` es un hash del texto y
  las menciones (`@`, `u/`) y enlaces se reemplazan por `@usuario` y `<URL>`. `html_redes/` y
  los CSV están en `.gitignore`: no subas los textos crudos.

## 4. Unir los corpus etiquetados

`unir_corpus.py` junta en un solo `etiquetados.csv` (`texto, etiqueta, origen`) los CSV del repo
y corpus externos (OffendES, MEX-A3T…) en `.csv`, `.tsv`, `.json` o `.jsonl`.

```bash
cd datos/procesamiento
python unir_corpus.py ../recoleccion/comentarios_crudos.csv ../recoleccion/comentarios_redes.csv \
       ../recoleccion/frases_diccionarios.csv offendes_train.tsv --salida etiquetados.csv
```

- Detecta solas las columnas de texto y etiqueta (`texto/text/comment/tweet…`,
  `etiqueta/label/class…`). Si no, indícalas: `"archivo.tsv::col_texto::col_etiqueta::origen"`.
- Entiende `1/0`, `si/no`, `offensive/non-offensive`, OffendES (`OFP`, `OFG` → 1; `NO`, `NOM` → 0)
  y MEX-A3T. Las filas **sin etiquetar se saltan** y las etiquetas que no reconoce se reportan.
- Quita duplicados ignorando mayúsculas, acentos y espacios. Si un texto aparece con etiquetas
  distintas lo descarta (`--conflictos primera` para quedarte con la primera).
- Imprime una tabla por archivo: cuántas filas ofensivas, no ofensivas, sin etiqueta y duplicadas.

## 5. Construir el dataset final

`--lexico` acepta `lexico_mx.csv` directamente: los términos `ofensivo` rellenan las plantillas
ofensivas y los `neutro` se agregan a los ejemplos sintéticos no ofensivos. Los de `contexto`
no se usan en sintéticos porque su etiqueta depende de la frase. Sigue aceptando un `.txt`
con un insulto por línea.

```bash
cd datos/procesamiento
python construir_dataset.py --lexico ../recoleccion/lexico_mx.csv --corpus etiquetados.csv --salida dataset.csv
# p. ej. --corpus ../recoleccion/frases_redes.csv (solo usa filas con etiqueta 0/1)
```
Mezcla el corpus etiquetado con ejemplos sintéticos y aplica aumentación ruidosa (puntuación,
emoticonos, leetspeak, letras repetidas, censura) a ambas clases. `--corpus` acepta varios
archivos y salta las filas sin etiqueta `0`/`1`; conserva la columna `origen` y al final dice
cuántas filas son reales y cuántas sintéticas.
