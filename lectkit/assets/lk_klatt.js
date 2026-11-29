/* A formant synthesiser of the Klatt kind, after Praat's KlattGrid "To Sound"
   (dwtools/KlattGrid.cpp, dwtools/Resonator.cpp, fon/PitchTier_to_PointProcess.cpp,
   fon/RealTier.cpp), restricted to what a score from lk_sound.js drives:

     phonation    pitch tier -> glottal pulse times -> power-function flow (powers 3 and
                  4, open phase 0.7, Praat's defaults) -> first difference -> voicing
                  amplitude (dB SPL). Optional flutter and a soft closing phase.
     vocal tract  an optional nasal pole and zero, then the cascade oral formants, each a
                  resonator normalised at DC with coefficients set every sample
     frication    low-passed uniform noise x frication amplitude, band-passed per burst

   It holds signal processing only. Every level, formant, bandwidth, length and pitch is
   in the score or the voice it is handed; nothing here is a fact about a language or a
   speaker. The noise generator is seeded, so the same score gives the same samples.

   Works as a classic script (globalThis.LKKlatt) and under Node (require). */
(function (root) {
  "use strict";

  const DBSPL_to_A = (x) => Math.pow(10, x / 20) * 2e-5;
  const DB_to_A = (x) => Math.pow(10, x / 20);

  // Constant extrapolation, linear in between.
  function valueAt(tier, t) {
    const n = tier.length;
    if (n === 0) return NaN;
    if (t <= tier[0][0]) return tier[0][1];
    if (t >= tier[n - 1][0]) return tier[n - 1][1];
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (tier[mid][0] <= t) lo = mid; else hi = mid;
    }
    const [t1, v1] = tier[lo], [t2, v2] = tier[hi];
    if (t2 === t1) return (v1 + v2) / 2;
    return v1 + ((t - t1) / (t2 - t1)) * (v2 - v1);
  }

  // A tier is a sorted set keyed on time: of two points at one time the first stays.
  function tierFrom(points) {
    const out = [];
    const seen = new Set();
    for (const [t, v] of points) {
      if (seen.has(t)) continue;
      seen.add(t);
      out.push([t, v]);
    }
    out.sort((a, b) => a[0] - b[0]);
    return out;
  }

  // A pulse each time the integral of the pitch passes 1.
  function pulses(pitch, xmin, xmax) {
    const out = [];
    const size = pitch.length;
    if (size === 0) return out;
    let area = 0.5;
    for (let interval = 0; interval <= size; interval++) {
      const t1 = interval === 0 ? xmin : pitch[interval - 1][0];
      const t2 = interval === size ? xmax : pitch[interval][0];
      const f1 = pitch[interval === 0 ? 0 : interval - 1][1];
      const f2 = pitch[interval === size ? size - 1 : interval][1];
      area += (t2 - t1) * 0.5 * (f1 + f2);
      while (area >= 1.0) {
        const slope = (f2 - f1) / (t2 - t1);
        area -= 1.0;
        const disc = f2 * f2 - 2.0 * area * slope;
        out.push(t2 - (2.0 * area) / (f2 + Math.sqrt(Math.max(0, disc))));
      }
    }
    return out;
  }

  function periodAt(t, i, maxPeriod) {
    let period = NaN;
    if (i >= 1) {
      period = t[i] - t[i - 1];
      if (period > maxPeriod) period = NaN;
    }
    if (Number.isNaN(period) && i < t.length - 1) {
      period = t[i + 1] - t[i];
      if (period > maxPeriod) period = NaN;
    }
    return period;
  }

  function absMax(z, nt) {
    let m = 0;
    for (let i = 1; i <= nt; i++) { const a = Math.abs(z[i]); if (a > m) m = a; }
    return m;
  }

  // Flutter: three slow sines (Klatt & Klatt 1990), as Praat applies them.
  function applyFlutter(t, fl, maxPeriod) {
    let tsum = 0;
    for (let it = 1; it < t.length; it++) {
      const at = t[it - 1], period = t[it] - t[it - 1];
      if (period < maxPeriod) {
        const s3 = Math.sin(2 * Math.PI * 12.7 * at) + Math.sin(2 * Math.PI * 7.1 * at)
          + Math.sin(2 * Math.PI * 4.7 * at);
        tsum += period / (1 + (fl / 50) * s3) - period;
      }
      t[it] += tsum;
    }
  }

  // The collision point for powers that differ by one: Praat's quadratic case.
  function collisionPoint(n, m, cp) {
    if (cp <= 0) return 1;
    const a = 1 / cp, b = m - a, c = -n;
    const d = b * b - 4 * a * c;
    if (d < 0) return 1;
    return Math.max((-b - Math.sqrt(d)) / (2 * a), (-b + Math.sqrt(d)) / (2 * a));
  }

  function phonation(g, nt, dx, x1, opts) {
    const z = new Float64Array(nt + 1);          // 1-based
    const pitch = g.pitch;
    if (!pitch.length) throw new Error("pitch tier is empty");
    if (!g.voicingAmplitude.length) throw new Error("voicing amplitude tier is empty");
    let minPitch = Infinity;
    for (const [, v] of pitch) minPitch = Math.min(minPitch, v);
    const maxPeriod = 2.0 / (minPitch || (g.xmax - g.xmin));
    const t = pulses(pitch, g.xmin, g.xmax);
    if (opts.flutter) applyFlutter(t, opts.flutter, maxPeriod);

    const power1 = 3, power2 = 4, openPhase = 0.7;
    const cp = opts.collisionPhase || 0;
    const re = collisionPoint(power1, power2, cp);
    const amplitude = 1 / (Math.pow(power1 / power2, 1 / (power2 / power1 - 1)) * (1 - power1 / power2));
    let lastVal = NaN;
    for (let it = 0; it < t.length; it++) {
      let period = periodAt(t, it, maxPeriod);
      if (Number.isNaN(period)) period = 0.5 * maxPeriod;
      const tc = t[it];
      const te = re * period * openPhase;
      let mid = Math.floor((tc - x1) / dx) + 1;
      let begin = mid - Math.floor(te / dx);
      if (begin < 1) begin = 0;
      if (mid > nt) mid = nt;
      for (let i = begin; i <= mid; i++) {
        const tsamp = x1 + (i - 1) * dx;
        const phase = (tsamp - (tc - te)) / (period * openPhase);
        if (phase > 0) {
          const flow = amplitude * (Math.pow(phase, power1) - Math.pow(phase, power2));
          if (i === 0) { lastVal = flow; continue; }
          z[i] += flow;
        }
      }
      // The return phase: an exponential decay from the collision point.
      const phase = te / (period * openPhase);
      const flow = amplitude * (Math.pow(phase, power1) - Math.pow(phase, power2));
      if (cp > 0 && flow > 0) {
        const ta = cp * period * openPhase;
        const factor = Math.exp(-dx / ta);
        let value = flow * Math.exp(-(x1 + mid * dx - tc) / ta);
        const end = Math.min(nt, mid + Math.floor(20 * ta / dx));
        for (let i = mid + 1; i <= end; i++) { z[i] += value; value *= factor; }
      }
    }
    // Flow derivative, rescaled to the flow's own extremum.
    const extremum = absMax(z, nt);
    if (Number.isNaN(lastVal)) lastVal = 0;
    for (let i = 1; i <= nt; i++) { const v = z[i]; z[i] -= lastVal; lastVal = v; }
    const after = absMax(z, nt);
    if (after > 0) for (let i = 1; i <= nt; i++) z[i] *= extremum / after;
    for (let i = 1; i <= nt; i++) {
      z[i] *= DBSPL_to_A(valueAt(g.voicingAmplitude, x1 + (i - 1) * dx));
    }
    return z;
  }

  // Resonator (normalised at DC): y[n] = a x[n] + b y[n-1] + c y[n-2].
  function resonate(z, nt, dx, x1, ftier, btier) {
    if (!ftier.length && !btier.length) return;
    if (!ftier.length || !btier.length) throw new Error("formant tier without bandwidth");
    const nyquist = 0.5 / dx;
    let a = 1, b = 0, c = 0, p1 = 0, p2 = 0;
    for (let i = 1; i <= nt; i++) {
      const t = x1 + (i - 1) * dx;
      const f = valueAt(ftier, t), bw = valueAt(btier, t);
      if (f <= nyquist && !Number.isNaN(bw)) {
        const r = Math.exp(-Math.PI * dx * bw);
        c = -(r * r);
        b = 2.0 * r * Math.cos(2.0 * Math.PI * f * dx);
        a = 1.0 - b - c;
      }
      const y = a * z[i] + b * p1 + c * p2;
      p2 = p1; p1 = y;
      z[i] = y;
    }
  }

  // Antiresonator: y[n] = a (x[n] - b x[n-1] - c x[n-2]), a = 1 / (1 - b - c).
  function antiresonate(z, nt, dx, x1, ftier, btier) {
    let p1 = 0, p2 = 0;
    for (let i = 1; i <= nt; i++) {
      const t = x1 + (i - 1) * dx;
      const r = Math.exp(-Math.PI * dx * valueAt(btier, t));
      const c = -(r * r), b = 2.0 * r * Math.cos(2.0 * Math.PI * valueAt(ftier, t) * dx);
      const a = 1.0 / (1.0 - b - c);
      const x = z[i];
      z[i] = a * (x - b * p1 - c * p2);
      p2 = p1; p1 = x;
    }
  }

  // A parallel-branch resonator (0 dB at its own peak), written to a new array.
  function bandpass(x, nt, dx, f, bw) {
    const out = new Float64Array(nt + 1);
    const r = Math.exp(-Math.PI * dx * bw);
    const c = -(r * r), b = 2.0 * r * Math.cos(2.0 * Math.PI * f * dx);
    const a = (1.0 + c) * Math.sin(2.0 * Math.PI * f * dx);
    let p1 = 0, p2 = 0;
    for (let i = 1; i <= nt; i++) {
      const y = a * x[i] + b * p1 + c * p2;
      p2 = p1; p1 = y; out[i] = y;
    }
    return out;
  }

  /* Each burst goes through its own band-pass at the score's centre and bandwidth,
     levelled to carry the energy the unfiltered burst had, so the band shows without the
     burst getting louder. A little stays unfiltered so the release keeps a broad edge. */
  function shapedBursts(g, noise, nt, dx, x1) {
    const bypass = new Float64Array(nt + 1);
    for (let i = 1; i <= nt; i++) {
      const v = g.fricationBypass.length ? valueAt(g.fricationBypass, x1 + (i - 1) * dx) : NaN;
      bypass[i] = noise[i] * (Number.isNaN(v) ? 0 : DB_to_A(v));
    }
    const bursts = g.bursts || [];
    if (!bursts.length) return bypass;
    const out = new Float64Array(nt + 1);
    for (let k = 0; k < bursts.length; k++) {
      const lo = k === 0 ? -Infinity : (bursts[k - 1].t + bursts[k].t) / 2;
      const hi = k === bursts.length - 1 ? Infinity : (bursts[k].t + bursts[k + 1].t) / 2;
      const band = bandpass(bypass, nt, dx, bursts[k].f, bursts[k].bw);
      let eIn = 0, eOut = 0, eMix = 0;
      for (let i = 1; i <= nt; i++) {
        const t = x1 + (i - 1) * dx;
        if (t < lo || t >= hi) continue;
        eIn += bypass[i] * bypass[i]; eOut += band[i] * band[i];
      }
      const gain = eOut > 0 ? Math.sqrt(eIn / eOut) : 0;
      for (let i = 1; i <= nt; i++) {
        const t = x1 + (i - 1) * dx;
        if (t < lo || t >= hi) continue;
        out[i] = 0.95 * gain * band[i] + 0.3 * bypass[i];
        eMix += out[i] * out[i];
      }
      const fix = eMix > 0 ? Math.sqrt(eIn / eMix) : 0;
      for (let i = 1; i <= nt; i++) {
        const t = x1 + (i - 1) * dx;
        if (t >= lo && t < hi) out[i] *= fix;
      }
    }
    return out;
  }

  /* The nasal murmur: a pole and a zero in the cascade. Held at one frequency they cancel;
     during a segment the score marks as nasal the zero moves to `zero`, which puts the
     murmur's low resonance and dip in. `nasal` is {pole: [Hz, bandwidth], zero: Hz}. */
  function nasalZeroTier(g, nasal, ramp) {
    const pole = nasal.pole[0];
    const fz = [[0, pole]];
    for (const s of g.segments || []) {
      if (!s.nasal) continue;
      const r = Math.min(ramp, (s.t1 - s.t0) / 3);
      fz.push([s.t0, pole], [s.t0 + r, nasal.zero], [s.t1 - r, nasal.zero], [s.t1, pole]);
    }
    return tierFrom(fz);
  }

  /* The place antiformant: a zero at the row's place frequency with its pole `ratio`
     above it, both at `rest` (where they cancel) outside such a row. */
  function placeTiers(g, place) {
    const [rf, rb] = place.rest, zf = [[0, rf]], zb = [[0, rb]], pf = [[0, rf]];
    for (const s of g.segments || []) {
      if (!s.zero) continue;
      const e = Math.min(0.002, (s.t1 - s.t0) / 4), ts = [s.t0, s.t0 + e, s.t1 - e, s.t1];
      const [f, bw] = s.zero;
      ts.forEach((t, k) => {
        const inside = k === 1 || k === 2;
        zf.push([t, inside ? f : rf]); zb.push([t, inside ? bw : rb]); pf.push([t, inside ? f * place.ratio : rf]);
      });
    }
    return { zf: tierFrom(zf), zb: tierFrom(zb), pf: tierFrom(pf) };
  }

  // Uniform noise (mulberry32).
  function makeRandom(seed) {
    let s = seed >>> 0 || 1;
    return () => {
      s = (s + 0x6D2B79F5) >>> 0;
      let r = Math.imul(s ^ (s >>> 15), 1 | s);
      r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r;
      return ((r ^ (r >>> 14)) >>> 0) / 4294967296 * 2 - 1;
    };
  }

  function frication(g, nt, dx, x1, rand) {
    const noise = new Float64Array(nt + 1);
    let last = 0;
    for (let i = 1; i <= nt; i++) {
      const t = x1 + (i - 1) * dx;
      let val = rand();
      let a = 0;
      if (g.fricationAmplitude.length) {
        const db = valueAt(g.fricationAmplitude, t);
        a = Number.isNaN(db) ? 0 : DBSPL_to_A(db);
      }
      last = (val += 0.75 * last);
      noise[i] = val * a;
    }
    return shapedBursts(g, noise, nt, dx, x1);
  }

  /* grid: { xmin, xmax, pitch, voicingAmplitude, oralFormants: {n: {f, b}},
             fricationAmplitude, fricationBypass, bursts: [{t, f, bw}],
             segments: [{t0, t1, nasal}] }
     each tier a list of [time, value]. opts: { flutter, collisionPhase,
     nasal: {pole, zero}, ramp }. Returns a Float64Array at `fs`, peak 0.99. */
  function toSound(grid, fs, seed, opts) {
    opts = opts || {};
    const g = Object.assign({ xmin: 0, fricationAmplitude: [], fricationBypass: [],
      oralFormants: {} }, grid);
    for (const k of ["pitch", "voicingAmplitude", "fricationAmplitude", "fricationBypass"]) {
      g[k] = tierFrom(g[k] || []);
    }
    const dx = 1 / fs;
    const nt = Math.ceil((g.xmax - g.xmin) * fs);
    const x1 = (g.xmin + g.xmax) / 2 - 0.5 * (nt - 1) * dx;

    const z = phonation(g, nt, dx, x1, opts);
    if (opts.nasal && (g.segments || []).some((s) => s.nasal)) {
      const bw = [[0, opts.nasal.pole[1]]];
      resonate(z, nt, dx, x1, [[0, opts.nasal.pole[0]]], bw);
      antiresonate(z, nt, dx, x1, nasalZeroTier(g, opts.nasal, opts.ramp || 0.025), bw);
    }
    if (opts.place && (g.segments || []).some((s) => s.zero)) {
      const t = placeTiers(g, opts.place);
      resonate(z, nt, dx, x1, t.pf, t.zb);
      antiresonate(z, nt, dx, x1, t.zf, t.zb);
    }
    const formants = Object.keys(g.oralFormants).map(Number).sort((a, b) => a - b);
    for (const n of formants) {
      const row = g.oralFormants[n];
      resonate(z, nt, dx, x1, tierFrom(row.f || []), tierFrom(row.b || []));
    }
    const fr = frication(g, nt, dx, x1, makeRandom(seed || 1));
    const out = new Float64Array(nt);
    for (let i = 1; i <= nt; i++) out[i - 1] = z[i] + fr[i];
    let peak = 0;
    for (const v of out) peak = Math.max(peak, Math.abs(v));
    if (peak > 0) for (let i = 0; i < nt; i++) out[i] *= 0.99 / peak;
    return out;
  }

  function percentile(abs, q) {
    const s = Float64Array.from(abs).sort();
    const pos = (q / 100) * (s.length - 1);
    const i = Math.floor(pos), f = pos - i;
    return i + 1 < s.length ? s[i] * (1 - f) + s[i + 1] * f : s[i];
  }

  function fade(out, n, rising, from) {
    for (let k = 0; k < n; k++) {
      const w = n === 1 ? (rising ? 0 : 1) : k / (n - 1);
      out[from + k] *= rising ? w : 1 - w;
    }
  }

  // Faded edges, then a soft limiter about the 99.5th percentile of the level.
  function normalise(x, sr) {
    const out = Float64Array.from(x);
    if (!out.length) return out;
    const n = Math.min(Math.floor(sr * 0.012), Math.floor(out.length / 4)) || 1;
    fade(out, n, true, 0);
    fade(out, n, false, out.length - n);
    const abs = out.map(Math.abs);
    let ref = percentile(abs, 99.5);
    if (!ref) { for (const v of abs) ref = Math.max(ref, v); ref = ref || 1; }
    const k = Math.tanh(1.15);
    for (let i = 0; i < out.length; i++) out[i] = Math.tanh((0.62 * out[i] / ref) * 1.15) / k;
    return out;
  }

  function trimSilence(x, sr, floorDb, marginS) {
    floorDb = floorDb === undefined ? -40 : floorDb;
    marginS = marginS === undefined ? 0.010 : marginS;
    let peak = 0;
    for (const v of x) peak = Math.max(peak, Math.abs(v));
    const thr = peak * Math.pow(10, floorDb / 20);
    let first = -1, last = -1;
    for (let i = 0; i < x.length; i++) if (Math.abs(x[i]) > thr) { if (first < 0) first = i; last = i; }
    if (first < 0) return x;
    const margin = Math.floor(sr * marginS);
    const out = x.slice(Math.max(0, first - margin), Math.min(x.length, last + 1 + margin));
    const n = Math.min(Math.floor(sr * 0.003), Math.floor(out.length / 4)) || 1;
    fade(out, n, true, 0);
    fade(out, n, false, out.length - n);
    return out;
  }

  /* ── score -> grid ───────────────────────────────────────────────────────
     A score is one row per stretch of sound, in order:

       { f: [f1, f2, f3], bw: [b1, b2, b3], ms,
         amp     voicing amplitude in dB (0: no voicing),
         st, level   pitch in semitones about the falling baseline, when `level`,
         burst: [Hz, bandwidth], sustain   noise: a burst that decays, or one held,
         ramp_to   a voicing amplitude to reach by the end of the row,
         trill: {rate, depth}   voicing dips `depth` dB, `rate` times a second,
         nasal   the row is a nasal murmur,
         f_in, f_out, edge_ms   formants at the row's own edges, edge_ms inside them,
                 in place of a hold of its targets,
         burst_db, bypass_db   added to the burst's level and to its unfiltered path,
         zero: [Hz, bandwidth]   a place antiformant during the row (voice.place_nasal),
         dip: {st, at, back}   pitch `st` semitones down at `at` of the row, back by
                 `back` (or held), when `level`,
         onset: {st, ms}   the row starts `st` semitones down and is back after `ms` }

     `voice` is { pitch_start, pitch_end, declination, lead_ms, transition_ms,
     upper_formants: [[Hz, bandwidth]], burst: {level, bypass}, place_nasal: {ratio,
     rest: [Hz, bandwidth]} }. */
  const r5 = (x) => Number(x.toFixed(5)), r2 = (x) => Number(x.toFixed(2));

  // The falling line the pitch sits on: `declination` semitones a second from
  // pitch_start, never below pitch_end.
  function baseline(at, dur, voice) {
    if (dur <= 0) return voice.pitch_start;
    const full = 12 * Math.log2(voice.pitch_start / voice.pitch_end);
    const fall = Math.min(full, (voice.declination || 0) * dur);
    const fraction = Math.min(1, Math.max(0, at / dur));
    return voice.pitch_start * Math.pow(2, -fall * fraction / 12);
  }

  function pitchTrack(score, lead, duration, voice) {
    const span = duration - lead;
    const base = (at) => baseline(at - lead, span, voice);
    const track = [[0, voice.pitch_start]];
    let time = lead;
    for (const row of score) {
      const len = row.ms / 1000;
      const st = row.st || 0, put = (at, v) => track.push([at, base(at) * Math.pow(2, v / 12)]);
      if (row.level && row.dip) {
        const d = row.dip;
        const pts = [[0.08, st], [d.at, st - d.st]].concat(d.back ? [[d.back, st], [0.92, st]] : [[0.92, st - d.st]]);
        for (const [o, v] of pts) put(time + len * o, v);
      } else if (row.level) {
        const on = row.onset && row.onset.st && row.onset.ms ? Math.min(row.onset.ms / 1000, len * 0.9) : 0;
        if (on) { put(time + 0.0005, st - row.onset.st); put(time + on, st); }
        for (const o of [0.08, 0.5, 0.92]) if (!on || time + len * o > time + on) put(time + len * o, st);
      }
      time += len;
    }
    track.push([duration, base(duration)]);
    const seen = new Set(), res = [];
    for (const p of track.sort((a, b) => a[0] - b[0] || a[1] - b[1])) {
      const key = Math.round(p[0] * 1e4);
      if (!seen.has(key)) { seen.add(key); res.push(p); }
    }
    return res;
  }

  function gridFromScore(score, voice) {
    const total = score.reduce((s, row) => s + row.ms, 0) / 1000;
    const lead = (voice.lead_ms || 0) / 1000, duration = total + 2 * lead;
    const transition = (voice.transition_ms || 0) / 1000;
    const fS = { 1: [], 2: [], 3: [] }, bS = { 1: [], 2: [], 3: [] };
    const av = [[0, 0]], af = [[0, 0]], bypass = [[0, 0]], bursts = [], segments = [];
    let time = lead;
    for (const row of score) {
      const span = row.ms / 1000, mid = time + span / 2;
      const hold = Math.min(transition, span / 3), edge_s = (row.edge_ms || 0) / 1000;
      const a = row.f_in ? time + edge_s : time + hold, b = row.f_in ? time + span - edge_s : time + span - hold;
      for (const n of [1, 2, 3]) {
        fS[n].push([a, (row.f_in || row.f)[n - 1]], [b, (row.f_out || row.f)[n - 1]]);
        bS[n].push([time + hold, row.bw[n - 1]], [time + span - hold, row.bw[n - 1]]);
      }
      const level = row.amp || 0;
      const edge = Math.min(0.006, span / 3);
      av.push([time + edge, level]);
      if (row.ramp_to) av.push([time + span, row.ramp_to]);
      else av.push([time + span - edge, level]);
      if (row.burst && voice.burst) {
        const attack = Math.min(0.003, span / 4);
        const hold_to = row.sustain ? time + span - attack : time + attack;
        const lv = voice.burst.level + (row.burst_db || 0), bp = voice.burst.bypass + (row.bypass_db || 0);
        af.push([time, 0], [time + attack, lv], [hold_to, lv], [time + span, 0]);
        bypass.push([time, 0], [time + attack, bp], [hold_to, bp], [time + span, 0]);
        bursts.push({ t: r5(mid), f: row.burst[0], bw: row.burst[1] });
      }
      if (row.trill) {
        const cycles = Math.max(2, Math.floor(span * row.trill.rate));
        for (let k = 0; k < cycles * 2 + 1; k++) {
          av.push([time + span * k / (cycles * 2), k % 2 === 0 ? level : level - row.trill.depth]);
        }
      }
      segments.push(Object.assign({ t0: r5(time), t1: r5(time + span), nasal: !!row.nasal },
                                  row.zero ? { zero: row.zero } : null));
      time += span;
    }
    av.push([duration, 0]); af.push([duration, 0]); bypass.push([duration, 0]);

    const out = (pts) => pts.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1])
      .map(([t, v]) => [r5(t), r2(v)]);
    const grid = {
      xmin: 0, xmax: r5(duration), segments, bursts,
      pitch: out(pitchTrack(score, lead, duration, voice)),
      voicingAmplitude: [[0, 0]].concat(out(av)),
      oralFormants: {},
      fricationAmplitude: bursts.length ? out(af) : [],
      fricationBypass: bursts.length ? out(bypass) : [],
    };
    for (const n of [1, 2, 3]) grid.oralFormants[n] = { f: out(fS[n]), b: out(bS[n]) };
    (voice.upper_formants || []).forEach((row, k) => {
      grid.oralFormants[4 + k] = { f: [[0, row[0]]], b: [[0, row[1]]] };
    });
    return grid;
  }

  // The clip a reader hears, end to end: { samples: Float32Array, sr }.
  function render(score, voice, seed) {
    const sr = voice.sample_rate || 44100;
    const raw = toSound(gridFromScore(score, voice), sr, seed || 1, {
      flutter: voice.flutter || 0, collisionPhase: voice.closing_phase || 0,
      nasal: voice.nasal || null, place: voice.place_nasal || null, ramp: (voice.transition_ms || 25) / 1000 });
    return { samples: Float32Array.from(trimSilence(normalise(raw, sr), sr)), sr };
  }

  const api = { render, toSound, gridFromScore, baseline, valueAt, pulses, normalise, trimSilence };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LKKlatt = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
