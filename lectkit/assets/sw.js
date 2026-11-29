/* The site's service worker. Pages come from the network when there is one, and from what
   was saved when there isn't. __CACHE__, __VERSION__ and __SHELL__ are filled in when the
   site is rendered. */
var CACHE = "__CACHE__-pages";
var VERSION = "__VERSION__";
var SHELL = __SHELL__;
var OFFLINE = "__OFFLINE__";

self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) {
    return Promise.all(SHELL.map(function (u) {
      return fetch(u, {cache: "no-cache"}).then(function (r) { if (r.ok) return c.put(u, r); });
    }));
  }).then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (e) { e.waitUntil(self.clients.claim()); });

function key(request) {
  var u = new URL(request.url);
  u.search = "";
  u.hash = "";
  if (u.pathname.slice(-1) === "/") u.pathname += "index.html";
  return u.toString();
}

self.addEventListener("fetch", function (e) {
  var request = e.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  e.respondWith(fetch(request, {cache: "no-cache"}).then(function (r) {
    if (r.ok && r.type === "basic") {
      var copy = r.clone();
      caches.open(CACHE).then(function (c) { c.put(key(request), copy); });
    }
    return r;
  }).catch(function () {
    return caches.match(key(request)).then(function (hit) {
      if (hit) return hit;
      if (request.mode === "navigate" && OFFLINE) return caches.match(new URL(OFFLINE, self.registration.scope).toString());
      return Response.error();
    });
  }));
});
