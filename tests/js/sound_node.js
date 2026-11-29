/* Runs the sound engine's scripts under Node for tests/test_syllable_sound.py.

   Usage: node sound_node.js <job.json>. The job is {mode, model, conf, ...}; the result
   is printed as JSON. LKWords here is a stand-in for the site's own words script, with the
   interface lk_sound.js is written against. The page mode drives lk_sound.js through a
   small stand-in document: elements with attributes, children and listeners, no layout. */
"use strict";
const fs = require("fs");
const path = require("path");
const ASSETS = path.join(__dirname, "..", "..", "lectkit", "assets");
const klatt = require(path.join(ASSETS, "lk_klatt.js"));
const sound = require(path.join(ASSETS, "lk_sound.js"));

const LKWords = {
  create(conf) {
    const o = conf.orthography;
    const graphemes = o.graphemes.slice().sort((a, b) => b.length - a.length);
    const cuts = o.segment_markers.filter((m) => m !== o.break_marker).concat([conf.syllable_marker]);
    const split = (written) => {
      const out = [];
      let w = written.toLowerCase();
      for (const m of cuts) w = w.split(m).join("\u0000");
      for (const piece of w.split("\u0000")) {
        let i = 0;
        while (i < piece.length) {
          if (o.break_marker && piece.startsWith(o.break_marker, i)) { i += o.break_marker.length; continue; }
          const g = graphemes.find((x) => piece.startsWith(x, i));
          if (!g) return null;
          out.push(g);
          i += g.length;
        }
      }
      return out.length ? out : null;
    };
    const words = (text) => {
      const out = [], rx = /\S+/g;
      let m;
      while ((m = rx.exec(text))) out.push({ text: m[0], start: m.index, end: m.index + m[0].length });
      return out;
    };
    const strip = (marked) => marked.split(conf.syllable_marker).join("");
    return { split, words, strip, key: (w) => (split(w) || []).join("") };
  },
};

function measure(clip) {
  if (!clip) return null;
  let peak = 0, energy = 0;
  for (const v of clip.samples) { peak = Math.max(peak, Math.abs(v)); energy += v * v; }
  return { n: clip.samples.length, sr: clip.sr, peak, rms: Math.sqrt(energy / clip.samples.length),
    float: clip.samples instanceof Float32Array, finite: clip.samples.every(Number.isFinite) };
}

/* The place rules, the dip and slow playback: each entry's whole score, its grid, its
   clip, and the clip with no place antiformant. */
function planJob(job) {
  const engine = sound.createEngine(job.model, LKWords.create(job.conf), job.conf, klatt);
  const out = job.entries.map(({ entry, syllable, slow }) => {
    const opts = { syllable, slow };
    const rows = engine.plan(entry, opts);
    if (!rows) return { entry, rows: null };
    const grid = klatt.gridFromScore(rows, job.model.voice);
    const plain = rows.map((r) => Object.assign({}, r, { zero: undefined }));
    const a = engine.render(entry, opts), b = engine.render(entry, opts);
    return { entry, rows, grid, clip: measure(a), same: a.samples.every((v, i) => v === b.samples[i]),
      differs: measure(klatt.render(plain, job.model.voice, 1)).rms !== measure(a).rms };
  });
  return { slow: engine.slow, entries: out };
}

function engineJob(job) {
  const engine = sound.createEngine(job.model, LKWords.create(job.conf), job.conf, klatt);
  return job.entries.map(({ entry, syllable }) => {
    const opts = syllable === undefined ? undefined : { syllable };
    const plan = engine.plan(entry, opts);
    const t = engine.transcribe(entry);
    const a = engine.render(entry, opts), b = engine.render(entry, opts);
    return {
      entry, speakable: engine.speakable(entry), clip: measure(a),
      same: !!a && !!b && a.samples.length === b.samples.length && a.samples.every((v, i) => v === b.samples[i]),
      ms: plan ? plan.reduce((s, r) => s + r.ms, 0) : null,
      rows: plan ? plan.map((r) => r.sym) : null,
      segments: t ? t.segments.map((s) => s.g) : null,
      symbols: t ? t.segments.map((s) => s.sym) : null,
    };
  });
}

/* ── a stand-in document ── */
class El {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.attrs = {}; this.children = []; this.parentNode = null;
    this.style = {}; this.text = "";
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  hasAttribute(k) { return k in this.attrs; }
  appendChild(c) { c.parentNode = this; this.children.push(c); if (c.onload) setTimeout(c.onload, 0); return c; }
  removeChild(c) { this.children = this.children.filter((x) => x !== c); c.parentNode = null; return c; }
  get textContent() { return this.text + this.children.map((c) => c.textContent).join(""); }
  set textContent(v) { this.text = v; this.children = []; }
  all(out = []) { for (const c of this.children) { out.push(c); c.all(out); } return out; }
  querySelectorAll(sel) { const a = sel.slice(1, -1); return this.all().filter((e) => e.hasAttribute(a)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  getBoundingClientRect() { return { left: 30, bottom: 40 }; }
  focus() { this.doc.activeElement = this; }
}

function makeWindow(job, started) {
  const doc = new El("#document");
  doc.listeners = {};
  doc.addEventListener = (type, fn) => { (doc.listeners[type] = doc.listeners[type] || []).push(fn); };
  doc.createElement = (tag) => { const e = new El(tag); e.doc = doc; return e; };
  doc.head = doc.appendChild(doc.createElement("head"));
  doc.body = doc.appendChild(doc.createElement("body"));
  doc.caret = null;
  doc.caretPositionFromPoint = (x) => (doc.caret ? { offsetNode: { parentNode: doc.caret }, offset: x } : null);
  const win = {
    document: doc, innerWidth: 800, scrollX: 0, scrollY: 0, setTimeout,
    LKKlatt: klatt, LKWords: job.no_words ? undefined : LKWords,
    fetch: (url) => Promise.resolve({
      ok: !job.fail, json: () => Promise.resolve(url.endsWith("model.json") ? job.model : job.conf) }),
    AudioContext: class {
      constructor() { this.state = "suspended"; this.destination = {}; }
      resume() { this.state = "running"; }
      createBuffer(ch, n, sr) { const data = new Float32Array(n); return { n, sr, getChannelData: () => data }; }
      createBufferSource() {
        return { connect() {}, stop() {}, start() { started.push(this.buffer.n); } };
      }
    },
  };
  return win;
}

async function pageJob(job) {
  const started = [], log = {};
  const win = makeWindow(job, started), doc = win.document;
  const add = (parent, tag, attrs, text) => {
    const e = doc.createElement(tag);
    for (const k of Object.keys(attrs || {})) e.setAttribute(k, attrs[k]);
    if (text) e.text = text;
    return parent.appendChild(e);
  };
  if (!job.no_mount) add(doc.body, "div", job.mount);
  const [first, linked, single, none] = job.elements.map((e, i) => {
    const parent = i === 1 ? add(doc.body, "a", { href: "x.html" }) : doc.body;
    return add(parent, "span", { "data-syl": e.syl, lang: "und-x-fx1" }, e.text);
  });
  const plain = add(doc.body, "p", {}, "plain");
  const api = sound.attach(win);
  if (job.no_words) win.LKWords = LKWords;       // the script the mount names defines it
  log.ready = await api.ready;
  if (!log.ready) { log.speakable = api.speakable(job.elements[0].syl.split(" ")[0]); return log; }
  await new Promise((r) => setTimeout(r, 5));
  log.loaded = doc.head.children.map((c) => c.getAttribute("src"));
  log.mount_ready = doc.querySelector("[data-lectkit-sound]").getAttribute("data-ready");
  log.tabindex = [first, linked, single, none].map((e) => e.getAttribute("tabindex"));
  const fire = (type, ev) => { for (const fn of doc.listeners[type] || []) fn(ev); };
  const pops = () => doc.body.children.filter((c) => c.getAttribute("class") === "lectkit-sound-pop");
  const shape = () => {
    const pop = pops()[0];
    if (!pop) return null;
    const buttons = pop.all().filter((e) => e.tagName === "BUTTON");
    return { n: pops().length, role: pop.getAttribute("role"), aria: pop.getAttribute("aria-label"),
      buttons: buttons.map((b) => [b.getAttribute("data-act"), b.textContent, b.getAttribute("aria-label")]),
      label: pop.all().filter((e) => e.getAttribute("class") === "lectkit-sound-label").map((e) => e.textContent),
      group: pop.all().filter((e) => e.getAttribute("role") === "group").map((e) => e.getAttribute("aria-label")),
      top: pop.style.top };
  };
  const press = (act, i) => {
    const b = pops()[0].all().filter((e) => e.getAttribute("data-act") === act)[i || 0];
    fire("click", { target: b });
  };
  const word = () => shape().buttons.find((b) => b[0] === "word")[1];

  doc.caret = first;
  fire("click", { target: first, clientX: job.click_at, clientY: 0 });
  log.clicked = shape();
  log.after_click = started.slice();
  press("syl", 1);
  log.after_syllable = started.slice();
  press("word");
  log.after_word = started.slice();
  press("next");
  log.next = word();
  press("next");
  log.next_again = word();
  press("prev");
  log.prev = word();
  log.one_popover = pops().length;
  doc.caret = null;
  fire("click", { target: first, clientX: 0, clientY: 0 });
  log.no_caret = word();
  fire("keydown", { key: "Escape", target: plain });
  log.after_escape = { open: pops().length, focus: doc.activeElement === first };
  let prevented = 0;
  fire("keydown", { key: "Enter", target: single, preventDefault() { prevented++; } });
  log.enter = { shape: shape(), prevented };
  press("close");
  log.after_close = { open: pops().length, focus: doc.activeElement === single };
  fire("keydown", { key: " ", target: single, preventDefault() { prevented++; } });
  log.space = { open: pops().length, prevented };
  fire("click", { target: plain });
  log.outside = pops().length;
  fire("keydown", { key: " ", target: linked, preventDefault() { prevented++; } });
  fire("keydown", { key: "a", target: single });
  fire("keydown", { key: "Enter", target: none, preventDefault() { prevented++; } });
  fire("click", { target: linked, clientX: 0, clientY: 0 });
  fire("click", { target: none, clientX: 0, clientY: 0 });
  log.ignored = { open: pops().length, prevented };
  const before = started.length;
  log.api = { slow: api.slow, speakable: api.speakable(job.elements[0].syl.split(" ")[0]), placeholder: api.speakable("_"),
    played: api.play(job.elements[0].syl.split(" ")[0]), unplayed: api.play("_"),
    clip: measure(api.render(job.elements[0].syl.split(" ")[0])) };
  api.stop();
  log.api.started = started.length - before;
  log.stats = Object.assign({}, api.stats);
  log.started = started;
  return log;
}

const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
Promise.resolve(job.mode === "page" ? pageJob(job) : job.mode === "plan" ? planJob(job) : engineJob(job))
  .then((out) => process.stdout.write(JSON.stringify(out)));
