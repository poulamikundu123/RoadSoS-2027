const CACHE_NAME = 'roadsos-v2-shell-4';
const DATA_CACHE = 'roadsos-v2-data-1';
const PRECACHE_URLS = [
  '/',
  '/manifest.json',
  '/icon.svg',
  '/api/triage/protocols?lang=en',
  '/api/crash/config',
  '/api/crash/replay-traces',
  '/api/benchmarks',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      Promise.allSettled(PRECACHE_URLS.map((u) => cache.add(u).catch(() => null)))
    ).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== CACHE_NAME && k !== DATA_CACHE)
          .map((k) => caches.delete(k))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Never cache authenticated private routes (/api/facility, /api/admin, /api/citizen, /api/auth)
  const isPrivateApi =
    url.pathname.startsWith('/api/facility') ||
    url.pathname.startsWith('/api/admin') ||
    url.pathname.startsWith('/api/citizen') ||
    url.pathname.startsWith('/api/auth');
  if (isPrivateApi) return;

  // Public offline-safe GET API endpoints: Network-First with cache fallback
  if (url.pathname.startsWith('/api/')) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(DATA_CACHE).then((c) => c.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req).then((c) => c || caches.match(req, { ignoreSearch: false })))
    );
    return;
  }

  // SPA navigation: Network-First, fall back to cached '/'
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put('/', copy));
          }
          return res;
        })
        .catch(() => caches.match('/'))
    );
    return;
  }

  // Static assets: Cache-First with background refresh
  event.respondWith(
    caches.match(req).then((cached) => {
      const net = fetch(req)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put(req, copy));
          }
          return res;
        })
        .catch(() => cached);
      return cached || net;
    })
  );
});

// Background sync for queued offline SOS payloads
function openOutbox() {
  return new Promise((resolve, reject) => {
    const r = indexedDB.open('roadsos-outbox-v2', 1);
    r.onupgradeneeded = (e) => {
      const db = e.target.result;
      if (!db.objectStoreNames.contains('sos-queue')) {
        db.createObjectStore('sos-queue', { keyPath: 'id', autoIncrement: true });
      }
    };
    r.onsuccess = () => resolve(r.result);
    r.onerror = () => reject(r.error);
  });
}

async function flushQueue() {
  const db = await openOutbox();
  return new Promise((resolve) => {
    const tx = db.transaction('sos-queue', 'readwrite');
    const req = tx.objectStore('sos-queue').getAll();
    req.onsuccess = async () => {
      const items = req.result || [];
      for (const item of items) {
        try {
          const res = await fetch('/api/incidents', {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              ...(item.token ? { Authorization: `Bearer ${item.token}` } : {}),
            },
            body: JSON.stringify(item.payload),
          });
          if (res.ok || (res.status >= 400 && res.status < 500 && res.status !== 429)) {
            await new Promise((done) => {
              const del = db.transaction('sos-queue', 'readwrite').objectStore('sos-queue').delete(item.id);
              del.onsuccess = done;
              del.onerror = done;
            });
          }
        } catch {
          // Stay queued until connectivity returns
          break;
        }
      }
      resolve();
    };
    req.onerror = () => resolve();
  });
}

self.addEventListener('sync', (event) => {
  if (event.tag === 'sync-sos-v2') {
    event.waitUntil(flushQueue());
  }
});
