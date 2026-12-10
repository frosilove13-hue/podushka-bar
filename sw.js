const CACHE = "podushka-phone-v1";
const BASE = new URL("./", self.location.href);
const CORE = ["./", "index.html", "mobile-app.js", "adaptation-data.js?v=5", "adaptation.css?v=5", "manifest.webmanifest", "content.json", "icons/app-192.png", "icons/app-512.png", "icons/app-180.png"];
const coreURLs = new Set(CORE.map(file => new URL(file, BASE).pathname));
const canonical = url => new Request(url.origin + url.pathname);

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(CORE.map(async file => {
      const url = new URL(file, BASE);
      const response = await fetch(url.href, {cache:"reload"});
      if(!response.ok) throw new Error("App asset unavailable");
      await cache.put(canonical(url), response);
    }));
  })());
});
self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(key => key.startsWith("podushka-phone-") && key !== CACHE).map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});
self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if(event.request.method !== "GET" || url.origin !== BASE.origin || !url.pathname.startsWith(BASE.pathname)) return;
  const image = url.pathname.startsWith(new URL("img/", BASE).pathname);
  if(!coreURLs.has(url.pathname) && !image && event.request.mode !== "navigate") return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE), key = canonical(url);
    try {
      const response = await fetch(event.request);
      if(response.ok) {
        if(image) {
          const length = Number(response.headers.get("content-length"));
          if(length > 0 && length < 600000) {
            await cache.put(key, response.clone());
            const keys = (await cache.keys()).filter(request => new URL(request.url).pathname.startsWith(new URL("img/", BASE).pathname));
            await Promise.all(keys.slice(0, Math.max(0, keys.length - 80)).map(request => cache.delete(request)));
          }
        } else if(coreURLs.has(url.pathname)) await cache.put(key, response.clone());
        return response;
      }
      if(response.status < 500) return response;
    } catch {}
    return await cache.match(key) || (event.request.mode === "navigate" ? await cache.match(new URL("./", BASE).href) : null) || new Response("Нет соединения. Откройте приложение при подключении к интернету.", {status:503,headers:{"Content-Type":"text/plain; charset=utf-8"}});
  })());
});
