"""
construir_bookmarklet.py
Convierte acumulador.js en un bookmarklet y genera instalar_acumulador.html, una página
local con el botón para arrastrar a la barra de marcadores.

    python construir_bookmarklet.py          # -> instalar_acumulador.html y bookmarklet.txt
"""
import html
import re
import urllib.parse
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def construir():
    js = (AQUI / "acumulador.js").read_text(encoding="utf-8")
    js = re.sub(r"^/\*.*?\*/\s*", "", js, flags=re.S)           # quita el encabezado
    js = "\n".join(l.strip() for l in js.splitlines() if l.strip())
    url = "javascript:" + urllib.parse.quote(js, safe="")
    (AQUI / "bookmarklet.txt").write_text(url + "\n", encoding="utf-8")

    pagina = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Instalar acumulador</title>
<style>
 body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 720px; margin: 40px auto; padding: 0 16px; }}
 a.bm {{ display: inline-block; padding: 10px 16px; background: #1d9bf0; color: #fff;
        border-radius: 8px; text-decoration: none; font-weight: 600; }}
 code {{ background: #f2f2f2; padding: 1px 4px; border-radius: 4px; }}
 li {{ margin-bottom: 6px; }}
</style></head><body>
<h1>Acumulador de comentarios</h1>
<p><b>1.</b> Muestra la barra de marcadores (Ctrl+Shift+B) y <b>arrastra este botón</b> a ella:</p>
<p><a class="bm" href="{html.escape(url, quote=True)}">Acumulador</a></p>
<p>Si tu navegador no deja arrastrarlo: crea un marcador cualquiera, edítalo y pega en la
URL el contenido de <code>bookmarklet.txt</code>.</p>
<p><b>2.</b> Para usarlo:</p>
<ol>
 <li>Abre en X, Reddit o Facebook la búsqueda, hilo o publicación.</li>
 <li>Da clic en el marcador <b>Acumulador</b>: aparece un panel abajo a la derecha.</li>
 <li><b>Haz scroll tú</b> y despliega respuestas / "Ver más". El contador sube con cada texto nuevo.</li>
 <li>Clic en <b>Descargar</b>: baja un solo <code>.html</code> con todo. Guárdalo en
     <code>datos/recoleccion/html_redes/</code>. El acumulador se vacía solo: pasa a la siguiente
     publicación y repite (lo ya descargado no se repite). <b>Vaciar</b> descarta lo acumulado
     sin preguntar.</li>
 <li>Desde <code>datos/recoleccion/</code> corre <code>python redes_sociales.py extraer --lexico lexico_mx.csv</code>.</li>
</ol>
<p><b>3. Recorrer perfil (solo X).</b> En el perfil de una cuenta (p. ej. x.com/AccionNacional) elige
cuántas publicaciones (<code>máx.</code>) y pulsa <b>Recorrer perfil</b>: abre cada publicación, baja por las
respuestas, descarga un archivo por publicación y regresa, con pausas al azar. Deja la pestaña visible
(si se oculta, se pausa y te avisa). Chrome preguntará si permites descargar varios archivos y
mostrar notificaciones: elige Permitir en ambos. Al terminar suena un aviso, sale una notificación y la
pestaña se marca con ✅ (⚠️ si se interrumpió o quedó en pausa).
<b>Detener</b> lo para; al volver a pulsarlo continúa donde se quedó. ⚠️ Es navegación automatizada:
va contra los términos de X y puede costarte la cuenta; usa una cuenta secundaria y corridas cortas.</p>
<p>Otro clic en el marcador oculta o muestra el panel. Si recargas la página (F5) se pierde
lo no descargado.</p>
<p>Fuera de "Recorrer perfil", el acumulador no hace scroll, peticiones ni navega: solo copia
texto y fecha de lo que ya está en tu pantalla, sin nombres de usuario.</p>
</body></html>
"""
    (AQUI / "instalar_acumulador.html").write_text(pagina, encoding="utf-8")
    print(f"bookmarklet de {len(url):,} caracteres -> instalar_acumulador.html, bookmarklet.txt")


if __name__ == "__main__":
    construir()
