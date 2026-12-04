/*
 * acumulador.js — bookmarklet para juntar en UN solo HTML los tweets / comentarios que van
 * apareciendo mientras TÚ haces scroll en X, Reddit o Facebook.
 *
 * - No navega, no hace scroll ni peticiones: solo copia lo que ya está en tu pantalla.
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

  var vistos = new Set();
  var bloques = [];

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

    Reddit: function () {
      // Reddit nuevo
      document.querySelectorAll("shreddit-post").forEach(function (p) {
        var cuerpo = p.querySelector('div[slot="text-body"]');
        agregar('<shreddit-post post-title="' + esc(p.getAttribute("post-title") || "") +
          '" created-timestamp="' + esc(p.getAttribute("created-timestamp") || "") + '">' +
          (cuerpo ? copiaLimpia(cuerpo) : "") + "</shreddit-post>");
      });
      document.querySelectorAll("shreddit-comment").forEach(function (c) {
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
      document.querySelectorAll("div.thing.link").forEach(function (l) {
        var titulo = l.querySelector("a.title");
        var md = l.querySelector("div.expando div.md");
        agregar('<div class="thing link"><a class="title">' +
          esc(titulo ? titulo.textContent : "") + "</a>" + tiempo(l) +
          (md ? '<div class="expando">' + copiaLimpia(md) + "</div>" : "") + "</div>");
      });
      document.querySelectorAll("div.thing.comment").forEach(function (c) {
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
      document.querySelectorAll(
        'div[data-ad-preview="message"], div[data-ad-comet-preview="message"]'
      ).forEach(function (m) {
        agregar('<div data-ad-preview="message">' + copiaLimpia(m).replace(
          /^<div[^>]*>/, "<div>") + "</div>");
      });
      var reComentario = /coment|comment|respuesta|reply/i;
      document.querySelectorAll('[role="article"]').forEach(function (art) {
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
  var meta = { cuenta: "", titulo: "" };
  var RUTAS_FB = /^(permalink\.php|story\.php|photo\.php|photo|watch|groups|reel|share|search|profile\.php|events|pages|marketplace|hashtag)$/i;

  function textoDe(el) {
    if (!el) return "";
    var c = el.cloneNode(true);
    c.querySelectorAll("img[alt]").forEach(function (i) { i.replaceWith(i.alt); });
    return c.textContent.replace(/\s+/g, " ").trim();
  }

  var METADATOS = {
    X: function () {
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
      }
      return { cuenta: cuenta, titulo: titulo };
    },
    Reddit: function () {
      var p = document.querySelector("shreddit-post");
      if (p) {
        var sub = p.getAttribute("subreddit-prefixed-name") || "";
        var autor = p.getAttribute("author");
        return { cuenta: [sub, autor ? "u-" + autor : ""].filter(Boolean).join("-"),
                 titulo: p.getAttribute("post-title") || "" };
      }
      var l = document.querySelector("div.thing.link");
      var sub2 = (location.pathname.match(/^\/r\/([^/]+)/) || [])[1];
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
      var seg = location.pathname.split("/").filter(Boolean)[0] || "";
      var cuenta = seg && !RUTAS_FB.test(seg) ? seg : "";
      if (!cuenta) {   // "(3) Noticiero - Aumenta el precio… | Facebook" -> "Noticiero"
        var t = document.title.replace(/^\(\d+\+?\)\s*/, "").replace(/\s*\|\s*Facebook\s*$/i, "");
        if (t.indexOf(" - ") > 0) cuenta = t.split(" - ")[0];
      }
      var msg = document.querySelector(
        'div[data-ad-preview="message"], div[data-ad-comet-preview="message"]');
      return { cuenta: cuenta, titulo: textoDe(msg) };
    },
  };

  function capturarMetadatos() {
    var m = METADATOS[RED]();
    if (!meta.cuenta && m.cuenta) meta.cuenta = m.cuenta;
    if (!meta.titulo && m.titulo) meta.titulo = m.titulo;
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
    try { LECTORES[RED](); } catch (e) { console.warn("Acumulador:", e); }
    try { capturarMetadatos(); } catch (e) { console.warn("Acumulador:", e); }
    actualizar();
  }

  function descargar() {
    escanear();
    if (!bloques.length) { alert("Acumulador: todavía no hay textos."); return; }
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
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 5000);
  }

  function vaciar() {
    if (!confirm("¿Vaciar los " + bloques.length + " textos acumulados?")) return;
    bloques.length = 0;
    vistos.clear();
    actualizar();
  }

  function cerrar() {
    if (bloques.length && !confirm("Se perderán " + bloques.length +
        " textos sin descargar. ¿Cerrar?")) return;
    clearInterval(intervalo);
    observador.disconnect();
    panel.remove();
    delete window.__acumulador;
  }

  var botones = document.createElement("div");
  botones.appendChild(boton("Descargar", descargar));
  botones.appendChild(boton("Vaciar", vaciar));
  botones.appendChild(boton("Cerrar", cerrar));
  [titulo, contador, ayuda, botones].forEach(function (e) { panel.appendChild(e); });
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
