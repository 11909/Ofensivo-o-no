/*
 * acumulador.js — bookmarklet para juntar en UN solo HTML los tweets / comentarios que van
 * apareciendo mientras TÚ haces scroll en X, Reddit o Facebook.
 *
 * - Normalmente no navega, no hace scroll ni peticiones: solo copia lo que ya está en tu
 *   pantalla. La excepción son los recorridos ("Recorrer" en un perfil o una búsqueda de X,
 *   "Recorrer subreddit" en Reddit), que sí navegan y hacen scroll solos.
 * - Guarda una versión mínima de cada texto (fecha + texto); no guarda nombres de usuario.
 * - El archivo descargado lo lee igual `redes_sociales.py extraer` (ponlo en html_redes/).
 *
 * Instalación: abre instalar_acumulador.html y arrastra el botón a tu barra de marcadores.
 * Si cambias este archivo, regenera el instalador: python construir_bookmarklet.py
 */
(function () {
  "use strict";
  if (window.__acumulador) {           // segundo clic: mostrar / ocultar el panel
    window.__acumulador.alternar();
    return;
  }

  var host = location.hostname.replace(/^www\./, "");
  var RED = /(^|\.)(x|twitter)\.com$/.test(host) ? "X"
    : /(^|\.)reddit\.com$/.test(host) ? "Reddit"
    : /(^|\.)facebook\.com$/.test(host) ? "Facebook" : null;
  if (!RED) {
    alert("Acumulador: esta página no es de X, Reddit ni Facebook.");
    return;
  }

  var vistos = new Set();     // todo lo ya visto, aunque ya se haya descargado o vaciado
  var bloques = [];
  var conteoPorPagina = {};    // cuántos bloques salieron de cada página (para el nombre)
  var metaPorPagina = {};      // cuenta y título de cada página visitada

  /* X, Reddit y Facebook cambian de publicación sin recargar: la "página" es la URL actual. */
  var paginaForzada = null;    // el recorrido de Reddit lee publicaciones sin abrirlas
  function pagina() {
    return paginaForzada || location.origin + location.pathname + location.search;
  }

  /* En Facebook la publicación se abre en un diálogo encima del feed: si hay uno con
     comentarios o con el texto de la publicación, se lee solo ese. */
  function raizFacebook() {
    var dialogos = document.querySelectorAll('[role="dialog"]');
    for (var i = dialogos.length - 1; i >= 0; i--) {
      if (dialogos[i].querySelector('[role="article"], div[data-ad-preview="message"], ' +
          'div[data-ad-comet-preview="message"]')) return dialogos[i];
    }
    return document;
  }

  // ------------------------------------------------------------------ utilidades
  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;")
      .replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  /* Copia de un nodo de texto, con los emojis <img alt="😂"> convertidos en texto,
     sin imágenes, botones ni enlaces a perfiles. */
  function copiaLimpia(nodo) {
    var c = nodo.cloneNode(true);
    c.querySelectorAll("img").forEach(function (img) {
      var alt = img.getAttribute("alt");
      if (alt) img.replaceWith(document.createTextNode(alt));
      else img.remove();
    });
    c.querySelectorAll('svg, button, [role="button"], script, style').forEach(function (e) {
      e.remove();
    });
    c.querySelectorAll("a").forEach(function (a) {
      var href = a.getAttribute("href") || "";
      if (/\/user\/|\/profile\.php|\/people\//.test(href)) a.remove();
      else a.removeAttribute("href");
    });
    [c].concat(Array.from(c.querySelectorAll("*"))).forEach(function (e) {   // quita clases/estilos
      ["class", "style", "id", "tabindex", "data-ad-rendering-role"].forEach(function (at) {
        e.removeAttribute(at);
      });
    });
    return c.outerHTML;
  }

  function tiempo(raiz) {
    var t = raiz && raiz.querySelector("time[datetime]");
    return t ? '<time datetime="' + esc(t.getAttribute("datetime")) + '"></time>' : "";
  }

  function agregar(html) {
    if (!html || vistos.has(html)) return;
    vistos.add(html);
    bloques.push(html);
    var k = pagina();
    conteoPorPagina[k] = (conteoPorPagina[k] || 0) + 1;
  }

  // ------------------------------------------------------------------ lectores
  var LECTORES = {
    X: function () {
      document.querySelectorAll('article[data-testid="tweet"]').forEach(function (art) {
        var textos = art.querySelectorAll('div[data-testid="tweetText"]');
        if (!textos.length) return;
        var partes = [];
        textos.forEach(function (t) { partes.push(copiaLimpia(t)); });
        agregar('<article data-testid="tweet">' + tiempo(art) + partes.join("") + "</article>");
      });
    },

    Reddit: function (raiz) {   // raiz: la página actual o una publicación descargada
      raiz = raiz || document;
      // Reddit nuevo
      raiz.querySelectorAll("shreddit-post").forEach(function (p) {
        var cuerpo = p.querySelector('div[slot="text-body"]');
        agregar('<shreddit-post post-title="' + esc(p.getAttribute("post-title") || "") +
          '" created-timestamp="' + esc(p.getAttribute("created-timestamp") || "") + '">' +
          (cuerpo ? copiaLimpia(cuerpo) : "") + "</shreddit-post>");
      });
      raiz.querySelectorAll("shreddit-comment").forEach(function (c) {
        var cuerpo = null;
        c.querySelectorAll('div[slot="comment"]').forEach(function (d) {
          if (!cuerpo && d.closest("shreddit-comment") === c) cuerpo = d;
        });
        if (!cuerpo) return;
        var t = null;   // la fecha propia del comentario, no la de una respuesta
        c.querySelectorAll("time[datetime]").forEach(function (x) {
          if (!t && x.closest("shreddit-comment") === c) t = x;
        });
        agregar("<shreddit-comment>" +
          (t ? '<time datetime="' + esc(t.getAttribute("datetime")) + '"></time>' : "") +
          copiaLimpia(cuerpo) + "</shreddit-comment>");
      });
      // old.reddit.com
      raiz.querySelectorAll("div.thing.link").forEach(function (l) {
        var titulo = l.querySelector("a.title");
        var md = l.querySelector("div.expando div.md");
        agregar('<div class="thing link"><a class="title">' +
          esc(titulo ? titulo.textContent : "") + "</a>" + tiempo(l) +
          (md ? '<div class="expando">' + copiaLimpia(md) + "</div>" : "") + "</div>");
      });
      raiz.querySelectorAll("div.thing.comment").forEach(function (c) {
        var entry = null;
        for (var i = 0; i < c.children.length; i++) {
          if (c.children[i].classList.contains("entry")) { entry = c.children[i]; break; }
        }
        var md = entry && entry.querySelector("div.usertext-body div.md");
        if (!md) return;
        var md2 = copiaLimpia(md).replace(/^<div/, '<div class="md"');
        agregar('<div class="thing comment"><div class="entry">' + tiempo(entry) +
          '<div class="usertext-body">' + md2 + "</div></div></div>");
      });
    },

    Facebook: function () {
      var raiz = raizFacebook();
      raiz.querySelectorAll(
        'div[data-ad-preview="message"], div[data-ad-comet-preview="message"]'
      ).forEach(function (m) {
        agregar('<div data-ad-preview="message">' + copiaLimpia(m).replace(
          /^<div[^>]*>/, "<div>") + "</div>");
      });
      var reComentario = /coment|comment|respuesta|reply/i;
      raiz.querySelectorAll('[role="article"]').forEach(function (art) {
        if (!reComentario.test(art.getAttribute("aria-label") || "")) return;
        var partes = [];
        art.querySelectorAll('div[dir="auto"]').forEach(function (d) {
          if (d.closest('[role="article"]') !== art || d.closest("a")) return;
          if (d.parentElement && d.parentElement.closest('div[dir="auto"]')) return;
          partes.push(copiaLimpia(d).replace(/^<div[^>]*>/, '<div dir="auto">'));
        });
        // aria-label trae el nombre del autor ("Comentario de Fulano"): no se guarda
        if (partes.length) {
          agregar('<div role="article" aria-label="Comentario">' + tiempo(art) +
            partes.join("") + "</div>");
        }
      });
    },
  };

  // ------------------------------------------------------------------ nombre del archivo
  /* Cuenta y título de la publicación, solo para nombrar el archivo descargado (el
     contenido sigue sin nombres de usuario). Se capturan en cuanto aparecen, porque X
     borra el tweet principal de la página al bajar. */
  var RUTAS_FB = /^(permalink\.php|story\.php|photo\.php|photo|watch|groups|reel|share|search|profile\.php|events|pages|marketplace|hashtag)$/i;

  function textoDe(el) {
    if (!el) return "";
    var c = el.cloneNode(true);
    c.querySelectorAll("img[alt]").forEach(function (i) { i.replaceWith(i.alt); });
    return c.textContent.replace(/\s+/g, " ").trim();
  }

  var METADATOS = {
    X: function () {
      // Durante un recorrido de búsqueda todo se nombra con la consulta: x_busqueda_<consulta>_…
      if (busquedaActual) return { cuenta: "busqueda", titulo: busquedaActual };
      var partes = location.pathname.split("/").filter(Boolean);
      var q = new URLSearchParams(location.search).get("q");
      if (partes[0] === "search" && q) return { cuenta: "busqueda", titulo: q };
      var reservadas = /^(home|explore|notifications|messages|i|search|settings|compose)$/i;
      var cuenta = partes[0] && !reservadas.test(partes[0]) ? "@" + partes[0] : "";
      var titulo = "";
      if (partes[1] === "status" && partes[2]) {   // el tweet principal del hilo
        document.querySelectorAll('article[data-testid="tweet"]').forEach(function (art) {
          if (!titulo && art.querySelector('a[href*="/status/' + partes[2] + '"]')) {
            titulo = textoDe(art.querySelector('div[data-testid="tweetText"]'));
          }
        });
        // Respaldo: X titula la pestaña 'Fulano en X: "texto del tweet" / X'
        var m = document.title.match(/(?:\son|\sen)\s+X:\s*["“](.+)["”]\s*\/\s*X\s*$/);
        if (!titulo && m) titulo = m[1];
      }
      return { cuenta: cuenta, titulo: titulo };
    },
    Reddit: function (doc, ruta) {
      doc = doc || document;
      ruta = ruta || location.pathname;
      var p = doc.querySelector("shreddit-post");
      if (p) {
        var sub = p.getAttribute("subreddit-prefixed-name") || "";
        var autor = p.getAttribute("author");
        return { cuenta: [sub, autor ? "u-" + autor : ""].filter(Boolean).join("-"),
                 titulo: p.getAttribute("post-title") || "" };
      }
      var l = doc.querySelector("div.thing.link");
      var sub2 = (ruta.match(/^\/r\/([^/]+)/) || [])[1];
      if (l) {
        var a = l.getAttribute("data-author");
        var sr = l.getAttribute("data-subreddit") || sub2;
        return { cuenta: [sr ? "r-" + sr : "",
                          a ? "u-" + a : ""].filter(Boolean).join("-"),
                 titulo: textoDe(l.querySelector("a.title")) };
      }
      return { cuenta: sub2 ? "r-" + sub2 : "", titulo: "" };
    },
    Facebook: function () {
      var raiz = raizFacebook();
      var seg = location.pathname.split("/").filter(Boolean)[0] || "";
      var cuenta = seg && !RUTAS_FB.test(seg) ? seg : "";
      if (!cuenta && raiz !== document) {   // encabezado del diálogo: "Publicación de Noticiero"
        var h = textoDe(raiz.querySelector('h2, [role="heading"]'));
        var mh = h.match(/^(?:Publicación de|Post de)\s+(.+)$/i) || h.match(/^(.+?)['’]s post$/i);
        if (mh) cuenta = mh[1];
      }
      if (!cuenta) {   // "(3) Noticiero - Aumenta el precio… | Facebook" -> "Noticiero"
        var t = document.title.replace(/^\(\d+\+?\)\s*/, "").replace(/\s*\|\s*Facebook\s*$/i, "");
        if (t.indexOf(" - ") > 0) cuenta = t.split(" - ")[0];
      }
      var msg = raiz.querySelector(
        'div[data-ad-preview="message"], div[data-ad-comet-preview="message"]');
      return { cuenta: cuenta, titulo: textoDe(msg) };
    },
  };

  /* Se guarda por página: al pasar a otra publicación sin recargar, la anterior conserva
     su nombre y la nueva empieza de cero. */
  function capturarMetadatos() {
    var k = pagina();
    var meta = metaPorPagina[k] || (metaPorPagina[k] = { cuenta: "", titulo: "" });
    var m = METADATOS[RED]();
    if (!meta.cuenta && m.cuenta) meta.cuenta = m.cuenta;
    if (!meta.titulo && m.titulo) meta.titulo = m.titulo;
  }

  /* El archivo se nombra con la página de donde salió la mayoría de los textos. */
  function metaDelArchivo() {
    var mejor = null;
    Object.keys(conteoPorPagina).forEach(function (k) {
      if (!mejor || conteoPorPagina[k] > conteoPorPagina[mejor]) mejor = k;
    });
    return (mejor && metaPorPagina[mejor]) || metaPorPagina[pagina()] || { cuenta: "", titulo: "" };
  }

  function paraArchivo(s, max) {   // letras y números; lo demás -> "_"
    s = String(s || "").replace(/[^\p{L}\p{N}@]+/gu, "_").replace(/^_+|_+$/g, "");
    return s.length > max ? s.slice(0, max).replace(/_+$/, "") : s;
  }

  // ------------------------------------------------------------------ panel
  var panel = document.createElement("div");
  panel.style.cssText =
    "position:fixed;z-index:2147483647;right:16px;bottom:16px;background:#111;color:#fff;" +
    "font:13px/1.4 system-ui,sans-serif;padding:10px 12px;border-radius:10px;" +
    "box-shadow:0 4px 16px rgba(0,0,0,.4);min-width:190px";
  var titulo = document.createElement("div");
  titulo.style.cssText = "font-weight:600;margin-bottom:4px";
  titulo.textContent = "Acumulador · " + RED;
  var contador = document.createElement("div");
  contador.style.marginBottom = "8px";
  var estado = document.createElement("div");
  estado.style.cssText = "font-size:11px;margin-bottom:6px;color:#7ee787;word-break:break-all";
  var temporizador = null;
  function avisar(texto) {   // mensaje breve en el panel, sin ventanas de diálogo
    estado.textContent = texto;
    clearTimeout(temporizador);
    temporizador = setTimeout(function () { estado.textContent = ""; }, 6000);
  }
  var ayuda = document.createElement("div");
  ayuda.style.cssText = "opacity:.7;font-size:11px;margin-bottom:8px";
  ayuda.textContent = "Haz scroll y despliega respuestas; se guarda lo que aparece.";

  function boton(texto, fn) {
    var b = document.createElement("button");
    b.textContent = texto;
    b.style.cssText = "margin-right:6px;padding:4px 8px;border:0;border-radius:6px;" +
      "cursor:pointer;background:#1d9bf0;color:#fff;font:inherit";
    b.addEventListener("click", fn);
    return b;
  }

  function actualizar() {   // solo si cambia: si no, el observador se dispara a sí mismo
    var t = bloques.length + " textos acumulados";
    if (contador.textContent !== t) contador.textContent = t;
  }

  function escanear() {
    if (!(recorrido && recorrido.enPerfil)) {   // en el perfil, el recorrido no acumula
      try { LECTORES[RED](); } catch (e) { console.warn("Acumulador:", e); }
    }
    try { capturarMetadatos(); } catch (e) { console.warn("Acumulador:", e); }
    actualizar();
  }

  function descargar() {
    escanear();
    if (!bloques.length) { avisar("Todavía no hay textos nuevos."); return ""; }
    var meta = metaDelArchivo();
    var html = '<!DOCTYPE html>\n<html><head><meta charset="utf-8">' +
      '<meta property="og:site_name" content="' + RED + '">' +
      "<title>" + esc([RED, meta.cuenta, meta.titulo].filter(Boolean).join(" · ")) +
      "</title></head><body>\n" +
      bloques.join("\n") + "\n</body></html>\n";
    var d = new Date(), p = function (n) { return String(n).padStart(2, "0"); };
    // red_cuenta_titulo_fecha.html  (cuenta o título se omiten si no se encontraron)
    var nombre = [RED.toLowerCase(), paraArchivo(meta.cuenta, 40), paraArchivo(meta.titulo, 60),
      d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + "-" + p(d.getHours()) +
      p(d.getMinutes()) + p(d.getSeconds())].filter(Boolean).join("_") + ".html";
    var url = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
    var a = document.createElement("a");
    a.href = url;
    a.download = nombre;
    // Sin insertarlo en la página: así ningún manejador de clics del sitio lo intercepta
    a.addEventListener("click", function (e) { e.stopPropagation(); });
    a.click();
    setTimeout(function () { URL.revokeObjectURL(url); }, 5000);
    var n = bloques.length;
    vaciar(true);   // listo para la siguiente publicación
    avisar("Descargado " + nombre + " (" + n + " textos). Acumulador vacío.");
    return nombre;
  }

  /* Vacía sin preguntar. Lo ya visto no vuelve a entrar: lo que sigue en pantalla no se
     repite en el siguiente archivo. */
  function vaciar(silencioso) {
    var n = bloques.length;
    bloques.length = 0;
    conteoPorPagina = {};   // la cuenta y el título de cada página se conservan
    actualizar();
    if (silencioso !== true) avisar("Vaciado (" + n + " textos).");
  }

  function cerrar() {
    if (bloques.length && !confirm("Se perderán " + bloques.length +
        " textos sin descargar. ¿Cerrar?")) return;
    if (recorrido) recorrido.detener = true;
    clearInterval(intervalo);
    observador.disconnect();
    panel.remove();
    delete window.__acumulador;
  }


  // ================================================================== RECORRER PERFIL (X)
  /* Abre una por una las publicaciones del perfil, baja por sus respuestas hasta el final
     (desplegando "Mostrar respuestas"), descarga un HTML por publicación y regresa al perfil.
     Va con pausas al azar y un límite por corrida. Corre con TU sesión: X puede limitar o
     suspender cuentas que navegan de forma automatizada. La pestaña debe quedar visible
     (si se oculta, X deja de cargar respuestas y el recorrido se pausa solo). */
  var recorrido = null;
  var busquedaActual = null;   // consulta que se está recorriendo (para el nombre del archivo)

  function dormir(ms) {
    return new Promise(function (ok) { setTimeout(ok, ms); });
  }
  function azar(min, max) { return min + Math.random() * (max - min); }

  // ---- avisos: sonido, notificación del sistema y título de la pestaña
  var audio = null;
  function prepararAvisos() {          // se llama desde el clic: así el navegador lo permite
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      if (audio.state === "suspended") audio.resume();
    } catch (e) { audio = null; }
    try {
      if (window.Notification && Notification.permission === "default") {
        Notification.requestPermission();
      }
    } catch (e) { /* sin notificaciones: queda el sonido */ }
  }

  function sonar(tipo) {               // fin: tres notas subiendo; problema: dos notas graves
    if (!audio) return;
    var notas = tipo === "fin" ? [660, 880, 1320] : [440, 330];
    var t = audio.currentTime + 0.05;
    for (var r = 0; r < (tipo === "fin" ? 2 : 3); r++) {
      notas.forEach(function (f) {
        var osc = audio.createOscillator(), vol = audio.createGain();
        osc.type = "sine";
        osc.frequency.value = f;
        vol.gain.setValueAtTime(0.0001, t);
        vol.gain.exponentialRampToValueAtTime(0.35, t + 0.02);
        vol.gain.exponentialRampToValueAtTime(0.0001, t + 0.28);
        osc.connect(vol).connect(audio.destination);
        osc.start(t);
        osc.stop(t + 0.3);
        t += 0.32;
      });
      t += 0.5;
    }
  }

  var RE_MARCA = /^(✅|⚠️) /;
  function marcarPestana(prefijo) {   // se ve en la pestaña aunque estés en otra ventana
    document.title = prefijo + " " + document.title.replace(RE_MARCA, "");
  }
  function limpiarPestana() {
    if (RE_MARCA.test(document.title)) document.title = document.title.replace(RE_MARCA, "");
  }
  window.addEventListener("focus", limpiarPestana);

  function notificar(tipo, titulo, cuerpo) {   // tipo: "fin" | "problema"
    sonar(tipo);
    marcarPestana(tipo === "fin" ? "✅" : "⚠️");
    try {
      if (window.Notification && Notification.permission === "granted") {
        var n = new Notification(titulo, { body: cuerpo, requireInteraction: true,
                                           tag: "acumulador-" + tipo });
        n.onclick = function () { window.focus(); n.close(); };
      }
    } catch (e) { /* el sonido y el título ya avisaron */ }
  }

  var VELOCIDAD = window.__acumuladorPrueba ? 0.02 : 1;   // solo para pruebas automáticas
  async function pausa(ms) {           // pausa que respeta "Detener" y la pestaña oculta
    var fin = Date.now() + ms * VELOCIDAD;
    // En X hay que tener la pestaña visible. En old.reddit no: las publicaciones se leen
    // por petición y siguen aunque la pestaña quede oculta (el navegador solo la hace más lenta).
    var exigeVisible = RED === "X" || (RED === "Reddit" && !esOld);
    while (Date.now() < fin || (document.hidden && exigeVisible)) {
      if (recorrido.detener) throw new Error("detenido");
      if (document.hidden && exigeVisible) {
        estadoRecorrido("En pausa: deja visible la pestaña de " + RED + ".");
        if (!recorrido.avisoOculta) {
          recorrido.avisoOculta = true;
          notificar("problema", "Acumulador en pausa",
            "La pestaña de " + RED + " quedó oculta y deja de cargar contenido. Déjala visible " +
            "(p. ej. en media pantalla) y el recorrido sigue solo.");
        }
      } else {
        recorrido.avisoOculta = false;
      }
      await dormir(500);
    }
  }

  async function esperarQue(cond, ms) {
    var fin = Date.now() + ms;
    while (Date.now() < fin) {
      if (recorrido.detener) throw new Error("detenido");
      try { if (cond()) return true; } catch (e) { /* sigue esperando */ }
      await dormir(400);
    }
    return false;
  }

  function claveVisitados(cuenta) { return "acumulador_visitados_" + cuenta.toLowerCase(); }
  function leerVisitados(cuenta) {
    try { return new Set(JSON.parse(localStorage.getItem(claveVisitados(cuenta)) || "[]")); }
    catch (e) { return new Set(); }
  }
  function guardarVisitado(cuenta, id) {
    recorrido.visitados.add(id);
    try {
      localStorage.setItem(claveVisitados(cuenta), JSON.stringify(Array.from(recorrido.visitados)));
    } catch (e) { /* sin almacenamiento: solo se pierde poder reanudar */ }
  }

  /* Enlace (el de la hora) de la siguiente publicación propia del perfil sin visitar.
     Se saltan los reposts de otras cuentas. Sin cuenta (búsqueda): cualquier publicación. */
  function siguientePublicacion(cuenta) {
    var re = new RegExp("^/" + (cuenta || "[^/]+") + "/status/(\\d+)$", "i");
    var arts = document.querySelectorAll('article[data-testid="tweet"]');
    for (var i = 0; i < arts.length; i++) {
      var t = arts[i].querySelector("a[href*='/status/'] time");
      var a = t && t.closest("a");
      var m = a && (a.getAttribute("href") || "").match(re);
      if (m && !recorrido.visitados.has(m[1])) return { enlace: a, id: m[1] };
    }
    return null;
  }

  var RE_MAS_RESPUESTAS = /(mostrar|ver|show).{0,40}(respuesta|repl|spam)|(más|more) (respuestas|replies)/i;
  function desplegarRespuestas() {     // "Mostrar respuestas", "Mostrar más respuestas", spam…
    var n = 0;
    document.querySelectorAll('main [role="button"], main button').forEach(function (b) {
      var t = (b.textContent || "").trim();
      if (t.length < 90 && RE_MAS_RESPUESTAS.test(t) && !b.__acumuladorClic) {
        b.__acumuladorClic = true;
        b.click();
        n++;
      }
    });
    return n;
  }

  function hayError() {               // "Algo salió mal. Intenta recargar." / límite de uso
    var t = (document.querySelector("main") || document.body).innerText || "";
    return /algo salió mal|something went wrong|rate limit|límite de/i.test(t) &&
      !document.querySelector('article[data-testid="tweet"]');
  }

  async function bajarHastaElFinal() {
    // Termina tras 4 scrolls sin textos nuevos estando hasta abajo Y al menos 10 s sin
    // novedad: con pausas más cortas, X puede tardar más que un scroll en cargar respuestas.
    var sinNovedad = 0, pasos = 0, antes = vistos.size, ultimaNovedad = Date.now();
    while ((sinNovedad < 4 || Date.now() - ultimaNovedad < 10000 * VELOCIDAD) &&
           pasos < recorrido.maxPasos) {
      window.scrollBy(0, window.innerHeight * azar(0.6, 0.9));
      pasos++;
      await pausa(azar(500, 2500));
      var clics = desplegarRespuestas();
      if (clics) await pausa(azar(1000, 3000));
      escanear();
      var abajo = window.innerHeight + window.scrollY >= document.body.scrollHeight - 80;
      if (vistos.size === antes && abajo) sinNovedad++;   // un clic sin textos nuevos no cuenta
      else { sinNovedad = 0; ultimaNovedad = Date.now(); }
      antes = vistos.size;
      estadoRecorrido("Publicación " + (recorrido.hechas + 1) + "/" + recorrido.max +
        ": " + bloques.length + " textos");
    }
  }

  async function recorrerPerfil() {
    var cuenta = location.pathname.split("/").filter(Boolean)[0];
    var perfil = "/" + cuenta;
    recorrido.visitados = leerVisitados(cuenta);
    recorrido.hechas = 0;
    var errores = 0;
    // Lo leído del timeline del perfil antes de empezar se descarta (y se olvida, para que
    // cada tweet entre después en el archivo de su publicación); lo de otras páginas se descarga.
    var soloPerfil = Object.keys(conteoPorPagina).every(function (k) { return k === pagina(); });
    if (bloques.length && soloPerfil) {
      bloques.forEach(function (h) { vistos.delete(h); });
      vaciar(true);
    } else if (bloques.length) {
      descargar();
    }
    while (recorrido.hechas < recorrido.max) {
      recorrido.enPerfil = true;
      // 1. Buscar en el perfil la siguiente publicación sin visitar
      // Si X regresa al inicio del timeline, hay que bajar más allá de las ya hechas: se
      // sigue mientras aparezcan publicaciones nuevas y se para tras 8 scrolls sin novedad.
      // (además, al menos 15 s sin publicaciones nuevas, para no rendirse antes de que X cargue)
      var sig = null, sinNuevas = 0, conocidas = new Set(), ultimaNueva = Date.now();
      while (!(sig = siguientePublicacion(cuenta)) &&
             (sinNuevas < 8 || Date.now() - ultimaNueva < 15000 * VELOCIDAD)) {
        var antes = conocidas.size;
        document.querySelectorAll("article[data-testid='tweet'] a[href*='/status/'] time")
          .forEach(function (t) { conocidas.add(t.closest("a").getAttribute("href")); });
        if (conocidas.size > antes) { sinNuevas = 0; ultimaNueva = Date.now(); }
        else sinNuevas++;
        window.scrollBy(0, window.innerHeight * azar(0.8, 1.2));
        estadoRecorrido("Buscando la siguiente publicación en el perfil (" +
          recorrido.visitados.size + " ya hechas)…");
        await pausa(azar(600, 1500));
      }
      if (!sig) { estadoRecorrido("No hay más publicaciones nuevas en el perfil."); break; }

      // 2. Abrirla (clic normal: X cambia de página sin recargar)
      // X cambia la URL antes que el contenido: se espera a que el timeline desaparezca
      var delPerfil = sig.enlace.closest("article");
      sig.enlace.click();
      var abrio = await esperarQue(function () {
        return location.pathname.indexOf("/status/" + sig.id) >= 0 &&
          !document.contains(delPerfil) &&
          document.querySelector('article[data-testid="tweet"]');
      }, 15000);
      if (!abrio || hayError()) {
        errores++;
        if (errores >= 2) {
          estadoRecorrido("X muestra errores; me detengo. Reintenta más tarde.");
          recorrido.problema = true;
          break;
        }
        estadoRecorrido("X no cargó la publicación; espero 3 minutos…");
        history.back();
        await pausa(180000);
        continue;
      }
      errores = 0;
      recorrido.enPerfil = false;
      await pausa(azar(1500, 3500));

      // 3. Bajar por las respuestas, descargar y marcar como visitada
      window.scrollTo(0, 0);
      escanear();
      await bajarHastaElFinal();
      var nombre = descargar();
      guardarVisitado(cuenta, sig.id);
      recorrido.hechas++;
      estadoRecorrido("Listas " + recorrido.hechas + "/" + recorrido.max +
        (nombre ? " · último: " + nombre : " · sin textos"));

      // 4. Regresar al perfil y descansar antes de la siguiente
      recorrido.enPerfil = true;
      var deLaPublicacion = document.querySelector('article[data-testid="tweet"]');
      history.back();
      await esperarQue(function () {
        if (deLaPublicacion && document.contains(deLaPublicacion)) return false;
        return location.pathname.replace(/\/$/, "").toLowerCase() === perfil.toLowerCase() &&
          document.querySelector('article[data-testid="tweet"]');
      }, 15000);
      if (recorrido.hechas < recorrido.max) await pausa(azar(recorrido.pausaMin, recorrido.pausaMax));
    }
    if (recorrido.hechas >= recorrido.max) {
      estadoRecorrido("Terminado: " + recorrido.hechas + " publicaciones. Vuelve a darle para seguir.");
    }
  }

  // ================================================================== RECORRER BÚSQUEDA (X)
  /* En una búsqueda de X (x.com/search?q=…&f=live) junta los tweets de los resultados.
     - Sin "con respuestas": baja por los resultados hasta juntar `máx.` textos y descarga un
       solo archivo x_busqueda_<consulta>_<fecha>.html.
     - Con "con respuestas": abre uno por uno hasta `máx.` resultados (como en el perfil), baja
       por sus respuestas y descarga un archivo por resultado, también como x_busqueda_<consulta>_….
     Con varias búsquedas en la lista, al terminar una pasa sola a la siguiente (sin recargar
     la página) con una pausa larga entre ellas. Las búsquedas terminadas se recuerdan. */
  function consultaActual() {
    return location.pathname.replace(/\/$/, "") === "/search" ?
      new URLSearchParams(location.search).get("q") : null;
  }
  var CLAVE_HECHAS = "acumulador_busquedas_hechas";
  function busquedasHechas() {
    try { return new Set(JSON.parse(localStorage.getItem(CLAVE_HECHAS) || "[]")); }
    catch (e) { return new Set(); }
  }
  function marcarBusquedaHecha(q) {
    var h = busquedasHechas();
    h.add(q);
    try { localStorage.setItem(CLAVE_HECHAS, JSON.stringify(Array.from(h))); } catch (e) { /* */ }
  }
  function listaDeBusquedas() {         // una consulta por línea; se aceptan también URLs de búsqueda
    return entradaLista.value.split(/\n+/).map(function (l) {
      l = l.trim();
      if (/^https?:\/\//i.test(l)) {
        try { l = new URL(l).searchParams.get("q") || ""; } catch (e) { l = ""; }
      }
      return l.trim();
    }).filter(Boolean);
  }

  /* Cambia a otra búsqueda sin recargar (X es una sola página: se cambia la URL y se avisa
     a su enrutador, como al usar Atrás/Adelante). */
  async function irABusqueda(q) {
    if (consultaActual() === q) return true;
    var viejo = document.querySelector('article[data-testid="tweet"]');
    history.pushState({}, "", "/search?q=" + encodeURIComponent(q) + "&src=typed_query&f=live");
    window.dispatchEvent(new PopStateEvent("popstate", { state: {} }));
    return esperarQue(function () {
      return consultaActual() === q && (!viejo || !document.contains(viejo)) &&
        document.querySelector('article[data-testid="tweet"]');
    }, 20000);
  }

  async function juntarResultados(q) {  // modo sin respuestas: un archivo con los resultados
    recorrido.enPerfil = false;
    window.scrollTo(0, 0);
    escanear();
    var sinNovedad = 0, pasos = 0, antes = vistos.size, ultimaNovedad = Date.now();
    while (bloques.length < recorrido.max &&
           (sinNovedad < 6 || Date.now() - ultimaNovedad < 15000 * VELOCIDAD) && pasos < 600) {
      window.scrollBy(0, window.innerHeight * azar(0.6, 0.9));
      pasos++;
      await pausa(azar(700, 2200));
      if (pasos % 40 === 0) await pausa(azar(5000, 10000));   // respiro cada tanto
      escanear();
      var abajo = window.innerHeight + window.scrollY >= document.body.scrollHeight - 80;
      if (vistos.size === antes && abajo) sinNovedad++;
      else { sinNovedad = 0; ultimaNovedad = Date.now(); }
      antes = vistos.size;
      estadoRecorrido("Búsqueda «" + q + "»: " + bloques.length + "/" + recorrido.max + " textos");
      if (hayError()) { recorrido.problema = true; break; }
    }
    var n = bloques.length;
    var nombre = descargar();
    recorrido.hechas += n;
    return { textos: n, nombre: nombre, completa: n >= recorrido.max };
  }

  async function abrirResultados(q) {   // modo con respuestas: un archivo por resultado
    var clave = "busqueda_" + q;
    recorrido.visitados = leerVisitados(clave);
    var hechas = 0, errores = 0;
    while (hechas < recorrido.max) {
      recorrido.enPerfil = true;          // la lista de resultados no se acumula
      var sig = null, sinNuevas = 0, conocidas = new Set(), ultimaNueva = Date.now();
      while (!(sig = siguientePublicacion(null)) &&
             (sinNuevas < 8 || Date.now() - ultimaNueva < 15000 * VELOCIDAD)) {
        var antes = conocidas.size;
        document.querySelectorAll("article[data-testid='tweet'] a[href*='/status/'] time")
          .forEach(function (t) { conocidas.add(t.closest("a").getAttribute("href")); });
        if (conocidas.size > antes) { sinNuevas = 0; ultimaNueva = Date.now(); }
        else sinNuevas++;
        window.scrollBy(0, window.innerHeight * azar(0.8, 1.2));
        estadoRecorrido("Búsqueda «" + q + "»: buscando el siguiente resultado (" +
          recorrido.visitados.size + " ya hechos)…");
        await pausa(azar(600, 1500));
      }
      if (!sig) break;

      var deLaLista = sig.enlace.closest("article");
      sig.enlace.click();
      var abrio = await esperarQue(function () {
        return location.pathname.indexOf("/status/" + sig.id) >= 0 &&
          !document.contains(deLaLista) && document.querySelector('article[data-testid="tweet"]');
      }, 15000);
      if (!abrio || hayError()) {
        errores++;
        if (errores >= 2) { recorrido.problema = true; break; }
        estadoRecorrido("X no cargó el resultado; espero 3 minutos…");
        history.back();
        await pausa(180000);
        continue;
      }
      errores = 0;
      recorrido.enPerfil = false;
      await pausa(azar(1500, 3500));
      window.scrollTo(0, 0);
      escanear();
      await bajarHastaElFinal();
      var nombre = descargar();
      guardarVisitado(clave, sig.id);
      hechas++;
      recorrido.hechas++;
      estadoRecorrido("Búsqueda «" + q + "»: " + hechas + "/" + recorrido.max + " resultados" +
        (nombre ? " · último: " + nombre : " · sin textos"));

      recorrido.enPerfil = true;
      var deLaPublicacion = document.querySelector('article[data-testid="tweet"]');
      history.back();
      await esperarQue(function () {
        if (deLaPublicacion && document.contains(deLaPublicacion)) return false;
        return consultaActual() === q && document.querySelector('article[data-testid="tweet"]');
      }, 15000);
      if (hechas < recorrido.max) await pausa(azar(recorrido.pausaMin, recorrido.pausaMax));
    }
    return { textos: hechas, completa: hechas >= recorrido.max || !recorrido.problema };
  }

  async function recorrerBusqueda() {
    var lista = listaDeBusquedas();
    var hechasAntes = busquedasHechas();
    var actual = consultaActual();
    if (!lista.length) lista = [actual];
    var pendientes = lista.filter(function (q) { return lista.length === 1 || !hechasAntes.has(q); });
    if (!pendientes.length) {
      estadoRecorrido("Todas las búsquedas de la lista ya están hechas. Pulsa «Olvidar hechas» " +
        "para repetirlas.");
      return;
    }
    recorrido.hechas = 0;
    // Lo juntado antes en otras páginas se descarga; lo de esta búsqueda se olvida para
    // que entre en su archivo con el nombre de la consulta.
    var soloAqui = Object.keys(conteoPorPagina).every(function (k) { return k === pagina(); });
    if (bloques.length && soloAqui) {
      bloques.forEach(function (h) { vistos.delete(h); });
      vaciar(true);
    } else if (bloques.length) {
      descargar();
    }
    var conRespuestas = casillaRespuestas.checked, terminadas = 0;
    for (var i = 0; i < pendientes.length; i++) {
      var q = pendientes[i];
      estadoRecorrido("Búsqueda " + (i + 1) + "/" + pendientes.length + ": «" + q + "»…");
      recorrido.enPerfil = true;
      if (!(await irABusqueda(q))) {
        estadoRecorrido("X no abrió la búsqueda «" + q + "»; me detengo. Ábrela a mano y " +
          "vuelve a darle a Recorrer.");
        recorrido.problema = true;
        break;
      }
      await pausa(azar(2000, 4000));
      busquedaActual = q;
      var res;
      try {
        res = conRespuestas ? await abrirResultados(q) : await juntarResultados(q);
      } finally {
        busquedaActual = null;
      }
      if (recorrido.problema) {
        estadoRecorrido("X muestra errores en «" + q + "»; me detengo. Reintenta más tarde.");
        break;
      }
      marcarBusquedaHecha(q);
      terminadas++;
      estadoRecorrido("Lista «" + q + "» (" + (i + 1) + "/" + pendientes.length + "): " +
        res.textos + (conRespuestas ? " resultados" : " textos") +
        (res.textos ? "" : " (sin resultados nuevos)"));
      if (i < pendientes.length - 1) await pausa(azar(5000, 10000));   // descanso entre búsquedas (5 a 10 s)
    }
    if (!recorrido.problema) {
      estadoRecorrido("Terminado: " + terminadas + " búsqueda(s), " + recorrido.hechas +
        (conRespuestas ? " resultados abiertos." : " textos."));
    }
  }

  // ================================================================== RECORRER SUBREDDIT
  /* En la portada de un subreddit (r/mexico, r/chile/new, …) toma una por una sus
     publicaciones, descarga la página de cada una con tu sesión (una petición, como abrirla)
     y guarda un HTML por publicación, sin salir de la página. Reddit recarga la página al
     abrir una publicación y el acumulador se perdería: por eso no la abre, la lee.
     En old.reddit.com cada publicación trae hasta 500 comentarios; en el Reddit nuevo solo
     los primeros, así que conviene usar old.reddit.com. Las páginas siguientes del listado
     se leen igual (old.reddit) o haciendo scroll (Reddit nuevo). */
  var RE_SUBREDDIT = /^\/r\/([^/]+)\/?(?:(hot|new|top|rising|controversial)\/?)?$/i;
  var esOld = /^old\.reddit\.com$/i.test(location.hostname);

  function publicacionesDe(doc) {     // [{url, id}] de un listado, sin anuncios
    var res = [];
    if (esOld) {
      doc.querySelectorAll("div.thing.link[data-permalink]").forEach(function (l) {
        if (l.getAttribute("data-promoted") === "true") return;
        res.push({ url: l.getAttribute("data-permalink"),
                   id: l.getAttribute("data-fullname") || l.getAttribute("data-permalink") });
      });
    } else {
      doc.querySelectorAll("shreddit-post[permalink]").forEach(function (p) {
        if (p.hasAttribute("promoted") || p.closest("shreddit-ad-post")) return;
        res.push({ url: p.getAttribute("permalink"),
                   id: p.getAttribute("id") || p.getAttribute("permalink") });
      });
    }
    return res;
  }

  async function descargarHTML(url) {
    var r = await fetch(url, { credentials: "include" });
    if (!r.ok) { var e = new Error("HTTP " + r.status); e.status = r.status; throw e; }
    return new DOMParser().parseFromString(await r.text(), "text/html");
  }

  async function recorrerSubreddit() {
    var sub = location.pathname.match(RE_SUBREDDIT)[1];
    var clave = "reddit_r_" + sub;
    recorrido.visitados = leerVisitados(clave);
    recorrido.hechas = 0;
    recorrido.enPerfil = true;               // el listado no se acumula
    // Lo leído del listado antes de empezar (solo títulos) se descarta y se olvida, para que
    // cada publicación entre completa en su archivo; lo juntado en otras páginas se descarga.
    var soloListado = Object.keys(conteoPorPagina).every(function (k) { return k === pagina(); });
    if (bloques.length && soloListado) {
      bloques.forEach(function (h) { vistos.delete(h); });
      vaciar(true);
    } else if (bloques.length) {
      descargar();
    }
    var cola = [], enCola = new Set(), siguienteListado = null, primera = true, errores = 0;

    function encolar(lista) {
      lista.forEach(function (p) {
        if (!recorrido.visitados.has(p.id) && !enCola.has(p.id)) { enCola.add(p.id); cola.push(p); }
      });
    }

    while (recorrido.hechas < recorrido.max) {
      // 1. Conseguir la siguiente publicación sin visitar
      if (!cola.length) {
        if (primera) {
          primera = false;
          encolar(publicacionesDe(document));
          var sig1 = document.querySelector("span.next-button a");
          siguienteListado = sig1 && sig1.href;
        } else if (esOld && siguienteListado) {
          estadoRecorrido("Leyendo la siguiente página del listado…");
          await pausa(azar(3000, 6000));
          var docL = await descargarHTML(siguienteListado);
          encolar(publicacionesDe(docL));
          var sig2 = docL.querySelector("span.next-button a");
          siguienteListado = sig2 && sig2.href;
        } else if (!esOld) {               // Reddit nuevo: más publicaciones al hacer scroll
          var sinNuevas = 0;
          while (!cola.length && sinNuevas < 6) {
            window.scrollTo(0, document.body.scrollHeight);
            estadoRecorrido("Bajando en el subreddit para cargar más publicaciones…");
            await pausa(azar(1500, 3000));
            var antes = enCola.size;
            encolar(publicacionesDe(document));
            if (enCola.size === antes) sinNuevas++;
          }
        }
        if (!cola.length) { estadoRecorrido("No hay más publicaciones nuevas en r/" + sub + "."); break; }
      }
      var pub = cola.shift();
      var url = new URL(pub.url, location.origin);
      if (esOld) url.searchParams.set("limit", "500");

      // 2. Leer la publicación (sin abrirla)
      estadoRecorrido("Publicación " + (recorrido.hechas + 1) + "/" + recorrido.max + ": leyendo…");
      var doc;
      try {
        doc = await descargarHTML(url.href);
      } catch (e) {
        if (e.message === "detenido") throw e;
        errores++;
        if (errores >= 2) {
          estadoRecorrido("Reddit responde con errores (" + e.message + "); me detengo. " +
            "Reintenta más tarde.");
          recorrido.problema = true;
          break;
        }
        estadoRecorrido("Reddit no respondió (" + e.message + "); espero 3 minutos…");
        cola.unshift(pub);
        await pausa(180000);
        continue;
      }
      errores = 0;

      // 3. Extraer, descargar el HTML y marcarla como visitada
      paginaForzada = url.origin + url.pathname;
      metaPorPagina[paginaForzada] = METADATOS.Reddit(doc, url.pathname);
      LECTORES.Reddit(doc);
      var n = bloques.length;
      var nombre = descargar();
      paginaForzada = null;
      guardarVisitado(clave, pub.id);
      recorrido.hechas++;
      estadoRecorrido("Listas " + recorrido.hechas + "/" + recorrido.max +
        (nombre ? " · " + n + " textos · " + nombre : " · sin textos") +
        (!esOld && n < 15 ? " (en old.reddit.com salen más comentarios)" : ""));

      // 4. Descansar antes de la siguiente
      if (recorrido.hechas < recorrido.max) await pausa(azar(5000, 12000));
    }
    if (recorrido.hechas >= recorrido.max) {
      estadoRecorrido("Terminado: " + recorrido.hechas + " publicaciones. Vuelve a darle para seguir.");
    }
  }

  // ---- controles del recorrido en el panel (perfil de X o subreddit)
  var filaRecorrido = document.createElement("div");
  filaRecorrido.style.cssText = "margin-top:8px;padding-top:8px;border-top:1px solid #333";
  var lineaRecorrido = document.createElement("div");
  lineaRecorrido.style.cssText = "font-size:11px;margin-top:6px;color:#ffd866;word-break:break-all";
  function estadoRecorrido(t) { lineaRecorrido.textContent = t; }
  var entradaMax = document.createElement("input");
  entradaMax.type = "number"; entradaMax.min = "1"; entradaMax.value = "20";
  entradaMax.title = "Publicaciones por corrida";
  entradaMax.style.cssText = "width:46px;margin:0 6px;font:inherit;border-radius:4px;border:0;padding:2px";
  var TEXTO_RECORRER = RED === "Reddit" ? "Recorrer subreddit" : "Recorrer";
  // Solo X: opciones para búsquedas
  var casillaRespuestas = document.createElement("input");
  casillaRespuestas.type = "checkbox";
  var entradaLista = document.createElement("textarea");
  entradaLista.rows = 4;
  entradaLista.placeholder = "Una búsqueda por línea (o su URL de x.com/search)";
  entradaLista.style.cssText = "width:100%;box-sizing:border-box;margin-top:4px;font:11px/1.3 monospace;" +
    "border-radius:4px;border:0;padding:3px";
  try { entradaLista.value = localStorage.getItem("acumulador_lista_busquedas") || ""; } catch (e) { /* */ }
  entradaLista.addEventListener("input", function () {
    try { localStorage.setItem("acumulador_lista_busquedas", entradaLista.value); } catch (e) { /* */ }
  });
  casillaRespuestas.addEventListener("change", function () {   // máx. tiene otro sentido en cada modo
    if (casillaRespuestas.checked && entradaMax.value === "300") entradaMax.value = "20";
    if (!casillaRespuestas.checked && entradaMax.value === "20") entradaMax.value = "300";
  });
  ["keydown", "keyup", "keypress"].forEach(function (t) {   // que X no tome las teclas como atajos
    entradaLista.addEventListener(t, function (e) { e.stopPropagation(); });
  });
  var botonRecorrer = boton(TEXTO_RECORRER, function () {
    if (recorrido) { recorrido.detener = true; estadoRecorrido("Deteniendo…"); return; }
    if (RED === "Reddit") {
      if (!RE_SUBREDDIT.test(location.pathname)) {
        estadoRecorrido("Abre la portada de un subreddit (p. ej. old.reddit.com/r/chile o " +
          "/r/chile/new) y vuelve a darle.");
        return;
      }
    } else {
      var partes = location.pathname.split("/").filter(Boolean);
      var reservadas = /^(home|explore|notifications|messages|i|search|settings|compose)$/i;
      var esPerfil = partes.length === 1 && !reservadas.test(partes[0]);
      var esBusqueda = !!consultaActual() || (!esPerfil && listaDeBusquedas().length > 0);
      if (RED !== "X" || (!esBusqueda && !esPerfil)) {
        estadoRecorrido("Abre el perfil de una cuenta (p. ej. x.com/AccionNacional) o una búsqueda " +
          "(x.com/search?q=…), o escribe búsquedas en la lista, y vuelve a darle.");
        return;
      }
    }
    prepararAvisos();
    recorrido = { detener: false, max: Math.max(1, parseInt(entradaMax.value, 10) || 20),
                  maxPasos: 80, pausaMin: 7000, pausaMax: 19000 };
    botonRecorrer.textContent = "Detener";
    botonRecorrer.style.background = "#e5484d";
    (RED === "Reddit" ? recorrerSubreddit : esBusqueda ? recorrerBusqueda : recorrerPerfil)().catch(function (e) {
      estadoRecorrido(e.message === "detenido" ? "Detenido. Lo descargado se conserva; " +
        "al reanudar se saltan las publicaciones ya hechas." : "Error: " + e.message);
      if (e.message === "detenido" && bloques.length) descargar();
      if (e.message === "detenido") recorrido.porUsuario = true;
      else recorrido.problema = true;
    }).then(function () {
      if (!recorrido.porUsuario) {     // si lo detuviste tú, no hace falta avisar
        notificar(recorrido.problema ? "problema" : "fin",
          recorrido.problema ? "Acumulador: recorrido interrumpido" :
                               "Acumulador: recorrido terminado",
          (recorrido.hechas || 0) + " publicaciones descargadas. " + lineaRecorrido.textContent);
      }
      paginaForzada = null;
      busquedaActual = null;
      recorrido = null;
      botonRecorrer.textContent = TEXTO_RECORRER;
      botonRecorrer.style.background = "#1d9bf0";
    });
  });
  if (RED === "X" && consultaActual()) entradaMax.value = "300";
  if (RED === "X" || RED === "Reddit") {
    filaRecorrido.appendChild(botonRecorrer);
    filaRecorrido.appendChild(document.createTextNode("máx."));
    filaRecorrido.appendChild(entradaMax);
    if (RED === "X") {
      var opciones = document.createElement("details");
      opciones.style.cssText = "margin-top:6px;font-size:11px";
      var resumen = document.createElement("summary");
      resumen.textContent = "Búsquedas";
      resumen.style.cursor = "pointer";
      var etiqueta = document.createElement("label");
      etiqueta.style.cssText = "display:block;margin-top:4px";
      etiqueta.appendChild(casillaRespuestas);
      etiqueta.appendChild(document.createTextNode(" con respuestas (abre cada resultado; máx. = " +
        "resultados). Sin marcar: máx. = textos de la lista de resultados."));
      var olvidar = boton("Olvidar hechas", function () {
        try { localStorage.removeItem(CLAVE_HECHAS); } catch (e) { /* */ }
        estadoRecorrido("Listo: las búsquedas de la lista se volverán a recorrer.");
      });
      olvidar.style.marginTop = "4px";
      [resumen, etiqueta, entradaLista, olvidar].forEach(function (e) { opciones.appendChild(e); });
      filaRecorrido.appendChild(opciones);
    }
    filaRecorrido.appendChild(lineaRecorrido);
  }

  var botones = document.createElement("div");
  botones.appendChild(boton("Descargar", descargar));
  botones.appendChild(boton("Vaciar", function () { vaciar(); }));
  botones.appendChild(boton("Cerrar", cerrar));
  [titulo, contador, estado, ayuda, botones, filaRecorrido].forEach(function (e) { panel.appendChild(e); });
  document.body.appendChild(panel);

  // Escanea cuando cambia la página (scroll, "ver más") y, por si acaso, cada segundo.
  var pendiente = false;
  var observador = new MutationObserver(function () {
    if (pendiente) return;
    pendiente = true;
    setTimeout(function () { pendiente = false; escanear(); }, 300);
  });
  observador.observe(document.body, { childList: true, subtree: true, characterData: true });
  var intervalo = setInterval(escanear, 1000);
  escanear();

  window.__acumulador = {
    alternar: function () {
      panel.style.display = panel.style.display === "none" ? "" : "none";
    },
  };
})();
