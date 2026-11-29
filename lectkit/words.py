"""Marking the words of the lect on a rendered page (features/word_tagging.feature).

A consumer (knowledge/spec_build.md, "Marking the words of the lect"). Every page the
render writes goes through `Tagger.page`, so a form is marked the same way wherever it is
printed. The store's render/words.yaml says what is marked:

    language         {default: the language tag of a lect word, lects: {lect id: its tag}}
    syllable_marker  the mark between syllables: a segment marker of the orthography
    holders          the elements whose whole text is forms: "tag", "tag.class" or
                     "tag.class>tag" (a child of). Without it, the kit's own form markup
                     (`HOLDERS`): code, the form spans of the kit's pages, the cells of
                     tr.c-text
    skip             further tags nothing inside which is marked
    prose            {minimum_syllables, short_headwords}: mark, in running text, the words
                     the model knows (a headword, a variant, a form a cell builds). A word
                     of fewer syllables is marked only when short_headwords is true and
                     it is a headword. Without this section running text is left alone
    not_words        {model: {format, section}, list}: spellings never marked
    pages            {skip: [path patterns of pages left as they are]}

A marked element carries `lang` and `data-syl`: an entry for each word of its text, in
order, the placeholder for a word that is not of the lect, else the word's syllables with
the marker between them. The marker stands in for the orthography's break marker, so an
entry's matching key is the word's. Syllables are the model's (lectkit/syllables.py); a
word it cannot divide, or divides into a syllable with no vowel, is not marked.
"""
from __future__ import annotations

import fnmatch
import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
from collections import Counter
from html import escape, unescape
from pathlib import Path

from lectkit import db, guide_words, renamed, site, yamlio
from lectkit.site import RenderError
from lectkit.site_checks import Finding
from lectkit.syllables import Syllabifier

CONF_REL = "render/words.yaml"
KEYS = {"language", "syllable_marker", "holders", "skip", "prose", "not_words", "pages"}
HOLDERS = ("code", "span.w", "span.seg", "span.hw", "span.lkm-form", "tr.c-text>td")
SKIP = {"script", "style", "pre", "svg", "nav", "button", "textarea", "select", "option",
        "title", "head"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
        "source", "track", "wbr"}
PLACEHOLDER = "_"
ASSETS = Path(__file__).resolve().parent / "assets"
SCRIPT, DATA = "assets/lk_words.js", "assets/words.json"
_TOKEN = re.compile(r"<!--.*?-->|<(script|style)\b.*?</\1\s*>|<[^>]+>", re.S | re.I)
_OPEN = re.compile(r"<([A-Za-z][\w-]*)((?:\s[^>]*)?)>$", re.S)
_ENTITY = re.compile(r"&#?\w+;")
_SYL = re.compile(r'\sdata-syl="[^"]*"')
_TAGGED = re.compile(r'<([a-z][\w-]*)\b[^>]*\sdata-syl="([^"]*)"[^>]*>([^<]*)</\1>')
_RUNNER = ("const fs=require('fs');const a=process.argv.slice(-2);const W=require(a[0]);"
           "const d=JSON.parse(fs.readFileSync(a[1],'utf8'));const k=W.create(d.conf);"
           "process.stdout.write(JSON.stringify({words:d.texts.map(t=>k.words(t).map("
           "w=>[w.text,k.key(w.text)])),entries:d.entries.map(e=>k.strip(e))}));")


def load_config(store: Path) -> dict | None:
    """The store's word-tagging file, checked, or None when it has none."""
    p = Path(store) / CONF_REL
    if not p.is_file():
        return None

    def bad(text: str) -> RenderError:
        return RenderError(f"{CONF_REL}: {text}")
    try:
        conf = yamlio.load_file(p)
    except yamlio.YamlError:
        raise bad("not valid YAML") from None
    if not isinstance(conf, dict):
        raise bad("expected a mapping")
    renamed.check(conf, "word-tagging", CONF_REL, RenderError)
    for key in conf:
        if key not in KEYS:
            raise bad(f"names something the kit doesn't have ({key})")
    lang = conf.get("language")
    if not isinstance(lang, dict) or not isinstance(lang.get("default"), str) or not lang["default"]:
        raise bad("language needs a default tag")
    return conf


def lang_of(conf: dict | None, lect: object) -> str:
    """The language tag of a lect under the store's file; empty where there is none."""
    if not conf or not lect:
        return ""
    return str((conf["language"].get("lects") or {}).get(str(lect)) or "")


def spans(text: str, markers: set[str]) -> list[tuple[int, int]]:
    """Where the words of a text are: runs of letters, with the orthography's markers
    allowed between letters. The browser finds them by the same rule."""
    out, i, n = [], 0, len(text)
    while i < n:
        if unicodedata.category(text[i])[0] != "L":
            i += 1
            continue
        j = last = i + 1
        while j < n and (unicodedata.category(text[j])[0] == "L" or text[j] in markers):
            j += 1
            if text[j - 1] not in markers:
                last = j
        out.append((i, last))
        i = last
    return out


def words_of(text: str, markers: set[str]) -> list[str]:
    return [text[a:b] for a, b in spans(text, markers)]


def _syllabifier(con, brk: str) -> Syllabifier | None:
    data: dict = {"digraphs": [], "vowels": [], "division": {}}
    rows = con.execute(
        "SELECT section, key, data FROM model_record WHERE format = 'syllabifier' "
        "AND section IN ('digraphs', 'vowels', 'division') ORDER BY id").fetchall()
    for section, key, value in rows:
        if section == "division":
            data[section][key] = json.loads(value)
        else:
            data[section].append(json.loads(value))
    return Syllabifier(data, brk) if rows else None


def _holder(spec: str) -> tuple[str, str, str, str]:
    parent, _, own = str(spec).rpartition(">")
    ptag, _, pcls = parent.strip().partition(".")
    tag, _, cls = own.strip().partition(".")
    return ptag.lower(), pcls, tag.lower(), cls


def _attr(attrs: str, name: str) -> str | None:
    m = re.search(rf'\s{name}="([^"]*)"', attrs)
    return unescape(m.group(1)) if m else None


class Tagger:
    """Marks pages under one store's file, and counts what it marked."""

    def __init__(self, con, conf: dict):
        self.conf = conf
        self.matcher = guide_words.matcher(con)
        orth = self.matcher.orth
        self.brk = orth.break_marker
        self.marker = str(conf.get("syllable_marker") or "")
        if self.marker == self.brk or self.marker not in orth.segment_markers:
            raise RenderError(f"{CONF_REL}: syllable_marker must be a segment marker of the "
                              f"orthography, and not its break marker")
        self.markers = set("".join(orth.segment_markers) + self.brk)
        self.default = conf["language"]["default"]
        self.langs = {str(k): str(v) for k, v in (conf["language"].get("lects") or {}).items()}
        self.syl = _syllabifier(con, self.brk)
        self.holders = [_holder(h) for h in conf.get("holders") or HOLDERS]
        self.skip = SKIP | {str(t).lower() for t in conf.get("skip") or []}
        self.skip_pages = (conf.get("pages") or {}).get("skip")
        self.not_words = self._not_words(con, conf.get("not_words") or {})
        self.prose = conf.get("prose") if isinstance(conf.get("prose"), dict) else None
        self.heads: set = set()
        self.known: set = set()
        if self.prose is not None:
            have = guide_words.tables(con)
            for column, table, to in (("headword", "lexeme", self.heads), ("form", "lexeme_variant", self.heads),
                                      ("surface", "form", self.known), ("surface", "form_alternant", self.known)):
                if table in have:
                    to.update(self.matcher.key(w) for (w,) in con.execute(
                        f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL"))
            self.known |= self.heads
        self.counts: Counter = Counter()
        self.forms: set[str] = set()
        self._entries: dict[str, str | bool | None] = {}

    @classmethod
    def open(cls, con, store: Path) -> "Tagger | None":
        conf = load_config(store)
        return cls(con, conf) if conf is not None else None

    def _not_words(self, con, rule: dict) -> set:
        out = [str(w) for w in rule.get("list") or []]
        where = rule.get("model")
        if isinstance(where, dict):
            out += [str(json.loads(d)) for (d,) in con.execute(
                "SELECT data FROM model_record WHERE format = ? AND section = ?",
                (str(where.get("format")), str(where.get("section"))))]
        return {self.matcher.orth.fold(w) for w in out}

    def entry(self, word: str) -> str | bool | None:
        """A word's syllables with the marker between them. None: the word is not lect
        material. False: it is, and the model gives it no syllables."""
        if word not in self._entries:
            key, out = self.matcher.key(word), None
            if key and key not in self.not_words and self.matcher.orth.fold(word) not in self.not_words:
                parts = self.syl.syllables(key) if self.syl else []
                joined = self.marker.join(
                    p[len(self.brk):] if n and self.brk and p.startswith(self.brk) else p
                    for n, p in enumerate(parts))
                out = joined if parts and self.matcher.key(joined) == key else False
                if parts and not all(any(u.vowel for u in self.syl.units(p)) for p in parts):
                    out = None          # a syllable with no vowel: letters, not a word
            self._entries[word] = out
        return self._entries[word]

    def entries(self, text: str) -> str | None:
        """The data-syl of a text, or None when it holds no word of the lect."""
        out, n = [], 0
        for word in words_of(text, self.markers):
            e = self.entry(word)
            if e is False:
                self.counts["forms with no syllables"] += 1
            if e:
                n += 1
                self.forms.add(self.matcher.key(word))
            out.append(e or PLACEHOLDER)
        self.counts["words tagged"] += n
        return " ".join(out) if n else None

    def _wrap(self, text: str, lang: str, strict: bool) -> str:
        """A text node with its lect words in spans. `strict`: only words the model knows."""
        masked = _ENTITY.sub(lambda m: " " * len(m.group(0)), text)
        out, at = [], 0
        for a, b in spans(masked, self.markers):
            word = text[a:b]
            e = self.entry(word)
            if e is False:
                self.counts["forms with no syllables"] += 1
            if not e:
                continue
            key = self.matcher.key(word)
            if strict:
                short = e.count(self.marker) + 1 < int(self.prose.get("minimum_syllables") or 1)
                if key not in self.known or (short and not (
                        self.prose.get("short_headwords") and key in self.heads)):
                    continue
            self.forms.add(key)
            self.counts["words tagged"] += 1
            self.counts["spans added"] += 1
            out.append(f'{text[at:a]}<span lang="{escape(lang)}" data-syl="{escape(e)}">{word}</span>')
            at = b
        return "".join(out) + text[at:]

    def _is_holder(self, tag: str, classes: set, stack: list) -> bool:
        for ptag, pcls, htag, hcls in self.holders:
            if htag != tag or (hcls and hcls not in classes):
                continue
            if not ptag or (stack and stack[-1][0] == ptag and (not pcls or pcls in stack[-1][4])):
                return True
        return False

    def page(self, rel: str, html: str) -> str:
        """A page's HTML with its lect words marked."""
        if any(fnmatch.fnmatchcase(rel, str(p)) for p in self.skip_pages or []):
            return html
        toks: list[list] = []
        at = 0
        for m in _TOKEN.finditer(html):
            if m.start() > at:
                toks.append([False, html[at:m.start()]])
            toks.append([True, m.group(0)])
            at = m.end()
        toks.append([False, html[at:]])
        stack: list[tuple] = []      # (tag, skips, mixed, the language tag outside it, classes)
        skip = mixed = 0
        lang = self.default
        for i, (is_tag, s) in enumerate(toks):
            if not is_tag:
                if not skip and s.strip() and (mixed or self.prose is not None):
                    toks[i][1] = self._wrap(s, lang, not mixed)
                continue
            if s.startswith("</"):
                tag = s[2:-1].strip().lower()
                if any(e[0] == tag for e in stack):
                    while True:
                        t, was_skip, was_mixed, lang, _ = stack.pop()
                        skip -= was_skip
                        mixed -= was_mixed
                        if t == tag:
                            break
                continue
            m = _OPEN.match(s)
            if not m or m.group(1).lower() in VOID or s.endswith("/>"):
                continue
            tag, attrs = m.group(1).lower(), m.group(2)
            classes = set((_attr(attrs, "class") or "").split())
            outside = lang
            own = _attr(attrs, "lang")
            if _attr(attrs, "data-lect") in self.langs:
                lang = self.langs[_attr(attrs, "data-lect")]
            elif own and (own == self.default or own in self.langs.values()):
                lang = own
            has = bool(_SYL.search(attrs))
            holder = not skip and self._is_holder(tag, classes, stack)
            is_skip, is_mixed = tag in self.skip or (has and not holder), False
            if holder and not is_skip:
                nxt = toks[i + 1]
                if nxt[0]:
                    is_mixed = not nxt[1].lower().startswith(f"</{tag}")
                elif len(toks) > i + 2 and toks[i + 2][1].lower().startswith(f"</{tag}"):
                    is_skip = True
                    attrs = _SYL.sub("", attrs)
                    held = [bool(self.entry(w)) for w in words_of(unescape(nxt[1]), self.markers)]
                    if any(held) and not all(held):
                        # Words of the lect beside words that aren't: each lect word is
                        # marked alone, so the others don't sit under the lect's language tag.
                        data = None
                        nxt[1] = self._wrap(nxt[1], lang, False)
                    else:
                        data = self.entries(unescape(nxt[1]))
                    if data:
                        self.counts["elements tagged"] += 1
                        attrs += ("" if own else f' lang="{escape(lang)}"') + f' data-syl="{escape(data)}"'
                    toks[i][1] = f"<{m.group(1)}{attrs}>"
                else:
                    is_mixed = True
            stack.append((tag, is_skip, is_mixed, outside, classes))
            skip += is_skip
            mixed += is_mixed
        return "".join(s for _, s in toks)

    def files(self) -> dict[str, str]:
        """What the browser needs to read the marks: the orthography and the script."""
        o = self.matcher.orth
        data = {"orthography": {"graphemes": list(o.graphemes), "break_marker": o.break_marker,
                                "segment_markers": list(o.segment_markers),
                                "fold": {"case": bool(o.fold_case), "marks": bool(o.fold_marks)}},
                "syllable_marker": self.marker, "placeholder": PLACEHOLDER,
                "langs": sorted({self.default, *self.langs.values()})}
        return {DATA: json.dumps(data, ensure_ascii=False) + "\n",
                SCRIPT: (ASSETS / "lk_words.js").read_text(encoding="utf-8")}


def tagged(text: str) -> list[tuple[str, str]]:
    """(data-syl, text) of each marked element of a page."""
    return [(unescape(m.group(2)), unescape(m.group(3))) for m in _TAGGED.finditer(text)]


def check(store: Path, node: str = "node") -> list[Finding]:
    """Hold a rendered site's marks to the model: an entry for each word, each entry the
    model's own syllables and spelling the word it sits on, and the browser's script keying
    every marked form as the kit does. A finding never quotes a word."""
    conf = load_config(store)
    if conf is None:
        return []
    _, out = site.locate(store)
    con = db.connect_ro(store)
    try:
        t = Tagger(con, conf)
    finally:
        con.close()
    findings: list[Finding] = []
    texts: dict[str, None] = {}
    listed: dict[str, None] = {}
    for f in sorted(out.rglob("*.html")):
        rel = f.relative_to(out).as_posix()
        bad: Counter = Counter()
        for data, text in tagged(f.read_text(encoding="utf-8")):
            words, entries = words_of(text, t.markers), data.split(" ")
            if len(words) != len(entries):
                bad["element(s) whose entries don't number their words"] += 1
                continue
            texts[text] = None
            for word, e in zip(words, entries):
                if e == PLACEHOLDER:
                    continue
                listed[e] = None
                if t.matcher.key(e) != t.matcher.key(word):
                    bad["word(s) whose syllables spell another word"] += 1
                elif e != t.entry(word):
                    bad["word(s) with syllables the model didn't give"] += 1
        findings += [Finding("ERROR", rel, f"has {n} {what}") for what, n in sorted(bad.items())]
    script = out / SCRIPT
    if not texts or not script.is_file():
        return findings
    if shutil.which(node) is None:
        return findings + [Finding("WARN", SCRIPT, "wasn't run against the kit's keys: no Node here")]
    want = {"words": [[[w, t.matcher.key(w)] for w in words_of(x, t.markers)] for x in texts],
            "entries": [t.matcher.key(e) for e in listed]}
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / "forms.json"
        job.write_text(json.dumps({"conf": json.loads((out / DATA).read_text(encoding="utf-8")),
                                   "texts": list(texts), "entries": list(listed)}), encoding="utf-8")
        run = subprocess.run([node, "-e", _RUNNER, str(script.resolve()), str(job)],
                             capture_output=True, text=True, encoding="utf-8")
    got = json.loads(run.stdout) if run.returncode == 0 else {"words": [], "entries": []}
    differ = sum(1 for k in want for a, b in zip(want[k], got[k] + [None] * len(want[k])) if a != b)
    if differ:
        findings.append(Finding("ERROR", SCRIPT, f"reads {differ} marked form(s) differently from the kit"))
    return findings
