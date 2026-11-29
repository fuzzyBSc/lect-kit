/* Braille downloads. The page carries one mount (.lectkit-braille) naming the store's braille
   rules (data-rules), the site's word tables (data-words) and the word finder's script
   (data-finder). This script is the engine of lectkit/braille.py in the browser: it
   walks the page into blocks, writes non-lect text in the store's print code and each
   lect word by the lect's rules, checks that every lect word comes back from its cells
   spelled as it went in, and refuses to save a file when one does not. A lect word is an
   entry of a tagged element (data-syl); nothing is guessed from a spelling. The script
   holds no cell table, no wording and no selectors of a project: all of it is the rules'.

   window.LKBraille = {ready, cells, back, roundTrip, build(root)}. Under Node the module
   exports create(rules, tables, finder) for tests. */
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (typeof window !== "undefined" && typeof document !== "undefined") api.boot(window, document);
})(this, function () {
  "use strict";

  var BLANK = String.fromCharCode(0x2800);
  var PAGE = "\f";
  var SPACES = [9, 10, 11, 12, 13, 32, 0xa0, 0x1680, 0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005, 0x2006,
                0x2007, 0x2008, 0x2009, 0x200a, 0x2028, 0x2029, 0x202f, 0x205f, 0x3000];
  var SPACE = {};
  SPACES.forEach(function (n) { SPACE[String.fromCharCode(n)] = true; });
  var INDENTS = { heading: [0, 2], paragraph: [2, 0], item: [0, 2], pre: [0, 2] };
  var NEVER = { SCRIPT: 1, STYLE: 1, TEMPLATE: 1, NOSCRIPT: 1 };
  var BLOCKS = {};
  ("P DIV TABLE UL OL LI PRE BLOCKQUOTE H1 H2 H3 H4 H5 H6 SECTION ARTICLE HR DETAILS SUMMARY DL DT DD " +
   "FIGURE FIGCAPTION MAIN HEADER FOOTER ASIDE").split(" ").forEach(function (t) { BLOCKS[t] = true; });

  function fill(pattern, values) {
    return String(pattern || "").replace(/\{(\w+)\}/g, function (m, k) {
      return Object.prototype.hasOwnProperty.call(values, k) ? values[k] : m;
    });
  }
  function sign(value) {
    return (value || []).map(function (c) {
      var n = 0;
      c.forEach(function (d) { n |= 1 << (d - 1); });
      return String.fromCharCode(0x2800 + n);
    }).join("");
  }
  function signs(table) {
    var out = {};
    Object.keys(table || {}).forEach(function (k) { out[k] = sign(table[k]); });
    return out;
  }
  function has(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  function isLetter(ch) { return /\p{L}/u.test(ch); }
  function isSaid(ch) { return /[\p{L}\p{N}]/u.test(ch); }
  function isCapital(ch) { return ch !== ch.toLowerCase() && ch === ch.toUpperCase(); }
  function isMark(ch) { var n = ch.charCodeAt(0); return ch.length === 1 && n >= 0x300 && n <= 0x36f; }
  function hex(ch) {
    var h = ch.codePointAt(0).toString(16).toUpperCase();
    return h.length < 4 ? "0000".slice(h.length) + h : h;
  }
  function splitSpaces(text) {
    /* the text cut into stretches of spaces and stretches of anything else */
    var out = [], cur = "", sp = null;
    Array.from(text).forEach(function (ch) {
      var s = !!SPACE[ch];
      if (sp !== null && s !== sp) { out.push({ text: cur, space: sp }); cur = ""; }
      cur += ch;
      sp = s;
    });
    if (cur) out.push({ text: cur, space: sp });
    return out;
  }

  /* `rules`: braille/rules.json. `tables`: assets/words.json. `finder`: the site's word
     finder (LKWords), whose create(tables) gives key, split and words. */
  function create(rules, tables, finder) {
    var p = rules.print || {}, lect = rules.lect || {}, walk = rules.walk || {}, o = rules.output || {};
    var orth = tables.orthography || {};
    var brk = orth.break_marker || "";
    var foldCase = (orth.fold || {}).case !== false, foldMarks = (orth.fold || {}).marks !== false;
    var placeholder = tables.placeholder || "_";
    var width = rules.geometry.cells, pageLines = rules.geometry.lines;
    var letters = signs(p.letters), digits = signs(p.digits), punct = signs(p.punctuation);
    var modifiers = signs(p.modifiers), ind = {};
    ["capital", "capital_word", "number", "grade1", "note_open", "note_close"].forEach(function (k) {
      ind[k] = p.indicators && p.indicators[k] ? sign(p.indicators[k]) : "";
    });
    var numberMarks = (p.number_marks || []).map(String);
    var alphabets = (p.alphabets || []).map(function (a) { return { ind: sign(a.indicator), letters: a.letters || {} }; });
    var sub = p.subscripts || {}, subSign = sub.indicator ? sign(sub.indicator) : "", subDigits = sub.digits || {};
    var quotes = {};
    Object.keys(p.quotes || {}).forEach(function (k) { quotes[k] = [sign(p.quotes[k].open), sign(p.quotes[k].close)]; });
    var named = p.named || {}, drop = {}, dropCats = [];
    (p.drop || []).forEach(function (c) { drop[c] = true; });
    (p.drop_categories || []).forEach(function (c) {
      try { dropCats.push(new RegExp("^\\p{General_Category=" + c + "}$", "u")); } catch (e) { /* not a category */ }
    });
    var runs = p.runs || [], unknown = p.unknown || "";
    var digitSigns = {};
    Object.keys(digits).forEach(function (k) { digitSigns[digits[k]] = true; });

    var own = signs(lect.graphemes), markerSigns = signs(lect.segment_markers);
    var breakSign = lect.break_marker && lect.break_marker !== "none" ? sign(lect.break_marker) : "";
    var wordInd = lect.word ? sign(lect.word) : "";
    var ps = lect.passage || {};
    var passOpen = ps.open ? sign(ps.open) : "", passClose = ps.close ? sign(ps.close) : "", passFrom = ps.from || 0;
    var lectCapital = (lect.capital || "indicator") === "indicator";

    /* the orthography with every marker the braille rules know */
    var markers = {};
    (orth.segment_markers || []).concat(Object.keys(markerSigns)).forEach(function (m) { if (m !== brk) markers[m] = true; });
    var W = finder.create({
      orthography: { graphemes: orth.graphemes, break_marker: brk, segment_markers: Object.keys(markers).sort(),
                     fold: { case: foldCase, marks: foldMarks } },
      syllable_marker: tables.syllable_marker, placeholder: placeholder
    });
    var onPage = finder.create(tables);      /* finds words as the tagging found them */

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
    var graphemes = {};
    (orth.graphemes || []).forEach(function (g) { graphemes[folded(g)] = true; });
    var signOf = {}, reading = [];
    Object.keys(graphemes).sort().forEach(function (g) {
      signOf[g] = has(own, g) ? own[g] : Array.from(g).map(function (c) { return letters[c] || ""; }).join("");
      reading.push([signOf[g], "g", g]);
    });
    Object.keys(markers).sort().forEach(function (m) { reading.push([markerSigns[m] || "", "m", m]); });
    if (breakSign) reading.push([breakSign, "b", brk]);
    if (lectCapital && ind.capital) reading.push([ind.capital, "c", ""]);
    reading = reading.filter(function (r) { return r[0]; });
    reading.sort(function (a, b) { return b[0].length - a[0].length || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0); });

    /* ── lect words ── */
    function pieces(word) {
      var out = [], cur = "", ok = false, i;
      Array.from(folded(word)).forEach(function (ch) {
        if (markers[ch]) { out.push(["p", cur], ["m", ch]); cur = ""; } else cur += ch;
      });
      out.push(["p", cur]);
      out = out.filter(function (x) { return x[1]; });
      for (i = 0; i < out.length; i++) {
        if (out[i][0] !== "p") continue;
        if (W.key(out[i][1]) == null) return null;
        ok = true;
      }
      return ok ? out : null;
    }
    function spelling(word) {
      var ps = pieces(word);
      if (!ps) return null;
      return ps.map(function (x) { return x[0] === "p" ? W.key(x[1]) : x[1]; }).join("");
    }
    function cells(word) {
      var ps = pieces(word), f, at = 0, out = "", cap = lectCapital ? ind.capital : "";
      if (!ps) return null;
      word = String(word);
      f = folded(word);
      ps.forEach(function (x) {
        if (x[0] === "m") { at = f.indexOf(x[1], at) + 1; out += markerSigns[x[1]] || ""; return; }
        var key = W.key(x[1]), pos = 0;
        W.split(x[1]).forEach(function (g) {
          if (brk && key.startsWith(brk, pos)) { out += breakSign; pos += brk.length; }
          pos += g.length;
          at = f.indexOf(g, at);
          out += (isCapital(word.charAt(at)) ? cap : "") + signOf[g];
          at += g.length;
        });
      });
      return out;
    }
    function back(br) {
      var units = [], i = 0, k, hit, out = "", run = [];
      br = String(br);
      while (i < br.length) {
        hit = null;
        for (k = 0; k < reading.length && !hit; k++) if (br.startsWith(reading[k][0], i)) hit = reading[k];
        if (!hit) return null;
        units.push(hit);
        i += hit[0].length;
      }
      function close() {
        if (run.length) out += W.key(run.join(breakSign ? "" : brk));
        run = [];
      }
      units.forEach(function (u) {
        if (u[1] === "m") { close(); out += u[2]; } else if (u[1] !== "c") run.push(u[2]);
      });
      close();
      return out;
    }
    function roundTrip(word) {
      var c = cells(word), b;
      if (c == null) return { ok: false, back: null };
      b = back(c);
      return { ok: b != null && b === spelling(word) && W.key(b) === W.key(word), back: b };
    }

    /* ── text that is not lect material ── */
    function note(text) {
      return ind.note_open + String(text).split(/\s+/).filter(Boolean).map(function (w) {
        return printWord(w, null, true);
      }).join(BLANK) + ind.note_close;
    }
    function symbol(ch, noted) {
      if (has(named, ch)) return noted ? "" : note(named[ch]);
      if (drop[ch] || noted || !unknown || dropCats.some(function (re) { return re.test(ch); })) return "";
      return note(unknown.replace("{code}", hex(ch)));
    }
    function inRun(run, ch) {
      return run.ranges.some(function (r) { return r[0] <= ch && ch <= r[1]; });
    }
    function printWord(s, state, noted) {
      var st = state || { numeric: false }, out = "", chars, i = 0, ch, nxt, was, low, mods, names, alpha, run;
      var ls = Array.from(s).filter(isLetter);
      if (ind.capital_word && ls.length >= 2 && ls.every(isCapital)) { out += ind.capital_word; s = s.toLowerCase(); }
      chars = Array.from(s.normalize("NFD"));
      while (i < chars.length) {
        ch = chars[i];
        nxt = i + 1 < chars.length ? chars[i + 1] : "";
        i++;
        if (has(digits, ch)) {
          if (!st.numeric) { out += ind.number; st.numeric = true; }
          out += digits[ch];
          continue;
        }
        if (st.numeric && numberMarks.indexOf(ch) >= 0 && has(digits, nxt) && has(punct, ch)) { out += punct[ch]; continue; }
        if (has(subDigits, ch)) {
          out += subSign + ind.number + (digits[subDigits[ch]] || "");
          st.numeric = false;
          continue;
        }
        was = st.numeric;
        st.numeric = false;
        low = ch.toLowerCase();
        if (has(letters, low)) {
          mods = "";
          names = [];
          while (i < chars.length && isMark(chars[i])) {
            if (has(modifiers, chars[i])) mods += modifiers[chars[i]]; else names.push(chars[i]);
            i++;
          }
          if (was && digitSigns[letters[low]]) out += ind.grade1;
          out += mods + (ch !== low ? ind.capital : "") + letters[low];
          names.forEach(function (n) { out += symbol(n, noted); });
          continue;
        }
        if (has(punct, ch)) { out += punct[ch]; continue; }
        if (has(quotes, ch)) { out += quotes[ch][nxt && isSaid(nxt) ? 0 : 1]; continue; }
        alpha = alphabets.filter(function (a) { return has(a.letters, low) && has(letters, a.letters[low]); })[0];
        if (alpha) { out += alpha.ind + (ch !== low ? ind.capital : "") + letters[alpha.letters[low]]; continue; }
        run = runs.filter(function (r) { return inRun(r, ch); })[0];
        if (run && !has(named, ch)) {
          while (i < chars.length && inRun(run, chars[i])) i++;
          out += noted ? "" : note(run.say || "");
          continue;
        }
        out += symbol(ch, noted);
      }
      return out;
    }

    /* ── words, runs and indicators ── */
    function transcribe(segs, report) {
      var lines = [[]], word = [], out = [];
      function flush() { if (word.length) lines[lines.length - 1].push(word); word = []; }
      (segs || []).forEach(function (seg) {
        var text, c;
        if (seg.br) { flush(); lines.push([]); return; }
        text = String(seg.text || "");
        if (seg.lect && text) {
          c = cells(text);
          if (c == null) {
            if (report) report.outside = (report.outside || 0) + 1;
          } else {
            if (report && !roundTrip(text).ok) (report.failures = report.failures || []).push(text);
            word.push([text, c]);
            return;
          }
        }
        splitSpaces(text).forEach(function (piece) {
          if (piece.space) flush(); else word.push([piece.text, null]);
        });
      });
      flush();
      lines.forEach(function (ws) {
        var isLect = ws.map(function (w) {
          return w.some(function (x) { return x[1] != null; }) &&
            !w.some(function (x) { return x[1] == null && Array.from(x[0]).some(isSaid); });
        });
        var role = ws.map(function () { return "word"; }), i = 0, j, k, done = [];
        while (i < ws.length) {
          j = i;
          while (j < ws.length && isLect[j]) j++;
          if (j > i && passFrom && j - i >= passFrom && passOpen) {
            for (k = i; k < j; k++) role[k] = "inside";
            role[i] = "open";
            role[j - 1] = "close";
            if (j - i === 1) role[i] = "only";
          }
          i = Math.max(j, i + 1);
        }
        ws.forEach(function (w, n) {
          var st = { numeric: false }, s = "", seen = 0, r = role[n];
          var count = w.filter(function (x) { return x[1] != null; }).length;
          w.forEach(function (x) {
            if (x[1] == null) { s += printWord(x[0], st); return; }
            st.numeric = false;
            seen++;
            if (r === "word" || !isLect[n]) s += wordInd;
            else if ((r === "open" || r === "only") && seen === 1) s += passOpen;
            s += x[1];
            if ((r === "close" || r === "only") && isLect[n] && seen === count) s += passClose;
          });
          if (s) done.push(s);
        });
        out.push(done);
      });
      return out;
    }

    /* ── layout ── */
    function indent(kind) {
      var v = (walk.indent || {})[kind];
      return v || INDENTS[kind];
    }
    function wrap(words, first, rest, lines) {
      var cur = BLANK.repeat(first), empty = true, take;
      words.forEach(function (w) {
        while (w.length > width - cur.length - (empty ? 0 : 1)) {
          if (!empty) { lines.push(cur); cur = BLANK.repeat(rest); empty = true; continue; }
          take = width - cur.length;
          lines.push(cur + w.slice(0, take));
          w = w.slice(take);
          cur = BLANK.repeat(rest);
        }
        if (w) { cur += (empty ? "" : BLANK) + w; empty = false; }
      });
      if (!empty) lines.push(cur);
    }
    function coverBlocks() {
      return (rules.cover || []).map(function (b) {
        var text = has(b, "heading") ? b.heading : b.text, segs = [], last = 0, re = /\{([^{}]+)\}/g, m;
        while ((m = re.exec(text))) {
          segs.push({ text: text.slice(last, m.index) });
          m[1].split(/\s+/).filter(Boolean).forEach(function (w, n) {
            if (n) segs.push({ text: " " });
            segs.push({ text: w, lect: true });
          });
          last = re.lastIndex;
        }
        segs.push({ text: text.slice(last) });
        return has(b, "heading") ? { kind: "heading", level: Number(b.level) || 1, segs: segs } : { kind: "para", segs: segs };
      });
    }
    function layout(blocks, report) {
      var lines = [], pages = [[]], centre = walk.centre || 0;
      blocks.forEach(function (b) {
        var rows, text, ind2;
        if (b.kind === "page") { lines.push(PAGE); return; }
        if (b.kind === "pre") {
          String(b.text || "").replace(/\n+$/, "").split("\n").forEach(function (line) {
            var ws = transcribe([{ text: line }], report)[0];
            if (ws.length) wrap(ws, indent("pre")[0], indent("pre")[1], lines); else lines.push("");
          });
          return;
        }
        rows = transcribe(b.segs || [], report);
        if (b.kind === "heading") {
          text = [].concat.apply([], rows).join(BLANK);
          if (!text) return;
          if (lines.length && lines[lines.length - 1] !== "" && lines[lines.length - 1] !== PAGE) lines.push("");
          if ((Number(b.level) || 1) <= centre && text.length <= width) {
            lines.push(BLANK.repeat(Math.floor((width - text.length) / 2)) + text, "");
          } else wrap(text.split(BLANK), indent("heading")[0], indent("heading")[1], lines);
          return;
        }
        ind2 = indent(b.kind === "item" ? "item" : "paragraph");
        rows.forEach(function (ws, n) {
          if (ws.length) wrap(ws, n === 0 || b.kind === "item" ? ind2[0] : ind2[1], ind2[1], lines);
        });
      });
      lines.forEach(function (line) {
        var page;
        if (line === PAGE || pages[pages.length - 1].length >= pageLines) pages.push([]);
        page = pages[pages.length - 1];
        if (line !== PAGE && (page.length || line)) {
          while (line.length && line.charAt(line.length - 1) === BLANK) line = line.slice(0, -1);
          page.push(line);
        }
      });
      return pages.filter(function (pg) { return pg.length; });
    }
    function documentOf(blocks, report) {
      var cover = coverBlocks();
      return layout(cover.length ? cover.concat([{ kind: "page" }], blocks) : blocks, report);
    }
    function encode(pages) {
      var end = o.line_end == null ? "\n" : o.line_end, brkPage = o.page_break == null ? "\f" : o.page_break;
      return pages.map(function (pg) {
        return pg.map(function (line) {
          if (o.encoding !== "brf") return line;
          return Array.from(line).map(function (c) { return o.table.charAt(c.charCodeAt(0) - 0x2800); }).join("");
        }).join(end);
      }).join(end + brkPage) + end;
    }

    /* ── a page as blocks ── */
    var skip = (walk.skip || []).join(", ");
    function left(el) {
      return NEVER[el.tagName] || (el.classList && el.classList.contains("lectkit-braille")) ||
        el.hasAttribute("hidden") || el.classList.contains("lectkit-braille-part") || (skip && el.matches(skip));
    }
    function tagged(el, segs, report) {
      var text = el.textContent, entries = (el.getAttribute("data-syl") || "").trim().split(/\s+/);
      var ws = onPage.words(text), at = 0;
      if (ws.length !== entries.length) {
        if (report) report.uneven = (report.uneven || 0) + 1;
        segs.push({ text: text });
        return;
      }
      ws.forEach(function (w, i) {
        if (entries[i] === placeholder) return;
        segs.push({ text: text.slice(at, w.start) }, { text: w.text, lect: true });
        at = w.end;
      });
      segs.push({ text: text.slice(at) });
    }
    function inline(node, segs, report) {
      Array.from(node.childNodes).forEach(function (ch) {
        if (ch.nodeType === 3) { segs.push({ text: ch.nodeValue }); return; }
        if (ch.nodeType !== 1 || left(ch)) return;
        if (ch.tagName === "BR") { segs.push({ br: true }); return; }
        if (ch.hasAttribute("data-syl")) { tagged(ch, segs, report); return; }
        inline(ch, segs, report);
      });
      return segs;
    }
    function flat(segs) {
      return segs.map(function (s) { return s.br ? { text: " " } : s; });
    }
    function tableBlocks(table, blocks, report) {
      var conf = walk.table || {}, pattern = String(conf.cell || "{header}{value}").split(/(\{header\}|\{value\})/);
      var heads = Array.from(table.querySelectorAll("thead th")).map(function (th) { return flat(inline(th, [], report)); });
      Array.from(table.querySelectorAll("tr")).forEach(function (tr) {
        var cellsOf = Array.from(tr.children || []).filter(function (c) { return c.tagName === "TD" || c.tagName === "TH"; });
        var segs = [];
        if (tr.parentNode && tr.parentNode.tagName === "THEAD") return;
        cellsOf.forEach(function (c, i) {
          var head = heads[i] && heads[i].some(function (s) { return /\S/.test(s.text); }) ? heads[i] : null;
          if (i) segs.push({ text: conf.between == null ? " " : conf.between });
          if (!head) { segs.push.apply(segs, inline(c, [], report)); return; }
          pattern.forEach(function (part) {
            if (part === "{header}") segs.push.apply(segs, head);
            else if (part === "{value}") segs.push.apply(segs, inline(c, [], report));
            else if (part) segs.push({ text: part });
          });
        });
        if (segs.length) blocks.push({ kind: "item", segs: segs });
      });
    }
    function hasBlockChild(el) {
      return Array.from(el.children || []).some(function (c) { return BLOCKS[c.tagName]; });
    }
    function blocksOf(rootEl, report, blocks) {
      var buffer = [];
      blocks = blocks || [];
      function flushBuffer() {
        if (buffer.some(function (s) { return s.br || /\S/.test(s.text); })) blocks.push({ kind: "para", segs: buffer });
        buffer = [];
      }
      Array.from(rootEl.childNodes).forEach(function (ch) {
        var tag;
        if (ch.nodeType === 3) { buffer.push({ text: ch.nodeValue }); return; }
        if (ch.nodeType !== 1 || left(ch)) return;
        tag = ch.tagName;
        if (!BLOCKS[tag]) {
          if (ch.hasAttribute("data-syl")) tagged(ch, buffer, report);
          else if (tag === "BR") buffer.push({ br: true });
          else inline(ch, buffer, report);
          return;
        }
        flushBuffer();
        if (/^H[1-6]$/.test(tag)) blocks.push({ kind: "heading", level: Number(tag.charAt(1)), segs: inline(ch, [], report) });
        else if (tag === "HR") return;
        else if (tag === "PRE") blocks.push({ kind: "pre", text: ch.textContent });
        else if (tag === "TABLE") tableBlocks(ch, blocks, report);
        else if (hasBlockChild(ch)) blocksOf(ch, report, blocks);
        else blocks.push({ kind: tag === "LI" ? "item" : "para", segs: inline(ch, [], report) });
      });
      flushBuffer();
      return blocks;
    }

    /* The braille of blocks, or of what is under `rootEl`: no file when a word fails. */
    function buildBlocks(blocks, report) {
      var pages = documentOf(blocks, report);
      var failures = report.failures || [];
      return { brf: failures.length ? null : encode(pages), pages: pages.length, failures: failures,
               outside: report.outside || 0, uneven: report.uneven || 0 };
    }
    function build(rootEl) {
      var report = {};
      return buildBlocks(blocksOf(rootEl, report), report);
    }

    return { cells: cells, back: back, spelling: spelling, roundTrip: roundTrip, printWord: printWord,
             note: note, transcribe: transcribe, layout: layout, document: documentOf, encode: encode,
             coverBlocks: coverBlocks, blocks: blocksOf, build: build, buildBlocks: buildBlocks, rules: rules };
  }

  /* ── the control ── */
  function slug(s) {
    return String(s || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "").slice(0, 60);
  }
  function glob(pattern) {
    /* a path pattern in which * stands for any run of characters */
    return new RegExp("^" + String(pattern).split("*").map(function (s) {
      return s.replace(/[^\w\s-]/g, "\\$&");
    }).join(".*") + "$");
  }
  function control(engine, mount, win, doc) {
    var rules = engine.rules, w = rules.wording || {}, walk = rules.walk || {};
    function first(list, within) {
      var i, el = null;
      for (i = 0; i < (list || []).length && !el; i++) el = within.querySelector(list[i]);
      return el;
    }
    function contentRoot(d) { return first(walk.root, d) || d.body; }
    var rootEl = contentRoot(doc);
    var status = doc.createElement("span");
    status.className = "lectkit-braille-status";
    status.setAttribute("aria-live", "polite");
    function save(name, text) {
      var a = doc.createElement("a");
      a.href = win.URL.createObjectURL(new win.Blob([text], { type: "text/plain" }));
      a.download = name;
      doc.body.appendChild(a);
      a.click();
      win.setTimeout(function () { win.URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    }
    function finish(result, pattern, id) {
      if (result.failures.length) { status.textContent = fill(w.failed, { n: result.failures.length }); return false; }
      save(fill(pattern, { title: slug(doc.title), id: slug(id || "") }), result.brf);
      status.textContent = fill(w.done, { pages: result.pages });
      return true;
    }
    function button(text, on) {
      var b = doc.createElement("button");
      b.type = "button";
      b.className = "lectkit-braille-button";
      b.textContent = text;
      b.addEventListener("click", function (e) { e.preventDefault(); on(b); });
      mount.appendChild(b);
      return b;
    }
    function thisPage() {
      return finish(engine.build(rootEl), w.file);
    }
    function collection(b) {
      var wanted = glob(mount.getAttribute("data-links")), seen = {}, urls = [], blocks = [], report = {};
      Array.from(rootEl.querySelectorAll("a[href]")).forEach(function (a) {
        var href = String(a.getAttribute("href")).split("#")[0];
        if (wanted.test(href) && !seen[href]) { seen[href] = true; urls.push(href); }
      });
      if (!urls.length) { status.textContent = w.nothing; return Promise.resolve(false); }
      b.disabled = true;
      return urls.reduce(function (before, url, i) {
        return before.then(function () {
          status.textContent = fill(w.building, { n: i + 1, total: urls.length });
          return win.fetch(url);
        }).then(function (r) {
          if (!r.ok) throw new Error(url);
          return r.text();
        }).then(function (html) {
          var d = new win.DOMParser().parseFromString(html, "text/html");
          if (blocks.length) blocks.push({ kind: "page" });
          engine.blocks(contentRoot(d), report, blocks);
        });
      }, Promise.resolve()).then(function () {
        return finish(engine.buildBlocks(blocks, report), w.collection_file || w.file);
      }).then(null, function (err) {
        status.textContent = fill(w.error, { error: err && err.message ? err.message : "" });
        return false;
      }).then(function (done) { b.disabled = false; return done; });
    }
    /* A page made of parts offers each part as a file of its own, and no file of the whole. */
    var each = [];
    ((walk.parts || {}).each || []).forEach(function (sel) {
      Array.from(rootEl.querySelectorAll(sel)).forEach(function (p) { if (each.indexOf(p) < 0) each.push(p); });
    });
    each.forEach(function (part) {
      var b = doc.createElement("button"), at = null, j;
      b.type = "button";
      b.className = "lectkit-braille-button lectkit-braille-part";
      b.textContent = w.part;
      b.addEventListener("click", function (e) {
        e.preventDefault();
        finish(engine.build(part), w.part_file, part.getAttribute("id"));
      });
      for (j = 0; j < ((walk.parts || {}).place || []).length && !at; j++) at = part.querySelector(walk.parts.place[j]);
      if (at) at.after(b); else part.prepend(b);
    });
    if (!each.length) button(w.page, thisPage);
    if (mount.getAttribute("data-links")) button(mount.getAttribute("data-label") || w.collection || w.page, collection);
    mount.appendChild(status);
    var place = first(walk.place, rootEl);
    if (place) place.after(mount); else rootEl.prepend(mount);
    return { page: thisPage, collection: collection, status: status };
  }

  function boot(win, doc) {
    var mount = doc.querySelector(".lectkit-braille[data-rules]"), me = doc.currentScript, link, engine = null, ready;
    if (!mount) return null;
    /* The style sits beside this script. Nothing it styles exists until the script runs. */
    if (me && me.src) {
      link = doc.createElement("link");
      link.rel = "stylesheet";
      link.href = me.src.replace(/[.]js([?#].*)?$/, ".css");
      doc.head.appendChild(link);
    }
    function json(url) {
      return win.fetch(url).then(function (r) {
        if (!r.ok) throw new Error(url);
        return r.json();
      });
    }
    function finder() {
      if (win.LKWords) return Promise.resolve(win.LKWords);
      return new Promise(function (resolve, reject) {
        var s = doc.createElement("script");
        s.src = mount.getAttribute("data-finder");
        s.onload = function () { if (win.LKWords) resolve(win.LKWords); else reject(new Error(s.src)); };
        s.onerror = function () { reject(new Error(s.src)); };
        doc.head.appendChild(s);
      });
    }
    ready = Promise.all([json(mount.getAttribute("data-rules")), json(mount.getAttribute("data-words")), finder()])
      .then(function (got) {
        engine = create(got[0], got[1], got[2]);
        control(engine, mount, win, doc);
        return engine;
      });
    ready.then(null, function () { /* no rules, no tables or no finder: no control */ });
    win.LKBraille = {
      ready: ready,
      cells: function (word) { return engine ? engine.cells(word) : null; },
      back: function (br) { return engine ? engine.back(br) : null; },
      roundTrip: function (word) { return engine ? engine.roundTrip(word) : { ok: false, back: null }; },
      build: function (rootEl) { return engine ? engine.build(rootEl || doc.body) : null; }
    };
    return win.LKBraille;
  }

  return { create: create, control: control, boot: boot, fill: fill };
});
