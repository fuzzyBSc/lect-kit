"""Braille for a rendered site (features/braille.feature).

A consumer that runs after the pages are written (knowledge/spec_build.md, "The site
shell" and "Checking the site"). It reads only renderings/ and the store's
render/braille.yaml. This module is the reference engine; lectkit/assets/lk_braille.js is
the same engine in the browser, driven by the same rules. The kit holds no cell table:
every cell below is the store's, written as dot numbers, a sign being a list of cells and
a cell a list of dots (`[[4], [1, 2]]` is two cells; `[]` is a blank cell).

    geometry  cells (per line), lines (per page)
    output    encoding (brf | unicode); for brf, table: the 64 characters that stand for
              the six-dot cells in the order of their dot patterns; line_end; page_break
    print     the code non-lect text is written in:
              letters, digits, punctuation   {character: sign}
              indicators   capital, capital_word, number, grade1, note_open, note_close
              number_marks characters that stay inside a number between two digits
              modifiers    {combining mark: sign}, written before the letter
              alphabets    [{indicator, letters: {character: letter of `letters`}}]
              subscripts   {indicator, digits: {character: digit}}
              quotes       {character: {open, close}}: open before a letter or digit
              named        {character: words}, written as a transcriber's note
              drop         characters left out; drop_categories: Unicode general
                           categories left out
              runs         [{ranges: [[first, last]], say}]: a run of such characters is
                           one transcriber's note
              unknown      the note for any other character ("{code}" is its code point)
    lect      the lect's own rules:
              graphemes        {grapheme: sign} for a grapheme with a sign of its own; any
                               other grapheme is spelled with the print code's letters
              break_marker     none (no cell: back-translation restores it where the
                               cells would otherwise read as another grapheme) or a sign
              segment_markers  {marker: sign}; syllable_marker names the one of them that
                               parts syllables
              word             the indicator before one lect word
              passage          open, close (indicators), from (how many lect words in a
                               row make a passage)
              capital          indicator (the print code's capital indicator before a
                               capital's cell) | none
    cover     [{heading, level} | {text}]: the cover page; a lect word is in {braces}
    wording   page, collection (button labels; a collection's own label wins), building
              ("{n}", "{total}"), done ("{pages}"), failed ("{n}"), error ("{error}"),
              nothing, file and collection_file (file names; "{title}")
    pages     skip (path patterns of pages with no control), collections ([{page, links,
              label}]: a page whose links matching the pattern `links`, written as the
              page writes them, are offered as one file, in link order)
    walk      root, place (selectors: where the page's text is, and what the control
              follows), skip (selectors never transcribed), table ({cell: "{header}:
              {value}", between}), indent ({heading, paragraph, item, pre}: [first line,
              later lines]), centre (heading levels centred when they fit), parts
              ({each, place}: selectors of the parts of a page each offered as a file of
              its own, and what a part's button follows; such a page has no button for
              the whole, and the wording needs part, the button's label, and part_file,
              the file name, in which "{id}" is the part's id)

A word is checked by its matching key (lectkit/matching.py): it must come back from its
cells spelled as it went in, break marker included.
"""
from __future__ import annotations

import json
import re
import unicodedata
from html import escape
from pathlib import Path

from lectkit import shell, site, words, yamlio
from lectkit.hgrep import Orthography
from lectkit.matching import Matcher
from lectkit.site import RenderError
from lectkit.site_checks import Finding

CONF_REL = "render/braille.yaml"
WORDS_REL = "assets/words.json"
RULES_REL = "braille/rules.json"
MARKS = ("<!-- lectkit-braille -->", "<!-- /lectkit-braille -->")
ASSET_FILES = ("lk_braille.js", "lk_braille.css")
SECTIONS = {"geometry": dict, "output": dict, "print": dict, "lect": dict, "cover": list,
            "wording": dict, "pages": dict, "walk": dict}
NEEDED = ("geometry", "output", "print", "lect", "wording")
INDICATORS = ("capital", "capital_word", "number", "grade1", "note_open", "note_close")
WORDING = ("page", "building", "done", "failed", "error", "nothing", "file")
INDENTS = {"heading": (0, 2), "paragraph": (2, 0), "item": (0, 2), "pre": (0, 2)}
BLANK = "\u2800"
PAGE = "\f"
SPACE = " \t\n\r\f\v\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000"
_SPLIT = re.compile("([" + SPACE + "]+)")
_BRACED = re.compile(r"\{([^{}]+)\}")
_FIRST_MARK, _LAST_MARK = "\u0300", "\u036f"


def _bad(key: str, why: str) -> RenderError:
    return RenderError(f"{CONF_REL}: {key}: {why}")


def _sign(value: object, key: str, top: int = 8) -> str:
    """A sign's cells as braille characters."""
    if not isinstance(value, list) or not value or any(
            not isinstance(c, list) or len(set(map(str, c))) != len(c)
            or any(isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= top for d in c)
            for c in value):
        raise _bad(key, f"must be a list of cells, each a list of dot numbers from 1 to {top}")
    return "".join(chr(0x2800 + sum(1 << (d - 1) for d in c)) for c in value)


def _signs(value: object, key: str, top: int) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise _bad(key, "must map each character to its cells")
    return {str(k): _sign(v, f"{key}: {k}", top) for k, v in value.items()}


def _letter(ch: str) -> bool:
    return unicodedata.category(ch)[0] == "L"


def _capital(ch: str) -> bool:
    return ch != ch.lower() and ch == ch.upper()


def _said(ch: str) -> bool:
    return unicodedata.category(ch)[0] in "LN"


class Tables:
    """A configuration's cells and settings, converted once and checked as they are."""

    def __init__(self, conf: dict):
        g, o, p, lect = conf["geometry"], conf["output"], conf["print"], conf["lect"]
        self.width, self.lines = g.get("cells"), g.get("lines")
        for key, v in (("cells", self.width), ("lines", self.lines)):
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise _bad(f"geometry: {key}", "must be a whole number")
        self.encoding = o.get("encoding")
        if self.encoding not in ("brf", "unicode"):
            raise _bad("output: encoding", "must be brf or unicode")
        self.table = o.get("table")
        if self.encoding == "brf" and (not isinstance(self.table, str) or len(self.table) != 64
                                       or len(set(self.table)) != 64):
            raise _bad("output: table", "must be the 64 different characters that stand for the six-dot cells")
        self.line_end, self.page_break = o.get("line_end", "\n"), o.get("page_break", "\f")
        for key, v in (("line_end", self.line_end), ("page_break", self.page_break)):
            if not isinstance(v, str):
                raise _bad(f"output: {key}", "must be text")
        top = 6 if self.encoding == "brf" else 8
        self.letters = _signs(p.get("letters"), "print: letters", top)
        self.digits = _signs(p.get("digits"), "print: digits", top)
        self.punct = _signs(p.get("punctuation"), "print: punctuation", top)
        self.modifiers = _signs(p.get("modifiers"), "print: modifiers", top)
        ind = p.get("indicators")
        if not isinstance(ind, dict):
            raise _bad("print: indicators", "is needed")
        self.ind = {k: (_sign(ind[k], f"print: indicators: {k}", top) if k in ind else "") for k in INDICATORS}
        self.number_marks = [str(c) for c in p.get("number_marks") or []]
        self.alphabets = []
        for n, a in enumerate(p.get("alphabets") or [], 1):
            if not isinstance(a, dict) or not isinstance(a.get("letters"), dict):
                raise _bad(f"print: alphabets: {n}", "needs an indicator and letters")
            self.alphabets.append((_sign(a.get("indicator"), f"print: alphabets: {n}: indicator", top),
                                   {str(k): str(v) for k, v in a["letters"].items()}))
        sub = p.get("subscripts") or {}
        self.sub_digits = {str(k): str(v) for k, v in (sub.get("digits") or {}).items()}
        self.sub = _sign(sub.get("indicator"), "print: subscripts: indicator", top) if sub else ""
        self.quotes = {}
        for ch, q in (p.get("quotes") or {}).items():
            if not isinstance(q, dict):
                raise _bad(f"print: quotes: {ch}", "needs open and close")
            self.quotes[str(ch)] = (_sign(q.get("open"), f"print: quotes: {ch}: open", top),
                                    _sign(q.get("close"), f"print: quotes: {ch}: close", top))
        self.named = {str(k): str(v) for k, v in (p.get("named") or {}).items()}
        self.drop = {str(c) for c in p.get("drop") or []}
        self.drop_categories = {str(c) for c in p.get("drop_categories") or []}
        self.runs = []
        for n, r in enumerate(p.get("runs") or [], 1):
            ranges = r.get("ranges") if isinstance(r, dict) else None
            if not isinstance(ranges, list) or any(not isinstance(x, list) or len(x) != 2 for x in ranges):
                raise _bad(f"print: runs: {n}", "needs ranges, each a first and a last character, and say")
            self.runs.append(([(str(a), str(b)) for a, b in ranges], str(r.get("say") or "")))
        self.unknown = str(p.get("unknown") or "")
        self.digit_signs = set(self.digits.values())

        self.own = _signs(lect.get("graphemes"), "lect: graphemes", top)
        brk = lect.get("break_marker", "none")
        self.break_sign = "" if brk in (None, "none") else _sign(brk, "lect: break_marker", top)
        self.markers = _signs(lect.get("segment_markers"), "lect: segment_markers", top)
        if any(len(m) != 1 for m in self.markers):
            raise _bad("lect: segment_markers", "each marker must be one character")
        self.word = _sign(lect.get("word"), "lect: word", top) if lect.get("word") else ""
        ps = lect.get("passage") or {}
        self.passage_open = _sign(ps.get("open"), "lect: passage: open", top) if ps else ""
        self.passage_close = _sign(ps.get("close"), "lect: passage: close", top) if ps else ""
        self.passage_from = ps.get("from", 0)
        if isinstance(self.passage_from, bool) or not isinstance(self.passage_from, int):
            raise _bad("lect: passage: from", "must be a whole number")
        if lect.get("capital", "indicator") not in ("indicator", "none"):
            raise _bad("lect: capital", "must be indicator or none")
        self.lect_capital = lect.get("capital", "indicator") == "indicator"

        walk = conf.get("walk") or {}
        self.indent = {}
        for kind, default in INDENTS.items():
            v = (walk.get("indent") or {}).get(kind, list(default))
            if not isinstance(v, list) or len(v) != 2 or any(
                    isinstance(n, bool) or not isinstance(n, int) or not 0 <= n < self.width for n in v):
                raise _bad(f"walk: indent: {kind}", "must be two whole numbers smaller than the line")
            self.indent[kind] = (v[0], v[1])
        self.centre = walk.get("centre", 0)
        if isinstance(self.centre, bool) or not isinstance(self.centre, int):
            raise _bad("walk: centre", "must be a heading level")
        self.cover = []
        for n, b in enumerate(conf.get("cover") or [], 1):
            if not isinstance(b, dict) or not isinstance(b.get("heading", b.get("text")), str):
                raise _bad(f"cover: {n}", "needs heading or text")
            self.cover.append(b)


def load_config(store: Path) -> dict | None:
    """The store's braille rules, checked; None when the store has none."""
    p = Path(store) / CONF_REL
    if not p.is_file():
        return None
    try:
        conf = yamlio.load_file(p)
    except yamlio.YamlError:
        raise RenderError(f"{CONF_REL} is not valid YAML") from None
    if not isinstance(conf, dict):
        raise RenderError(f"{CONF_REL} must be a mapping")
    for key, value in conf.items():
        if key not in SECTIONS:
            raise RenderError(f"{CONF_REL}: names a section the kit doesn't have ({key})")
        if not isinstance(value, SECTIONS[key]):
            raise _bad(key, "is not the shape the kit reads")
    for key in NEEDED:
        if key not in conf:
            raise _bad(key, "is needed")
    for key in WORDING:
        if not isinstance(conf["wording"].get(key), str) or not conf["wording"][key].strip():
            raise _bad(f"wording: {key}", "is needed")
    for n, c in enumerate((conf.get("pages") or {}).get("collections") or [], 1):
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) and c[k] for k in ("page", "links")):
            raise _bad(f"pages: collections: {n}", "needs page and links")
    parts = (conf.get("walk") or {}).get("parts")
    if parts is not None:
        for key in ("each", "place"):
            v = parts.get(key) if isinstance(parts, dict) else 0
            if (v is not None or key == "each") and (not isinstance(v, list) or not v
                                                     or any(not isinstance(s, str) or not s for s in v)):
                raise _bad(f"walk: parts: {key}", "must be a list of selectors")
        for key in ("part", "part_file"):
            if not isinstance(conf["wording"].get(key), str) or not conf["wording"][key].strip():
                raise _bad(f"wording: {key}", "is needed where the walk has parts")
    Tables(conf)
    return conf


class Rules:
    """A store's braille rules under one orthography."""

    def __init__(self, conf: dict, orth: Orthography):
        self.conf = conf
        self.t = t = Tables(conf)
        self.orth = orth
        self.brk = orth.break_marker
        for m in orth.segment_markers:
            if m != self.brk and m not in t.markers:
                raise _bad("lect: segment_markers", f"{m!r} has no cells")
        markers = sorted(set(orth.segment_markers) | set(t.markers))
        self.matcher = Matcher(Orthography(list(orth.graphemes), self.brk, markers,
                                           orth.fold_case, orth.fold_marks))
        self.markers = set(self.matcher.markers)
        self.word_markers = set("".join(orth.segment_markers) + self.brk)    # as the tagging finds words
        self.signs: dict[str, str] = {}
        for g in sorted(self.matcher.graphemes):
            if g in t.own:
                self.signs[g] = t.own[g]
            elif all(c in t.letters for c in g):
                self.signs[g] = "".join(t.letters[c] for c in g)
            else:
                raise _bad("lect: graphemes", f"{g!r} has no cells")
        reading: dict[str, tuple[str, str]] = {}
        entries = [("g", g, s) for g, s in self.signs.items()]
        entries += [("m", m, t.markers[m]) for m in sorted(self.markers)]
        if t.break_sign:
            entries.append(("b", self.brk, t.break_sign))
        if t.lect_capital and t.ind["capital"]:
            entries.append(("c", "", t.ind["capital"]))
        for kind, value, sign in entries:
            if sign in reading:
                raise _bad("lect", f"{value!r} and {reading[sign][1]!r} have the same cells")
            reading[sign] = (kind, value)
        self.reading = sorted(reading.items(), key=lambda kv: (-len(kv[0]), kv[0]))

    # -- lect words --

    def _pieces(self, word: str) -> list[tuple[str, str]] | None:
        """A folded form cut at its markers: ("p", stretch) and ("m", marker), in order."""
        out, cur = [], ""
        for ch in self.orth.fold(word):
            if ch in self.markers:
                out += [("p", cur), ("m", ch)]
                cur = ""
            else:
                cur += ch
        out.append(("p", cur))
        out = [(k, v) for k, v in out if v]
        if not any(k == "p" for k, _ in out) or any(k == "p" and self.matcher.key(v) is None for k, v in out):
            return None
        return out

    def spelling(self, word: str) -> str | None:
        """The form as it must come back: folded, its markers kept, the break marker only
        where its matching key has it. None when it isn't lect material."""
        pieces = self._pieces(word)
        if pieces is None:
            return None
        return "".join(self.matcher.key(v) if k == "p" else v for k, v in pieces)

    def cells(self, word: str) -> str | None:
        """A lect word's cells, or None when the word isn't lect material."""
        pieces = self._pieces(word)
        if pieces is None:
            return None
        t, folded, at, out = self.t, self.orth.fold(word), 0, []
        cap = t.ind["capital"] if t.lect_capital else ""
        for kind, value in pieces:
            if kind == "m":
                at = folded.index(value, at) + 1
                out.append(t.markers[value])
                continue
            key, pos = self.matcher.key(value), 0
            for g in self.matcher.split(value):
                if self.brk and key.startswith(self.brk, pos):
                    out.append(t.break_sign)
                    pos += len(self.brk)
                pos += len(g)
                at = folded.index(g, at)
                out.append((cap if _capital(word[at]) else "") + self.signs[g])
                at += len(g)
        return "".join(out)

    def back(self, cells: str) -> str | None:
        """Cells back to a spelling, or None when they hold a cell that is no sign of the
        lect. A capital comes back in lower case."""
        units, i = [], 0
        while i < len(cells):
            hit = next(((s, kv) for s, kv in self.reading if cells.startswith(s, i)), None)
            if hit is None:
                return None
            units.append(hit[1])
            i += len(hit[0])
        out, run = [], []

        def close() -> None:
            if run:
                out.append(self.matcher.key(("" if self.t.break_sign else self.brk).join(run)))
                run.clear()
        for kind, value in units:
            if kind == "m":
                close()
                out.append(value)
            elif kind != "c":
                run.append(value)
        close()
        return "".join(out)

    def round_trip(self, word: str) -> tuple[bool, str | None]:
        """(whether the word comes back from its cells spelled as its matching key, what
        came back)."""
        cells = self.cells(word)
        if cells is None:
            return False, None
        back = self.back(cells)
        ok = back is not None and back == self.spelling(word) \
            and self.matcher.key(back) == self.matcher.key(word)
        return ok, back

    # -- text that is not lect material --

    def note(self, text: str) -> str:
        """A transcriber's note in the store's words."""
        t = self.t
        return t.ind["note_open"] + BLANK.join(
            self.print_word(w, noted=True) for w in text.split()) + t.ind["note_close"]

    def print_word(self, s: str, state: dict | None = None, noted: bool = False) -> str:
        """One stretch of non-lect text in the print code. `state` carries whether a
        number is being written across the pieces of one word."""
        t = self.t
        st = state if state is not None else {"numeric": False}
        out: list[str] = []
        letters = [c for c in s if _letter(c)]
        if t.ind["capital_word"] and len(letters) >= 2 and all(_capital(c) for c in letters):
            out.append(t.ind["capital_word"])
            s = s.lower()
        chars = list(unicodedata.normalize("NFD", s))
        i = 0
        while i < len(chars):
            ch = chars[i]
            nxt = chars[i + 1] if i + 1 < len(chars) else ""
            i += 1
            if ch in t.digits:
                if not st["numeric"]:
                    out.append(t.ind["number"])
                    st["numeric"] = True
                out.append(t.digits[ch])
                continue
            if st["numeric"] and ch in t.number_marks and nxt in t.digits and ch in t.punct:
                out.append(t.punct[ch])
                continue
            if ch in t.sub_digits:
                out.append(t.sub + t.ind["number"] + t.digits.get(t.sub_digits[ch], ""))
                st["numeric"] = False
                continue
            was, st["numeric"] = st["numeric"], False
            low = ch.lower()
            if low in t.letters:
                mods, names = "", []
                while i < len(chars) and _FIRST_MARK <= chars[i] <= _LAST_MARK:
                    if chars[i] in t.modifiers:
                        mods += t.modifiers[chars[i]]
                    else:
                        names.append(chars[i])
                    i += 1
                if was and t.letters[low] in t.digit_signs:
                    out.append(t.ind["grade1"])
                out.append(mods + (t.ind["capital"] if ch != low else "") + t.letters[low])
                out += [self._symbol(n, noted) for n in names]
                continue
            if ch in t.punct:
                out.append(t.punct[ch])
                continue
            if ch in t.quotes:
                out.append(t.quotes[ch][0 if nxt and _said(nxt) else 1])
                continue
            alpha = next(((ind, m) for ind, m in t.alphabets if m.get(low) in t.letters), None)
            if alpha:
                out.append(alpha[0] + (t.ind["capital"] if ch != low else "") + t.letters[alpha[1][low]])
                continue
            run = next((r for r in t.runs if any(a <= ch <= b for a, b in r[0])), None)
            if run and ch not in t.named:
                while i < len(chars) and any(a <= chars[i] <= b for a, b in run[0]):
                    i += 1
                out.append("" if noted else self.note(run[1]))
                continue
            out.append(self._symbol(ch, noted))
        return "".join(out)

    def _symbol(self, ch: str, noted: bool) -> str:
        """A character the print code has no sign for: its name as a note, or nothing."""
        t = self.t
        if ch in t.named:
            return "" if noted else self.note(t.named[ch])
        if ch in t.drop or unicodedata.category(ch) in t.drop_categories or noted or not t.unknown:
            return ""
        return self.note(t.unknown.replace("{code}", f"{ord(ch):04X}"))

    # -- words, runs and indicators --

    def transcribe(self, segs: list[dict], report: dict | None = None) -> list[list[str]]:
        """Segments ({text}, {text, lect: true} for one lect word, {br: true}) as lines of
        braille words. `report` collects `failures` (lect words that fail the round trip)
        and counts `outside` (tagged words that aren't lect material)."""
        t = self.t
        lines: list[list[list[tuple[str, str | None]]]] = [[]]
        word: list[tuple[str, str | None]] = []

        def flush() -> None:
            if word:
                lines[-1].append(list(word))
                word.clear()
        for seg in segs:
            if seg.get("br"):
                flush()
                lines.append([])
                continue
            text = str(seg.get("text") or "")
            if seg.get("lect") and text:
                cells = self.cells(text)
                if cells is None:
                    if report is not None:
                        report["outside"] = report.get("outside", 0) + 1
                else:
                    if report is not None and not self.round_trip(text)[0]:
                        report.setdefault("failures", []).append(text)
                    word.append((text, cells))
                    continue
            for piece in _SPLIT.split(text):
                if piece and piece[0] in SPACE:
                    flush()
                elif piece:
                    word.append((piece, None))
        flush()
        out = []
        for ws in lines:
            lect = [any(c is not None for _, c in w) and not any(c is None and any(_said(x) for x in p) for p, c in w)
                    for w in ws]
            role = ["word"] * len(ws)
            i = 0
            while i < len(ws):
                j = i
                while j < len(ws) and lect[j]:
                    j += 1
                if j > i and t.passage_from and j - i >= t.passage_from and t.passage_open:
                    role[i:j] = ["inside"] * (j - i)
                    role[i], role[j - 1] = "open", "close"
                    if j - i == 1:
                        role[i] = "only"
                i = max(j, i + 1)
            done = []
            for w, r, is_lect in zip(ws, role, lect):
                st, s, seen = {"numeric": False}, "", 0
                count = sum(1 for _, c in w if c is not None)
                for piece, cells in w:
                    if cells is None:
                        s += self.print_word(piece, st)
                        continue
                    st["numeric"] = False
                    seen += 1
                    if r == "word" or not is_lect:
                        s += t.word
                    elif r in ("open", "only") and seen == 1:
                        s += t.passage_open
                    s += cells
                    if r in ("close", "only") and is_lect and seen == count:
                        s += t.passage_close
                if s:
                    done.append(s)
            out.append(done)
        return out

    # -- layout --

    def _wrap(self, words: list[str], first: int, rest: int, lines: list[str]) -> None:
        width, cur, empty = self.t.width, BLANK * first, True
        for w in words:
            while len(w) > width - len(cur) - (0 if empty else 1):
                if not empty:
                    lines.append(cur)
                    cur, empty = BLANK * rest, True
                    continue
                take = width - len(cur)
                lines.append(cur + w[:take])
                w, cur = w[take:], BLANK * rest
            if w:
                cur += ("" if empty else BLANK) + w
                empty = False
        if not empty:
            lines.append(cur)

    def cover_blocks(self) -> list[dict]:
        """The cover page's blocks, its braced words as lect words."""
        out = []
        for b in self.t.cover:
            text, segs, last = b.get("heading", b.get("text")), [], 0
            for m in _BRACED.finditer(text):
                segs.append({"text": text[last:m.start()]})
                for n, w in enumerate(m.group(1).split()):
                    segs += ([{"text": " "}] if n else []) + [{"text": w, "lect": True}]
                last = m.end()
            segs.append({"text": text[last:]})
            out.append({"kind": "heading", "level": int(b.get("level") or 1), "segs": segs}
                       if "heading" in b else {"kind": "para", "segs": segs})
        return out

    def layout(self, blocks: list[dict], report: dict | None = None) -> list[list[str]]:
        """Blocks ({kind: heading | para | item | pre | page, level, segs, text}) as pages
        of lines."""
        t, lines = self.t, []
        for b in blocks:
            kind = b.get("kind")
            if kind == "page":
                lines.append(PAGE)
                continue
            if kind == "pre":
                for line in str(b.get("text") or "").rstrip("\n").split("\n"):
                    ws = self.transcribe([{"text": line}], report)[0]
                    if ws:
                        self._wrap(ws, *t.indent["pre"], lines)
                    else:
                        lines.append("")
                continue
            rows = self.transcribe(b.get("segs") or [], report)
            if kind == "heading":
                text = BLANK.join(w for ws in rows for w in ws)
                if not text:
                    continue
                if lines and lines[-1] not in ("", PAGE):
                    lines.append("")
                if int(b.get("level") or 1) <= t.centre and len(text) <= t.width:
                    lines += [BLANK * ((t.width - len(text)) // 2) + text, ""]
                else:
                    self._wrap(text.split(BLANK), *t.indent["heading"], lines)
                continue
            first, rest = t.indent["item" if kind == "item" else "paragraph"]
            for n, ws in enumerate(rows):
                if ws:
                    self._wrap(ws, first if n == 0 or kind == "item" else rest, rest, lines)
        pages: list[list[str]] = [[]]
        for line in lines:
            if line == PAGE or len(pages[-1]) >= t.lines:
                pages.append([])
            if line != PAGE and (pages[-1] or line):
                pages[-1].append(line.rstrip(BLANK))
        return [p for p in pages if p]

    def document(self, blocks: list[dict], report: dict | None = None) -> list[list[str]]:
        """The cover page, then the blocks on a new page."""
        cover = self.cover_blocks()
        return self.layout(cover + [{"kind": "page"}] + blocks if cover else blocks, report)

    def encode(self, pages: list[list[str]]) -> str:
        """Pages as the text of a file in the store's encoding."""
        t = self.t
        if t.encoding == "brf":
            pages = [["".join(t.table[ord(c) - 0x2800] for c in line) for line in p] for p in pages]
        return (t.line_end + t.page_break).join(t.line_end.join(p) for p in pages) + t.line_end


# -- the site --

def browser_rules(conf: dict) -> dict:
    """What the script needs: everything but which pages get the control."""
    return {k: v for k, v in conf.items() if k != "pages"}


def site_words(out: Path) -> dict | None:
    """The site's word tables (the file the tagging step writes), or None."""
    p = Path(out) / WORDS_REL
    if not p.is_file():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        o = doc["orthography"]
        fold = o.get("fold") or {}
        orth = Orthography(sorted({str(g) for g in o["graphemes"]}, key=lambda s: (-len(s), s)),
                           str(o.get("break_marker") or ""), [str(m) for m in o.get("segment_markers") or []],
                           bool(fold.get("case", True)), bool(fold.get("marks", True)))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise RenderError(f"{WORDS_REL} isn't the word tables the kit writes") from None
    return {"orthography": orth, "placeholder": str(doc.get("placeholder") or "_")}


def apply(store: Path, out: Path, rep: shell.ShellReport) -> None:
    """Give each reading page of the site in `out` the download control's mount and the
    script, and publish the rules the script works from."""
    conf = load_config(store)
    if conf is None:
        return
    tables = site_words(out)
    if tables is not None:
        Rules(conf, tables["orthography"])
    for name in ASSET_FILES:
        shell._write(out / "assets" / name, (shell.ASSETS / name).read_text(encoding="utf-8"))
    shell._write(out / RULES_REL, json.dumps(browser_rules(conf), ensure_ascii=False, separators=(",", ":")) + "\n")
    pages = conf.get("pages") or {}
    collections = {c["page"]: c for c in pages.get("collections") or []}
    n = 0
    for rel in shell.reading_pages(out, {"header": {"skip": pages.get("skip")}}):
        up = "../" * rel.count("/")
        text = (out / rel).read_text(encoding="utf-8")
        c = collections.get(rel)
        more = f' data-links="{escape(c["links"])}" data-label="{escape(str(c.get("label") or ""))}"' if c else ""
        block = (f'<div class="lectkit-braille" data-rules="{up}{RULES_REL}" data-words="{up}{WORDS_REL}" '
                 f'data-finder="{up}assets/lk_words.js"{more}></div>'
                 f'<script src="{up}assets/lk_braille.js" defer></script>')
        new = shell._between(text, MARKS, block, "</body>", None)
        if new != text:
            shell._write(out / rel, new)
        n += MARKS[0] in new
        rep.counts["braille: collection pages"] += bool(c)
    rep.did.append(("braille", f"{n} page(s)"))
    rep.counts["braille: pages with the control"] += n


def check(store: Path) -> list[Finding]:
    """Every tagged lect form of the rendered site must survive braille and back. A
    finding names a page and a count, never a word."""
    conf = load_config(store)
    if conf is None:
        return []
    _, out = site.locate(store)
    if not out.is_dir():
        raise RenderError("nothing is rendered yet")
    pages = shell.pages(out)
    tables = site_words(out)
    if tables is None:
        return [Finding("WARN", WORDS_REL, f"isn't there, so no tagged form was checked in {len(pages)} page(s)")]
    rules = Rules(conf, tables["orthography"])
    findings, checked = [], 0
    for rel in pages:
        failed = outside = uneven = 0
        for data, text in words.tagged((out / rel).read_text(encoding="utf-8")):
            entries, found = data.split(" "), words.words_of(text, rules.word_markers)
            if len(found) != len(entries):
                uneven += 1
                continue
            for entry, word in zip(entries, found):
                if entry == tables["placeholder"]:
                    continue
                if rules.cells(word) is None:
                    outside += 1
                    continue
                checked += 1
                failed += not rules.round_trip(word)[0]
        if failed:
            findings.append(Finding("ERROR", rel, f"{failed} tagged form(s) don't survive braille and back"))
        if outside:
            findings.append(Finding("WARN", rel, f"{outside} tagged word(s) aren't in the orthography"))
        if uneven:
            findings.append(Finding("WARN", rel, f"{uneven} tagged element(s) whose entries don't match their words"))
    if pages and not checked:
        findings.append(Finding("WARN", CONF_REL, f"no tagged form was checked in {len(pages)} page(s)"))
    return findings
