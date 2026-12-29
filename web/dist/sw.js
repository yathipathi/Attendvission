const cacheName = "attendvision-shell-v3";
self.addEventListener("install", (event) =>
  event.waitUntil(
    caches.open(cacheName).then(async (c) => {
      await c.addAll([
        "/",
        "/icon192.png",
        "/icon512.png",
        "/manifest.webmanifest",
      ]);
      const page = await (await c.match("/")).text();
      await c.addAll(
        [...page.matchAll(/"(\/assets\/[^"]+)"/g)].map((m) => m[1]),
      );
    }),
  ),
);
self.addEventListener("fetch", (event) => {
  const u = new URL(event.request.url);
  if (
    event.request.method !== "GET" ||
    u.origin !== location.origin ||
    u.pathname.startsWith("/api/")
  )
    return;
  if (u.pathname === "/" || u.pathname.startsWith("/assets/"))
    event.respondWith(
      fetch(event.request).catch(() => caches.match(event.request)),
    );
});
