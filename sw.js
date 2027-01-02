// Betsystem: gör sidan installerbar. Hämtar alltid färsk data från nätet och faller tillbaka på senaste kopian utan nät.
const KOPIA = 'betsystem-v2';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== KOPIA).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET' || new URL(r.url).origin !== location.origin) return;
  e.respondWith(fetch(r).then(svar => {
    // sidor som inte får sparas (lösenordsskyddad sida) sparas inte heller här
    const fa = !/no-store/i.test(svar.headers.get('Cache-Control') || '');
    if (svar.ok && fa) { const k = svar.clone(); caches.open(KOPIA).then(c => c.put(r, k)); }
    return svar;
  }).catch(() => caches.match(r).then(x => x || Response.error())));
});
