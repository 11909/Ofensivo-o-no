"""
unir_corpus.py
Junta varios corpus etiquetados en un solo CSV `texto, etiqueta, origen`
listo para `construir_dataset.py --corpus`.

Acepta los CSV del propio repo (YouTube, redes, diccionarios) y corpus externos
(OffendES, MEX-A3T, etc.) en .csv, .tsv, .json o .jsonl.

Uso:
    python unir_corpus.py ../recoleccion/comentarios_crudos.csv \
                          ../recoleccion/comentarios_redes.csv \
                          ../recoleccion/frases_diccionarios.csv \
                          offendes_train.csv --salida etiquetados.csv

Por archivo se puede forzar columnas y nombre de origen con la sintaxis
    ruta::col_texto::col_etiqueta::origen      (cualquier parte puede ir vacía)
p. ej.  "offendes.tsv::comment::label::offendes"

- Columnas: si no se indican, se buscan entre nombres comunes
  (texto/text/comment/tweet/content y etiqueta/label/class/category...).
- Etiquetas: 1/0, si/no, true/false, offensive/non-offensive y las de OffendES
  (OFP, OFG -> 1; NO, NOM -> 0) y MEX-A3T (agresivo/no agresivo). Las que no se
  reconocen se reportan y se descartan; las vacías (sin etiquetar) se saltan.
- Duplicados: se compara el texto normalizado (minúsculas, sin acentos, espacios
  colapsados). Si el mismo texto aparece con etiquetas distintas se marca como
  conflicto y se descarta (o se conserva la primera con --conflictos primera).
"""
import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

COLS_TEXTO = ["texto", "text", "comment", "comentario", "tweet", "tweet_text",
              "content", "contenido", "frase", "sentence", "mensaje"]
COLS_ETIQUETA = ["etiqueta", "label", "labels", "class", "clase", "category",
                 "categoria", "offensive", "ofensivo", "tag", "target", "y"]

POSITIVAS = {"1", "1.0", "si", "sí", "s", "true", "yes", "y", "ofensivo", "offensive",
             "off", "ofp", "ofg", "agresivo", "aggressive", "aggressiveness", "hateful",
             "hate", "abusive", "toxic"}
NEGATIVAS = {"0", "0.0", "no", "n", "false", "f", "no ofensivo", "no_ofensivo",
             "non-offensive", "non_offensive", "not", "not offensive", "nom",
             "no agresivo", "no_agresivo", "non-aggressive", "none", "normal", "neutral"}


def normalizar(t):
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip()


def mapear_etiqueta(v):
    """Devuelve 1, 0, None (vacía) o 'desconocida'."""
    if v is None:
        return None
    s = str(v).strip().lower()
    if s == "" or s == "nan":
        return None
    if s in POSITIVAS:
        return 1
    if s in NEGATIVAS:
        return 0
    return "desconocida"


def leer_registros(ruta):
    ext = ruta.suffix.lower()
    if ext in (".json", ".jsonl"):
        with open(ruta, encoding="utf-8-sig") as f:
            contenido = f.read().strip()
        if not contenido:
            return []
        if contenido[0] == "[":
            return json.loads(contenido)
        return [json.loads(l) for l in contenido.splitlines() if l.strip()]
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        muestra = f.read(4096)
        f.seek(0)
        if ext == ".tsv":
            delim = "\t"
        else:
            try:
                delim = csv.Sniffer().sniff(muestra, delimiters=",;\t").delimiter
            except csv.Error:
                delim = ","
        return list(csv.DictReader(f, delimiter=delim))


def elegir_columna(columnas, preferida, candidatas, que, ruta):
    if preferida:
        if preferida not in columnas:
            sys.exit(f"[{ruta.name}] no existe la columna '{preferida}'. Hay: {columnas}")
        return preferida
    por_minus = {c.lower().strip(): c for c in columnas}
    for c in candidatas:
        if c in por_minus:
            return por_minus[c]
    sys.exit(f"[{ruta.name}] no encontré la columna de {que}. Hay: {columnas}\n"
             f"  indícala así: \"{ruta}::col_texto::col_etiqueta\"")


def parsear_spec(spec):
    partes = (spec.split("::") + ["", "", ""])[:4]
    ruta, ct, ce, origen = (p.strip() for p in partes)
    ruta = Path(ruta)
    return ruta, ct or None, ce or None, origen or ruta.stem


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivos", nargs="+", help="ruta[::col_texto::col_etiqueta::origen]")
    ap.add_argument("--salida", default="etiquetados.csv")
    ap.add_argument("--conflictos", choices=["descartar", "primera"], default="descartar",
                    help="qué hacer si un texto repetido trae etiquetas distintas")
    ap.add_argument("--min-chars", type=int, default=2, help="descarta textos más cortos")
    a = ap.parse_args()

    filas = {}                      # clave normalizada -> [texto, etiqueta, origen]
    etiquetas_vistas = defaultdict(set)
    conflictivas = set()
    resumen = []

    for spec in a.archivos:
        ruta, col_t, col_e, origen = parsear_spec(spec)
        if not ruta.exists():
            sys.exit(f"No existe {ruta}")
        regs = leer_registros(ruta)
        if not regs:
            print(f"[{ruta.name}] vacío, se omite")
            continue
        columnas = list(regs[0].keys())
        col_t = elegir_columna(columnas, col_t, COLS_TEXTO, "texto", ruta)
        col_e = elegir_columna(columnas, col_e, COLS_ETIQUETA, "etiqueta", ruta)

        c = Counter()
        desconocidas = Counter()
        for r in regs:
            texto = str(r.get(col_t) or "").strip()
            et = mapear_etiqueta(r.get(col_e))
            if len(texto) < a.min_chars:
                c["texto_vacio"] += 1
                continue
            if et is None:
                c["sin_etiqueta"] += 1
                continue
            if et == "desconocida":
                desconocidas[str(r.get(col_e)).strip()] += 1
                c["etiqueta_desconocida"] += 1
                continue
            clave = normalizar(texto)
            etiquetas_vistas[clave].add(et)
            if clave in filas:
                if filas[clave][1] != et:
                    conflictivas.add(clave)
                c["duplicado"] += 1
                continue
            filas[clave] = [texto, et, origen]
            c[f"etiqueta_{et}"] += 1

        resumen.append((ruta.name, origen, col_t, col_e, len(regs), c))
        if desconocidas:
            top = ", ".join(f"'{k}'×{v}" for k, v in desconocidas.most_common(8))
            print(f"[{ruta.name}] etiquetas no reconocidas (descartadas): {top}\n"
                  f"  si alguna es válida, agrégala a POSITIVAS/NEGATIVAS en unir_corpus.py")

    if conflictivas:
        if a.conflictos == "descartar":
            for k in conflictivas:
                filas.pop(k, None)
        print(f"{len(conflictivas)} textos con etiquetas contradictorias "
              f"({'descartados' if a.conflictos == 'descartar' else 'se quedó la primera'})")

    with open(a.salida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["texto", "etiqueta", "origen"])
        w.writerows(filas.values())

    print("\narchivo                         origen          filas  ofens  no_of  sin_et  dup  otras")
    for nombre, origen, ct, ce, n, c in resumen:
        otras = c["texto_vacio"] + c["etiqueta_desconocida"]
        print(f"{nombre[:30]:<31} {origen[:14]:<14} {n:>6} {c['etiqueta_1']:>6} {c['etiqueta_0']:>6} "
              f"{c['sin_etiqueta']:>7} {c['duplicado']:>4} {otras:>6}   ({ct} / {ce})")
    n1 = sum(1 for v in filas.values() if v[1] == 1)
    print(f"\n{len(filas)} textos únicos -> {a.salida}  (ofensivo={n1}, no ofensivo={len(filas) - n1})")
    por_origen = Counter(v[2] for v in filas.values())
    print("por origen: " + ", ".join(f"{k}={v}" for k, v in por_origen.most_common()))


if __name__ == "__main__":
    main()
