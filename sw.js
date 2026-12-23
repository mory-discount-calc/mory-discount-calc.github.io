/* حاسبة الخصم — service worker
   Bump CACHE when index.html changes.
   Pages: cache first (opens instantly), refreshed in the background; the new version shows on the next open. */
const CACHE = 'calc-v27';
const PREFIX = 'calc-';
const ASSETS = ['./', './index.html', './manifest.webmanifest', './9-khasmy-192.png', './10-khasmy-512.png', './7-khasmy-apple-180.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(ASSETS)).catch(() => {}).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key.indexOf(PREFIX) === 0 && key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  { const p = url.pathname; if (p.indexOf('/raha/') === 0 || p.indexOf('/matches/') === 0 || p.indexOf('/masrouf/') === 0 || p.indexOf('/gym/') === 0 || p.indexOf('/shopping/') === 0 || p.indexOf('/salati/') === 0 || p.indexOf('/cmix/') === 0) return; }

  // Pages: serve the saved copy at once, then refresh it in the background.
  if (request.mode === 'navigate') {
    event.respondWith(
      caches.open(CACHE).then((cache) => cache.match('./index.html').then((cached) => {
        const update = fetch(url.pathname, { cache: 'no-cache' }).then((response) => {
          if (response && response.ok) cache.put('./index.html', response.clone());
          return response;
        });
        if (cached) { event.waitUntil(update.catch(() => {})); return cached; }
        return update.catch(() => cache.match('./index.html'));
      }))
    );
    return;
  }

  // Static files: cache first.
  event.respondWith(
    caches.match(request).then((cached) => cached || fetch(request).then((response) => {
      const copy = response.clone();
      caches.open(CACHE).then((cache) => cache.put(request, copy)).catch(() => {});
      return response;
    }))
  );
});
