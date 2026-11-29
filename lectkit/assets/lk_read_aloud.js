/* Reading a page aloud. The page carries one mount (.lectkit-read-aloud) whose data-conf is the
   store's configuration (lectkit/read_aloud.py sets out its keys). This script walks the
   page into parts in reading order: a stretch of text is spoken by the browser's own
   voice, and a lect word is played by the site's sound (window.LKSound) when that is
   present. A lect word is an entry of a tagged element (data-syl); nothing is guessed from
   a spelling. The script holds no wording, no selectors of a project and no language
   table: every label, selector and substitution is the configuration's.

   window.LKReadAloud = {parts(root), start(root), stop(), state()}. Under Node the module
   exports create(conf, env) and the text functions, for tests. */
(function (root, factory) {
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (typeof window !== "undefined" && typeof document !== "undefined") api.boot(window, document);
})(this, function () {
  "use strict";

  var PLACEHOLDER = "_";
  var NEVER = { SCRIPT: 1, STYLE: 1, TEMPLATE: 1, NOSCRIPT: 1 };
  var BLOCK = /^(P|LI|TR|TD|TH|H[1-6]|DIV|SECTION|ARTICLE|TABLE|UL|OL|DL|BLOCKQUOTE|PRE|DD|DT|FIGURE|FIGCAPTION|SUMMARY|DETAILS|BUTTON)$/;
  var SAID = /[\p{L}\p{N}]/u;

  function fill(pattern, values) {
    return String(pattern || "").replace(/\{(\w+)\}/g, function (m, k) {
      return Object.prototype.hasOwnProperty.call(values, k) ? values[k] : m;
    });
  }

  /* -- what the voice says for a run of text: the store's rules, in order -- */
  function shaped(op, v) {
    if (op === "spaced") return Array.from(v).join(" ");
    if (op === "round") return isNaN(Number(v)) || v === "" ? v : String(Math.round(Number(v)));
    if (op === "lower") return v.toLowerCase();
    if (op === "sentence") return v.charAt(0) + v.slice(1).toLowerCase();
    return v;
  }
  function substitute(text, rules) {
    (rules || []).forEach(function (rule) {
      var re, flags = String(rule.flags || "");
      try { re = new RegExp(rule.match, flags.indexOf("g") < 0 ? flags + "g" : flags); } catch (e) { return; }
      text = text.replace(re, function () {
        var args = arguments;
        return String(rule.say).replace(/\$\{(\w+):(\d+)\}|\$(\d)/g, function (m, op, n, d) {
          var v = args[Number(op ? n : d)];
          return shaped(op, typeof v === "string" ? v : "");
        });
      });
    });
    return text;
  }

  /* -- sentences: the parts back and forward step by -- */
  function upper(c) { return !!c && c !== c.toLowerCase() && c === c.toUpperCase(); }
  function sentences(t, end) {
    var out = [], start = 0, depth = 0, quoted = false, i, j, c, m;
    var ends = function (ch) { return !!ch && end.indexOf(ch) >= 0; };
    for (i = 0; i < t.length; i++) {
      c = t[i];
      if (c === "(" || c === "[") depth++;
      else if ((c === ")" || c === "]") && depth) depth--;
      else if ((c === '"' && quoted) || c === "\u201d") {
        quoted = false;
        /* a quoted sentence before a new one ends a sentence too */
        m = /^\s+["\u201c]?(\S)/.exec(t.slice(i + 1));
        if (!depth && ends(t[i - 1]) && m && upper(m[1])) {
          out.push(t.slice(start, i + 1));
          start = i + 1;
        }
      } else if (c === '"' || c === "\u201c") quoted = true;
      else if (ends(c) && !depth && !quoted) {
        /* an initial standing alone is not the end of a sentence */
        if (c === "." && upper(t[i - 1]) && (i < 2 || /\s/.test(t[i - 2]))) continue;
        j = i + 1;
        while (j < t.length && ends(t[j])) j++;
        if (j < t.length && !/\s/.test(t[j])) continue;
        out.push(t.slice(start, j));
        start = j;
        i = j - 1;
      }
    }
    if (start < t.length) out.push(t.slice(start));
    return out.map(function (s) { return s.trim(); }).filter(Boolean);
  }

  /* Pause marks left where blocks were joined: a closing stop after text that already
     ends, and runs of stops left by empty blocks. */
  function tidy(t) {
    return t
      .replace(/^[.,;:\s]+/, "")
      .replace(/([.!?:;,]["\u201d\u2019)\]]|[!?:;,])(\s*\.)+(?=\s|$)/g, "$1")
      .replace(/\.(\s*\.)+(?=\s|$)/g, ".")
      .replace(/(["\u201d\u2019)\]])\s+\.(?=\s|$)/g, "$1.")
      .trim();
  }

  /* A bracket left alone at the edge of a sentence when a lect word split the text. */
  function balance(s) {
    var count = function (re) { return (s.match(re) || []).length; };
    s = s.trim();
    if (count(/\(/g) > count(/\)/g)) s = s.replace(/\s*\(\s*$/, "");
    if (count(/\)/g) > count(/\(/g)) s = /^\)/.test(s) ? s.replace(/^\)\s*/, "") : s.replace(/\)([^)]*)$/, "$1");
    return s.trim();
  }

  function create(conf, env) {
    env = env || {};
    var win = env.window || null, doc = env.document || null;
    var w = conf.wording || {};
    var skip = (conf.skip || []).join(", ");
    var notLect = (conf.not_lect || []).join(", ");
    var marks = conf.marks || {};
    var markSel = (marks.within || []).join(", "), markNames = marks.names || {};
    var end = (conf.sentences || {}).end || "";
    var pauses = conf.pauses || {};
    var headerFirst = !!(conf.tables || {}).header_first;
    var synth = win && win.speechSynthesis ? win.speechSynthesis : null;
    var canSpeak = !!(synth && win.SpeechSynthesisUtterance);

    var session = 0;          /* bumps on every start and stop; a stale callback checks it */
    var halts = [];           /* how to cut off the clip playing now */
    var lit = null;           /* the element marked as being read */
    var reading = null;       /* {root, parts, index, paused, bar} */
    var button = null, mount = null;

    function wordsOf(text) {
      var found = env.words ? env.words(text) : null, out = [], re = /\S+/g, m, t, a, b;
      if (found) return found;
      /* with no word finder: the words are the stretches between spaces that hold a
         letter, less the marks at their ends */
      while ((m = re.exec(text))) {
        t = m[0];
        if (!/[\p{L}]/u.test(t)) continue;
        a = t.search(/[\p{L}\p{M}]/u);
        b = t.length;
        while (b > a && !/[\p{L}\p{M}]/u.test(t[b - 1])) b--;
        out.push({ text: t.slice(a, b), start: m.index + a, end: m.index + b });
      }
      return out;
    }

    function shown(el) {
      if (el.hasAttribute("hidden")) return false;
      if (win && win.getComputedStyle) {
        var cs = win.getComputedStyle(el);
        if (cs && cs.display === "none") return false;
      }
      return true;
    }
    function boxed(el) {
      if (!win || !win.getComputedStyle) return false;
      var cs = win.getComputedStyle(el);
      return !!cs && !!cs.display && cs.display !== "inline";
    }
    function kids(el, names) {
      return Array.from(el.children || []).filter(function (c) { return names.indexOf(c.tagName) >= 0; });
    }

    /* The page in reading order: {text, node} for a stretch of text, {entry, el, text}
       for a lect word, with `punct` where a mark follows the word. */
    function parts(rootEl) {
      var out = [], buf = "", bufNode = null;
      function flush() {
        var t = buf.replace(/\s+/g, " ").trim();
        if (t) out.push({ text: t, node: bufNode });
        buf = "";
        bufNode = null;
      }
      function tagged(el) {
        var text = el.textContent;
        var entries = (el.getAttribute("data-syl") || "").trim().split(/\s+/);
        var ws = wordsOf(text), at = 0;
        if (ws.length !== entries.length || (notLect && el.closest(notLect))) {
          if (!bufNode) bufNode = el;
          buf += text;
          return;
        }
        ws.forEach(function (word, i) {
          if (entries[i] === PLACEHOLDER) return;
          if (!bufNode) bufNode = el;
          buf += text.slice(at, word.start);
          flush();
          out.push({ entry: entries[i], el: el, text: word.text });
          at = word.end;
        });
        if (!bufNode) bufNode = el;
        buf += text.slice(at);
      }
      function table(el) {
        var heads = Array.from(el.querySelectorAll("thead th")).map(function (th) {
          return th.textContent.replace(/\s+/g, " ").trim();
        });
        Array.from(el.querySelectorAll("tbody tr")).forEach(function (tr) {
          var all = kids(tr, ["TD", "TH"]);
          var cells = all.filter(function (c) { return c.textContent.trim(); });
          cells.forEach(function (td, k) {
            var i = all.indexOf(td);
            if (heads[i]) { buf += heads[i] + ", "; bufNode = td; }
            walk(td);
            buf = buf.replace(/\s+$/, "");
            buf += k === cells.length - 1 ? ". " : (i === 0 && !heads[0]) ? ": " : "; ";
            flush();
          });
        });
      }
      function walk(node) {
        Array.from(node.childNodes).forEach(function (ch) {
          var block, box, name;
          if (ch.nodeType === 3) {
            if (!bufNode && ch.nodeValue.trim()) bufNode = ch;
            buf += ch.nodeValue;
            return;
          }
          if (ch.nodeType !== 1 || NEVER[ch.tagName]) return;
          if (ch === mount || (reading && ch === reading.bar) || ch.classList.contains("lectkit-read-aloud-part")) return;
          if ((skip && ch.matches(skip)) || !shown(ch)) return;
          if (ch.tagName === "BR") { buf += " "; return; }
          /* a closed fold is hidden from a reader, so it is not read either */
          if (ch.tagName === "DETAILS" && !ch.hasAttribute("open") && !ch.open) return;
          if (ch.hasAttribute("data-syl")) { tagged(ch); return; }
          if (markSel && ch.matches(markSel)) {
            name = markNames[ch.textContent.trim()];
            if (name) { buf += " " + name + " "; return; }
          }
          if (headerFirst && ch.tagName === "TABLE" && ch.querySelector("thead th")) { flush(); table(ch); return; }
          block = BLOCK.test(ch.tagName);
          if (block) { buf += " "; flush(); }
          box = !block && boxed(ch);
          if (box) buf += " ";
          walk(ch);
          if (box) buf += " ";
          if (block) { buf += ". "; flush(); }
        });
      }
      walk(rootEl || contentRoot());
      flush();
      return tidied(out);
    }

    function tidied(list) {
      var out = [];
      list.forEach(function (p) {
        var raw, prev, lead, src;
        if (p.entry) { out.push(p); return; }
        raw = substitute(p.text, conf.say);
        prev = out[out.length - 1];
        /* a mark straight after a lect word belongs to that word, as its pause */
        if (prev && prev.entry && !prev.punct) {
          if (raw.trim() === ".") { prev.punct = "."; return; }
          lead = /^\s*([)\]"\u201d\u2019]*[.,;:!?\u2026]+[)\]"\u201d\u2019]*)/.exec(raw);
          if (lead) {
            prev.punct = lead[1].replace(/[)\]"\u201d\u2019]/g, "").charAt(0);
            raw = raw.slice(lead[0].length);
          }
        }
        raw = tidy(raw);
        if (!SAID.test(raw)) return;
        src = p.node && p.node.nodeType === 3 ? p.node.nodeValue.replace(/\s+/g, " ") : "";
        sentences(raw, end).forEach(function (s) {
          s = balance(s);
          if (!SAID.test(s)) return;
          out.push({ text: s, node: p.node || null, at: src ? src.indexOf(s.slice(0, 15)) : -1 });
        });
      });
      return out;
    }

    function contentRoot() {
      var i, el, list = conf.root || [];
      for (i = 0; i < list.length; i++) {
        el = doc.querySelector(list[i]);
        if (el) return el;
      }
      return doc.body;
    }

    /* -- playing -- */
    function voice() {
      var voices = synth.getVoices() || [], i, v;
      var has = function (tag) {
        return voices.filter(function (x) { return String(x.lang || "").toLowerCase().indexOf(tag) === 0; })[0];
      };
      for (i = 0; i < (conf.voices || []).length; i++) {
        v = has(String(conf.voices[i]).toLowerCase());
        if (v) return v;
      }
      return null;
    }
    function say(text, id) {
      return new Promise(function (resolve) {
        if (id !== session || !canSpeak) return resolve();
        var u = new win.SpeechSynthesisUtterance(text), v = voice();
        if (v) u.voice = v;
        u.lang = v ? v.lang : String((conf.voices || [""])[0]);
        u.onend = u.onerror = function () { resolve(); };
        synth.speak(u);
      });
    }
    function light(el) {
      if (lit) lit.classList.remove("lectkit-reading");
      lit = el || null;
      if (lit) lit.classList.add("lectkit-reading");
    }
    function home(p) {
      var el = p.el || (p.node ? (p.node.nodeType === 3 ? p.node.parentNode : p.node) : null);
      return el && reading && el !== reading.root && el !== doc.body && el.classList ? el : null;
    }
    function word(p, id) {
      var S = win.LKSound;
      if (!S || !S.speakable(p.entry)) return conf.without_sound === "skip" ? Promise.resolve() : say(p.text, id);
      return new Promise(function (resolve) {
        if (id !== session) return resolve();
        var finished = false;
        var done = function () { if (!finished) { finished = true; resolve(); } };
        halts.push(function () { if (S.stop) S.stop(); done(); });
        Promise.resolve(S.play(p.entry)).then(done, done);
      });
    }
    function wait(p) {
      var ms = 0;
      if (p.punct && (pauses.short_marks || "").indexOf(p.punct) >= 0) ms = pauses.short || 0;
      else if (p.punct && (pauses.long_marks || "").indexOf(p.punct) >= 0) ms = pauses.long || 0;
      return ms ? new Promise(function (resolve) { win.setTimeout(resolve, ms); }) : Promise.resolve();
    }

    function halt() {
      session++;
      if (synth) synth.cancel();
      var hs = halts;
      halts = [];
      hs.forEach(function (h) { h(); });
      light(null);
    }
    function label(on) {
      if (!button) return;
      button.textContent = on ? w.stop : w.start;
      button.setAttribute("aria-pressed", on ? "true" : "false");
    }
    function stop() {
      halt();
      if (reading) {
        if (reading.bar) {
          var had = reading.bar.contains(doc.activeElement);
          reading.bar.remove();
          doc.body.style.paddingBottom = "";
          if (had && (reading.from || button)) (reading.from || button).focus();
        }
        if (reading.from) { reading.from.textContent = w.part_start; reading.from.setAttribute("aria-pressed", "false"); }
        reading = null;
      }
      label(false);
    }
    function update() {
      var r = reading, bar = r && r.bar;
      if (!bar) return;
      bar.querySelector(".lectkit-read-aloud-toggle").textContent = r.paused ? w.resume : w.pause;
      bar.querySelector(".lectkit-read-aloud-back").disabled = r.index === 0;
      bar.querySelector(".lectkit-read-aloud-forward").disabled = r.index >= r.parts.length - 1;
      bar.querySelector(".lectkit-read-aloud-position").textContent =
        fill(r.paused ? w.paused : w.position, { n: r.index + 1, total: r.parts.length });
      /* a disabled button can't hold the focus or be the toolbar's tab stop */
      bar.querySelectorAll("button").forEach(function (b) {
        var toggle = bar.querySelector(".lectkit-read-aloud-toggle");
        if (!b.disabled || b.getAttribute("tabindex") !== "0") return;
        b.setAttribute("tabindex", "-1");
        toggle.setAttribute("tabindex", "0");
        if (doc.activeElement === b) toggle.focus();
      });
    }
    function run() {
      halt();
      var r = reading, id = session;
      r.paused = false;
      update();
      function next() {
        if (id !== session) return;
        var p = r.parts[r.index];
        light(home(p));
        (p.entry ? word(p, id).then(function () { return id === session ? wait(p) : null; }) : say(p.text, id))
          .then(function () {
            if (id !== session) return;
            if (r.index >= r.parts.length - 1) { stop(); return; }
            r.index++;
            update();
            next();
          });
      }
      next();
    }
    function pause() {
      if (!reading || reading.paused) return;
      halt();
      reading.paused = true;
      update();
    }
    function resume() {
      if (reading && reading.paused) run();
    }
    function step(delta) {
      if (!reading) return;
      reading.index = Math.max(0, Math.min(reading.parts.length - 1, reading.index + delta));
      if (reading.paused) { halt(); update(); } else run();
    }

    function makeBar() {
      var bar = doc.createElement("div");
      bar.className = "lectkit-read-aloud-bar";
      bar.setAttribute("role", "toolbar");
      bar.setAttribute("aria-label", w.toolbar);
      function mk(text, cls, fn, name) {
        var b = doc.createElement("button");
        b.type = "button";
        b.className = cls;
        b.textContent = text;
        if (name) b.setAttribute("aria-label", name);
        b.addEventListener("click", function (e) { e.preventDefault(); fn(); });
        bar.appendChild(b);
      }
      mk(w.back, "lectkit-read-aloud-back", function () { step(-1); }, w.back_label);
      mk(w.pause, "lectkit-read-aloud-toggle", function () { if (reading.paused) run(); else pause(); });
      mk(w.forward, "lectkit-read-aloud-forward", function () { step(1); }, w.forward_label);
      mk(w.end, "lectkit-read-aloud-stop", stop);
      var pos = doc.createElement("span");
      pos.className = "lectkit-read-aloud-position";
      bar.appendChild(pos);
      /* One tab stop for the toolbar; the arrow keys, Home and End move between its
         buttons. No key but Escape is taken from the page, so nothing collides with a
         screen reader's own keys. */
      var list = Array.from(bar.querySelectorAll("button"));
      list.forEach(function (b) { b.setAttribute("tabindex", b.className === "lectkit-read-aloud-toggle" ? "0" : "-1"); });
      bar.addEventListener("keydown", function (e) {
        var i = list.indexOf(doc.activeElement), j = null, move = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
        if (i < 0) return;
        if (move) {
          j = i;
          do { j = (j + move + list.length) % list.length; } while (list[j].disabled && j !== i);
        } else if (e.key === "Home") j = list.findIndex(function (b) { return !b.disabled; });
        else if (e.key === "End") j = list.length - 1;
        if (j === null) return;
        e.preventDefault();
        list.forEach(function (b, k) { b.setAttribute("tabindex", k === j ? "0" : "-1"); });
        list[j].focus();
      });
      return bar;
    }

    function start(rootEl) {
      stop();
      var S = win && win.LKSound;
      var list = parts(rootEl || contentRoot());
      if (!list.length || !canSpeak) return false;
      if (S && S.stop) S.stop();
      reading = { root: rootEl || contentRoot(), parts: list, index: 0, paused: false, bar: makeBar() };
      doc.body.appendChild(reading.bar);
      if (reading.bar.offsetHeight) doc.body.style.paddingBottom = reading.bar.offsetHeight + 16 + "px";
      label(true);
      update();
      Promise.resolve(S && S.ready).then(null, function () {}).then(function () { if (reading) run(); });
      return true;
    }

    /* -- a click while reading moves the reading there -- */
    function caretAt(x, y) {
      var c;
      if (doc.caretPositionFromPoint) {
        c = doc.caretPositionFromPoint(x, y);
        if (c) return { node: c.offsetNode, offset: c.offset };
      }
      if (doc.caretRangeFromPoint) {
        c = doc.caretRangeFromPoint(x, y);
        if (c) return { node: c.startContainer, offset: c.startOffset };
      }
      return null;
    }
    function seekIndex(list, target, caret) {
      var i, best = -1, n, from;
      for (i = 0; i < list.length; i++) {
        if (list[i].el && (list[i].el === target || list[i].el.contains(target))) return i;
      }
      if (caret && caret.node.nodeType === 3) {
        for (i = 0; i < list.length; i++) {
          if (list[i].node !== caret.node) continue;
          if (best < 0 || (list[i].at >= 0 && list[i].at <= caret.offset)) best = i;
        }
        if (best >= 0) return best;
      }
      from = caret && caret.node ? caret.node : target;
      for (i = 0; i < list.length; i++) {
        n = list[i].el || list[i].node;
        if (!n) continue;
        if (n === from || (from.contains && from.contains(n)) ||
            (from.compareDocumentPosition && (from.compareDocumentPosition(n) & 4))) return i;
      }
      return -1;
    }
    function onSeek(e) {
      var r = reading, t = e.target, caret, i;
      if (!r || e.button || !t || !r.root.contains(t) || r.bar.contains(t)) return;
      if (mount && mount.contains(t)) return;
      if (t.closest && t.closest("a[href], summary, button, input, select, textarea, label")) return;
      caret = caretAt(e.clientX, e.clientY);
      if (caret && !(caret.node === t || t.contains(caret.node))) caret = null;
      i = seekIndex(r.parts, t, caret);
      if (i < 0) return;
      e.preventDefault();
      e.stopPropagation();
      r.index = i;
      if (r.paused) { halt(); update(); } else run();
    }

    /* The start button, built in the mount and put where the store says. */
    function build(el) {
      var rootEl = contentRoot(), place = null, i, note;
      mount = el;
      if (!canSpeak) return false;
      var each = [];
      ((conf.parts || {}).each || []).forEach(function (sel) {
        Array.from(rootEl.querySelectorAll(sel)).forEach(function (p) { if (each.indexOf(p) < 0) each.push(p); });
      });
      each.forEach(function (part) {
        /* a control of the part's own: the one whose part is being read shows the stop label */
        var b = doc.createElement("button"), at = null, j;
        b.type = "button";
        b.className = "lectkit-read-aloud-start lectkit-read-aloud-part";
        b.textContent = w.part_start;
        b.setAttribute("aria-pressed", "false");
        b.addEventListener("click", function (e) {
          var mine = reading && reading.root === part;
          e.preventDefault();
          stop();
          if (mine) return;
          start(part);
          if (reading) {
            b.textContent = w.stop;
            b.setAttribute("aria-pressed", "true");
            reading.from = b;
          }
        });
        for (j = 0; j < ((conf.parts || {}).place || []).length && !at; j++) at = part.querySelector(conf.parts.place[j]);
        if (at) at.after(b); else part.prepend(b);
      });
      if (!each.length) {
        button = doc.createElement("button");
        button.type = "button";
        button.className = "lectkit-read-aloud-start";
        label(false);
        button.addEventListener("click", function (e) {
          e.preventDefault();
          if (reading) stop(); else start(rootEl);
        });
        mount.appendChild(button);
      }
      if (w.notice) {
        note = doc.createElement("small");
        note.className = "lectkit-read-aloud-notice";
        note.textContent = " " + w.notice;
        mount.appendChild(note);
      }
      for (i = 0; i < (conf.place || []).length && !place; i++) place = rootEl.querySelector(conf.place[i]);
      if (place) place.after(mount); else rootEl.prepend(mount);
      synth.getVoices();
      doc.addEventListener("keydown", function (e) { if (e.key === "Escape" && reading) stop(); });
      doc.addEventListener("click", onSeek, true);
      return true;
    }

    function state() {
      return { can_speak: canSpeak, reading: !!reading, paused: !!(reading && reading.paused),
               index: reading ? reading.index : 0, total: reading ? reading.parts.length : 0 };
    }

    return { parts: parts, start: start, stop: stop, state: state, pause: pause, resume: resume,
             step: step, build: build, seekIndex: seekIndex,
             setWords: function (fn) { env.words = fn; } };
  }

  function boot(win, doc) {
    var el = doc.querySelector(".lectkit-read-aloud[data-conf]"), conf, reader, me = doc.currentScript, link, url;
    if (!el) return null;
    try { conf = JSON.parse(el.getAttribute("data-conf")); } catch (e) { return null; }
    /* The style sits beside this script. Nothing it styles exists until the script runs. */
    if (me && me.src) {
      link = doc.createElement("link");
      link.rel = "stylesheet";
      link.href = me.src.replace(/[.]js([?#].*)?$/, ".css");
      doc.head.appendChild(link);
    }
    reader = create(conf, { window: win, document: doc });
    reader.build(el);
    /* The site's own word finder and its tables, so words are found as the tagging found
       them. Until they arrive, and where they can't be had, words are found by spaces. */
    url = el.getAttribute("data-words");
    if (url && win.fetch) {
      new Promise(function (resolve, reject) {
        var s = doc.createElement("script");
        if (win.LKWords) return resolve();
        s.src = el.getAttribute("data-finder");
        s.onload = resolve;
        s.onerror = reject;
        doc.head.appendChild(s);
      }).then(function () { return win.fetch(url); }).then(function (r) { return r.ok ? r.json() : null; })
        .then(function (tables) {
          if (!tables || !win.LKWords) return;
          var finder = win.LKWords.create(tables);
          reader.setWords(function (text) { return finder.words(text); });
        }).then(null, function () {});
    }
    win.LKReadAloud = { parts: reader.parts, start: reader.start, stop: reader.stop, state: reader.state };
    return reader;
  }

  return { create: create, boot: boot, sentences: sentences, substitute: substitute, tidy: tidy,
           balance: balance, fill: fill };
});
