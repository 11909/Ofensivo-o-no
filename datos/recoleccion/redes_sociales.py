"""
redes_sociales.py
Extrae publicaciones y comentarios de páginas de X, Reddit y Facebook GUARDADAS desde el
navegador, las prefiltra con el léxico mexicano y propone términos nuevos para el léxico
a partir de lo que etiquetaste:

    guardar HTML  ->  extraer  ->  etiquetar  ->  proponer  ->  fusionar al léxico  ->  extraer ...

No hace peticiones a ninguna red: solo lee archivos .html que tú guardaste (X, Reddit y
Facebook prohíben el scraping automatizado; la API de Reddit requiere aprobación desde 2025 y
la de Facebook solo da comentarios de páginas que administras). Cómo guardar:
  - X:        busca p. ej. `pinche lang:es` o abre las respuestas de un noticiero, haz scroll.
  - Reddit:   abre el hilo, de preferencia en old.reddit.com (HTML más limpio), y despliega
              "load more comments" / "más respuestas".
  - Facebook: abre la publicación, cambia el orden a "Todos los comentarios", despliega
              respuestas y "Ver más" de los comentarios largos.
  Luego Ctrl+S -> "Página web, solo HTML" en datos/recoleccion/html_redes/ (puedes usar
  subcarpetas). Estas redes solo dejan en la página lo cercano a la pantalla: guarda varias
  veces mientras bajas; los duplicados se eliminan solos. La red se detecta sola.

Comandos:
  python redes_sociales.py extraer  --lexico lexico_mx.csv      # html_redes/ -> comentarios_redes.csv
  # etiqueta a mano la columna `etiqueta` (1 ofensivo, 0 no ofensivo)
  python redes_sociales.py proponer --lexico lexico_mx.csv      # -> lexico_candidatos_redes.csv
  # marca "si"/"no" en `aprobar` (corrige `categoria` si hace falta) y luego:
  python diccionarios_web.py fusionar --candidatos lexico_candidatos_redes.csv --lexico lexico_mx.csv
  python redes_sociales.py extraer  --lexico lexico_mx.csv      # re-prefiltra con el léxico nuevo

`extraer` reconstruye el CSV desde TODOS los HTML de la carpeta cada vez, pero conserva las
etiquetas que ya pusiste (por id). Así, cuando el léxico crece, la `sugerencia` de los
textos viejos se actualiza sin perder tu trabajo.

Salidas (en .gitignore):
  comentarios_redes.csv          id, texto, fuente, tipo, fecha, sugerencia, terminos_lexico,
                                 etiqueta   (compatible con construir_dataset.py --corpus)
  lexico_candidatos_redes.csv    mismo formato que lexico_candidatos.csv, para `fusionar`

Privacidad: no se guarda usuario, nombre ni ID original; el id es un hash del texto, y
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
from collections import Counter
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
# Utilidades HTML
# ==========================================================================
def _parser():
    try:
        import lxml  # noqa: F401
        return "lxml"
    except ImportError:
        return "html.parser"


def texto_de_nodo(nodo, saltar=None):
    """Texto en orden; las redes pintan los emojis como <img alt="😂">.
    `saltar(tag)` -> True para ignorar un subárbol (p. ej. el nombre del autor)."""
    partes = []

    def visitar(el):
        if isinstance(el, NavigableString):
            if el.parent is not None and el.parent.name not in ("script", "style"):
                partes.append(str(el))
            return
        if not isinstance(el, Tag) or (saltar and saltar(el)):
            return
        if el.name == "img" and el.get("alt"):
            partes.append(" " + el["alt"] + " ")
        elif el.name == "br":
            partes.append("\n")
        elif el.name in ("p", "div", "li"):
            partes.append(" ")
        for hijo in el.children:
            visitar(hijo)

    visitar(nodo)
    return "".join(partes)


def item(texto, red, tipo="comentario", lang="", fecha=""):
    return {"texto": texto, "red": red, "tipo": tipo, "lang": lang, "fecha": fecha}


def fecha_de(el):
    t = el.find("time") if el is not None else None
    if t is None:
        return ""
    for attr in ("datetime", "ts", "title"):
        v = t.get(attr, "")
        if re.match(r"\d{4}-\d{2}-\d{2}", v):
            return v[:10]
    return ""


# ==========================================================================
# X (Twitter)
# ==========================================================================
def es_x(soup, html):
    return soup.select_one('div[data-testid="tweetText"]') is not None


def extraer_x(soup):
    salida = []
    for art in soup.select('article[data-testid="tweet"]') or soup.find_all("article"):
        fecha = fecha_de(art)
        for i, nodo in enumerate(art.select('div[data-testid="tweetText"]')):
            salida.append(item(texto_de_nodo(nodo), "X", "tweet" if i == 0 else "citado",
                               nodo.get("lang", ""), fecha))
    if not salida:  # fragmento copiado desde DevTools sin <article>
        for nodo in soup.select('div[data-testid="tweetText"]'):
            salida.append(item(texto_de_nodo(nodo), "X", "tweet", nodo.get("lang", "")))
    return salida


# ==========================================================================
# Reddit (old.reddit.com y Reddit nuevo "shreddit")
# ==========================================================================
def es_reddit(soup, html):
    return (soup.find("shreddit-comment") is not None or soup.find("shreddit-post") is not None
            or soup.select_one("div.thing.comment, div.thing.link") is not None
            or "reddit.com" in _sitio(soup))


def extraer_reddit(soup):
    salida = []
    # --- old.reddit.com ---
    for link in soup.select("div.thing.link"):
        titulo = link.select_one("a.title")
        cuerpo = link.select_one("div.expando div.md")
        texto = " ".join(x for x in (titulo.get_text(" ") if titulo else "",
                                     texto_de_nodo(cuerpo) if cuerpo else "") if x)
        salida.append(item(texto, "Reddit", "post", fecha=fecha_de(link)))
    for c in soup.select("div.thing.comment"):
        entry = c.find("div", class_="entry", recursive=False)
        md = entry.select_one("div.usertext-body div.md") if entry else None
        if md:
            salida.append(item(texto_de_nodo(md), "Reddit", fecha=fecha_de(entry)))
    # --- Reddit nuevo ---
    for post in soup.find_all("shreddit-post"):
        cuerpo = post.select_one('div[slot="text-body"]')
        texto = " ".join(x for x in (post.get("post-title", ""),
                                     texto_de_nodo(cuerpo) if cuerpo else "") if x)
        salida.append(item(texto, "Reddit", "post", fecha=post.get("created-timestamp", "")[:10]))
    for c in soup.find_all("shreddit-comment"):
        cuerpo = c.find("div", attrs={"slot": "comment"}, recursive=False) \
            or c.select_one('div[slot="comment"]')
        if cuerpo and cuerpo.find_parent("shreddit-comment") is c:
            salida.append(item(texto_de_nodo(cuerpo), "Reddit", fecha=fecha_de(c)))
    return [s for s in salida if s["texto"].strip().lower() not in ("[deleted]", "[removed]",
                                                                    "[eliminado]", "")]


# ==========================================================================
# Facebook (heurístico: las clases CSS son aleatorias, se usan roles y atributos)
# ==========================================================================
RE_FB_UI = re.compile(
    r"^(ver más|ver menos|see more|see less|me gusta|like|responder|reply|compartir|share|"
    r"ver traducción|see translation|editado|edited|autor|author|top fan|fan destacado|"
    r"\d+\s*(s|min|h|d|sem|a|m|y|w)|hace .*|\d+)$", re.I)
RE_ARTICULO_COMENTARIO = re.compile(r"coment|comment|respuesta|reply", re.I)


def es_facebook(soup, html):
    return "facebook.com" in _sitio(soup) or 'content="Facebook"' in html[:20000]


def _ancestro_articulo(el):
    return el.find_parent(attrs={"role": "article"})


def extraer_facebook(soup):
    salida = []
    # Texto de la publicación
    for nodo in soup.select('div[data-ad-preview="message"], div[data-ad-comet-preview="message"]'):
        salida.append(item(texto_de_nodo(nodo), "Facebook", "post"))
    # Comentarios y respuestas: <div role="article" aria-label="Comentario de …">
    for art in soup.find_all(attrs={"role": "article"}):
        if not RE_ARTICULO_COMENTARIO.search(art.get("aria-label", "")):
            continue
        partes = []
        for d in art.find_all("div", attrs={"dir": "auto"}):
            if _ancestro_articulo(d) is not art or d.find_parent("a") is not None:
                continue
            if d.find_parent("div", attrs={"dir": "auto"}) is not None:
                continue  # ya incluido por su contenedor
            t = texto_de_nodo(d, saltar=lambda tag: tag.name == "a" and
                              "/user/" in tag.get("href", "") or tag.get("role") == "button")
            t = re.sub(r"\s*(Ver más|See more)\s*$", "", t.strip(), flags=re.I)
            if t and not RE_FB_UI.match(t):
                partes.append(t)
        if partes:
            salida.append(item(" ".join(partes), "Facebook", fecha=fecha_de(art)))
    return salida


# ==========================================================================
def _sitio(soup):
    for sel, attr in (('meta[property="og:site_name"]', "content"),
                      ('meta[property="og:url"]', "content"), ('link[rel="canonical"]', "href")):
        m = soup.select_one(sel)
        if m and m.get(attr):
            return m[attr].lower()
    return ""


LECTORES = [("X", es_x, extraer_x), ("Reddit", es_reddit, extraer_reddit),
            ("Facebook", es_facebook, extraer_facebook)]


def textos_de_html(html):
    """Devuelve (red, [items]) detectando la red por el contenido del HTML."""
    soup = BeautifulSoup(html, _parser())
    for red, detectar, extraer in LECTORES:
        if detectar(soup, html):
            return red, extraer(soup)
    return None, []


# ==========================================================================
# EXTRAER
# ==========================================================================
def limpiar(texto):
    texto = texto.replace("…", "...")
    texto = re.sub(r"(?<!\w)(\w+\.)+(com|mx|ly|co|net|org)/\S*", "<URL>", texto)
    texto = re.sub(r"(?<!\w)u/[\w\-]+", "@usuario", texto)          # menciones de Reddit
    return anonimizar(texto)


def id_texto(red, clave):
    return red[0].lower() + "_" + hashlib.sha1(clave.encode("utf-8")).hexdigest()[:12]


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
        sys.exit(f"No hay .html en {carpeta}. Guarda páginas ahí (ver --help).")

    lexico = cargar_lexico(a.lexico)
    previas = leer_etiquetas(a.salida)
    vistos, filas, st, por_red = set(), [], Counter(), Counter()
    for arch in archivos:
        red, items = textos_de_html(arch.read_text(encoding="utf-8", errors="ignore"))
        if red is None:
            print(f"[extraer] {arch.name}: no reconocí la red (¿es una página de X, Reddit "
                  f"o Facebook guardada como HTML?)", file=sys.stderr)
            continue
        if not items:
            print(f"[extraer] {arch.name}: es {red} pero no encontré textos; avísame para "
                  f"ajustar el lector", file=sys.stderr)
        for it in items:
            st["encontrados"] += 1
            # X adivina mal el idioma de textos cortos ("Ridículo" -> pt, "CHGTPM" -> fr):
            # solo se descarta por idioma si el texto tiene al menos 5 palabras
            if (a.solo_es and it["lang"] and it["lang"] != "es"
                    and len(it["texto"].split()) >= 5):
                st["otro_idioma"] += 1
                continue
            texto = limpiar(it["texto"])
            if len(re.sub(r"@usuario|<URL>", "", texto).split()) < a.min_palabras:
                st["cortos"] += 1
                continue
            clave = re.sub(r"\s+", " ", normalizar(re.sub(r"@usuario|<URL>", "", texto))).strip()
            if clave in vistos:
                st["duplicados"] += 1
                continue
            vistos.add(clave)
            tid = id_texto(it["red"], clave)
            sug, terms = prefiltrar(texto, lexico)
            por_red[it["red"]] += 1
            filas.append({"id": tid, "texto": texto, "fuente": it["red"], "tipo": it["tipo"],
                          "fecha": it["fecha"], "sugerencia": sug, "terminos_lexico": terms,
                          "etiqueta": previas.get(tid, "")})

    orden = {"candidato_ofensivo": 0, "revisar": 1, "candidato_no_ofensivo": 2}
    filas.sort(key=lambda f: (f["etiqueta"] != "", orden.get(f["sugerencia"], 3)))

    campos = ["id", "texto", "fuente", "tipo", "fecha", "sugerencia", "terminos_lexico", "etiqueta"]
    with open(a.salida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)

    print(f"[extraer] {len(archivos)} archivos, {st['encontrados']} textos encontrados; "
          f"descartados: {st['duplicados']} duplicados, {st['cortos']} cortos, "
          f"{st['otro_idioma']} en otro idioma")
    print(f"[extraer] {len(filas)} textos -> {a.salida}  por red: {dict(por_red)}  "
          f"{dict(Counter(f['sugerencia'] for f in filas))}  "
          f"(etiquetas conservadas: {sum(1 for f in filas if f['etiqueta'])})")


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
    """Recupera la escritura con acentos del término a partir del texto (zangano -> zángano)."""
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
    if not os.path.exists(a.comentarios):
        sys.exit(f"No existe {a.comentarios}; corre primero 'extraer'")
    with open(a.comentarios, encoding="utf-8-sig") as f:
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
        print(f"[proponer] solo hay {sum(1 for r in filas if r.get('etiqueta') == '1')} textos "
              f"etiquetados como 1 (< {a.min_etiquetados}); uso la `sugerencia` del prefiltro. "
              f"Etiqueta más textos para mejores propuestas.")
    if not ofens:
        sys.exit("[proponer] no hay textos ofensivos de donde proponer términos")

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
        if k1 < a.min_textos or en_lexico(g):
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
                           "metodo": f"redes-{metodo}", "n_fuentes": k1,
                           "fuentes": f"{k1} ofensivos / {k0} no ofensivos",
                           "ya_en_lexico": "no", "definicion": "",
                           "ejemplo": ejemplo[g][:200],
                           "nota": f"redes ({k1} textos)", "score": score})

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
    print(f"[proponer] {len(candidatos)} términos candidatos ({len(ofens)} textos ofensivos vs "
          f"{len(no_ofens)} no ofensivos, método: {metodo}) -> {a.candidatos}")
    print("[proponer] marca 'si'/'no' en `aprobar` y corre: python diccionarios_web.py fusionar "
          f"--candidatos {a.candidatos} --lexico {a.lexico or 'lexico_mx.csv'}")


# ==========================================================================
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("extraer", help="HTML guardados de X/Reddit/Facebook -> CSV")
    p.add_argument("--dir", default="html_redes", help="carpeta (o archivo) con los .html")
    p.add_argument("--lexico", help="lexico_mx.csv para el prefiltro")
    p.add_argument("--salida", default="comentarios_redes.csv")
    p.add_argument("--min-palabras", type=int, default=1,
                   help="descarta textos con menos palabras (sin contar @usuario ni <URL>). "
                        "Por defecto 1: se conservan insultos de una sola palabra "
                        "(\"Rateros\", \"CHGTPM\") y los de puro emoji")
    p.add_argument("--todos-idiomas", dest="solo_es", action="store_false",
                   help="no filtrar por idioma (solo X marca el idioma; por defecto solo 'es')")

    p = sub.add_parser("proponer", help="CSV etiquetado -> términos candidatos para el léxico")
    p.add_argument("--comentarios", default="comentarios_redes.csv",
                   help="CSV con columnas texto, sugerencia, etiqueta (sirve el de YouTube)")
    p.add_argument("--lexico", help="lexico_mx.csv (para no proponer lo que ya está)")
    p.add_argument("--candidatos", default="lexico_candidatos_redes.csv")
    p.add_argument("--min-textos", type=int, default=3,
                   help="textos ofensivos distintos en que debe aparecer el término")
    p.add_argument("--min-score", type=float, default=1.0,
                   help="log-odds mínimo ofensivo vs no ofensivo")
    p.add_argument("--min-etiquetados", type=int, default=30,
                   help="debajo de este número de textos con etiqueta 1 se usa el prefiltro")
    p.add_argument("--max", type=int, default=150, help="máximo de candidatos")

    a = ap.parse_args()
    {"extraer": cmd_extraer, "proponer": cmd_proponer}[a.cmd](a)


if __name__ == "__main__":
    main()
