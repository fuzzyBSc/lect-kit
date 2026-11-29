/* Sound for the marked words of a page (features/syllable_sound.feature).

   A marked element carries data-syl: one entry for each word of its text, the word's
   syllables joined by the site's syllable mark, or the placeholder for a word that is not
   of the lect. A click on a marked word plays it and opens a small popover with a button
   for each syllable. Nothing is recorded speech: every clip is synthesised here, from the
   site's sound model, by lk_klatt.js.

   This file holds no sound table and no wording. The model (classes, targets, lengths,
   readings, rules, contours, pitch) is the JSON the mount names; the words a reader sees
   are the mount's attributes; graphemes are split by LKWords (assets/lk_words.js) under
   the orthography in the words file the mount names.

   The mount is an element with data-lectkit-sound and: data-model, data-words (URLs of the two
   JSON files), data-words-src (the script that defines LKWords, loaded if it is absent),
   data-label (the statement that the sound is synthesised), data-word, data-syllables,
   data-previous, data-next, data-close (button labels).

   window.LKSound = { ready, speakable(entry), render(entry, opts), play(entry, opts),
   stop(), stats: {rendered, started}, slow }. `opts.syllable` picks one syllable by its
   place; `opts.slow` makes every stretch of the clip the model's `slow` times longer,
   with the pitch and formants where they were. `slow` is that factor, or 0 where the
   model has none.

   The model's `place` (when the store turns it on) moves a consonant's formants at its
   edges by its place and the vowels beside it, and shapes its burst and nasal murmur; its
   `dip` lowers the pitch inside a voiced consonant of a word. Both are only rules over
   the model's numbers: every number is the model's.

   Works as a classic script and under Node (require), where `createEngine` and `attach`
   are exported for tests. */
(function (root) {
  "use strict";

  const EDGE = "#";
  const SYLLABLE = {
    first: (i) => i === 0, non_first: (i) => i > 0, second: (i) => i === 1,
    final: (i, last) => i === last, non_final: (i, last) => i < last,
  };
  const sum = (xs) => xs.reduce((s, x) => s + x, 0);

  /* ── the engine: entry -> segments -> symbols -> score -> samples ─────────── */
  function createEngine(M, W, conf, K) {
    const SEG = M.segments, SND = M.sounds, V = M.voice, T = M.timing;
    const C = M.contours || null;
    const DUR = M.durations || {}, CLOSE = M.closures || {};
    const marker = conf.syllable_marker || "", placeholder = conf.placeholder || "_";
    const isVowel = (g) => !!(SEG[g] && SEG[g].vowel);

    /* The model's sounds are not always the orthography's graphemes: a sound the model
       names with several letters, which the orthography keeps as separate graphemes, is one
       segment. Letters that are a grapheme together were kept apart on purpose (the break
       marker), so they are never joined here. Mirrors lectkit/sound.py `regroup`. */
    const OG = {};
    ((M.orthography || {}).graphemes || []).forEach((g) => { OG[g] = true; });
    function regroup(gs) {
      const out = [];
      for (let i = 0; i < gs.length;) {
        let take = 1;
        for (let n = gs.length - i; n > 1; n--) {
          const joined = gs.slice(i, i + n).join("");
          if (SEG[joined] && !OG[joined]) { take = n; break; }
        }
        out.push(gs.slice(i, i + take).join(""));
        i += take;
      }
      return out;
    }

    function parse(entry) {
      if (typeof entry !== "string" || !entry || entry === placeholder) return null;
      const syllables = (marker ? entry.split(marker) : [entry]).filter(Boolean);
      const segs = [];
      for (let s = 0; s < syllables.length; s++) {
        const gs = W.split(syllables[s]);
        if (!gs || !gs.length) return null;
        for (const g of regroup(gs)) segs.push({ g, syl: s });
      }
      return segs.length ? { segs, syllables } : null;
    }

    // A rule's environment, read as lectkit/phonetics.py reads it.
    function fits(env, gs, i, syllable, last) {
      const at = (k) => (k >= 0 && k < gs.length ? gs[k] : EDGE);
      const left = at(i - 1), right = at(i + 1);
      if ("left" in env && !env.left.includes(left)) return false;
      if ("right" in env && !env.right.includes(right)) return false;
      if (env.right_is_coda && (right === EDGE || isVowel(at(i + 2)))) return false;
      if ("syllable" in env && !(SYLLABLE[env.syllable] || (() => false))(syllable, last)) return false;
      if (env.word_final && i !== gs.length - 1) return false;
      if (env.between_vowels && !(isVowel(left) && isVowel(right))) return false;
      if ("position" in env && i !== 0) return false;
      return true;
    }

    // The entry's segments after the readings, each with the symbol it is sounded as.
    function transcribe(entry) {
      const p = parse(entry);
      if (!p) return null;
      const gs = p.segs.map((s) => s.g);
      for (let i = 0; i < gs.length; i++) {
        const nxt = i + 1 < gs.length ? gs[i + 1] : null;
        const r = (M.resolutions || []).find((x) => x.segment === gs[i] && x.followed_by.includes(nxt));
        if (r) gs[i] = r.becomes;
      }
      const last = p.syllables.length - 1, segments = [];
      for (let i = 0; i < gs.length; i++) {
        const g = gs[i], seg = SEG[g];
        if (!seg || !seg.class) return null;
        const syl = p.segs[i].syl;
        const rule = (M.rules || []).find((x) => x.segments.includes(g)
          && fits(x.environment || {}, gs, i, syl, last));
        const sym = !rule ? seg.phonetic
          : (rule.becomes && typeof rule.becomes === "object" ? rule.becomes[g] : rule.becomes);
        if (!SND[sym]) return null;
        segments.push({ g, sym, syl });
      }
      return { segments, syllables: p.syllables };
    }

    // The least a long vowel may be beside a short one.
    function enforceContrast(plan) {
      const margin = T.length_contrast || 0;
      const longs = plan.filter((s) => s.vowel && s.long);
      const shorts = plan.filter((s) => s.vowel && !s.long);
      if (!margin || !longs.length || !shorts.length) return;
      const deficit = margin * Math.max(...shorts.map((s) => s.ms)) - Math.min(...longs.map((s) => s.ms));
      if (deficit <= 0) return;
      const ratio = shorts.length / longs.length;
      const perShort = deficit / (margin + ratio);
      for (const s of shorts) s.ms = Math.max(T.minimum_vowel_ms || 0, s.ms - perShort);
      for (const s of longs) s.ms += perShort * ratio;
    }

    // The measured contour for a word of n syllables, by where its first long vowel is.
    function contourFor(plan, n) {
      if (!C || n < 2 || (C.below && n >= C.below)) return null;
      const cells = C.cells[String(n)];
      if (!cells) return null;
      let first = null;
      for (const s of plan) if (s.vowel && s.long && (first === null || s.syl < first)) first = s.syl;
      const key = first === null ? C.none : (cells[String(first + 1)] ? String(first + 1) : C.later);
      return cells[key] || null;
    }

    /* Each syllable's share of the word moves toward the contour's, by stretching its
       vowels, as far as the length contrast and the weight of closed syllables allow. */
    function applyContour(plan, n) {
      const shape = contourFor(plan, n);
      if (!shape) return;
      const natural = new Array(n).fill(0), vowelMs = new Array(n).fill(0);
      const closed = new Array(n).fill(false), longSyl = new Array(n).fill(false);
      for (const s of plan) {
        natural[s.syl] += s.ms;
        if (s.vowel) vowelMs[s.syl] += s.ms;
        closed[s.syl] = !s.vowel;
        if (s.vowel && s.long) longSyl[s.syl] = true;
      }
      const total = sum(natural), even = 100 / n;
      const naturalShare = natural.map((d) => 100 * d / total);
      const wanted = shape.length.map((pp) => even + pp);
      const floor = T.minimum_vowel_ms || 0, margin = T.length_contrast || 0, weight = T.coda_weight || 0;
      const stretches = (fraction) => {
        const share = naturalShare.map((a, i) => Math.max(1, a + (wanted[i] - a) * fraction));
        const all = sum(share);
        return share.map((s, i) => (vowelMs[i] <= 0 ? 1
          : Math.max(floor, total * s / all - (natural[i] - vowelMs[i])) / vowelMs[i]));
      };
      const acceptable = (c) => {
        const longMs = [], shortMs = [];
        for (const s of plan) if (s.vowel) (s.long ? longMs : shortMs).push(s.ms * c[s.syl]);
        if (margin && longMs.length && shortMs.length
            && Math.min(...longMs) < Math.max(...shortMs) * margin) return false;
        if (weight <= 0) return true;
        const rendered = natural.map((d, i) => d - vowelMs[i] + vowelMs[i] * c[i]);
        for (let i = 0; i < n; i++) {
          if (!closed[i]) continue;
          const peers = rendered.filter((_, j) => !closed[j] && longSyl[j] === longSyl[i]);
          if (peers.length && rendered[i] < (sum(peers) / peers.length) * (1 + weight)) return false;
        }
        return true;
      };
      let stretch = stretches(1);
      if (!acceptable(stretch)) {
        let low = 0, high = 1;
        for (let k = 0; k < 12; k++) {
          const mid = (low + high) / 2;
          if (acceptable(stretches(mid))) low = mid; else high = mid;
        }
        stretch = stretches(low);
      }
      for (const s of plan) {
        if (s.vowel) s.ms *= stretch[s.syl];
        if (s.sonorant) {
          s.st = shape.pitch[s.syl];
          s.amp += shape.loudness[s.syl];
          s.level = true;
        } else if (s.dip) {
          // a closure carrying the pitch dip dips from the contour
          s.st = shape.pitch[s.syl];
          s.level = true;
        }
      }
    }

    /* The place rules: a consonant of a shaped place takes edge formants (f_in facing the
       vowel before it, f_out the vowel after), and a stop's burst and a nasal's murmur
       take its place's shape. Every number is the model's. */
    const P = M.place || null;
    const clamp = (x, r) => Math.min(Math.max(x, r[0]), r[1]);
    function stamp(plan) {
      if (!P) return;
      const front = (v) => P.front_f2 !== undefined && v && v.f[1] >= P.front_f2;
      for (let j = 0; j < plan.length; j++) {
        const r = plan[j], place = (SEG[r.g] || {}).place;
        if (r.nasal && P.nasal && P.nasal.zeros[r.g]) r.zero = P.nasal.zeros[r.g];
        if (r.vowel || !P.places.includes(place) || !P.classes.includes(r.cls)) continue;
        let prev = null, next = null;
        for (let k = j - 1; k >= 0 && !prev; k--) if (plan[k].vowel) prev = plan[k];
        for (let k = j + 1; k < plan.length && !next; k++) if (plan[k].vowel) next = plan[k];
        const f = r.f;
        let fin = f.slice(), fout = f.slice();
        const fol = P.follow.find((x) => x.places.includes(place));
        if (fol) {
          const edge = (v) => {
            if (!v) return f.slice();
            const vf2 = v.f[1];
            if (fol.front && front(v)) {
              const e2 = Math.min(vf2 + fol.front.raise, fol.range[1]);
              return [f[0], e2, e2 + fol.front.gap];
            }
            const e2 = clamp(vf2, fol.range);
            return [f[0], e2, e2 + (vf2 >= fol.gap_from ? fol.gap : fol.gap_back)];
          };
          fin = edge(prev); fout = edge(next);
        }
        for (const e of P.edges) {
          const v = e.f2[r.g];
          if (v === undefined || (e.classes.length && !e.classes.includes(r.cls)) || (!e.release && r.burst)) continue;
          if (e.side === "in") { if (!e.after_vowel || prev) fin = [fin[0], v, fin[2]]; } else fout = [fout[0], v, fout[2]];
        }
        r.f_in = fin; r.f_out = fout; r.edge_ms = P.edge_ms;
        const b = r.burst && P.bursts.find((x) => x.places.includes(place));
        if (b) {
          if (b.range) {
            const vf2 = next ? next.f[1] : f[1];
            r.burst = b.front && next && front(next) ? [Math.min(vf2 + b.front.offset, b.range[1]), b.front.bw]
              : [clamp(vf2, b.range), b.bw];
          } else r.burst = [b.centre, b.bw];
          r.burst_db = b.level_db; r.bypass_db = b.bypass_db;
        }
      }
    }

    // The score of a run of segments said as one utterance of n syllables.
    function score(segments, n) {
      const plan = [], D = M.dip || null;
      for (const s of segments) {
        const S = SND[s.sym], cls = S.class;
        const ms = DUR[s.g] !== undefined ? DUR[s.g] : S.ms;
        const row = (extra) => Object.assign({ sym: s.sym, g: s.g, cls, f: S.f, bw: S.bw, ms, syl: s.syl,
          amp: S.voiced ? S.level : 0, st: 0, level: false }, extra);
        const medial = plan.length > 0;
        if (D && D.recovery_ms && SEG[s.g] && SEG[s.g].vowel && plan.length >= 2
            && plan[plan.length - 1].burst && plan[plan.length - 2].dip) {
          s.onset = { st: D.st, ms: D.recovery_ms };
        }
        if (cls === "vowel") {
          plan.push(row({ vowel: true, long: !!SEG[s.g].long, sonorant: true, onset: s.onset }));
        } else if (cls === "stop") {
          let closure = Math.max(T.minimum_closure_ms || 0, ms - S.burst_ms);
          if (CLOSE[s.g] !== undefined) closure = CLOSE[s.g];
          if (S.voiced && !medial && T.post_pause_voiced < 1) {
            // After silence the closure starts unvoiced.
            const lead = closure * (1 - T.post_pause_voiced);
            plan.push(row({ ms: lead, amp: 0 }));
            closure -= lead;
          }
          plan.push(row({ ms: closure }));
          if (D && medial && D.classes.includes(cls) && (S.voiced || !D.voiced)) {
            plan[plan.length - 1].dip = { st: D.st, at: D.at, back: D.back };
          }
          const through = S.voiced && medial && T.voiced_release && S.release_level !== undefined;
          plan.push(row({ ms: S.burst_ms, amp: through ? S.release_level : 0, burst: S.burst }));
        } else if (cls === "fricative") {
          plan.push(row({ burst: S.burst, sustain: true }));
        } else if (cls === "trill") {
          plan.push(row({ trill: { rate: S.rate, depth: S.depth }, sonorant: true }));
        } else {
          plan.push(row({ nasal: cls === "nasal", sonorant: true }));
        }
      }
      for (const s of plan) {
        if (s.vowel && s.syl === n - 1) s.ms *= T.final_vowel[s.long ? "long" : "short"];
      }
      enforceContrast(plan);
      applyContour(plan, n);
      enforceContrast(plan);
      stamp(plan);
      return plan;
    }

    // The score of an entry, or of one of its syllables said alone as it is in the word.
    function plan(entry, opts) {
      const t = transcribe(entry);
      if (!t) return null;
      const k = opts && opts.syllable;
      let rows = null;
      if (k === undefined || k === null) rows = score(t.segments, t.syllables.length);
      else {
        const part = t.segments.filter((s) => s.syl === k).map((s) => Object.assign({}, s, { syl: 0 }));
        rows = part.length ? score(part, 1) : null;
      }
      if (rows && opts && opts.slow && M.slow) for (const r of rows) r.ms *= M.slow;
      return rows;
    }

    function render(entry, opts) {
      const rows = plan(entry, opts);
      return rows ? K.render(rows, V, 1) : null;
    }

    return { parse, transcribe, plan, render, slow: M.slow || 0, speakable: (entry) => transcribe(entry) !== null,
      syllables: (entry) => (parse(entry) || { syllables: [] }).syllables };
  }

  /* ── the page ─────────────────────────────────────────────────────────────── */
  function attach(win) {
    const doc = win.document;
    const stats = { rendered: 0, started: 0 };
    const mount = doc.querySelector("[data-lectkit-sound]");
    const word = (key) => (mount && mount.getAttribute("data-" + key)) || "";
    let engine = null, words = null, ctx = null, current = null, pop = null, state = null;
    const clips = new Map();

    function render(entry, opts) {
      if (!engine) return null;
      const k = opts && opts.syllable;
      const key = entry + "\u0000" + (k === undefined || k === null ? "" : k) + (opts && opts.slow ? "\u0000s" : "");
      if (!clips.has(key)) {
        if (clips.size > 400) clips.clear();
        const clip = engine.render(entry, opts);
        if (clip) stats.rendered++;
        clips.set(key, clip);
      }
      return clips.get(key);
    }

    function stop() {
      if (current) { try { current.stop(); } catch (e) { /* already ended */ } }
      current = null;
    }

    function play(entry, opts) {
      const clip = render(entry, opts);
      const AC = win.AudioContext || win.webkitAudioContext;
      if (!clip || !AC) return false;
      if (!ctx) ctx = new AC();
      if (ctx.state === "suspended" && ctx.resume) ctx.resume();
      stop();
      const buffer = ctx.createBuffer(1, clip.samples.length, clip.sr);
      buffer.getChannelData(0).set(clip.samples);
      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.connect(ctx.destination);
      source.start();
      current = source;
      stats.started++;
      return true;
    }

    const speakable = (entry) => !!engine && engine.speakable(entry);

    // ── finding the word ──
    const up = (node, test) => {
      for (let n = node; n && n !== doc; n = n.parentNode) if (n.getAttribute && test(n)) return n;
      return null;
    };
    const marked = (node) => up(node, (n) => n.hasAttribute("data-syl"));
    const inPop = (node) => up(node, (n) => n === pop);
    const inLink = (node) => up(node, (n) => n.tagName === "A" && n.hasAttribute("href"));
    const entriesOf = (el) => (el.getAttribute("data-syl") || "").split(/\s+/).filter(Boolean);
    const lectWords = (el) => entriesOf(el).map((e, i) => (speakable(e) ? i : -1)).filter((i) => i >= 0);

    // The place among the element's words of the one under the pointer, or -1.
    function wordAt(el, x, y) {
      let node = null, offset = 0;
      if (doc.caretPositionFromPoint) {
        const p = doc.caretPositionFromPoint(x, y);
        if (p) { node = p.offsetNode; offset = p.offset; }
      } else if (doc.caretRangeFromPoint) {
        const r = doc.caretRangeFromPoint(x, y);
        if (r) { node = r.startContainer; offset = r.startOffset; }
      }
      if (!node || node.parentNode !== el) return -1;
      return words.words(el.textContent).findIndex((w) => offset >= w.start && offset <= w.end);
    }

    // ── the popover ──
    function button(act, text, label, i) {
      const b = doc.createElement("button");
      b.setAttribute("type", "button");
      b.setAttribute("data-act", act);
      if (label) b.setAttribute("aria-label", label);
      if (i !== undefined) b.setAttribute("data-i", String(i));
      b.textContent = text;
      return b;
    }

    function close(refocus) {
      stop();
      if (pop && pop.parentNode) pop.parentNode.removeChild(pop);
      const el = state && state.el;
      pop = null; state = null;
      if (refocus && el && el.focus) el.focus();
    }

    function open(el, idx) {
      const entries = entriesOf(el), lect = lectWords(el);
      if (!lect.length) return false;
      if (!lect.includes(idx)) idx = lect[0];
      if (pop && pop.parentNode) pop.parentNode.removeChild(pop);
      state = { el, idx };
      const entry = entries[idx];
      const written = (words.words(el.textContent)[idx] || {}).text || words.strip(entry);
      pop = doc.createElement("div");
      pop.setAttribute("class", "lectkit-sound-pop");
      pop.setAttribute("role", "dialog");
      pop.setAttribute("aria-label", word("label"));
      const lang = el.getAttribute("lang");
      const top = doc.createElement("div");
      top.setAttribute("class", "lectkit-sound-row");
      if (lect.length > 1) top.appendChild(button("prev", "‹", word("previous")));
      const whole = button("word", written, word("word"));
      if (lang) whole.setAttribute("lang", lang);
      top.appendChild(whole);
      if (lect.length > 1) top.appendChild(button("next", "›", word("next")));
      top.appendChild(button("close", "×", word("close")));
      pop.appendChild(top);
      const row = doc.createElement("div");
      row.setAttribute("class", "lectkit-sound-syllables");
      row.setAttribute("role", "group");
      row.setAttribute("aria-label", word("syllables"));
      engine.syllables(entry).forEach((s, i) => {
        const b = button("syl", words.strip(s), "", i);
        if (lang) b.setAttribute("lang", lang);
        row.appendChild(b);
      });
      pop.appendChild(row);
      const label = doc.createElement("p");
      label.setAttribute("class", "lectkit-sound-label");
      label.textContent = word("label");
      pop.appendChild(label);
      doc.body.appendChild(pop);
      if (el.getBoundingClientRect && pop.style) {
        const r = el.getBoundingClientRect();
        const room = (win.innerWidth || 0) - (pop.offsetWidth || 0) - 8;
        pop.style.top = (r.bottom + (win.scrollY || 0) + 4) + "px";
        pop.style.left = (Math.max(8, Math.min(r.left, room > 8 ? room : r.left)) + (win.scrollX || 0)) + "px";
      }
      play(entry);
      return true;
    }

    function act(b) {
      const entries = entriesOf(state.el), lect = lectWords(state.el);
      const at = lect.indexOf(state.idx), kind = b.getAttribute("data-act");
      if (kind === "close") close(true);
      else if (kind === "word") play(entries[state.idx]);
      else if (kind === "syl") play(entries[state.idx], { syllable: Number(b.getAttribute("data-i")) });
      else open(state.el, lect[(at + (kind === "next" ? 1 : lect.length - 1)) % lect.length]);
    }

    function onClick(ev) {
      if (!engine) return;
      if (pop && inPop(ev.target)) {
        const b = up(ev.target, (n) => n.hasAttribute("data-act"));
        if (b) act(b);
        return;
      }
      const el = marked(ev.target);
      if (!el || inLink(el)) { if (pop) close(false); return; }
      open(el, wordAt(el, ev.clientX, ev.clientY));
    }

    function onKey(ev) {
      if (!engine) return;
      if (ev.key === "Escape") { if (pop) close(true); return; }
      if (ev.key !== "Enter" && ev.key !== " ") return;
      const el = ev.target;
      if (!el || !el.hasAttribute || !el.hasAttribute("data-syl") || inLink(el)) return;
      if (open(el, -1) && ev.preventDefault) ev.preventDefault();
    }

    /* Marked elements are made reachable by Tab a batch at a time once the model is in, so
       a long page is not held up; elements added later are found by an observer. */
    function arm(list) {
      const todo = Array.from(list);
      const step = () => {
        for (const el of todo.splice(0, 300)) {
          if (!el.hasAttribute("tabindex") && !inLink(el) && lectWords(el).length) el.setAttribute("tabindex", "0");
        }
        if (todo.length) win.setTimeout(step, 0);
      };
      step();
    }

    function load(src) {
      return new Promise((resolve, reject) => {
        const s = doc.createElement("script");
        s.setAttribute("src", src);
        s.onload = resolve; s.onerror = reject;
        doc.head.appendChild(s);
      });
    }

    const json = (url) => win.fetch(url).then((r) => {
      if (!r.ok) throw new Error(url);
      return r.json();
    });

    const ready = !mount ? Promise.resolve(false) : Promise.all([
      json(mount.getAttribute("data-model")), json(mount.getAttribute("data-words")),
      win.LKWords ? null : load(mount.getAttribute("data-words-src")),
    ]).then(([model, conf]) => {
      words = win.LKWords.create(conf);
      engine = createEngine(model, words, conf, win.LKKlatt);
      doc.addEventListener("click", onClick);
      doc.addEventListener("keydown", onKey);
      arm(doc.querySelectorAll("[data-syl]"));
      if (win.MutationObserver) {
        new win.MutationObserver((changes) => {
          for (const c of changes) {
            for (const n of c.addedNodes) {
              if (n.querySelectorAll && n !== pop) {
                arm((n.hasAttribute("data-syl") ? [n] : []).concat(Array.from(n.querySelectorAll("[data-syl]"))));
              }
            }
          }
        }).observe(doc.body, { childList: true, subtree: true });
      }
      mount.setAttribute("data-ready", "1");
      return true;
    }).catch(() => false);

    const api = { ready, speakable, render, play, stop, stats, slow: 0 };
    ready.then((ok) => { if (ok && engine) api.slow = engine.slow || 0; });
    return api;
  }

  if (typeof module === "object" && module.exports) module.exports = { createEngine, attach };
  else root.LKSound = attach(root);
})(typeof globalThis !== "undefined" ? globalThis : this);
