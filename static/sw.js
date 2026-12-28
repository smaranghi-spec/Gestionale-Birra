/* Service Worker — PWA Gestionale Birrificio
 * Strategia:
 * - Statici (/static/): Cache-First per caricamento istantaneo.
 * - Pagine operative di sala cotta (/cotte/*, /ricette/*, /strumenti, /procedure): Network-First
 *   con fallback all'ultima copia visualizzata in caso di caduta segnale in cantina.
 * - Altre pagine: Network-First con fallback a /offline.
 * - Logout (/logout): svuota la cache pagine per sicurezza e privacy multi-tenant.
 */
const VERSION = 'v2';
const STATIC_CACHE = 'static-' + VERSION;
const PAGES_CACHE = 'pages-' + VERSION;
const PRECACHE = ['/offline', '/static/icons/icon-192.png', '/static/manifest.webmanifest'];
const CACHEABLE_BREW_PATHS = [
  /^\/cotte\/\d+(\/brew-day)?$/,
  /^\/ricette\/\d+$/,
  /^\/strumenti$/,
  /^\/procedure$/
];

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(STATIC_CACHE)
      .then((c) => c.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => k !== STATIC_CACHE && k !== PAGES_CACHE).map((k) => caches.delete(k))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('message', (e) => {
  if (e.data && e.data.type === 'CLEAR_PRIVATE_CACHE') {
    e.waitUntil(caches.delete(PAGES_CACHE));
  }
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;

  if (url.pathname === '/logout') {
    caches.delete(PAGES_CACHE);
    return;
  }

  if (req.mode === 'navigate') {
    const isBrewPage = CACHEABLE_BREW_PATHS.some((re) => re.test(url.pathname));
    e.respondWith(
      fetch(req)
        .then((res) => {
          if (isBrewPage && res && res.ok && res.status === 200) {
            const copy = res.clone();
            caches.open(PAGES_CACHE).then((c) => c.put(req, copy));
          }
          return res;
        })
        .catch(() => {
          if (isBrewPage) {
            return caches.match(req).then((hit) => hit || caches.match('/offline'));
          }
          return caches.match('/offline');
        })
    );
    return;
  }

  if (url.pathname.startsWith('/static/')) {
    e.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(STATIC_CACHE).then((c) => c.put(req, copy));
        }
        return res;
      }))
    );
  }
});
