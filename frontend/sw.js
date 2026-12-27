// Service worker do app de vistoria.
// Objetivo: o app abrir mesmo sem sinal (dentro de imóveis o sinal costuma falhar).
// - Arquivos do app (HTML, CSS, JS, ícones): tenta a internet primeiro e guarda uma cópia;
//   sem sinal, usa a última cópia guardada. Assim, uma versão nova chega assim que houver sinal.
// - Chamadas à API (/api/...) NUNCA passam pelo cache: dados e laudos sempre vêm do servidor.
const VERSAO = "vn-app-v3";
const ARQUIVOS = [
  "./",
  "index.html",
  "style.css",
  "js/dialogos.js",
  "js/base.js",
  "js/inicio.js",
  "js/passos.js",
  "js/icones.js",
  "js/fotos.js",
  "js/ambientes.js",
  "js/conclusao.js",
  "js/assinatura.js",
  "js/historico.js",
  "js/inicializacao.js",
  "manifest.webmanifest",
  "assets/logo.png",
  "assets/logo-marca.png",
  "assets/icon-192.png",
];

self.addEventListener("install", (ev) => {
  ev.waitUntil(
    caches.open(VERSAO)
      .then((c) => Promise.all(ARQUIVOS.map((a) => c.add(a).catch(() => null))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil(
    caches.keys()
      .then((nomes) => Promise.all(nomes.filter((n) => n !== VERSAO).map((n) => caches.delete(n))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (ev) => {
  const req = ev.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return; // fontes e outros sites: navegador resolve
  if (url.pathname.startsWith("/api/")) return; // dados nunca ficam em cache

  ev.respondWith(
    fetch(req)
      .then((resp) => {
        if (resp && resp.ok) {
          const copia = resp.clone();
          caches.open(VERSAO).then((c) => c.put(req, copia)).catch(() => {});
        }
        return resp;
      })
      .catch(() =>
        caches.match(req, { ignoreSearch: true }).then((guardado) => {
          if (guardado) return guardado;
          if (req.mode === "navigate") return caches.match("index.html").then((r) => r || caches.match("./"));
          return Response.error();
        })
      )
  );
});
