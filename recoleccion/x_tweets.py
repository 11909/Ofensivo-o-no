"""
x_tweets.py
Extrae tweets de páginas de X (Twitter) GUARDADAS desde el navegador y las prefiltra con
el léxico mexicano. Además propone términos nuevos para el léxico a partir de los tweets
que etiquetaste, cerrando el ciclo:

    guardar HTML  ->  extraer  ->  etiquetar  ->  proponer  ->  fusionar al léxico  ->  extraer ...

No hace peticiones a X: solo lee archivos .html que tú guardaste (X prohíbe el scraping
automatizado). Para obtenerlos:
  1. Abre una búsqueda en X con tu sesión, p. ej. `pinche lang:es`, `"no mames" lang:es`,
     o las respuestas a un noticiero; haz scroll.
  2. Ctrl+S -> "Página web, solo HTML" y guarda en recoleccion/html_x/. X solo mantiene en
     la página los tweets cercanos a la pantalla: guarda varias veces mientras bajas
     (los duplicados se eliminan solos).

Comandos:
  python x_tweets.py extraer  --lexico lexico_mx.csv            # html_x/ -> tweets_x.csv
  # etiqueta a mano la columna `etiqueta` de tweets_x.csv (1 ofensivo, 0 no ofensivo)
  python x_tweets.py proponer --lexico lexico_mx.csv            # -> lexico_candidatos_x.csv
  # marca "si"/"no" en `aprobar` (corrige `categoria` si hace falta) y luego:
  python diccionarios_web.py fusionar --candidatos lexico_candidatos_x.csv --lexico lexico_mx.csv
  python x_tweets.py extraer  --lexico lexico_mx.csv            # re-prefiltra con el léxico nuevo

`extraer` reconstruye tweets_x.csv desde TODOS los HTML de la carpeta cada vez, pero
conserva las etiquetas que ya pusiste (por id). Así, cuando el léxico crece, la
`sugerencia` de los tweets viejos se actualiza sin perder tu trabajo.

Salidas (en .gitignore):
  tweets_x.csv              id, texto, fuente, fecha, sugerencia, terminos_lexico, etiqueta
                            (compatible con construir_dataset.py --corpus)
  lexico_candidatos_x.csv   mismo formato que lexico_candidatos.csv, para `fusionar`

Privacidad: no se guarda usuario, nombre ni ID del tweet; el id es un hash del texto, y
menciones y enlaces se reemplazan por @usuario y <URL> (igual que youtube_comentarios.py).
No subas los HTML ni los CSV al repo.
"""
import argparse
import csv
import hashlib
import math
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from youtube_comentarios import anonimizar, cargar_lexico, normalizar, prefiltrar  # noqa: E402

try:
    from diccionarios_web import leer_marcas  # conserva marcas al volver a proponer
except Exception:  # noqa: BLE001
    def leer_marcas(_ruta):
        return {}


# ==========================================================================
# EXTRAER
# ==========================================================================
def _parser():
    try:
        import lxml  # noqa: F401
        return "lxml"
    except ImportError:
        return "html.parser"


def texto_de_nodo(nodo):
    """Texto del tweet en orden; X pinta los emojis como <img alt="😂">."""
    partes = []
    for el in nodo.descendants:
        if isinstance(el, NavigableString):
            if el.parent.name not in ("script", "style"):
                partes.append(str(el))
        elif isinstance(el, Tag):
            if el.name == "img" and el.get("alt"):
                partes.append(" " + el["alt"] + " ")
            elif el.name == "br":
                partes.append("\n")
    return "".join(partes)


def tweets_de_html(html):
    """Devuelve dicts {texto, lang, fecha} de cada tweet (y tweet citado) del HTML."""
    soup = BeautifulSoup(html, _parser())
    salida = []
    for art in soup.select('article[data-testid="tweet"]') or soup.find_all("article"):
        t = art.find("time")
        fecha = t["datetime"][:10] if t and t.get("datetime") else ""
        for nodo in art.select('div[data-testid="tweetText"]'):
            salida.append({"texto": texto_de_nodo(nodo), "lang": nodo.get("lang", ""),
                           "fecha": fecha})
    if not salida:  # fragmento copiado desde DevTools sin <article>
        for nodo in soup.select('div[data-testid="tweetText"]'):
            salida.append({"texto": texto_de_nodo(nodo), "lang": nodo.get("lang", ""),
                           "fecha": ""})
    return salida


def limpiar(texto):
    texto = texto.replace("…", "...")       # "…" de X
    texto = re.sub(r"(?<!\w)(\w+\.)+(com|mx|ly|co|net|org)/\S*", "<URL>", texto)  # enlaces sin http
    return anonimizar(texto)                      # @usuario, <URL>, espacios


def id_tweet(clave):
    return "x_" + hashlib.sha1(clave.encode("utf-8")).hexdigest()[:12]


def leer_etiquetas(ruta):
    if not os.path.exists(ruta):
        return {}
    with open(ruta, encoding="utf-8-sig") as f:
        return {r["id"]: r["etiqueta"].strip() for r in csv.DictReader(f)
                if (r.get("etiqueta") or "").strip()}


def cmd_extraer(a):
    carpeta = Path(a.dir)
    archivos = sorted(carpeta.rglob("*.htm*")) if carpeta.is_dir() else [carpeta]
    archivos = [p for p in archivos if p.is_file()]
    if not archivos:
        sys.exit(f"No hay .html en {carpeta}. Guarda páginas de X ahí (ver --help).")

    lexico = cargar_lexico(a.lexico)
    previas = leer_etiquetas(a.salida)
    vistos, filas = set(), []
    st = Counter()
    for arch in archivos:
        for tw in tweets_de_html(arch.read_text(encoding="utf-8", errors="ignore")):
            st["encontrados"] += 1
            if a.solo_es and tw["lang"] and tw["lang"] != "es":
                st["otro_idioma"] += 1
                continue
            texto = limpiar(tw["texto"])
            palabras = re.sub(r"@usuario|<URL>", "", texto).split()
            if len(palabras) < a.min_palabras:
                st["cortos"] += 1
                continue
            clave = normalizar(re.sub(r"@usuario|<URL>", "", texto))
            clave = re.sub(r"\s+", " ", clave).strip()
            if clave in vistos:
                st["duplicados"] += 1
                continue
            vistos.add(clave)
            tid = id_tweet(clave)
            sug, terms = prefiltrar(texto, lexico)
            filas.append({"id": tid, "texto": texto, "fuente": "X", "fecha": tw["fecha"],
                          "sugerencia": sug, "terminos_lexico": terms,
                          "etiqueta": previas.get(tid, "")})

    # Primero lo que más conviene etiquetar
    orden = {"candidato_ofensivo": 0, "revisar": 1, "candidato_no_ofensivo": 2}
    filas.sort(key=lambda f: (f["etiqueta"] != "", orden.get(f["sugerencia"], 3)))

    campos = ["id", "texto", "fuente", "fecha", "sugerencia", "terminos_lexico", "etiqueta"]
    with open(a.salida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)

    resumen = Counter(f["sugerencia"] for f in filas)
    conservadas = sum(1 for f in filas if f["etiqueta"])
    print(f"[extraer] {len(archivos)} archivos, {st['encontrados']} tweets encontrados; "
          f"descartados: {st['duplicados']} duplicados, {st['cortos']} cortos, "
          f"{st['otro_idioma']} en otro idioma")
    print(f"[extraer] {len(filas)} tweets -> {a.salida}  {dict(resumen)}  "
          f"(etiquetas conservadas: {conservadas})")


# ==========================================================================
# PROPONER términos nuevos para el léxico
# ==========================================================================
STOP = set("""
a al algo algun alguna algunas alguno algunos ante antes aqui asi aun cada como con contra
cual cuando de del desde donde dos el ella ellas ello ellos en entre era eran es esa esas
ese eso esos esta estaba estan estar este esto estos fue fueron ha han hasta hay la las le
les lo los mas me mi mis mucho muy nada ni no nos nosotros o otra otro para pero poco por
porque que quien se sea ser si sin sobre son su sus tambien te ti tiene tienen todo todos
tu tus un una uno unos usted ustedes va van y ya yo ahi ahora bien hace hacer solo vez
pues eh ah jaja jajaja jajajaja jeje xd q k pa pq x d t
eres soy estoy estas tienes otra otro otros otras nunca siempre dice dicen sabe sabes
puede pueden quiere quieren ver vamos voy hoy dia gente cosa
usuario url
""".split())

RE_TOKEN = re.compile(r"[a-zñ]+")


def tokens(texto):
    t = normalizar(re.sub(r"@usuario|<URL>", " ", texto))
    t = re.sub(r"(ja|je|ji){2,}", " ", t)
    return [w for w in RE_TOKEN.findall(t) if len(w) >= 3 and w not in STOP]


def forma_original(termino, texto):
    """Recupera la escritura con acentos del término a partir del tweet (zangano -> zángano)."""
    palabras = re.findall(r"[^\W\d_]+", texto.lower())
    salida = []
    for w in termino.split():
        salida.append(next((p for p in palabras if normalizar(p) == w), w))
    return " ".join(salida)


def ngramas(ts):
    uni = set(ts)
    bi = {f"{x} {y}" for x, y in zip(ts, ts[1:])}
    return uni | bi


def cmd_proponer(a):
    if not os.path.exists(a.tweets):
        sys.exit(f"No existe {a.tweets}; corre primero 'extraer'")
    with open(a.tweets, encoding="utf-8-sig") as f:
        filas = list(csv.DictReader(f))

    ofens, no_ofens = [], []
    for r in filas:
        e = (r.get("etiqueta") or "").strip()
        if e == "1":
            ofens.append(r["texto"])
        elif e == "0":
            no_ofens.append(r["texto"])
    metodo = "etiquetas"
    if len(ofens) < a.min_etiquetados:
        # Sin suficientes etiquetas: usa el prefiltro (menos fiable, por eso lo avisamos)
        metodo = "prefiltro"
        ofens = [r["texto"] for r in filas if r["sugerencia"] == "candidato_ofensivo"]
        no_ofens = [r["texto"] for r in filas if r["sugerencia"] == "candidato_no_ofensivo"]
        print(f"[proponer] solo hay {sum(1 for r in filas if r.get('etiqueta') == '1')} tweets "
              f"etiquetados como 1 (< {a.min_etiquetados}); uso la `sugerencia` del prefiltro. "
              f"Etiqueta más tweets para mejores propuestas.")
    if not ofens:
        sys.exit("[proponer] no hay tweets ofensivos de donde proponer términos")

    lexico = {t for t, _, _ in cargar_lexico(a.lexico)} if a.lexico else set()

    def en_lexico(term):
        return any(term == l or term.startswith(l) and len(term) - len(l) <= 3 for l in lexico)

    c1, c0, ejemplo = Counter(), Counter(), {}
    for txt in ofens:
        for g in ngramas(tokens(txt)):
            c1[g] += 1
            ejemplo.setdefault(g, txt)
    for txt in no_ofens:
        for g in ngramas(tokens(txt)):
            c0[g] += 1
    n1, n0 = len(ofens), max(len(no_ofens), 1)

    candidatos = []
    for g, k1 in c1.items():
        if k1 < a.min_tweets or en_lexico(g):
            continue
        k0 = c0.get(g, 0)
        # log-odds suavizado: cuánto más frecuente es en ofensivos que en no ofensivos
        score = math.log((k1 + 0.5) / (n1 + 1)) - math.log((k0 + 0.5) / (n0 + 1))
        if score <= a.min_score:
            continue
        prop_ofens = k1 / (k1 + k0)
        categoria = "ofensivo" if prop_ofens >= 0.9 and k0 == 0 else "contexto"
        candidatos.append({"termino": forma_original(g, ejemplo[g]), "clave": g,
                           "categoria": categoria,
                           "confianza": round(min(1.0, prop_ofens * (1 - 1 / (k1 + 1))), 2),
                           "metodo": f"x-{metodo}", "n_fuentes": k1,
                           "fuentes": f"{k1} ofensivos / {k0} no ofensivos",
                           "ya_en_lexico": "no", "definicion": "",
                           "ejemplo": ejemplo[g][:200],
                           "nota": f"X ({k1} tweets)", "score": score})

    # Quita bigramas redundantes cuando una de sus palabras ya es candidata con igual frecuencia
    unis = {c["clave"]: c for c in candidatos if " " not in c["clave"]}
    candidatos = [c for c in candidatos if " " not in c["clave"]
                  or not any(w in unis and unis[w]["n_fuentes"] >= c["n_fuentes"]
                             for w in c["clave"].split())]
    candidatos.sort(key=lambda c: -c["score"])
    candidatos = candidatos[: a.max]

    marcas = leer_marcas(a.candidatos)
    for c in candidatos:
        m = marcas.get(normalizar(c["termino"]))
        if m:
            c["aprobar"] = m["aprobar"]
            c["categoria"] = m["categoria"] or c["categoria"]
            c["nota"] = m["nota"] or c["nota"]

    campos = ["aprobar", "termino", "categoria", "confianza", "metodo", "n_fuentes", "fuentes",
              "ya_en_lexico", "definicion", "ejemplo", "nota"]
    with open(a.candidatos, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(candidatos)
    print(f"[proponer] {len(candidatos)} términos candidatos ({len(ofens)} tweets ofensivos vs "
          f"{len(no_ofens)} no ofensivos, método: {metodo}) -> {a.candidatos}")
    print("[proponer] marca 'si'/'no' en `aprobar` y corre: python diccionarios_web.py fusionar "
          f"--candidatos {a.candidatos} --lexico {a.lexico or 'lexico_mx.csv'}")


# ==========================================================================
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("extraer", help="HTML guardados de X -> tweets_x.csv")
    p.add_argument("--dir", default="html_x", help="carpeta (o archivo) con los .html de X")
    p.add_argument("--lexico", help="lexico_mx.csv para el prefiltro")
    p.add_argument("--salida", default="tweets_x.csv")
    p.add_argument("--min-palabras", type=int, default=3)
    p.add_argument("--todos-idiomas", dest="solo_es", action="store_false",
                   help="no filtrar por lang='es' (por defecto solo español)")

    p = sub.add_parser("proponer", help="tweets_x.csv -> términos candidatos para el léxico")
    p.add_argument("--tweets", default="tweets_x.csv")
    p.add_argument("--lexico", help="lexico_mx.csv (para no proponer lo que ya está)")
    p.add_argument("--candidatos", default="lexico_candidatos_x.csv")
    p.add_argument("--min-tweets", type=int, default=3,
                   help="tweets ofensivos distintos en que debe aparecer el término")
    p.add_argument("--min-score", type=float, default=1.0,
                   help="log-odds mínimo ofensivo vs no ofensivo")
    p.add_argument("--min-etiquetados", type=int, default=30,
                   help="debajo de este número de tweets con etiqueta 1 se usa el prefiltro")
    p.add_argument("--max", type=int, default=150, help="máximo de candidatos")

    a = ap.parse_args()
    {"extraer": cmd_extraer, "proponer": cmd_proponer}[a.cmd](a)


if __name__ == "__main__":
    main()
