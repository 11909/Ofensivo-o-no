"""
redes_html.py
Extrae textos (publicaciones y comentarios) de HTML crudo de redes sociales, los anonimiza,
los prefiltra con lexico_mx.csv y propone términos NUEVOS para el léxico a partir de
patrones de insulto ("eres un X", "no seas X", "pinche X", "X de mierda"…).

Plataformas reconocidas: X/Twitter, Facebook, Instagram, TikTok, Reddit, YouTube.
Cualquier otra página (foros, blogs, noticias con comentarios) pasa por un extractor
genérico. Si el HTML no trae el texto en el DOM (guardado "solo HTML" de una app que carga
con JavaScript), se buscan los textos en los JSON embebidos en <script>.

Cómo conseguir el HTML (las redes cargan los comentarios con JavaScript):
  - Abre la publicación, despliega los comentarios que quieras y
      a) Ctrl+S -> "Página web completa", o
      b) F12 -> clic derecho en <html> -> Copiar -> "Copiar outerHTML" y pégalo en un .html.
  - Guarda los archivos en html_redes/ (no se suben al repo).

Ejemplos:
  python redes_html.py --lexico lexico_mx.csv                     # todo html_redes/
  python redes_html.py hilo1.html hilo2.html --lexico lexico_mx.csv
  python redes_html.py - --lexico lexico_mx.csv < pegado.html     # desde stdin
  python redes_html.py --lexico lexico_mx.csv --solo-groserias    # descarta lo limpio

Salidas (en .gitignore):
  frases_redes.csv              id, texto, plataforma, fuente, sugerencia, terminos_lexico,
                                terminos_nuevos, etiqueta
      Se ACUMULA entre corridas: las filas ya existentes (y la etiqueta que les pusiste)
      se conservan; solo se agregan textos nuevos. Llena `etiqueta` (1 ofensivo, 0 no)
      y pásalo como --corpus a datos/construir_dataset.py (las filas sin etiqueta se omiten).
  lexico_candidatos_redes.csv   mismo formato que lexico_candidatos.csv. Marca `aprobar`
      con "si"/"no" (puedes corregir `categoria`: ofensivo | contexto | neutro) y corre
          python diccionarios_web.py fusionar --candidatos lexico_candidatos_redes.csv \\
                 --lexico lexico_mx.csv
      Las marcas se conservan si vuelves a correr este script.

Privacidad: no se guardan nombres de usuario (los nombres van en enlaces y se excluyen);
menciones, URLs, correos y teléfonos se reemplazan por @usuario, <URL>, <EMAIL>, <TEL>.
El id de cada fila es un hash del texto.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from urllib.parse import urlparse

from bs4 import BeautifulSoup, NavigableString

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from youtube_comentarios import anonimizar, cargar_lexico, normalizar, prefiltrar  # noqa: E402
from diccionarios_web import (RE_INSULTO_DIRECTO, STOP_ES, _tiene_lxml, es_espanol,  # noqa: E402
                              leer_marcas)

# ==========================================================================
# 1. PLATAFORMAS: dominios y selectores CSS del texto de publicaciones/comentarios
# ==========================================================================
PLATAFORMAS = [
    ("x", ("x.com", "twitter.com"), [
        '[data-testid="tweetText"]',
    ]),
    ("youtube", ("youtube.com", "youtu.be"), [
        "#content-text",
    ]),
    ("reddit", ("reddit.com",), [
        'h1[slot="title"]', 'div[slot="text-body"]', '[id$="-post-rtjson-content"]',
        'shreddit-comment div[slot="comment"]', '[data-testid="comment"]',
        ".usertext-body .md", "a.title",
    ]),
    ("tiktok", ("tiktok.com",), [
        '[data-e2e="browse-video-desc"]', '[data-e2e="video-desc"]',
        '[data-e2e="comment-level-1"]', '[data-e2e="comment-level-2"]',
    ]),
    ("facebook", ("facebook.com", "fb.com", "fb.watch"), [
        'div[data-ad-preview="message"]', 'div[data-ad-comet-preview="message"]',
        'div[role="article"] div[dir="auto"][style*="text-align"]',
    ]),
    ("instagram", ("instagram.com",), [
        'h1[dir="auto"]', 'ul li span[dir="auto"]', 'div[role="dialog"] span[dir="auto"]',
    ]),
    ("threads", ("threads.net", "threads.com"), [
        'div[data-pressable-container="true"] span[dir="auto"]',
    ]),
]
GENERICOS = [
    '[itemprop="text"]', '[itemprop="commentText"]', '[class*="comment-body" i]',
    '[class*="comment-content" i]', '[class*="comment-text" i]', '[class*="comment" i] p',
    '[class*="post-body" i]', '[class*="message-body" i]', "blockquote",
]

# Claves de JSON embebido que suelen contener texto escrito por usuarios
CLAVES_JSON = {"full_text", "text", "comment_text", "commenttext", "body", "articlebody",
               "desc", "caption", "content", "selftext", "title", "message"}

QUITAR_TAGS = ["script", "style", "noscript", "svg", "button", "time", "nav", "header", "footer",
               "form", "input", "select", "textarea"]

# Textos de interfaz que no son comentarios
UI = {
    "responder", "reply", "me gusta", "like", "likes", "ver traduccion", "see translation",
    "traducir", "translate", "ver mas", "see more", "mostrar mas", "show more", "leer mas",
    "ocultar", "hide", "editado", "edited", "autor", "author", "creador", "creator", "seguir",
    "follow", "siguiendo", "following", "compartir", "share", "fijado", "pinned", "denunciar",
    "report", "mas relevantes", "most relevant", "todos los comentarios", "all comments",
    "escribe un comentario", "add a comment", "agrega un comentario", "publicar", "post",
    "ver respuestas", "view replies", "ocultar respuestas", "hide replies", "verificado",
    "verified", "patrocinado", "sponsored", "original", "sonido original", "original sound",
}
RE_UI = re.compile(
    r"^(?:hace\s+)?\d+[\s.,]*(?:s|seg|min|m|h|hr|hrs|d|dias?|sem|semanas?|w|mes(?:es)?|a|anos?|y|"
    r"mil|k|m|mill)?\.?$|"
    r"^ver (?:las )?\d+ respuestas?$|^view \d+ repl(?:y|ies)$|^\d+ respuestas?$|"
    r"^(?:responder|reply|me gusta|like)\s*\d*$", re.I)
RE_COLA_UI = re.compile(r"\s*(?:…|\.\.\.)?\s*(?:ver traducci[oó]n|see translation|ver m[aá]s|"
                        r"see more|mostrar m[aá]s|show more|leer m[aá]s|\(editado\)|\(edited\))\s*$",
                        re.I)
RE_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
RE_TEL = re.compile(r"(?<!\w)(?:\+?52[\s-]?)?(?:\d[\s-]?){10}(?!\w)")
RE_ORACION = re.compile(r"(?<=[.!?¡¿…])\s+|\n+")


# ==========================================================================
# 2. EXTRACCIÓN
# ==========================================================================
def parsear(html):
    return BeautifulSoup(html, "lxml") if _tiene_lxml() else BeautifulSoup(html, "html.parser")


def url_de(soup):
    for tag, attr, clave in (("link", "rel", "canonical"), ("meta", "property", "og:url"),
                             ("meta", "name", "twitter:url")):
        el = soup.find(tag, attrs={attr: clave})
        if el:
            v = el.get("href") or el.get("content")
            if v:
                return v
    return ""


def detectar_plataforma(soup, url):
    dominio = urlparse(url).netloc.lower()
    for nombre, dominios, _ in PLATAFORMAS:
        if any(dominio == d or dominio.endswith("." + d) for d in dominios):
            return nombre
    sitio = soup.find("meta", attrs={"property": "og:site_name"})
    sitio = normalizar(sitio.get("content", "")) if sitio else ""
    for nombre, dominios, selectores in PLATAFORMAS:
        if sitio and (sitio.startswith(nombre) or sitio.split(".")[0] in [d.split(".")[0] for d in dominios]):
            return nombre
        if any(soup.select_one(s) for s in selectores[:2] + selectores[-1:]):
            return nombre
    return "generico"


def preparar_dom(soup):
    # emojis como <img alt="😂"> -> texto (el profe puede evaluar con emojis/emoticonos)
    for img in soup.find_all("img"):
        alt = (img.get("alt") or "").strip()
        if alt and len(alt) <= 8 and not re.search(r"[A-Za-z0-9]", alt):
            img.replace_with(NavigableString(alt))
        else:
            img.decompose()
    for br in soup.find_all("br"):
        br.replace_with(NavigableString("\n"))
    for t in soup(QUITAR_TAGS):
        t.decompose()


def texto_nodo(nodo):
    """Texto en línea: no mete espacios entre <span> pegados, sí entre bloques."""
    partes = []
    for d in nodo.descendants:
        if isinstance(d, NavigableString):
            if d.find_parent("a") and re.match(r"^\s*@", str(d)):
                partes.append("@usuario")
            else:
                partes.append(str(d))
        elif d.name in ("p", "div", "li"):
            partes.append(" ")
    return re.sub(r"[ \t\r\f\v]+", " ", "".join(partes)).strip()


def nodos_de(soup, selectores):
    vistos, nodos = set(), []
    for sel in selectores:
        try:
            encontrados = soup.select(sel)
        except Exception:                      # selector no soportado por esta versión
            continue
        for n in encontrados:
            if id(n) not in vistos:
                vistos.add(id(n))
                nodos.append(n)
    # quita nodos dentro de otro nodo elegido y los que están dentro de un enlace (nombres)
    ids = {id(n) for n in nodos}
    salida = []
    for n in nodos:
        if any(id(p) in ids for p in n.parents) or n.find_parent("a") and n.name != "a":
            continue
        salida.append(n)
    return salida


def textos_json(soup):
    """Plan B: textos en JSON embebido (__NEXT_DATA__, ld+json, datos de rehidratación…)."""
    textos = []

    def recorrer(o, clave=""):
        if isinstance(o, dict):
            for k, v in o.items():
                recorrer(v, str(k).lower())
        elif isinstance(o, list):
            for v in o:
                recorrer(v, clave)
        elif isinstance(o, str) and clave in CLAVES_JSON:
            s = o.strip()
            if 2 <= len(s.split()) and len(s) <= 2000 and not s.startswith(("http", "{", "<")):
                textos.append(s)

    for sc in soup.find_all("script"):
        contenido = sc.string or sc.get_text() or ""
        tipo = (sc.get("type") or "").lower()
        if "json" not in tipo and not re.match(r"^\s*[\[{]", contenido):
            m = re.search(r"=\s*(\{.*\})\s*;?\s*$", contenido, re.S)   # window.X = {...};
            if not m:
                continue
            contenido = m.group(1)
        try:
            recorrer(json.loads(contenido))
        except (ValueError, RecursionError):
            continue
    return textos


def extraer_textos(html):
    """Devuelve (plataforma, url, [textos crudos], metodo)."""
    soup = parsear(html)
    url = url_de(soup)
    plataforma = detectar_plataforma(soup, url)
    respaldo_json = textos_json(soup)          # antes de quitar los <script>
    preparar_dom(soup)
    selectores = next((s for n, _, s in PLATAFORMAS if n == plataforma), GENERICOS)
    textos = [texto_nodo(n) for n in nodos_de(soup, selectores)]
    metodo = "dom"
    if plataforma == "generico" and not textos:
        textos = [texto_nodo(n) for n in nodos_de(soup, ["article p", "main p", "p"])]
        metodo = "dom_parrafos"
    if not [t for t in textos if t]:
        textos, metodo = respaldo_json, "json"
    return plataforma, url, textos, metodo


# ==========================================================================
# 3. LIMPIEZA
# ==========================================================================
def es_ui(t):
    n = normalizar(t).strip(" .:·•|")
    return not n or n in UI or bool(RE_UI.match(n))


def limpiar(t):
    t = RE_COLA_UI.sub("", t)
    t = RE_EMAIL.sub("<EMAIL>", t)
    t = RE_TEL.sub("<TEL>", t)
    t = anonimizar(t)                           # URLs y menciones; colapsa espacios
    return re.sub(r"(?:@usuario\s*){2,}", "@usuario ", t).strip()


def partir(t, max_caracteres):
    """Textos largos (hilos, publicaciones) -> oraciones, para que cada fila sea una idea."""
    if len(t) <= max_caracteres:
        return [t]
    trozos, actual = [], ""
    for o in (x.strip() for x in RE_ORACION.split(t)):
        if not o:
            continue
        if actual and len(actual) + len(o) + 1 > max_caracteres:
            trozos.append(actual)
            actual = o
        else:
            actual = f"{actual} {o}".strip()
    if actual:
        trozos.append(actual)
    return [x[:max_caracteres] for x in trozos]


# ==========================================================================
# 4. TÉRMINOS NUEVOS por patrones de insulto
# ==========================================================================
# (nombre, patrón con grupo x, fuerte). "Fuerte" = casi siempre señala un insulto.
_W = r"[a-záéíóúüñ]+"
PATRONES = [
    ("eres_un", rf"\b(?:eres|son|eras|sean|seas|es) (?:un|una|unos|unas|bien|muy|tan|re|alto|alta|"
                rf"pinche|pinches|bien pinche|grandisimo|grandísimo|grandisima|grandísima) (?P<x>{_W})", True),
    ("no_seas", rf"\bno (?:seas|sean|sea) (?:tan |bien |pinche )?(?P<x>{_W})", True),
    ("pedazo_de", rf"\b(?:pedazo|bola|punta|montón|monton|manada|bonche) de (?P<x>{_W})", True),
    ("de_mierda", rf"\b(?P<x>{_W}) (?:de mierda|de la verga|culero|culera|culeros|culeras|"
                  rf"hijos? de (?:su|tu|la) (?:puta )?madre)\b", False),     # X suele ser el blanco
    ("pinche_x", rf"\b(?:pinche|pinches|puto|putos|puta|putas|maldito|maldita|malditos|malditas|"
                 rf"jodido|jodida|perro|perra) (?P<x>{_W})", False),
    ("vocativo", rf"(?:^|[,!¡]\s*)(?:pinche |puto |pinches |maldito )?(?P<x>{_W}) (?:de mierda|"
                 rf"culero|culera|pendejo|pendeja)\b", False),
]
_PATRONES = [(n, re.compile(p), f) for n, p, f in PATRONES]
NO_TERMINO = STOP_ES | set(
    "un una unos unas el la los las lo le les mi tu su sus mis tus nuestro nuestra que qué "
    "mas más muy tan bien mal poco poca nada todo toda todos todas otro otra otros otras asi así "
    "ya no si sí pues pero porque cuando como cómo aqui aquí alla allá verdad neta vez veces "
    "gran grande mismo misma mejor peor primer primera ese esa esos esas este esta estos estas "
    "hay ser estar ir hacer tener ver decir dia día dias días cosa cosas gente persona personas "
    "vida vato wey güey we buey hombre mujer señor señora joven chavo chava morro morra niño niña "
    "verga madre mierda puta puto pinche pinches buen buena buenos buenas nuevo nueva nuevos "
    "nuevas gran pequeño pequeña hecho tema problema ejemplo error momento lugar video partido "
    "pais país tipo tipa caso favor amigo amiga hermano hermana compa carnal".split())


def raiz(palabra):
    """Agrupa plural y femenino: rateros/ratera -> ratero, lambiscones -> lambiscon."""
    p = normalizar(palabra)
    if p.endswith("ones") and len(p) > 5:
        p = p[:-2]
    elif p.endswith("es") and len(p) > 4 and p[-3] not in "aeiou":
        p = p[:-2]
    elif p.endswith("s") and len(p) > 3:
        p = p[:-1]
    return p[:-1] + "o" if p.endswith("a") and len(p) > 3 else p


def nuevos_terminos(texto, en_lexico):
    """[(termino, patron, fuerte)] de palabras que llenan el hueco del insulto y aún no
    están en el léxico."""
    t = re.sub(r"(.)\1{2,}", r"\1", texto.lower())
    salida = []
    for nombre, patron, fuerte in _PATRONES:
        for m in patron.finditer(t):
            x = m.group("x")
            nx = normalizar(x)
            if len(nx) < 3 or x in NO_TERMINO or nx in NO_TERMINO or nx in en_lexico:
                continue
            r = raiz(nx)
            if r in en_lexico or any(raiz(k) == r for k in en_lexico) or any(
                    nx.startswith(k) and len(nx) - len(k) <= 3 for k in en_lexico if len(k) >= 4):
                continue                         # naca, pendejazo, pendejos… ya en el léxico
            salida.append((x, nombre, fuerte))
    return salida


def zipf(palabra):
    try:
        from wordfreq import zipf_frequency
        return zipf_frequency(palabra, "es")
    except ImportError:
        return None


# ==========================================================================
# 5. PRINCIPAL
# ==========================================================================
CAMPOS_FRASES = ["id", "texto", "plataforma", "fuente", "sugerencia", "terminos_lexico",
                 "terminos_nuevos", "etiqueta"]
CAMPOS_CAND = ["aprobar", "termino", "categoria", "confianza", "metodo", "n_fuentes", "n_textos",
               "ya_en_lexico", "ejemplo", "nota"]


def leer_csv(ruta):
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def escribir_csv(ruta, campos, filas):
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def archivos_entrada(a):
    if a.archivos:
        return a.archivos
    if not os.path.isdir(a.dir):
        sys.exit(f"No existe {a.dir}/; guarda ahí los .html o pásalos como argumentos")
    arch = sorted(os.path.join(a.dir, f) for f in os.listdir(a.dir)
                  if f.lower().endswith((".html", ".htm", ".txt")))
    if not arch:
        sys.exit(f"No hay .html en {a.dir}/")
    return arch


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivos", nargs="*", help=".html a procesar ('-' = stdin). "
                                                "Sin argumentos: todo --dir")
    ap.add_argument("--dir", default="html_redes")
    ap.add_argument("--lexico", help="lexico_mx.csv")
    ap.add_argument("--salida", default="frases_redes.csv")
    ap.add_argument("--candidatos", default="lexico_candidatos_redes.csv")
    ap.add_argument("--solo-groserias", action="store_true",
                    help="guarda solo textos con groserías del léxico o patrones de insulto")
    ap.add_argument("--min-caracteres", type=int, default=3)
    ap.add_argument("--max-caracteres", type=int, default=400,
                    help="textos más largos se parten en oraciones")
    ap.add_argument("--todos-idiomas", action="store_true", help="no descarta textos en inglés")
    a = ap.parse_args()

    lexico = cargar_lexico(a.lexico) if a.lexico else []
    if not lexico:
        print("Aviso: sin --lexico no hay prefiltro (todo queda como candidato_no_ofensivo)",
              file=sys.stderr)
    en_lexico = {t for t, _, _ in lexico}

    previas = leer_csv(a.salida)
    ids_previos = {r["id"] for r in previas}
    nuevas, resumen = [], defaultdict(int)

    for ruta in archivos_entrada(a):
        if ruta == "-":
            html, nombre = sys.stdin.buffer.read(), "stdin"
        else:
            with open(ruta, "rb") as f:
                html = f.read()
            nombre = os.path.basename(ruta)
        plataforma, url, crudos, metodo = extraer_textos(html)
        # fuente = sitio + hash de la publicación (la URL puede traer el nombre del autor)
        fuente = (urlparse(url).netloc or nombre) + "#" + hashlib.sha1(
            (url or nombre).encode()).hexdigest()[:8]
        n_antes, n_textos = len(nuevas), 0
        for crudo in crudos:
            if es_ui(crudo):
                continue
            for texto in partir(limpiar(crudo), a.max_caracteres):
                if len(texto) < a.min_caracteres or es_ui(texto):
                    continue
                if not a.todos_idiomas and not es_espanol(texto):
                    continue
                n_textos += 1
                norm = normalizar(texto)
                id_ = hashlib.sha1(norm.encode()).hexdigest()[:12]
                if id_ in ids_previos:
                    continue
                sug, terms = prefiltrar(texto, lexico)
                hallados = nuevos_terminos(texto, en_lexico)
                if sug == "candidato_no_ofensivo" and (RE_INSULTO_DIRECTO.search(norm) or hallados):
                    sug = "revisar"
                if a.solo_groserias and sug == "candidato_no_ofensivo":
                    continue
                ids_previos.add(id_)
                nuevas.append({"id": id_, "texto": texto, "plataforma": plataforma,
                               "fuente": fuente, "sugerencia": sug, "terminos_lexico": terms,
                               "terminos_nuevos": "|".join(sorted({h[0] for h in hallados})),
                               "etiqueta": ""})
                resumen[sug] += 1
        print(f"[{plataforma:>9}] {nombre}: {len(crudos)} bloques ({metodo}), "
              f"{n_textos} textos, +{len(nuevas) - n_antes} nuevos")
        if not crudos:
            print("           sin texto: ¿guardaste 'solo HTML'? Usa 'Página web completa' o "
                  "copia el outerHTML desde F12", file=sys.stderr)

    todas = previas + nuevas
    escribir_csv(a.salida, CAMPOS_FRASES, todas)
    print(f"\n+{len(nuevas)} textos {dict(resumen)} -> {a.salida} "
          f"({len(todas)} en total; {len(previas)} ya estaban)")
    escribir_candidatos(a, todas, en_lexico)


def escribir_candidatos(a, filas_frases, en_lexico):
    """Recalcula los candidatos con TODO el CSV acumulado (no duplica conteos entre corridas)
    y conserva las marcas de 'aprobar', 'categoria' y 'nota' que ya hayas puesto."""
    cand = defaultdict(lambda: {"forma": None, "patrones": set(), "fuerte": False,
                                "fuentes": set(), "textos": 0, "ejemplo": ""})
    for r in filas_frases:
        for x, patron, fuerte in nuevos_terminos(r["texto"], en_lexico):
            c = cand[raiz(x)]
            if not c["forma"] or len(x) < len(c["forma"]):
                c["forma"] = x                  # la forma más corta suele ser el singular
            c["patrones"].add(patron)
            c["fuerte"] |= fuerte
            c["fuentes"].add(r.get("fuente", ""))
            c["textos"] += 1
            if not c["ejemplo"] or len(r["texto"]) < len(c["ejemplo"]):
                c["ejemplo"] = r["texto"][:200]
    marcas = leer_marcas(a.candidatos)
    filas = []
    for k, c in cand.items():
        n_f = len(c["fuentes"])
        conf = (0.55 if c["fuerte"] else 0.3) + 0.1 * min(c["textos"] - 1, 2) + 0.1 * min(n_f - 1, 1)
        z = zipf(c["forma"])
        if z is not None and z >= 4.5:          # palabra muy común: probablemente no es insulto
            conf -= 0.25
        conf = round(max(0.05, min(conf, 0.95)), 2)
        fila = {"aprobar": "", "termino": c["forma"],
                "categoria": "ofensivo" if c["fuerte"] and conf >= 0.5 else "revisar",
                "confianza": conf, "metodo": "redes:" + "+".join(sorted(c["patrones"])),
                "n_fuentes": n_f, "n_textos": c["textos"], "ya_en_lexico": "no",
                "ejemplo": c["ejemplo"], "nota": ""}
        m = marcas.get(normalizar(c["forma"]))
        if m:                                   # respeta lo que ya revisaste a mano
            fila["aprobar"], fila["nota"] = m["aprobar"], m["nota"]
            fila["categoria"] = m["categoria"] or fila["categoria"]
        filas.append(fila)
    filas.sort(key=lambda f: (-f["confianza"], -f["n_textos"], f["termino"]))
    escribir_csv(a.candidatos, CAMPOS_CAND, filas)
    print(f"{len(filas)} términos candidatos -> {a.candidatos}\n"
          f"  marca 'aprobar' y corre: python diccionarios_web.py fusionar "
          f"--candidatos {a.candidatos} --lexico {a.lexico or 'lexico_mx.csv'}")


if __name__ == "__main__":
    main()
