// Pi AI's service worker: lets it install as an app, and shows a friendly page when the Pi can't be reached.
// It never stores your chats or anything from /api: only the page itself, so it can open offline.
const PAGE = 'pi-ai-page-v2';    // (a new name after big updates: every phone saves the new page again)
self.addEventListener('install', e => { e.waitUntil(caches.open(PAGE).then(c => c.addAll(['/', '/icon-192.png'])).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== PAGE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
  if (e.request.mode === 'navigate') {                 // the page: always the newest from the Pi, the saved copy only when it's offline
    e.respondWith(fetch(e.request).then(r => { const copy = r.clone(); caches.open(PAGE).then(c => c.put('/', copy)); return r; })
      .catch(() => caches.match('/').then(r => r || new Response('<h1>The Pi can\'t be reached</h1><p>Check that it\'s on and on the same Wi-Fi.</p>', {headers: {'Content-Type': 'text/html'}}))));
  }
});
