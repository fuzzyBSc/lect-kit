/* Practice in a chapter. The page marks each answer fold that has an item
   (details[data-lkq]) and carries one mount (.lkq) naming the chapter's item file and the
   orthography file. This script puts a question's controls above its fold, checks an
   answer by matching key, says where the answer came from, and keeps a reader's progress
   in their own browser when it can. It holds no words and no spelling system: every word
   it shows is the item file's `w`, and the graphemes are the orthography file's.

   Wording keys read from `w`: choose, build, form, check, clear, show, right, wrong,
   divided, other_lect ("{lect}"), progress ("{right}", "{total}"), recorded_only,
   answer_label, sources {recorded, built, constructed}, placings {placing: words}.

   Two further groups stand in the practice section, each under its own wording. At its
   head, the file's `record` items: the chapter's recorded lines asked as a set
   (record_heading, record_note, record_lect "{lect}"). At its end: the file's `earlier` names the
   chapters before this one: up to `max` items this browser holds as missed there are
   fetched from those chapters' own files and asked again (earlier_heading, earlier_note,
   earlier_from "{title}"). An item asked away from its question shows the line it asks
   the meaning of, or the gloss it asks the line for. What was missed is read from, and
   written to, this browser's storage only; where storage is refused there is no such
   group and nothing else changes. Where the file has a `schedule` (numbers of days), a
   missed item has a review kept beside the progress (under the storage key with
   ":review" after it): it comes back once it is due, the longest overdue first; the
   first answer there moves it to the next number, or back to the first, and after the
   last it is kept as right.

   Where the file has `print` and the wording has `print`, a button opens a sheet of the
   chapter's practice in place of the page: the title, the recorded set, then each
   question in its own words with a choice's options, a build's tiles or a line to write
   on, and no answer; where `print.key` is set, the answers after it on a page of their
   own (print_key, print_key_note), each with where it came from. Wording: print,
   print_go, print_back, print_key, print_key_note. The page's print stylesheet leaves the controls off paper.

   A recorded item carries its unit's citation block (`block`), made by the render as a
   guide's citing block is. The engine inserts it as it is: under the item once answered,
   or, for a line asked in a group, in a fold (how), and in the printed key. It puts no
   element, class or style of its own round or in the block, and where the item's own
   answer fold already shows a citation block it adds none.

   Where the file has `groups`, lectkit/assets/chapter_groups.js adds what a room of
   people uses; it draws its items through this script in hold mode, where a pick is a
   suggestion, nothing is judged and nothing is kept.

   The placement check. A contents page carries one mount (.lkq-placement) naming an
   edition's steps file: {w, steps: [{item, start, stop}], after}, each of start, stop and
   after a [file stem, title, link]. The steps are asked in order. At the first the reader
   doesn't get right, or passes, the check names the chapter that step starts at; after
   them all, the chapter after the last. It keeps nothing and counts nothing. Wording:
   place_intro, place_step ("{n}", "{total}"), place_unsure, place_start ("{title}"),
   place_all ("{title}"), place_done, place_again. */
(function () {
  "use strict";

  /* The style sits beside this script. Nothing it styles exists until the script runs. */
  (function () {
    var me = document.currentScript, link = document.createElement("link");
    if (!me || !me.src) return;
    link.rel = "stylesheet";
    link.href = me.src.replace(/[.]js([?#].*)?$/, ".css");
    document.head.appendChild(link);
  })();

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
  function button(cls, text, on) {
    var b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", on);
    return b;
  }

  /* ── matching keys, computed as lectkit/matching.py computes them ── */
  function keyer(o) {
    var fold = o.fold || {};
    var foldCase = fold.case !== false, foldMarks = fold.marks !== false;
    var brk = o.break_marker || "";
    function folded(s) {
      var out = "";
      Array.from(String(s)).forEach(function (c) {
        if (foldMarks) {
          var base = Array.from(c.normalize("NFD"))[0];
          if (base && !/^\p{M}$/u.test(base)) c = base;
        }
        out += foldCase ? c.toLowerCase() : c;
      });
      return out;
    }
    var graphemes = {}, byFirst = {}, longest = 1;
    (o.graphemes || []).map(folded).forEach(function (g) { if (g) graphemes[g] = true; });
    Object.keys(graphemes).sort(function (a, b) {
      return b.length - a.length || (a < b ? -1 : a > b ? 1 : 0);
    }).forEach(function (g) {
      var first = String.fromCodePoint(g.codePointAt(0));
      (byFirst[first] = byFirst[first] || []).push(g);
      if (g.length > longest) longest = g.length;
    });
    var markers = (o.segment_markers || []).filter(function (m) { return m && m !== brk; });

    function tokens(piece) {
      var out = [], i = 0;
      while (i < piece.length) {
        if (brk && piece.startsWith(brk, i)) { i += brk.length; continue; }
        var ch = String.fromCodePoint(piece.codePointAt(i)), g = ch, list = byFirst[ch] || [];
        for (var n = 0; n < list.length; n++) if (piece.startsWith(list[n], i)) { g = list[n]; break; }
        out.push(g);
        i += g.length;
      }
      return out;
    }
    function split(written) {
      var w = folded(written), out = [];
      markers.forEach(function (m) { w = w.split(m).join("\u0000"); });
      w.split("\u0000").forEach(function (piece) { out = out.concat(tokens(piece)); });
      if (!out.length) return null;
      for (var i = 0; i < out.length; i++) if (!graphemes[out[i]]) return null;
      return out;
    }
    function fuses(tail, g) {
      var rest = g;
      for (var i = tail.length - 1; i >= 0; i--) {
        rest = tail[i] + rest;
        var reach = rest.length - g.length;
        if (reach >= longest) break;
        var list = byFirst[String.fromCodePoint(rest.codePointAt(0))] || [];
        for (var n = 0; n < list.length; n++) {
          if (list[n].length > reach && rest.startsWith(list[n])) return true;
        }
      }
      return false;
    }
    function key(written) {
      var gs = split(written);
      if (gs === null) return null;
      var parts = [], run = [];
      gs.forEach(function (g) {
        if (run.length && fuses(run.slice(-longest), g)) { parts.push(brk); run = []; }
        parts.push(g);
        run.push(g);
      });
      return parts.join("");
    }
    function words(text) {
      return String(text || "").split(/\s+/).map(function (p) {
        return p.replace(/^[^\p{L}\p{N}_]+|[^\p{L}\p{N}_]+$/gu, "");
      }).filter(function (p) { return p; });
    }
    function lineKeys(text) {
      return words(text).map(function (w) { var k = key(w); return k === null ? (o.unkeyed || "") + folded(w) : k; });
    }
    return { key: key, lineKeys: lineKeys, fold: folded };
  }
  window.lkPractice = window.lkPractice || {};
  window.lkPractice.keyer = keyer;

  /* ── what an answer comes to ── */
  function same(a, b) {
    if (a.length !== b.length) return false;
    for (var i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
    return true;
  }
  function judge(item, keys) {
    var i, answers = item.answers || [], also = item.also || [];
    for (i = 0; i < answers.length; i++) if (same(answers[i].keys, keys)) return { how: "right" };
    for (i = 0; i < answers.length; i++) {
      if (answers[i].keys.join("") === keys.join("")) return { how: "divided" };
    }
    for (i = 0; i < also.length; i++) if (same(also[i].keys, keys)) return { how: "other", lect: also[i].lect };
    return { how: "wrong" };
  }

  /* ── reviews of missed items, spaced by the store's numbers of days ── */
  var DAY = 86400000;
  function reviews(name, days) {
    var all = {}, on = !!(name && days && days.length);
    if (on) {
      try { all = JSON.parse(window.localStorage.getItem(name + ":review") || "{}") || {}; } catch (e) { all = {}; }
      if (typeof all !== "object") all = {};
    }
    function put(chapter, id, value) {
      if (value) (all[chapter] = all[chapter] || {})[id] = value;
      else if (all[chapter]) delete all[chapter][id];
      try { window.localStorage.setItem(name + ":review", JSON.stringify(all)); } catch (e) { /* not kept */ }
    }
    function at(step) { return Date.now() + Number(days[step]) * DAY; }
    return {
      on: on,
      /* when it is due: a review with no date is due now */
      due: function (chapter, id) { var r = (all[chapter] || {})[id]; return r && typeof r[1] === "number" ? r[1] : 0; },
      missed: function (chapter, id) { if (on && !(all[chapter] || {})[id]) put(chapter, id, [0, at(0)]); },
      known: function (chapter, id) { if (on && (all[chapter] || {})[id]) put(chapter, id, null); },
      again: function (chapter, id) { put(chapter, id, [0, at(0)]); },
      /* true where that was the last step */
      right: function (chapter, id) {
        var r = (all[chapter] || {})[id], step = (r && typeof r[0] === "number" ? r[0] : 0) + 1;
        if (step >= days.length) { put(chapter, id, null); return true; }
        put(chapter, id, [step, at(step)]);
        return false;
      }
    };
  }

  /* ── progress, in this browser only ── */
  function store(name) {
    var all = {};
    function read() {
      try { all = JSON.parse(window.localStorage.getItem(name) || "{}") || {}; } catch (e) { all = {}; }
      if (typeof all !== "object") all = {};
    }
    if (name) read();
    return {
      get: function (chapter) { return all[chapter] || {}; },
      set: function (chapter, id, value) {
        (all[chapter] = all[chapter] || {})[id] = value;
        if (!name) return;
        try { window.localStorage.setItem(name, JSON.stringify(all)); } catch (e) { /* not kept */ }
      }
    };
  }

  function linked(pattern, title, href) {
    var cut = String(pattern || "{title}").split("{title}"), a = el("a", "", title), p = el("p");
    a.href = href;
    return add(p, document.createTextNode(cut[0]), a, document.createTextNode(cut.slice(1).join("{title}")));
  }

  /* What every use of the items shares: the wording, the keys, this browser's progress
     and an item's controls. */
  function session(root, data, orthography) {
    var W = data.w || {}, K = keyer(orthography), kept = store(root.getAttribute("data-key"));
    var spaced = reviews(root.getAttribute("data-key"), data.schedule), prompts = {};
    var done = kept.get(data.chapter), widgets = [], summary = el("p", "lkq-progress");

    function tally() {
      var right = 0, total = 0;
      (data.items || []).concat(W.record_heading ? data.record || [] : []).forEach(function (it) {
        total++;
        if (done[it.id] === "r") right++;
      });
      summary.textContent = fill(W.progress, { right: right, total: total });
    }
    function record(item, value) {
      if (done[item.id] === "r" && value !== "r") return;
      done[item.id] = value;
      kept.set(data.chapter, item.id, value);
      if (value === "w") spaced.missed(data.chapter, item.id); else spaced.known(data.chapter, item.id);
      tally();
    }
    function sourceLine(item) {
      var p = el("p", "lkq-source lkq-" + item.source, (W.sources || {})[item.source] || "");
      if (item.words) {
        var names = W.placings || {};
        add(p, el("span", "lkq-words", " " + item.words.map(function (w) {
          return w[0] + " " + (names[w[1]] || w[1]);
        }).join("; ")));
      }
      return p;
    }

    /* A recorded item's citation block as the render made it: its own element. */
    function said(item) {
      if (!item.block) return null;
      var t = document.createElement("template");
      t.innerHTML = item.block;
      return t.content.firstElementChild;
    }
    /* How we know a recorded line: its citation block, in a fold. */
    function how(item) {
      return add(el("details", "lkq-how"), el("summary", "", W.how), said(item));
    }

    /* An item's controls: above its fold, or (with no fold) in `host` under what it asks
       about. In the mode "hold" a pick is a suggestion: nothing is checked, and the answer
       is shown only by the box's own lkShow. In the mode "place" an answer in another
       lect is right. */
    function widget(fold, item, host, onResult, mode) {
      var box = el("div", "lkq-item lkq-" + item.type), out = el("p", "lkq-said");
      var controls = el("div", "lkq-controls");
      out.setAttribute("aria-live", "polite");
      box.setAttribute("data-source", item.source);
      box.setAttribute("data-id", item.id);
      var shown = false, reveal = null;

      function finish(value) {
        if (onResult) onResult(value); else record(item, value);
        var folded = !fold && item.source === "recorded" && !!W.how;
        var there = fold && fold.querySelector(".cited");        /* the answer fold is the block itself */
        if (!shown) { shown = true; add(box, sourceLine(item), folded ? how(item) : there ? null : said(item)); }
        if (fold) fold.open = true;
        box.classList.add("lkq-done");
        Array.prototype.forEach.call(controls.querySelectorAll("button,input"), function (c) { c.disabled = true; });
        if (reveal) reveal.hidden = true;
      }
      function say(result) {
        box.setAttribute("data-result", result.how);
        if (result.how === "right" || (result.how === "other" && mode === "place")) {
          out.textContent = W.right || "";
          finish("r");
          return;
        }
        out.textContent = result.how === "divided" ? (W.divided || "")
          : result.how === "other" ? fill(W.other_lect, { lect: result.lect }) : (W.wrong || "");
        if (result.how === "wrong") {
          if (onResult) onResult("w"); else record(item, "w");
          reveal.hidden = false;
        }
      }
      box.lkShow = function () {
        out.textContent = (W.answer_label ? W.answer_label + " " : "")
          + (item.type === "choose" ? item.options[item.right] : item.answers[0].text);
        box.setAttribute("data-result", "shown");
        finish("w");
      };
      reveal = button("lkq-show", W.show, box.lkShow);
      reveal.hidden = true;

      if (!fold) {
        var about = el("p", "lkq-about", item.type === "choose" ? item.answers[0].text : item.gloss);
        if (mode === "hold" && item.type === "choose") mark(about, item.mark);
        if (item.lect && W.record_lect) add(about, el("span", "lkq-lect", " " + fill(W.record_lect, { lect: item.lect })));
        box.appendChild(about);
      }
      if (item.type === "choose") {
        add(box, el("p", "lkq-ask", W.choose));
        item.options.forEach(function (text, n) {
          controls.appendChild(button("lkq-option", text, function (e) {
            if (mode === "hold") {
              var was = e.target.classList.contains("lkq-held");
              Array.prototype.forEach.call(controls.children, function (b) { b.classList.remove("lkq-held"); });
              if (!was) e.target.classList.add("lkq-held");
              return;
            }
            if (n === item.right) e.target.classList.add("lkq-picked");
            say({ how: n === item.right ? "right" : "wrong" });
          }));
        });
      } else if (item.type === "build") {
        var line = el("div", "lkq-line"), tray = el("div", "lkq-tray"), picked = [];
        var redraw = function () {
          line.textContent = "";
          picked.forEach(function (t, at) {
            line.appendChild(tileMark(button("lkq-tile lkq-placed", t.text, function () {
              t.source.disabled = false;
              picked.splice(at, 1);
              redraw();
            }), t.n));
          });
        };
        add(box, el("p", "lkq-ask", W.build));
        var tileMark = function (b, n) {
          if (mode === "hold" && item.mark && item.tile_marks) mark(b, [item.mark[0], item.tile_marks[n]]);
          return b;
        };
        item.tiles.forEach(function (text, n) {
          var b = button("lkq-tile", text, function () {
            b.disabled = true;
            picked.push({ text: text, source: b, n: n });
            redraw();
          });
          tray.appendChild(tileMark(b, n));
        });
        add(controls, line, tray, mode === "hold" ? null : button("lkq-check", W.check, function () {
          if (picked.length) say(judge(item, K.lineKeys(picked.map(function (t) { return t.text; }).join(" "))));
        }), button("lkq-clear", W.clear, function () {
          picked.forEach(function (t) { t.source.disabled = false; });
          picked = [];
          redraw();
        }));
      } else {
        var input = el("input", "lkq-input");
        input.type = "text";
        input.setAttribute("autocomplete", "off");
        input.setAttribute("autocapitalize", "off");
        input.setAttribute("spellcheck", "false");
        input.setAttribute("aria-label", W.form || "");
        var check = function () { if (input.value.trim() && mode !== "hold") say(judge(item, K.lineKeys(input.value))); };
        input.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); check(); } });
        add(box, el("p", "lkq-ask", W.form));
        add(controls, input, mode === "hold" ? null : button("lkq-check", W.check, check));
      }
      add(box, controls, out, reveal);
      if (!onResult && done[item.id] === "r") box.classList.add("lkq-before");
      if (fold) {
        fold.parentNode.insertBefore(box, fold);
        var asked = box.previousElementSibling;
        if (asked && asked.tagName !== "DETAILS" && !/(^|\s)lkq/.test(asked.className || "")) prompts[item.id] = asked;
      } else host.appendChild(box);
      widgets.push(box);
      return box;
    }
    return { W: W, K: K, kept: kept, done: done, widgets: widgets, summary: summary, tally: tally, widget: widget,
             el: el, add: add, button: button, fill: fill, mark: mark, spaced: spaced, prompts: prompts,
             sourceLine: sourceLine, said: said };
  }
  /* The site's marking of a drawn line of the lect ([language tag, syllables]), so the
     site's sound plays it as it plays a printed one. */
  function mark(node, m) {
    if (!m || !m[1]) return node;
    node.setAttribute("lang", m[0]);
    node.setAttribute("data-syl", m[1]);
    return node;
  }
  function askable(item) { return item.type === "choose" || !!item.gloss; }

  function start(root, data, orthography) {
    var S = session(root, data, orthography), W = S.W, kept = S.kept, widgets = S.widgets, widget = S.widget;
    var summary = S.summary, tally = S.tally, byId = {};
    (data.items || []).forEach(function (it) { byId[it.id] = it; });

    /* A group of the practice section: at its head, under the mount, or at its end, before
       the next heading of the section's own rank. */
    function group(cls, heading, note, atHead) {
      var head = root.previousElementSibling, end = root.nextElementSibling;
      while (head && !/^H[1-6]$/.test(head.tagName)) head = head.previousElementSibling;
      while (end && !(/^H[1-6]$/.test(end.tagName) && (!head || end.tagName <= head.tagName))) end = end.nextElementSibling;
      var box = add(el("div", "lkq-group " + cls), el("h3", "", heading), note ? el("p", "lkq-note", note) : null);
      root.parentNode.insertBefore(box, atHead ? root.nextSibling : end);
      return box;
    }
    function drawRecord() {
      var items = (data.record || []).filter(askable);
      if (!items.length || !W.record_heading) return;
      var box = group("lkq-record", W.record_heading, W.record_note, true);       /* recorded before built */
      items.forEach(function (it) { widget(null, it, box); });
    }
    /* Items this browser holds as missed in an earlier chapter, fetched from that chapter's own file. */
    function drawEarlier() {
      var E = data.earlier, want = [], files = {};
      if (!E || !W.earlier_heading || !root.getAttribute("data-key")) return;
      var spaced = S.spaced, now = Date.now();
      (E.chapters || []).forEach(function (c) {
        var was = kept.get(c[0]);
        Object.keys(was).forEach(function (id) {
          if (was[id] === "w" && (!spaced.on || spaced.due(c[0], id) <= now)) want.push([c, id, spaced.due(c[0], id)]);
        });
      });
      if (spaced.on) want.sort(function (a, b) { return a[2] - b[2]; });
      want = want.slice(0, E.max || 3);
      if (!want.length) return;
      var base = root.getAttribute("data-items").replace(/[^/]*$/, "");
      want.forEach(function (w) { files[w[0][0]] = null; });
      Promise.all(Object.keys(files).map(function (stem) {
        return fetch(base + stem + ".json").then(function (r) { return r.ok ? r.json() : null; })
          .then(function (doc) { files[stem] = doc; }, function () { files[stem] = null; });
      })).then(function () {
        var found = [];
        want.forEach(function (w) {
          var doc = files[w[0][0]], all = doc ? (doc.items || []).concat(doc.record || []) : [];
          all.forEach(function (it) { if (it.id === w[1] && askable(it)) found.push([w[0], it]); });
        });
        if (!found.length) return;
        var box = group("lkq-earlier", W.earlier_heading, W.earlier_note);
        found.forEach(function (f) {
          var c = f[0], from = linked(W.earlier_from, c[1], c[2]);
          from.className = "lkq-from";
          box.appendChild(from);
          var first = true;
          widget(null, f[1], box, function (value) {
            if (kept.get(c[0])[f[1].id] === "r") return;
            if (!spaced.on) { kept.set(c[0], f[1].id, value); return; }
            if (!first) return;               /* the first answer moves the review */
            first = false;
            if (value !== "r") spaced.again(c[0], f[1].id);
            else if (spaced.right(c[0], f[1].id)) kept.set(c[0], f[1].id, "r");
          });
        });
        root.setAttribute("data-earlier", String(found.length));
      });
    }

    Array.prototype.forEach.call(document.querySelectorAll("details[data-lkq]"), function (fold) {
      var item = byId[fold.getAttribute("data-lkq")];
      if (item) widget(fold, item);
    });
    /* The chapter's practice as a sheet to print, in place of the page; no answer is on it,
       and the key, where asked for, follows on a page of its own. */
    function printView() {
      var sheet = el("div", "lkq-sheet"), bar = el("div", "lkq-sheet-bar"), title = document.querySelector("h1");
      var opener = document.activeElement, scrolled = window.scrollY || 0;
      function close() {
        sheet.remove();
        document.documentElement.classList.remove("lkq-print");
        window.scrollTo(0, scrolled);
        if (opener && opener.focus) opener.focus();
      }
      add(bar, button("lkq-print-go", W.print_go, function () { window.print(); }),
          button("lkq-print-back", W.print_back, close));
      add(sheet, bar, title ? el("h1", "", title.textContent) : null);
      /* A question's own words and its label: the label its text starts with, or the
         number of the list item it is written as (shown before it), or none. */
      function words(prompt) {
        var from = /^(OL|UL)$/.test(prompt.tagName) && prompt.lastElementChild ? prompt.lastElementChild : null;
        if (!from) {
          var own = /^\s*(\(?[A-Za-z]?\d+[.)])/.exec(prompt.textContent || "");
          return { node: prompt.cloneNode(true), label: own ? own[1] : "", shown: !!own };
        }
        var p = el("p"), at = Array.prototype.indexOf.call(prompt.children, from);
        Array.prototype.forEach.call(from.childNodes, function (n) { p.appendChild(n.cloneNode(true)); });
        return { node: p, label: prompt.tagName === "OL" ? ((prompt.start || 1) + at) + "." : "", shown: false };
      }
      /* A question on the sheet: its own words and label where it has them, otherwise
         what it asks about under the next number of its part. */
      function question(item, prompt, part) {
        var box = el("div", "lkq-pq"), ask = el("div", "lkq-pask"), got = prompt ? words(prompt) : null;
        var label = got && got.label ? got.label : (part.length + 1) + ".";
        part.push([label, item]);
        add(ask, got && got.shown ? null : el("span", "lkq-pn", label),
            got ? got.node : el("p", "", item.type === "choose" ? item.answers[0].text : item.gloss));
        box.appendChild(ask);
        if (item.type === "choose") {
          var opts = el("ul", "lkq-popts");
          item.options.forEach(function (o) { opts.appendChild(el("li", "", o)); });
          box.appendChild(opts);
        } else if (item.type === "build") {
          var tiles = el("p", "lkq-ptiles");
          item.tiles.forEach(function (t) { tiles.appendChild(el("span", "lkq-ptile", t)); });
          box.appendChild(tiles);
        } else box.appendChild(el("div", "lkq-pwrite"));
        sheet.appendChild(box);
      }
      var record = W.record_heading ? (data.record || []).filter(askable) : [], said = [], asked = [];
      if (record.length) sheet.appendChild(el("h2", "", W.record_heading));
      record.forEach(function (it) { question(it, null, said); });
      if (record.length && title) sheet.appendChild(el("h2", "", title.textContent));
      (data.items || []).forEach(function (it) {
        if (S.prompts[it.id] || askable(it)) question(it, S.prompts[it.id] || null, asked);
      });
      if (data.print.key && W.print_key) {
        var key = add(el("section", "lkq-pkey"), el("h2", "", W.print_key),
                      W.print_key_note ? el("p", "lkq-note", W.print_key_note) : null);
        [[record.length ? W.record_heading : "", said], [record.length && title ? title.textContent : "", asked]].forEach(function (part) {
          if (part[0] && part[1].length) key.appendChild(el("h3", "", part[0]));
          part[1].forEach(function (q) {
            var it = q[1], a = el("div", "lkq-pans");
            add(a, el("p", "", q[0] + " " + (it.type === "choose" ? it.options[it.right] : it.answers[0].text)),
                S.sourceLine(it), S.said(it));
            key.appendChild(a);
          });
        });
        sheet.appendChild(key);
      }
      document.body.appendChild(sheet);
      document.documentElement.classList.add("lkq-print");
      window.scrollTo(0, 0);
      bar.firstChild.focus();
    }

    drawRecord();
    drawEarlier();
    add(root, summary);
    if (data.print && W.print) add(root, button("lkq-print-open", W.print, printView));
    if (W.recorded_only) {
      var only = el("input"), label = el("label", "lkq-only");
      only.type = "checkbox";
      only.addEventListener("change", function () {
        widgets.forEach(function (w) {
          w.hidden = only.checked && w.getAttribute("data-source") !== "recorded";
        });
      });
      add(root, add(label, only, document.createTextNode(" " + W.recorded_only)));
    }
    tally();
    if (data.groups && window.lkPractice.groups) {
      S.askable = askable;
      window.lkPractice.groups(root, data, S);
    }
    root.hidden = false;
    root.setAttribute("data-ready", "1");
  }

  /* The placement check: nothing is kept, counted or sent. */
  function place(root, data, orthography) {
    var S = session(root, { w: data.w }, orthography), W = S.W, steps = data.steps || [], host = el("div", "lkq-steps");
    function result(pattern, to) {
      var p = to ? linked(pattern, to[1], to[2]) : el("p", "", pattern);
      p.className = "lkq-place-result";
      host.textContent = "";
      add(host, p, button("lkq-again", W.place_again, function () { ask(0); }));
      root.setAttribute("data-placed", to ? to[0] : "");
    }
    function ask(n) {
      host.textContent = "";
      root.removeAttribute("data-placed");
      if (n >= steps.length) {
        if (data.after) result(W.place_all, data.after); else result(W.place_done, null);
        return;
      }
      var step = steps[n], decided = false;
      add(host, el("p", "lkq-step", fill(W.place_step, { n: n + 1, total: steps.length })));
      S.widget(null, step.item, host, function (value) {
        if (decided) return;
        decided = true;
        if (value !== "r") { result(W.place_start, step.start); return; }
        host.appendChild(button("lkq-next", W.place_next, function () { ask(n + 1); }));
      }, "place");
      host.appendChild(button("lkq-unsure", W.place_unsure, function () { result(W.place_start, step.start); }));
    }
    add(root, W.place_intro ? el("p", "lkq-note", W.place_intro) : null, host);
    ask(0);
    root.hidden = false;
    root.setAttribute("data-ready", "1");
  }

  function load(root) {
    function failed() {
      root.textContent = root.getAttribute("data-failed") || "";
      root.hidden = false;
      root.setAttribute("data-ready", "0");
    }
    function json(url) {
      return fetch(url).then(function (r) {
        if (!r.ok) throw new Error(String(r.status));
        return r.json();
      });
    }
    try {
      var steps = root.getAttribute("data-steps");
      Promise.all([json(steps || root.getAttribute("data-items")), json(root.getAttribute("data-orthography"))])
        .then(function (got) { (steps ? place : start)(root, got[0], got[1]); })
        .catch(failed);
    } catch (e) { failed(); }
  }

  Array.prototype.forEach.call(document.querySelectorAll(".lkq[data-items], .lkq-placement[data-steps]"), load);
})();
