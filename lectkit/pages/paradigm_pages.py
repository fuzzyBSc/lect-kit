"""The paradigm pages (features/page_paradigm_pages.feature).

One page for each paradigm: the list of its lexemes, and for the lexeme a reader chooses,
its cells by slot and lect, each marked with what the record shows. The page carries the
list; a lexeme's cells are a JSON file in a folder the page owns, fetched by the page's
script (lectkit/assets/paradigm_page.js) when the lexeme is chosen.

The module holds no paradigm. A page's wording file names it:

    paradigm     the paradigm's name in lexeme_paradigm and form
    slot_table   the slot list whose order and groups the tables follow
    folder       the folder the lexemes' files go in
    kind         `paradigm`, for a page `pages()` should find by its wording file alone
    labels       the words the script shows. Needed: search, all, count ({n}), slot_heading,
                 empty, utterances, steps, load_failed ({word}). Optional: gloss_heading,
                 lect_filter, class_filter, stem, class, pos, lects, lect_recorded, meanings,
                 alternants, alternant_recorded, alternant_shown ({form}), tokens ({n}),
                 elsewhere ({n}), listed, env ({env}), no_shape, close, not_found ({word}),
                 group_count ({n}), group_recorded ({n}), hyphens (the switch that shows a
                 form with its segment marks; with it each build carries both spellings),
                 and for the wording's notes: subclass, subclass_filter, exception, pairs,
                 pair_other, mechanism ({mechanism}), merged ({items}), merged_item
                 ({word}, {gloss}), closed_heading ({family}), closed_stem ({stem}),
                 closed_intro, closed_gap
    notes        what the model says of a lexeme beside its cells: its subclass, pairs,
                 exception labels, the lexemes it stands for, a closed table it fills a
                 cell of, and the lect flagged where it departs (lectkit/pages/paradigm_notes.py)
    intro        paragraphs shown until a lexeme is chosen
    legend       paragraphs under the tables; `totals` is a sentence filled with counts:
                 {lexemes}, {cells}, and for each status {S}, {S_pct}, {S_plain} (no why),
                 {S_noted} (with a why) and their _pct
    groups       {group: heading, or {heading, collapse, hide_empty, sort: label}}
    slots        {slot: label, or {label, gloss, group}}. A gloss says {gloss} where the
                 lexeme's own gloss goes
    hide_slots   name patterns of slots that are not shown
    pos, not_pos the parts of speech a listed lexeme has one of, and has none of
    other_group  the group of a slot the slot table lacks and nothing else places
    compose      how a slot with no label takes one from the labelled slots its name joins:
                 {separator, join, cut: [...], alternatives, fallback, group}
    gloss_cut    characters at which a lexeme's gloss is cut for {gloss}; gloss_lower
    statuses     {status: {mark, note}}; whys {why: {mark, note}}
    evidence     {lexeme_summary.evidence: {badge, heading, text}}
    bases        {lexeme_meaning.basis: label}; claims {lexeme_attestation.claim: label}
    lect_codes   {lect: short name}; lect_column, a pattern over {name} and {code}
    class_labels {class: short name}; class_pattern over {class}; subtype_pattern over
                 {subtype}; subtype_skip, subtypes not shown
    rule_labels  {rule: label}
    columns      `claimed`: a lexeme's columns are the lects it is claimed or recorded in

A recorded unit (a recorded cell's utterances, the utterance a meaning rests on) is shown
by the guide pages' citation block (guide_blocks.Blocks.cited), under the store's
render/guides.yaml: a lexeme's file carries each block as the page would print it (`u`),
speakers' names behind the same reveal, and the script inserts it as it is. The word a cell
cites is marked inside the block by the block's own hook (`hits`). A unit the
citing-block checks don't accept is left out and counted, and a recorded cell left with
none is shown as the join's `unexamined`.

Where the store marks the words of the lect (render/words.yaml), each form in a lexeme's
file carries its syllables as that marking gives them, and the script sets `lang` and
`data-syl` on the element it draws the form in, so the site's sound, read-aloud and braille
read a drawn form as they read a printed one. The page then says so (`data-lectkit-drawn`).
"""
from __future__ import annotations

import fnmatch
import json
import re
from collections import Counter
from html import escape
from pathlib import Path

from lectkit import guide_checks, guide_extras, guide_pages, words, yamlio
from lectkit.guide_blocks import Blocks, cited_css, on_page, places
from lectkit.pages.paradigm_notes import Notes
from lectkit.site import PAGES_REL, Page, PageContext, RenderError, one_line

ASSETS = Path(__file__).resolve().parent.parent / "assets"
NAMES = ("verb-conjugation", "noun-declension")
KIND = "paradigm"
RECORDED = "attested"           # the join stage's word for a cell the record holds
UNCREDITED = "unexamined"       # and for a cell with a form that the record isn't credited with
NEEDED = ("search", "all", "count", "slot_heading", "empty", "utterances", "steps", "load_failed")
_SAFE = set("abcdefghijklmnopqrstuvwxyz0123456789-_")
_MARKS = str.maketrans("", "", "`")
_HOLE = re.compile(r"\{(\w+)\}")
DRAWN = "data-lectkit-drawn"         # lectkit/sound.py looks for it

# The tokens that bear out a cell in one of its utterances: those of the cell's key, or of
# the key of one of its other shapes.
HITS = """
SELECT cu.form_id, cu.utterance_id, t.written
  FROM cell_utterance cu JOIN form f ON f.id = cu.form_id
  JOIN token t ON t.utterance_id = cu.utterance_id
 WHERE f.paradigm = ? AND (t.key = f.key OR t.key IN
       (SELECT a.key FROM form_alternant a WHERE a.form_id = f.id))
 ORDER BY cu.form_id, cu.utterance_id, t.ord
"""


HELD_BACK = "recorded units the citing-block checks hold back"
UNCREDITED_COUNT = "recorded cells shown as not recorded: no unit the citing-block checks accept"


def _plain(value: object) -> str:
    return one_line(str(value if value is not None else "").translate(_MARKS))


def _as_list(v) -> list:
    return [] if v is None else list(v) if isinstance(v, (list, tuple)) else [v]


def _map(wording: dict, key: str) -> dict:
    v = wording.get(key)
    return v if isinstance(v, dict) else {}


def _need(ctx: PageContext, key: str, where: dict | None = None, name: str = "") -> str:
    v = (ctx.wording if where is None else where).get(key)
    if not isinstance(v, str) or not v.strip():
        raise RenderError(f"page {ctx.page}: its wording needs {name or key!r}")
    return one_line(v)


def _fill(pattern: object, **values: object) -> str:
    return _HOLE.sub(lambda m: str(values.get(m.group(1), m.group(0))), one_line(pattern))


def file_name(lexeme_id: str, fold: bool = False) -> str:
    """A name for a lexeme's file that no two ids share, on a file system that refuses a
    character. `fold` is for an id that differs from another only by case: its capitals
    are written out too, for a file system that ignores case."""
    safe = _SAFE if fold else _SAFE | set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    return "".join(ch if ch in safe else f"~{ord(ch):x}." for ch in lexeme_id)


# ── slots ──

def _entry(value: object, main: str) -> dict:
    """A wording entry that is one string or a mapping."""
    return value if isinstance(value, dict) else {main: value} if value not in (None, "") else {}


def _split(name: str, known: dict, sep: str) -> list[str] | None:
    """The labelled slots a slot's name joins, taking the longest at each step."""
    parts, rest = [], name
    while rest:
        head = rest
        while head and head not in known:
            head = head.rpartition(sep)[0]
        if not head:
            return None
        parts.append(head)
        rest = rest[len(head):].removeprefix(sep)
    return parts if len(parts) > 1 else None


def _composed(parts: list[str], known: dict, how: dict) -> tuple[str, str]:
    """(label, gloss) of a slot from the slots its name joins: their short labels joined,
    and each one's gloss set inside the next."""
    def short(label: str) -> str:
        for cut in how.get("cut") or []:
            label = label.split(str(cut))[0]
        return label.strip()
    labels = [short(one_line(known[p].get("label"))) for p in parts]
    fallback = str(how.get("fallback") or "{gloss}")
    alternatives = [one_line(known[parts[0]].get("gloss"))]
    if how.get("alternatives"):
        alternatives = alternatives[0].split(str(how["alternatives"]))
    phrase = next((a.strip() for a in alternatives if "{gloss}" in a),
                  _fill(fallback, label=labels[0]))
    for part, label in zip(parts[1:], labels[1:]):
        gloss = one_line(known[part].get("gloss"))
        phrase = (gloss if "{gloss}" in gloss else _fill(fallback, label=label)).replace("{gloss}", phrase)
    return str(how.get("join", " + ")).join(labels), phrase


def slots(ctx: PageContext, table: str, used: list[str]) -> tuple[list[list], list[list]]:
    """(groups as [id, heading, collapse, hide_empty], slots as [name, label, gloss, group
    index]) in the order shown: the slot table's, then slots only the forms have."""
    wording = ctx.wording
    hide = [str(p) for p in wording.get("hide_slots") or []]
    known = {str(k): _entry(v, "label") for k, v in _map(wording, "slots").items()}
    known = {k: v for k, v in known.items() if v.get("label")}
    places = {str(k): _entry(v, "label") for k, v in _map(wording, "slots").items()}
    how = _map(wording, "compose")
    rows: list[tuple[str, int, int, str, str]] = []      # group, rank, order, name, label
    glosses: dict[str, str] = {}
    group_ids: list[str] = []

    def hidden(name: str) -> bool:
        return any(fnmatch.fnmatchcase(name, p) for p in hide)

    def place(name: str, group: str, rank: int, order: int, label: str, gloss: str) -> None:
        if group not in group_ids:
            group_ids.append(group)
        glosses[name] = gloss
        rows.append((group, rank, order, name, label))

    listed = list(places)
    in_table = {r["name"]: (n, str(r["grp"] or "")) for n, r in enumerate(ctx.con.execute(
        "SELECT name, grp FROM slot WHERE slot_table = ? ORDER BY ord", (table,)))}
    for name in [*in_table, *(u for u in used if u not in in_table)]:
        if hidden(name):
            continue
        e = places.get(name, {})
        parts = _split(name, known, str(how.get("separator", "_"))) if how and not e.get("label") else None
        label, gloss = one_line(e.get("label") or name), one_line(e.get("gloss"))
        if parts:
            label, gloss = _composed(parts, known, how)
        elif not e.get("label"):
            ctx.counts["slots with no label"] += 1
        if name in in_table:            # the slot table says where its own slots go
            place(name, in_table[name][1], 0, in_table[name][0], label, gloss)
        else:
            group = e.get("group") or (how.get("group") if parts else None) or wording.get("other_group")
            place(name, str(group or ""), 1 if e.get("label") else 2,
                  listed.index(name) if e.get("label") else 0, label, gloss)
    conf = {str(k): _entry(v, "heading") for k, v in _map(wording, "groups").items()}
    by_label = {g for g, c in conf.items() if c.get("sort") == "label"}
    rows.sort(key=lambda r: (group_ids.index(r[0]),
                             (0, 0, r[4].casefold()) if r[0] in by_label else (r[1], r[2], r[4].casefold())))
    groups = [[g, one_line(conf.get(g, {}).get("heading")), int(bool(conf.get(g, {}).get("collapse"))),
               int(bool(conf.get(g, {}).get("hide_empty")))] for g in group_ids]
    ctx.counts["groups with no heading"] += sum(1 for g in groups if not g[1])
    return groups, [[name, label, glosses[name], group_ids.index(group)]
                    for group, _, _, name, label in rows]


# ── classes ──

def class_notes(ctx: PageContext, paradigm: str) -> tuple[list[str], dict]:
    """(classes in the order their file gives them, {(class, subtype): description}) from
    the class files the paradigm's generation file names."""
    con = ctx.con
    owners = [r["file"] for r in con.execute(
        "SELECT file, data FROM model_record WHERE section = 'paradigm'") if json.loads(r["data"]) == paradigm]
    files = set()
    for owner in owners:
        for r in con.execute("SELECT data FROM model_record WHERE file = ? AND section = 'namespaces'",
                             (owner,)):
            d = json.loads(r["data"])
            if isinstance(d, dict) and isinstance(d.get("classes"), str):
                files.add(d["classes"])
    order, notes = [], {}
    for f in sorted(files):
        for r in con.execute("SELECT class, subtype, description FROM inflection_class WHERE file = ?"
                             " ORDER BY rowid", (f,)):
            if r["class"] not in order:
                order.append(r["class"])
            if r["description"]:
                notes[(r["class"], r["subtype"])] = one_line(r["description"])
    return order, notes


# ── citations ──

class Lines(Blocks):
    """The guide pages' citation block (`Blocks.unit`, `Blocks.cited`) and the checks a
    recorded unit is held to (`Blocks.accepts`), and nothing else of a guide block: the
    wording, the record, the speakers and the works' names, which are all they read.
    `check` is the store's guide check file and `tagging` its word marking file, where it
    has them. A link in a gloss is shown as its label: a page outside the guides has no
    guide to link to."""

    def __init__(self, con, conf: dict, check: dict | None = None, tagging: dict | None = None):
        check = check or {}
        self.conf = conf
        self.ways = check.get("cite_by") or []
        self.citing = check.get("citing") or {}
        self.lect_field = str(check.get("lect_field") or "")
        self.lects = {str(k).lower(): str(v) for k, v in (check.get("lects") or {}).items()}
        self.record = guide_checks.Record(con)
        self.speakers = dict(con.execute("SELECT id, name FROM speaker"))
        self.works = dict(con.execute("SELECT id, cite_as FROM work"))
        self.counts: Counter = Counter()
        self.href = lambda target: None
        self.label = lambda target: None
        self.lect_of_guide, self.tagging = None, tagging


class Cited:
    """The recorded units a page outside the guides shows, each as the guides' citation
    block, held to the citing-block checks. Nothing is read until the first is asked for,
    so a page that shows no unit needs no citation wording."""

    def __init__(self, ctx: PageContext):
        self.ctx = ctx
        self.lines: Lines | None = None
        self.names: guide_extras.Names | None = None
        self.fit: dict[tuple, bool] = {}
        self.made: dict[tuple, str] = {}

    def open(self) -> Lines:
        if self.lines is None:
            ctx = self.ctx
            conf = guide_pages.load_config(ctx.store) or {}
            try:
                check = guide_checks.load_config(ctx.store) or {}
            except guide_checks.CheckError as e:
                raise RenderError(str(e)) from None
            self.lines = Lines(ctx.con, conf, check, words.load_config(ctx.store))
            self.names = guide_extras.Names(ctx.con, conf.get("speakers"))
        return self.lines

    def row(self, utterance_id: object, lect: object):
        """The unit, where the record holds it and the citing-block checks accept it as a
        unit of `lect` (`Blocks.accepts`); else None, and a unit they don't accept is counted."""
        lines = self.open()
        row = lines.record.by_utterance.get(utterance_id)
        if row is None:
            return None
        key = (utterance_id, lect)
        if key not in self.fit:
            self.fit[key] = lines.accepts(row, lect)
            self.ctx.counts[HELD_BACK] += not self.fit[key]
        return row if self.fit[key] else None

    def printed(self, row, entry=None, hits: object = ()) -> str:
        """The unit's citation block as the page would print it (`guide_blocks.on_page`)."""
        lines, ctx = self.open(), self.ctx
        before = lines.counts["works unnamed"]
        block = on_page(lines.cited(lines.unit(row, entry), hits=hits), self.names, ctx.tagger,
                        ctx.files.get(ctx.page, ""))
        ctx.counts["works unnamed"] += lines.counts["works unnamed"] - before
        return block

    def block(self, utterance_id: object, lect: object, written: object = ()) -> str | None:
        """The citation block of a unit nobody wrote a citation for, with the words
        `written` marked where they stand in its text; None where `row` gives none."""
        row = self.row(utterance_id, lect)
        if row is None:
            return None
        hits = places(self.open().unit(row)["text"], list(written)) if written else []
        key = (utterance_id, tuple(map(tuple, hits)))
        if key not in self.made:
            self.made[key] = self.printed(row, hits=hits)
        return self.made[key]

    def first(self, utterance_ids: list, lect: object) -> str | None:
        """The block of the first of a cell's units that has one."""
        return next((b for b in (self.block(u, lect) for u in utterance_ids) if b), None)

    def switch(self) -> str:
        return self.names.switch() if self.names is not None else ""


# ── the page ──

def _lects(ctx: PageContext, paradigm: str) -> list[list]:
    """[id, name, short name, column heading] of each lect the paradigm has forms in."""
    wording = ctx.wording
    rows = ctx.con.execute(
        "SELECT x.lect, l.name, l.ord FROM (SELECT DISTINCT lect FROM form WHERE paradigm = ?) x"
        " LEFT JOIN lect l ON l.id = x.lect", (paradigm,)).fetchall()
    rows.sort(key=lambda r: (r["ord"] is None, r["ord"], r["lect"]))
    out = []
    for r in rows:
        name = one_line(r["name"] or r["lect"])
        code = one_line(_map(wording, "lect_codes").get(r["lect"]) or r["lect"])
        out.append([r["lect"], name, code,
                    _fill(wording.get("lect_column") or "{name}", name=name, code=code)])
    return out


def _marks(ctx: PageContext, key: str, found: list[str]) -> list[list]:
    """[id, mark, note] for each entry the wording gives under `key`, then each further id
    the tables hold."""
    given = {str(k): _entry(v, "mark") for k, v in _map(ctx.wording, key).items()}
    ids = list(given) + sorted(x for x in found if x not in given)
    ctx.counts[f"{key} with no wording"] += sum(1 for x in found if x not in given)
    return [[x, one_line(given.get(x, {}).get("mark")), one_line(given.get(x, {}).get("note"))]
            for x in ids]


def _dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _paragraphs(value: object, cls: str = "") -> str:
    items = value if isinstance(value, list) else [value] if value else []
    attr = f' class="{cls}"' if cls else ""
    return "".join(f"<p{attr}>{escape(one_line(p))}</p>\n" for p in items if one_line(p))


def render(ctx: PageContext) -> str:
    con, wording = ctx.con, ctx.wording
    paradigm = _need(ctx, "paradigm")
    table = _need(ctx, "slot_table")
    folder = _need(ctx, "folder").strip("/")
    labels = _map(wording, "labels")
    for key in NEEDED:
        _need(ctx, key, labels, f"labels: {key}")
    W = {str(k): one_line(v) for k, v in labels.items() if one_line(v)}

    # the lexemes, in the register's order
    lexemes = con.execute(
        "SELECT lp.lexeme_id AS id, lp.stem, lp.class, lp.subtype, x.headword, x.gloss,"
        "       s.cells, s.built, s.attested, s.evidence, s.root"
        "  FROM lexeme_paradigm lp JOIN lexeme x ON x.id = lp.lexeme_id"
        "  LEFT JOIN lexeme_summary s ON s.lexeme_id = lp.lexeme_id"
        " WHERE lp.paradigm = ? AND lp.built = 1 ORDER BY x.file, x.ord, x.id", (paradigm,)).fetchall()
    want_pos = {str(x) for x in _as_list(wording.get("pos"))}
    not_pos = {str(x) for x in _as_list(wording.get("not_pos"))}
    if want_pos or not_pos:
        kinds: dict[str, set[str]] = {}
        for r in con.execute("SELECT lexeme_id, pos FROM lexeme_pos"):
            kinds.setdefault(r[0], set()).add(one_line(r[1]))
        lexemes = [r for r in lexemes
                   if (not want_pos or kinds.get(r["id"], set()) & want_pos)
                   and not kinds.get(r["id"], set()) & not_pos]
    ids = {r["id"] for r in lexemes}
    lects = _lects(ctx, paradigm)
    lect_at = {l[0]: i for i, l in enumerate(lects)}
    about = Notes(ctx, lexemes, lect_at, labels)
    both = bool(one_line(labels.get("hyphens")))

    def shape(surface: str, segmented: str | None) -> object:
        """A form as a file carries it: its segmented spelling, or [segmented, plain,
        syllables] where the page shows either spelling or marks the form."""
        seg = segmented or surface
        mark = ctx.mark(seg)
        if mark:
            ctx.counts["forms marked for the script"] += 1
        out = [seg, surface if both and surface != seg else "", mark[1] if mark else ""]
        while len(out) > 1 and not out[-1]:
            out.pop()
        return out if len(out) > 1 else seg

    used = [r[0] for r in con.execute(
        "SELECT slot FROM form WHERE paradigm = ? GROUP BY slot ORDER BY min(id)", (paradigm,))]
    groups, slot_rows = slots(ctx, table, used)
    shown = {s[0] for s in slot_rows}

    # what the model and the record say of each lexeme
    pos: dict[str, list[str]] = {}
    for r in con.execute("SELECT p.lexeme_id, p.pos FROM lexeme_pos p JOIN lexeme_paradigm lp"
                         " ON lp.lexeme_id = p.lexeme_id WHERE lp.paradigm = ? ORDER BY p.lexeme_id, p.ord",
                         (paradigm,)):
        pos.setdefault(r[0], []).append(one_line(r[1]))
    cited = Cited(ctx)
    units: dict[str, dict[str, int]] = {}        # lexeme -> a citation block -> its place in the file's `u`

    def ref(lexeme_id: str, block: str) -> int:
        mine = units.setdefault(lexeme_id, {})
        return mine.setdefault(block, len(mine))
    meanings: dict[str, list] = {}
    for r in con.execute("SELECT m.lexeme_id, m.gloss, m.basis, m.utterance_id, m.lect FROM lexeme_meaning m"
                         " JOIN lexeme_paradigm lp ON lp.lexeme_id = m.lexeme_id WHERE lp.paradigm = ?"
                         " ORDER BY m.lexeme_id, m.ord", (paradigm,)):
        block = cited.block(r["utterance_id"], r["lect"]) if r["utterance_id"] is not None else None
        meanings.setdefault(r["lexeme_id"], []).append(
            [one_line(r["gloss"]), r["basis"], lect_at.get(r["lect"]),
             ref(r["lexeme_id"], block) if block else None])
    claims = _map(wording, "claims")
    claimed: dict[str, list] = {}
    for r in con.execute("SELECT a.lexeme_id, a.lect, a.claim, a.claimed, a.attested FROM lexeme_attestation a"
                         " JOIN lexeme_paradigm lp ON lp.lexeme_id = a.lexeme_id WHERE lp.paradigm = ?"
                         " ORDER BY a.lexeme_id", (paradigm,)):
        if r["lect"] in lect_at:
            claimed.setdefault(r["lexeme_id"], []).append(
                [lect_at[r["lect"]], one_line(claims.get(r["claim"], r["claim"])),
                 int(bool(r["attested"])), int(bool(r["claimed"]))])

    # how each cell is built
    rules: dict[str, int] = {}
    envs: dict[str, int] = {}
    steps: dict[tuple[int, int], list] = {}
    for r in con.execute("SELECT s.form_id, s.alt, s.rule, s.shape, s.env FROM form_step s"
                         " JOIN form f ON f.id = s.form_id WHERE f.paradigm = ?"
                         " ORDER BY s.form_id, s.alt, s.pos", (paradigm,)):
        step = [rules.setdefault(r[2], len(rules)), r[3]]
        if r[4] is not None:
            step.append(envs.setdefault(r[4], len(envs)))
        steps.setdefault((r[0], r[1]), []).append(step)
    alternants: dict[int, list] = {}
    for r in con.execute("SELECT a.form_id, a.ord, a.surface, a.segmented FROM form_alternant a"
                         " JOIN form f ON f.id = a.form_id WHERE f.paradigm = ? ORDER BY a.form_id, a.ord",
                         (paradigm,)):
        alternants.setdefault(r[0], []).append([shape(r[2], r[3]), steps.get((r[0], 1 + r[1]), [])])
    hits: dict[tuple[int, int], list[str]] = {}
    for r in con.execute(HITS, (paradigm,)):
        hits.setdefault((r[0], r[1]), []).append(r[2])
    heard: dict[int, list] = {}
    for r in con.execute("SELECT cu.form_id, cu.utterance_id, f.lect, f.lexeme_id FROM cell_utterance cu"
                         " JOIN form f ON f.id = cu.form_id WHERE f.paradigm = ? ORDER BY cu.form_id, cu.ord",
                         (paradigm,)):
        block = cited.block(r[1], r[2], hits.get((r[0], r[1]), []))
        if block:
            heard.setdefault(r[0], []).append(ref(r[3], block))
    # a recorded cell is one with a unit to show: one left with none is shown as not recorded
    uncredited = {r[0] for r in con.execute(
        "SELECT f.id FROM form f JOIN cell_attestation a ON a.form_id = f.id"
        " WHERE f.paradigm = ? AND a.status = ?", (paradigm, RECORDED))} - set(heard)

    # the statuses, and the commonest state of a built cell and of an empty one
    common = [Counter(), Counter()]
    found_status, found_why = set(), set()
    for r in con.execute("SELECT (f.surface IS NULL OR f.surface = '') AS empty, a.status, a.why,"
                         "       a.reason IS NULL AND f.reason IS NULL AS bare, count(*) AS n"
                         "  FROM form f JOIN cell_attestation a ON a.form_id = f.id"
                         " WHERE f.paradigm = ? GROUP BY 1, 2, 3, 4", (paradigm,)):
        found_status.add(r["status"])
        if r["why"]:
            found_why.add(r["why"])
        elif r["bare"]:
            common[r["empty"]][r["status"]] += r["n"]
    if uncredited:
        found_status.add(UNCREDITED)
    statuses = _marks(ctx, "statuses", sorted(found_status))
    status_at = {s[0]: i for i, s in enumerate(statuses)}
    default = [status_at[c.most_common(1)[0][0]] if c else -1 for c in common]

    # each lexeme's file
    files: dict[str, dict] = {}
    totals: Counter = Counter()

    def columns(lex_id: str) -> list[int]:
        """The columns a lexeme's table shows: every lect, or those it is claimed or
        recorded in where the wording asks and it has any."""
        mine = sorted({x[0] for x in claimed.get(lex_id, []) if x[3] or x[2]})
        return mine if wording.get("columns") == "claimed" and mine else list(range(len(lects)))

    def close(lex_id: str, builds: dict, cells: dict) -> None:
        about.flag(cells, surfaces, columns(lex_id))
        for name, row in cells.items():
            if all(c == -1 for c in row):
                cells[name] = 0
        files[lex_id] = {"b": list(builds.values()), "c": cells}

    current, builds, cells, surfaces = None, {}, {}, {}
    for r in con.execute(
            "SELECT f.id, f.lexeme_id, f.slot, f.lect, f.surface, f.segmented, f.listed, a.status, a.why,"
            "       a.alternant, a.tokens, a.elsewhere, coalesce(a.reason, f.reason) AS reason"
            "  FROM form f JOIN cell_attestation a ON a.form_id = f.id"
            " WHERE f.paradigm = ? ORDER BY f.lexeme_id, f.id", (paradigm,)):
        if r["lexeme_id"] not in ids or r["slot"] not in shown:
            continue
        if r["lexeme_id"] != current:
            if current is not None:
                close(current, builds, cells)
            current, builds, cells, surfaces = r["lexeme_id"], {}, {}, {}
        fid, mark = r["id"], {}
        status, why, alternant = r["status"], r["why"], r["alternant"]
        if fid in uncredited:        # and how its attestation was chosen is not said of it
            status, why, alternant = UNCREDITED, None, None
            ctx.counts[UNCREDITED_COUNT] += 1
        b = -1
        if r["surface"]:
            build = [shape(r["surface"], r["segmented"])]
            if steps.get((fid, 0)) or fid in alternants:
                build.append(steps.get((fid, 0), []))
            if fid in alternants:
                build.append(alternants[fid])
            key = _dump(build)
            b = builds.setdefault(key, [len(builds), build])[0]
        if status_at[status] != default[b < 0]:
            mark["s"] = status_at[status]
        for key, value in (("w", why), ("r", _plain(r["reason"])), ("n", r["tokens"]),
                           ("e", r["elsewhere"]), ("a", alternant), ("x", r["listed"]),
                           ("u", heard.get(fid))):
            if value not in (None, "", 0) or (key == "a" and value == 0):
                mark[key] = value
        cells.setdefault(r["slot"], [None] * len(lects))[lect_at[r["lect"]]] = [b, mark] if mark else b
        surfaces.setdefault(r["slot"], [None] * len(lects))[lect_at[r["lect"]]] = r["surface"]
        totals["cells"] += 1
        totals[status] += 1
        totals[f"{status}_{'noted' if why else 'plain'}"] += 1
    if current is not None:
        close(current, builds, cells)
    for f in files.values():
        f["b"] = [build for _, build in f["b"]]

    # the page's own data
    order, notes = class_notes(ctx, paradigm)
    class_labels = _map(wording, "class_labels")
    skip = [str(x) for x in wording.get("subtype_skip") or []]
    cut = str(wording.get("gloss_cut") or "")
    evidence = {str(k): [one_line(_entry(v, "badge").get(x)) for x in ("badge", "heading", "text")]
                for k, v in _map(wording, "evidence").items()}
    index = []
    folded = Counter(r["id"].lower() for r in lexemes)
    for r in lexemes:
        lid, cls = r["id"], r["class"] or ""
        gloss = one_line(r["gloss"])
        name = file_name(lid, folded[lid.lower()] > 1)
        short = one_line(class_labels.get(cls, cls))
        text = _fill(wording.get("class_pattern") or "{class}", **{"class": short}) if cls else ""
        if cls and r["subtype"] and r["subtype"] not in skip and wording.get("subtype_pattern"):
            text += " " + _fill(wording["subtype_pattern"], subtype=r["subtype"])
        head = re.split("[" + re.escape(cut) + "]", gloss)[0].strip() if cut else gloss
        mine = sorted(claimed.get(lid, []))
        f = files.setdefault(lid, {"b": [], "c": {}})
        f.update({k: v for k, v in (
            ("st", one_line(r["stem"])), ("k", text),
            ("kn", [n for n in (notes.get((cls, None)), notes.get((cls, r["subtype"])) if r["subtype"] else None) if n]),
            ("p", pos.get(lid)), ("sg", head.lower() if wording.get("gloss_lower") else head),
            ("m", meanings.get(lid)), ("u", list(units.get(lid, {}))), ("l", [x[:3] for x in mine]),
            ("s", [r["cells"], r["built"], r["attested"], r["root"]] if r["cells"] is not None else None),
        ) if v not in (None, "", [])})
        if len(columns(lid)) < len(lects):
            f["cols"] = columns(lid)
        f.update(about.of(lid))
        marked = ctx.mark(r["headword"])
        if marked:
            f["hs"] = marked[1]
        row = [lid, one_line(r["headword"]), gloss, cls, sorted(x[0] for x in mine if x[3]),
               r["evidence"] if r["evidence"] in evidence else ""]
        extra = about.row(lid)
        if name != lid or any(extra):
            row.append(name if name != lid else "")
        if any(extra):
            row += extra
        index.append(row)
        ctx.add_file(f"{folder}/{name}.json", _dump(f) + "\n")
    ctx.own_folder(folder)

    classes = [c for c in order if any(r["class"] == c for r in lexemes)]
    classes += sorted({r["class"] for r in lexemes if r["class"] and r["class"] not in classes})
    rule_labels = _map(wording, "rule_labels")
    data = {
        "w": W, "folder": folder + "/", "recorded": RECORDED, "lects": lects, "groups": groups,
        "slots": slot_rows, "statuses": statuses, "dflt": default,
        "whys": {w[0]: w[1:] for w in _marks(ctx, "whys", sorted(found_why))},
        "rules": [one_line(rule_labels.get(r, r)) for r in rules], "envs": list(envs),
        "classes": [[c, one_line(class_labels.get(c, c))] for c in classes],
        "evidence": evidence,
        "bases": {str(k): one_line(v) for k, v in _map(wording, "bases").items()},
        "lex": index, **about.data(),
    }
    if ctx.tagger is not None:
        data["langs"] = [ctx.mark_lang()] + [ctx.mark_lang(l[0]) for l in lects]
    ctx.counts["lexemes"] = len(index)
    ctx.counts["slots shown"] = len(slot_rows)
    for key in ("cells", *sorted(found_status)):
        ctx.counts[f"cells: {key}" if key != "cells" else "cells"] = totals[key]

    values: dict[str, object] = {"lexemes": len(index), "cells": totals["cells"]}
    for s in found_status | set(status_at):
        for key in (s, f"{s}_plain", f"{s}_noted"):
            n = totals[key]
            values[key] = n
            values[f"{key}_pct"] = f"{100 * n / totals['cells']:.1f}%" if totals["cells"] else "0.0%"
    legend = _paragraphs(wording.get("legend"))
    if wording.get("totals"):
        legend += f'<p class="lkp-totals">{escape(_fill(wording["totals"], **values))}</p>\n'
    search = escape(W["search"])
    body = (
        f'<div class="lkp"{" " + DRAWN if ctx.tagger is not None else ""}>\n<div class="lkp-side">'
        f'<input id="lkp-q" type="search" autocomplete="off" placeholder="{search}" aria-label="{search}">'
        f'<div id="lkp-filters"></div><p id="lkp-count" class="mute"></p><ul id="lkp-list"></ul></div>\n'
        f'<div class="lkp-main" id="lkp-main" aria-live="polite">\n{_paragraphs(wording.get("intro"))}</div>\n</div>\n'
        + (f'<section class="lkp-legend">\n{legend}</section>\n' if legend else "")
        + (f'<noscript>{_paragraphs(wording.get("noscript"))}</noscript>\n' if wording.get("noscript") else "")
        + f'<script type="application/json" id="lkp-data">{_dump(data).replace("<", chr(92) + "u003c")}</script>\n'
        + f'<script>{(ASSETS / "paradigm_page.js").read_text(encoding="utf-8")}</script>\n'
        + cited.switch())
    ctx.counts += Counter()                 # drop the counts that stayed at nothing
    return ctx.shell(body, (ASSETS / "paradigm_page.css").read_text(encoding="utf-8") + cited_css())


def page(name: str) -> Page:
    return Page(name, render)


def pages(store: Path) -> list[Page]:
    """A page for each wording file of the store that says it is a paradigm page."""
    out = []
    for f in sorted((Path(store) / PAGES_REL).glob("*.yaml")):
        try:
            doc = yamlio.load_file(f)
        except yamlio.YamlError:
            continue                  # the render says so when it reaches the file
        if isinstance(doc, dict) and doc.get("kind") == KIND:
            out.append(page(f.stem))
    return out


PAGES: list[Page] = [page(n) for n in NAMES]
