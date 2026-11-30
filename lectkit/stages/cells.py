"""The cells stage: every predicted form, built from the model tables.

Carries out knowledge/spec_workflow.md, "2. Paradigm", and features/cells_stage.feature.
The stage reads the tables the model stage wrote and no paradigm file. Each lect's own
inflection file (format lect-inflection) and each paradigm's generation file (format
generation-rules) is taken from the model tables and handed to its engine
(lectkit/gen_inflection.py, lectkit/gen_rules.py); the engines know no language. A cell's
tier combines the tiers of its lexeme and of every rule row that built it.
"""
from __future__ import annotations

import json
from typing import Iterable

from lectkit import gen_inflection, gen_rules, tiers as tiers_mod
from lectkit.generator import Cell, Form, GenError, Orth
from lectkit.hgrep import Orthography
from lectkit.matching import form_key
from lectkit.pipeline import Context, Stage

SCHEMA = """
-- One row for each lexeme, slot and lect. `surface` is empty where no rule builds the
-- cell; `reason` says why where a rule would have and a veto overruled it. `listed` marks
-- a form the model lists instead of building. A cell of a closed table has the table as
-- its host: `lexeme_id` is then the lect and the table's name, not a lexeme.
CREATE TABLE form (
    id         INTEGER PRIMARY KEY,
    lexeme_id  TEXT NOT NULL,
    slot       TEXT NOT NULL,
    lect       TEXT NOT NULL,
    surface    TEXT,
    segmented  TEXT,               -- the surface with the segment marker at every boundary
    key        TEXT,               -- lectkit/matching.py, under the lect's orthography
    reason     TEXT,
    listed     INTEGER NOT NULL DEFAULT 0,
    paradigm   TEXT,               -- the paradigm or template that built it
    tier       TEXT NOT NULL,
    UNIQUE (lexeme_id, slot, lect));
CREATE INDEX form_key ON form(lect, key);
CREATE INDEX form_surface ON form(surface);
-- The rule steps that built a form, in order. `alt` is 0 for the cell's own form and
-- 1 + n for its n-th alternant (form_alternant.ord = n).
CREATE TABLE form_step (
    form_id  INTEGER NOT NULL REFERENCES form(id),
    alt      INTEGER NOT NULL,
    pos      INTEGER NOT NULL,
    rule     TEXT NOT NULL,
    shape    TEXT NOT NULL,
    env      TEXT,                 -- the conditioning row that chose the shape
    tier     TEXT NOT NULL,
    PRIMARY KEY (form_id, alt, pos));
CREATE INDEX form_step_rule ON form_step(rule, shape);
-- Other shapes of the same cell. Never cells: a count of cells doesn't move for them.
CREATE TABLE form_alternant (
    form_id    INTEGER NOT NULL REFERENCES form(id),
    ord        INTEGER NOT NULL,
    surface    TEXT NOT NULL,
    segmented  TEXT,
    key        TEXT,
    tier       TEXT NOT NULL,
    PRIMARY KEY (form_id, ord));
CREATE INDEX form_alternant_key ON form_alternant(key);
-- What a rule would build on a cell it leaves empty, were its scope lifted. Vetoes
-- still hold. Never a cell.
CREATE TABLE scope_candidate (
    id       INTEGER PRIMARY KEY,
    form_id  INTEGER NOT NULL REFERENCES form(id),
    ord      INTEGER NOT NULL,
    surface  TEXT NOT NULL,
    key      TEXT,
    tier     TEXT NOT NULL);
CREATE INDEX scope_candidate_key ON scope_candidate(key);
CREATE TABLE scope_candidate_step (
    candidate_id  INTEGER NOT NULL REFERENCES scope_candidate(id),
    pos           INTEGER NOT NULL,
    rule          TEXT NOT NULL,
    shape         TEXT NOT NULL,
    env           TEXT,
    tier          TEXT NOT NULL,
    PRIMARY KEY (candidate_id, pos));
-- What each paradigm's generation file makes of a lexeme before any cell is built: the
-- stem its cells stand on, its inflection class (or, where the paradigm has no classes,
-- the key of how the stem ends), the subtype, and the kinds of word it is. `built` is 0
-- for a lexeme that is a form of another lexeme, which has no cells of its own.
CREATE TABLE lexeme_paradigm (
    lexeme_id  TEXT NOT NULL,
    paradigm   TEXT NOT NULL,
    stem       TEXT,
    class      TEXT,
    subtype    TEXT,
    kinds      TEXT NOT NULL,      -- JSON list
    built      INTEGER NOT NULL,
    tier       TEXT NOT NULL,
    PRIMARY KEY (lexeme_id, paradigm));
-- What the stage built: forms, empty, alternants, candidates, and `closed`, the cells
-- not built because their inputs sit in tiers closed to each other.
CREATE TABLE cells_summary (
    key    TEXT PRIMARY KEY,
    value  INTEGER NOT NULL,
    tier   TEXT NOT NULL);
"""

BATCH = 20000


class Tiers:
    """The tier of a result: the one input tier whose readers may see every input."""

    def __init__(self, ctx: Context):
        ids = [s.tier for s in ctx.sources]
        reg = ctx.register
        self.sees = {t: {t} | (tiers_mod._closure(reg.tiers, t) if reg and t in reg.tiers
                               else set(ids[:n])) for n, t in enumerate(ids)}
        self.base = ids[0]
        self._memo: dict[frozenset, str | None] = {}

    def combine(self, inputs: Iterable[str]) -> str | None:
        key = frozenset(inputs)
        if key not in self._memo:
            self._memo[key] = next((t for t in key if key <= self.sees[t]), None)
        return self._memo[key]


def _tiers(t) -> tuple:
    """A step's tier or tiers, as a tuple."""
    return t if isinstance(t, tuple) else (t,)


class Writer:
    def __init__(self, ctx: Context):
        self.con, self.tiers = ctx.con, Tiers(ctx)
        self.rows: dict[str, list[tuple]] = {t: [] for t in (
            "form", "form_step", "form_alternant", "scope_candidate", "scope_candidate_step",
            "lexeme_paradigm")}
        self.seen: set[tuple[str, str, str]] = set()
        self.next_form = self.next_cand = 1
        self.only = ctx.lexemes            # the lexemes asked for, or None for every one
        self.count = {"forms": 0, "empty": 0, "alternants": 0, "candidates": 0, "closed": 0}

    def wants(self, lexeme: str) -> bool:
        """Whether this build was asked for the lexeme's cells. An engine may skip the work
        of one it wasn't; a cell that reaches `add` for one is left out all the same."""
        return self.only is None or lexeme in self.only

    def add(self, cell: Cell, orth: Orth, spelling: Orthography) -> None:
        ident = (cell.lexeme, cell.slot, cell.lect)
        if ident in self.seen or not self.wants(cell.lexeme):
            return
        steps = cell.form.steps if cell.form else ()
        tier = self.tiers.combine([*cell.tiers, *(t for s in steps for t in _tiers(s[3]))])
        if tier is None:
            self.count["closed"] += 1
            return
        self.seen.add(ident)
        fid, self.next_form = self.next_form, self.next_form + 1
        surface = cell.form.surface(orth) if cell.form else None
        self.count["forms" if cell.form else "empty"] += 1
        self.rows["form"].append((
            fid, cell.lexeme, cell.slot, cell.lect, surface,
            cell.form.segmented(orth) if cell.form else None,
            form_key(spelling, surface) if cell.form else None, cell.reason, int(cell.listed),
            cell.paradigm, tier))
        self._steps(fid, 0, steps, tier)
        for n, alt in enumerate(cell.alternants):
            s = alt.surface(orth)
            self.rows["form_alternant"].append(
                (fid, n, s, alt.segmented(orth), form_key(spelling, s), tier))
            if alt.steps != steps:
                self._steps(fid, 1 + n, alt.steps, tier)
            self.count["alternants"] += 1
        for n, cand in enumerate(cell.candidates):
            cid, self.next_cand = self.next_cand, self.next_cand + 1
            s = cand.surface(orth)
            self.rows["scope_candidate"].append((cid, fid, n, s, form_key(spelling, s), tier))
            self.rows["scope_candidate_step"] += [
                (cid, p, st[0], st[1], st[2], self.tiers.combine(_tiers(st[3])) or tier)
                for p, st in enumerate(cand.steps)]
            self.count["candidates"] += 1
        if len(self.rows["form"]) >= BATCH:
            self.flush()

    def lexeme(self, lexeme: str, paradigm: str, stem: str, cls: str | None,
               subtype: str | None, kinds: list[str], built: bool, tiers: Iterable[str]) -> None:
        """What a paradigm makes of a lexeme. Left out where its tiers are closed to each
        other, as its cells are."""
        tier = self.tiers.combine(tiers)
        if tier is not None and self.wants(lexeme):
            self.rows["lexeme_paradigm"].append(
                (lexeme, paradigm, stem, cls, subtype, json.dumps(kinds), int(built), tier))

    def _steps(self, fid: int, alt: int, steps: tuple, tier: str) -> None:
        self.rows["form_step"] += [
            (fid, alt, p, st[0], st[1], st[2], self.tiers.combine(_tiers(st[3])) or tier)
            for p, st in enumerate(steps)]

    def flush(self) -> None:
        for table, rows in self.rows.items():
            if rows:
                marks = ", ".join("?" * len(rows[0]))
                self.con.executemany(f'INSERT INTO "{table}" VALUES ({marks})', rows)
                rows.clear()

    def finish(self) -> None:
        self.flush()
        self.con.executemany("INSERT INTO cells_summary VALUES (?, ?, ?)",
                             [(k, v, self.tiers.base) for k, v in self.count.items()])


# --- reading the model tables ------------------------------------------------------------

class Model:
    def __init__(self, con):
        self.con = con

    def files(self, fmt: str) -> list[str]:
        return [r[0] for r in self.con.execute(
            "SELECT DISTINCT path FROM model_file WHERE format = ? ORDER BY path", (fmt,))]

    def records(self, file: str, section: str) -> list[tuple[str | None, object, str]]:
        """(key, value, tier) for each record of a file's section, in the file's order:
        from model_record, or from the table that holds whole rows of the section."""
        for sql in ("SELECT key, data, tier FROM model_record WHERE file = ? AND section = ? "
                    "ORDER BY ord",
                    "SELECT NULL, data, tier FROM continuation WHERE file = ? AND section = ? "
                    "ORDER BY ord"):
            rows = [(k, json.loads(d), t) for k, d, t in self.con.execute(sql, (file, section))]
            if rows:
                break
        return rows

    def value(self, file: str, section: str):
        """A section that holds one value."""
        rows = self.records(file, section)
        return rows[0][1] if rows else None

    def mapping(self, file: str, section: str) -> dict:
        return {k: v for k, v, _ in self.records(file, section)}

    def lexemes(self, where: str, arg: str) -> list[dict]:
        """Lexemes as {id, headword, tier, pos: [...], props: {field: [values]}, and the
        variant lists under the names of the fields that hold them}."""
        out = {r[0]: {"id": r[0], "headword": r[1], "tier": r[2], "pos": [], "props": {}}
               for r in self.con.execute(
                   f"SELECT id, headword, tier FROM lexeme WHERE {where} = ? ORDER BY ord", (arg,))}
        for lid, pos in self.con.execute(
                f"SELECT p.lexeme_id, p.pos FROM lexeme_pos p JOIN lexeme l ON l.id = p.lexeme_id "
                f"WHERE l.{where} = ? ORDER BY p.lexeme_id, p.ord", (arg,)):
            out[lid]["pos"].append(pos)
        for lid, name, value in self.con.execute(
                f"SELECT p.lexeme_id, p.name, p.value FROM lexeme_property p "
                f"JOIN lexeme l ON l.id = p.lexeme_id WHERE l.{where} = ? "
                f"ORDER BY p.lexeme_id, p.name, p.ord", (arg,)):
            out[lid]["props"].setdefault(name, []).append(value)
        for lid, kind, form in self.con.execute(
                f"SELECT v.lexeme_id, v.kind, v.form FROM lexeme_variant v "
                f"JOIN lexeme l ON l.id = v.lexeme_id WHERE l.{where} = ? "
                f"ORDER BY v.lexeme_id, v.kind, v.ord", (arg,)):
            out[lid].setdefault(kind, []).append(form)
        for lid, status in self.con.execute(
                f"SELECT d.lexeme_id, d.status FROM lexeme_derivation d "
                f"JOIN lexeme l ON l.id = d.lexeme_id WHERE l.{where} = ?", (arg,)):
            out[lid]["derived"] = status or ""
        return list(out.values())


    def file_tier(self, file: str) -> str:
        """The tier of the lowest store that holds the file."""
        return self.con.execute("SELECT tier FROM model_file WHERE path = ? ORDER BY rowid",
                                (file,)).fetchone()[0]

    def slots(self, table: str) -> list[dict]:
        """The slots of a slot table in order, each with its row's fields and its tier."""
        return [{**json.loads(d), "tier": t} for d, t in self.con.execute(
            "SELECT data, tier FROM slot WHERE slot_table = ? ORDER BY ord", (table,))]

    def lects(self, field: str | None, value) -> list[str]:
        """The lects of the register, in order, whose row has `value` in `field`."""
        return [lid for lid, d in self.con.execute("SELECT id, data FROM lect ORDER BY ord")
                if field is None or json.loads(d).get(field) == value]

    def class_table(self, file: str) -> dict[tuple, dict]:
        """{(class, subtype): {cell: [(shape, tier), ...]}} for a file of class rows."""
        out: dict[tuple, dict] = {}
        for cls, sub, cell, shape, tier in self.con.execute(
                "SELECT class, subtype, slot, suffix, tier FROM rule WHERE file = ? ORDER BY id",
                (file,)):
            out.setdefault((cls, sub), {}).setdefault(cell, []).append((shape, tier))
        return out

    def rule_rows(self, file: str, section: str) -> list[tuple[str, dict, str]]:
        """(headword, row, tier) for each row a list holds about one lexeme."""
        return [(h, json.loads(d), t) for h, d, t in self.con.execute(
            "SELECT headword, data, tier FROM rule_row WHERE file = ? AND section = ? "
            "ORDER BY ord", (file, section))]

    def table_cells(self, file: str, section: str) -> list[tuple[str, str]]:
        """(lexeme, cell) for each cell of a closed table that a lexeme fills, in order."""
        return [(lid, cell) for lid, cell in self.con.execute(
            "SELECT c.filled_by, c.cell FROM closed_paradigm_cell c JOIN closed_paradigm p "
            "ON p.file = c.file AND p.section = c.section AND p.family = c.family "
            "WHERE c.file = ? AND c.section = ? AND c.filled_by IS NOT NULL "
            "ORDER BY p.ord, c.ord", (file, section))]

    def orthography(self, file: str) -> tuple[list[tuple[str, str | None]], dict]:
        """A file of the orthography format: (grapheme, kind) pairs, and its other fields."""
        pairs = [(g, k) for g, k in self.con.execute(
            "SELECT grapheme, kind FROM grapheme WHERE file = ? ORDER BY ord", (file,))]
        return pairs, {"break_marker": self.value(file, "break_marker") or "",
                       "segment_markers": [v for _, v, _ in self.records(file, "segment_markers")],
                       "fold": self.mapping(file, "fold")}

    matcher = staticmethod(lambda orth, markers=(), fold=None: matcher_for(orth, markers, fold))
    feats = staticmethod(lambda lx: feats_of(lx))


def matcher_for(orth: Orth, markers: Iterable[str] = (), fold: dict | None = None) -> Orthography:
    """The orthography as the matching key reads it (lectkit/matching.py, form_key)."""
    fold = fold or {}
    return (Orthography(
        list(orth.graphemes), orth.break_marker, list(dict.fromkeys([orth.marker, *markers])),
        bool(fold.get("case", True)), bool(fold.get("marks", True))))


def feats_of(lx: dict) -> dict:
    """A lexeme's fields as the features a row can be conditioned on."""
    feats: dict = {}
    for name, values in lx["props"].items():
        v = values[0] if len(values) == 1 else values
        if name == "features" and isinstance(v, str):
            feats.update(json.loads(v))
        else:
            feats[name] = v
    feats["pos"] = ", ".join(lx["pos"])
    return feats


# --- one lect's own inflection file ------------------------------------------------------

def _lect_orth(model: Model, lect: str) -> Orth:
    """The lect's graphemes and vowels, from its own sound file (format lect-phonology)."""
    for f in model.files("lect-phonology"):
        if model.value(f, "lect") == lect:
            o = model.mapping(f, "orthography")
            vowels = [str(v) for _, v, _ in model.records(f, "vowels")]
            return Orth.make([(str(g), None) for g in o.get("graphemes") or []], vowels)
    raise GenError(f"lect {lect}: no sound file names its graphemes")


def _store_fold(model: Model) -> dict:
    """The fold the store's orthography file sets, which the join keys its tokens under
    (lectkit/stages/join.py, _keyer), so a lect's cells meet its tokens on the same key.
    A store with no orthography file keeps the default fold."""
    files = model.files("orthography")
    return model.orthography(files[0])[1]["fold"] if files else {}


def _lect_matcher(model: Model, orth: Orth) -> Orthography:
    return matcher_for(orth, (), _store_fold(model))


def _run_inflection(model: Model, out: Writer, file: str) -> None:
    lect = model.value(file, "lect")
    orth = _lect_orth(model, lect)
    matcher = _lect_matcher(model, orth)
    engine = gen_inflection.Inflection(
        lect, [(v, t) for _, v, t in model.records(file, "slots")],
        [(v, t) for _, v, t in model.records(file, "templates")], orth)
    words = []
    for lx in model.lexemes("lect", lect):
        if not out.wants(lx["id"]):
            continue
        feats = feats_of(lx)
        stem = str(feats.get("stem") or lx["headword"])
        words.append(gen_inflection.Host(lx["id"], Form(orth.split(stem)), feats, lx["tier"]))
        cls = feats.get("class")
        out.lexeme(lx["id"], lect, stem, None if cls is None else str(cls), None,
                   sorted(lx["pos"]), True, [lx["tier"]])
    for cell in engine.cells(words):
        out.add(cell, orth, matcher)


def matchers(con) -> tuple[dict[str, Orthography], dict[str, Orthography]]:
    """The orthography each built form's key was computed under: by the name of the paradigm
    whose generation file built it, and by lect for the forms of a lect's own inflection
    file. A reader that keys a written word to compare it with `form.key` uses these."""
    model = Model(con)
    by_paradigm = {gen_rules.name_of(model, f): gen_rules.orthography(model, f)[1]
                   for f in model.files("generation-rules")}
    by_lect = {}
    for f in model.files("lect-inflection"):
        lect = model.value(f, "lect")
        by_lect[lect] = _lect_matcher(model, _lect_orth(model, lect))
    return by_paradigm, by_lect


def run(ctx: Context) -> None:
    model, out = Model(ctx.con), Writer(ctx)
    for file in model.files("lect-inflection"):
        _run_inflection(model, out, file)
    for file in model.files("generation-rules"):
        gen_rules.run(model, out, file)
    out.finish()


STAGE = Stage("cells", SCHEMA, run)
