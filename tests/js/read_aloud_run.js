/* Runs lectkit/assets/lk_read_aloud.js under Node against a stand-in document, for
   tests/test_read_aloud.py. Usage: node read_aloud_run.js JOB.json. The job holds the
   configuration, the page's HTML and the steps to take; the answer to each step is printed
   as one JSON list. Nothing here is a page of any project. */
"use strict";
var fs = require("fs");
var path = require("path");
var dom = require("./read_aloud_dom.js");
var api = require(path.join(__dirname, "..", "..", "lectkit", "assets", "lk_read_aloud.js"));
var finder = require(path.join(__dirname, "..", "..", "lectkit", "assets", "lk_words.js"));

var job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
var doc = dom.makeDocument(job.html || "", job.title);
if (job.height) {
  /* every element made by the script reports this height, as a laid-out toolbar would */
  var make = doc.createElement;
  doc.createElement = function (tag) { var el = make(tag); el.offsetHeight = job.height; return el; };
}
var spoken = [], played = [], waits = [], stopped = 0, current = null, pending = null, fetched = [];
var win = {
  setTimeout: function (fn, ms) { waits.push(ms); setImmediate(fn); },
  getComputedStyle: function (el) { return { display: dom.display(el) }; }
};
if (job.speech !== false) {
  win.SpeechSynthesisUtterance = function (text) { this.text = text; };
  win.speechSynthesis = {
    getVoices: function () { return job.voices || []; },
    speak: function (u) {
      spoken.push({ text: u.text, lang: u.lang, voice: u.voice ? u.voice.name : null });
      current = u;
      if (!job.hold) setImmediate(function () { if (current === u) { current = null; u.onend(); } });
    },
    cancel: function () {
      var u = current;
      current = null;
      if (u) u.onerror();
    }
  };
}
if (job.sound) {
  win.LKSound = {
    ready: job.sound.fails ? Promise.reject(new Error("fx")) : Promise.resolve(true),
    speakable: function (entry) { return (job.sound.unspeakable || []).indexOf(entry) < 0; },
    play: function (entry) {
      played.push(entry);
      return new Promise(function (resolve) {
        if (job.hold) pending = resolve; else setImmediate(resolve);
      });
    },
    stop: function () { stopped++; }
  };
}
if (job.tables) {
  /* the page's word tables, fetched as the script fetches them; the finder's script is
     "loaded" when its element is added to the head */
  win.fetch = function (url) {
    fetched.push(url);
    return Promise.resolve({ ok: !job.no_tables, json: function () { return Promise.resolve(job.tables); } });
  };
  if (job.finder_on_page) win.LKWords = finder;
  doc.onAppend = function (parent, el) {
    if (el.tagName !== "SCRIPT" || !el.attrs.src && !el.src) return;
    setImmediate(function () {
      if (job.finder_fails) { el.onerror(); return; }
      win.LKWords = finder;
      el.onload();
    });
  };
}
var mount = doc.querySelector(".lectkit-read-aloud");
if (mount && job.conf !== undefined) mount.setAttribute("data-conf", typeof job.conf === "string" ? job.conf : JSON.stringify(job.conf));
if (job.script_src) doc.currentScript = { src: job.script_src };

var reader = null;
function simple(parts) {
  return parts.map(function (p) {
    var o = { text: p.text };
    if (p.entry) { o.entry = p.entry; o.el = p.el.tagName; }
    if (p.punct) o.punct = p.punct;
    return o;
  });
}
function snapshot() {
  var button = doc.querySelector(".lectkit-read-aloud-start"), bar = doc.querySelector(".lectkit-read-aloud-bar"), m = doc.querySelector(".lectkit-read-aloud");
  var notice = doc.querySelector(".lectkit-read-aloud-notice"), before = null, i;
  if (m && m.parentNode) {
    i = m.parentNode.childNodes.indexOf(m);
    before = i > 0 ? (m.parentNode.childNodes[i - 1].tagName || "#text") : null;
  }
  return {
    button: button ? { text: button.textContent, pressed: button.getAttribute("aria-pressed") } : null,
    notice: notice ? notice.textContent : null,
    mount_after: before, mount_in: m && m.parentNode ? m.parentNode.tagName : null,
    bar: bar ? { label: bar.getAttribute("aria-label"), pos: bar.querySelector(".lectkit-read-aloud-position").textContent,
      buttons: Array.from(bar.querySelectorAll("button")).map(function (b) {
        return { text: b.textContent, label: b.getAttribute("aria-label"), disabled: !!b.disabled };
      }) } : null,
    spoken: spoken.map(function (s) { return s.text; }),
    voices: spoken.map(function (s) { return [s.voice, s.lang]; }),
    played: played.slice(), waits: waits.slice(), stopped: stopped, fetched: fetched.slice(),
    lit: doc.all(".lectkit-reading").map(function (el) { return el.textContent; }),
    links: Array.from(doc.head.querySelectorAll("link")).map(function (l) { return l.href; }),
    padding: doc.body.style.paddingBottom || "",
    focus: doc.activeElement ? doc.activeElement.className : null,
    tabs: bar ? Array.from(bar.querySelectorAll("button")).map(function (b) { return b.getAttribute("tabindex"); }) : null,
    state: win.LKReadAloud ? win.LKReadAloud.state() : reader ? reader.state() : null,
    api: win.LKReadAloud ? Object.keys(win.LKReadAloud).sort() : null
  };
}
function take(step) {
  var op = step[0], el, u, r;
  if (op === "sentences") return api.sentences(step[1], step[2]);
  if (op === "substitute") return api.substitute(step[1], step[2]);
  if (op === "tidy") return api.tidy(step[1]);
  if (op === "balance") return api.balance(step[1]);
  if (op === "fill") return api.fill(step[1], step[2]);
  if (op === "create") { reader = api.create(job.conf, { window: win, document: doc }); return true; }
  if (op === "bare") { reader = api.create(job.conf); return simple(reader.parts(doc.body)); }
  if (op === "boot") { reader = api.boot(win, doc); return !!reader; }
  if (op === "words") { var f = finder.create(step[1]); reader.setWords(function (t) { return f.words(t); }); return true; }
  if (op === "parts") return simple(reader.parts(step[1] ? doc.querySelector(step[1]) : undefined));
  if (op === "page_parts") return simple(win.LKReadAloud.parts());
  if (op === "start") return win.LKReadAloud ? win.LKReadAloud.start() : reader.start();
  if (op === "stop") { (win.LKReadAloud || reader).stop(); return true; }
  if (op === "pause") { reader.pause(); return true; }
  if (op === "resume") { reader.resume(); return true; }
  if (op === "step") { reader.step(step[1]); return true; }
  if (op === "press") {
    el = doc.all(step[1])[step[2] || 0];
    if (step[3]) el.focus();
    return dom.fire(el, "click", {});
  }
  if (op === "click") {
    el = doc.all(step[1])[step[2] || 0];
    if (step[3] === "text") el = el.childNodes[0];
    if (step[3] === "caret") {
      doc.caretPositionFromPoint = function () { return { offsetNode: el.childNodes[0], offset: step[4] }; };
    }
    if (step[3] === "range") {
      doc.caretPositionFromPoint = function () { return null; };
      doc.caretRangeFromPoint = function () { return { startContainer: el.childNodes[0], startOffset: step[4] }; };
    }
    r = dom.fire(el, "click", step[5] || {});
    delete doc.caretPositionFromPoint;
    delete doc.caretRangeFromPoint;
    return r;
  }
  if (op === "keyon") {
    el = doc.all(step[1])[step[2] || 0];
    el.focus();
    return dom.fire(el, "keydown", { key: step[3] });
  }
  if (op === "key") return dom.fire(doc.body, "keydown", { key: step[1] });
  if (op === "end") {
    if (pending) { r = pending; pending = null; r(); return "clip"; }
    u = current;
    current = null;
    if (u) u.onend();
    return u ? "speech" : null;
  }
  if (op === "snapshot") return snapshot();
  if (op === "buttons") return doc.all(".lectkit-read-aloud-part").map(function (b) {
    var i = b.parentNode.childNodes.indexOf(b);
    return [b.textContent, b.getAttribute("aria-pressed"),
            i > 0 ? (b.parentNode.childNodes[i - 1].tagName || "#text") : null, b.parentNode.tagName];
  });
  throw new Error("no step " + op);
}

(async function () {
  var out = [];
  for (var i = 0; i < job.steps.length; i++) {
    out.push(job.steps[i][0] === "flush" ? await dom.ticks(job.steps[i][1]).then(function () { return true; }) : take(job.steps[i]));
  }
  process.stdout.write(JSON.stringify(out));
})();
