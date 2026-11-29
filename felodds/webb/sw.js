// Betsystem: gör sidan installerbar. Hämtar alltid färsk data från nätet och faller tillbaka på senaste kopian utan nät.
const KOPIA = 'betsystem-v1';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET' || new URL(r.url).origin !== location.origin) return;
  e.respondWith(fetch(r).then(svar => {
    if (svar.ok) { const k = svar.clone(); caches.open(KOPIA).then(c => c.put(r, k)); }
    return svar;
  }).catch(() => caches.match(r)));
});
