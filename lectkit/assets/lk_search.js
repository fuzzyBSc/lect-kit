/* The landing page's search box. Its mount (.lectkit-search) names a JSON list of entries the
   site holds and says, in attributes, which field is an entry's title, which fields are
   searched and which are shown, the address of an entry ("{id}" is its id), how both
   sides are folded before they are compared, and every word shown. Where the mount also
   names an index of the site's own pages (data-site, written by lectkit/shell.py: each
   entry {g: group, t: title, u: address, h: [[heading, anchor]], l: a line searched and
   shown, w: a line shown, e: edition}), the results are grouped under the headings the
   mount gives (data-heading for the list's, data-kinds for the site's groups), at most
   data-each in a group, and a chapter of an edition other than the one the reader chose
   (the header's data-lectkit-edition) is not offered. The files are fetched the first time the
   box is used, never as the page loads. This script holds no words, no field names and
   no spelling rules, and keeps nothing. */
(function () {
  "use strict";
  var root = document.querySelector(".lectkit-search");
  if (!root) return;
  var input = root.querySelector("input"), list = root.querySelector(".lectkit-results"), status = root.querySelector(".lectkit-status");
  function attr(name) { return root.getAttribute("data-" + name) || ""; }
  function parsed(name) { try { return JSON.parse(attr(name) || "[]") || []; } catch (e) { return []; } }
  var titleField = attr("title"), searched = parsed("search"), shown = parsed("show"), max = Number(attr("max")) || 20;
  var kinds = parsed("kinds"), each = Number(attr("each")) || max, grouped = !!attr("site");
  var folds = parsed("fold").map(function (f) {
    try { return [new RegExp(f[0], "g"), f[1] == null ? "" : String(f[1])]; } catch (e) { return null; }
  }).filter(function (f) { return f; });
  function fold(s) {
    var out = String(s == null ? "" : s).toLowerCase();
    folds.forEach(function (f) { out = out.replace(f[0], f[1]); });
    return out;
  }
  function texts(v) { return v == null ? [] : [].concat(v).map(function (x) { return typeof x === "object" && x ? Object.keys(x).map(function (k) { return x[k]; }).join(" ") : String(x); }); }

  var entries = null, site = null, loading = null, failed = false;
  function fetched(url) {
    return fetch(url).then(function (r) {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    });
  }
  function load() {
    if ((entries || !attr("index")) && (site || !grouped)) return Promise.resolve();
    if (loading) return loading;
    status.textContent = attr("loading");
    failed = false;
    var dict = entries || !attr("index") ? Promise.resolve() : fetched(attr("index")).then(function (doc) {
      entries = (Array.isArray(doc) ? doc : []).map(function (e) {
        return { e: e, title: fold(e[titleField]), rest: searched.map(function (f) { return texts(e[f]).map(fold); }) };
      });
    }).catch(function () { failed = true; });
    var own = site || !grouped ? Promise.resolve() : fetched(attr("site")).then(function (doc) {
      site = (Array.isArray(doc) ? doc : []).map(function (e) {
        return { e: e, title: fold(e.t), heads: (e.h || []).map(function (h) { return fold(h[0]); }), line: fold(e.l) };
      });
    }).catch(function () { failed = true; });
    loading = Promise.all([dict, own]).then(function () {
      loading = null;
      status.textContent = failed ? attr("failed") : "";
    });
    return loading;
  }
  /* The lower the better: the title itself, a title that starts with it, then each
     searched field in the order the page names them. */
  function rank(x, q) {
    if (x.title === q) return 0;
    if (x.title.indexOf(q) === 0) return 1;
    for (var i = 0; i < x.rest.length; i++) {
      for (var k = 0; k < x.rest[i].length; k++) if (x.rest[i][k].indexOf(q) >= 0) return 2 + i;
    }
    return -1;
  }
  /* A site entry: the title itself, one that starts with it, one that holds it, a line
     that is it, a heading that holds it (whose number is kept, to link to it), then a line
     that holds it. */
  function siteRank(x, q) {
    if (x.title === q) return [0];
    if (x.title.indexOf(q) === 0) return [1];
    if (x.title.indexOf(q) >= 0) return [2];
    if (x.line === q) return [3];
    for (var i = 0; i < x.heads.length; i++) if (x.heads[i].indexOf(q) >= 0) return [4, i];
    if (x.line && x.line.indexOf(q) >= 0) return [5];
    return null;
  }
  function item(href, title, more) {
    var li = document.createElement("li"), a = document.createElement("a");
    a.href = href;
    a.textContent = title;
    li.appendChild(a);
    more.forEach(function (text) {
      if (!text) return;
      var s = document.createElement("span");
      s.textContent = text;
      li.appendChild(s);
    });
    return li;
  }
  function dictItem(e) {
    return item(attr("link").split("{id}").join(encodeURIComponent(e.id)), texts(e[titleField]).join(" "),
                shown.map(function (name) { return texts(e[name]).join(", "); }));
  }
  function group(heading, items) {
    var li = document.createElement("li"), p = document.createElement("p"), ul = document.createElement("ul");
    li.className = "lectkit-kind";
    p.textContent = heading;
    li.appendChild(p);
    items.forEach(function (x) { ul.appendChild(x); });
    li.appendChild(ul);
    list.appendChild(li);
  }
  function run() {
    var q = fold(input.value.trim());
    list.textContent = "";
    if (!q || (!entries && !site)) { if (!loading) status.textContent = failed && q ? attr("failed") : ""; return; }
    var found = [];
    (entries || []).forEach(function (x, n) {
      var r = rank(x, q);
      if (r >= 0) found.push([r, n, x.e]);
    });
    found.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
    var total = found.length;
    if (!grouped) {
      found.slice(0, max).forEach(function (f) { list.appendChild(dictItem(f[2])); });
    } else {
      if (found.length) group(attr("heading"), found.slice(0, max).map(function (f) { return dictItem(f[2]); }));
      var chosen = document.documentElement.getAttribute("data-lectkit-edition"), byGroup = kinds.map(function () { return []; });
      (site || []).forEach(function (x, n) {
        if (chosen && x.e.e && x.e.e !== chosen) return;
        var r = siteRank(x, q);
        if (r && byGroup[x.e.g]) byGroup[x.e.g].push([r, n, x.e]);
      });
      byGroup.forEach(function (hits, g) {
        if (!hits.length) return;
        total += hits.length;
        hits.sort(function (a, b) { return a[0][0] - b[0][0] || a[1] - b[1]; });
        group(kinds[g], hits.slice(0, each).map(function (h) {
          var e = h[2], head = h[0][0] === 4 ? e.h[h[0][1]] : null;
          return head ? item(e.u + "#" + head[1], head[0], [e.t, e.w]) : item(e.u, e.t, [e.l, e.w]);
        }));
      });
    }
    status.textContent = failed ? attr("failed") : (total ? "" : attr("none"));
    root.setAttribute("data-found", String(total));
  }
  input.addEventListener("focus", load);
  input.addEventListener("input", function () { load().then(run); });
})();
