"""Readers for corpus documents, by kind of document and never by source.

Carries out knowledge/spec_workflow.md, "1. Corpus". A store's corpus map
(.lectkit/corpus.yaml) says which reader each file gets and gives every notation detail a
reader needs. Its speakers file (corpus/speakers.yaml) says who is a recorded speaker.
Nothing here names a source, a speaker, a marker or a word.

Three readers:

- `record`: one glossed utterance per file. Frontmatter, a `# ` headline, a labelled
  translation line and an analysis section whose word entries end in bracketed ids.
- `transcript`: bullet lines, each with an anchor in backticks or under one that stands
  alone on its line, optionally opening with `**Name:**`. Where the rule's `anchor_parts`
  doesn't read the code as a recording and a time, a caret anchor at the line's end is the
  unit's anchor and no part of its text.
- `units`: a written document. A unit is a line that ends in a caret anchor, a row of a
  table that has the rule's modern column, or a line the rule's pattern reads a modern
  reading from. Its words become tokens only from a modern-spelling reading.

`none` registers a document that holds no recorded speech, with the rule's reason.

The corpus map (format `corpus-map`):

    lect_labels   {label: lect}. What a document's own language field may say, and the
                  lect it names. A label not listed names no lect.
    layers        how the store writes its project layer (lectkit/corpus_layers.py):
        block         the text that opens an analysis block
        block_fields  {field: text | gloss | morphemes | lect}
        section       [start, end]: the lines that open and close the project section
        tables        {layer name: reading | lexeme | role | unread}. `unread` is a
                      table the project keeps and the kit reads nothing from
        columns       {column header: unit | written | reading | lexeme | slot | role |
                      author | confidence}
        marks         {reading: unresolved | other-lect}: readings that mark a word and
                      give no spelling
        unsettled     confidence values whose records aren't applied
        no_lect       lect values that mean the project gives the unit no lect
    gaps          {mark: pattern}. How a document marks a stretch written with a redaction
                  or a substitute: a pattern with the groups `id` and `shown`. A reader
                  reads what the mark shows, unless a higher tier's layer fills the gap
                  (lectkit/corpus_fills.py)
    notations     records with an `id` and any of:
        clause_separator     text that ends a clause; each clause is read on its own
        translation_markers  texts that, after whitespace, open the working language for
                             the rest of the clause
        inline_speakers      speaker ids written inside a line as codes: an interviewer's
                             ends the lect, a recorded speaker's takes it up again
        notes                patterns for a transcriber's own notes
        other_lect_tags      patterns for a tag naming another lect; the word before it goes too
        unclear              patterns for marks inside a word that aren't letters
        doubt                the mark a transcriber puts beside a reading they couldn't settle
        doubt_run            true: every word of an unbroken run that holds the mark is doubted
        alternatives         the mark between several hearings of one word
        word_joiners         characters a word may hold between letters (default: the
                             orthography's segment markers and break marker)
        word_marks           {name: [characters]}: a character written straight after a word
                             names a mark its token carries, and changes nothing else
        working_language     words of the working language; `list:<name>` takes a shared list.
                             A clause made only of these yields nothing
        working_share        an unattributed line is left out when more than this share of
                             its opening clause's words use letters outside the orthography
        minimum_length       the shortest matching key that is a word
        exclude_words        keys that are never lect material
        not_words            patterns; a key one matches in full is no word
      Patterns are regular expressions and ignore case.
    documents     records with an `id`, `files` (path patterns from the store's root; the
                  first rule that matches a file claims it), a `reader`, and for it:
        none        reason
        record      notation, anchor (a format filled from frontmatter), speaker_field,
                    translation_label, analysis_heading, lect
        transcript  notation, lect_fields (frontmatter fields that may state the lect),
                    lect (the default), speakers_field (the frontmatter list of who speaks),
                    identified_field (the frontmatter list that says who a name written
                    on the lines is: records with `label`, the name as the lines write
                    it, `speaker`, who that is, and optionally `from` and `until`, the
                    times in seconds the identification holds between; it needs the
                    rule's anchor_parts to read a line's time)
        units       notation, lect_fields, lect, speaker_field,
                    section_lects_field, section_speakers_field (frontmatter maps from a
                    key a heading holds to a lect label or a speaker's name),
                    unit_start (a pattern for a line that opens a unit; its first group
                    names the unit) and parts {text | modern | translation: label pattern}
                    for the bold-labelled paragraphs under such a line,
                    columns {text | modern | translation | confidence: header pattern},
                    modern_line (a pattern whose first group is a modern reading),
                    number (a format with {n} for units that have no anchor of their own),
                    spelling (`modern` when the units themselves are in modern spelling)
      Any rule may carry:
        unread_if     {field: value pattern}: a document whose frontmatter matches isn't read
        attests       false for an analyst's work: its units can be cited and attest nothing
        id_field      the frontmatter field that identifies the document
        anchor_parts  a pattern with groups `source` and `time` that splits an anchor
        source_field, locator_field   frontmatter fields naming where a unit was recorded

The speakers file (format `speakers`): records with `id`, `name`, `role` (`speaker` for
someone whose speech the corpus records), and optionally `names` (other ways documents
write the name), `lect`, and `lect_unsettled` (their lines attest no lect).
"""
from __future__ import annotations

import fnmatch
import json
import re
from collections import Counter
from dataclasses import dataclass, field

from lectkit import corpus_fills, shared_lists, yamlio
from lectkit.corpus_layers import TABLE_KINDS, DocLayer, Layers, Record, loose, unit_key
from lectkit.matching import Matcher

MAP_REL = ".lectkit/corpus.yaml"
SPEAKERS_REL = "corpus/speakers.yaml"
READERS = ("record", "transcript", "units", "none")
RECORDED = "speaker"            # the role of someone whose speech the corpus records
UNCLAIMED = "no rule in the corpus map claims it"

_L = r"[^\W\d_]"                # one letter, in any script
_FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
_ANCHORED = re.compile(r"^-\s+`(?P<anchor>[^`]+)`\s*(?P<rest>.*)$")
_ALONE = re.compile(r"^(?:-\s*[\d.]+)?\s*$")       # nothing, or the end time of a range
_BULLET = re.compile(r"^-\s+(?P<rest>.*)$")
_NAMED = re.compile(r"^\*\*(?P<names>[^:*]+):\*\*\s*(?P<text>.*)$")
_HEADLINE = re.compile(r"^#\s+(.+)$", re.M)
_HEADING = re.compile(r"^#+\s+(.*?)\s*$")
_WORD_HEAD = re.compile(r"^\s*-\s+\*\*(.+?)\*\*")
_BRACKET_ID = re.compile(r"\[([^\]\s]+)\]\s*$")
_GLOSSED = re.compile(r"(?P<form>[^.\[\]*]+?)\s+\.\s+(?P<gloss>.+?)\s+\[[^\]\s]+\]\s*$")
_UNIT = re.compile(r"^(?P<text>.*\S)\s+\^(?P<anchor>[a-z0-9]{4,})\s*$")
_RULE_ROW = re.compile(r":?-{2,}:?")
_LABEL = re.compile(r"^\*\*([^*]+?):?\*\*:?$")      # a line that is only a bold label
_RUN_END = re.compile(r"\S*$")
_RUN_START = re.compile(r"\S*")
_EDGES = re.compile(r"^[\W\d_]+|[\W\d_]+$")
_WORDS = re.compile(rf"{_L}+")
_WORKING_WORDS = re.compile(rf"(?:{_L}|')+")


class CorpusError(ValueError):
    pass


@dataclass(frozen=True)
class Speaker:
    id: str
    name: str
    role: str
    lect: str | None
    unsettled: bool


@dataclass
class Token:
    ord: int
    written: str
    key: str
    alternates: str | None = None
    lexeme: str | None = None
    lexeme_source: str | None = None    # "analysis": the document's gloss; "layer": a record
    lexeme_form: str | None = None      # the headword and gloss the document's analysis
    lexeme_gloss: str | None = None     # gives beside its id
    reading: str | None = None          # the project's reading of this word, where it has one
    status: str | None = None           # unresolved | other-lect: not evidence of a word
    mark: str | None = None             # the notation's marks written straight after the word


@dataclass
class Utterance:
    anchor: str | None
    text: str
    speaker_id: str | None = None
    speaker: str | None = None
    lect: str | None = None
    translation: str | None = None
    tokens: list[Token] = field(default_factory=list)
    section: str | None = None
    modern_text: str | None = None      # a modern-spelling reading the document itself carries
    project: dict = field(default_factory=dict)   # the project's reading (corpus_layers)
    cite_text: str | None = None        # the unit as a guide would quote it, in modern spelling
    historical: bool = False            # `text` is in a recorder's spelling
    tier: str | None = None             # the tier whose layer wrote it, where that isn't the document's
    heading: int = 0                    # which heading line of its reading it sits under, from 1


@dataclass
class Read:
    """What a reader made of one document."""
    utterances: list[Utterance] = field(default_factory=list)
    lect: str | None = None
    reason: str | None = None
    roles: list[tuple[int | None, Record]] = field(default_factory=list)


def _blank(m: re.Match) -> str:
    return " " * len(m.group(0))


def _pattern(text: object, where: str) -> re.Pattern:
    try:
        return re.compile(str(text), re.I)
    except re.error:
        raise CorpusError(f"{MAP_REL}: {where}: not a valid pattern") from None


def _rows(doc: object, key: str, rel: str) -> list[dict]:
    rows = doc.get(key, []) if isinstance(doc, dict) else None
    if not isinstance(rows, list) or any(not isinstance(r, dict) or not isinstance(r.get("id"), str)
                                         for r in rows):
        raise CorpusError(f"{rel}: {key} must be a list of records with an id each")
    return rows


# ─── Speakers ─────────────────────────────────────────────────────────────────

@dataclass
class Speakers:
    by_id: dict[str, Speaker] = field(default_factory=dict)
    by_name: dict[str, Speaker] = field(default_factory=dict)

    @classmethod
    def from_doc(cls, doc: object) -> "Speakers":
        out = cls()
        for r in _rows(doc if doc is not None else {}, "speakers", SPEAKERS_REL):
            if not isinstance(r.get("name"), str) or not isinstance(r.get("role"), str):
                raise CorpusError(f"{SPEAKERS_REL}: {r['id']}: a speaker needs a name and a role")
            sp = Speaker(r["id"], r["name"], r["role"], r.get("lect"),
                         bool(r.get("lect_unsettled")))
            out.by_id[sp.id] = sp
            for n in [sp.name, *(r.get("names") or [])]:
                out.by_name[str(n)] = sp
        return out

    def named(self, names: str, where: str) -> list[Speaker]:
        """The speakers a `/`-joined attribution names. A name the file doesn't hold is an
        error: a line can't be read as speech, or left out, on a guess."""
        out = []
        for n in (p.strip() for p in names.split("/")):
            if n not in self.by_name:
                raise CorpusError(f"{where}: names a speaker {SPEAKERS_REL} doesn't hold")
            out.append(self.by_name[n])
        return out


# ─── Notation ─────────────────────────────────────────────────────────────────

@dataclass
class Notation:
    """How a transcriber wrote: what on a line is speech in the lect and what isn't."""
    matcher: Matcher
    clause_separator: str = ""
    marker_rx: re.Pattern | None = None       # opens the working language within a clause
    resume_rx: re.Pattern | None = None       # a recorded speaker's code: the lect again
    notes: list[re.Pattern] = field(default_factory=list)
    tags: list[re.Pattern] = field(default_factory=list)
    unclear: list[re.Pattern] = field(default_factory=list)
    not_words: list[re.Pattern] = field(default_factory=list)
    doubt: str = ""
    doubt_run: bool = False
    alternatives: str = ""
    working: frozenset = frozenset()
    working_share: float | None = None
    minimum_length: int = 1
    exclude: frozenset = frozenset()
    joiners: str = ""
    stem_marker: str = ""
    marks: dict = field(default_factory=dict)     # character -> the mark it writes after a word
    word_rx: re.Pattern = re.compile(rf"{_L}+")

    @classmethod
    def from_doc(cls, r: dict, matcher: Matcher, speakers: Speakers) -> "Notation":
        where = f"notation {r.get('id', '(default)')}"
        n = cls(matcher)
        n.clause_separator = str(r.get("clause_separator") or "")
        codes = [str(c) for c in r.get("inline_speakers") or []]
        for c in codes:
            if c not in speakers.by_id:
                raise CorpusError(f"{MAP_REL}: {where}: inline speaker {c!r} isn't in "
                                  f"{SPEAKERS_REL}")
        stops = [re.escape(str(m)) for m in r.get("translation_markers") or []]
        stops += [rf"\b{re.escape(c)}\b" for c in codes]
        if stops:
            n.marker_rx = re.compile(r"\s(?:" + "|".join(stops) + ")", re.I)
        recorded = [re.escape(c) for c in codes if speakers.by_id[c].role == RECORDED]
        if recorded:
            n.resume_rx = re.compile(r"\s(?:" + "|".join(recorded) + r")\b", re.I)
        sep = re.escape(n.clause_separator)
        n.notes = [_pattern(p, where) for p in r.get("notes") or []]
        # A tag labels the word before it, so that word goes with the tag.
        n.tags = [_pattern(rf"(?:[^\s{sep}]*{_L}[^\s{sep}]*[\s,]*)?(?:{p})", where)
                  for p in r.get("other_lect_tags") or []]
        n.unclear = [_pattern(p, where) for p in r.get("unclear") or []]
        n.not_words = [_pattern(p, where) for p in r.get("not_words") or []]
        n.doubt = str(r.get("doubt") or "")
        n.doubt_run = bool(r.get("doubt_run"))
        n.alternatives = str(r.get("alternatives") or "")
        n.working = frozenset(w.lower() for w in shared_lists.expand(
            [str(w) for w in r.get("working_language") or []]))
        n.working_share = r.get("working_share")
        n.minimum_length = int(r.get("minimum_length") or 1)
        n.exclude = frozenset(str(w).lower() for w in r.get("exclude_words") or [])
        orth = matcher.orth
        joiners = [str(j) for j in r.get("word_joiners")
                   or [*matcher.markers, orth.break_marker] if j]
        n.joiners = "".join(joiners)
        n.marks = {str(c): str(name) for name, chars in (r.get("word_marks") or {}).items()
                   for c in chars}
        n.stem_marker = next((j for j in joiners if j in matcher.markers), "")
        inner = "|".join([_L, *(re.escape(j) for j in joiners)])
        n.word_rx = re.compile(rf"{_L}(?:(?:{inner})*{_L})?")
        return n

    # ── what on a line is the lect ──

    def is_working(self, text: str) -> bool:
        """True when every word of `text` is a working-language word."""
        words = _WORKING_WORDS.findall(text)
        return bool(words) and all(w.lower() in self.working for w in words)

    def _stop(self, base: str, a: int, b: int) -> int:
        m = self.marker_rx.search(base[a:b]) if self.marker_rx else None
        return a + m.start() if m else b

    def _base(self, text: str) -> str:
        """`text` with notes, and tagged words of another lect, blanked."""
        for rx in self.notes + self.tags:
            text = rx.sub(_blank, text)
        return text

    def said(self, text: str) -> bool:
        """False for a line that is empty once the transcriber's notes are taken out."""
        for rx in self.notes:
            text = rx.sub(_blank, text)
        return bool(text.strip())

    def clean(self, text: str) -> str:
        """`text` with everything that isn't the lect blanked to spaces, so offsets hold."""
        base = self._base(text)
        out, start = base, 0
        sep = self.clause_separator
        ends = [m.start() for m in re.finditer(re.escape(sep), base)] if sep else []
        for end in ends + [len(base)]:
            stop = self._stop(base, start, end)
            keep, pos = [], stop
            while self.resume_rx and pos < end:
                m = self.resume_rx.search(base, pos, end)
                if not m:
                    break
                seg_stop = self._stop(base, m.end(), end)
                if not self.is_working(out[m.end():seg_stop]):
                    keep.append((m.end(), seg_stop))
                pos = max(seg_stop, m.end() + 1)
            prev = stop
            for seg, seg_stop in keep + [(end, end)]:
                out = out[:prev] + " " * (seg - prev) + out[seg:]
                prev = seg_stop
            if self.is_working(out[start:stop]):
                out = out[:start] + " " * (stop - start) + out[stop:]
            start = end + len(sep)
        for rx in self.unclear:
            out = rx.sub(_blank, out)
        return out

    def mostly_working(self, text: str) -> bool:
        """True when the opening clause of a line, up to its first marker, holds more words
        with letters outside the orthography than the notation's share allows."""
        if self.working_share is None:
            return False
        base = self._base(text)
        sep = self.clause_separator
        head = base[:self._stop(base, 0, base.find(sep) if sep and sep in base else len(base))]
        for rx in self.unclear:
            head = rx.sub(_blank, head)
        words = _WORDS.findall(head)
        fold, letters = self.matcher.orth.fold, self.matcher.letters
        outside = sum(1 for w in words if any(c not in letters for c in fold(w)))
        return bool(words) and outside / len(words) > self.working_share

    # ── words ──

    def accept(self, word: str) -> str | None:
        """The matching key of a word that is lect material, else None."""
        key = self.matcher.key(word)
        if key is None or len(key) < self.minimum_length or key in self.exclude:
            return None
        bare = key.replace(self.matcher.orth.break_marker, "")
        return None if any(rx.fullmatch(bare) for rx in self.not_words) else key

    def _doubted(self, text: str, start: int, end: int) -> bool:
        """True when the word is one arm of a reading the transcriber couldn't settle: the
        marker stands before it, between it and another reading, or doubled after it."""
        d = self.doubt
        if not d:
            return False
        if self.doubt_run:
            run = _RUN_END.search(text[:start]).group(0) + _RUN_START.match(text[end:]).group(0)
            return d in run
        if text[:start].endswith(d):
            return True
        if not text.startswith(d, end):
            return False
        rest = text[end:]
        after = rest.lstrip(d)
        return len(rest) - len(after) >= 2 * len(d) or after[:1].isalpha()

    def _arms(self, span: str) -> list[str]:
        """The readings a run of alternatives records. A later reading with no stem marker
        of its own is a bare ending and takes the first reading's stem."""
        parts = [p for p in re.split(re.escape(self.alternatives) + "+", _EDGES.sub("", span))
                 if p]
        left, mk = parts[0], self.stem_marker
        cut = left.rfind(mk) if mk else 0
        stem = left[:cut + len(mk)] if cut > 0 else ""
        return [left] + [stem + p if stem and mk not in p else p for p in parts[1:]]

    def _found(self, written: str) -> str:
        """A word as a record names it, reduced the way a word on a cleaned line is."""
        for rx in self.unclear:
            written = rx.sub("", written)
        return loose(written)

    def tokens(self, line: str, fixes: list[Record] = ()) -> list[Token]:
        """The words of a cleaned line. `fixes` are the project's readings of words on it:
        one corrects a word's key, splits it in two, marks it, or settles a run the
        transcriber left open. What was written stays as written."""
        fix = Record.by_word(list(fixes), self._found)
        opened = [k for k in (self.doubt, self.alternatives) if k]
        runs: dict[tuple[int, int], Record] = {}
        for m in re.finditer(r"\S+", line) if fix else ():
            rec = fix.get(loose(m.group(0)))
            if rec and not rec.mark and any(k in m.group(0) for k in opened):
                runs[(m.start(), m.end())] = rec
        found = list(self.word_rx.finditer(line))
        spans = ([(m.start(), m.end()) for m in
                  re.finditer(r"\S*(?:" + re.escape(self.alternatives) + r")+\S*", line)]
                 if self.alternatives else [])
        kept = []
        for i, m in enumerate(found):
            run = next((r for r in runs if r[0] <= m.start() < r[1]), None)
            digit = line[max(m.start() - 1, 0):m.start()].isdigit() \
                or line[m.end():m.end() + 1].isdigit()
            if run is None and (digit or self._doubted(line, m.start(), m.end())):
                continue
            span = next((k for k, (s, e) in enumerate(spans) if s <= m.start() < e), None)
            kept.append((i, m.group(0), run or span))
        size = Counter(span for _, _, span in kept)
        out: list[Token] = []
        done = set()

        def read_as(i: int, written: str, rec: Record) -> None:
            rec.reach()
            parts = [written] if rec.mark else rec.fields["reading"].split()
            out.extend(Token(i, written, key, status=rec.mark,
                             reading=None if rec.mark else rec.fields["reading"])
                       for key in map(self.accept, parts) if key)

        for i, word, span in kept:
            if span in runs:
                if span not in done:
                    done.add(span)
                    read_as(i, _EDGES.sub("", line[span[0]:span[1]]), runs[span])
            elif (span is None or size[span] < 2) and loose(word) in fix:
                read_as(i, word, fix[loose(word)])
            elif span is None or size[span] < 2:
                key = self.accept(word)
                if key:
                    out.append(Token(i, word, key,
                                     mark=self.marks.get(line[found[i].end():found[i].end() + 1])))
            elif span not in done:
                done.add(span)
                s, e = spans[span]
                keys = [k for k in map(self.accept, self._arms(line[s:e])) if k]
                if keys:
                    out.append(Token(i, _EDGES.sub("", line[s:e]), keys[0],
                                     json.dumps(keys, ensure_ascii=False)
                                     if len(keys) > 1 else None))
        return out


# ─── The corpus map ───────────────────────────────────────────────────────────

@dataclass
class Rule:
    id: str
    files: list[str]
    reader: str
    notation: Notation | None
    conf: dict
    anchor_parts: re.Pattern | None = None
    modern_line: re.Pattern | None = None
    unit_start: re.Pattern | None = None

    def claims(self, rel: str) -> bool:
        return any(fnmatch.fnmatchcase(rel, pat) for pat in self.files)


@dataclass
class CorpusMap:
    rules: list[Rule] = field(default_factory=list)
    lect_labels: dict[str, str] = field(default_factory=dict)
    layers: Layers = field(default_factory=Layers)
    gap_mark: re.Pattern | None = None

    @classmethod
    def from_doc(cls, doc: object, matcher: Matcher | None, speakers: Speakers) -> "CorpusMap":
        doc = doc if doc is not None else {}
        out = cls()
        notations = {r["id"]: r for r in _rows(doc, "notations", MAP_REL)}
        for r in _rows(doc, "documents", MAP_REL):
            reader, name = r.get("reader"), r.get("notation")
            if reader not in READERS:
                raise CorpusError(f"{MAP_REL}: {r['id']}: the kit has no reader {reader!r}")
            if name is not None and name not in notations:
                raise CorpusError(f"{MAP_REL}: {r['id']}: no notation {name!r}")
            if reader in ("record", "transcript") and matcher is None:
                raise CorpusError(f"{MAP_REL}: {r['id']}: reading words needs "
                                  f"paradigm/orthography.yaml, and the store has none")
            notation = Notation.from_doc(notations.get(name, {}), matcher, speakers) \
                if matcher and reader != "none" else None
            rule = Rule(r["id"], [str(f) for f in r.get("files") or []], reader, notation, r)
            for name in ("anchor_parts", "modern_line", "unit_start"):
                if r.get(name):
                    setattr(rule, name, _pattern(r[name], f"{r['id']}: {name}"))
            out.rules.append(rule)
        out.lect_labels = {str(k).lower(): str(v)
                           for k, v in (doc.get("lect_labels") or {}).items()}
        out.layers = Layers.from_doc(doc.get("layers"))
        out.layers.labels = out.lect_labels
        if any(kind not in TABLE_KINDS for kind in out.layers.tables.values()):
            raise CorpusError(f"{MAP_REL}: layers: a table is {', '.join(TABLE_KINDS[:-1])} "
                              f"or {TABLE_KINDS[-1]}")
        gaps = doc.get("gaps")
        if gaps is not None:
            if not isinstance(gaps, dict) or set(gaps) != {"mark"}:
                raise CorpusError(f"{MAP_REL}: gaps holds mark, and nothing else")
            try:
                out.gap_mark = corpus_fills.mark_pattern(gaps["mark"], MAP_REL)
            except corpus_fills.FillError as e:
                raise CorpusError(str(e)) from None
        return out

    def rule_for(self, rel: str) -> Rule | None:
        return next((r for r in self.rules if r.claims(rel)), None)


# ─── Reading a document ───────────────────────────────────────────────────────

def split_front(text: str) -> tuple[str, str]:
    """A document's frontmatter as written, fences and all, and what follows it."""
    m = _FRONT.match(text)
    return (text[:m.end()], text[m.end():]) if m else ("", text)


def frontmatter(text: str) -> tuple[dict, str]:
    """A document's frontmatter and its body. Raises YamlError when it can't be read."""
    m = _FRONT.match(text)
    if not m:
        return {}, text
    fm = yamlio.load(m.group(1))
    return (fm if isinstance(fm, dict) else {}), text[m.end():]


def _retired(rule: Rule, fm: dict) -> str | None:
    for name, pat in (rule.conf.get("unread_if") or {}).items():
        if name in fm and fnmatch.fnmatchcase(str(fm[name]).lower(), str(pat).lower()):
            return f"its frontmatter retires it ({name})"
    return None


def _doc_lect(rule: Rule, fm: dict, labels: dict[str, str]) -> str | None:
    for f in rule.conf.get("lect_fields") or []:
        if fm.get(f):
            return labels.get(str(fm[f]).strip().lower())
    return rule.conf.get("lect")


def _finish(rule: Rule, u: Utterance, layer: DocLayer, source: str | None,
            whole: bool = False, clean: bool = True) -> None:
    """Put the project's layer on one utterance: its reading of the unit, then the words.
    `source` is the unit's text in modern spelling, where the document has one; the
    project's reading of the unit stands in for it. `clean` says the text is in the
    rule's notation."""
    n = rule.notation
    u.project = layer.of_unit(u.anchor, u.section, whole)
    reading = u.project.get("text") or source
    u.cite_text = u.project.get("text") or u.cite_text
    if not n or not reading:
        return
    u.tokens = n.tokens(n.clean(reading) if clean else reading,
                        layer.of_tokens(u.anchor, "reading"))
    named = Record.by_word(layer.of_tokens(u.anchor, "lexeme"), n._found)
    for t in u.tokens:
        r = named.get(loose(t.written)) or named.get(loose(t.key))
        if r and r.fields.get("lexeme"):
            r.reach()
            t.lexeme, t.lexeme_source, t.lexeme_form, t.lexeme_gloss = \
                r.fields["lexeme"], "layer", None, None


def _roles(out: Read, layer: DocLayer) -> None:
    """Role records, each with the utterance at the unit it names."""
    at: dict[str, int] = {}
    for i, u in enumerate(out.utterances):
        at.setdefault(unit_key(u.anchor), i)
    for r in layer.records:
        if r.role == "role" and r.usable and r.fields.get("role"):
            i = at.get(unit_key(r.unit))
            r.reached += i is not None
            out.roles.append((i, r))


def _record(rule: Rule, rel: str, fm: dict, body: str, speakers: Speakers,
            layer: DocLayer) -> Read:
    c, n = rule.conf, rule.notation
    head = _HEADLINE.search(body)
    if not head:
        return Read(reason="it has no headline")
    text = " ".join(head.group(1).split())
    label = re.escape(str(c.get("translation_label", "Translation")))
    trans = re.search(rf"^\*\*{label}:\*\*\s*(.+)$", body, re.M)
    anchor = None
    if c.get("anchor"):
        try:
            anchor = str(c["anchor"]).format(**fm)
        except (KeyError, ValueError, IndexError):
            raise CorpusError(f"{rel}: its frontmatter doesn't fill the rule's anchor") from None
    who = fm.get(c.get("speaker_field", "speaker"))
    sp = speakers.named(str(who), rel)[0] if who else None
    lexemes: dict[str, tuple] = {}
    current = None
    affix = tuple(n.matcher.orth.segment_markers)
    for line in body.split(f"## {c.get('analysis_heading', 'Analysis')}", 1)[1:2]:
        for ln in line.splitlines():
            h = _WORD_HEAD.match(ln)
            if h:
                current = n.matcher.key(_EDGES.sub("", h.group(1)))
            found = _BRACKET_ID.search(ln)
            if current and found and not found.group(1).startswith(affix):
                g = _GLOSSED.search(ln)
                lexemes.setdefault(current, (found.group(1), "analysis",
                                             g["form"].strip(" -") if g else None,
                                             g["gloss"] if g else None))
    u = Utterance(anchor, text, sp.id if sp else None, sp.name if sp else None,
                  sp.lect if sp else c.get("lect"),
                  " ".join(trans.group(1).split()) if trans else None, cite_text=text)
    _finish(rule, u, layer, text, whole=True, clean=False)
    for t in u.tokens:
        if t.lexeme is None and t.key in lexemes:
            t.lexeme, t.lexeme_source, t.lexeme_form, t.lexeme_gloss = lexemes[t.key]
    return Read([u], c.get("lect"))


def _identified(rule: Rule, rel: str, fm: dict,
                speakers: Speakers) -> list[tuple[str, Speaker, float, float]]:
    """Who a document's frontmatter says a name on its lines is, and between which times:
    (the written name's speaker id, the speaker it is, from, until). The lines keep the
    name their transcriber wrote; the identification is the document's own."""
    name = rule.conf.get("identified_field")
    rows = fm.get(name) if name else None
    if rows is None:
        return []
    where = f"{rel}: {name}"
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise CorpusError(f"{where} must be a list of records")
    out = []
    for r in rows:
        if not {"label", "speaker"} <= set(r) or set(r) - {"label", "speaker", "from", "until"}:
            raise CorpusError(f"{where}: a record holds label and speaker, and may hold "
                              f"from and until")
        label, sp = speakers.named(str(r["label"]), where)[0], speakers.named(str(r["speaker"]), where)[0]
        times = [r.get(k) for k in ("from", "until")]
        if any(t is not None and (isinstance(t, bool) or not isinstance(t, (int, float)))
               for t in times):
            raise CorpusError(f"{where}: from and until are times in seconds")
        lo, hi = (float("-inf") if times[0] is None else float(times[0]),
                  float("inf") if times[1] is None else float(times[1]))
        if lo >= hi:
            raise CorpusError(f"{where}: from must come before until")
        if times != [None, None] and not rule.anchor_parts:
            raise CorpusError(f"{where}: a time needs the rule's anchor_parts to read "
                              f"a line's time by")
        out.append((label.id, sp, lo, hi))
    return out


def _at(rule: Rule, anchor: str) -> float | None:
    """The time a line's code gives, in seconds, where the rule says how to read one."""
    m = rule.anchor_parts.match(anchor) if rule.anchor_parts else None
    try:
        return float(m["time"]) if m else None
    except ValueError:
        return None


def _transcript(rule: Rule, rel: str, fm: dict, body: str, speakers: Speakers,
                labels: dict[str, str], layer: DocLayer) -> Read:
    c, n = rule.conf, rule.notation
    spans = _identified(rule, rel, fm, speakers)
    lect = _doc_lect(rule, fm, labels)
    listed = fm.get(c.get("speakers_field") or "") or []
    present = {s.id: s for s in (speakers.by_name.get(str(e).split(":", 1)[-1].strip())
                                 for e in (listed if isinstance(listed, list) else []))
               if s and s.role == RECORDED}
    sole = next(iter(present.values())) if len(present) == 1 else None
    lines, carry, section, heading = [], None, None, 0
    for no, line in enumerate(body.splitlines(), 1):
        h = _HEADING.match(line)
        if h:
            section, heading = h.group(1), heading + 1
            continue
        m = _ANCHORED.match(line)
        if m and _ALONE.match(m["rest"]):
            carry = m["anchor"]
            continue
        b = m or (_BULLET.match(line) if carry else None)
        if not b:
            continue
        named = _NAMED.match(b["rest"])
        who = speakers.named(named["names"], f"{rel} line {no}") if named else []
        anchor, text = m["anchor"] if m else carry, named["text"] if named else b["rest"]
        said = named["names"].strip() if named else None
        if spans and len(who) == 1:
            # A line with no time is identified only by a record that gives no times.
            at = _at(rule, anchor)
            is_ = next((sp for label, sp, lo, hi in spans if label == who[0].id
                        and (lo <= at < hi if at is not None
                             else (lo, hi) == (float("-inf"), float("inf")))), None)
            if is_:
                who, said = [is_], is_.name
        own = _UNIT.match(text) if rule.anchor_parts and not rule.anchor_parts.match(anchor) else None
        if own:         # a code that gives no time names many lines: the line's own anchor is the unit's
            anchor, text = own["anchor"], own["text"]
        lines.append((anchor, said, who, text, section, heading))
    voices = {s.id: s for _, _, who, _, _, _ in lines for s in who
              if all(x.role == RECORDED for x in who)}
    unsettled = bool(voices) and all(s.unsettled for s in voices.values())
    out = Read(lect=lect)
    for anchor, names, who, raw, section, heading in lines:
        if any(s.role != RECORDED for s in who):
            continue
        if not n.said(raw) or (not who and n.mostly_working(raw) and not layer.names(anchor)):
            continue
        if who:
            u = Utterance(anchor, " ".join(raw.split()), who[0].id if len(who) == 1 else None,
                          names, None if any(s.unsettled for s in who) else lect)
        else:
            u = Utterance(anchor, " ".join(raw.split()), sole.id if sole else None,
                          sole.name if sole else None, None if unsettled else lect)
        u.section, u.heading = section, heading
        u.cite_text = " ".join(n.clean(raw).split()) or None
        _finish(rule, u, layer, raw)
        out.utterances.append(u)
    return out


def _patterns(conf: object) -> dict[str, list[str]]:
    """{what: header or label patterns} from a rule's `columns` or `parts`."""
    return {k: [str(p).lower() for p in (v if isinstance(v, list) else [v])]
            for k, v in (conf or {}).items()}


def _which(patterns: dict[str, list[str]], name: str) -> str | None:
    """What a column header or part label carries, by the rule's patterns."""
    return next((k for k, pats in patterns.items()
                 if any(fnmatch.fnmatchcase(name.strip().lower(), p) for p in pats)), None)


class _Headings:
    """The headings a line sits under, outermost first."""

    def __init__(self) -> None:
        self.stack: list[tuple[int, str]] = []
        self.seen = 0

    def see(self, level: int, text: str) -> None:
        while self.stack and self.stack[-1][0] >= level:
            self.stack.pop()
        self.stack.append((level, text))
        self.seen += 1

    @property
    def current(self) -> str | None:
        return self.stack[-1][1] if self.stack else None

    def find(self, by_key: dict) -> object:
        """What a frontmatter map says of the nearest heading that holds one of its keys,
        as a whole word in the case it is written."""
        for _, heading in reversed(self.stack):
            for key, value in by_key.items():
                if re.search(rf"(?<!\w){re.escape(str(key))}(?!\w)", heading):
                    return value
        return None


def _units(rule: Rule, fm: dict, body: str, speakers: Speakers, labels: dict[str, str],
           layer: DocLayer) -> Read:
    c = rule.conf
    out = Read(lect=_doc_lect(rule, fm, labels))
    doc_speaker = speakers.by_name.get(str(fm.get(c.get("speaker_field") or "") or "").strip())
    section_lects = fm.get(c.get("section_lects_field") or "") or {}
    section_speakers = fm.get(c.get("section_speakers_field") or "") or {}
    columns, parts = _patterns(c.get("columns")), _patterns(c.get("parts"))
    modern = c.get("spelling") == "modern"
    header: list[str] | None = None
    count = 0
    under = _Headings()
    opened: Utterance | None = None       # a unit that its own opening line set off
    held: dict[str | None, list[str]] = {}
    part: str | None = None

    def numbered() -> str | None:
        nonlocal count
        count += 1
        return str(c["number"]).format(n=count) if c.get("number") else None

    def emit(u: Utterance, settled: bool = True) -> None:
        label = under.find(section_lects)
        sp = speakers.by_name.get(str(under.find(section_speakers) or "").strip()) or doc_speaker
        u.historical = not modern
        u.section, u.heading = under.current, under.seen
        u.lect = out.lect if label is None else labels.get(str(label).strip().lower())
        u.speaker_id, u.speaker = (sp.id, sp.name) if sp else (None, None)
        u.cite_text = u.text if modern else (u.modern_text if settled else None)
        _finish(rule, u, layer, u.cite_text)
        out.utterances.append(u)

    def close() -> None:
        nonlocal opened
        if opened is not None:
            opened.text = " ".join(held.get("text") or held[None])
            opened.translation = " ".join(held.get("translation", [])) or None
            opened.modern_text = opened.modern_text or " ".join(held.get("modern", [])) or None
            emit(opened)
            opened = None

    for line in body.splitlines() + ["# "]:      # a last heading closes a unit left open
        h = _HEADING.match(line)
        start = rule.unit_start.search(line) if rule.unit_start else None
        if h or start:
            close()
            header = None
        if start:
            opened, held, part = Utterance(start.group(1).strip(), ""), {None: []}, None
            continue
        if opened is not None:
            s = line.strip()
            label = _LABEL.match(s)
            reading = rule.modern_line.search(s) if rule.modern_line else None
            if label:
                part = _which(parts, label.group(1))
            elif reading:
                opened.modern_text = reading.group(1).strip() or None
            elif s:
                held[None].append(s)
                held.setdefault(part or "", []).append(s)
            continue
        anchored = _UNIT.match(line)
        text = (anchored["text"] if anchored else line).strip()
        anchor = anchored["anchor"] if anchored else None
        u, settled = None, True
        if h:
            under.see(len(line) - len(line.lstrip("#")), h.group(1))
        elif text.startswith("|"):
            cells = [x.strip() for x in text.strip("|").split("|")]
            if all(_RULE_ROW.fullmatch(x) for x in cells):
                continue
            if header is None and anchor is None:      # a header row carries no anchor
                header = cells
                continue
            cell = {_which(columns, name): value for name, value in zip(header or [], cells)}
            if anchor is None and ("modern" not in cell or not c.get("number")):
                continue
            u = Utterance(anchor or numbered(), cell.get("text", text),
                          translation=cell.get("translation") or None,
                          modern_text=cell.get("modern") or None)
            settled = cell.get("confidence", "").lower() not in layer.conf.unsettled
        else:
            header = None
            found = rule.modern_line.search(text) if rule.modern_line else None
            if anchor:
                u = Utterance(anchor, text)
            elif found and c.get("number"):
                u = Utterance(numbered(), text, modern_text=found.group(1).strip() or None)
        if u is not None:
            emit(u, settled)
    return out


def read(cmap: CorpusMap, speakers: Speakers, rel: str, text: str,
         layer: DocLayer | None = None) -> tuple[Rule | None, dict, Read, DocLayer]:
    """Read one document. Returns the rule that claimed it, its frontmatter, the result
    and the document's project layer with what each record reached. A `layer` given is
    used in place of the document's own, so a second reading can carry records a
    neighbouring document holds about its units."""
    rule = cmap.rule_for(rel)
    layer = layer or cmap.layers.parse(text)
    try:
        fm, body = frontmatter(cmap.layers.body(text))
    except yamlio.YamlError:
        return rule, {}, Read(reason="its frontmatter can't be read"), layer
    if rule is None:
        return rule, fm, Read(reason=UNCLAIMED), layer
    reason = _retired(rule, fm)
    if reason or rule.reader == "none":
        return rule, fm, Read(reason=reason or str(rule.conf.get("reason") or "not read")), layer
    if rule.reader == "record":
        out = _record(rule, rel, fm, body, speakers, layer)
    elif rule.reader == "transcript":
        out = _transcript(rule, rel, fm, body, speakers, cmap.lect_labels, layer)
    else:
        out = _units(rule, fm, body, speakers, cmap.lect_labels, layer)
    _roles(out, layer)
    return rule, fm, out, layer
