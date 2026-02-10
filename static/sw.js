const CACHE_NAME = 'cleris-pwa-cache-v1';
const STATIC_ASSETS = [
  '/',
  '/manifest.json'
  // You can add more later: '/static/style.css', icons paths, etc.
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(STATIC_ASSETS))
  );
});

self.addEventListener('fetch', event => {
  event.respondWith(
    caches.match(event.request)
      .then(response => response || fetch(event.request))
      .catch(() => caches.match('/'))
  );
});