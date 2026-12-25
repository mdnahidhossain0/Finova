{% autoescape off %}/* Finova service worker (served from /sw.js by apps.core.pwa).
 *
 * Caching policy, kept deliberately small:
 * - Precache only the offline fallback page and the files it needs, fetched
 *   without cookies so they can never hold account data.
 * - Cache versioned static assets (?v= query or a WhiteNoise content hash).
 * - Everything else goes straight to the network and is never stored: pages,
 *   API calls, the Web3 RPC relay, KYC media, and any no-store response.
 * - A new deploy changes VERSION, the new worker waits, and the page offers
 *   a reload. Old caches are deleted when the new worker activates.
 */
"use strict";

const VERSION = "{{ version }}";
const CACHE_PREFIX = "finova-";
const CACHE_NAME = CACHE_PREFIX + VERSION;
const OFFLINE_URL = {{ offline_url }};
const PRECACHE = {{ precache }};
const STATIC_PREFIX = {{ static_prefix }};
const MAX_RUNTIME_ENTRIES = 80;
const NEVER_CACHE = ["/api/", "/web3/rpc/", "/media/", "/accounts/", "/admin/"];
const HASHED_NAME = /\.[0-9a-f]{12}\.[A-Za-z0-9]+$/;

function isVersionedStatic(url) {
  if (!url.pathname.startsWith(STATIC_PREFIX)) return false;
  if (NEVER_CACHE.some((prefix) => url.pathname.startsWith(prefix))) return false;
  return url.searchParams.has("v") || HASHED_NAME.test(url.pathname);
}

function isCacheable(response) {
  if (!response || !response.ok || response.type !== "basic" || response.redirected) return false;
  const cacheControl = (response.headers.get("Cache-Control") || "").toLowerCase();
  return !cacheControl.includes("no-store") && !cacheControl.includes("private");
}

async function trimCache(cache) {
  const keys = await cache.keys();
  const precached = new Set(PRECACHE.map((path) => new URL(path, self.location.origin).href));
  const runtime = keys.filter((request) => !precached.has(request.url));
  const excess = runtime.length - MAX_RUNTIME_ENTRIES;
  for (let i = 0; i < excess; i += 1) await cache.delete(runtime[i]);
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    await Promise.all(PRECACHE.map(async (path) => {
      const response = await fetch(new Request(path, { credentials: "omit", cache: "reload" }));
      if (!isCacheable(response)) throw new Error("Could not precache " + path);
      await cache.put(path, response);
    }));
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME)
      .map((key) => caches.delete(key)));
    if (self.registration.navigationPreload) await self.registration.navigationPreload.enable();
    await self.clients.claim();
  })());
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});

async function navigate(event) {
  try {
    const preloaded = await event.preloadResponse;
    if (preloaded) return preloaded;
    return await fetch(event.request);
  } catch (error) {
    const cache = await caches.open(CACHE_NAME);
    return (await cache.match(OFFLINE_URL)) || Response.error();
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (isCacheable(response)) {
    await cache.put(request, response.clone());
    await trimCache(cache);
  }
  return response;
}

async function networkThenPrecache(request) {
  try {
    return await fetch(request);
  } catch (error) {
    const cache = await caches.open(CACHE_NAME);
    const cached = await cache.match(request, { ignoreVary: true });
    if (cached) return cached;
    throw error;
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (request.mode === "navigate") {
    event.respondWith(navigate(event));
  } else if (isVersionedStatic(url)) {
    event.respondWith(cacheFirst(request));
  } else if (PRECACHE.includes(url.pathname + url.search)) {
    event.respondWith(networkThenPrecache(request));
  }
});
{% endautoescape %}
