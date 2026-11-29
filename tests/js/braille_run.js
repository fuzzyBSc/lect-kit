/* Runs lectkit/assets/lk_braille.js under Node, for tests/test_braille.py. Usage:
   node braille_run.js JOB.json. The job holds the rules, the word tables, a page's HTML and
   the steps to take; the answer to each step is printed as one JSON list. The document is
   the stand-in of read_aloud_dom.js. Nothing here is a page or a table of any project. */
"use strict";
var fs = require("fs");
var path = require("path");
var dom = require("./read_aloud_dom.js");
var api = require(path.join(__dirname, "..", "..", "lectkit", "assets", "lk_braille.js"));
var finder = require(path.join(__dirname, "..", "..", "lectkit", "assets", "lk_words.js"));

var job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
var doc = dom.makeDocument(job.html || "", job.title);
var files = job.files || {}, blobs = {}, saved = [], fetched = [], engine = null;
var win = {
  setTimeout: function (fn) { setImmediate(fn); },
  fetch: function (url) {
    fetched.push(url);
    var has = Object.prototype.hasOwnProperty.call(files, url);
    var answer = {
      ok: has,
      json: function () { return Promise.resolve(files[url]); },
      text: function () { return Promise.resolve(files[url]); }
    };
    /* a slow site answers a turn later, so a test can look while a file is on its way */
    return job.slow ? new Promise(function (resolve) { setImmediate(function () { resolve(answer); }); }) : Promise.resolve(answer);
  },
  Blob: function (parts) { this.text = parts.join(""); },
  URL: {
    createObjectURL: function (blob) { var u = "blob:" + Object.keys(blobs).length; blobs[u] = blob.text; return u; },
    revokeObjectURL: function (u) { delete blobs[u]; }
  },
  DOMParser: function () {
    this.parseFromString = function (html) { return dom.makeDocument(html.replace(/^[\s\S]*<body[^>]*>|<\/body>[\s\S]*$/g, "")); };
  }
};
if (job.finder_on_page) win.LKWords = finder;
if (job.script_src) doc.currentScript = { src: job.script_src };
doc.onAppend = function (parent, el) {
  if (el.tagName === "A" && el.download) {
    /* the script clicks the link it made: that is the download */
    el.click = function () { saved.push({ name: el.download, text: blobs[el.href] }); };
  }
  if (el.tagName === "SCRIPT" && el.src) {
    setImmediate(function () {
      if (job.finder === "fails") { el.onerror(); return; }
      if (job.finder !== "empty") win.LKWords = finder;
      el.onload();
    });
  }
};

function snapshot() {
  var m = doc.querySelector(".lectkit-braille"), before = null, i, status = doc.querySelector(".lectkit-braille-status");
  if (m && m.parentNode) {
    i = m.parentNode.childNodes.indexOf(m);
    before = i > 0 ? (m.parentNode.childNodes[i - 1].tagName || "#text") : null;
  }
  return {
    buttons: doc.all(".lectkit-braille-button").map(function (b) { return { text: b.textContent, disabled: !!b.disabled }; }),
    status: status ? status.textContent : null, live: status ? status.getAttribute("aria-live") : null,
    saved: saved.slice(), fetched: fetched.slice(), mount_after: before, mount_in: m && m.parentNode ? m.parentNode.tagName : null,
    links: Array.from(doc.head.querySelectorAll("link")).map(function (l) { return l.href; }),
    api: win.LKBraille ? Object.keys(win.LKBraille).sort() : null
  };
}
function take(step) {
  var op = step[0], report = {}, pages, r;
  if (op === "engine") { engine = api.create(job.rules, job.tables, finder); return true; }
  if (op === "words") {
    return step[1].map(function (w) {
      var rt = engine.roundTrip(w), c = engine.cells(w);
      return { cells: c, spelling: engine.spelling(w), back: c == null ? null : engine.back(c), ok: rt.ok, came: rt.back };
    });
  }
  if (op === "back") return engine.back(step[1]);
  if (op === "print") return engine.printWord(step[1]);
  if (op === "transcribe") { r = engine.transcribe(step[1], report); return { lines: r, report: report }; }
  if (op === "layout") return engine.layout(step[1]);
  if (op === "document") {
    pages = engine.document(step[1], report);
    return { pages: pages, text: engine.encode(pages), report: report };
  }
  if (op === "cover") return engine.coverBlocks();
  if (op === "blocks") { r = engine.blocks(doc.querySelector(step[1]), report); return { blocks: r, report: report }; }
  if (op === "build") return engine.build(doc.querySelector(step[1]));
  if (op === "boot") return !!api.boot(win, doc);
  if (op === "call") return win.LKBraille[step[1]](step[2] === "@root" ? doc.querySelector(step[3]) : step[2]);
  if (op === "press") return dom.fire(doc.all(step[1])[step[2] || 0], "click", {});
  if (op === "fill") return api.fill(step[1], step[2]);
  if (op === "snapshot") return snapshot();
  if (op === "where") return doc.all(step[1]).map(function (b) {
    var i = b.parentNode.childNodes.indexOf(b);
    return [i > 0 ? (b.parentNode.childNodes[i - 1].tagName || "#text") : null, b.parentNode.tagName];
  });
  throw new Error("no step " + op);
}

(async function () {
  var out = [], s;
  for (var i = 0; i < job.steps.length; i++) {
    s = job.steps[i];
    if (s[0] === "flush") out.push(await dom.ticks(s[1]).then(function () { return true; }));
    else if (s[0] === "ready") out.push(await win.LKBraille.ready.then(function () { return true; }, function () { return false; }));
    else out.push(take(s));
  }
  process.stdout.write(JSON.stringify(out));
})();
