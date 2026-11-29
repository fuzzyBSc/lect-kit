"""The corpus stage: every source store's corpus/ tree, read into tables.

Carries out knowledge/spec_workflow.md, "1. Corpus", and features/corpus_stage.feature.
Which reader a file gets and how its notation is read come from the stores
(lectkit/corpus_readers.py); the project's layer is read beside the record and never over
it (lectkit/corpus_layers.py); the matching key comes from the orthography
(lectkit/matching.py). A row's tier is the tier of the store its material came from.

A document several stores hold is one document: the lowest store's, with what each higher
tier's copy adds (lectkit/corpus_fills.py). A unit a higher tier adds, and a unit that
holds a higher tier's fill, takes that tier.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from lectkit import corpus_fills, formats, heading_refs, layers, renamed, yamlio
from lectkit.corpus_layers import _RULE_ROW, DocLayer, Record, unit_key
from lectkit.corpus_readers import (MAP_REL, SPEAKERS_REL, CorpusError, CorpusMap, Read, Rule,
                                    Speakers, Utterance, frontmatter, read, split_front)
from lectkit.hgrep import ORTHOGRAPHY, HgrepError, Orthography
from lectkit.matching import Matcher
from lectkit.pipeline import Context, Stage
from lectkit.tiers import Register, Tier

ORTHOGRAPHY_REL = f"paradigm/{ORTHOGRAPHY}"
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
WORK_FILE = "work.yaml"

SCHEMA = """
CREATE TABLE speaker (
    id    TEXT PRIMARY KEY,
    name  TEXT NOT NULL,          -- as documents write it
    role  TEXT NOT NULL,          -- 'speaker' is a recorded speaker; anything else isn't
    lect  TEXT,                   -- the speaker's own lect, where the store states one
    lect_unsettled INTEGER NOT NULL DEFAULT 0,
    tier  TEXT NOT NULL);
CREATE TABLE work (
    id      TEXT NOT NULL,        -- the id the work file gives
    path    TEXT NOT NULL,        -- the folder the file describes, from the store's root
    title   TEXT,
    author  TEXT,
    year    TEXT,
    cite_as TEXT,                 -- the name a page shows when it cites the work
    data    TEXT NOT NULL,        -- JSON: the whole file
    tier    TEXT NOT NULL,
    UNIQUE (tier, id));
CREATE TABLE document (
    id            INTEGER PRIMARY KEY,
    path          TEXT NOT NULL,  -- from the store's root
    reader        TEXT NOT NULL,  -- record | transcript | units | none
    rule          TEXT,           -- the corpus map rule that claimed it
    doc_id        TEXT,           -- the id the document gives itself, where its rule names the field
    work          TEXT,           -- the id of the work file nearest above it
    lect          TEXT,
    attests       INTEGER NOT NULL,  -- 0: an analyst's work, or not read. Its units attest nothing
    frontmatter   TEXT NOT NULL,  -- JSON
    unread_reason TEXT,           -- why it yields no utterances, where it was not read
    tier          TEXT NOT NULL,
    UNIQUE (tier, path));
CREATE TABLE utterance (
    id          INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES document(id),
    ord         INTEGER NOT NULL,
    anchor      TEXT,
    section     TEXT,             -- the heading it sits under
    speaker_id  TEXT REFERENCES speaker(id),
    speaker     TEXT,             -- as the document names them
    lect        TEXT,
    text        TEXT NOT NULL,    -- as the document writes it; never the project's reading
    translation TEXT,             -- the recorder's
    modern_text TEXT,             -- a modern-spelling reading the document itself carries
    project_text      TEXT,       -- the project's reading, beside the record. NULL: none made
    project_gloss     TEXT,
    project_morphemes TEXT,
    project_lect      TEXT,       -- the lect the project reads the unit as
    lect_withheld     INTEGER NOT NULL DEFAULT 0,  -- 1: the project gives the unit no lect
    analysis_dated    TEXT,
    tier        TEXT NOT NULL);
CREATE TABLE token (
    id           INTEGER PRIMARY KEY,
    utterance_id INTEGER NOT NULL REFERENCES utterance(id),
    ord          INTEGER NOT NULL,   -- the word's place among the words of the line
    written      TEXT NOT NULL,      -- as the document writes it
    key          TEXT NOT NULL,      -- lectkit/matching.py; from the reading where there is one
    alternates   TEXT,               -- JSON list of keys, where one word was heard several ways
    reading      TEXT,               -- the project's reading of this word
    status       TEXT,               -- unresolved | other-lect | stand-in: no evidence of a
                                     -- word of the lect. stand-in: shown in place of a word
                                     -- this audience can't see
    lexeme       TEXT,               -- which word a person said this is
    lexeme_source TEXT,              -- analysis: the document's own gloss. layer: a project record
    lexeme_form  TEXT,               -- the headword and gloss the document's gloss gives beside
    lexeme_gloss TEXT,               -- its id, for a later stage to place it in the register
    mark         TEXT,               -- a mark the notation names, written straight after the word
    tier         TEXT NOT NULL);
CREATE TABLE analysis (
    id          INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES document(id),
    line        INTEGER NOT NULL,
    kind        TEXT NOT NULL,       -- block, or the name of the table it is a row of
    scope       TEXT NOT NULL,       -- file | section | unit | token
    unit        TEXT,
    written     TEXT,
    field       TEXT,
    value       TEXT,
    confidence  TEXT,
    dated       TEXT,
    reached     INTEGER NOT NULL,    -- how many rows the record was applied to
    status      TEXT NOT NULL,       -- applied | unsettled | unit-not-found | token-not-found
                                     -- | not-read | unreadable
    applied_in  TEXT,                -- the neighbouring document it was applied in, where the
                                     -- unit it names isn't in its own
    tier        TEXT NOT NULL);
CREATE TABLE role_analysis (
    id           INTEGER PRIMARY KEY,
    document_id  INTEGER NOT NULL REFERENCES document(id),
    utterance_id INTEGER REFERENCES utterance(id),
    unit         TEXT NOT NULL,
    written      TEXT,
    key          TEXT,
    slot         TEXT,
    lexeme       TEXT,
    role         TEXT NOT NULL,
    author       TEXT,
    confidence   TEXT,
    tier         TEXT NOT NULL);
CREATE TABLE citation (
    utterance_id    INTEGER PRIMARY KEY REFERENCES utterance(id),
    anchor          TEXT,            -- the unit's own anchor
    source          TEXT,            -- the recording or document a guide names
    locator         TEXT,            -- the time or unit within it
    seconds         INTEGER,         -- a time's whole second, as a guide writes it
    text            TEXT,            -- the unit in modern spelling, as a guide would quote it
    historical_text TEXT,            -- the unit as written, where that is another spelling
    translation     TEXT,
    project_text    TEXT,
    project_gloss   TEXT,
    section         TEXT,
    tier            TEXT NOT NULL);
CREATE INDEX utterance_document ON utterance(document_id);
CREATE INDEX token_utterance ON token(utterance_id);
CREATE INDEX token_key ON token(key);
CREATE INDEX citation_place ON citation(source, seconds);
"""


def _register(ctx: Context) -> Register:
    """The sources as a register, so layered files compose in the order the build gave."""
    reg, below = Register(path=ctx.sources[-1].path), []
    for s in ctx.sources:
        reg.tiers[s.tier] = Tier(s.tier, s.tier, tuple(below), s.path, "allowed")
        below.append(s.tier)
    return reg


def _composed(ctx: Context, reg: Register, rel: str, schema: str) -> layers.Composed | None:
    try:
        found = {s.tier: yamlio.load_file(s.path / rel) for s in ctx.sources
                 if (s.path / rel).is_file()}
        for tier, held in found.items():
            renamed.check(held, schema, f"{rel} in {tier}", CorpusError)
        return layers.compose(found, ctx.audience, reg,
                              formats.load_schemas().get(schema)) if found else None
    except (yamlio.YamlError, layers.LayerError) as e:
        raise CorpusError(f"{rel}: {e}") from None


def _place(rule: Rule, fm: dict, u: Utterance) -> tuple:
    """(source, locator, seconds) for a unit: where a guide would say it was recorded."""
    c = rule.conf
    m = rule.anchor_parts.match(u.anchor or "") if rule.anchor_parts else None
    held = fm.get(c.get("locator_field") or "")
    if m:
        source, locator = m["source"], m["time"]
    else:
        source = fm.get(c.get("source_field") or "") or fm.get(c.get("id_field") or "")
        locator = held if held is not None else u.anchor
    timed = (m or held is not None) and _NUMBER.fullmatch(str(locator))
    return (None if source is None else str(source), None if locator is None else str(locator),
            int(float(locator)) if timed else None)


@dataclass
class _Doc:
    """One corpus document as read, before it is written."""
    tier: str
    rel: str
    text: str
    rule: Rule | None = None
    fm: dict = field(default_factory=dict)
    got: Read = field(default_factory=Read)
    layer: DocLayer | None = None
    lent: list[Record] = field(default_factory=list)    # records of neighbours about its units
    raw: str = ""                       # as its store holds it, gap marks and all
    above: list[tuple[str, str]] = field(default_factory=list)   # (tier, text) of each higher copy
    adds: list[corpus_fills.Layer] = field(default_factory=list)  # what each higher copy says it adds
    fills: dict[str, str] = field(default_factory=dict)
    roles: list[tuple[Utterance | None, Record, str]] = field(default_factory=list)
    more: list[tuple[str, DocLayer, set[str]]] = field(default_factory=list)  # each higher copy's own layer

    @property
    def anchors(self) -> set[str]:
        return {unit_key(u.anchor) for u in self.got.utterances}

    @property
    def folder(self) -> tuple[str, str]:
        return self.tier, self.rel.rpartition("/")[0]


def _lend(docs: list[_Doc]) -> None:
    """Hand a record whose own document doesn't hold its unit to the one other document
    in the same folder that does (features/corpus_stage.feature, AC-corpus_stage-56)."""
    folders: dict[tuple, list[_Doc]] = {}
    for d in docs:
        folders.setdefault(d.folder, []).append(d)
    for d in docs:
        for r in d.layer.records:
            key = unit_key(r.unit)
            if r.usable and not r.reached and r.scope in ("unit", "token") and key not in d.anchors:
                holders = [e for e in folders[d.folder] if e is not d and key in e.anchors]
                if len(holders) == 1:
                    holders[0].lent.append(r)
                    r.elsewhere = holders[0].rel


def _timed(rule: Rule, u: Utterance) -> tuple[str, float] | None:
    """(recording, time) where the unit's anchor gives both by the rule's `anchor_parts`."""
    m = rule.anchor_parts.match(u.anchor or "") if rule.anchor_parts else None
    return (m["source"], float(m["time"])) if m and _NUMBER.fullmatch(m["time"]) else None


def _said(u: Utterance) -> tuple:
    return u.anchor, u.text, u.translation, u.modern_text, u.cite_text, [t.written for t in u.tokens]


def _gather(cmap: CorpusMap, d: _Doc) -> None:
    """What the higher copies of a document say they add, and the document's text as this
    audience reads it."""
    try:
        for tier, text in d.above:
            try:
                fm = frontmatter(cmap.layers.body(text))[0]
            except yamlio.YamlError:
                raise CorpusError(f"{d.rel}: the frontmatter of {tier}'s copy can't be read") from None
            if set(fm) - {corpus_fills.KEY}:
                raise CorpusError(f"{d.rel}: the frontmatter of {tier}'s copy holds "
                                  f"{corpus_fills.KEY}, and nothing else")
            d.adds.append(corpus_fills.Layer.of(tier, fm, d.rel))
        d.fills = corpus_fills.gathered(d.adds, d.rel)
    except corpus_fills.FillError as e:
        raise CorpusError(str(e)) from None
    d.text = corpus_fills.resolve(cmap.gap_mark, d.raw, d.fills)


_HEADING_LINE = re.compile(r"^#+\s+(.*?)\s*$")


def _row(line: str) -> list[str] | None:
    s = line.strip()
    return [c.strip() for c in s.strip("|").split("|")] if s.startswith("|") else None


def _headings(text: str, into: dict[str, str]) -> None:
    """Add the heading lines of `text`, and its tables' header rows, to `into`, by their
    codes. A header row is the row a rule row follows. The first of a name stays."""
    lines = text.splitlines()
    for n, line in enumerate(lines):
        m = _HEADING_LINE.match(line)
        if m and heading_refs.named(line) is None:
            into.setdefault(heading_refs.code(m.group(1)), line)
        elif _row(line) is not None:
            rule = _row(lines[n + 1]) if n + 1 < len(lines) else None
            if rule and all(_RULE_ROW.fullmatch(c) for c in rule):
                into.setdefault(heading_refs.code(line), line)


def _resolved(body: str, known: dict[str, str], where: str) -> str:
    """A layer's body with each line that names a heading or a table's header row by its
    code (lectkit/heading_refs.py) read as the line it names, as the document under it
    writes it."""
    out = []
    for line in body.split("\n"):
        ref = heading_refs.named(line.rstrip("\r"))
        if ref is not None:
            if ref not in known:
                raise CorpusError(f"{where} names a heading or a header row the document doesn't have")
            line = known[ref]
        out.append(line)
    return "\n".join(out)


def _layer(cmap: CorpusMap, speakers: Speakers, matcher: Matcher | None, d: _Doc) -> None:
    """Give each unit that holds a higher tier's fill that tier, mark the words shown in
    place of what this audience can't see, and put each higher copy's units in place."""
    final = d.got.utterances
    d.roles = [(None if i is None else final[i], r, d.tier) for i, r in d.got.roles]
    mark = cmap.gap_mark
    readable = d.rule is not None and d.rule.reader != "none" and d.got.reason is None
    if d.above and not readable:
        raise CorpusError(f"{d.rel}: {d.above[0][0]} adds to a document that isn't read")

    def reading(fills: dict[str, str], blank: bool = False) -> list[Utterance] | None:
        text = corpus_fills.blanked(mark, d.raw, fills) if blank else \
            corpus_fills.resolve(mark, d.raw, fills)
        got = read(cmap, speakers, d.rel, text)[2].utterances
        return got if len(got) == len(final) else None

    if readable and mark is not None and mark.search(d.raw):
        steps, so_far = [], {}
        for add in d.adds:
            if add.fills:
                so_far = {**so_far, **add.fills}
                steps.append((add.tier, reading(so_far)))
        full = reading(d.fills)
        if steps:
            plain = reading({})
            if plain is None or any(got is None for _, got in steps):
                raise CorpusError(f"{d.rel}: a gap changes how the document divides into units")
            for i, u in enumerate(final):
                if _said(plain[i]) != _said(full[i]):
                    u.tier = next(t for t, got in steps if _said(got[i]) == _said(full[i]))
        stand_ins = corpus_fills.shown(mark, d.raw, d.fills)
        if stand_ins and matcher is not None:
            keys = {matcher.key(w) for s in stand_ins for w in s.split()} - {"", None}
            blank = reading(d.fills, blank=True)
            for i, u in enumerate(final):
                if blank is None or _said(blank[i]) != _said(full[i]):
                    for t in u.tokens:
                        if t.status is None and t.key in keys:
                            t.status = corpus_fills.STAND_IN
    block = split_front(d.raw)[0]
    known: dict[str, str] = {}
    _headings(split_front(d.raw)[1], known)
    for (tier, text), add in zip(d.above, d.adds):
        body = _resolved(split_front(text)[1], known, f"{d.rel}: {tier}'s copy")
        _headings(body, known)
        # A copy that adds no unit is still read where it holds a project section: its
        # analysis records are about units of the document, and are the tier's.
        if not cmap.layers.body(body).strip() and not add.follows and not add.precedes \
                and cmap.layers.body(body) == body:
            continue
        # The layer's own gaps show what their marks show: filling them is not built.
        _, _, got, lay = read(cmap, speakers, d.rel, corpus_fills.resolve(mark, block + body, {}))
        held ={unit_key(u.anchor) for u in final if u.anchor}
        follows = {unit_key(k): unit_key(v) for k, v in add.follows.items()}
        precedes = {unit_key(k): unit_key(v) for k, v in add.precedes.items()}
        pinned: set[int] = set()        # units put before a unit of the document, under its heading
        before: Utterance | None = None
        # The headings as the layer wrote them, before any unit is given the document's.
        # A heading line opens a heading even where the one before it says the same words.
        wrote = [(u.section, u.heading) for u in got.utterances]
        opens = {id(u) for n, u in enumerate(got.utterances)
                 if u.section is not None and (n == 0 or wrote[n - 1] != wrote[n])}
        for u in got.utterances:
            key = unit_key(u.anchor) if u.anchor else None
            if key in held:
                raise CorpusError(f"{d.rel}: {tier}'s copy writes a unit the document already has")
            u.tier = tier
            after = follows.pop(key, None) if key else None
            ahead = precedes.pop(key, None) if key else None
            if ahead is not None:
                at = next((n for n, x in enumerate(final) if x.anchor and unit_key(x.anchor) == ahead), None)
                if at is None or after is not None:
                    raise CorpusError(f"{d.rel}: {tier}'s copy puts a unit before one the document "
                                      f"doesn't have, or gives it two places")
                u.section = final[at].section
                pinned.add(id(u))
                final.insert(at, u)
            elif after is not None:
                at = next((n for n, x in enumerate(final) if x.anchor and unit_key(x.anchor) == after), None)
                if at is None:
                    raise CorpusError(f"{d.rel}: {tier}'s copy puts a unit after one the document doesn't have")
                final.insert(at + 1, u)
            elif (mine := _timed(d.rule, u)) is not None and any(_timed(d.rule, x) for x in final):
                # By its own time, among the units of the same recording: nothing is restated.
                later = next((n for n, x in enumerate(final)
                              if (t := _timed(d.rule, x)) and t[0] == mine[0] and t[1] > mine[1]), None)
                earlier = [n for n, x in enumerate(final)
                           if (t := _timed(d.rule, x)) and t[0] == mine[0] and t[1] <= mine[1]]
                final.insert(earlier[-1] + 1 if earlier else len(final) if later is None else later, u)
            elif before is not None:
                final.insert(next(n for n, x in enumerate(final) if x is before) + 1, u)
            else:
                final.insert(0, u)
            before = u
        if follows or precedes:
            raise CorpusError(f"{d.rel}: {tier}'s copy places a unit it doesn't hold")
        # A layer is read by itself, so its units know only the headings it writes. A unit
        # under a heading the layer opens keeps it until a heading of the document comes
        # between; any other takes the heading in force where it was put. A unit put before
        # a unit of the document reads under that unit's heading, and so do the layer's
        # units that follow it, until the layer opens a heading again.
        mine = {id(u) for u in got.utterances}
        under, opened, placed = None, {}, False
        for x in final:
            if id(x) not in mine or id(x) in pinned:
                under, placed = x.section, id(x) in pinned
            elif id(x) in opens:
                opened[x.section], placed = under, False
            elif placed or x.section not in opened or opened[x.section] != under:
                x.section = under
        d.roles += [(None if i is None else got.utterances[i], r, tier) for i, r in got.roles]
        d.more.append((tier, lay, {unit_key(u.anchor) for u in got.utterances}))


def composed(cmap: CorpusMap, speakers: Speakers, matcher: Matcher | None, tier: str, rel: str,
             text: str, above: list[tuple[str, str]]) -> list[Utterance]:
    """The units of one document as an audience reads it: the lowest store's `text`, of
    `tier`, with each higher copy in `above` as (tier, text), lowest first. For a tool
    that splits a document and checks that the pieces read as the whole did."""
    d = _Doc(tier, rel, text, raw=text, above=list(above))
    _gather(cmap, d)
    d.rule, d.fm, d.got, d.layer = read(cmap, speakers, d.rel, d.text)
    _layer(cmap, speakers, matcher, d)
    return d.got.utterances


def _works(ctx: Context, reg: Register) -> dict[str, str]:
    """Write the work rows, one per work file as the audience reads it: the lowest store's,
    with what each higher store's file at the same path adds. Returns {folder: work id}."""
    held: dict[str, dict] = {}
    for src in ctx.sources:
        for f in sorted((src.path / "corpus").rglob(WORK_FILE)):
            rel = f.relative_to(src.path).as_posix()
            try:
                held.setdefault(rel, {})[src.tier] = yamlio.load_file(f)
            except yamlio.YamlError as e:
                raise CorpusError(f"{rel}: {e}") from None
    at: dict[str, str] = {}
    for rel, found in held.items():
        try:
            got = layers.compose(found, ctx.audience, reg)
        except layers.LayerError as e:
            raise CorpusError(f"{rel}: {e}") from None
        doc = got.doc
        if not isinstance(doc, dict) or not isinstance(doc.get("id"), str):
            raise CorpusError(f"{rel}: a work needs an id")
        folder = rel.rpartition("/")[0]
        at[folder] = doc["id"]
        ctx.con.execute(
            "INSERT INTO work VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (doc["id"], folder, doc.get("title"), doc.get("author"), doc.get("year"),
             doc.get("cite_as"), json.dumps(doc, ensure_ascii=False, default=str),
             got.tier_of(())))
    return at


def _work_of(works: dict, rel: str) -> str | None:
    """The work whose file is nearest above a document."""
    folder = rel.rpartition("/")[0]
    while folder and folder not in works:
        folder = folder.rpartition("/")[0]
    return works.get(folder)


def run(ctx: Context) -> None:
    reg = _register(ctx)
    orth = _composed(ctx, reg, ORTHOGRAPHY_REL, "orthography")
    try:
        matcher = Matcher(Orthography.from_doc(orth.doc, ORTHOGRAPHY_REL)) if orth else None
    except HgrepError as e:
        raise CorpusError(str(e)) from None
    who = _composed(ctx, reg, SPEAKERS_REL, "speakers")
    speakers = Speakers.from_doc(who.doc if who else None)
    con = ctx.con
    con.executemany(
        "INSERT INTO speaker VALUES (?, ?, ?, ?, ?, ?)",
        [(s.id, s.name, s.role, s.lect, int(s.unsettled),
          who.tier_of(("speakers", ("id", s.id)))) for s in speakers.by_id.values()])
    mapped = _composed(ctx, reg, MAP_REL, "corpus-map")
    cmap = CorpusMap.from_doc(mapped.doc if mapped else None, matcher, speakers)
    works = _works(ctx, reg)
    docs, at = [], {}
    for src in ctx.sources:
        for f in sorted((src.path / "corpus").rglob("*.md")):
            rel, text = f.relative_to(src.path).as_posix(), f.read_text(encoding="utf-8-sig")
            if rel in at:               # a higher tier's copy adds to the lowest store's document
                at[rel].above.append((src.tier, text))
            else:
                at[rel] = _Doc(src.tier, rel, text, raw=text)
                docs.append(at[rel])
    for d in docs:
        _gather(cmap, d)
        d.rule, d.fm, d.got, d.layer = read(cmap, speakers, d.rel, d.text)
    _lend(docs)
    for d in docs:
        if d.lent:      # read again, with what its neighbours say of its units
            for r in d.layer.records:
                r.reached = r.reached if r.elsewhere else 0
            d.layer.records += d.lent
            d.rule, d.fm, d.got, d.layer = read(cmap, speakers, d.rel, d.text, d.layer)
    seen = {(d.tier, d.rel): d.anchors for d in docs}
    for d in docs:
        _layer(cmap, speakers, matcher, d)
    for d in docs:
        tier, rule, fm, got = d.tier, d.rule, d.fm, d.got
        conf = rule.conf if rule else {}
        read_it = rule is not None and rule.reader != "none" and got.reason is None
        doc = con.execute(
            "INSERT INTO document (path, reader, rule, doc_id, work, lect, attests, frontmatter,"
            " unread_reason, tier) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (d.rel, rule.reader if rule else "none", rule.id if rule else None,
             fm.get(conf.get("id_field") or ""), _work_of(works, d.rel), got.lect,
             int(read_it and conf.get("attests", True) is not False),
             json.dumps(fm, ensure_ascii=False, default=str), got.reason, tier)).lastrowid
        ids = {}
        for n, u in enumerate(got.utterances):
            p, mine = u.project, u.tier or tier
            uid = con.execute(
                "INSERT INTO utterance (document_id, ord, anchor, section, speaker_id, speaker,"
                " lect, text, translation, modern_text, project_text, project_gloss,"
                " project_morphemes, project_lect, lect_withheld, analysis_dated, tier)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (doc, n, u.anchor, u.section, u.speaker_id, u.speaker, u.lect, u.text,
                 u.translation, u.modern_text, p.get("text"), p.get("gloss"),
                 p.get("morphemes"), p.get("lect"), int(bool(p.get("withheld"))),
                 p.get("dated"), mine)).lastrowid
            ids[id(u)] = uid
            con.executemany(
                "INSERT INTO token (utterance_id, ord, written, key, alternates, reading,"
                " status, lexeme, lexeme_source, lexeme_form, lexeme_gloss, mark, tier)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(uid, t.ord, t.written, t.key, t.alternates, t.reading, t.status, t.lexeme,
                  t.lexeme_source, t.lexeme_form, t.lexeme_gloss, t.mark, mine)
                 for t in u.tokens])
            con.execute(
                "INSERT INTO citation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (uid, u.anchor, *_place(rule, fm, u), u.cite_text,
                 u.text if u.historical else None, u.translation, p.get("text"),
                 p.get("gloss"), u.section, mine))
        con.executemany(
            "INSERT INTO role_analysis (document_id, utterance_id, unit, written, key, slot,"
            " lexeme, role, author, confidence, tier) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(doc, None if u is None else ids[id(u)], r.unit, r.written,
              matcher and matcher.key(r.written or ""), r.fields.get("slot"),
              r.fields.get("lexeme"), "_".join(r.fields["role"].split()).upper(),
              r.fields.get("author"), r.confidence, whose)
             for u, r, whose in d.roles if u is not None or r.elsewhere is None])
        lent = {id(r) for r in d.lent}
        for whose, layer, own in [(tier, d.layer, seen[tier, d.rel]), *d.more]:
            for r in layer.records:
                if id(r) in lent:
                    continue            # its own document's row says where it was applied
                anchors = own | seen.get((tier, r.elsewhere), set())
                status = layer.status(r, anchors) if read_it or not r.readable else "not-read"
                what = (r.fields or {None: None}) if r.kind == "block" else \
                    {r.role: r.fields.get(r.role or "reading")}
                con.executemany(
                    "INSERT INTO analysis (document_id, line, kind, scope, unit, written, field,"
                    " value, confidence, dated, reached, status, applied_in, tier)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [(doc, r.line, r.kind, r.scope, r.unit, r.written, name, value, r.confidence,
                      r.dated, r.reached, status, r.elsewhere if r.reached else None, whose)
                     for name, value in what.items()])


STAGE = Stage("corpus", SCHEMA, run)
