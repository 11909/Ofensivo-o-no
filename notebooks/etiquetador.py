"""
etiquetador.py
Etiquetador estilo Tinder para comentarios_redes.csv (el que genera `redes_sociales.py extraer`).

Abre una página en tu navegador con un comentario a la vez:
    →  derecha   ofensivo
    ←  izquierda no ofensivo
    ↑  arriba    grosería no ofensiva ("no mames qué golazo")
    ↓  abajo     saltar (no lo etiqueta; vuelve a salir la próxima vez)
    Retroceso o Ctrl+Z   deshacer el último
También puedes usar los botones con el mouse.

Cada etiqueta se guarda AL MOMENTO en el mismo CSV (columnas `clase` y `etiqueta`), así que
puedes cerrar cuando quieras y al volver a abrirlo sigues donde te quedaste. Los valores son
los mismos que entiende `redes_sociales.py extraer`, que conserva tus etiquetas al volver a
correrlo con HTML nuevos.

Uso (PowerShell, desde la carpeta notebooks):
    python etiquetador.py --csv ..\\recoleccion\\comentarios_redes.csv
Se abre http://127.0.0.1:8765 en el navegador. Para terminar: Ctrl+C en la terminal.
No abras el CSV en Excel mientras etiquetas: Excel bloquea el archivo y no se podría guardar.

Opciones:
    --solo-sugerencia candidato_ofensivo   muestra solo esa sugerencia (puedes repetirla)
    --pais Chile                           solo un país (puedes repetirla)
    --azar                                 orden aleatorio en vez del orden del CSV
Solo usa la biblioteca estándar de Python: no hay nada que instalar.
"""
import argparse
import csv
import json
import os
import random
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CLASES = {"ofensivo": "1", "no_ofensivo": "0", "groseria_no_ofensiva": "0"}
ALIAS = {"o": "ofensivo", "1": "ofensivo", "n": "no_ofensivo", "0": "no_ofensivo",
         "g": "groseria_no_ofensiva", "2": "groseria_no_ofensiva"}


def canon(v):
    s = (v or "").strip().lower()
    return ALIAS.get(s, s)


class Datos:
    def __init__(self, ruta):
        self.ruta = ruta
        self.lock = threading.Lock()
        with open(ruta, encoding="utf-8-sig", newline="") as f:
            lector = csv.DictReader(f)
            self.campos = list(lector.fieldnames or [])
            self.filas = list(lector)
        if "texto" not in self.campos or "id" not in self.campos:
            sys.exit(f"{ruta} no tiene columnas id y texto: ¿es el CSV de redes_sociales.py extraer?")
        for c in ("clase", "etiqueta"):
            if c not in self.campos:
                self.campos.append(c)
        for r in self.filas:
            r["clase"] = canon(r.get("clase"))
            if r["clase"] in CLASES:
                r["etiqueta"] = CLASES[r["clase"]]
        self.por_id = {r["id"]: r for r in self.filas}
        self.pendiente_guardar = False

    def conteo(self):
        c = {k: 0 for k in CLASES}
        for r in self.filas:
            if r["clase"] in c:
                c[r["clase"]] += 1
        return c

    def etiquetar(self, tid, clase):
        with self.lock:
            r = self.por_id.get(tid)
            if r is None:
                return False, "id desconocido"
            if clase and clase not in CLASES:
                return False, "clase desconocida"
            r["clase"] = clase
            r["etiqueta"] = CLASES.get(clase, "")
            return self.guardar()

    def guardar(self):
        tmp = self.ruta + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=self.campos, extrasaction="ignore")
                w.writeheader()
                w.writerows(self.filas)
            os.replace(tmp, self.ruta)
            self.pendiente_guardar = False
            return True, ""
        except OSError as e:   # típico en Windows: el CSV está abierto en Excel
            self.pendiente_guardar = True
            return False, (f"No pude guardar ({e.strerror}). ¿Está abierto en Excel? Ciérralo: "
                           f"tus etiquetas siguen en memoria y se guardan con la siguiente.")


def cola(datos, a):
    filas = [r for r in datos.filas if not r["clase"]]
    if a.solo_sugerencia:
        filas = [r for r in filas if r.get("sugerencia") in a.solo_sugerencia]
    if a.pais:
        filas = [r for r in filas if r.get("pais") in a.pais]
    if a.azar:
        random.shuffle(filas)
    return [{"id": r["id"], "texto": r["texto"], "cuenta": r.get("cuenta", ""),
             "pais": r.get("pais", ""), "sugerencia": r.get("sugerencia", ""),
             "terminos": r.get("terminos_lexico", ""), "archivo": r.get("archivo", "")}
            for r in filas]


def manejador(datos, a):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def responder(self, codigo, cuerpo, tipo="application/json; charset=utf-8"):
            b = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.responder(200, PAGINA, "text/html; charset=utf-8")
            elif self.path == "/api/cola":
                self.responder(200, json.dumps({"cola": cola(datos, a), "conteo": datos.conteo(),
                                                "total": len(datos.filas)}, ensure_ascii=False))
            else:
                self.responder(404, "{}")

        def do_POST(self):
            if self.path != "/api/etiquetar":
                return self.responder(404, "{}")
            n = int(self.headers.get("Content-Length") or 0)
            try:
                d = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self.responder(400, json.dumps({"ok": False, "error": "JSON inválido"}))
            ok, err = datos.etiquetar(str(d.get("id", "")), canon(d.get("clase")))
            self.responder(200, json.dumps({"ok": ok, "error": err, "conteo": datos.conteo()},
                                           ensure_ascii=False))
    return H


PAGINA = r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Etiquetador</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--of:#e5484d;--no:#30a46c;--gr:#f5a524;--sk:#8b8d98;--bg:#16171b;--card:#23252b;--tx:#ecedee;--mut:#9ba1a6}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.5 system-ui,Segoe UI,sans-serif;
display:flex;flex-direction:column;align-items:center;min-height:100vh;overflow:hidden}
header{width:min(720px,94vw);padding:14px 0 6px;display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:14px;color:var(--mut)}
header b{color:var(--tx)}.bar{flex:1 1 100%;height:6px;background:#2e3038;border-radius:3px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--no);width:0;transition:width .2s}
.chip{padding:1px 8px;border-radius:10px;font-weight:600;color:#111}
#zona{position:relative;width:min(720px,94vw);height:min(52vh,440px);margin-top:18px}
.card{position:absolute;inset:0;background:var(--card);border-radius:16px;padding:28px 30px;display:flex;flex-direction:column;
box-shadow:0 10px 30px #0006;transition:transform .28s ease,opacity .28s ease;border:2px solid transparent}
.card .meta{font-size:13px;color:var(--mut);display:flex;gap:10px;flex-wrap:wrap}
.card .texto{flex:1;display:flex;align-items:center;justify-content:center;text-align:center;font-size:clamp(18px,2.6vw,26px);
overflow:auto;white-space:pre-wrap;word-break:break-word;padding:10px 0}
.card mark{background:#f5a52455;color:inherit;border-radius:3px;padding:0 2px}
.card .sello{position:absolute;top:22px;right:24px;font-weight:800;font-size:22px;letter-spacing:1px;opacity:0;border:3px solid;border-radius:8px;padding:2px 10px;transform:rotate(8deg)}
.fuera-der{transform:translateX(130%) rotate(18deg);opacity:0}.fuera-izq{transform:translateX(-130%) rotate(-18deg);opacity:0}
.fuera-arr{transform:translateY(-130%);opacity:0}.fuera-aba{transform:translateY(130%);opacity:0}
.botones{display:grid;grid-template-columns:repeat(3,auto);grid-template-rows:auto auto;gap:10px;margin-top:26px;justify-items:center;align-items:center}
button{border:0;border-radius:12px;padding:12px 18px;font:600 15px system-ui;cursor:pointer;color:#111;min-width:190px}
button:active{transform:scale(.97)}
#b-gr{grid-column:2;grid-row:1;background:var(--gr)}#b-no{grid-column:1;grid-row:2;background:var(--no)}
#b-sk{grid-column:2;grid-row:2;background:var(--sk)}#b-of{grid-column:3;grid-row:2;background:var(--of)}
#b-undo{background:#3a3d46;color:var(--tx);min-width:auto;margin-top:14px}
kbd{background:#0003;border-radius:4px;padding:0 6px;font-family:inherit}
#aviso{position:fixed;bottom:16px;left:50%;transform:translateX(-50%);background:#e5484d;color:#fff;padding:10px 16px;border-radius:10px;display:none;max-width:90vw}
#fin{display:none;text-align:center;margin-top:20vh;font-size:20px}
</style></head><body>
<header>
  <span><b id="hechos">0</b> etiquetados de <b id="total">0</b></span>
  <span>en esta sesión: <b id="sesion">0</b> · faltan en la cola: <b id="faltan">0</b></span>
  <span class="chip" style="background:var(--of)">ofensivo <span id="c-of">0</span></span>
  <span class="chip" style="background:var(--no)">no ofensivo <span id="c-no">0</span></span>
  <span class="chip" style="background:var(--gr)">grosería no ofensiva <span id="c-gr">0</span></span>
  <div class="bar"><i id="barra"></i></div>
</header>
<div id="zona"></div>
<div id="fin">🎉 No quedan comentarios por etiquetar en esta cola.</div>
<div class="botones" id="botones">
  <button id="b-gr">↑ Grosería no ofensiva</button>
  <button id="b-no">← No ofensivo</button>
  <button id="b-sk">↓ Saltar</button>
  <button id="b-of">Ofensivo →</button>
</div>
<button id="b-undo"><kbd>Retroceso</kbd> / <kbd>Ctrl+Z</kbd> deshacer</button>
<div id="aviso"></div>
<script>
const COL={ofensivo:'var(--of)',no_ofensivo:'var(--no)',groseria_no_ofensiva:'var(--gr)',saltar:'var(--sk)'};
const NOM={ofensivo:'OFENSIVO',no_ofensivo:'NO OFENSIVO',groseria_no_ofensiva:'GROSERÍA OK',saltar:'SALTAR'};
const SAL={ofensivo:'fuera-der',no_ofensivo:'fuera-izq',groseria_no_ofensiva:'fuera-arr',saltar:'fuera-aba'};
let cola=[],i=0,hist=[],total=0,conteo={},sesion=0,ocupado=false;
const $=id=>document.getElementById(id);
function esc(s){return s.replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function resaltar(texto,terminos){
  const chars=[...texto.normalize('NFC')];
  if(!terminos) return esc(texto);
  const letra=c=>/\p{L}/u.test(c||'');
  const base=chars.map(c=>{const q=c.normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase();return [...q].length===1?q:c;});
  const marca=new Array(chars.length).fill(false);
  for(const t of terminos.split('|').filter(Boolean)){
    const tt=[...t];
    for(let p=0;p+tt.length<=base.length;p++){
      if(letra(base[p-1])) continue;
      let ok=true; for(let k=0;k<tt.length;k++) if(base[p+k]!==tt[k]){ok=false;break;}
      if(!ok) continue;
      let e=p+tt.length,extra=0; while(extra<3&&letra(base[e])){e++;extra++;}
      if(letra(base[e])) continue;
      for(let k=p;k<e;k++) marca[k]=true;
    }
  }
  let h='',dentro=false;
  chars.forEach((c,k)=>{if(marca[k]&&!dentro){h+='<mark>';dentro=true;} if(!marca[k]&&dentro){h+='</mark>';dentro=false;} h+=esc(c);});
  return h+(dentro?'</mark>':'');
}
function tarjeta(c){
  const d=document.createElement('div'); d.className='card';
  d.innerHTML=`<div class="meta"><span>${esc(c.pais||'sin país')}</span><span>${esc(c.cuenta||'')}</span>
  <span>pista: ${esc((c.sugerencia||'').replace('candidato_',''))}</span></div>
  <div class="texto"><p style="margin:0">${resaltar(c.texto,c.terminos)}</p></div><div class="sello"></div>`;
  return d;
}
function pintar(){
  $('zona').innerHTML='';
  const hechos=Object.values(conteo).reduce((a,b)=>a+b,0);
  $('hechos').textContent=hechos.toLocaleString();$('total').textContent=total.toLocaleString();
  $('sesion').textContent=sesion;$('faltan').textContent=(cola.length-i).toLocaleString();
  $('c-of').textContent=conteo.ofensivo||0;$('c-no').textContent=conteo.no_ofensivo||0;$('c-gr').textContent=conteo.groseria_no_ofensiva||0;
  $('barra').style.width=(total?100*hechos/total:0)+'%';
  const fin=i>=cola.length; $('fin').style.display=fin?'block':'none'; $('botones').style.visibility=fin?'hidden':'visible';
  if(!fin) $('zona').appendChild(tarjeta(cola[i]));
}
function aviso(msg){const a=$('aviso');a.textContent=msg;a.style.display=msg?'block':'none';}
async function enviar(id,clase){
  try{
    const r=await fetch('/api/etiquetar',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,clase})});
    const j=await r.json(); conteo=j.conteo||conteo; aviso(j.ok?'':j.error); return true;
  }catch(e){aviso('Se perdió la conexión con etiquetador.py: ¿cerraste la terminal? Vuelve a abrirlo; lo guardado no se pierde.');return false;}
}
async function decidir(clase){
  if(ocupado||i>=cola.length) return; ocupado=true;
  const card=$('zona').firstChild, c=cola[i];
  const s=card.querySelector('.sello'); s.textContent=NOM[clase]; s.style.color=s.style.borderColor=COL[clase]; s.style.opacity=1;
  card.style.borderColor=COL[clase]; card.classList.add(SAL[clase]);
  let ok=true;
  if(clase!=='saltar'){ ok=await enviar(c.id,clase); if(ok) sesion++; }
  if(ok){ hist.push({i,clase}); i++; }
  setTimeout(()=>{ocupado=false;pintar();},ok?200:0);
}
async function deshacer(){
  if(ocupado||!hist.length) return; ocupado=true;
  const h=hist.pop();
  if(h.clase!=='saltar'){ if(await enviar(cola[h.i].id,'')) sesion--; }
  i=h.i; ocupado=false; pintar();
}
document.addEventListener('keydown',e=>{
  const m={ArrowRight:'ofensivo',ArrowLeft:'no_ofensivo',ArrowUp:'groseria_no_ofensiva',ArrowDown:'saltar'};
  if(m[e.key]){e.preventDefault();decidir(m[e.key]);}
  else if(e.key==='Backspace'||((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z')){e.preventDefault();deshacer();}
});
$('b-of').onclick=()=>decidir('ofensivo');$('b-no').onclick=()=>decidir('no_ofensivo');
$('b-gr').onclick=()=>decidir('groseria_no_ofensiva');$('b-sk').onclick=()=>decidir('saltar');$('b-undo').onclick=deshacer;
fetch('/api/cola').then(r=>r.json()).then(j=>{cola=j.cola;conteo=j.conteo;total=j.total;pintar();});
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=os.path.join("..", "recoleccion", "comentarios_redes.csv"),
                    help="CSV de redes_sociales.py extraer")
    ap.add_argument("--puerto", type=int, default=8765)
    ap.add_argument("--solo-sugerencia", action="append",
                    help="candidato_ofensivo, revisar, candidato_groseria_no_ofensiva o candidato_no_ofensivo")
    ap.add_argument("--pais", action="append", help="p. ej. México o Chile")
    ap.add_argument("--azar", action="store_true", help="orden aleatorio")
    ap.add_argument("--no-abrir", action="store_true", help="no abrir el navegador solo")
    a = ap.parse_args()
    if not os.path.exists(a.csv):
        sys.exit(f"No existe {a.csv}. Córrelo primero: python redes_sociales.py extraer ... --salida {a.csv}")

    datos = Datos(a.csv)
    pendientes = len(cola(datos, a))
    url = f"http://127.0.0.1:{a.puerto}"
    srv = ThreadingHTTPServer(("127.0.0.1", a.puerto), manejador(datos, a))
    print(f"[etiquetador] {len(datos.filas)} comentarios, {pendientes} por etiquetar en esta cola. "
          f"Ya etiquetados: {datos.conteo()}")
    print(f"[etiquetador] abre {url}  (Ctrl+C para terminar)")
    if not a.no_abrir:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if datos.pendiente_guardar:
            ok, err = datos.guardar()
            print("[etiquetador] guardado al salir" if ok else f"[etiquetador] OJO: {err}")
        print(f"[etiquetador] listo. Etiquetados: {datos.conteo()}")


if __name__ == "__main__":
    main()
