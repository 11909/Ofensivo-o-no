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
cuántas publicaciones (<code>máx.</code>) y pulsa <b>Recorrer</b>: abre cada publicación, baja por las
respuestas, descarga un archivo por publicación y regresa, con pausas al azar. Deja la pestaña visible
(si se oculta, se pausa y te avisa). Chrome preguntará si permites descargar varios archivos y
mostrar notificaciones: elige Permitir en ambos. Al terminar suena un aviso, sale una notificación y la
pestaña se marca con ✅ (⚠️ si se interrumpió o quedó en pausa).
<b>Detener</b> lo para; al volver a pulsarlo continúa donde se quedó. ⚠️ Es navegación automatizada:
va contra los términos de X y puede costarte la cuenta; usa una cuenta secundaria y corridas cortas.</p>
<p><b>4. Recorrer búsquedas (solo X).</b> Abre una búsqueda (p. ej.
<code>x.com/search?q=pinche%20lang%3Aes&amp;f=live</code>) y pulsa <b>Recorrer</b>. En <b>Búsquedas</b>
del panel eliges el modo:</p>
<ul>
 <li><b>Sin marcar «con respuestas»</b>: baja por los resultados hasta juntar <code>máx.</code> textos
     (150 por defecto en modo seguro, 300 sin él) y descarga un solo archivo.</li>
 <li><b>Con «con respuestas»</b>: abre uno por uno hasta <code>máx.</code> resultados, baja por sus
     respuestas y descarga un archivo por resultado (como en el perfil).</li>
</ul>
<p>Todos los archivos salen como <code>x_busqueda_&lt;consulta&gt;_&lt;fecha&gt;.html</code>, igual que
<code>patron_archivo</code> en <code>fuentes_objetivo.csv</code>. Para recorrer varias seguidas, pega en
la caja de <b>Búsquedas</b> una consulta (o su URL de x.com/search) por línea y pulsa <b>Recorrer</b>
desde cualquier página de X que no sea un perfil: pasa sola de una a otra. Las búsquedas
terminadas se recuerdan y se saltan; <b>Olvidar hechas</b> las vuelve a habilitar.</p>
<p><b>Modo seguro</b> (marcado por defecto, en <b>Búsquedas</b>): las búsquedas en cadena son lo que
más rápido hace que X limite o suspenda la cuenta. Con él, el acumulador espera de 2 a 5 min entre
búsquedas, baja más lento y con pausas de lectura, junta como máximo 200 textos (o abre 10
resultados) por búsqueda, hace 8 pasos por sesión y luego exige 25 min de descanso. Al primer aviso
de X ("Algo salió mal", límite, Reintentar, bloqueo) se detiene, descarga lo juntado y pide 2 h de
descanso. Corre un solo recorrido a la vez, con la pestaña visible. Sin el modo seguro hay 5 a 10 s
entre búsquedas y no hay topes. Nada de esto garantiza que X no actúe contra la cuenta.</p>
<p><b>Intercalar perfiles</b> (en <b>Búsquedas</b>): marca la casilla y pega perfiles en la segunda caja
(<code>@cuenta</code> o <code>https://x.com/cuenta</code>, uno por línea; sirve el contenido de
<code>perfiles_x_pendientes.txt</code>). El recorrido alterna búsqueda → perfil → búsqueda → perfil…;
en cada perfil abre 5 publicaciones (10 sin modo seguro) con sus respuestas. Los perfiles cuentan como
pasos dentro del tope de 8 por sesión y se recuerdan como hechos (<b>Olvidar hechas</b> los reinicia).</p>
<p><b>Seguir solo</b> (en <b>Búsquedas</b>, con modo seguro): al terminar una sesión espera el descanso
(25 min, más 1 a 5 min al azar) y lanza sola la siguiente, hasta acabar las listas. Se detiene al primer
aviso de X. Pulsar <b>Recorrer</b> durante la espera cancela la siguiente sesión. Deja la pestaña
visible y el equipo sin suspender.</p>
<p><b>5. Reddit.</b> En la portada de un subreddit (mejor <code>old.reddit.com/r/chile</code>) pulsa
<b>Recorrer subreddit</b>: abre cada publicación en un recuadro encima de la página, baja sola por los
comentarios, despliega «load more comments» / «más respuestas», descarga un archivo por publicación y
pasa a la siguiente. Si Reddit no deja abrirla en el recuadro, la lee sin scroll (en el Reddit nuevo
salen menos comentarios). Dentro de un hilo abierto el botón dice <b>Recorrer hilo</b> y hace lo mismo
solo con ese hilo. Con <b>modo seguro</b> (marcado por defecto): scroll lento, 10 a 23 s entre
publicaciones, máximo 15 por sesión y luego 30 min de descanso; se detiene al primer aviso de límite
(«whoa there», 429) y pide 1 h. Deja la pestaña visible.</p>
<p>Otro clic en el marcador oculta o muestra el panel. Si recargas la página (F5) se pierde
lo no descargado.</p>
<p>Fuera de los recorridos, el acumulador no hace scroll, peticiones ni navega: solo copia
texto y fecha de lo que ya está en tu pantalla, sin nombres de usuario.</p>
</body></html>
"""
    (AQUI / "instalar_acumulador.html").write_text(pagina, encoding="utf-8")
    print(f"bookmarklet de {len(url):,} caracteres -> instalar_acumulador.html, bookmarklet.txt")


if __name__ == "__main__":
    construir()
