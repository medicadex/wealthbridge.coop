const CACHE_NAME = 'wealthbridge-v5';
const STATIC_ASSETS = [
  '/',
  '/index.html',
  '/app.js',
  '/db_local.js',
  '/sync.js',
  '/config.js',
  '/styles.css',
  '/static/vendor/tailwind.min.css',
  '/static/vendor/dexie.min.js',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
  '/static/icons/apple-touch-icon.png',
  '/static/icons/icon.svg',
  '/manifest.json',
];

// Install: pre-cache core shell & static vendor assets
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS))
  );
  self.skipWaiting();
});

// Activate: safely purge old app-shell caches without touching IndexedDB or localStorage
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) =>
      Promise.all(
        cacheNames
          .filter((name) => name !== CACHE_NAME)
          .map((name) => caches.delete(name))
      )
    )
  );
  self.clients.claim();
});

// Fetch: Network-Only for API/uploads; Network-First + ignoreSearch cache fallback for static assets
self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;

  const url = new URL(event.request.url);

  // Skip cross-origin requests (e.g. external CDNs or third-party endpoints)
  if (url.origin !== self.location.origin) return;

  // Never cache authentication, financial API responses, or uploaded receipts
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/uploads/')) {
    event.respondWith(
      fetch(event.request).catch(() => {
        return new Response(
          JSON.stringify({
            detail: 'You are currently offline. Please reconnect to sync with the Wealthbridge server.',
            offline: true,
          }),
          {
            status: 503,
            headers: { 'Content-Type': 'application/json' },
          }
        );
      })
    );
    return;
  }

  // Static assets & HTML shell: Network-First, falling back to cache (ignoring ?v= query strings)
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        if (response && response.status === 200 && response.type === 'basic') {
          const responseClone = response.clone();
          caches.open(CACHE_NAME).then((cache) => {
            cache.put(event.request, responseClone);
          });
        }
        return response;
      })
      .catch(() => {
        return caches.match(event.request, { ignoreSearch: true }).then((cached) => {
          if (cached) return cached;
          const accept = event.request.headers.get('accept') || '';
          if (event.request.mode === 'navigate' || accept.includes('text/html')) {
            return caches.match('/index.html', { ignoreSearch: true });
          }
          return new Response('Offline', { status: 503, statusText: 'Offline' });
        });
      })
  );
});
