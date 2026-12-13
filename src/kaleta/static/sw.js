// Kaleta's service worker does one thing: without a connection it shows the
// offline page. That page is all it stores. Nothing the user opens is kept.
//
// Bump CACHE_NAME when offline.html changes; that is what makes a browser
// fetch the new copy.
const CACHE_NAME = 'kaleta-v3';
const OFFLINE_URL = '/static/offline.html';

self.addEventListener('install', (event) => {
  // 'reload': the browser's own cache could answer with an old copy.
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      cache.add(new Request(OFFLINE_URL, { cache: 'reload' }))
    )
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  // Remove old caches from previous versions
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const { request } = event;

  // Everything but opening a page is the browser's business.
  if (request.mode !== 'navigate') return;

  event.respondWith(
    fetch(request).catch(() => caches.match(OFFLINE_URL))
  );
});
