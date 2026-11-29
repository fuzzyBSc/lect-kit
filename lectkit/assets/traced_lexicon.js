/* The traced lexicon: a list of lexemes drawn from the page's data block (#lkt-data), a
   screenful at a time, under a filter and a row of first letters. This script holds no
   words: every label is in the data, and a place arrives already written. */
(function () {
  "use strict";
  var src = document.getElementById("lkt-data");
  if (!src) return;
  var D = JSON.parse(src.textContent), W = D.w, seed = D.seed || null;
  var q = document.getElementById("lkt-q"), filters = document.getElementById("lkt-filters");
  var az = document.getElementById("lkt-az"), count = document.getElementById("lkt-count");
  var list = document.getElementById("lkt-list"), more = document.getElementById("lkt-more");
  var state = { letter: null, unseeded: false, shown: 0, found: [] }, timer = null;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null && text !== "") e.textContent = text;
    return e;
  }
  function add(parent) {
    for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]);
    return parent;
  }
  function fill(pattern, values) {
    return String(pattern || "").replace(/\{(\w+)\}/g, function (m, k) {
      return Object.prototype.hasOwnProperty.call(values, k) ? values[k] : m;
    });
  }
  function initial(row) { return row[1].charAt(0).toLowerCase(); }
  function row(dl, label, value) {
    if (!label || !value) return;
    add(dl, el("dt", "", label), typeof value === "string" ? el("dd", "", value) : value);
  }

  /* ── one lexeme ── */
  function places(r) {
    var ul = el("ul", "lkt-where");
    r[6].forEach(function (source) {
      var li = el("li");
      source[0].forEach(function (place, i) {
        if (i) li.appendChild(document.createTextNode("; "));
        li.appendChild(document.createTextNode(place[0]));
        place[1].forEach(function (form, j) {
          li.appendChild(document.createTextNode(j ? ", " : " ("));
          li.appendChild(el("i", "", form));
        });
        if (place[1].length) li.appendChild(document.createTextNode(")"));
      });
      if (source[1] && W.more_places) {
        li.appendChild(document.createTextNode("; " + fill(W.more_places, { n: source[1] })));
      }
      ul.appendChild(li);
    });
    return add(el("dd"), ul);
  }
  function people(r) {
    var pattern = r[7].length === 1 ? W.people_one : W.people_many;
    if (!r[7].length || !pattern) return null;
    var dd = el("dd"), parts = String(pattern).split("{names}");
    dd.appendChild(document.createTextNode(parts[0]));
    r[7].forEach(function (s, i) {
      if (i) dd.appendChild(document.createTextNode(", "));
      var span = el("span");
      span.innerHTML = D.speakers[s];
      dd.appendChild(span);
    });
    if (parts.length > 1) dd.appendChild(document.createTextNode(parts.slice(1).join("{names}")));
    return dd;
  }
  function seeded(r) {
    if (!seed) return null;
    var dd = el("dd"), text = r[8] ? seed.present : seed.absent;
    if (!text) return null;
    dd.appendChild(el("span", "lkt-seed", text));
    if (r[8] && seed.url && seed.link) {
      var a = el("a", "", seed.link);
      a.href = fill(seed.url, {
        ref: encodeURIComponent(r[8] === 1 ? "" : r[8]),
        initial: encodeURIComponent(initial(r)), headword: encodeURIComponent(r[1])
      });
      dd.appendChild(document.createTextNode(" "));
      dd.appendChild(a);
    }
    return dd;
  }
  function entry(r) {
    var art = el("article", "lkt-lx"), dl = el("dl");
    art.id = "lx-" + r[0];
    add(art, add(el("h3", "", r[1]), r[2] ? el("span", "lkt-pos", r[2]) : null), dl);
    row(dl, W.gloss, r[3]);
    if (r[4].length) row(dl, W.senses, r[4].join("; "));
    var trace = D.kinds[r[5]];
    if (W.trace_counts) trace += "; " + fill(W.trace_counts, { documents: r[9], tokens: r[10] });
    row(dl, W.traces, trace);
    row(dl, W.where, places(r));
    row(dl, W.people, people(r));
    row(dl, W.seed, seeded(r));
    return art;
  }

  /* ── the list ── */
  function draw() {
    var end = Math.min(state.found.length, state.shown + D.page), frag = document.createDocumentFragment();
    for (var i = state.shown; i < end; i++) frag.appendChild(entry(state.found[i]));
    list.appendChild(frag);
    state.shown = end;
    more.hidden = end >= state.found.length;
    more.textContent = fill(W.more, { n: state.found.length - end });
  }
  function find() {
    var text = q.value.trim().toLowerCase();
    state.found = D.lex.filter(function (r) {
      if (state.unseeded && r[8]) return false;
      if (text) return (r[1] + " " + r[3] + " " + r[4].join(" ")).toLowerCase().indexOf(text) >= 0;
      return state.letter === null || initial(r) === state.letter;
    });
    state.shown = 0;
    list.textContent = "";
    count.textContent = fill(W.count, { n: state.found.length });
    draw();
  }
  function letters() {
    var seen = [];
    D.lex.forEach(function (r) { if (seen.indexOf(initial(r)) < 0) seen.push(initial(r)); });
    var all = W.all ? [[null, W.all]] : [];
    all.concat(seen.map(function (c) { return [c, c]; })).forEach(function (o) {
      var b = el("button", "lkt-letter", o[1]);
      b.type = "button";
      b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", function () {
        state.letter = o[0];
        q.value = "";
        Array.prototype.forEach.call(az.querySelectorAll("button"), function (x) {
          x.setAttribute("aria-pressed", x === b ? "true" : "false");
        });
        find();
      });
      az.appendChild(b);
    });
    var first = az.querySelector("button");
    if (first) {
      first.setAttribute("aria-pressed", "true");
      state.letter = W.all ? null : seen[0];
    }
  }
  function unseededBox() {
    if (!seed || !W.only_unseeded) return;
    var n = D.lex.filter(function (r) { return !r[8]; }).length;
    var box = el("input"), label = el("label", "lkt-check");
    box.type = "checkbox";
    box.id = "lkt-unseeded";
    box.addEventListener("change", function () { state.unseeded = box.checked; find(); });
    add(label, box, document.createTextNode(" " + fill(W.only_unseeded, { n: n })));
    filters.appendChild(label);
  }
  function fromHash() {
    var id = decodeURIComponent(location.hash.replace(/^#lx-/, ""));
    if (!id || id === location.hash) return;
    for (var i = 0; i < D.lex.length; i++) {
      if (D.lex[i][0] === id) {
        state.found = [D.lex[i]];
        state.shown = 0;
        list.textContent = "";
        count.textContent = fill(W.count, { n: 1 });
        draw();
        return;
      }
    }
  }

  q.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(find, 120);
  });
  more.addEventListener("click", draw);
  window.addEventListener("hashchange", fromHash);
  letters();
  unseededBox();
  find();
  fromHash();
})();
