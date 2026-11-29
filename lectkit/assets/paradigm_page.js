/* A paradigm page: a list of lexemes, and the chosen lexeme's table of cells by slot and
   lect. Everything shown comes from the page's data block (#lkp-data) and from the
   lexeme's own file, fetched when it is chosen. This script holds no words and formats
   no citation: a recorded unit arrives as its finished citation block (the file's `u`,
   the same block a guide page prints, the cited word already marked in it), and is
   inserted as it is, with no element, class or style of this page's round or in it.
   A form arrives as its segmented spelling,
   or as [segmented, plain, syllables]: the script never takes a segment mark out of a
   spelling itself, and where the syllables are given it marks the element it draws the
   form in (lang, data-syl) as the site's printed words are marked. */
(function () {
  "use strict";
  var src = document.getElementById("lkp-data");
  if (!src) return;
  var D = JSON.parse(src.textContent), W = D.w;
  var list = document.getElementById("lkp-list"), main = document.getElementById("lkp-main");
  var search = document.getElementById("lkp-q"), filters = document.getElementById("lkp-filters");
  var count = document.getElementById("lkp-count");
  var files = {}, active = null, pick = { lect: -1, cls: null, sub: null }, timer = null;
  var marks = true, KEEP = "lkp-marks";
  try { marks = window.localStorage.getItem(KEEP) !== "0"; } catch (e) { /* storage refused */ }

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
  /* A citation block, put at the end of `parent` exactly as the render made it. */
  function cited(parent, markup) {
    if (markup) parent.insertAdjacentHTML("beforeend", markup);
  }
  /* A form drawn in an element of its own. `lect` is a column, or -1 for no one lect. */
  function form(tag, cls, f, lect) {
    var many = typeof f !== "string", e = el(tag, cls, many ? (marks ? f[0] : f[1] || f[0]) : f);
    if (many && f[2] && D.langs) {
      e.setAttribute("lang", D.langs[lect + 1] || D.langs[0]);
      e.setAttribute("data-syl", f[2]);
    }
    return e;
  }
  function line(cls, label, value) {
    if (!label || value == null || value === "") return null;
    return add(el("p", cls), el("strong", "", label + " "), document.createTextNode(value));
  }

  /* ── the list ── */
  function filterRow(label, key, options) {
    if (!label || options.length < 2) return;
    var row = add(el("div", "lkp-filter"), el("span", "mute", label));
    [[key === "lect" ? -1 : null, W.all]].concat(options).forEach(function (o) {
      var b = el("button", "lkp-f", o[1]);
      b.type = "button";
      b.setAttribute("aria-pressed", pick[key] === o[0] ? "true" : "false");
      b.addEventListener("click", function () {
        pick[key] = o[0];
        Array.prototype.forEach.call(row.querySelectorAll("button"), function (x) {
          x.setAttribute("aria-pressed", x === b ? "true" : "false");
        });
        buildList();
      });
      row.appendChild(b);
    });
    filters.appendChild(row);
  }
  function badge(cls, text, title) {
    if (!text) return null;
    var b = el("span", "lkp-badge " + cls, text);
    if (title) b.title = title;
    return b;
  }
  function classLabel(c) {
    for (var i = 0; i < D.classes.length; i++) if (D.classes[i][0] === c) return D.classes[i][1];
    return c;
  }
  function subNote(id) {
    var found = "";
    (D.subs || []).forEach(function (x) { if (x[0] === id) found = x[1]; });
    return found;
  }
  function buildList() {
    var q = search.value.trim().toLowerCase(), frag = document.createDocumentFragment(), n = 0;
    D.lex.forEach(function (L) {
      if (pick.lect >= 0 && L[4].indexOf(pick.lect) < 0) return;
      if (pick.cls !== null && L[3] !== pick.cls) return;
      if (pick.sub !== null && L[7] !== pick.sub) return;
      if (q && L[1].toLowerCase().indexOf(q) < 0 && (L[2] || "").toLowerCase().indexOf(q) < 0) return;
      var b = el("button", L[0] === active ? "lkp-on" : "");
      b.type = "button";
      b.setAttribute("data-id", L[0]);
      var ev = D.evidence[L[5]];
      add(b, add(el("span", "lkp-hw"), document.createTextNode(L[1] + " "),
                 badge("lkp-class", L[3] ? classLabel(L[3]) : ""),
                 badge("lkp-sub", L[7] || "", subNote(L[7])),
                 L[8] ? badge("lkp-exc", D.xmark || "", W.exception) : null,
                 ev ? badge("lkp-ev lkp-ev-" + L[5], ev[0], ev[1]) : null),
          el("span", "lkp-gl", L[2]));
      b.addEventListener("click", function () { open(L); });
      frag.appendChild(add(el("li"), b));
      n++;
    });
    list.textContent = "";
    list.appendChild(frag);
    count.textContent = fill(W.count, { n: n });
  }

  /* ── one lexeme ── */
  function open(L) {
    active = L[0];
    var want = "#" + encodeURIComponent(L[0]);
    if (location.hash !== want) history.replaceState(null, "", want);
    Array.prototype.forEach.call(list.querySelectorAll("button"), function (b) {
      b.className = b.getAttribute("data-id") === L[0] ? "lkp-on" : "";
    });
    if (files[L[0]]) { render(L, files[L[0]]); return; }
    fetch(D.folder + encodeURIComponent(L[6] || L[0]) + ".json")
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (F) { files[L[0]] = F; if (active === L[0]) render(L, F); })
      .catch(function () {
        if (active !== L[0]) return;
        main.textContent = "";
        main.appendChild(el("p", "lkp-fail", fill(W.load_failed, { word: L[1] })));
      });
  }
  function decode(F, v) {
    var b = typeof v === "number" ? v : v[0], mark = typeof v === "number" ? {} : v[1];
    var status = D.statuses[mark.s != null ? mark.s : D.dflt[b < 0 ? 1 : 0]];
    var why = mark.w ? D.whys[mark.w] : null;
    return { b: b, build: b < 0 ? null : F.b[b], mark: mark, status: status, why: why,
             word: (why && why[0]) || status[1], note: (why && why[1]) || status[2] };
  }
  function steps(rows) {
    var ol = el("ol", "lkp-steps");
    (rows || []).forEach(function (s) {
      add(ol, add(el("li"), el("span", "lkp-rule", D.rules[s[0]]), document.createTextNode(" "),
                  el("code", "", s[1] || W.no_shape || ""), document.createTextNode(" "),
                  s.length > 2 ? el("span", "mute", fill(W.env || "{env}", { env: D.envs[s[2]] })) : null));
    });
    return ol;
  }
  function detail(F, slot, lect, c) {
    var box = document.getElementById("lkp-detail");
    box.textContent = "";
    var close = el("button", "lkp-close", "×");
    close.type = "button";
    close.setAttribute("aria-label", W.close || "");
    close.addEventListener("click", function () { box.hidden = true; });
    add(box, close,
        add(el("p", "lkp-d-head"), c.build ? form("strong", "lkp-form", c.build[0], lect) : el("strong", "", W.empty || ""),
            document.createTextNode(" "), el("span", "mute", slot[1] + " · " + D.lects[lect][1]),
            document.createTextNode(" "), c.word ? el("span", "lkp-mark", c.word) : null),
        c.status[2] ? el("p", "lkp-note", c.status[2]) : null,
        c.why && c.why[1] ? el("p", "lkp-note", c.why[1]) : null,
        c.mark.r ? el("p", "lkp-note", c.mark.r) : null,
        c.mark.x && W.listed ? el("p", "lkp-note", W.listed) : null,
        c.mark.n && W.tokens ? el("p", "lkp-note", fill(W.tokens, { n: c.mark.n })) : null,
        c.mark.e && W.elsewhere ? el("p", "lkp-note", fill(W.elsewhere, { n: c.mark.e })) : null);
    if (c.mark.u) {
      box.appendChild(el("h4", "", W.utterances));
      c.mark.u.forEach(function (i) { cited(box, F.u[i]); });
    }
    if (c.build && c.build[1] && c.build[1].length) add(box, el("h4", "", W.steps), steps(c.build[1]));
    if (c.build && c.build[2]) {
      box.appendChild(el("h4", "", W.alternants || ""));
      c.build[2].forEach(function (a, i) {
        add(box, add(el("p", "lkp-alt"), form("strong", "lkp-form", a[0], lect), document.createTextNode(" "),
                     c.mark.a === i && W.alternant_recorded ? el("span", "lkp-mark", W.alternant_recorded) : null),
            a[1] && a[1].length ? steps(a[1]) : null);
      });
    }
    box.hidden = false;
  }
  function cell(F, slot, lect, v) {
    if (v == null) return el("td", "lkp-none", W.empty);
    var c = decode(F, v), td = el("td", "lkp-s-" + c.status[0] + (c.mark.d ? " lkp-diff" : ""));
    if (c.note) td.title = c.note;
    if (c.build || c.mark.r || c.mark.u) {
      var b = el("button", "lkp-cell", c.build ? "" : (W.empty || " "));
      b.type = "button";
      if (c.build) {                 /* marked for reading; its sound is in the panel it opens */
        var inner = form("span", "", c.build[0], lect);
        inner.setAttribute("tabindex", "-1");
        b.appendChild(inner);
      }
      b.addEventListener("click", function (e) { e.stopPropagation(); detail(F, slot, lect, c); });
      td.appendChild(b);
    } else {
      td.appendChild(document.createTextNode(W.empty || ""));
    }
    if (c.word) add(td, document.createTextNode(" "), el("span", "lkp-mark", c.word));
    if (c.mark.a != null && c.build && c.build[2] && c.build[2][c.mark.a]) {
      var alt = c.build[2][c.mark.a][0];
      td.appendChild(el("span", "lkp-alt-rec", fill(W.alternant_shown || "{form}",
        { form: typeof alt === "string" ? alt : (marks ? alt[0] : alt[1] || alt[0]) })));
    }
    return td;
  }
  function recorded(F, v, cols) {
    var n = 0;
    cols.forEach(function (i) {
      if (v && v[i] != null && decode(F, v[i]).status[0] === D.recorded) n++;
    });
    return n;
  }
  function empty(v, cols) {
    return !v || cols.every(function (i) { return v[i] == null || v[i] === -1; });
  }
  function group(F, gi, cols) {
    var G = D.groups[gi], rows = [], rec = 0;
    D.slots.forEach(function (S) {
      var v = F.c[S[0]];
      if (S[3] !== gi || v === undefined || (G[3] && empty(v, cols))) return;
      var tr = add(el("tr"), el("th", "", S[1]));
      cols.forEach(function (i) { tr.appendChild(cell(F, S, i, v ? v[i] : -1)); });
      if (W.gloss_heading) tr.appendChild(el("td", "lkp-gloss", fill(S[2], { gloss: F.sg || "" })));
      rec += recorded(F, v, cols);
      rows.push(tr);
    });
    if (!rows.length) return null;
    var head = add(el("tr"), el("th", "", W.slot_heading));
    cols.forEach(function (i) { head.appendChild(el("th", "", D.lects[i][3])); });
    if (W.gloss_heading) head.appendChild(el("th", "", W.gloss_heading));
    var body = el("tbody");
    rows.forEach(function (tr) { body.appendChild(tr); });
    var table = add(el("div", "scroll"), add(el("table", "lkp-table"), add(el("thead"), head), body));
    if (!G[2]) return add(el("section", "lkp-group"), G[1] ? el("h3", "", G[1]) : null, table);
    var d = el("details", "lkp-group"), sum = el("summary", "", G[1]);
    add(sum, document.createTextNode(" "),
        el("span", "mute", fill(W.group_count || "", { n: rows.length })
           + (rec ? " " + fill(W.group_recorded || "", { n: rec }) : "")));
    d.open = rec > 0;
    return add(d, sum, table);
  }
  /* ── what the model says of the lexeme beside its cells ── */
  function pairs(F) {
    if (!F.pr) return null;
    var box = el("div", "lkp-pairs");
    F.pr.forEach(function (P) {
      var p = add(el("p"), el("strong", "", P[0] || W.pair_other || ""), document.createTextNode(" "),
                  P[1] ? el("span", "lkp-mark", P[1]) : null);
      P[2].forEach(function (m) {
        var name;
        if (m[0]) { name = el("a", "", m[1]); name.href = "#" + encodeURIComponent(m[0]); }
        else name = el("strong", "", m[1]);
        add(p, el("br"), document.createTextNode("↔ "), name,
            m[2] ? document.createTextNode(" — " + m[2]) : null);
      });
      if (P[3] && W.mechanism) add(p, el("br"), el("span", "mute", fill(W.mechanism, { mechanism: P[3] })));
      box.appendChild(p);
    });
    return box;
  }
  function merged(F) {
    if (!F.mg || !W.merged) return null;
    var items = F.mg.map(function (m) {
      return m.length > 1 && m[1] && W.merged_item ? fill(W.merged_item, { word: m[0], gloss: m[1] }) : m[0];
    }).join("; ");
    return el("p", "lkp-merged", fill(W.merged, { items: items }));
  }
  function closed(F) {
    var T = F.pd;
    if (!T || !W.closed_heading) return null;
    var body = el("tbody");
    T.c.forEach(function (c) {
      var tr = add(el("tr", c[6] === 2 ? "lkp-here" : ""),
                   add(el("th"), document.createTextNode(c[0]), c[1] ? el("span", "lkp-gloss", " " + c[1]) : null));
      var td = el("td"), name;
      if (c.length < 4) td.appendChild(el("span", "mute", W.closed_gap || W.empty));
      else {
        if (c[6] === 1) { name = el("a", "", c[3]); name.href = "#" + encodeURIComponent(c[7]); }
        else name = el("strong", "", c[3]);
        add(td, name);
        c[5].forEach(function (i) { add(td, document.createTextNode(" "), badge("lkp-class", D.lects[i][2])); });
        if (c[4]) add(td, document.createTextNode(" "), el("span", "lkp-gloss", c[4]));
      }
      if (c[2]) td.appendChild(el("p", "lkp-note", c[2]));
      body.appendChild(add(tr, td));
    });
    return add(el("section", "lkp-closed"),
               add(el("h3"), document.createTextNode(fill(W.closed_heading, { family: T.f })),
                   T.st && W.closed_stem ? el("span", "mute", " " + fill(W.closed_stem, { stem: T.st })) : null),
               W.closed_intro ? el("p", "lkp-note", W.closed_intro) : null,
               add(el("div", "scroll"), add(el("table", "lkp-table"), body)),
               T.n ? el("p", "lkp-note", T.n) : null);
  }
  function render(L, F) {
    var cols = F.cols || D.lects.map(function (x, i) { return i; }), ev = D.evidence[L[5]];
    main.textContent = "";
    var head = add(el("div", "lkp-head"), form("h2", "", F.hs ? [L[1], "", F.hs] : L[1], -1),
                   el("span", "lkp-gl", L[2]), badge("lkp-class", F.k), badge("lkp-sub", F.sc || ""));
    add(main, head, line("lkp-meta", W.stem, F.st), line("lkp-meta", W["class"], F.k),
        F.kn ? el("p", "lkp-meta mute", F.kn.join(" · ")) : null,
        line("lkp-meta", W.pos, (F.p || []).join(", ")),
        F.sc ? line("lkp-meta", W.subclass, F.sc + (subNote(F.sc) ? " · " + subNote(F.sc) : "")) : null);
    (F.fa || []).forEach(function (f) { add(main, line("lkp-meta", f[0], f[1])); });
    (F.x || []).forEach(function (x) {
      add(main, add(el("p", "lkp-meta lkp-exception"), badge("lkp-exc", D.xmark || ""),
                    document.createTextNode(" " + x)));
    });
    if (F.l && W.lects) {
      var p = add(el("p", "lkp-meta"), el("strong", "", W.lects + " "));
      F.l.forEach(function (x, i) {
        add(p, document.createTextNode((i ? " · " : "") + D.lects[x[0]][1] + (x[1] ? " (" + x[1] + ")" : "")),
            x[2] && W.lect_recorded ? document.createTextNode(" ") : null,
            x[2] && W.lect_recorded ? el("span", "lkp-mark", W.lect_recorded) : null);
      });
      main.appendChild(p);
    }
    if (ev && (ev[1] || ev[2])) {
      add(main, add(el("div", "lkp-evidence lkp-ev-" + L[5]), el("strong", "", ev[1]),
                    document.createTextNode(" " + (ev[2] || ""))));
    }
    if (F.m && W.meanings) {
      var ul = el("ul", "lkp-meanings");
      F.m.forEach(function (m) {
        var li = add(el("li"), el("strong", "", m[0]), document.createTextNode(" "),
                     el("span", "mute", (D.bases[m[1]] || m[1]) + (m[2] != null ? " · " + D.lects[m[2]][1] : "")));
        if (m[3] != null) cited(li, F.u[m[3]]);
        ul.appendChild(li);
      });
      add(main, el("h3", "", W.meanings), ul);
    }
    add(main, merged(F), pairs(F), closed(F));
    if (W.hyphens) {
      var sw = el("label", "lkp-switch"), box0 = el("input");
      box0.type = "checkbox";
      box0.checked = marks;
      box0.addEventListener("change", function () {
        marks = box0.checked;
        try { window.localStorage.setItem(KEEP, marks ? "1" : "0"); } catch (e) { /* storage refused */ }
        render(L, F);
      });
      add(main, add(sw, box0, document.createTextNode(" " + W.hyphens)));
    }
    D.groups.forEach(function (G, gi) { add(main, group(F, gi, cols)); });
    if (D.differs && D.differs[1] && main.querySelector(".lkp-diff")) {
      add(main, el("p", "lkp-note lkp-diff-note", D.differs[1]));
    }
    var box = el("div", "lkp-detail");
    box.id = "lkp-detail";
    box.hidden = true;
    main.appendChild(box);
  }

  /* ── the address ── */
  function named(hash) {
    var want;
    try { want = decodeURIComponent(hash.replace(/^#/, "")); } catch (e) { return null; }
    if (!want) return null;
    var low = want.toLowerCase().replace(/_/g, " "), found = null;
    D.lex.some(function (L) { if (L[0] === want) found = L; return found; });
    if (!found) D.lex.some(function (L) { if (L[1].toLowerCase() === low) found = L; return found; });
    return found;
  }
  search.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(buildList, 120);
  });
  window.addEventListener("hashchange", function () {
    var L = named(location.hash);
    if (L && L[0] !== active) open(L);
  });
  filterRow(W.lect_filter, "lect", D.lects.map(function (x, i) { return [i, x[2]]; }));
  filterRow(W.class_filter, "cls", D.classes.map(function (x) { return [x[0], x[1]]; }));
  filterRow(W.subclass_filter, "sub", (D.subs || []).map(function (x) { return [x[0], x[0]]; }));
  var first = named(location.hash);
  buildList();
  if (first) open(first);
  else if (location.hash.length > 1 && W.not_found) {
    main.insertBefore(el("p", "lkp-fail", fill(W.not_found, { word: location.hash.slice(1) })), main.firstChild);
  } else if (D.lex.length) open(D.lex[0]);
})();
