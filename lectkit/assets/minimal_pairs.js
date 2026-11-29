/* The minimal pairs listening drill (features/page_minimal_pairs.feature).

   A round shows two words that differ in one sound, plays one of them without saying
   which, and asks which it was. Each word and every sentence shown comes from the page's
   data block (#lkm-data); this script holds no word and no wording. The sound is the
   site's own synthesis (window.LKSound, assets/lk_sound.js): the two words shown are
   marked (lang, data-syl) so a click plays them as any marked word, and the word to pick
   is played from its entry alone, so it is nowhere in the page until the pick. Nothing is
   counted and nothing is kept. Until the sound is ready the drill stays hidden, and the
   page is the list of pairs under it. Where the data's wording has `slow` and the site's
   sound can play slowly (LKSound.slow), a second button plays the word slowly. */
(function () {
  "use strict";
  var src = document.getElementById("lkm-data"), host = document.getElementById("lkm-drill");
  if (!src || !host) return;
  var D = JSON.parse(src.textContent), W = D.w;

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
  function button(text, cls, fn) {
    var b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", fn);
    return b;
  }

  var chosen = "", round = el("div", "lkm-round"), picker = el("fieldset", "lkm-pick");
  function pool() {
    return D.pairs.filter(function (p) { return chosen === "" || String(p[0]) === chosen; });
  }
  function choice(value, text) {
    var label = el("label"), input = el("input");
    input.type = "radio";
    input.name = "lkm-contrast";
    input.value = value;
    input.checked = value === chosen;
    input.addEventListener("change", function () { chosen = value; next(); });
    return add(label, input, document.createTextNode(" " + text));
  }
  function wordBox(w, label) {
    var form = el("span", "lkm-form", w.f);
    form.setAttribute("lang", w.l);
    form.setAttribute("data-syl", w.s);
    var box = add(el("div", "lkm-word"), el("span", "lkm-ab", label + " "), form);
    w.n.forEach(function (line) { box.appendChild(el("span", "lkm-sense", line)); });
    return box;
  }
  function next() {
    var from = pool();
    round.textContent = "";
    if (!from.length) { round.appendChild(el("p", "", W.none)); return; }
    var p = from[Math.floor(Math.random() * from.length)];
    var opts = Math.random() < 0.5 ? [D.words[p[1]], D.words[p[2]]] : [D.words[p[2]], D.words[p[1]]];
    var x = opts[Math.random() < 0.5 ? 0 : 1];
    var chip = el("span", "lkm-x", W.hidden), result = el("p", "lkm-result"), picks = [];
    chip.setAttribute("aria-hidden", "true");
    result.setAttribute("aria-live", "polite");
    var again = button(W.next, "lkm-next", next);
    function pick(w) {
      picks.forEach(function (b) { b.disabled = true; });
      result.textContent = fill(w === x ? W.right : W.wrong, { form: x.f });
      chip.textContent = x.f;
      again.focus();
    }
    opts.forEach(function (w) { picks.push(button(fill(W.pick, { form: w.f }), "", function () { pick(w); })); });
    add(round,
        el("p", "note", fill(W.round_note, { title: D.contrasts[p[0]][1] })),
        add(el("div", "lkm-pair"), wordBox(opts[0], W.a), wordBox(opts[1], W.b)),
        add(el("div", "lkm-row"), el("span", "", W.which + " "), chip,
            button(W.play, "lkm-play", function () { window.LKSound.play(x.s); }),
            W.slow && window.LKSound.slow ? button(W.slow, "lkm-slow", function () { window.LKSound.play(x.s, { slow: true }); }) : null),
        add.apply(null, [el("div", "lkm-row")].concat(picks)),
        result, add(el("div", "lkm-row"), again));
  }

  add(picker, el("legend", "", W.choose), choice("", fill(W.all, { n: D.pairs.length })));
  D.contrasts.forEach(function (c, i) {
    var n = D.pairs.filter(function (p) { return p[0] === i; }).length;
    if (n) picker.appendChild(choice(String(i), fill(W.contrast, { title: c[1], n: n })));
  });
  add(host, el("p", "note lkm-statement", W.statement), picker, round);

  /* The sound's scripts are deferred, so they have run by the time the document is parsed. */
  function start() {
    var sound = window.LKSound;
    if (!sound || !sound.ready) return;
    sound.ready.then(function (ok) {
      if (!ok) return;
      host.hidden = false;
      next();
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
