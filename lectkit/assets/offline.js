/* Registers the site's service worker on every page, and runs the page where a reader
   chooses what to keep for use with no connection. The page gives its words and the cache
   name in data attributes of #lectkit-offline. */
(function () {
  var here = document.currentScript ? document.currentScript.src : "";
  var base = here.replace(/assets\/offline\.js.*$/, "");
  if ("serviceWorker" in navigator) navigator.serviceWorker.register(base + "sw.js", {scope: base});

  var box = document.getElementById("lectkit-offline");
  if (!box || !window.caches) return;
  var cacheName = box.getAttribute("data-cache") + "-saved";
  var list = box.querySelector(".lectkit-packs");
  var status = box.querySelector(".lectkit-status");
  function say(key, n) { status.textContent = (box.getAttribute("data-" + key) || "").replace("{n}", n == null ? "" : n); }

  function chosen() {
    var out = [];
    var boxes = list.querySelectorAll("input");
    for (var i = 0; i < boxes.length; i++) if (boxes[i].checked) out.push(boxes[i].value);
    return out;
  }

  function save(packs) {
    var want = {};
    packs.forEach(function (p) {
      if (p.always || chosen().indexOf(p.id) >= 0) Object.keys(p.files).forEach(function (f) { want[f] = p.files[f]; });
    });
    var files = Object.keys(want);
    var done = 0;
    say("saving", 0);
    return caches.open(cacheName).then(function (cache) {
      function next() {
        if (!files.length) return Promise.resolve();
        var f = files.shift();
        var url = new URL(f, base).toString();
        return fetch(url, {cache: "no-cache"}).then(function (r) {
          if (!r.ok) throw new Error(f);
          return cache.put(url, r);
        }).then(function () { done += 1; say("saving", done); return next(); });
      }
      return Promise.all([next(), next(), next(), next()]);
    }).then(function () { say("saved", done); }, function () { say("failed"); });
  }

  fetch(base + "offline/packs.json", {cache: "no-cache"}).then(function (r) { return r.json(); }).then(function (data) {
    data.packs.forEach(function (p) {
      var label = document.createElement("label");
      var input = document.createElement("input");
      input.type = "checkbox";
      input.value = p.id;
      input.checked = !!p.always;
      input.disabled = !!p.always;
      label.appendChild(input);
      label.appendChild(document.createTextNode(" " + p.label + " (" + Math.ceil(p.bytes / 1024) + " KB) "));
      var note = document.createElement("small");
      note.textContent = p.description || "";
      label.appendChild(note);
      list.appendChild(label);
    });
    box.querySelector(".lectkit-save").addEventListener("click", function () { save(data.packs); });
    box.querySelector(".lectkit-remove").addEventListener("click", function () {
      caches.delete(cacheName).then(function () { say("removed"); });
    });
  }, function () { say("failed"); });
})();
