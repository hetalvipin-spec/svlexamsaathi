const CACHE_NAME = "svlexamsaathi-v30";
const ASSETS = [
  "/",
  "/index.html",
  "/privacy-policy.html",
  "/disclaimer.html",
  "/css/styles.css",
  "/js/i18n.js",
  "/js/api.js",
  "/js/components.js",
  "/js/app.js",
  "/assets/icon.svg",
  "/manifest.json"
];

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(ASSETS)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.url.includes("/api/")) return;
  event.respondWith(
    fetch(event.request, { cache: "no-store" }).catch(() => caches.match(event.request))
  );
});
