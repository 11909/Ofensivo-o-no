# Ofensivo-o-no
Analizador de cadenas de texto que arroja si la cadena es ofensiva o no ofensiva

## Estructura

```
recoleccion/
  youtube_comentarios.py   # descarga comentarios con la API oficial de YouTube y los prefiltra
  lexico_mx.csv            # léxico mexicano (termino, categoria, nota) para el prefiltro
  canales_mx.txt           # canales a recolectar (noticieros, deportes, etc.)
  diccionarios_web.py      # descarga "diccionarios de groserías" web y extrae términos + frases
  fuentes_groserias.txt    # URLs de esos diccionarios
  x_tweets.py              # extrae tweets de páginas de X guardadas y propone términos al léxico
datos/
  construir_dataset.py     # genera datos sintéticos + aumentación ruidosa y junta corpus
```

## 1. Recolectar comentarios mexicanos (YouTube)

1. Crea un proyecto en Google Cloud Console, habilita **YouTube Data API v3** y genera una API key.
2. Instala dependencias y define la key:
   ```bash
   pip install -r requirements.txt
   export YOUTUBE_API_KEY="tu_api_key"          # Windows: set YOUTUBE_API_KEY=...
   ```
3. Descomenta y verifica los canales en `recoleccion/canales_mx.txt`, luego:
   ```bash
   cd recoleccion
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
cd recoleccion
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

## 3. Tweets de X (páginas guardadas desde el navegador)

`x_tweets.py` **no hace peticiones a X** (sus términos prohíben el scraping automatizado):
procesa páginas que guardas tú. Sirve para dos cosas: sumar tweets mexicanos al corpus y
**hacer crecer el léxico** con groserías que todavía no tiene.

1. En X (con tu sesión) busca algo como `pinche lang:es`, `"no mames" lang:es` o abre las
   respuestas a un noticiero, haz scroll y guarda con Ctrl+S → "Página web, solo HTML" en
   `recoleccion/html_x/`. X solo deja en la página los tweets cercanos a la pantalla: guarda
   varias veces mientras bajas; los duplicados se eliminan solos.
2. Ciclo de trabajo:
   ```bash
   cd recoleccion
   python x_tweets.py extraer  --lexico lexico_mx.csv     # html_x/ -> tweets_x.csv
   # etiqueta la columna `etiqueta` de tweets_x.csv (1 ofensivo, 0 no ofensivo)
   python x_tweets.py proponer --lexico lexico_mx.csv     # -> lexico_candidatos_x.csv
   # marca "si"/"no" en `aprobar` (corrige `categoria` si hace falta)
   python diccionarios_web.py fusionar --candidatos lexico_candidatos_x.csv --lexico lexico_mx.csv
   python x_tweets.py extraer  --lexico lexico_mx.csv     # re-prefiltra con el léxico nuevo
   ```
   Con los términos nuevos, guarda más páginas buscándolos en X (`mamerto lang:es`) y repite.

- **extraer**: toma cada `<article data-testid="tweet">` (y los tweets citados), rearma el texto
  con emojis (X los pinta como `<img alt>`) y conserva puntuación y emoticonos. Filtra
  `lang="es"` (desactívalo con `--todos-idiomas`) y textos de menos de `--min-palabras`.
  Reconstruye `tweets_x.csv` desde **todos** los HTML cada vez, pero **conserva tus etiquetas**
  (por `id`), así que al crecer el léxico se actualiza la `sugerencia` sin perder trabajo.
  Columnas: `id, texto, fuente, fecha, sugerencia, terminos_lexico, etiqueta`
  (compatible con `construir_dataset.py --corpus`).
- **proponer**: compara palabras y bigramas de los tweets etiquetados como 1 contra los
  etiquetados como 0 (log-odds suavizado) y propone los que no están en el léxico, con un
  tweet de `ejemplo`. Propone `ofensivo` si nunca aparecen en tweets no ofensivos y `contexto`
  si sí. Con menos de `--min-etiquetados` (30) tweets etiquetados como 1 usa la `sugerencia` del
  prefiltro, que es menos fiable. Si vuelves a proponer, conserva tus marcas de `aprobar`.
- **Privacidad**: no se guarda usuario, nombre ni ID del tweet; el `id` es un hash del texto y
  las menciones y enlaces se reemplazan por `@usuario` y `<URL>`. `html_x/` y los CSV están en
  `.gitignore`: no subas los tweets crudos.

## 4. Construir el dataset final

`--lexico` acepta `lexico_mx.csv` directamente: los términos `ofensivo` rellenan las plantillas
ofensivas y los `neutro` se agregan a los ejemplos sintéticos no ofensivos. Los de `contexto`
no se usan en sintéticos porque su etiqueta depende de la frase. Sigue aceptando un `.txt`
con un insulto por línea.

```bash
cd datos
python construir_dataset.py --lexico ../recoleccion/lexico_mx.csv --corpus etiquetados.csv --salida dataset.csv
```
Mezcla el corpus etiquetado (columnas `texto, etiqueta`) con ejemplos sintéticos y aplica
aumentación ruidosa (puntuación, emoticonos, leetspeak, letras repetidas, censura) a ambas clases.
