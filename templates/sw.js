// Guarda a tela, a letra e os ícones, para o app abrir sem internet. As fotos já vistas ficam em um cache
// separado, apagado quando a pessoa sai (ver limparAparelho em offline.js). Os dados ficam no banco do
// próprio navegador, não aqui.
const CACHE = 'kids-{{ v }}', FOTOS = 'kids-fotos';
const CASCA = ['/static/app.css?v={{ v }}', '/static/base.js?v={{ v }}', '/static/offline.js?v={{ v }}', '/static/app.js?v={{ v }}',
  '/static/relatorios.js?v={{ v }}', '/static/fontes/bricolage.woff2', '/static/fontes/figtree.woff2',
  '/static/joga-mark.svg', '/static/icone-192.png'];

// Sem login, "/" desvia para /login: essa resposta não pode virar a tela inicial guardada.
const serve = r => r.ok && !r.redirected;

self.addEventListener('install', e => e.waitUntil(
  caches.open(CACHE).then(c => c.addAll(CASCA).then(() => fetch('/')).then(r => serve(r) ? c.put('/', r) : null))
    .then(() => self.skipWaiting())));

self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE && k !== FOTOS).map(k => caches.delete(k))))
    .then(() => self.clients.claim())));

async function abrirApp(e) {
  const rede = fetch(e.request).then(r => {
    if (serve(r)) { const cp = r.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put('/', cp))); }
    return r;
  });
  // Wi-fi ligado mas sem internet pode ficar pendurado: em 4 segundos abre o que está guardado.
  const guardada = caches.open(CACHE).then(c => c.match('/'));
  const prazo = new Promise(ok => setTimeout(ok, 4000));
  try { return await Promise.race([rede, prazo.then(() => guardada)]) || await rede; }
  catch (x) { return await guardada || Response.error(); }
}
async function foto(req) {
  const c = await caches.open(FOTOS), g = await c.match(req, {ignoreVary: true});
  if (g) return g;
  const r = await fetch(req);
  if (r.ok) c.put(req, r.clone());
  return r;
}

self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  if (u.pathname.startsWith('/static/')) e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
  else if (u.pathname.startsWith('/fotos/')) e.respondWith(foto(e.request));
  else if (u.pathname === '/' && e.request.mode === 'navigate') e.respondWith(abrirApp(e));
});
