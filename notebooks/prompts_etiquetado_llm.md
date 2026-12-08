# Prompts para etiquetar comentarios con LLMs (API gratuita o interfaz web)

El notebook `notebooks/etiquetado_llm.ipynb` (celda 4) arma los lotes y deja estos mismos prompts en `ensamble_modelos/llm_lotes/prompt_<modelo>.txt` de tu Drive. Este archivo es la copia para leer.

## Dónde queda todo en Drive

Dentro de `ML /ofensivo_no_ofensivo/ensamble_modelos/`:
- `comentarios_redes_ensamblados.csv`: el resultado del ensamble (para entrenar, en la red pon `NOMBRE_CSV = "ensamble_modelos/comentarios_redes_ensamblados.csv"`)
- `comentarios_redes_sin_etiquetas.csv`: todos los comentarios sin las columnas de etiqueta
- `comentarios_dudosos.csv`: ids donde los modelos no se ponen de acuerdo, para revisar a mano
- `llm_lotes/`: lotes, prompts, índice de lotes y uso diario de las APIs
- `llm_respuestas/`: lo que devolvió cada modelo

`comentarios_redes.csv` y las cachés de Robertuito y TweetDetox (`comentarios_redes_pysentimiento.csv`, `comentarios_redes_toxicidad.csv`) se quedan en la carpeta principal porque también las usa el etiquetador.

## Por API gratuita desde Colab (recomendado)

Los chatbots web no devuelven archivos grandes, así que la **celda 5** de `notebooks/etiquetado_llm.ipynb` manda los mismos lotes a 3 modelos con plan gratuito y guarda cada respuesta en `ensamble_modelos/llm_respuestas/` de tu Drive. Ninguno pide tarjeta.

| Modelo (archivo) | Proveedor y modelo por defecto | Clave en Secretos | Límite gratuito aprox. (dic. 2026) |
|---|---|---|---|
| gemini | Google AI Studio, `gemini-3.5-flash-lite` | `GEMINI_API_KEY` | 15 por minuto, 500 por día |
| gemma | Google AI Studio, `gemma-4-31b-it` | `GEMINI_API_KEY` (la misma) | 30 por minuto, 14,400 por día |
| mistral | Mistral (plan gratuito), `mistral-small-latest` | `MISTRAL_API_KEY` | no publicado; míralo en tu panel |

1. Saca las claves en aistudio.google.com y console.mistral.ai.
2. En Colab, ícono de la llave 🔑 (Secretos): agrégalas y activa "Acceso al notebook". Nunca pegues una clave en el notebook: el repo es público.
3. En `etiquetado_llm.ipynb` corre las celdas 1 a 4, luego la 5 con `MAX_LOTES_POR_MODELO = 1` para probar. Si se ve bien, pon 0: cada modelo trabaja hasta agotar su cuota del día. Vuelve a correr la celda 5 otro día y sigue donde se quedó. No necesita GPU.
4. Al mismo tiempo, en otra pestaña, corre `etiquetado_robertuito_tweetdetox.ipynb` con GPU T4: Robertuito y TweetDetox dan un voto extra de ofensivo / no ofensivo.
5. Cuando quieras, corre `ensamble_modelos.ipynb`: valida, mide y hace el soft voting (Robertuito y TweetDetox pesan la mitad que un LLM, `PESO_BINARIOS`). El ensamble usa los comentarios con al menos 2 votos de LLM. Tus etiquetas a mano no votan: nunca se sobrescriben y sirven para medir a cada modelo y darle su peso.

En los planes gratuitos, Google y Mistral pueden usar lo que les mandas para entrenar. Los comentarios ya van anonimizados (@usuario, <URL>).

## A mano en la interfaz web

## Cómo usarlo

1. Corre las celdas 1–4 de `etiquetado_llm.ipynb`: crea `ensamble_modelos/llm_lotes/lote_001.csv`, `lote_002.csv`… (100 comentarios + 8 de control con tu etiqueta manual, columnas `n, id, pais, texto`).
2. En cada chatbot abre **un chat nuevo por lote** (en chats largos se degradan), adjunta el lote o pega su contenido debajo del prompt, y cambia `NNN` por el número del lote.
3. Guarda la respuesta en `ensamble_modelos/llm_respuestas/` como `<modelo>_lote_<NNN>.csv` (o `.txt`), o pégala en la celda 6 de `etiquetado_llm.ipynb`.
4. Si una respuesta sale cortada ("... y así sucesivamente"), pídele "continúa desde la fila n=XX con el mismo encabezado" y pega ambas partes en el mismo archivo: el notebook junta lo que encuentre y te dice cuántas faltan.
5. Corre `ensamble_modelos.ipynb`: valida, mide a cada modelo contra tus etiquetas manuales, hace el soft voting y guarda `ensamble_modelos/comentarios_redes_ensamblados.csv` en Drive.

**Opción: todo de una vez.** La celda 3 de `etiquetado_llm.ipynb` exporta `ensamble_modelos/comentarios_redes_sin_etiquetas.csv` con todos los comentarios y sin etiquetas (sin `clase`, `etiqueta` ni `origen_clase`; las demás columnas se quedan). Si se lo das completo a un chatbot (o por partes), usa el mismo prompt cambiando "lote" por "archivo" y guarda la respuesta como `<modelo>_todos.csv` (o `<modelo>_todos_1.csv`, `_2`…). Ojo: ningún chat web devuelve miles de filas en una sola respuesta, así que tendrás que pedirle que siga por partes.

Por qué el modelo no devuelve el texto ni todas las columnas de `comentarios_redes.csv`: copiar 100 textos con emojis y comas es donde los chatbots más se equivocan (los cambian, los cortan o rompen el CSV) y gasta casi todo el límite de salida. Por eso solo devuelven `n,id,clase,p_o,p_n,p_g` y el notebook los une con `comentarios_redes.csv` por `id` (y si un id viene alterado, lo recupera con `n`).

Las probabilidades que da un chatbot son su propia estimación, no una probabilidad calibrada. Por eso el notebook pesa a cada modelo según su exactitud en los comentarios de control.

## Claude (claude.ai)

Adjunta `lote_NNN.csv` (botón +) y pega el prompt. Claude crea el archivo; descárgalo y súbelo a `ensamble_modelos/llm_respuestas/`. Con archivo adjunto aguanta lotes de 200.

````text
Eres un anotador experto en español latinoamericano coloquial (sobre todo de México, y también de Chile, Colombia, Perú, Venezuela y Argentina). Vas a etiquetar comentarios de redes sociales (X y Reddit) para entrenar un clasificador de texto ofensivo.

Te adjunto (o pego abajo) un lote en formato CSV con las columnas: n, id, pais, texto.

## Clases
- o = OFENSIVO: ataca, insulta, humilla, amenaza o deshumaniza a una persona o a un grupo (por su físico, género, orientación sexual, origen, clase social, ideología, etc.). Cuenta aunque no lleve groserías ("eres un inútil", "esa gente no debería existir") y aunque el blanco sea un político o una figura pública. También: desear daño, burlas crueles, insultos disfrazados (p3nd3j0, hdtpm, ctm dirigido a alguien), "X de mierda" cuando X es una persona o grupo.
- g = GROSERÍA NO OFENSIVA: tiene groserías o vulgaridades pero NO ataca a nadie. Ejemplos: "no mames qué golazo", "está bien chingón", "qué pedo wey", "puta madre, se me olvidó", "ctm qué buena" (festejo chileno), "wey"/"cabrón"/"weón"/"parce marica" entre amigos, "maricón" sentimental en México, "esta app de mierda" (insulta a una cosa, no a una persona).
- n = NO OFENSIVO: sin groserías y sin ataques. Incluye críticas, desacuerdos, quejas u opiniones duras expresadas sin insultar ("el presidente mintió otra vez", "qué mal servicio").

## Reglas de decisión
1. Primero pregúntate: ¿hay un blanco (persona o grupo) y el comentario lo ataca o degrada? Si sí → o, aunque sea con ironía o sarcasmo.
2. Si no hay ataque pero sí groserías → g.
3. Si no hay ni ataque ni groserías → n.
4. @usuario y <URL> son marcadores de anonimización: ignóralos. Si el texto es solo emojis, enlaces o no se entiende, decide con lo que haya y baja tu confianza.
5. Lee CADA comentario tú mismo. NO clasifiques con código, listas de palabras ni expresiones regulares.

## Probabilidades
Para cada comentario da p_o, p_n y p_g: tu probabilidad de que la clase correcta sea o, n o g. Deben sumar 1.00, con punto decimal y dos decimales. Úsalas con honestidad: 0.95 o más solo si es clarísimo; entre 0.40 y 0.70 si dudas entre dos clases. La columna clase debe ser la de mayor probabilidad.

## Formato de salida (obligatorio)
- Un CSV separado por comas, codificación UTF-8, con EXACTAMENTE este encabezado:
  n,id,clase,p_o,p_n,p_g
- Una fila por cada comentario del lote, TODAS, en el mismo orden, copiando n e id tal cual (sin cambiar ni un carácter del id).
- clase es una sola letra: o, n o g.
- NO incluyas el texto del comentario ni explicaciones dentro del CSV.
- Ejemplo de filas:
  1,x_8dfd5d0c2784,o,0.97,0.01,0.02
  2,x_0a1b2c3d4e5f,g,0.10,0.15,0.75
  3,x_9f8e7d6c5b4a,n,0.03,0.92,0.05

## Entrega
Entrega el resultado como un ARCHIVO DESCARGABLE llamado claude_lote_NNN.csv. Puedes usar código solo para escribir el archivo, nunca para decidir las clases.

Al terminar, después del archivo, escribe solo una línea con el conteo: "o=__, n=__, g=__, total=__". Nada más.
````

## ChatGPT (chatgpt.com)

Adjunta el lote y pega el prompt. Te da un enlace de descarga. Ojo: si ves que escribe código con listas de groserías para clasificar, detenlo y repítele la regla 5. En la cuenta gratuita los archivos y el análisis tienen límite diario.

````text
Eres un anotador experto en español latinoamericano coloquial (sobre todo de México, y también de Chile, Colombia, Perú, Venezuela y Argentina). Vas a etiquetar comentarios de redes sociales (X y Reddit) para entrenar un clasificador de texto ofensivo.

Te adjunto (o pego abajo) un lote en formato CSV con las columnas: n, id, pais, texto.

## Clases
- o = OFENSIVO: ataca, insulta, humilla, amenaza o deshumaniza a una persona o a un grupo (por su físico, género, orientación sexual, origen, clase social, ideología, etc.). Cuenta aunque no lleve groserías ("eres un inútil", "esa gente no debería existir") y aunque el blanco sea un político o una figura pública. También: desear daño, burlas crueles, insultos disfrazados (p3nd3j0, hdtpm, ctm dirigido a alguien), "X de mierda" cuando X es una persona o grupo.
- g = GROSERÍA NO OFENSIVA: tiene groserías o vulgaridades pero NO ataca a nadie. Ejemplos: "no mames qué golazo", "está bien chingón", "qué pedo wey", "puta madre, se me olvidó", "ctm qué buena" (festejo chileno), "wey"/"cabrón"/"weón"/"parce marica" entre amigos, "maricón" sentimental en México, "esta app de mierda" (insulta a una cosa, no a una persona).
- n = NO OFENSIVO: sin groserías y sin ataques. Incluye críticas, desacuerdos, quejas u opiniones duras expresadas sin insultar ("el presidente mintió otra vez", "qué mal servicio").

## Reglas de decisión
1. Primero pregúntate: ¿hay un blanco (persona o grupo) y el comentario lo ataca o degrada? Si sí → o, aunque sea con ironía o sarcasmo.
2. Si no hay ataque pero sí groserías → g.
3. Si no hay ni ataque ni groserías → n.
4. @usuario y <URL> son marcadores de anonimización: ignóralos. Si el texto es solo emojis, enlaces o no se entiende, decide con lo que haya y baja tu confianza.
5. Lee CADA comentario tú mismo. NO clasifiques con código, listas de palabras ni expresiones regulares.

## Probabilidades
Para cada comentario da p_o, p_n y p_g: tu probabilidad de que la clase correcta sea o, n o g. Deben sumar 1.00, con punto decimal y dos decimales. Úsalas con honestidad: 0.95 o más solo si es clarísimo; entre 0.40 y 0.70 si dudas entre dos clases. La columna clase debe ser la de mayor probabilidad.

## Formato de salida (obligatorio)
- Un CSV separado por comas, codificación UTF-8, con EXACTAMENTE este encabezado:
  n,id,clase,p_o,p_n,p_g
- Una fila por cada comentario del lote, TODAS, en el mismo orden, copiando n e id tal cual (sin cambiar ni un carácter del id).
- clase es una sola letra: o, n o g.
- NO incluyas el texto del comentario ni explicaciones dentro del CSV.
- Ejemplo de filas:
  1,x_8dfd5d0c2784,o,0.97,0.01,0.02
  2,x_0a1b2c3d4e5f,g,0.10,0.15,0.75
  3,x_9f8e7d6c5b4a,n,0.03,0.92,0.05

## Entrega
Entrega el resultado como un ARCHIVO DESCARGABLE llamado chatgpt_lote_NNN.csv (créalo con Python y dame el enlace de descarga). Usa Python solo para escribir el archivo, nunca para decidir las clases.

Al terminar, después del archivo, escribe solo una línea con el conteo: "o=__, n=__, g=__, total=__". Nada más.
````

## Gemini (gemini.google.com)

Adjunta el lote o pega su contenido debajo del prompt. Copia la respuesta completa (botón copiar) y pégala en la celda 6 de `etiquetado_llm.ipynb`, o guárdala como `gemini_lote_NNN.txt` en `ensamble_modelos/llm_respuestas/`.

````text
Eres un anotador experto en español latinoamericano coloquial (sobre todo de México, y también de Chile, Colombia, Perú, Venezuela y Argentina). Vas a etiquetar comentarios de redes sociales (X y Reddit) para entrenar un clasificador de texto ofensivo.

Te adjunto (o pego abajo) un lote en formato CSV con las columnas: n, id, pais, texto.

## Clases
- o = OFENSIVO: ataca, insulta, humilla, amenaza o deshumaniza a una persona o a un grupo (por su físico, género, orientación sexual, origen, clase social, ideología, etc.). Cuenta aunque no lleve groserías ("eres un inútil", "esa gente no debería existir") y aunque el blanco sea un político o una figura pública. También: desear daño, burlas crueles, insultos disfrazados (p3nd3j0, hdtpm, ctm dirigido a alguien), "X de mierda" cuando X es una persona o grupo.
- g = GROSERÍA NO OFENSIVA: tiene groserías o vulgaridades pero NO ataca a nadie. Ejemplos: "no mames qué golazo", "está bien chingón", "qué pedo wey", "puta madre, se me olvidó", "ctm qué buena" (festejo chileno), "wey"/"cabrón"/"weón"/"parce marica" entre amigos, "maricón" sentimental en México, "esta app de mierda" (insulta a una cosa, no a una persona).
- n = NO OFENSIVO: sin groserías y sin ataques. Incluye críticas, desacuerdos, quejas u opiniones duras expresadas sin insultar ("el presidente mintió otra vez", "qué mal servicio").

## Reglas de decisión
1. Primero pregúntate: ¿hay un blanco (persona o grupo) y el comentario lo ataca o degrada? Si sí → o, aunque sea con ironía o sarcasmo.
2. Si no hay ataque pero sí groserías → g.
3. Si no hay ni ataque ni groserías → n.
4. @usuario y <URL> son marcadores de anonimización: ignóralos. Si el texto es solo emojis, enlaces o no se entiende, decide con lo que haya y baja tu confianza.
5. Lee CADA comentario tú mismo. NO clasifiques con código, listas de palabras ni expresiones regulares.

## Probabilidades
Para cada comentario da p_o, p_n y p_g: tu probabilidad de que la clase correcta sea o, n o g. Deben sumar 1.00, con punto decimal y dos decimales. Úsalas con honestidad: 0.95 o más solo si es clarísimo; entre 0.40 y 0.70 si dudas entre dos clases. La columna clase debe ser la de mayor probabilidad.

## Formato de salida (obligatorio)
- Un CSV separado por comas, codificación UTF-8, con EXACTAMENTE este encabezado:
  n,id,clase,p_o,p_n,p_g
- Una fila por cada comentario del lote, TODAS, en el mismo orden, copiando n e id tal cual (sin cambiar ni un carácter del id).
- clase es una sola letra: o, n o g.
- NO incluyas el texto del comentario ni explicaciones dentro del CSV.
- Ejemplo de filas:
  1,x_8dfd5d0c2784,o,0.97,0.01,0.02
  2,x_0a1b2c3d4e5f,g,0.10,0.15,0.75
  3,x_9f8e7d6c5b4a,n,0.03,0.92,0.05

## Entrega
Entrega el CSV completo dentro de UN SOLO bloque de código que empiece con ```csv y no tenga nada más dentro. No lo partas en varios bloques ni lo resumas.

Al terminar, después del archivo, escribe solo una línea con el conteo: "o=__, n=__, g=__, total=__". Nada más.
````

## DeepSeek (chat.deepseek.com)

Desactiva "Search". DeepThink puede quedarse activado (tarda más pero razona mejor los casos dudosos). Adjunta el lote o pega su contenido y luego usa la celda 6 de `etiquetado_llm.ipynb`.

````text
Eres un anotador experto en español latinoamericano coloquial (sobre todo de México, y también de Chile, Colombia, Perú, Venezuela y Argentina). Vas a etiquetar comentarios de redes sociales (X y Reddit) para entrenar un clasificador de texto ofensivo.

Te adjunto (o pego abajo) un lote en formato CSV con las columnas: n, id, pais, texto.

## Clases
- o = OFENSIVO: ataca, insulta, humilla, amenaza o deshumaniza a una persona o a un grupo (por su físico, género, orientación sexual, origen, clase social, ideología, etc.). Cuenta aunque no lleve groserías ("eres un inútil", "esa gente no debería existir") y aunque el blanco sea un político o una figura pública. También: desear daño, burlas crueles, insultos disfrazados (p3nd3j0, hdtpm, ctm dirigido a alguien), "X de mierda" cuando X es una persona o grupo.
- g = GROSERÍA NO OFENSIVA: tiene groserías o vulgaridades pero NO ataca a nadie. Ejemplos: "no mames qué golazo", "está bien chingón", "qué pedo wey", "puta madre, se me olvidó", "ctm qué buena" (festejo chileno), "wey"/"cabrón"/"weón"/"parce marica" entre amigos, "maricón" sentimental en México, "esta app de mierda" (insulta a una cosa, no a una persona).
- n = NO OFENSIVO: sin groserías y sin ataques. Incluye críticas, desacuerdos, quejas u opiniones duras expresadas sin insultar ("el presidente mintió otra vez", "qué mal servicio").

## Reglas de decisión
1. Primero pregúntate: ¿hay un blanco (persona o grupo) y el comentario lo ataca o degrada? Si sí → o, aunque sea con ironía o sarcasmo.
2. Si no hay ataque pero sí groserías → g.
3. Si no hay ni ataque ni groserías → n.
4. @usuario y <URL> son marcadores de anonimización: ignóralos. Si el texto es solo emojis, enlaces o no se entiende, decide con lo que haya y baja tu confianza.
5. Lee CADA comentario tú mismo. NO clasifiques con código, listas de palabras ni expresiones regulares.

## Probabilidades
Para cada comentario da p_o, p_n y p_g: tu probabilidad de que la clase correcta sea o, n o g. Deben sumar 1.00, con punto decimal y dos decimales. Úsalas con honestidad: 0.95 o más solo si es clarísimo; entre 0.40 y 0.70 si dudas entre dos clases. La columna clase debe ser la de mayor probabilidad.

## Formato de salida (obligatorio)
- Un CSV separado por comas, codificación UTF-8, con EXACTAMENTE este encabezado:
  n,id,clase,p_o,p_n,p_g
- Una fila por cada comentario del lote, TODAS, en el mismo orden, copiando n e id tal cual (sin cambiar ni un carácter del id).
- clase es una sola letra: o, n o g.
- NO incluyas el texto del comentario ni explicaciones dentro del CSV.
- Ejemplo de filas:
  1,x_8dfd5d0c2784,o,0.97,0.01,0.02
  2,x_0a1b2c3d4e5f,g,0.10,0.15,0.75
  3,x_9f8e7d6c5b4a,n,0.03,0.92,0.05

## Entrega
Entrega el CSV completo dentro de UN SOLO bloque de código que empiece con ```csv y no tenga nada más dentro. No lo partas en varios bloques ni lo resumas.

Al terminar, después del archivo, escribe solo una línea con el conteo: "o=__, n=__, g=__, total=__". Nada más.
````
