/* The words of the lect on a page. A tagged element carries data-syl: one entry for each
   word of its text, the placeholder for a word that is not of the lect, else the word's
   syllables with the site's mark between them. This script holds no spelling system: it
   reads assets/words.json and computes what lectkit/matching.py and lectkit/words.py
   compute, so a key made here is the key made there. Removing a marker never joins two
   letters into another grapheme: `key` puts the break marker back where they would. */
(function (root) {
  "use strict";

  function create(conf) {
    var o = conf.orthography || {};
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
    var inWord = (o.segment_markers || []).concat([brk]).join("")
      .replace(/[\\\]\[^-]/g, "\\$&");
    var word = new RegExp("\\p{L}(?:[\\p{L}" + inWord + "]*\\p{L})?", "gu");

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
      var out = [], m;
      text = String(text || "");
      word.lastIndex = 0;
      while ((m = word.exec(text)) !== null) {
        out.push({ text: m[0], start: m.index, end: m.index + m[0].length });
      }
      return out;
    }
    /* The words of a tagged element with their entries: [{text, start, end, entry,
       syllables}], entry null for a word that is not of the lect. */
    function entries(el) {
      var listed = String(el.getAttribute("data-syl") || "").split(" ");
      var found = words(el.textContent);
      if (found.length !== listed.length) return [];
      return found.map(function (w, i) {
        var lect = listed[i] !== conf.placeholder;
        w.entry = lect ? listed[i] : null;
        w.syllables = lect ? listed[i].split(conf.syllable_marker) : [];
        return w;
      });
    }
    return { key: key, strip: key, split: split, words: words, entries: entries, fold: folded,
             marker: conf.syllable_marker, placeholder: conf.placeholder };
  }

  var api = { create: create };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LKWords = api;
})(typeof window !== "undefined" ? window : this);
