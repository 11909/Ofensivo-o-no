"""
depurar_candidatos.py
Limpia lexico_candidatos.csv antes de revisarlo y fusionarlo al léxico:

  1. Quita traducciones pegadas al término:  "naco -- tacky", "naco = tacky",
     "naco (tacky)", "naco: tacky", "tacky / naco"  ->  "naco"
  2. Descarta términos en inglés ("asshole", "what the fuck"), frases largas y
     encabezados que se colaron ("mexican slang meaning", "ejemplos de uso").
  3. Une duplicados que aparecen al limpiar (p. ej. "naco -- tacky" + "naco"):
     junta fuentes, conserva tus marcas de `aprobar`, tu `categoria` y tu `nota`.

Uso (desde datos/recoleccion/):
  python depurar_candidatos.py                                  # limpia lexico_candidatos.csv
  python depurar_candidatos.py --lexico lexico_mx.csv           # además recalcula ya_en_lexico
  python depurar_candidatos.py --entrada otro.csv --salida limpio.csv

Por defecto reescribe el archivo de entrada y deja respaldo .bak. Lo descartado va a
lexico_candidatos_descartados.csv con la columna `motivo`, para que puedas revisarlo:
si algo se descartó por error, cópialo de regreso a mano.

Detección de idioma: usa la frecuencia de cada palabra en español e inglés (librería
wordfreq). Si no está instalada usa una lista de palabras en inglés, menos precisa.
  pip install wordfreq
Las groserías mexicanas que no aparecen en ningún corpus (frecuencia 0 en ambos idiomas)
se conservan: es más probable que sean jerga que inglés.
"""
import argparse
import csv
import os
import re
import shutil
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from youtube_comentarios import cargar_lexico, normalizar  # noqa: E402

try:
    from wordfreq import zipf_frequency
except ImportError:                       # funciona igual, con una heurística más simple
    zipf_frequency = None

# Separadores que suelen unir un término con su traducción o explicación
RE_SEPARADOR = re.compile(r"\s*(?:--+|–|—|=|→|->|:|\s-\s|\s/\s|\|)\s*")
RE_PARENTESIS = re.compile(r"\s*[(\[]([^)\]]*)[)\]]\s*")
COMILLAS = "\"'“”«»‘’<>`*_ "

# Palabras que delatan encabezados o explicaciones, no términos
BASURA = {
    # inglés
    "meaning", "meanings", "means", "slang", "word", "words", "translation", "translate",
    "english", "spanish", "mexican", "mexico", "example", "examples", "definition", "literally",
    "phrase", "phrases", "expression", "expressions", "curse", "curses", "swear", "insult",
    "insults", "vulgar", "rude", "offensive", "how", "use", "used", "usage", "say", "list",
    # español
    "significado", "significa", "ejemplo", "ejemplos", "traduccion", "definicion", "palabra",
    "palabras", "groseria", "groserias", "expresion", "expresiones", "frase", "frases",
    "ingles", "espanol", "literalmente",
}

# Respaldo sin wordfreq: palabras en inglés frecuentes (incluye groserías en inglés)
INGLES = set("""
the of and to in is it you that he was for on are as with his they at be this have from
or one had by but not what all were we when your can said there an which she do how their
if will up about out them then so my me him her its our who get go got like just know
fuck fucking fucker motherfucker shit bullshit bitch asshole ass damn dick cock pussy
bastard crap hell piss slut whore cunt dumb stupid idiot jerk loser dude bro guy man
tacky cool awesome great good bad nice friend buddy money work job truth really very
watch out lazy drunk party problem""".split())


def _sin_acentos(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def idioma_palabra(p):
    """'es', 'en' o '?' para una palabra suelta."""
    if re.search(r"[áéíóúñü¿¡]", p):
        return "es"
    if zipf_frequency is None:
        return "en" if p in INGLES else "?"
    es, en = zipf_frequency(p, "es"), zipf_frequency(p, "en")
    if en >= 2.5 and en - es >= 1.0:
        return "en"
    if es - en >= 0.5 or (es > 0 and en == 0):
        return "es"
    return "?"                            # ambigua o desconocida (jerga): no decide


def idioma_termino(t):
    """'es', 'en' o '?' según la mayoría de las palabras que sí deciden."""
    palabras = re.findall(r"[a-záéíóúñü']+", t.lower())
    votos = [idioma_palabra(p) for p in palabras]
    es, en = votos.count("es"), votos.count("en")
    if en > es:
        return "en"
    if es:
        return "es"
    return "?"


def limpiar_traduccion(termino):
    """'naco -- tacky' -> 'naco'. Se queda con la parte que más parece español."""
    t = termino.strip().strip(COMILLAS)
    partes = []
    for m in RE_PARENTESIS.finditer(t):                 # "naco (tacky)"
        partes.append(m.group(1))
    base = RE_PARENTESIS.sub(" ", t)
    partes = [p for p in RE_SEPARADOR.split(base) if p.strip()] + partes
    partes = [re.sub(r"\s+", " ", p).strip(COMILLAS + ".,;¿?¡!").lower() for p in partes]
    partes = [p for p in partes if p]
    if not partes:
        return ""
    if len(partes) == 1:
        return partes[0]
    # prefiere la primera parte en español; si ninguna lo es, la primera que no sea inglés
    for p in partes:
        if idioma_termino(p) == "es":
            return p
    for p in partes:
        if idioma_termino(p) != "en":
            return p
    return partes[0]


RE_SEPARADOR_FUERTE = re.compile(r"\s*(?:--+|–|—|=|→|->|:|\s-\s|\|)\s*")


def cortar_traduccion(termino):
    """Como limpiar_traduccion, pero solo con separadores fuertes ("--", "=", ":", " - "):
    deja "/" y paréntesis para que el extractor arme variantes ("güey (wey)")."""
    partes = [p.strip() for p in RE_SEPARADOR_FUERTE.split(termino.strip()) if p.strip()]
    if len(partes) <= 1:
        return termino.strip()
    for p in partes:
        if idioma_termino(p) == "es":
            return p
    return next((p for p in partes if idioma_termino(p) != "en"), partes[0])


def motivo_descarte(t):
    """None si el término sirve; si no, el motivo para descartarlo."""
    if not t:
        return "vacío"
    if re.search(r"\d|https?:|www\.|@", t):
        return "números o enlaces"
    palabras = _sin_acentos(t).split()
    if len(palabras) > 5 or len(t) > 40:
        return "frase demasiado larga"
    if any(p in BASURA for p in palabras):
        return "encabezado o explicación"
    if idioma_termino(t) == "en":
        return "en inglés"
    return None


def depurar(filas, lexico_existente=None):
    """Devuelve (conservadas, descartadas, cambios)."""
    unidas, descartadas, cambios = {}, [], []
    for r in filas:
        original = r["termino"]
        limpio = limpiar_traduccion(original)
        motivo = motivo_descarte(limpio)
        if motivo:
            descartadas.append({**r, "motivo": motivo})
            continue
        if limpio != original.strip().lower():
            cambios.append((original, limpio))
        clave = normalizar(limpio)
        r = {**r, "termino": limpio}
        if clave not in unidas:
            unidas[clave] = r
            continue
        # duplicado tras limpiar: une la información
        u = unidas[clave]
        fuentes = {f for f in (u.get("fuentes", "") + "|" + r.get("fuentes", "")).split("|") if f}
        u["fuentes"] = "|".join(sorted(fuentes))
        u["n_fuentes"] = str(len(fuentes))
        if not u.get("aprobar") and r.get("aprobar"):
            u["aprobar"] = r["aprobar"]
        if not u.get("nota") and r.get("nota"):
            u["nota"] = r["nota"]
        if r.get("aprobar") and not u.get("_cat_fija"):
            u["categoria"], u["_cat_fija"] = r["categoria"], True     # la que revisaste tú
        elif float(r.get("confianza") or 0) > float(u.get("confianza") or 0) and not u.get("_cat_fija"):
            u["categoria"], u["confianza"], u["metodo"] = r["categoria"], r["confianza"], r["metodo"]
        if r.get("ya_en_lexico") == "si":
            u["ya_en_lexico"] = "si"
        u["definicion"] = (u.get("definicion", "") + " " + r.get("definicion", "")).strip()[:300]
    conservadas = list(unidas.values())
    for u in conservadas:
        u.pop("_cat_fija", None)
        if lexico_existente is not None:
            u["ya_en_lexico"] = "si" if normalizar(u["termino"]) in lexico_existente else "no"
    return conservadas, descartadas, cambios


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entrada", default="lexico_candidatos.csv")
    ap.add_argument("--salida", help="por defecto reescribe --entrada (con respaldo .bak)")
    ap.add_argument("--descartados", default="lexico_candidatos_descartados.csv")
    ap.add_argument("--lexico", help="lexico_mx.csv, para recalcular la columna ya_en_lexico")
    a = ap.parse_args()

    if not os.path.exists(a.entrada):
        sys.exit(f"No existe {a.entrada}; corre primero 'diccionarios_web.py extraer'")
    if zipf_frequency is None:
        print("Aviso: wordfreq no está instalado; la detección de inglés será menos precisa "
              "(pip install wordfreq)", file=sys.stderr)
    with open(a.entrada, encoding="utf-8-sig") as f:
        lector = csv.DictReader(f)
        campos = list(lector.fieldnames or [])
        filas = list(lector)
    if "termino" not in campos:
        sys.exit(f"{a.entrada} no tiene columna 'termino'")

    lex = {t for t, _, _ in cargar_lexico(a.lexico)} if a.lexico else None
    conservadas, descartadas, cambios = depurar(filas, lex)

    salida = a.salida or a.entrada
    if salida == a.entrada:
        shutil.copyfile(a.entrada, a.entrada + ".bak")
    with open(salida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(conservadas)
    with open(a.descartados, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["motivo"] + campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(descartadas)

    unidos = len(filas) - len(descartadas) - len(conservadas)
    print(f"{len(filas)} candidatos -> {len(conservadas)} conservados, "
          f"{len(descartadas)} descartados, {unidos} duplicados unidos")
    for original, limpio in cambios[:15]:
        print(f"  limpiado: {original!r} -> {limpio!r}")
    if len(cambios) > 15:
        print(f"  … y {len(cambios) - 15} más")
    por_motivo = {}
    for d in descartadas:
        por_motivo[d["motivo"]] = por_motivo.get(d["motivo"], 0) + 1
    if por_motivo:
        print(f"Descartados por motivo: {por_motivo} -> {a.descartados}")
    print(f"Guardado en {salida}" + (f" (respaldo: {a.entrada}.bak)" if salida == a.entrada else ""))


if __name__ == "__main__":
    main()
