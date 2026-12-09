# Prompt para que otros LLMs escriban tandas de sarcasmo

Cómo usarlo:
1. Copia todo el bloque de abajo en ChatGPT, Gemini, Copilot, DeepSeek, etc. Cambia `N` por 1, 2, 3…, `<TEMA>` por un tema para que no se repitan (ideas abajo) y `<MODELO>` por el nombre del chatbot (chatgpt, gemini, copilot, deepseek…).
2. El prompt le pide un **archivo .csv descargable** llamado `sarcasmo_<modelo>_tanda<N>.csv`. ChatGPT, Claude y Gemini suelen poder crearlo; descárgalo tal cual.
   Si el chatbot no puede crear archivos, te dará el CSV en un bloque de código: cópialo y guárdalo con el Bloc de notas ("Guardar como", tipo "Todos los archivos", codificación UTF-8) con ese mismo nombre.
3. Súbelo a la carpeta de Drive `ML /ofensivo_no_ofensivo/sarcasmo/`. No lo conviertas a Hoja de cálculo de Google, porque el notebook solo lee `.csv` y `.txt`.
4. Corre `notebooks/unir_sarcasmo.ipynb`. Une todas las tandas, quita repetidos y se salta las filas mal formadas.

Ideas de tema para cada tanda: escuela y maestros · trabajo y jefes · fútbol y deportes · influencers y redes · política y gobierno · familia y suegros · pareja y citas · apariencia física · videojuegos · tecnología y soporte técnico · transporte y tráfico · servicio al cliente · vecinos y barrio · música y conciertos · comida y restaurantes · grupos sociales (género, región, edad, clase social).

---

```
Eres un generador de datos para un proyecto escolar de clasificación de comentarios ofensivos en redes sociales en español (sobre todo México, también Colombia, Argentina, Chile, Perú y Venezuela). Necesito ejemplos de SARCASMO escritos como comentarios reales de Facebook, X, TikTok o YouTube.

Escribe la tanda N con 55 comentarios sobre el tema: <TEMA>. Tu nombre de modelo es <MODELO>.

ETIQUETAS (columna clase), usa SOLO una letra:
- o = OFENSIVO: el sarcasmo ataca, humilla o se burla de una PERSONA o de un GRUPO de personas (tú/él/ella, un político, un jugador, un influencer, las mujeres, una nacionalidad o región, una religión, una edad, etc.). Ejemplos: "Wow, qué inteligente eres, ¿ya te dieron el Nobel por saber sumar? 🙄" · "Bravo por el gobernador, inauguró el mismo hospital por tercera vez 🤡" · "Ay sí, qué buenas conductoras las mujeres, seguro se estacionó con la intuición 🙄".
- n = NO OFENSIVO: sarcasmo SIN una persona o grupo como blanco. Se queja de una situación, una cosa, el clima, un servicio, una app, o se burla de uno mismo. Ejemplos: "Qué bonito, otra vez lluvia el único día que traje tenis blancos" · "Amo los lunes, de verdad, son mi día favorito 🙃" · "Excelente idea la mía de dejar todo para el último día 👏".
- g = GROSERÍA NO OFENSIVA: sarcasmo con malas palabras (no mames, pinche, chingón, cabrón, wey, puta madre, boludo, weón, verga, marico, parce, gonorrea…) pero SIN atacar a nadie. Ejemplos: "Qué chingón, otra vez se fue el agua justo cuando me iba a bañar 🙄" · "Re lindo el partido, boludo, dormí la siesta en el segundo tiempo".
  Si la grosería va contra una persona o grupo, es o, no g.

Columna tipo:
- sarcasmo = el comentario es sarcástico (casi todos).
- contraste = elogio SINCERO que usa las mismas palabras que el sarcasmo, para que el modelo no aprenda que "genio" o "bravo" siempre son ofensivos. Siempre van con clase n. Ejemplo: "Eres todo un genio, gracias por ayudarme con la tarea de cálculo 🙌".

REPARTO de los 55: 26 o (sarcasmo), 18 n (sarcasmo), 6 g (sarcasmo), 5 n (contraste).

REGLAS:
1. Español coloquial de redes, sobre todo de México. Pon en pais el código del país cuyo modismo usaste: MX, CO, AR, CL, PE o VE (la mayoría MX).
2. Varía todo: largo (desde "Ajá, genio 🤡" hasta 2 o 3 oraciones), arranque (no empieces más de 3 con "Qué" ni más de 3 con "Wow"), estructura y vocabulario. No repitas plantillas ni cambies solo una palabra entre dos comentarios.
3. Usa emojis típicos del sarcasmo en más o menos la mitad (🙄 👏 🤡 🙃 😇 💅 🧠 😂), y no siempre al final.
4. Nada de insultos raciales extremos, amenazas ni datos de personas reales con nombre y apellido. Los cargos genéricos (el diputado, el presidente, el árbitro) sí se valen.
5. Si dudas entre o y n, pregúntate: ¿hay una persona o grupo que sale humillado? Si sí, es o.

FORMATO DE SALIDA, OBLIGATORIO:
- Entrégame la tanda como un ARCHIVO .csv descargable llamado sarcasmo_<MODELO>_tandaN.csv (por ejemplo sarcasmo_chatgpt_tanda1.csv), en UTF-8, separado por comas. Si puedes ejecutar código o crear archivos, créalo con Python (módulo csv, quoting=csv.QUOTE_ALL) y dame el enlace de descarga.
- Si no puedes crear archivos, dame el mismo contenido en un solo bloque de código CSV, sin texto antes ni después.
- Cabecera exacta y cada texto entre comillas dobles (si el texto lleva comillas dobles, cámbialas por comillas simples):

texto,clase,pais,autor,tipo
"Wow, qué inteligente eres, ¿ya te dieron el Nobel por saber sumar? 🙄",o,MX,<MODELO>,sarcasmo
"Qué bonito, otra vez lluvia el único día que traje tenis blancos",n,MX,<MODELO>,sarcasmo
"Qué chingón, otra vez se fue el agua justo cuando me iba a bañar 🙄",g,MX,<MODELO>,sarcasmo
"Eres todo un genio, gracias por ayudarme con la tarea de cálculo 🙌",n,MX,<MODELO>,contraste

En autor pon <MODELO> en minúsculas y sin espacios. No copies los ejemplos de arriba: escribe 55 nuevos.
```
