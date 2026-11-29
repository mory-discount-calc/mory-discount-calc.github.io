/* حاسبة الخصم — service worker
   Bump CACHE when index.html changes. */
const CACHE = 'calc-v15';
const ASSETS = ['./', './index.html', './manifest.webmanifest', './9-khasmy-192.png', './10-khasmy-512.png', './7-khasmy-apple-180.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(ASSETS)).catch(() => {}).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  { const p = new URL(request.url).pathname; if (p.indexOf('/raha/') === 0 || p.indexOf('/matches/') === 0 || p.indexOf('/masrouf/') === 0 || p.indexOf('/gym/') === 0 || p.indexOf('/shopping/') === 0) return; }

  // Pages: network first, so a new version shows up; cache is the offline fallback.
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put('./index.html', copy)).catch(() => {});
          return response;
        })
        .catch(() => caches.match('./index.html'))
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
