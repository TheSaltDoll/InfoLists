// Offline support. Serves everything from the cache first, then refreshes the
// cache in the background, so a new deploy shows up on the next launch.
// Bump VERSION whenever you add or rename files in SHELL.

const VERSION = "5eref-v16";
const SHELL = [
  "./", "index.html", "manifest.webmanifest", "css/app.css",
  "js/app.js", "js/store.js", "js/ui.js", "js/list.js", "js/spells.js", "js/conditions.js", "js/settings.js", "js/monsters.js", "js/items.js", "js/equipment.js", "js/classes.js", "js/origins.js", "js/rules.js", "js/more.js", "js/marks.js", "js/dice.js", "js/mylists.js", "js/mylistsview.js", "js/features.js",
  "data/manifest.json", "data/spells.json", "data/conditions.json", "data/monsters.json", "data/lore.json", "data/items.json", "data/equipment.json", "data/weapon-properties.json", "data/classes.json", "data/races.json", "data/feats.json", "data/backgrounds.json", "data/rules.json", "data/rules-text.json", "data/features.json",
  "fonts/alegreya-latin-400-normal.woff2", "fonts/alegreya-latin-400-italic.woff2", "fonts/alegreya-latin-500-normal.woff2",
  "fonts/alegreya-latin-700-normal.woff2", "fonts/alegreya-latin-700-italic.woff2",
  "fonts/alegreya-sans-latin-400-normal.woff2", "fonts/alegreya-sans-latin-400-italic.woff2",
  "fonts/alegreya-sans-latin-500-normal.woff2", "fonts/alegreya-sans-latin-700-normal.woff2",
  "icons/icon-180.png", "icons/icon-192.png", "icons/icon-512.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  const key = req.mode === "navigate" ? "index.html" : req;
  const work = caches.open(VERSION).then(async (cache) => {
    const cached = await cache.match(key, { ignoreSearch: true });
    const network = fetch(req)
      .then(async (res) => {
        if (res.ok) await cache.put(key, res.clone());
        return res;
      })
      .catch(() => cached);
    return { cached, network };
  });
  e.respondWith(work.then(({ cached, network }) => cached || network));
  e.waitUntil(work.then(({ network }) => network).catch(() => {}));
});

// "Check for updates" in Settings: re-download everything, then tell the page.
self.addEventListener("message", (e) => {
  if (e.data?.type !== "refresh") return;
  e.waitUntil(
    caches.open(VERSION)
      .then((cache) => Promise.all(SHELL.map((url) =>
        fetch(url, { cache: "reload" }).then((res) => res.ok && cache.put(url, res)).catch(() => {}))))
      .then(() => e.ports[0]?.postMessage("done"))
  );
});
