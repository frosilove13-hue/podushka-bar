const CACHE = "podushka-phone-v2";
const PHOTOS = "podushka-photos-v1";
const BASE = new URL("./", self.location.href);
const CORE = ["./", "index.html", "mobile-app.js", "adaptation-data.js?v=5", "adaptation.css?v=5", "manifest.webmanifest", "content.json", "photo-manifest.json", "icons/app-192.png", "icons/app-512.png", "icons/app-180.png"];
const coreURLs = new Set(CORE.map(file => new URL(file, BASE).pathname));
const canonical = url => new Request(url.origin + url.pathname);
let warming = null;
let photoStatus = {type:"PHOTO_CACHE_STATUS", done:0, total:0, failed:0, complete:false};
async function save(cache, key, response) {
  try { await cache.put(key, response); return true; } catch { return false; }
}
async function reportPhotos() {
  const clients = await self.clients.matchAll({type:"window", includeUncontrolled:true});
  clients.forEach(client => client.postMessage(photoStatus));
}
function imageURL(path) {
  if(typeof path !== "string" || !/^img\/[\w./-]+\.(jpg|jpeg|png|webp|svg)$/i.test(path)) return null;
  const url = new URL(path, BASE);
  return url.origin === BASE.origin && url.pathname.startsWith(new URL("img/", BASE).pathname) ? url : null;
}
function warmPhotos() {
  if(warming) return warming;
  warming = (async () => {
    const urls = new Map();
    const collect = value => {
      const url = imageURL(value);
      if(url) urls.set(url.href, url);
      else if(value && typeof value === "object") Object.values(value).forEach(collect);
    };
    let sourceFailures = 0;
    await Promise.all(["photo-manifest.json", "content.json"].map(async file => {
      try {
        const response = await fetch(new URL(file, BASE), {cache:"no-store"});
        if(!response.ok) throw Error("Missing photo list");
        collect(await response.json());
      } catch { sourceFailures++; }
    }));
    const cache = await caches.open(PHOTOS), queue = [...urls.values()];
    photoStatus = {type:"PHOTO_CACHE_STATUS", done:0, total:queue.length, failed:sourceFailures, complete:false};
    await reportPhotos();
    let next = 0;
    await Promise.all(Array.from({length:4}, async () => {
      while(next < queue.length) {
        const url = queue[next++], key = canonical(url);
        let success = !!await cache.match(key);
        if(!success) {
          try {
            const response = await fetch(url.href);
            if(response.ok && response.headers.get("content-type")?.startsWith("image/")) success = await save(cache, key, response);
          } catch {}
        }
        if(success) photoStatus.done++; else photoStatus.failed++;
        if((photoStatus.done + photoStatus.failed) % 8 === 0) await reportPhotos();
      }
    }));
    photoStatus.complete = photoStatus.total > 0 && photoStatus.failed === 0;
    await reportPhotos();
  })().finally(() => { warming = null; });
  return warming;
}
self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(CORE.map(async file => {
      const url = new URL(file, BASE), response = await fetch(url.href, {cache:"reload"});
      if(!response.ok) throw new Error("App asset unavailable");
      await cache.put(canonical(url), response);
    }));
    await self.skipWaiting();
  })());
});
self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    const photos = await caches.open(PHOTOS);
    for(const name of await caches.keys()) {
      if(!name.startsWith("podushka-phone-") || name === CACHE) continue;
      const old = await caches.open(name);
      for(const key of await old.keys()) {
        if(new URL(key.url).pathname.startsWith(new URL("img/", BASE).pathname)) {
          const response = await old.match(key);
          if(response) await save(photos, canonical(new URL(key.url)), response);
        }
      }
      await caches.delete(name);
    }
    await self.clients.claim();
    await warmPhotos();
  })());
});
self.addEventListener("message", event => {
  if(event.data?.type === "CACHE_PHOTOS") event.waitUntil(warmPhotos());
  if(event.data?.type === "PHOTO_CACHE_STATUS") event.source?.postMessage(photoStatus);
});
self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if(event.request.method !== "GET" || url.origin !== BASE.origin || !url.pathname.startsWith(BASE.pathname)) return;
  const image = url.pathname.startsWith(new URL("img/", BASE).pathname);
  if(!coreURLs.has(url.pathname) && !image && event.request.mode !== "navigate") return;
  event.respondWith((async () => {
    const cache = await caches.open(image ? PHOTOS : CACHE), key = canonical(url);
    const network = async () => {
      const response = await fetch(event.request);
      if(response.ok && (image || coreURLs.has(url.pathname))) await save(cache, key, response.clone());
      return response;
    };
    const cached = await cache.match(key);
    if(image && cached) {
      event.waitUntil(network().catch(() => {}));
      return cached;
    }
    try {
      const response = await network();
      if(response.status < 500) return response;
    } catch {}
    return cached || (event.request.mode === "navigate" ? await cache.match(new URL("./", BASE).href) : null) || new Response("Нет соединения. Откройте приложение при подключении к интернету.", {status:503,headers:{"Content-Type":"text/plain; charset=utf-8"}});
  })());
});
