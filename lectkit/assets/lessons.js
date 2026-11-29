/* The sample lessons: a list of lessons, and the chosen lesson one drill at a time.
   Everything shown comes from the page's data block (#lkl-data). This script holds no
   words and writes no sentence: the drills arrive made, and a recorded sentence or cell
   arrives as its finished citation block (the same block a guide page prints), which is
   inserted as it is. What a drill asks (the line, its words as tiles) is the drill's own. */
(function () {
  "use strict";
  var src = document.getElementById("lkl-data"), app = document.getElementById("lkl-app");
  if (!src || !app) return;
  var D = JSON.parse(src.textContent), W = D.w;
  var S = { lesson: -1, step: 0, checked: false, sel: null, built: [] }, done = {};

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null && text !== "") e.textContent = text;
    return e;
  }
  function add(parent) {
    for (var i = 1; i < arguments.length; i++) {
      var c = arguments[i];
      if (Array.isArray(c)) c.forEach(function (x) { if (x) parent.appendChild(x); });
      else if (c) parent.appendChild(c);
    }
    return parent;
  }
  function button(cls, text, on) {
    var b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", on);
    return b;
  }
  function fill(pattern, values) {
    return String(pattern || "").replace(/\{(\w+)\}/g, function (m, k) {
      return Object.prototype.hasOwnProperty.call(values, k) ? values[k] : m;
    });
  }
  function norm(text) { return String(text).toLowerCase().replace(/[^\p{L}\p{N} ]/gu, ""); }
  function go(change) {
    for (var k in change) S[k] = change[k];
    draw();
  }
  function fresh(lesson, step) { return { lesson: lesson, step: step, checked: false, sel: null, built: [] }; }

  /* A citation block as the render made it: its own element, nothing round it. */
  function cited(markup) {
    var t = document.createElement("template");
    t.innerHTML = markup || "";
    return t.content.firstElementChild;
  }

  /* ── the list ── */
  function home() {
    var list = el("ul", "lkl-lessons");
    D.lessons.forEach(function (l, i) {
      var b = button("lkl-lesson", "", function () { go(fresh(i, 0)); });
      add(b, el("b", "", l.title), el("span", "", l.subtitle), done[i] && W.done ? el("em", "", W.done) : null);
      list.appendChild(add(el("li"), b));
    });
    return [list];
  }

  /* ── the drills ── */
  function read(e, l) {
    var s = l.sentences[e.s], out = [];
    if (e.s === 0) out.push(el("h2", "", l.subtitle || l.title), l.intro ? el("p", "", l.intro) : null);
    out.push(cited(s.block));
    if (s.words.length) {
      out.push(add(el("ul", "lkl-words"), s.words.map(function (w) {
        return add(el("li"), el("b", "", w[0]), el("span", "", w[1]));
      })));
    }
    return out;
  }
  function right(e) {
    if (e.type === "build") return norm(S.built.map(function (b) { return b.t; }).join(" ")) === norm(e.answer.join(" "));
    return S.sel === e.answer;
  }
  function feedback(e, answer) {
    var ok = right(e);
    return el("div", "lkl-feedback " + (ok ? "lkl-good" : "lkl-bad"), ok ? W.right : fill(W.wrong, { answer: answer }));
  }
  function choice(e, l) {
    var out = [];
    if (e.type === "meaning") {
      out.push(el("p", "lkl-prompt", W.meaning_prompt), el("div", "lkl-show", l.sentences[e.s].text));
    } else if (e.type === "word") {
      var s = l.sentences[e.s], box = el("div", "lkl-show");
      s.tokens.forEach(function (t, i) {
        box.appendChild(norm(t) === norm(e.word) ? el("u", "", t) : document.createTextNode(t));
        if (i < s.tokens.length - 1) box.appendChild(document.createTextNode(" "));
      });
      out.push(el("p", "lkl-prompt", W.word_prompt), box);
    } else {
      var r = l.paradigm.rows[e.row];
      out.push(el("p", "lkl-prompt", fill(W.form_prompt, { headword: r.hw, gloss: r.gloss, label: l.paradigm.label })));
    }
    out.push(add(el("div", "lkl-opts"), e.options.map(function (o, i) {
      var b = button("lkl-opt", o, function () { if (!S.checked) go({ sel: i }); });
      b.setAttribute("aria-pressed", String(S.sel === i));
      if (S.checked && i === e.answer) b.className += " lkl-good";
      else if (S.checked && i === S.sel) b.className += " lkl-bad";
      return b;
    })));
    if (S.checked) out.push(feedback(e, e.options[e.answer]));
    return out;
  }
  function build(e, l) {
    var s = l.sentences[e.s], used = S.built.map(function (b) { return b.i; });
    return [
      el("p", "lkl-prompt", fill(W.build_prompt, { gloss: s.gloss })),
      add(el("div", "lkl-slots"), S.built.map(function (b, j) {
        return button("lkl-tile", b.t, function () {
          if (!S.checked) go({ built: S.built.filter(function (_, k) { return k !== j; }) });
        });
      })),
      add(el("div", "lkl-tiles"), e.tiles.map(function (t, i) {
        var b = button("lkl-tile", t, function () {
          if (!S.checked && used.indexOf(i) < 0) go({ built: S.built.concat([{ i: i, t: t }]) });
        });
        b.disabled = used.indexOf(i) >= 0;
        return b;
      })),
      S.checked ? feedback(e, s.text) : null,
      S.checked ? cited(s.block) : null
    ];
  }
  function table(e, l) {
    var head = add(el("tr"), el("th", "", W.table_heading || ""), D.lects.map(function (n) { return el("th", "", n); }));
    var body = l.paradigm.rows.map(function (r) {
      return add(el("tr"), add(el("td"), el("b", "", r.hw), el("small", "", r.gloss)), r.cells.map(function (c) {
        if (!c) return el("td", "", W.no_cell || "");
        var td = add(el("td"), el("b", "", c[0]),
          el("span", "lkl-badge" + (c[1] === D.recorded ? " lkl-rec" : ""), D.statuses[c[1]] || c[1]));
        return add(td, c[2] ? cited(c[2]) : null);
      }));
    });
    return [el("h2", "", l.subtitle || l.title), l.intro ? el("p", "", l.intro) : null,
      add(el("div", "scroll"), add(el("table", "lkl-table"), add(el("thead"), head), add(el("tbody"), body))),
      W.table_note ? el("p", "note", W.table_note) : null];
  }

  function lesson() {
    var l = D.lessons[S.lesson], total = l.exercises.length;
    if (S.step >= total) {
      done[S.lesson] = 1;
      return [add(el("div", "lkl-done"), el("h2", "", l.title), el("p", "", W.finished),
        button("lkl-primary", W.back, function () { go(fresh(-1, 0)); }))];
    }
    var e = l.exercises[S.step], info = e.type === "read" || e.type === "table";
    var body = { read: read, meaning: choice, word: choice, form: choice, build: build, table: table }[e.type](e, l);
    var ready = info || (e.type === "build" ? S.built.length > 0 : S.sel !== null);
    var main = button("lkl-primary", info || S.checked ? W["continue"] : W.check, function () {
      if (!info && !S.checked) go({ checked: true });
      else go(fresh(S.lesson, S.step + 1));
    });
    main.disabled = !ready;
    var bar = add(el("div", "lkl-bar"), button("lkl-close", W.close || W.back, function () { go(fresh(-1, 0)); }),
      add(el("div", "lkl-progress"), l.exercises.map(function (_, i) { return el("i", i <= S.step ? "lkl-on" : ""); })));
    return [bar].concat(body, [add(el("p", "lkl-foot"), main)]);
  }
  function draw() {
    app.textContent = "";
    add(app, S.lesson < 0 ? home() : lesson());
  }
  draw();
})();
