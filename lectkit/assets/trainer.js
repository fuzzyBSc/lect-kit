/* The paradigm trainer: one cell asked for at a time, and after every answer the form
   with its evidence. Everything shown comes from the page's data block (#lkd-data) and
   from a kind's own file, fetched when the kind is chosen. This script holds no words and
   no spelling system: the labels, the graphemes and the markers are in the data, and a
   recorded cell's utterance arrives as its finished citation block (the same block a
   guide page prints), which is inserted as it is: the badge that says recorded or not is
   this page's, and nothing in the block is. An answer is right when it has the matching key of the
   form or of another shape the model builds for the cell. Where a lexeme's row carries
   its stem, a hint and a diagnosis are worked out from the stem and the form's key; where
   it carries syllables, the revealed form is marked (lang, data-syl) as the site's printed
   words are, so the page's sound plays it. Where it carries the name of its class, the
   commonest ending of each class in each slot is worked out here from the kind's own
   cells: a wrong ending is told whose ending it is, and a kind's further drills (one cell
   given, another asked for) say what the given cell's ending shows. A kind that is a
   closed table asks for each cell by its filling lexeme's own gloss. The class card
   (#lkd-classcard) sets those same endings out to print: a column for each class and a
   row for each slot asked for that some class has an ending in, in the lect chosen. */
(function () {
  "use strict";
  var src = document.getElementById("lkd-data");
  if (!src) return;
  var D = JSON.parse(src.textContent), W = D.w, O = D.orth;
  var files = {}, K = null, kindAt = 0;
  var state = { pool: [], i: 0, item: null, done: false, attempted: 0, right: 0, streak: 0, met: 0, hints: 0 };

  function $(id) { return document.getElementById("lkd-" + id); }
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
  function options(select, rows, keep) {
    if (!select) return;
    var was = keep ? select.value : null;
    select.textContent = "";
    rows.forEach(function (r) {
      var o = el("option", "", r[1]);
      o.value = r[0];
      select.appendChild(o);
    });
    if (was !== null) for (var i = 0; i < rows.length; i++) if (String(rows[i][0]) === was) select.value = was;
  }
  function value(id) { var s = $(id); return s ? s.value : ""; }

  /* ── the matching key, as the build computes it ── */
  var graphemes = {}, byFirst = {}, longest = 1, letters = {};
  O.g.map(function (g) { return g.toLowerCase(); }).sort(function (a, b) {
    return b.length - a.length || (a < b ? -1 : 1);
  }).forEach(function (g) {
    graphemes[g] = 1;
    (byFirst[g.charAt(0)] = byFirst[g.charAt(0)] || []).push(g);
    longest = Math.max(longest, g.length);
    g.split("").forEach(function (c) { letters[c] = 1; });
  });
  function fold(text) {
    var t = String(text || "").toLowerCase();
    return O.strip && t.normalize ? t.normalize("NFD").replace(/[̀-ͯ]/g, "") : t;
  }
  /* What a learner typed, less everything that is no letter of the orthography and no marker. */
  function clean(text) {
    var out = "", t = fold(text);
    for (var i = 0; i < t.length; i++) {
      var c = t.charAt(i);
      if (letters[c] || c === O.brk || O.marks.indexOf(c) >= 0) out += c;
    }
    return out;
  }
  function marked(text) {
    for (var i = 0; i < O.marks.length; i++) if (text.indexOf(O.marks[i]) >= 0) return true;
    return false;
  }
  function split(written) {
    var w = fold(written), out = [];
    O.marks.forEach(function (m) { w = w.split(m).join("\u0000"); });
    w.split("\u0000").forEach(function (piece) {
      var i = 0;
      while (i < piece.length) {
        if (O.brk && piece.indexOf(O.brk, i) === i) { i += O.brk.length; continue; }
        var g = piece.charAt(i), c = byFirst[g] || [];
        for (var k = 0; k < c.length; k++) if (piece.indexOf(c[k], i) === i) { g = c[k]; break; }
        out.push(g);
        i += g.length;
      }
    });
    return out;
  }
  function fuses(tail, g) {
    var rest = g;
    for (var i = tail.length - 1; i >= 0; i--) {
      rest = tail[i] + rest;
      var reach = rest.length - g.length;
      if (reach >= longest) break;
      var c = byFirst[rest.charAt(0)] || [];
      for (var k = 0; k < c.length; k++) if (c[k].length > reach && rest.indexOf(c[k]) === 0) return true;
    }
    return false;
  }
  function key(written) {
    var parts = [], run = [];
    split(written).forEach(function (g) {
      if (run.length && fuses(run.slice(-longest), g)) { parts.push(O.brk); run = []; }
      parts.push(g);
      run.push(g);
    });
    return parts.join("");
  }

  /* ── a kind's cells ── */
  function cellOf(lx, slot, lect) {
    var c = lx[8][slot];
    if (c == null) return null;
    if (typeof c !== "number") c = c[lect];
    if (c === -1 || c == null) return null;
    var cell = typeof c === "number" ? [c, K.dflt] : c;
    var form = lx[7][cell[0]], all = typeof form === "string" ? [form] : form;
    return { form: all[0], others: all.slice(1), status: cell[1], unit: cell.length > 2 ? K.u[cell[2]] : null,
             syl: lx[11] ? lx[11][cell[0]] : "" };
  }
  function chapter() {
    var id = value("chapter");
    for (var i = 0; i < D.chapters.length; i++) if (D.chapters[i][0] === id) return D.chapters[i];
    return null;
  }
  function shuffle(a) {
    for (var i = a.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1)), t = a[i];
      a[i] = a[j];
      a[j] = t;
    }
    return a;
  }
  /* ── the endings of each class ── */
  var cardsOf = {};
  function endingOf(lx, form) {
    var stem = lx[10] ? key(lx[10]) : "", whole = key(form);
    if (!stem || whole.indexOf(stem) !== 0 || whole === stem) return null;
    var ending = whole.slice(stem.length);
    return O.brk && ending.indexOf(O.brk) === 0 ? ending.slice(O.brk.length) : ending;
  }
  /* {class name: {slot: its commonest ending}} over the kind's cells in a lect. */
  function cards(lect) {
    var id = kindAt + ":" + lect;
    if (cardsOf[id]) return cardsOf[id];
    var counts = {}, out = {};
    K.lex.forEach(function (lx) {
      if (!lx[13]) return;
      var mine = counts[lx[13]] = counts[lx[13]] || {};
      Object.keys(lx[8]).forEach(function (s) {
        var c = cellOf(lx, s, lect), e = c ? endingOf(lx, c.form) : null;
        if (e == null) return;
        mine[s] = mine[s] || {};
        mine[s][e] = (mine[s][e] || 0) + 1;
      });
    });
    Object.keys(counts).forEach(function (name) {
      out[name] = {};
      Object.keys(counts[name]).forEach(function (s) {
        var best = null, n = 0, row = counts[name][s];
        Object.keys(row).sort().forEach(function (e) { if (row[e] > n) { best = e; n = row[e]; } });
        out[name][s] = best;
      });
    });
    return (cardsOf[id] = out);
  }
  /* The classes whose commonest ending in a slot is this one, by name, in the file's order. */
  function classesWith(lect, slot, ending) {
    var all = cards(lect);
    return Object.keys(all).filter(function (name) { return all[name][slot] === ending; });
  }
  /* The slots the drill asks for now: a further drill's given and asked slots, or the
     kind's slots the chapter and the group allow, by their places in the kind. */
  function askedSlots() {
    var d = drill(), ch = chapter(), group = value("group");
    if (d) return [String(d[2])].concat(d[3].map(String));
    return K.slots.map(function (s, i) { return [s, String(i)]; }).filter(function (x) {
      return (!ch || ch[3].indexOf(x[0][0]) >= 0) && (group === "" || String(x[0][3]) === group);
    }).map(function (x) { return x[1]; });
  }
  /* The class card, over the page and alone on paper. */
  function classCard() {
    if (!K) return;
    var lect = +value("lect"), all = cards(lect), slots = askedSlots(), names = [];
    K.lex.forEach(function (lx) { if (lx[13] && names.indexOf(lx[13]) < 0) names.push(lx[13]); });
    /* a column for each class and a row for each slot some class has an ending in */
    names = names.filter(function (n) { return slots.some(function (s) { return all[n] && all[n][s] != null; }); });
    slots = slots.filter(function (s) { return names.some(function (n) { return all[n][s] != null; }); });
    var box = el("div", "lkd-classcard"), bar = el("div", "lkd-card-bar"), table = el("table"), head = el("tr");
    var opener = document.activeElement;
    function close() {
      box.remove();
      document.documentElement.classList.remove("lkd-printing");
      if (opener && opener.focus) opener.focus();
    }
    var printIt = el("button", "lkd-card-print", W.card_print), shut = el("button", "lkd-card-close", W.card_close);
    printIt.type = shut.type = "button";
    printIt.addEventListener("click", function () { window.print(); });
    shut.addEventListener("click", close);
    add(bar, printIt, shut);
    head.appendChild(el("th", "", W.card_class));
    names.forEach(function (n) { head.appendChild(el("th", "", n)); });
    add(table, add(el("thead"), head));
    var body = el("tbody");
    slots.forEach(function (s) {
      var row = el("tr");
      row.appendChild(el("th", "", K.slots[+s][1]));
      names.forEach(function (n) {
        var e = all[n][s];
        row.appendChild(el("td", e == null ? "lkd-card-none" : "", e == null ? W.card_none : fill(W.card_ending || "{ending}", { ending: e })));
      });
      body.appendChild(row);
    });
    table.appendChild(body);
    add(box, bar, el("h2", "", fill(W.card_heading, { kind: D.kinds[kindAt][1], lect: D.lects[lect][1] })), table,
        W.card_note ? el("p", "note", W.card_note) : null);
    document.body.appendChild(box);
    document.documentElement.classList.add("lkd-printing");
    printIt.focus();
  }
  function drill() {
    var id = value("drill"), rows = K && K.drills || [];
    for (var i = 0; i < rows.length; i++) if (rows[i][0] === id) return rows[i];
    return null;
  }
  /* A further drill's pool: each lexeme with the given cell, once for each cell asked for.
     Pairs with both cells recorded come first. */
  function drillPool(d, lect, recordedOnly, cls, known) {
    var both = [], rest = [];
    K.lex.forEach(function (lx) {
      if (cls && lx[4] !== cls) return;
      if (known && !known[lx[0]]) return;
      if (lx[6] && lx[6].indexOf(lect) < 0) return;
      var given = cellOf(lx, d[2], lect);
      if (!given) return;
      d[3].forEach(function (s) {
        var cell = cellOf(lx, s, lect);
        if (!cell) return;
        var rec = cell.status === D.recorded && given.status === D.recorded;
        if (recordedOnly && !rec) return;
        (rec ? both : rest).push({ lx: lx, slot: K.slots[s], at: String(s), cell: cell, drill: d, given: given });
      });
    });
    return shuffle(both).concat(shuffle(rest));
  }
  function buildPool() {
    var lect = +value("lect"), recordedOnly = value("pool") === "rec", group = value("group");
    var cls = value("class"), ch = chapter(), known = null, out = [], d = drill();
    if (ch) {
      K.lex.forEach(function (lx) {
        var o = lx[9] ? lx[9][lect] : -1;
        if (o >= 0 && o <= ch[2]) (known = known || {})[lx[0]] = 1;
      });
    }
    state.gated = ch ? (known ? 1 : 2) : 0;
    if (d) return drillPool(d, lect, recordedOnly, cls, known);
    K.lex.forEach(function (lx) {
      if (cls && lx[4] !== cls) return;
      if (known && !known[lx[0]]) return;
      if (lx[6] && lx[6].indexOf(lect) < 0) return;
      Object.keys(lx[8]).forEach(function (s) {
        var slot = K.slots[+s];
        if (ch && ch[3].indexOf(slot[0]) < 0) return;
        if (group !== "" && String(slot[3]) !== group) return;
        var cell = cellOf(lx, s, lect);
        if (!cell || (recordedOnly && cell.status !== D.recorded)) return;
        out.push({ lx: lx, slot: slot, at: s, cell: cell });
      });
    });
    return shuffle(out);
  }

  /* ── the drill ── */
  function meters() {
    $("m-attempted").textContent = state.attempted;
    $("m-got_right").textContent = state.right;
    $("m-streak").textContent = state.streak;
    $("m-met").textContent = state.met;
  }
  /* The lexeme's recorded cells out of its cells, in the chosen lect. */
  function coverage(it) {
    if (!$("m-coverage")) return;
    var lect = +value("lect"), total = 0, got = 0;
    Object.keys(it.lx[8]).forEach(function (s) {
      var c = cellOf(it.lx, s, lect);
      if (!c) return;
      total++;
      if (c.status === D.recorded) got++;
    });
    $("m-coverage").textContent = got + " / " + total;
    $("m-coverage-label").textContent = fill(W.coverage, { headword: it.lx[1], lect: D.lects[lect][1] });
    $("m-bar").style.width = total ? (100 * got / total) + "%" : "0";
  }
  /* The stem and the ending of the form asked for, as keys; no stem where the form isn't built on it. */
  function parts(it) {
    var stem = it.lx[10] ? key(it.lx[10]) : "", whole = key(it.cell.form);
    if (!stem || whole.indexOf(stem) !== 0 || whole === stem) return { stem: "", ending: "", whole: whole };
    var ending = whole.slice(stem.length);
    if (O.brk && ending.indexOf(O.brk) === 0) ending = ending.slice(O.brk.length);
    return { stem: stem, ending: ending, whole: whole };
  }
  function hint() {
    var it = state.item, box = $("hinted");
    if (!it || state.done || !box) return;
    state.hints++;
    var p = parts(it), n = split(it.cell.form).length, text;
    if (state.hints === 1 && p.stem && W.hint_stem) text = fill(W.hint_stem, { stem: p.stem, n: n });
    else {
      text = p.stem && W.hint_ending ? fill(W.hint_ending, { letter: split(p.ending)[0], n: n })
        : fill(W.hint_start || "", { letters: split(it.cell.form).slice(0, 2).join(""), n: n });
      $("hint").disabled = true;
    }
    box.textContent = text;
  }
  /* Two spellings letter by letter: [what was written, what was wanted], each a list of
     [kind, letters] with kind "ok", "bad" (written, not wanted) or "add" (wanted, not written). */
  function diff(a, b) {
    var m = a.length, n = b.length, L = [], i, j, outA = [], outB = [];
    for (i = 0; i <= m; i++) { L[i] = []; for (j = 0; j <= n; j++) L[i][j] = 0; }
    for (i = m - 1; i >= 0; i--) {
      for (j = n - 1; j >= 0; j--) L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    }
    i = j = 0;
    while (i < m && j < n) {
      if (a[i] === b[j]) { outA.push(["ok", a[i]]); outB.push(["ok", b[j]]); i++; j++; }
      else if (L[i + 1][j] >= L[i][j + 1]) outA.push(["bad", a[i++]]);
      else outB.push(["add", b[j++]]);
    }
    while (i < m) outA.push(["bad", a[i++]]);
    while (j < n) outB.push(["add", b[j++]]);
    return [outA, outB];
  }
  function letters_(parent, rows) {
    rows.forEach(function (r) { parent.appendChild(el("span", "lkd-" + r[0], r[1])); });
    return parent;
  }
  /* Up to two classes, other than the lexeme's own, whose commonest ending in some slot is
     the ending given: the slot asked for first, then the others in the kind's order. */
  function usesOf(it, end, lect) {
    var all = cards(lect), out = [], seen = {};
    [it.at].concat(K.slots.map(function (s, i) { return String(i); })).forEach(function (s) {
      Object.keys(all).forEach(function (name) {
        if (name === it.lx[13] || all[name][s] !== end || out.length > 1) return;
        var said = fill(W.fix_other_use, { label: K.slots[+s][1], "class": name });
        if (!seen[said]) { seen[said] = 1; out.push(said); }
      });
    });
    return out;
  }
  /* What went wrong with a wrong answer, in the wording's words. */
  function fix(it, answer) {
    if (!W.fix_heading) return null;
    var p = parts(it), given = key(answer), box = el("div", "lkd-fix"), lect = +value("lect"), same = null;
    box.appendChild(el("h4", "", W.fix_heading));
    Object.keys(it.lx[8]).forEach(function (s) {
      var c = s === it.at ? null : cellOf(it.lx, s, lect);
      if (c && !same && key(c.form) === given) same = K.slots[+s];
    });
    if (same && W.fix_cell) box.appendChild(el("p", "", fill(W.fix_cell, { label: same[1] })));
    if (p.stem && given.indexOf(p.stem) === 0 && W.fix_ending) {
      var end = given.slice(p.stem.length);
      if (O.brk && end.indexOf(O.brk) === 0) end = end.slice(O.brk.length);
      box.appendChild(el("p", "", fill(W.fix_ending, { stem: p.stem, ending: p.ending, given: end || W.fix_nothing || "" })));
      var uses = W.fix_other && W.fix_other_use && end ? usesOf(it, end, lect) : [];
      if (uses.length) box.appendChild(el("p", "", fill(W.fix_other, { ending: end, uses: uses.join(W.fix_other_join || ", ") })));
      if (W.fix_class && it.lx[5]) {
        box.appendChild(el("p", "", fill(W.fix_class, { "class": it.lx[5], label: it.slot[1], ending: p.ending })));
      }
    } else if (p.stem && W.fix_stem) box.appendChild(el("p", "", fill(W.fix_stem, { stem: p.stem, ending: p.ending })));
    else if (W.fix_form) box.appendChild(el("p", "", fill(W.fix_form, { form: it.cell.form })));
    return box;
  }
  function ask(it) {
    var gloss = it.lx[3] || it.lx[2], own = it.lx[12] && it.lx[12][it.at];
    if (it.drill) return fill(it.drill[4].ask || W.ask_label || W.ask, { label: it.slot[1], gloss: gloss, headword: it.given.form, english: "" });
    if (own) return fill(W.ask, { english: own[0], label: it.slot[1], headword: it.lx[1], gloss: gloss });
    var english = it.slot[2] ? fill(it.slot[2], { gloss: gloss }) : "";
    var values = { english: english, label: it.slot[1], headword: it.lx[1], gloss: gloss };
    if (!english) return fill(W.ask_label || W.ask, values);
    return fill(it.slot[2].indexOf("{gloss}") < 0 && W.ask_bare ? W.ask_bare : W.ask, values);
  }
  function next() {
    var verdict = $("verdict"), guess = $("guess");
    verdict.hidden = true;
    verdict.textContent = "";
    $("next").hidden = true;
    guess.value = "";
    guess.className = "";
    state.done = false;
    state.hints = 0;
    if ($("hinted")) $("hinted").textContent = "";
    var none = !state.pool.length;
    guess.disabled = $("check").disabled = $("show").disabled = none;
    if ($("hint")) $("hint").disabled = none;
    if (none) {
      state.item = null;
      $("prompt").textContent = "";
      $("hw").textContent = "";
      if ($("given")) $("given").hidden = true;
      $("ask").textContent = W.empty;
      $("sub").textContent = "";
      return;
    }
    if (state.i >= state.pool.length) state.i = 0;
    var it = state.item = state.pool[state.i];
    $("prompt").textContent = fill(K.prompt || W.prompt || "{lect}",
      { lect: D.lects[+value("lect")][1], "class": it.lx[5], gloss: it.lx[2] });
    var hw = $("hw"), given = $("given");
    hw.textContent = "";
    add(hw, it.drill ? null : document.createTextNode(it.lx[1] + " "), el("span", "lkd-gloss", it.lx[2]));
    if (given) {
      given.textContent = "";
      given.hidden = !it.drill;
      if (it.drill) {
        var cut = (it.drill[4].given || "{form}").split("{form}"), st = D.statuses[it.given.status] || ["", "", ""];
        add(given, document.createTextNode(cut[0]), shownForm(it.given), document.createTextNode(cut.slice(1).join("{form}")),
            st[1] ? document.createTextNode(" ") : null,
            st[1] ? el("span", "lkd-badge" + (it.given.status === D.recorded ? " lkd-rec" : ""), st[1]) : null);
      }
    }
    $("ask").textContent = ask(it);
    $("sub").textContent = it.drill ? it.drill[4].subtitle || it.slot[1] : it.slot[1];
    coverage(it);
    guess.focus();
  }
  /* A cell's form as an element the site's sound plays, where its syllables travelled. */
  function shownForm(cell) {
    var e = el("strong", "", cell.form);
    if (cell.syl && D.langs) {
      e.setAttribute("lang", D.langs[+value("lect")]);
      e.setAttribute("data-syl", cell.syl);
    }
    return e;
  }
  /* What the lexeme's class would give in the slot asked for, where the form is something else. */
  function expected(it, lect) {
    var own = endingOf(it.lx, it.cell.form), usual = it.lx[13] ? (cards(lect)[it.lx[13]] || {})[it.at] : null;
    return own != null && usual != null && usual !== own ? key(it.lx[10]) + usual : "";
  }
  /* In a further drill: an answer that is right of another lexeme, or wrong in a way worth naming. */
  function judgeDrill(k, it, lect) {
    var w = it.drill[4], given = key(it.given.form), d = it.drill;
    for (var i = 0; i < K.lex.length && w.other_lexeme; i++) {
      var o = K.lex[i], g = o === it.lx ? null : cellOf(o, d[2], lect), c = g ? cellOf(o, it.at, lect) : null;
      if (c && key(g.form) === given && key(c.form) === k) {
        return ["also_right", fill(w.other_lexeme, { headword: o[1], gloss: o[2], asked: it.lx[1] })];
      }
    }
    if (w.same_as_given && k === given) return ["wrong", w.same_as_given];
    if (w.maybe_class && expected(it, lect) === k) return ["wrong", w.maybe_class];
    return null;
  }
  function judge(answer, it) {
    var k = key(answer), lect = +value("lect");
    if (k === key(it.cell.form)) {
      return !marked(answer) || answer === clean(it.cell.form) || !W.right_marked ? "right" : "right_marked";
    }
    for (var i = 0; i < it.cell.others.length; i++) if (k === key(it.cell.others[i])) return "also_right";
    var special = it.drill ? judgeDrill(k, it, lect) : null;
    if (special) return special;
    for (var v = 0; v < D.lects.length; v++) {
      var other = v === lect ? null : cellOf(it.lx, it.at, v);
      if (other && k === key(other.form)) return ["other_lect", D.lects[v][1]];
    }
    return "wrong";
  }
  function evidence(it) {
    var box = el("div", "lkd-evidence"), status = D.statuses[it.cell.status] || ["", "", ""];
    var head = el("p");
    if (status[1]) head.appendChild(el("span", "lkd-badge" + (it.cell.status === D.recorded ? " lkd-rec" : ""), status[1]));
    if (status[2]) head.appendChild(document.createTextNode(" " + status[2]));
    box.appendChild(head);
    if (it.cell.unit) box.insertAdjacentHTML("beforeend", it.cell.unit);     /* the citation block, as made */
    return box;
  }
  /* What a further drill's given cell shows about the cell asked for. */
  function lesson(it) {
    var w = it.drill[4], lect = +value("lect"), all = cards(lect), mine = all[it.lx[13]] || {};
    var givenEnd = endingOf(it.lx, it.given.form), ending = endingOf(it.lx, it.cell.form), odd = expected(it, lect);
    var shared = givenEnd == null ? [] : classesWith(lect, String(it.drill[2]), givenEnd);
    var values = { given: it.given.form, given_ending: givenEnd || "", "class": it.lx[13] || it.lx[5], label: it.slot[1],
                   ending: ending || "", headword: it.lx[1], form: it.cell.form, expected: odd,
                   classes: shared.join(w.join || ", ") };
    var text = odd && w.lesson_exception ? w.lesson_exception
      : shared.length > 1 && w.lesson_shared ? w.lesson_shared
        : givenEnd != null && mine[it.at] != null ? w.lesson : "";
    return text ? el("p", "lkd-lesson", fill(text, values)) : null;
  }
  function reveal(raw) {
    var it = state.item;
    if (!it || state.done) return;
    state.done = true;
    var answer = clean(raw), verdict = raw === null ? "shown" : judge(answer, it), note = "";
    if (typeof verdict !== "string") {
      if (verdict[0] === "other_lect") note = fill(W.other_lect || W.also_right || W.right, { lect: verdict[1] });
      else note = verdict[1];
      verdict = verdict[0];
    }
    var good = verdict !== "wrong" && verdict !== "shown";
    state.attempted++;
    state.right += good ? 1 : 0;
    state.streak = good ? state.streak + 1 : 0;
    state.met += it.cell.status === D.recorded ? 1 : 0;
    meters();
    var box = $("verdict");
    box.textContent = "";
    if (verdict === "shown") {
      if (W.shown) box.appendChild(el("p", "lkd-banner", W.shown));
    } else {
      box.appendChild(el("p", "lkd-banner " + (good ? "lkd-good" : "lkd-bad"),
        note || W[verdict] || (good ? W.right : W.wrong)));
      if (good && state.hints && W.right_hinted) box.appendChild(el("p", "mute", W.right_hinted));
      if (!good && W.you_wrote) {
        var d = diff(split(answer), split(it.cell.form)), cut = W.you_wrote.split("{answer}"), wrote = el("p", "mute");
        add(wrote, document.createTextNode(cut[0]), letters_(el("span", "lkd-diff"), d[0]),
            document.createTextNode(cut.slice(1).join("{answer}")));
        box.appendChild(wrote);
        if (d[1].some(function (r) { return r[0] === "add"; })) {     /* the letters that were missing */
          box.appendChild(add(el("p", "mute"), letters_(el("span", "lkd-diff"), d[1])));
        }
      }
    }
    var form = el("p", "lkd-form"), shown = shownForm(it.cell);
    if (W.form) form.appendChild(el("span", "mute", W.form + " "));
    form.appendChild(shown);
    it.cell.others.forEach(function (o) { add(form, document.createTextNode(" · "), el("span", "", o)); });
    add(box, form, it.drill ? lesson(it) : null, verdict === "wrong" && !note ? fix(it, answer) : null, evidence(it));
    if (W.table_link) {
      var a = el("a", "", W.table_link), own = it.lx[12] && it.lx[12][it.at];
      a.href = D.kinds[kindAt][3] + "#" + encodeURIComponent(own ? own[1] : it.lx[0]);
      box.appendChild(add(el("p", "lkd-more"), a));
    }
    box.hidden = false;
    $("guess").className = verdict === "shown" ? "" : good ? "lkd-good" : "lkd-bad";
    $("guess").disabled = $("check").disabled = $("show").disabled = true;
    if ($("hint")) $("hint").disabled = true;
    $("next").hidden = false;
    $("next").focus();
    state.i++;
  }

  /* ── choosing ── */
  function restart() {
    if (!K) return;
    state.pool = buildPool();
    state.i = state.attempted = state.right = state.streak = state.met = 0;
    var ch = chapter(), lect = D.lects[+value("lect")][1];
    var note = fill(W.pool_note, { n: state.pool.length, lect: lect });
    if (ch && W.chapter_note) note = fill(W.chapter_note, { title: ch[1] }) + " " + note;
    if (state.gated === 2 && W.chapter_all) note += " " + W.chapter_all;
    $("note").textContent = note;
    meters();
    next();
  }
  function useKind(doc) {
    K = doc;
    options($("group"), [["", W.all]].concat(K.groups.map(function (g, i) { return [i, g[1] || g[0]]; })
      .filter(function (g) { return K.slots.some(function (s) { return s[3] === g[0]; }); })));
    options($("class"), [["", W.any_class || W.all]].concat(K.classes));
    options($("drill"), [["", W.drill_forms || W.all]].concat((K.drills || []).map(function (d) { return [d[0], d[1]]; })));
    [["group", $("group") ? $("group").options.length > 2 : false], ["class", K.classes.length > 0],
     ["drill", (K.drills || []).length > 0]].forEach(function (c) {
      if ($(c[0] + "-ctl")) $(c[0] + "-ctl").hidden = !c[1];
    });
    restart();
  }
  function loadKind() {
    kindAt = +value("kind");
    var name = D.kinds[kindAt][2];
    if (files[name]) { useKind(files[name]); return; }
    K = null;
    state.pool = [];
    next();
    $("ask").textContent = W.loading;
    fetch(name).then(function (r) {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    }).then(function (doc) {
      files[name] = doc;
      if (D.kinds[+value("kind")][2] === name) useKind(doc);
    }).catch(function () { $("ask").textContent = W.load_failed; });
  }
  function onChapter() {
    var ch = chapter();
    if (ch && ch[4].indexOf(+value("kind")) < 0) {
      $("kind").value = ch[4][0];
      loadKind();
    } else restart();
  }

  options($("kind"), D.kinds.map(function (k, i) { return [i, k[1]]; }));
  options($("lect"), D.lects.map(function (l, i) { return [i, l[1]]; }));
  options($("pool"), [["rec", W.pool_recorded], ["all", W.pool_all]]);
  if ($("chapter")) {
    if (D.chapters.length) {
      options($("chapter"), [["", W.any_chapter || W.all]].concat(D.chapters.map(function (c) { return [c[0], c[1]]; })));
    } else $("chapter-ctl").hidden = true;
  }
  var params = new URLSearchParams(location.search);
  D.lects.forEach(function (l, i) { if (l[0] === params.get("v")) $("lect").value = i; });
  D.kinds.forEach(function (k, i) { if (k[0] === params.get("kind")) $("kind").value = i; });
  if ($("chapter") && params.get("chapter")) {
    $("chapter").value = params.get("chapter");
    var asked = chapter();
    if (asked && asked[4].indexOf(+value("kind")) < 0) $("kind").value = asked[4][0];
  }

  $("kind").addEventListener("change", loadKind);
  ["lect", "pool", "group", "class", "drill"].forEach(function (id) {
    if ($(id)) $(id).addEventListener("change", restart);
  });
  if ($("chapter")) $("chapter").addEventListener("change", onChapter);
  $("restart").addEventListener("click", restart);
  if ($("classcard")) $("classcard").addEventListener("click", classCard);
  $("check").addEventListener("click", function () { if (clean($("guess").value)) reveal($("guess").value); });
  $("show").addEventListener("click", function () { reveal(null); });
  if ($("hint")) $("hint").addEventListener("click", hint);
  $("next").addEventListener("click", next);
  $("guess").addEventListener("keydown", function (e) {
    if (e.key !== "Enter") return;
    e.preventDefault();          /* or the same key press would go on to the Next button */
    if (clean($("guess").value)) reveal($("guess").value);
  });
  loadKind();
})();
