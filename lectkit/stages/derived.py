"""The derived stage: what every consumer would otherwise work out again, computed once.

Carries out knowledge/spec_build.md, "The derived stage", and features/derived_stage.feature.
It reads the corpus, model, cell and join tables and writes its own: a lexeme's attestation
in each lect, its meanings and sources, every recorded shape, syllables and boundaries of
every word, worked sound examples, each operator's verdict on each utterance, frame cells,
recorded spellings nothing accounts for, and one summary row for each lexeme. No guide is
read. Every threshold and list that decides an answer is the store's setting
(`.lectkit/derived.yaml`, format derived-settings); with no setting nothing is capped,
every ground is credited, no suffix is stripped and no example is drawn.
"""
from __future__ import annotations

import fnmatch
import json
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass

from lectkit import stage_config, yamlio
from lectkit.generator import Orth
from lectkit.matching import form_key
from lectkit.phonetics import Phonology, Rule, default_on
from lectkit.pipeline import Context, Stage
from lectkit.stages.cells import Model, Tiers, matcher_for
from lectkit.stages.join import Cuts
from lectkit.syllables import Syllabifier

SETTINGS_REL = ".lectkit/derived.yaml"
SEARCHES_REL = ".lectkit/frame_searches.yaml"
SETTINGS = {
    "attestation": {"claiming", "withdrawing"},
    "meanings": {"maximum", "wordlist"},
    "sources": {"methods"},
    "boundaries": {"minimum_stem", "rules"},
    "evidence": {"minimum_root", "bare_root"},
    "unaccounted": {"minimum_length", "rounds", "minimum_root", "suffixes"},
    "phonology_examples": {"per_rule", "per_phoneme"},
    "constructions": {"subclass", "coverage"},
}
NESTED = {
    ("meanings", "wordlist"): {"rules", "maximum_length", "methods"},
    ("boundaries", "rules"): {"minimum_root", "whole", "given"},
    ("constructions", "coverage"): {"predicate_roles", "subordinate_cells", "adnominal",
                                    "case_parts", "fixed"},
}
MAX_CITED = 2

SCHEMA = """
-- A lexeme in a lect: what the register claims (`claim` as written; `claimed` is 1 where
-- the store counts that status as a claim, -1 where it withdraws one, else 0) and what the
-- corpus shows. `cells` counts its attested cells there, `tokens` the tokens attesting
-- them, `elsewhere` tokens of its spellings recorded in another lect or in none.
CREATE TABLE lexeme_attestation (
    lexeme_id     TEXT NOT NULL REFERENCES lexeme(id),
    lect          TEXT NOT NULL,
    claim         TEXT,
    claimed       INTEGER NOT NULL,
    attested      INTEGER NOT NULL,
    cells         INTEGER NOT NULL,
    tokens        INTEGER NOT NULL,
    elsewhere     INTEGER NOT NULL,
    utterance_id  INTEGER REFERENCES utterance(id),
    tier          TEXT NOT NULL,
    PRIMARY KEY (lexeme_id, lect));
-- A lexeme's meanings, best first: the register's gloss and senses (basis register), then
-- the glosses the corpus gives tokens it identifies as the lexeme (basis recorded), then
-- the translations of word-list units whose one word is the lexeme (basis wordlist).
CREATE TABLE lexeme_meaning (
    lexeme_id     TEXT NOT NULL REFERENCES lexeme(id),
    ord           INTEGER NOT NULL,
    gloss         TEXT NOT NULL,
    basis         TEXT NOT NULL,
    utterance_id  INTEGER REFERENCES utterance(id),
    lect          TEXT,
    tier          TEXT NOT NULL,
    PRIMARY KEY (lexeme_id, ord));
-- Where a lexeme was recorded: the attesting documents that hold tokens resolved to it.
CREATE TABLE lexeme_source (
    lexeme_id  TEXT PRIMARY KEY REFERENCES lexeme(id),
    documents  INTEGER NOT NULL,
    tokens     INTEGER NOT NULL,
    works      TEXT NOT NULL,      -- JSON list of work ids
    speakers   TEXT NOT NULL,      -- JSON list of speaker ids
    tier       TEXT NOT NULL);
-- One row for each recorded spelling in each lect (`lect` is empty where the utterance
-- has none). `predicted`: a cell or alternant of that lect builds it. `is_headword`: a
-- lexeme's headword or listed variant spells it. `resolved`: its tokens with a resolution.
CREATE TABLE shape (
    key          TEXT NOT NULL,
    lect         TEXT,
    occurrences  INTEGER NOT NULL,
    predicted    INTEGER NOT NULL,
    is_headword  INTEGER NOT NULL,
    resolved     INTEGER NOT NULL,
    tier         TEXT NOT NULL,
    UNIQUE (key, lect));
CREATE INDEX shape_key ON shape(key);
-- Every recorded spelling and every predicted form. `syllables` joins the syllables with
-- the segment marker. `hyphenated` is the one segmentation the cells and headwords give
-- the spelling (`hyphen_source` paradigm), or the root and suffixes that stripping the
-- model's suffixes gives a spelling they don't segment (`rules`), empty where they disagree.
CREATE TABLE syllabification (
    word           TEXT PRIMARY KEY,
    syllables      TEXT,
    hyphenated     TEXT,
    hyphen_source  TEXT,
    tier           TEXT NOT NULL);
-- Worked examples of the sound tables: `context` is rule or phoneme, `key` its id.
CREATE TABLE phon_example (
    context        TEXT NOT NULL,
    key            TEXT NOT NULL,
    word           TEXT NOT NULL,
    syllables      TEXT,
    phonemic       TEXT NOT NULL,
    phonetic       TEXT NOT NULL,
    rules_applied  TEXT NOT NULL,   -- JSON list of rule ids
    tier           TEXT NOT NULL,
    PRIMARY KEY (context, key, word));
-- An operator tested on an utterance: holds | refuted | ambiguous | unlinked. `reason`
-- says why it is unlinked: others (not exactly one other word), no_cell (the other
-- word's spelling fills no cell), beside (a word is present that leaves it undecided).
CREATE TABLE construction_verdict (
    id               INTEGER PRIMARY KEY,
    construction_id  TEXT NOT NULL,
    utterance_id     INTEGER NOT NULL REFERENCES utterance(id),
    test             TEXT NOT NULL,
    verdict          TEXT NOT NULL,
    reason           TEXT,
    head             TEXT,          -- the key of the word tested
    cells            TEXT,          -- JSON list of the cells its spelling fills
    tier             TEXT NOT NULL);
CREATE INDEX construction_verdict_unit ON construction_verdict(utterance_id);
-- An utterance with role analyses, held to the catalogue: matched (a construction its
-- predicate licenses has a role for every participant, in a marking the role allows),
-- unmatched, unanalysable or out_of_scope. `reason`: clauses, no_lexeme, no_cell (why it
-- can't be tried), no_licence, no_cover (why nothing matched).
CREATE TABLE construction_coverage (
    utterance_id     INTEGER PRIMARY KEY REFERENCES utterance(id),
    verdict          TEXT NOT NULL,
    construction_id  TEXT,
    predicate        TEXT,
    reason           TEXT,
    tier             TEXT NOT NULL);
CREATE INDEX construction_coverage_cx ON construction_coverage(construction_id);
-- A construction, a lexeme that licenses it, and a lect: unexamined, or unattested where
-- a person recorded a search. `utterances` counts those of the lect holding the lexeme.
CREATE TABLE construction_frame_cell (
    construction_id  TEXT NOT NULL,
    lexeme           TEXT NOT NULL,
    lect             TEXT NOT NULL,
    status           TEXT NOT NULL,
    utterances       INTEGER NOT NULL,
    author           TEXT,
    scope            TEXT,
    tier             TEXT NOT NULL,
    PRIMARY KEY (construction_id, lexeme, lect));
-- A recorded spelling no lexeme accounts for. `candidate`: a rule would build it were
-- its scope lifted (scope_candidate).
CREATE TABLE unaccounted_form (
    key         TEXT PRIMARY KEY,
    n           INTEGER NOT NULL,
    lects       TEXT NOT NULL,      -- JSON {lect: count}
    utterances  TEXT NOT NULL,      -- JSON list of up to two utterance ids
    candidate   INTEGER NOT NULL,
    tier        TEXT NOT NULL);
-- One row for each lexeme: its paradigm against the record. `evidence` is attested,
-- other_lect (recorded only where it has no cell), root_only (a recorded spelling
-- begins with its stem), absent, or untested (the stem is too short to look for).
CREATE TABLE lexeme_summary (
    lexeme_id  TEXT PRIMARY KEY REFERENCES lexeme(id),
    paradigm   TEXT,
    cells      INTEGER NOT NULL,
    built      INTEGER NOT NULL,
    attested   INTEGER NOT NULL,
    lects      TEXT NOT NULL,       -- JSON list of the lects it is attested in
    evidence   TEXT NOT NULL,
    root       TEXT,
    tier       TEXT NOT NULL);
"""


class DerivedError(ValueError):
    pass


def _settings(ctx: Context) -> dict:
    """The derived stage's settings, layered across the stores the audience reads."""
    try:
        doc = stage_config.composed(ctx, SETTINGS_REL, "derived-settings")
    except stage_config.SettingsError as e:
        raise DerivedError(str(e)) from None
    for section, body in doc.items():
        extra = {section} - set(SETTINGS) or set(body or {}) - SETTINGS[section]
        for (sec, key), known in NESTED.items():
            if not extra and sec == section and isinstance((body or {}).get(key), dict):
                extra = set(body[key]) - known
        if extra:
            raise DerivedError(f"{SETTINGS_REL}: {section}: the derived stage reads no "
                               f"setting called {', '.join(sorted(extra))}")
    return doc


class Work:
    """What several tables need: the settings, tiers, the matching key and the lexemes."""

    def __init__(self, ctx: Context):
        self.ctx, self.con, self.tiers = ctx, ctx.con, Tiers(ctx)
        self.cfg = _settings(ctx)
        self.rank = {s.tier: n for n, s in enumerate(ctx.sources)}
        self.cuts = Cuts(ctx.con)
        model = Model(ctx.con)
        files = model.files("orthography")
        self.brk = ""
        self.key = lambda w: str(w).lower()
        if files:
            pairs, rest = model.orthography(files[0])
            orth = Orth.make(pairs, (), rest["break_marker"], rest["segment_markers"])
            matcher = matcher_for(orth, rest["segment_markers"], rest["fold"])
            self.brk = rest["break_marker"]
            self.key = lambda w: form_key(matcher, str(w))
        self.model = model
        self.lexeme = {r[0]: r for r in self.con.execute(
            "SELECT id, headword, gloss, lect, tier FROM lexeme ORDER BY ord")}
        self.paradigm: dict[str, tuple] = {}
        for lid, name, stem in self.con.execute(
                "SELECT lexeme_id, paradigm, stem FROM lexeme_paradigm ORDER BY rowid"):
            self.paradigm.setdefault(lid, (name, stem))
        self.attestation: dict[str, list[tuple]] = defaultdict(list)   # lexeme -> (lect, cells, elsewhere, tier)

    def get(self, section: str, key: str, default=None):
        return (self.cfg.get(section) or {}).get(key, default)

    def lowest(self, tiers) -> str:
        return min(tiers, key=self.rank.__getitem__)

    def tier(self, inputs) -> str:
        """The tier of a row built from `inputs`: the input tier that sees them all, or,
        where none does, the audience's own, which reads everything in its database."""
        return self.tiers.combine(inputs) or self.ctx.audience


# --- a lexeme in each lect -------------------------------------------------------------------

def _attestation(w: Work) -> None:
    con = w.con
    claiming = set(w.get("attestation", "claiming") or [])
    withdrawing = set(w.get("attestation", "withdrawing") or [])
    rows: dict[tuple, dict] = {}

    def row(lexeme, lect):
        return rows.setdefault((lexeme, lect), {
            "claim": None, "claimed": 0, "cells": 0, "tokens": 0, "elsewhere": 0,
            "utterance": None, "tiers": {w.lexeme[lexeme][4]}})

    for lexeme, lect, status, tier in con.execute(
            "SELECT lexeme_id, lect, status, tier FROM lexeme_lect ORDER BY lexeme_id, lect"):
        r = row(lexeme, lect)
        r["claim"], r["claimed"] = status, (status in claiming) - (status in withdrawing)
        r["tiers"].add(tier)
    by_cell = {}
    for lexeme, slot, lect, status, tokens, elsewhere, utterance, tier in con.execute(
            "SELECT f.lexeme_id, f.slot, f.lect, a.status, a.tokens, a.elsewhere, a.utterance_id, "
            "a.tier FROM form f JOIN cell_attestation a ON a.form_id = f.id "
            "JOIN lexeme l ON l.id = f.lexeme_id "
            "WHERE a.status = 'attested' OR a.elsewhere > 0 ORDER BY f.id"):
        r = row(lexeme, lect)
        r["elsewhere"] += elsewhere
        if status == "attested":
            by_cell[(lexeme, slot, lect)] = (tokens, utterance, tier)
            r["cells"] += 1
            r["tokens"] += tokens
            r["utterance"] = r["utterance"] or utterance
            r["tiers"].add(tier)
    for lexeme, base, slot in con.execute(
            "SELECT lexeme_id, base_id, slot FROM lexeme_derivation "
            "WHERE base_id IS NOT NULL AND slot IS NOT NULL ORDER BY lexeme_id"):
        for (b, s, lect), (tokens, utterance, tier) in list(by_cell.items()):
            if (b, s) == (base, slot):
                r = row(lexeme, lect)
                r["cells"] += 1
                r["tokens"] += tokens
                r["utterance"] = r["utterance"] or utterance
                r["tiers"].add(tier)
    out = []
    for (lexeme, lect), r in rows.items():
        tier = w.tier(r["tiers"])
        w.attestation[lexeme].append((lect, r["cells"], r["elsewhere"], tier))
        out.append((lexeme, lect, r["claim"], r["claimed"], int(r["cells"] > 0), r["cells"],
                    r["tokens"], r["elsewhere"], r["utterance"], tier))
    con.executemany("INSERT INTO lexeme_attestation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", out)


# --- meanings and sources --------------------------------------------------------------------

def _meanings(w: Work) -> None:
    con, cap = w.con, w.get("meanings", "maximum")
    lists: dict[str, list[tuple]] = defaultdict(list)
    for lid, _, gloss, _, tier in w.lexeme.values():
        if gloss and gloss.strip():
            lists[lid].append((gloss.strip(), "register", None, None, tier))
    for lid, sense, tier in con.execute(
            "SELECT lexeme_id, sense, tier FROM lexeme_sense ORDER BY lexeme_id, ord"):
        if sense.strip():
            lists[lid].append((sense.strip(), "register", None, None, tier))
    recorded: dict[tuple, tuple] = {}
    for lid, gloss, uid, lect, tier in con.execute(
            "SELECT r.lexeme_id, t.lexeme_gloss, u.id, COALESCE(u.project_lect, u.lect), r.tier "
            "FROM token_resolution r JOIN token t ON t.id = r.token_id "
            "JOIN utterance u ON u.id = t.utterance_id "
            "WHERE r.method = 'glosser' AND t.lexeme_gloss IS NOT NULL ORDER BY t.id"):
        if gloss.strip() and lid in w.lexeme:
            recorded.setdefault((lid, gloss.strip()), (uid, lect, tier))
    for (lid, gloss), (uid, lect, tier) in sorted(recorded.items()):
        lists[lid].append((gloss, "recorded", uid, lect, tier))
    listed = w.get("meanings", "wordlist") or {}
    rules, methods = set(listed.get("rules") or []), listed.get("methods")
    longest = listed.get("maximum_length")
    for lid, gloss, uid, lect, tier, method, utier in con.execute(
            "SELECT r.lexeme_id, u.translation, u.id, COALESCE(u.project_lect, u.lect), r.tier, "
            "r.method, u.tier FROM token_resolution r JOIN token t ON t.id = r.token_id "
            "JOIN utterance u ON u.id = t.utterance_id JOIN document d ON d.id = u.document_id "
            "WHERE d.attests = 1 AND u.translation IS NOT NULL AND d.rule IN (%s) AND 1 = "
            "(SELECT count(*) FROM token x WHERE x.utterance_id = u.id AND x.status IS NULL) "
            "ORDER BY t.id" % ", ".join("?" * len(rules)), sorted(rules)) if rules else ():
        gloss = " ".join(gloss.split())
        if gloss and lid in w.lexeme and (methods is None or method in methods) and (
                longest is None or len(gloss) <= int(longest)):
            lists[lid].append((gloss, "wordlist", uid, lect, w.tier({tier, utier})))
    out = []
    for lid, glosses in lists.items():
        seen, n = set(), 0
        for gloss, basis, uid, lect, tier in glosses:
            if gloss.lower() in seen or (cap is not None and n >= int(cap)):
                continue
            seen.add(gloss.lower())
            out.append((lid, n, gloss, basis, uid, lect, tier))
            n += 1
    con.executemany("INSERT INTO lexeme_meaning VALUES (?, ?, ?, ?, ?, ?, ?)", out)


def _sources(w: Work) -> None:
    methods = w.get("sources", "methods")
    by: dict[str, dict] = {}
    for lid, method, doc, work, speaker, tier in w.con.execute(
            "SELECT r.lexeme_id, r.method, d.id, d.work, u.speaker_id, r.tier "
            "FROM token_resolution r JOIN token t ON t.id = r.token_id "
            "JOIN utterance u ON u.id = t.utterance_id JOIN document d ON d.id = u.document_id "
            "WHERE d.attests = 1 ORDER BY t.id"):
        if lid not in w.lexeme or (methods is not None and method not in methods):
            continue
        s = by.setdefault(lid, {"docs": set(), "n": 0, "works": set(), "speakers": set(),
                                "tiers": {w.lexeme[lid][4]}})
        s["docs"].add(doc)
        s["n"] += 1
        s["works"] |= {work} - {None}
        s["speakers"] |= {speaker} - {None}
        s["tiers"].add(tier)
    w.con.executemany("INSERT INTO lexeme_source VALUES (?, ?, ?, ?, ?, ?)", [
        (lid, len(s["docs"]), s["n"], json.dumps(sorted(s["works"])),
         json.dumps(sorted(s["speakers"])), w.tier(s["tiers"])) for lid, s in by.items()])


# --- shapes ----------------------------------------------------------------------------------

class Known:
    """The spellings the model accounts for, as matching keys."""

    def __init__(self, w: Work):
        con = w.con
        self.by_lect = {(lect, key) for lect, key in con.execute(
            "SELECT lect, key FROM form WHERE key IS NOT NULL UNION "
            "SELECT f.lect, a.key FROM form_alternant a JOIN form f ON f.id = a.form_id "
            "WHERE a.key IS NOT NULL")}
        self.built = {k for _, k in self.by_lect}
        self.words = {w.key(hw) for _, hw, *_ in w.lexeme.values() if hw}
        self.words |= {w.key(f) for (f,) in con.execute("SELECT form FROM lexeme_variant")}
        self.words.discard(None)
        self.stems = {w.key(stem.replace(" ", "")) for _, stem in w.paradigm.values() if stem} - {None}


def _shapes(w: Work, known: Known) -> None:
    by: dict[tuple, dict] = {}
    for key, lect, tier, n, resolved in w.con.execute(
            "SELECT t.key, COALESCE(u.project_lect, u.lect), t.tier, count(*), count(r.token_id) "
            "FROM token t JOIN utterance u ON u.id = t.utterance_id "
            "LEFT JOIN token_resolution r ON r.token_id = t.id "
            "WHERE t.status IS NULL AND t.key IS NOT NULL GROUP BY 1, 2, 3 ORDER BY 1, 2, 3"):
        s = by.setdefault((key, lect), {"n": 0, "resolved": 0, "tiers": set()})
        s["n"] += n
        s["resolved"] += resolved
        s["tiers"].add(tier)
    w.con.executemany("INSERT INTO shape VALUES (?, ?, ?, ?, ?, ?, ?)", [
        (key, lect, s["n"],
         int((lect, key) in known.by_lect if lect else key in known.built),
         int(key in known.words), s["resolved"], w.tier(s["tiers"]))
        for (key, lect), s in by.items()])


# --- syllables and boundaries ----------------------------------------------------------------

def _syllabifier(w: Work) -> Syllabifier | None:
    files = w.model.files("syllabifier")
    if not files:
        return None
    f = files[0]
    data = {s: [v for _, v, _ in w.model.records(f, s)] for s in ("digraphs", "vowels")}
    data["division"] = w.model.mapping(f, "division")
    return Syllabifier(data, w.brk)


def _syllabification(w: Work, syl: Syllabifier | None) -> dict[str, str | None]:
    con, marker = w.con, w.cuts.marker
    tiers: dict[str, set] = defaultdict(set)
    for word, tier in con.execute(
            "SELECT key, tier FROM token WHERE key IS NOT NULL GROUP BY 1, 2 UNION "
            "SELECT surface, tier FROM form WHERE surface IS NOT NULL GROUP BY 1, 2"):
        tiers[word].add(tier)
    # The shared register's cells and headwords decide first. One lect's own register
    # gives boundaries only to a spelling the shared register doesn't build.
    cuts: dict[str, set] = defaultdict(set)
    own: dict[str, set] = defaultdict(set)
    for surface, seg, lexeme in con.execute(
            "SELECT DISTINCT surface, segmented, lexeme_id FROM form WHERE segmented IS NOT NULL "
            "UNION SELECT DISTINCT a.surface, a.segmented, f.lexeme_id FROM form_alternant a "
            "JOIN form f ON f.id = a.form_id WHERE a.segmented IS NOT NULL"):
        shared = lexeme in w.lexeme and w.lexeme[lexeme][3] is None
        (cuts if shared else own)[surface].add(seg)
    heads = []
    for _, hw, _, lect, _ in w.lexeme.values():
        hw = (hw or "").strip().strip(marker).lower()
        key = w.key(hw) if hw else None
        if key:
            (own if lect else cuts)[key].add(hw)
            heads += [hw] if lect is None else []
    floor = int(w.get("boundaries", "minimum_stem", 1))
    for hw in heads:
        if marker in hw:
            stem = w.key(hw.rsplit(marker, 1)[0])
            if stem and len(stem) >= floor and stem in cuts:
                cuts[stem].add(stem)
    for surface, segs in own.items():
        if surface not in cuts:
            cuts[surface] = segs
    out, done = [], {}
    strip = _stripper(w)
    for word in sorted(tiers):
        parts = syl.syllables(word) if syl else []
        done[word] = marker.join(parts) or None
        seg = next(iter(cuts[word])) if len(cuts.get(word, ())) == 1 else None
        source = "paradigm" if seg else None
        if strip and not cuts.get(word):
            seg = strip(word)
            source = "rules" if seg else None
        out.append((word, done[word], seg, source, w.lowest(tiers[word])))
    con.executemany("INSERT INTO syllabification VALUES (?, ?, ?, ?, ?)", out)
    return done


def _stripper(w: Work):
    """A function that cuts a spelling into a root and the model's suffixes, longest suffix
    first from the right, or None where the store doesn't ask for it. The suffix table gives
    each suffix's own segmented form. Nothing is cut where the result would part the letters
    of one grapheme, or the spelling holds anything but letters."""
    cfg = w.get("boundaries", "rules")
    if cfg is None:
        return None
    keep = int(cfg.get("minimum_root") or 1)
    whole = {str(x).lower() for x in cfg.get("whole") or []}
    given = {str(k).lower(): str(v) for k, v in (cfg.get("given") or {}).items()}
    suffixes = sorted(((str(s).lower(), str(c)) for s, c in w.con.execute(
        "SELECT surface, canonical FROM suffix WHERE canonical IS NOT NULL ORDER BY file, ord")),
        key=lambda x: -len(x[0]))
    memo: dict[str, tuple | None] = {}

    def parse(bare: str) -> tuple | None:
        if bare not in memo:
            memo[bare] = None
            for surface, canonical in suffixes:
                rest = bare[:len(bare) - len(surface)]
                if bare.endswith(surface) and len(rest) >= keep:
                    root, chain = (None if rest in whole else parse(rest)) or (rest, ())
                    memo[bare] = (root, chain + (canonical,))
                    break
        return memo[bare]

    def strip(word: str) -> str | None:
        if word in given:
            return given[word] if given[word] != word else None
        found = parse(word) if word.isalpha() and word not in whole else None
        cut = found[0] + "".join(found[1]) if found else None
        return cut if cut and w.key(cut) == word else None

    return strip


# --- sound examples --------------------------------------------------------------------------

def _phonology_examples(w: Work, syl: Syllabifier | None, syllables: dict) -> None:
    con = w.con
    per_rule = int(w.get("phonology_examples", "per_rule", 0))
    per_phoneme = int(w.get("phonology_examples", "per_phoneme", 0))
    files = w.model.files("phonology")
    if not files or syl is None or not (per_rule or per_phoneme):
        return
    f = files[0]
    segments = {ph: {"type": t, "phonemic": a, "phonetic": b} for ph, t, a, b in con.execute(
        "SELECT phoneme, type, phonemic, phonetic FROM phon_segment WHERE file = ? ORDER BY ord", (f,))}
    resolutions = [(s, json.loads(before), to) for s, before, to in con.execute(
        "SELECT segment, followed_by, becomes FROM phon_resolution WHERE file = ? ORDER BY ord", (f,))]
    rules = [Rule(rid, tuple(json.loads(segs)), json.loads(becomes), default_on(default),
                  json.loads(env or "{}"))
             for rid, segs, becomes, default, env in con.execute(
                 "SELECT id, segments, becomes, default_value, environment FROM phon_rule "
                 "WHERE file = ? ORDER BY ord", (f,))]
    engine = Phonology(segments, resolutions, rules, syl,
                       w.model.mapping(f, "suprasegmentals").get("syllable_break") or "")
    marker = w.cuts.marker
    words: dict[str, str] = {}
    for _, hw, _, lect, tier in w.lexeme.values():
        if hw and lect is None and hw in syllables and not set(hw) & {marker, " "}:
            words[hw] = w.lowest({tier, words.get(hw, tier)})
    count: Counter = Counter()
    out = []

    def add(context, key, word, t):
        count[(context, key)] += 1
        out.append((context, key, word, syllables[word], f"/{t.phonemic}/", f"[{t.phonetic}]",
                    json.dumps(t.applied), words[word]))

    for word in sorted(words, key=lambda x: (len(x), x)):
        plain = engine.transcribe(word)
        if plain.unknown:
            continue
        for r in rules:
            if count[("rule", r.id)] < per_rule:
                t = engine.transcribe(word, {r.id: True})
                if r.id in t.applied:
                    add("rule", r.id, word, t)
        for ph in sorted(set(plain.segments)):
            if count[("phoneme", ph)] < per_phoneme:
                add("phoneme", ph, word, plain)
    con.executemany("INSERT INTO phon_example VALUES (?, ?, ?, ?, ?, ?, ?, ?)", out)


# --- constructions ---------------------------------------------------------------------------

def _pos_of(con) -> dict[str, list[str]]:
    out = defaultdict(list)
    for lid, pos in con.execute("SELECT lexeme_id, pos FROM lexeme_pos ORDER BY lexeme_id, ord"):
        out[lid].append(pos)
    return out


def _is(pos: list[str], want: dict | None) -> bool:
    """Whether a word's parts of speech answer an operator's `{pos: ...}`."""
    return any(p.startswith(str(x)) for p in pos for x in _aslist((want or {}).get("pos")))


def _aslist(v) -> list:
    return [] if v is None else list(v) if isinstance(v, (list, tuple)) else [v]


def _verdicts(w: Work) -> None:
    con = w.con
    ops = [(cid, json.loads(data), tier) for cid, data, tier in con.execute(
        "SELECT id, data, tier FROM construction WHERE section = 'operators' ORDER BY file, ord")]
    ops = [(cid, o, t) for cid, o, t in ops
           if (o.get("dependent") or {}).get("subclass") and (o.get("dependent") or {}).get("cell")]
    if not ops:
        return
    prop = w.get("constructions", "subclass")
    sub = dict(con.execute("SELECT lexeme_id, value FROM lexeme_property WHERE name = ?", (prop,)))
    pos = _pos_of(con)
    final: dict[str, set] = defaultdict(set)
    for slot, part in con.execute(
            "SELECT slot, part FROM slot_part p WHERE alt = 0 AND ord = (SELECT max(ord) FROM "
            "slot_part q WHERE q.slot_table = p.slot_table AND q.slot = p.slot AND q.alt = 0)"):
        final[slot].add(part)
    cells: dict[tuple, set] = defaultdict(set)
    utts: dict[int, list] = defaultdict(list)
    wanted = set()
    for uid, key, lid, ttier, utier in con.execute(
            "SELECT t.utterance_id, t.key, r.lexeme_id, r.tier, u.tier FROM token t "
            "JOIN token_resolution r ON r.token_id = t.id JOIN utterance u ON u.id = t.utterance_id "
            "ORDER BY t.id"):
        utts[uid].append((key, lid, {ttier, utier}))
        wanted.add(lid)
    for lid, key, slot in con.execute("SELECT lexeme_id, key, slot FROM form WHERE key IS NOT NULL"):
        if lid in wanted:
            cells[(lid, key)].add(slot)
    out = []
    for cid, o, otier in ops:
        dep, head = o["dependent"], o.get("head") or {}
        dep_cells = set(_aslist(dep["cell"]))
        want_cells, want_final = set(_aslist(head.get("cell"))), set(_aslist(head.get("final")))
        for uid, toks in utts.items():
            among = [t for t in toks if "words" not in o or _is(pos[t[1]], o["words"])]
            deps = [t for t in among if sub.get(t[1]) == dep["subclass"]
                    and cells[(t[1], t[0])] and cells[(t[1], t[0])] <= dep_cells]
            if not deps:
                continue
            others = [t for t in among if sub.get(t[1]) != dep["subclass"]]
            verdict, reason, h, got = "unlinked", None, None, set()
            if "undecided_beside" in o and any(_is(pos[t[1]], o["undecided_beside"]) for t in toks):
                reason = "beside"
            elif len(others) != 1:
                reason = "others"
            else:
                h, got = others[0], cells[(others[0][1], others[0][0])]
                ok = {c for c in got if (not want_cells or c in want_cells)
                      and (not want_final or final[c] & want_final)}
                if not got:
                    reason = "no_cell"
                else:
                    verdict = "holds" if ok == got else "ambiguous" if ok else "refuted"
            out.append((cid, uid, "operator", verdict, reason, h[0] if h else None,
                        json.dumps(sorted(got)) if got else None,
                        w.tier({otier} | deps[0][2] | (h[2] if h else set()))))
    con.executemany(
        "INSERT INTO construction_verdict (construction_id, utterance_id, test, verdict, reason, "
        "head, cells, tier) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", out)


@dataclass
class Part:
    """One analysed word of an utterance, as a construction may see it."""
    role: str | None         # the register's role its label names
    cell: str | None
    lexeme: str | None
    predicate: bool
    subordinate: bool
    tier: str


def _covers(row: dict, parts: list[Part], cases: dict, fixed: str | None) -> bool | None:
    """Whether a construction covers a clause: None where its licence isn't in play, else
    whether every core role that finds a word allows its marking, every required role
    finds one, and no participant is left over. Word order is never read."""
    lic = row.get("licence") or {}
    members = {str(m) for m in row.get(fixed or "") or []}
    preds = [p for p in parts if p.predicate]
    wanted = {str(c) for c in _aslist(lic.get("cell"))}
    if members and not members <= {p.lexeme for p in parts}:
        return None
    if lic.get("none"):
        if preds:
            return None
    elif lic.get("lexeme"):
        if not any(p.lexeme in map(str, _aslist(lic["lexeme"])) and (not wanted or p.cell in wanted)
                   for p in preds):
            return None
    elif wanted:
        if not any(p.cell in wanted for p in preds):
            return None
    elif not (lic.get("rule") and any(p.subordinate for p in parts)):
        return None
    left = [p for p in parts if p.role]
    for role in (r for r in row.get("roles") or [] if r.get("core")):
        if role.get("filler"):
            cells = {str(c) for c in _aslist(role.get("cell"))}
            there = (any(p.cell in cells for p in preds) if role["filler"] == "predicate"
                     else any(p.subordinate or p.predicate for p in parts))
            if role.get("required") and not there:
                return False
            continue
        want = str(role["lexeme"]) if role.get("lexeme") else None
        hit = next((p for p in left if (p.lexeme == want if want else
                                        role.get("macro") in ("any", p.role))), None)
        if hit is None:
            if role.get("required") and not (want and want in {p.lexeme for p in parts}):
                return False
            continue
        named = {str(a["slot"]) for a in role.get("marking") or []
                 if a.get("slot") and (not a.get("lexemes") or hit.lexeme in map(str, a["lexemes"]))}
        free = any(a.get("inherited") or a.get("slot_unmodelled") for a in role.get("marking") or [])
        mine = cases.get(hit.cell)
        if named and not free and hit.cell not in named and not any(
                mine is not None and n in cases and (cases[n] <= mine if cases[n] else not mine)
                for n in named):
            return False
        left.remove(hit)
    return not left


def _coverage(w: Work) -> None:
    con, cfg = w.con, w.get("constructions", "coverage")
    if cfg is None:
        return
    labels = {str(lb).upper(): str(rid) for rid, data in con.execute(
        "SELECT key, data FROM model_record WHERE format = 'role-register' AND section = 'roles' "
        "ORDER BY file, ord") for lb in json.loads(data).get("labels") or []}
    predicate = {str(x).upper() for x in cfg.get("predicate_roles") or []}
    subordinate = [str(x) for x in cfg.get("subordinate_cells") or []]
    adnominal = {str(x) for x in cfg.get("adnominal") or []}
    prefix = cfg.get("case_parts")
    cases: dict[str, set] = {name: set() for (name,) in con.execute("SELECT name FROM slot")}
    for slot, part in con.execute("SELECT slot, part FROM slot_part WHERE alt = 0") if prefix else ():
        if part.startswith(str(prefix)):
            cases[slot].add(part[len(str(prefix)):])
    rows = [(cid, json.loads(data), tier) for cid, data, tier in con.execute(
        "SELECT id, data, tier FROM construction WHERE section = 'constructions' ORDER BY file, ord")]
    units: dict[int, list[Part]] = defaultdict(list)
    for uid, slot, lexeme, role, tier in con.execute(
            "SELECT utterance_id, slot, lexeme, role, tier FROM role_analysis "
            "WHERE utterance_id IS NOT NULL ORDER BY id"):
        sub = any(fnmatch.fnmatchcase(slot or "", pat) for pat in subordinate)
        units[uid].append(Part(labels.get(role), slot, lexeme, role in predicate and not sub, sub, tier))
    out = []
    for uid, parts in units.items():
        preds = [p for p in parts if p.predicate]
        clauses = len(preds) + sum(p.subordinate for p in parts)
        head = next((p.lexeme for p in preds if p.lexeme), None)
        tiers, cid = {p.tier for p in parts}, None
        if preds and not head:
            verdict, reason = "unanalysable", "no_lexeme"
        elif any(p.role and not p.cell for p in parts):
            verdict, reason = "unanalysable", "no_cell"
        elif not clauses and not any(p.role for p in parts):
            verdict, reason = "out_of_scope", None
        elif clauses > 1:
            verdict, reason = "unanalysable", "clauses"
        else:
            named = {r.get("macro") for _, row, _ in rows
                     if head in map(str, _aslist((row.get("licence") or {}).get("lexeme")))
                     for r in row.get("roles") or []}
            parts = [p for p in parts if not (preds and p.role in adnominal - named)]
            verdict, reason = "unmatched", "no_licence"
            for rid, row, rtier in rows:
                covered = _covers(row, parts, cases, cfg.get("fixed"))
                if covered:
                    verdict, reason, cid = "matched", None, rid
                    tiers.add(rtier)
                    break
                reason = reason if covered is None else "no_cover"
        out.append((uid, verdict, cid, head, reason, w.tier(tiers)))
    con.executemany("INSERT INTO construction_coverage VALUES (?, ?, ?, ?, ?, ?)", out)


def _searches(ctx: Context) -> dict[tuple, tuple]:
    """(construction, lexeme, lect) -> (author, scope) for each search a person recorded."""
    out = {}
    for s in ctx.sources:
        f = s.path / SEARCHES_REL
        doc = yamlio.load_file(f) if f.is_file() else {}
        for r in (doc or {}).get("searches") or []:
            if r.get("status") != "unattested" or not all(
                    str(r.get(k) or "").strip() for k in ("author", "scope", "date")):
                raise DerivedError(f"{SEARCHES_REL}: a search record sets unattested and needs "
                                   f"an author, a scope and a date")
            out[(str(r.get("construction")), str(r.get("lexeme")), str(r.get("lect")))] = (
                str(r["author"]).strip(), str(r["scope"]).strip())
    return out


def _frame_cells(w: Work) -> None:
    con = w.con
    lects: dict[str, list] = defaultdict(list)      # of its cells, or else of the register's claims
    for lid, lect in con.execute("SELECT DISTINCT lexeme_id, lect FROM form ORDER BY 1, 2"):
        lects[lid].append(lect)
    claims: dict[str, list] = defaultdict(list)
    for lid, lect in con.execute("SELECT lexeme_id, lect FROM lexeme_lect ORDER BY 1, 2"):
        claims[lid].append(lect)
    held = {(lid, lect): n for lid, lect, n in con.execute(
        "SELECT r.lexeme_id, COALESCE(u.project_lect, u.lect), count(DISTINCT u.id) "
        "FROM token_resolution r JOIN token t ON t.id = r.token_id "
        "JOIN utterance u ON u.id = t.utterance_id GROUP BY 1, 2")}
    searches, out = _searches(w.ctx), {}
    for cid, licence, tier in con.execute(
            "SELECT id, licence, tier FROM construction WHERE section = 'constructions' "
            "AND licence IS NOT NULL ORDER BY file, ord"):
        lic = json.loads(licence)
        for lid in _aslist(lic.get("lexeme") if isinstance(lic, dict) else None):
            for lect in lects.get(str(lid)) or claims.get(str(lid), ()):
                out[(cid, str(lid), lect)] = (held.get((str(lid), lect), 0), tier)
    stray = sorted(set(searches) - set(out))
    if stray:
        raise DerivedError(f"{SEARCHES_REL}: {' / '.join(stray[0])} isn't a frame cell")
    con.executemany("INSERT INTO construction_frame_cell VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
        (*k, "unattested" if k in searches else "unexamined", n, *searches.get(k, (None, None)), tier)
        for k, (n, tier) in out.items()])


# --- spellings nothing accounts for ----------------------------------------------------------

def _unaccounted(w: Work, known: Known) -> None:
    con = w.con
    floor = int(w.get("unaccounted", "minimum_length", 1))
    rounds = int(w.get("unaccounted", "rounds", 0))
    keep = int(w.get("unaccounted", "minimum_root", 1))
    roots = known.built | known.words | known.stems
    suffixes = {str(s).lower() for (s,) in con.execute(
        "SELECT surface FROM suffix UNION SELECT suffix FROM rule WHERE suffix IS NOT NULL")}
    suffixes |= {str(s).lower() for s in w.get("unaccounted", "suffixes") or []}
    suffixes = sorted((s for s in suffixes if s and w.key(s)), key=lambda s: (-len(s), s))
    candidates = {k for (k,) in con.execute("SELECT DISTINCT key FROM scope_candidate")}

    def accounted(key: str) -> bool:
        frontier = {key}
        for _ in range(rounds):
            if frontier & roots:
                return True
            frontier = {t[:-len(s)] for t in frontier for s in suffixes
                        if len(t) - len(s) >= keep and t.endswith(s)}
        return bool(frontier & roots)

    by: dict[str, dict] = {}
    for key, lect, uid, tier in con.execute(
            "SELECT t.key, COALESCE(u.project_lect, u.lect), u.id, t.tier FROM token t "
            "JOIN utterance u ON u.id = t.utterance_id WHERE t.status IS NULL AND t.key IS NOT NULL "
            "AND t.id NOT IN (SELECT token_id FROM token_resolution) "
            "AND t.id NOT IN (SELECT token_id FROM token_claim) ORDER BY t.id"):
        s = by.setdefault(key, {"n": 0, "lects": Counter(), "utts": [], "tiers": set()})
        s["n"] += 1
        s["lects"][lect or ""] += 1
        s["tiers"].add(tier)
        if uid not in s["utts"] and len(s["utts"]) < MAX_CITED:
            s["utts"].append(uid)
    con.executemany("INSERT INTO unaccounted_form VALUES (?, ?, ?, ?, ?, ?)", [
        (key, s["n"], json.dumps(dict(sorted(s["lects"].items()))), json.dumps(s["utts"]),
         int(key in candidates), w.tier(s["tiers"]))
        for key, s in by.items() if len(key) >= floor and key not in roots and not accounted(key)])


# --- one row for each lexeme -----------------------------------------------------------------

def _summary(w: Work) -> None:
    con = w.con
    counts = {lid: (n, built, att) for lid, n, built, att in con.execute(
        "SELECT f.lexeme_id, count(*), count(f.surface), sum(a.status = 'attested') "
        "FROM form f JOIN cell_attestation a ON a.form_id = f.id GROUP BY 1")}
    floor = int(w.get("evidence", "minimum_root", 1))
    bare = set(w.get("evidence", "bare_root") or [])
    by_lect: dict[str | None, set] = defaultdict(set)
    for key, lect in con.execute(
            "SELECT DISTINCT t.key, COALESCE(u.project_lect, u.lect) FROM token t "
            "JOIN utterance u ON u.id = t.utterance_id WHERE t.status IS NULL AND t.key IS NOT NULL"):
        by_lect[lect].add(key)
        by_lect[None].add(key)
    ordered = {lect: sorted(keys) for lect, keys in by_lect.items()}
    out = []
    for lid, hw, _, lect, tier in w.lexeme.values():
        n, built, _ = counts.get(lid, (0, 0, 0))
        att = w.attestation.get(lid, [])
        name, stem = w.paradigm.get(lid, (None, None))
        root = w.key((stem or hw or "").replace(" ", "")) or None
        attested = sum(c for _, c, _, _ in att)
        if attested:
            evidence = "attested"
        elif any(e for _, _, e, _ in att):
            evidence = "other_lect"
        elif not root or len(root) < floor:
            evidence = "untested"
        else:
            keys = ordered.get(lect if lect else None, [])
            i, hits = bisect_left(keys, root), []
            while i < len(keys) and keys[i].startswith(root):
                hits.append(keys[i])
                i += 1
            if name not in bare:
                hits = [h for h in hits if h != root]
            evidence = "root_only" if hits else "absent"
        out.append((lid, name, n, built, attested, json.dumps(sorted(x for x, c, _, _ in att if c)),
                    evidence, root, w.tier({tier, *(t for *_, t in att)})))
    con.executemany("INSERT INTO lexeme_summary VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", out)


def run(ctx: Context) -> None:
    w = Work(ctx)
    known = Known(w)
    _attestation(w)
    _meanings(w)
    _sources(w)
    _shapes(w, known)
    syl = _syllabifier(w)
    syllables = _syllabification(w, syl)
    _phonology_examples(w, syl, syllables)
    _verdicts(w)
    _coverage(w)
    _frame_cells(w)
    _unaccounted(w, known)
    _summary(w)


STAGE = Stage("derived", SCHEMA, run)
