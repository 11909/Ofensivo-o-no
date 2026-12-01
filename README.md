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
  redes_html.py            # extrae comentarios de HTML crudo de redes sociales + términos nuevos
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

## 3. Extraer groserías de HTML crudo de redes sociales

`redes_html.py` toma HTML guardado de **X/Twitter, Facebook, Instagram, TikTok, Reddit,
YouTube o Threads** (cualquier otro sitio pasa por un extractor genérico), saca cada
publicación/comentario, lo anonimiza y lo prefiltra con el léxico. Además busca **términos
nuevos** con patrones de insulto ("eres un X", "no seas X", "pedazo de X", "pinche X",
"X de mierda") para proponerlos al léxico.

Las redes cargan los comentarios con JavaScript, así que guarda la página **ya desplegada**:
`Ctrl+S` → "Página web completa", o `F12` → clic derecho en `<html>` → Copiar → "Copiar outerHTML"
y pégalo en un `.html`. Si guardaste "solo HTML" y el DOM viene vacío, el script intenta sacar
los textos del JSON embebido en `<script>`.

```bash
cd recoleccion
python redes_html.py --lexico lexico_mx.csv                    # todo lo que haya en html_redes/
python redes_html.py hilo1.html hilo2.html --lexico lexico_mx.csv
python redes_html.py - --lexico lexico_mx.csv < pegado.html    # desde stdin
python redes_html.py --lexico lexico_mx.csv --solo-groserias   # descarta textos limpios
```

- `frases_redes.csv` (`id, texto, plataforma, fuente, sugerencia, terminos_lexico,
  terminos_nuevos, etiqueta`) **se acumula**: cada corrida agrega solo textos nuevos y conserva
  las etiquetas que ya pusiste. Llena `etiqueta` (1/0) y pásalo como `--corpus` a
  `construir_dataset.py`; las filas sin etiquetar se omiten.
- `sugerencia`: `candidato_ofensivo`, `revisar` (grosería de contexto, insulto directo o
  término nuevo) o `candidato_no_ofensivo`. Sirve para priorizar, no es la etiqueta.
- `lexico_candidatos_redes.csv` tiene el mismo formato que `lexico_candidatos.csv` (más
  `n_textos` y un `ejemplo`). Se recalcula con todo el CSV acumulado; agrupa plurales y
  femeninos (rateros/ratera → ratero) y descarta lo que ya está en el léxico. Los patrones
  fuertes ("eres un X", "no seas X", "pedazo de X") proponen `ofensivo`; los débiles
  ("pinche X", "X de mierda", donde X suele ser el blanco: "pinche gobierno") proponen
  `revisar`. Marca `aprobar` y fusiona igual que con los diccionarios:
  ```bash
  python diccionarios_web.py fusionar --candidatos lexico_candidatos_redes.csv --lexico lexico_mx.csv
  ```
  Con `wordfreq` instalado, las palabras muy comunes bajan de confianza.
- Privacidad: los nombres de usuario van en enlaces y se excluyen; menciones, URLs, correos y
  teléfonos se reemplazan por `@usuario`, `<URL>`, `<EMAIL>`, `<TEL>`. La `fuente` es el sitio
  más un hash de la publicación (la URL puede traer el usuario). `html_redes/` y los CSV están
  en `.gitignore`.

## 4. Construir el dataset final

`--lexico` acepta `lexico_mx.csv` directamente: los términos `ofensivo` rellenan las plantillas
ofensivas y los `neutro` se agregan a los ejemplos sintéticos no ofensivos. Los de `contexto`
no se usan en sintéticos porque su etiqueta depende de la frase. Sigue aceptando un `.txt`
con un insulto por línea.

```bash
cd datos
python construir_dataset.py --lexico ../recoleccion/lexico_mx.csv --corpus etiquetados.csv --salida dataset.csv
# p. ej. --corpus ../recoleccion/frases_redes.csv (solo usa filas con etiqueta 0/1)
```
Mezcla el corpus etiquetado (columnas `texto, etiqueta`) con ejemplos sintéticos y aplica
aumentación ruidosa (puntuación, emoticonos, leetspeak, letras repetidas, censura) a ambas clases.
