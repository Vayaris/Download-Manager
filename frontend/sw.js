const CACHE_NAME = "dm-v4.0.0-brand3";
const PRECACHE = [
  "/static/js/feedback.js", "/static/css/feedback.css",
  "/",
  "/plex-page",
  "/settings-page",
  "/static/fonts/manrope-latin.woff2",
  "/static/fonts/ibm-plex-mono-400-latin.woff2",
  "/static/css/style.css?v=56",
  "/static/css/style-modern.css",
  "/static/css/style-v3.css",
  "/static/js/appearance-bootstrap.js",
  "/static/js/navigation.js?v=1", "/static/js/app.js?v=54",
  "/static/js/youtube.js",
  "/static/js/websocket.js",
  "/static/js/theme.js",
  "/static/js/filebrowser.js",
  "/static/js/workspace-utils.js",
  "/static/js/account.js",
];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);

  // Only handle same-origin http(s) requests
  if (url.origin !== self.location.origin) return;

  // API and WebSocket requests: network only
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/ws/")) {
    return;
  }

  // Static assets: network first, fallback to cache
  e.respondWith(
    fetch(e.request)
      .then((resp) => {
        if (resp.ok) {
          const clone = resp.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(e.request, clone));
        }
        return resp;
      })
      .catch(() => caches.match(e.request))
  );
});
