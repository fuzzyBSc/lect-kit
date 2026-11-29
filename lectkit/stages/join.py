"""The join stage: which lexeme each corpus token is, and what the record says of each cell.

Carries out knowledge/spec_workflow.md, "3. The join", and features/join_stage.feature. It
reads the corpus, model and cell tables and writes its own. Tokens and cells meet on the
matching key, within the token's lect where the lect has cells for it. A token resolves, in
this order of authority: by an identification the corpus carries; by a spelling only one
lexeme builds; by the corpus's own cuts of a spelling several lexemes build; and, where the
corpus never cuts it, by the reading with fewest boundaries, marked as a default. The
methods are recorded, so a consumer can count only the grounds it trusts.

A store turns further grounds on in .lectkit/join.yaml (format `join-settings`). Each reads
one habit of its transcribers or one field of its catalogue, and the store names the method
it is recorded under. The kit holds the mechanisms and none of the habits:

    closed_classes  parts of speech whose one lexeme holds a spelling against open-class
                    lexemes that build it too
    twins           [{from: [document rules], to: [document rules]}]: an identification on a
                    unit of a `from` document is carried to the token of the same spelling in
                    the `to` unit at the same source and second, where both hold the spelling
                    the same number of times
    restored        [{method, mark, append: [endings], pos: [parts of speech]}]: a token
                    with the mark is read with an ending restored, where that names one
                    lexeme of a listed part of speech
    case            {method}: in a document that writes a capital after the first word of a
                    line, a lower-case token is no lexeme with a capitalised headword, and a
                    capitalised one after the first word is one
    loose_break     {method}: a spelling nothing builds is asked again with the break marker
                    left out of both sides
    uncertain       {method, pattern, readings: {stretch: [spellings]}, arms}: a stretch of
                    a written word the pattern finds stands for any of its spellings. With
                    `arms` (the mark the transcribers write between several hearings of one
                    word), each hearing of such a token is read the same way: the token
                    resolves where its hearings and their readings name one lexeme between
                    them, under `alternation` where the hearings alone did, else under the
                    setting's method; a reading that names another lexeme leaves it open
    homographs      {method}: a spelling that lexemes of one headword build is never settled
                    between them by the corpus's cuts or by fewest boundaries. Where the
                    corpus's identifications of the spelling name one of them, it is that
                    one, under the setting's method; otherwise the token stays open
    wordlist_gloss  {rules, most, stop, strip: [{ending, longer}], stem, shortest}: in a unit
                    of one word in a document of one of `rules` (word lists, whose translation
                    is the recorder's gloss of the word), a token the corpus doesn't identify attests
                    no cell where that gloss shares no word with any sense of its lexeme:
                    the gloss names another word spelled the same. A gloss of more than
                    `most` words is a translation of a phrase and names nothing. Words are
                    compared lower-cased, less those in `stop` or shorter than `shortest`,
                    with an `ending` taken off a word `longer` than that, and cut to `stem`
                    letters. Such a cell is unexamined with why `contested` unless another
                    token attests it
    constructions   {method, lexemes, cells}: the catalogue field that lists the lexemes of
                    a fixed expression, and the role field that lists the cells another word
                    of the utterance must be in
    sequences       {positions: {first, inner, last}, impossible: [[kind, kind]], reason}:
                    the model's sequence list (format `phoneme-sequences`) each pair of a
                    predicted form is held to, the kinds of sound whose unlisted pair makes
                    the cell impossible, and the reason written on the cell, a format with
                    {first}, {second} and {position}. Any other unlisted pair leaves the
                    cell unexamined with why `unevidenced`
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from lectkit import stage_config, yamlio
from lectkit.generator import DEFAULT_SEGMENT_MARKER, Orth
from lectkit.matching import form_key
from lectkit.pipeline import Context, Stage
from lectkit.stages.cells import Model, Tiers, matcher_for

VERDICTS_REL = ".lectkit/cell_verdicts.yaml"
CONFIG_REL = ".lectkit/join.yaml"
PERSON_STATUSES = ("unattested", "impossible")
MAX_CITED = 3
SETTINGS = ("closed_classes", "twins", "restored", "case", "loose_break", "uncertain",
            "constructions", "sequences", "homographs", "wordlist_gloss")

SCHEMA = """
-- The lexeme a token is a form of, and the ground it was settled on: glosser (an
-- identification the corpus carries), unique_surface, alternation (several hearings, one
-- lexeme), closed_class (one claimant is of a part of speech the store says holds its
-- spelling), segmentation (the corpus's own cuts chose), default (fewest boundaries; a
-- prior, not evidence). `rivals` is how many lexemes build the spelling.
CREATE TABLE token_resolution (
    token_id   INTEGER PRIMARY KEY REFERENCES token(id),
    lexeme_id  TEXT NOT NULL,
    method     TEXT NOT NULL,
    rivals     INTEGER NOT NULL,
    tier       TEXT NOT NULL);
CREATE INDEX token_resolution_lexeme ON token_resolution(lexeme_id);
-- The cells that build the spelling of a token no ground settled.
CREATE TABLE token_claim (
    token_id  INTEGER NOT NULL REFERENCES token(id),
    form_id   INTEGER NOT NULL REFERENCES form(id),
    tier      TEXT NOT NULL,
    PRIMARY KEY (token_id, form_id));
-- What the record says of each cell: attested | impossible | not_predicted | unexamined,
-- and unattested only where a person's recorded verdict says so. `why` says how an
-- attestation was chosen between cells (segmentation | default), or why a cell stays
-- unexamined (contested | ambiguous: some token spells it; unevidenced: its form holds a
-- sequence of sounds nothing shows). `tokens` counts the attesting tokens
-- in the cell's lect, `elsewhere` those of the same lexeme and spelling in another lect
-- or in none.
CREATE TABLE cell_attestation (
    form_id       INTEGER PRIMARY KEY REFERENCES form(id),
    status        TEXT NOT NULL,
    why           TEXT,
    utterance_id  INTEGER REFERENCES utterance(id),
    alternant     INTEGER,             -- form_alternant.ord, where that shape was recorded
    tokens        INTEGER NOT NULL DEFAULT 0,
    elsewhere     INTEGER NOT NULL DEFAULT 0,
    reason        TEXT,
    tier          TEXT NOT NULL);
CREATE INDEX cell_attestation_status ON cell_attestation(status);
-- The utterances that attest a cell, best first.
CREATE TABLE cell_utterance (
    form_id       INTEGER NOT NULL REFERENCES form(id),
    ord           INTEGER NOT NULL,
    utterance_id  INTEGER NOT NULL REFERENCES utterance(id),
    tokens        INTEGER NOT NULL,
    tier          TEXT NOT NULL,
    PRIMARY KEY (form_id, ord));
"""


class JoinError(ValueError):
    pass


@dataclass(frozen=True)
class Claim:
    """A cell, or an alternant of it, that builds a key."""
    form: int
    lexeme: str
    slot: str
    lect: str
    cuts: frozenset
    alt: int | None
    tier: str


class Cuts:
    """Where a written or segmented form puts its boundaries, as offsets in the unmarked
    spelling, and how far a reading is from the corpus's own cuts."""

    def __init__(self, con):
        rows = dict(con.execute(
            "SELECT section, group_concat(data, char(10)) FROM model_record "
            "WHERE format = 'orthography' AND section IN ('break_marker', 'segment_markers') "
            "GROUP BY section"))
        self.brk = json.loads(rows["break_marker"]) if rows.get("break_marker") else ""
        marks = [json.loads(m) for m in rows.get("segment_markers", "").split("\n") if m]
        self.marker = next((m for m in marks if m and m != self.brk), DEFAULT_SEGMENT_MARKER)
        self.guides: dict[str, Counter] = defaultdict(Counter)

    def of(self, written: str) -> frozenset:
        text = written.replace(self.brk, "") if self.brk else written
        out, at = [], 0
        for piece in text.split(self.marker)[:-1]:
            at += len(piece)
            if at:
                out.append(at)
        return frozenset(out)

    def score(self, key: str, cuts: frozenset) -> int:
        guides = self.guides.get(key)
        return sum(n * len(cuts ^ g) for g, n in guides.items()) if guides else len(cuts)

    def best(self, key: str, options: dict) -> tuple[object, str] | None:
        """The one option whose nearest cut beats every other's, with the ground it won on."""
        ranked = sorted((min(self.score(key, c) for c in cuts), str(o), o)
                        for o, cuts in options.items())
        if len(ranked) > 1 and ranked[0][0] == ranked[1][0]:
            return None
        return ranked[0][2], "segmentation" if self.guides.get(key) else "default"


class Register:
    """Lexeme ids as the corpus may name them: the id, an id it was merged from, an id in
    another work, or a headword with a gloss."""

    def __init__(self, con, cuts: Cuts):
        self.cuts = cuts
        self.tier = dict(con.execute("SELECT id, tier FROM lexeme"))
        self.lect = dict(con.execute("SELECT id, lect FROM lexeme WHERE lect IS NOT NULL"))
        self.pos = defaultdict(set)
        for lid, pos in con.execute("SELECT lexeme_id, pos FROM lexeme_pos"):
            self.pos[lid].add(pos)
        self.alias = dict(con.execute(
            "SELECT value, lexeme_id FROM lexeme_property WHERE name = 'merged_from'"))
        self.by_ref, self.by_head, self.by_variant = (defaultdict(list) for _ in range(3))
        self.head, self.gloss = {}, defaultdict(set)
        for lid, ref in con.execute("SELECT lexeme_id, ref FROM lexeme_work WHERE ref IS NOT NULL"):
            self.by_ref[ref].append(lid)
        for lid, hw, gloss in con.execute("SELECT id, headword, gloss FROM lexeme"):
            self.head[lid] = self._plain(hw)
            self.by_head[self.head[lid]].append(lid)
            self.gloss[lid] |= self._senses(gloss)
        for lid, sense in con.execute("SELECT lexeme_id, sense FROM lexeme_sense"):
            self.gloss[lid] |= self._senses(sense)
        for lid, form in con.execute("SELECT lexeme_id, form FROM lexeme_variant"):
            self.by_variant[self._plain(form)].append(lid)

    def _plain(self, written: str | None) -> str:
        w = (written or "").strip().lower().replace(self.cuts.marker, "")
        return w.replace(self.cuts.brk, "") if self.cuts.brk else w

    @staticmethod
    def _senses(text: str | None) -> set[str]:
        norm = lambda s: " ".join(re.sub(r"[\W_]+", " ", s.lower()).split())   # noqa: E731
        return {norm(p) for p in [text or "", *re.split(r"[,;/]", text or "")]} - {""}

    def resolve(self, ident: str, headword: str | None, gloss: str | None, lect: str | None
                ) -> str | None:
        """The lexeme an identification names: an id it was merged into, the id itself, the
        headword with the gloss, the id in another work, the headword alone, a variant."""
        if ident in self.alias:
            return self.alias[ident]
        if ident in self.tier:
            return ident
        head, senses = self._plain(headword), self._senses(gloss)
        mine = lambda cs: [c for c in cs if self.lect.get(c) in (None, lect)]   # noqa: E731
        heads, refs = mine(self.by_head.get(head, [])), mine(self.by_ref.get(ident, []))
        for found in ([c for c in heads if senses & self.gloss[c]],
                      [c for c in refs if self.head[c] == head and senses & self.gloss[c]],
                      [c for c in refs if self.head[c] == head], refs, heads,
                      mine(self.by_variant.get(head, []))):
            if len(found) == 1:
                return found[0]
        return None


def _claims(con, cuts: Cuts, shared: set) -> tuple[dict, dict]:
    """Claims by lect and key, and by key alone for the lexemes of the shared register: a
    lexeme of one lect's own register is matched only by tokens of that lect."""
    by_lect, by_key = defaultdict(list), defaultdict(list)
    for fid, lexeme, slot, lect, key, seg, tier, alt in con.execute(
            "SELECT id, lexeme_id, slot, lect, key, segmented, tier, NULL FROM form "
            "WHERE key IS NOT NULL UNION ALL "
            "SELECT f.id, f.lexeme_id, f.slot, f.lect, a.key, a.segmented, f.tier, a.ord "
            "FROM form_alternant a JOIN form f ON f.id = a.form_id WHERE a.key IS NOT NULL"):
        c = Claim(fid, lexeme, slot, lect, cuts.of(seg or ""), alt, tier)
        by_lect[(lect, key)].append(c)
        if lexeme in shared:
            by_key[key].append(c)
    return by_lect, by_key


def _verdicts(ctx: Context) -> list[tuple]:
    """(lexeme, slot, lect, status, note, tier) for each verdict a person recorded."""
    out = []
    for s in ctx.sources:
        f = s.path / VERDICTS_REL
        doc = yamlio.load_file(f) if f.is_file() else {}
        for v in (doc or {}).get("verdicts") or []:
            if v.get("status") not in PERSON_STATUSES or not str(v.get("note") or "").strip():
                raise JoinError(f"{VERDICTS_REL}: a verdict needs a status of "
                                f"{' or '.join(PERSON_STATUSES)} and a note saying who looked")
            out.append((v["lexeme"], v["slot"], v["lect"], v["status"], str(v["note"]).strip(), s.tier))
    return out


def _unlisted(con, cfg: dict, tokens: list, heads: dict) -> list[tuple]:
    """(form, ruled out, reason) for each predicted form holding a pair of sounds that the
    model's list for the pair's place, the lexeme's headword and every recorded word lack.
    A recorded word never licenses a pair of the kinds the store rules out. Only the shared
    register's lexemes are tested: one lect's own register has its own sounds."""
    kinds = dict(con.execute("SELECT grapheme, kind FROM grapheme"))
    rx = re.compile("|".join(re.escape(g) for g in sorted(kinds, key=lambda g: (-len(g), g))))
    memo: dict[str, list] = {}

    def pairs(word: str) -> list:
        if word not in memo:
            gs = rx.findall(word)
            memo[word] = list(zip(gs, gs[1:]))
        return memo[word]

    ruled = {tuple(p) for p in cfg.get("impossible") or []}
    bad = lambda p: (kinds[p[0]], kinds[p[1]]) in ruled             # noqa: E731
    listed: dict[str, set] = defaultdict(set)
    for position, first, second in con.execute("SELECT position, first, second FROM phon_sequence"):
        listed[position].add((first, second))
    where = cfg.get("positions") or {}
    first, inner, last = (where.get(k) for k in ("first", "inner", "last"))
    seen = {p for t in tokens for p in pairs(t.key) if not bad(p)}
    anywhere = seen | (listed[first] & listed[inner] & listed[last])
    own: dict[str, set] = {}
    out = []
    for form, lexeme, key in con.execute(
            "SELECT f.id, f.lexeme_id, f.key FROM form f JOIN lexeme x ON x.id = f.lexeme_id "
            "WHERE f.key IS NOT NULL AND x.lect IS NULL ORDER BY f.id"):
        found = pairs(key)
        if lexeme not in own:
            own[lexeme] = anywhere | set(pairs(heads.get(lexeme, "")))
        if own[lexeme].issuperset(found):
            continue
        for n, p in enumerate(found):
            position = first if n == 0 else last if n == len(found) - 1 else inner
            if p not in listed[position] and p not in own[lexeme]:
                out.append((form, bad(p), str(cfg.get("reason") or "{first} {second}").format(
                    first=p[0], second=p[1], position=position)))
                break
    return out


def _config(ctx: Context) -> dict:
    """The join's settings, layered across the stores the audience reads."""
    try:
        cfg = stage_config.composed(ctx, CONFIG_REL, "join-settings")
    except stage_config.SettingsError as e:
        raise JoinError(str(e)) from None
    for name in cfg:
        if name not in SETTINGS:
            raise JoinError(f"{CONFIG_REL}: the join reads no setting {name!r}")
    return cfg


def _keyer(con):
    """The matching key of a spelling the join itself makes, under the store's orthography."""
    model = Model(con)
    files = model.files("orthography")
    if not files:
        raise JoinError(f"{CONFIG_REL}: reading a word another way needs the orthography file")
    pairs, rest = model.orthography(files[0])
    orth = Orth.make(pairs, (), rest["break_marker"], rest["segment_markers"])
    matcher = matcher_for(orth, rest["segment_markers"], rest["fold"])
    return lambda w: form_key(matcher, w)


@dataclass
class Tok:
    """A token and what the join has made of it so far."""
    id: int
    written: str
    key: str
    keys: list
    tier: str
    uid: int
    lect: str | None
    attests: int
    translated: int
    ord: int
    mark: str | None
    doc: int
    scope: dict = field(default_factory=dict)       # key -> the claims asked for it
    union: set = field(default_factory=set)         # every lexeme that builds a key of it
    lexeme: str | None = None
    method: str | None = None

    def candidates(self) -> set:
        return {self.lexeme} if self.lexeme else self.union

    def slots(self) -> frozenset:
        """The cells its spelling could be, of its lexeme where that is settled."""
        return frozenset(c.slot for c in self.scope[self.key]
                         if not self.lexeme or c.lexeme == self.lexeme)


class Index:
    """The claims, and how a token of a lect reaches them: its own lect's where the lect
    builds any of its keys, else the shared register's in every lect."""

    def __init__(self, con, cuts: Cuts, shared: set):
        self.by_lect, self.by_key = _claims(con, cuts, shared)
        self.brk = cuts.brk
        self._loose: tuple[dict, dict] | None = None

    @staticmethod
    def _reach(by_lect: dict, by_key: dict, lect: str | None, keys: list) -> dict:
        own = bool(lect) and any(by_lect.get((lect, k)) for k in keys)
        return {k: by_lect.get((lect, k), []) if own else by_key.get(k, []) for k in keys}

    def reach(self, lect: str | None, keys: list) -> dict:
        return self._reach(self.by_lect, self.by_key, lect, keys)

    def loose(self, lect: str | None, keys: list) -> list:
        """The claims on a key once the break marker is left out of both sides."""
        if self._loose is None:
            by_lect, by_key = defaultdict(list), defaultdict(list)
            for (cl, k), cs in self.by_lect.items():
                by_lect[(cl, k.replace(self.brk, ""))] += cs
            for k, cs in self.by_key.items():
                by_key[k.replace(self.brk, "")] += cs
            self._loose = by_lect, by_key
        keys = [k.replace(self.brk, "") for k in keys]
        return [c for cs in self._reach(*self._loose, lect, keys).values() for c in cs]


def _twins(con, pairs: list, idents: dict) -> dict:
    """{token: lexeme} carried from the same spelling in a twin unit: the two units share a
    source and a whole second, and hold the spelling the same number of times."""
    if not pairs:
        return {}
    lines: dict = defaultdict(lambda: {"from": [], "to": []})
    for rule, source, second, key, tid in con.execute(
            "SELECT d.rule, c.source, c.seconds, t.key, t.id FROM token t "
            "JOIN utterance u ON u.id = t.utterance_id JOIN document d ON d.id = u.document_id "
            "JOIN citation c ON c.utterance_id = u.id WHERE t.status IS NULL "
            "AND c.source IS NOT NULL AND c.seconds IS NOT NULL ORDER BY u.id, t.ord, t.id"):
        for n, pair in enumerate(pairs):
            for side in ("from", "to"):
                if rule in (pair.get(side) or ()):
                    lines[(n, source, second, key)][side].append(tid)
    found: dict[int, set] = defaultdict(set)
    for sides in lines.values():
        if len(sides["from"]) == len(sides["to"]):
            for a, b in zip(sides["from"], sides["to"]):
                if idents.get(a):
                    found[b].add(idents[a])
    return {t: next(iter(ls)) for t, ls in found.items() if len(ls) == 1 and t not in idents}


def _readings(written: str, rx: re.Pattern, table: dict, edges: str) -> list[str]:
    """Every spelling a word may stand for, where stretches of it mark an uncertain sound.
    None where it has no such stretch, one the table doesn't list, or is all one stretch."""
    word = written.strip(edges)
    runs = list(rx.finditer(word))
    if not runs or any(m.group(0) not in table or m.group(0) == word for m in runs):
        return []
    out, at = [""], 0
    for m in runs:
        out = [o + word[at:m.start()] + str(r) for o in out for r in table[m.group(0)]]
        at = m.end()
    return [o + word[at:] for o in out]


def _arms(written: str, sep: str, stem_marker: str) -> list[str]:
    """The hearings a token heard several ways records, as the corpus reads them: a later
    hearing with no stem marker of its own is a bare ending on the first one's stem."""
    parts = [p for p in re.split(re.escape(sep) + "+", written) if p]
    if len(parts) < 2:
        return []
    left = parts[0]
    cut = left.rfind(stem_marker) if stem_marker else 0
    stem = left[:cut + len(stem_marker)] if cut > 0 else ""
    return [left] + [stem + p if stem and stem_marker not in p else p for p in parts[1:]]


class Glosses:
    """Whether a word list's gloss of a token names another word than its lexeme."""

    def __init__(self, con, cfg: dict):
        self.cfg = cfg
        self.rules = set(cfg.get("rules") or [])
        self.stop = {str(w).lower() for w in cfg.get("stop") or []}
        self.strip = [(str(r.get("ending") or ""), int(r.get("longer") or 0))
                      for r in cfg.get("strip") or [] if isinstance(r, dict) and r.get("ending")]
        self.units = {uid: (rule, text) for uid, rule, text in con.execute(
            "SELECT u.id, d.rule, u.translation FROM utterance u JOIN document d ON d.id = u.document_id "
            "WHERE u.translation IS NOT NULL AND (SELECT count(*) FROM token t WHERE t.utterance_id = u.id) = 1")}
        self.senses: dict[str, set] = defaultdict(set)
        for lid, text in con.execute("SELECT id, gloss FROM lexeme UNION ALL "
                                     "SELECT lexeme_id, sense FROM lexeme_sense"):
            self.senses[lid] |= self.words(text)

    def words(self, text: str | None) -> set:
        out = set()
        for w in re.findall(r"[^\W\d_]+", (text or "").lower()):
            if len(w) < int(self.cfg.get("shortest") or 1) or w in self.stop:
                continue
            for ending, longer in self.strip:
                if len(w) > longer and w.endswith(ending):
                    w = w[:-len(ending)]
                    break
            out.add(w[:int(self.cfg["stem"])] if self.cfg.get("stem") else w)
        return out

    def other(self, uid: int, lexeme: str) -> bool:
        rule, text = self.units.get(uid, (None, None))
        if rule not in self.rules:
            return False
        theirs, mine = self.words(text), self.senses.get(lexeme, set())
        most = int(self.cfg.get("most") or 0)
        if not theirs or not mine or (most and len(theirs) > most):
            return False
        return not theirs & mine


def _expressions(con, cfg: dict) -> tuple[list, list]:
    """The catalogue's fixed expressions as (lexemes, None), and those that need a cell as
    (lexemes, cells)."""
    fixed, celled = [], []
    for (data,) in con.execute("SELECT data FROM construction ORDER BY file, ord"):
        row = json.loads(data)
        members = frozenset(str(m) for m in row.get(cfg.get("lexemes") or "") or [])
        cells: set = set()
        for role in row.get("roles") or []:
            c = role.get(cfg.get("cells") or "") or []
            cells.update([c] if isinstance(c, str) else c)
        if len(members) > 1:
            fixed.append((members, None))
        if members and cells:
            celled.append((members, frozenset(str(c) for c in cells)))
    return fixed, celled


def _settle(utterances: dict, rules: list, method: str) -> None:
    """Resolve a token open between lexemes to the one an expression holds, where every
    other lexeme of the expression is a candidate of another token of the utterance and,
    for an expression that needs a cell, another token can only be one of its cells. Word
    order is never read."""
    wanted = set().union(*(members for members, _ in rules))
    for toks in utterances.values():
        won = {}
        for t in toks:
            if t.lexeme or len(t.union) < 2 or not t.union & wanted:
                continue
            others = [o for o in toks if o is not t]
            picks = set()
            for members, cells in rules:
                hit = t.union & members
                if len(hit) == 1 and all(any(m in o.candidates() for o in others)
                                         for m in members - hit) and (
                        cells is None or any(o.slots() and o.slots() <= cells for o in others)):
                    picks |= hit
            if len(picks) == 1:
                won[t.id] = next(iter(picks))
        for t in toks:
            if t.id in won:
                t.lexeme, t.method = won[t.id], method


def run(ctx: Context) -> None:
    con, tiers, cuts = ctx.con, Tiers(ctx), Cuts(ctx.con)
    cfg = _config(ctx)
    register = Register(con, cuts)
    index = Index(con, cuts, set(register.tier) - set(register.lect))
    closed = set(cfg.get("closed_classes") or [])
    restored, case, loose = cfg.get("restored") or [], cfg.get("case"), cfg.get("loose_break")
    uncertain, catalogue = cfg.get("uncertain"), cfg.get("constructions")
    siblings, guard = cfg.get("homographs"), cfg.get("wordlist_gloss")
    glosses = Glosses(con, guard) if guard else None
    key_of = _keyer(con) if restored or uncertain else None
    stretch = re.compile(uncertain["pattern"]) if uncertain else None
    said: dict[str, set] = defaultdict(set)          # key -> the lexemes the corpus names for it
    roles = {(u, k): slot for u, k, slot in con.execute(
        "SELECT utterance_id, key, slot FROM role_analysis WHERE slot IS NOT NULL")}
    tokens = [Tok(tid, written, key, list(dict.fromkeys([key, *(json.loads(alts) if alts else [])])),
                  *rest)
              for tid, written, key, alts, *rest in con.execute(
        "SELECT t.id, t.written, t.key, t.alternates, t.tier, u.id, "
        "COALESCE(u.project_lect, u.lect), d.attests, u.translation IS NOT NULL, t.ord, t.mark, "
        "d.id FROM token t JOIN utterance u ON u.id = t.utterance_id "
        "JOIN document d ON d.id = u.document_id WHERE t.status IS NULL ORDER BY t.id")]
    for t in tokens:
        if cuts.marker in t.written and len(register._plain(t.written)) == len(register._plain(t.key)):
            cuts.guides[t.key][cuts.of(t.written.strip(cuts.marker))] += 1

    idents = {}
    for tid, key, ident, ident_form, ident_gloss, lect in con.execute(
            "SELECT t.id, t.key, t.lexeme, t.lexeme_form, t.lexeme_gloss, "
            "COALESCE(u.project_lect, u.lect) FROM token t JOIN utterance u ON u.id = t.utterance_id "
            "WHERE t.status IS NULL AND t.lexeme IS NOT NULL ORDER BY t.id"):
        idents[tid] = register.resolve(ident, ident_form, ident_gloss, lect)
        said[key].add(idents[tid])
    carried = _twins(con, cfg.get("twins") or [], idents)
    proper = {lid for lid, hw in con.execute("SELECT id, headword FROM lexeme") if hw[:1].isupper()}
    capitalising = {t.doc for t in tokens if t.ord > 0 and t.written[:1].isupper()} if case else set()

    def held(lexemes: set, key: str) -> str | None:
        """The one closed-class lexeme that holds a spelling against the others."""
        special = [x for x in lexemes if register.pos[x] & closed]
        if len(lexemes) > 1 and len(special) == 1 and (
                len({register.head.get(x) for x in lexemes}) == 1
                or (said[key] and said[key] <= set(special))):
            return special[0]
        return None

    def restore(t: Tok) -> tuple[str | None, str | None]:
        """A marked token read with an ending restored."""
        for r in restored:
            found = set()
            for ending in (r.get("append") or []) if t.mark == r["mark"] and len(t.keys) == 1 else []:
                full = key_of(t.key + str(ending))
                lexemes = {c.lexeme for c in index.reach(t.lect, [full])[full]}
                one = next(iter(lexemes)) if len(lexemes) == 1 else held(lexemes, full)
                if one and register.pos[one] & set(r.get("pos") or register.pos[one]):
                    found.add(one)
            if len(found) == 1:
                return next(iter(found)), r["method"]
        return None, None

    def by_case(t: Tok, lexemes: set) -> str | None:
        """The one claimant the document's capitals leave."""
        first = next(c for c in t.written if c.isalpha())
        keep = ([x for x in lexemes if x not in proper] if first.islower()
                else [x for x in lexemes if x in proper] if t.ord > 0 else [])
        return keep[0] if len(keep) == 1 else None

    for t in tokens:
        key = t.key
        t.scope = index.reach(t.lect, t.keys)
        lexemes = {k: {c.lexeme for c in cs} for k, cs in t.scope.items()}
        t.union = set().union(*lexemes.values())
        t.lexeme = idents.get(t.id) or carried.get(t.id)
        t.method = "glosser" if t.lexeme else None
        if not t.lexeme and restored:
            t.lexeme, t.method = restore(t)
        if not t.lexeme and len(lexemes[key]) > 1 and t.doc in capitalising:
            t.lexeme = by_case(t, lexemes[key])
            t.method = case["method"] if t.lexeme else None
        if not t.lexeme and held(lexemes[key], key):
            t.lexeme, t.method = held(lexemes[key], key), "closed_class"
        heard = set(t.union)
        if not t.lexeme and len(t.keys) > 1 and uncertain and uncertain.get("arms"):
            for arm in _arms(t.written, str(uncertain["arms"]), cuts.marker):
                for k in filter(None, map(key_of, _readings(
                        arm, stretch, uncertain.get("readings") or {}, cuts.marker + cuts.brk))):
                    exact = {c.lexeme for c in index.reach(t.lect, [k])[k]}
                    heard |= exact or {c.lexeme for c in (index.loose(t.lect, [k]) if loose else ())}
        if not t.lexeme and len(heard) == 1 and heard != t.union:
            t.lexeme, t.method = next(iter(heard)), uncertain["method"]
        elif not t.lexeme and len(t.union) == 1 and heard == t.union:
            t.lexeme = next(iter(t.union))
            t.method = "alternation" if len(t.keys) > 1 else "unique_surface"
        elif not t.lexeme and len(lexemes[key]) > 1:
            options = defaultdict(list)
            for c in t.scope[key]:
                options[c.lexeme].append(c.cuts)
            t.lexeme, t.method = cuts.best(key, options) or (None, None)
            same = {x for x in lexemes[key] if register.head.get(x) == register.head.get(t.lexeme)}
            if siblings and t.lexeme and len(same) > 1:
                named = said[key] & same
                t.lexeme, t.method = (next(iter(named)), siblings["method"]) if len(named) == 1 else (None, None)
        answered = set()
        if not t.union and not t.lexeme and loose:
            claims = index.loose(t.lect, t.keys)
            answered = {c.lexeme for c in claims}
            if len(answered) == 1:
                t.lexeme, t.method, t.scope = next(iter(answered)), loose["method"], {key: claims}
        if not t.union and not t.lexeme and not answered and uncertain and len(t.keys) == 1:
            found = set()
            for k in filter(None, map(key_of, _readings(
                    t.written, stretch, uncertain.get("readings") or {}, cuts.marker + cuts.brk))):
                exact = {c.lexeme for c in index.reach(t.lect, [k])[k]}
                found |= exact or {c.lexeme for c in (index.loose(t.lect, [k]) if loose else ())}
            if len(found) == 1:
                t.lexeme, t.method = next(iter(found)), uncertain["method"]
    if catalogue:
        utterances = defaultdict(list)
        for t in tokens:
            utterances[t.uid].append(t)
        for rules in _expressions(con, catalogue):
            _settle(utterances, rules, catalogue["method"])

    resolved, claimed = [], []
    cited: dict[int, list] = defaultdict(list)        # form -> (rank, utterance, alternant, why)
    elsewhere: Counter = Counter()
    open_: dict[int, str] = {}                        # form -> contested | ambiguous
    for t in tokens:
        lexeme, lect, key = t.lexeme, t.lect, t.key
        mine = [c for cs in t.scope.values() for c in cs if c.lexeme == lexeme]
        if not lexeme:
            for c in {c.form: c for cs in t.scope.values() for c in cs}.values():
                tier = tiers.combine([t.tier, c.tier])
                if tier:
                    claimed.append((t.id, c.form, tier))
                    open_.setdefault(c.form, "contested")
            continue
        tier = tiers.combine([t.tier, mine[0].tier if mine else register.tier[lexeme]])
        if tier:
            resolved.append((t.id, lexeme, t.method, max(len(t.union), 1), tier))
        if not t.attests or not tier:
            continue
        if glosses and t.method != "glosser" and glosses.other(t.uid, lexeme):
            for c in mine:
                if c.lect == lect:
                    open_.setdefault(c.form, "contested")
            continue
        for c in {c.form for k in t.keys for c in index.by_key.get(k, ())
                  if c.lexeme == lexeme and c.lect != lect}:
            elsewhere[c] += 1
        cells = [c for c in mine if c.lect == lect]
        cells = [c for c in cells if c.alt is None] or cells
        named = [c for c in cells if c.slot == roles.get((t.uid, key))]
        cells, why = named or cells, None
        if len({c.form for c in cells}) > 1:
            options = defaultdict(list)
            for c in cells:
                options[c.form].append(c.cuts)
            won = cuts.best(key, options)
            if won is None:
                for c in cells:
                    open_[c.form] = "ambiguous"
                continue
            cells, why = [c for c in cells if c.form == won[0]], won[1]
        for c in cells[:1]:
            cited[c.form].append(((-int(t.method == "glosser"), -t.translated, t.uid), t.uid, c.alt, why))

    con.executemany("INSERT INTO token_resolution VALUES (?, ?, ?, ?, ?)", resolved)
    con.executemany("INSERT INTO token_claim VALUES (?, ?, ?)", claimed)
    con.execute(
        "INSERT INTO cell_attestation (form_id, status, reason, tier) "
        "SELECT id, CASE WHEN surface IS NOT NULL THEN 'unexamined' "
        "WHEN reason IS NOT NULL THEN 'impossible' ELSE 'not_predicted' END, reason, tier FROM form")
    con.executemany("UPDATE cell_attestation SET elsewhere = ? WHERE form_id = ?",
                    [(n, f) for f, n in elsewhere.items()])
    con.executemany("UPDATE cell_attestation SET why = ? WHERE form_id = ? AND status = 'unexamined'",
                    [(w, f) for f, w in open_.items() if f not in cited])
    for form, ruled_out, reason in _unlisted(con, cfg["sequences"], tokens, register.head) \
            if cfg.get("sequences") else ():
        con.execute("UPDATE cell_attestation SET status = ?, why = COALESCE(why, ?), reason = ? "
                    "WHERE form_id = ? AND status = 'unexamined'",
                    ("impossible" if ruled_out else "unexamined",
                     None if ruled_out else "unevidenced", reason, form))
    utt_tier = dict(con.execute("SELECT id, tier FROM utterance"))
    form_tier = dict(con.execute("SELECT id, tier FROM form"))
    for lexeme, slot, lect, status, note, vtier in _verdicts(ctx):
        for (form,) in con.execute("SELECT id FROM form WHERE lexeme_id = ? AND slot = ? AND lect = ?",
                                   (lexeme, slot, lect)).fetchall():
            con.execute("UPDATE cell_attestation SET status = ?, reason = ?, why = NULL, tier = ? "
                        "WHERE form_id = ?",
                        (status, note, tiers.combine([form_tier[form], vtier]) or vtier, form))
    for form, hits in cited.items():
        hits.sort(key=lambda h: h[0])
        _, uid, alt, why = hits[0]
        tier = tiers.combine([form_tier[form], utt_tier[uid]])
        if tier is None:
            continue
        con.execute("UPDATE cell_attestation SET status = 'attested', why = ?, utterance_id = ?, "
                    "alternant = ?, tokens = ?, reason = NULL, tier = ? WHERE form_id = ?",
                    (why, uid, alt, len(hits), tier, form))
        per = Counter(h[1] for h in hits)
        con.executemany("INSERT INTO cell_utterance VALUES (?, ?, ?, ?, ?)",
                        [(form, n, u, per[u], tier)
                         for n, u in enumerate(list(dict.fromkeys(h[1] for h in hits))[:MAX_CITED])])


STAGE = Stage("join", SCHEMA, run)
