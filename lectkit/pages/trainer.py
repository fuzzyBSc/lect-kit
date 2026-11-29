"""The paradigm trainer page (features/page_trainer.feature).

A learner is asked for one cell at a time; the reveal is the evidence for it: the
utterance the cell was recorded in, as the guide pages' citation block
(guide_blocks.Blocks.cited, which a kind's file carries finished and the script inserts as
it is), or the store's plain statement that nobody is recorded saying it. The unit is the
first of the cell's that the citing-block checks accept; a recorded cell with none is
drilled as the join's `unexamined` and counted. Each kind of word drilled is a paradigm page
of the store (lectkit/pages/paradigm_pages.py): its slots, labels, glosses and groups are
that page's wording, read from its file. A kind's cells are one JSON file, fetched by the
page's script (lectkit/assets/trainer.js) when the kind is chosen.

The wording file gives:

    labels       the words the script and the controls show. Needed: kind, lect, pool,
                 pool_recorded, pool_all, group, all, restart, check, show, next, ask
                 ({english}, {label}, {headword}, {gloss}), answer, right, wrong, attempted,
                 got_right, streak, met, loading, load_failed, empty. Optional: chapter,
                 any_chapter, class, any_class, ask_label (for a slot with no gloss),
                 ask_bare (for a slot whose gloss has no place for the lexeme's own),
                 shown,
                 right_marked, also_right, other_lect ({lect}), you_wrote ({answer}),
                 prompt ({lect}, {class}), pool_note ({n}, {lect}), chapter_note ({title}),
                 chapter_all, table_link, form. For a hint before an answer: hint (the
                 button), hint_stem ({stem}, {n}), hint_ending ({letter}, {n}), hint_start
                 ({letters}, {n}), right_hinted. For what went wrong: fix_heading,
                 fix_ending ({stem}, {ending}, {given}), fix_nothing (a given ending that is
                 empty), fix_class ({class}, {label}, {ending}), fix_stem ({stem},
                 {ending}), fix_form ({form}), fix_cell ({label}: the answer is another
                 cell of the lexeme). coverage ({headword}, {lect}) labels a meter of the
                 lexeme's recorded cells out of its cells in the lect. With `hint` or
                 `fix_heading` each lexeme's row carries its stem. fix_other ({ending},
                 {uses}) says whose ending a wrong ending is, each use worded by
                 fix_other_use ({label}, {class}) and joined by fix_other_join; with it
                 each row also carries the name of its class and subtype, from which the
                 script works out the commonest ending of each class in each slot. Where a
                 kind has drills: drill (the control) and drill_forms (the ordinary drill).
                 card (the control) opens a class card to print: those same commonest
                 endings, a column for each class and a row for each slot asked for, under
                 card_heading ({kind}, {lect}), with card_class (the heading over the
                 slots' labels), card_ending ({ending}), card_none (a class with no ending
                 there), card_note (under the table), card_print and card_close; with it too each
                 row carries its class
    lects        the lects offered, in order
    kinds        [{id, label, page, file, groups, slots, skip_slots, pos, not_pos,
                 claimed_only}]:
                 `page` is a paradigm page of the store; `groups`, `slots` and
                 `skip_slots` narrow its slots (ids and name patterns); `pos` and `not_pos` its
                 lexemes, by part of speech;
                 `claimed_only` drills a lexeme only in the lects it is claimed or
                 recorded in; `prompt` ({lect}, {class}, {gloss}) is the line over the
                 card, in place of the label of that name.
                 `drills` ([{id, label, given, ask: [slots], wording}]) are further drills
                 of the kind: one cell of a lexeme is given and another asked for. Their
                 wording: given ({form}: the line that gives the cell), ask ({label},
                 {gloss}), subtitle, lesson ({given}, {given_ending}, {class}, {label},
                 {ending}), lesson_shared ({given_ending}, {classes}, {class}: several
                 classes have the given cell's ending), lesson_exception ({headword},
                 {expected}, {form}, {label}: the form is not what its class's commonest
                 ending gives), maybe_class (the answer is what the class would give),
                 same_as_given (the answer is the given form), other_lexeme ({headword},
                 {gloss}, {asked}: the answer is that cell of another lexeme with the same
                 given form, which is right), join (between the names of classes).
                 `closed` ({table: {file, section}, cells: {cell: label}, families:
                 {family: label, or {label, lects}}}) makes the kind a closed table of the
                 model instead: a family is a row and each cell a lexeme fills is asked
                 for by that lexeme's own gloss. The form and what is recorded of it are
                 the filling lexeme's own cell spelled as its headword, in the paradigm of
                 the kind's `page`. A family is drilled in the lects its `lects` names,
                 or in all. A closed kind is not gated by chapter
    not_drilled  statuses of cells that are never asked for
    statuses     {status: {badge, text}}: what the reveal says of a cell
    syllabus     {path, chapters, id, title, points, slots, words, shared}: a file of the
                 store that says which slots each chapter teaches and which lexemes each
                 edition has met; the names of its fields default to the keys here
    orthography  the orthography file answers are compared under (the first, unless given)
    notes        [{heading, text}] shown folded under the drill
    noscript     a note for a reader without scripts
"""
from __future__ import annotations

import fnmatch
import json
import re
from collections import Counter
from html import escape
from pathlib import Path

from lectkit import renamed, yamlio
from lectkit.guide_blocks import marks
from lectkit.pages import paradigm_pages
from lectkit.site import PAGES_REL, Page, PageContext, RenderError, one_line

ASSETS = Path(__file__).resolve().parent.parent / "assets"
RECORDED = paradigm_pages.RECORDED
NEEDED = ("kind", "lect", "pool", "pool_recorded", "pool_all", "group", "all", "restart", "check",
          "show", "next", "ask", "answer", "right", "wrong", "attempted", "got_right", "streak",
          "met", "loading", "load_failed", "empty")
SYLLABUS = ("chapters", "id", "title", "points", "slots", "words")
STEM = {"hint", "fix_heading", "fix_other"}     # labels whose features need a lexeme's stem
DRILL_WORDS = ("given", "ask", "subtitle", "lesson", "lesson_shared", "lesson_exception", "maybe_class",
               "same_as_given", "other_lexeme", "join")
DRAWN = paradigm_pages.DRAWN


def _map(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _need(ctx: PageContext, where: object, key: str, name: str) -> str:
    v = _map(where).get(key)
    if not isinstance(v, str) or not v.strip():
        raise RenderError(f"page {ctx.page}: its wording needs {name!r}")
    return one_line(v)


def _dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _fits(name: str, patterns: object) -> bool:
    return any(fnmatch.fnmatchcase(name, str(p)) for p in _list(patterns))


def _load(ctx: PageContext, rel: str, what: str) -> dict:
    try:
        doc = yamlio.load_file(ctx.store / rel)
    except yamlio.YamlError:
        raise RenderError(f"page {ctx.page}: {what} is not valid YAML") from None
    renamed.check(doc, "page-wording", rel, RenderError)
    return _map(doc)


class Statuses:
    """The statuses the files refer to by number: the wording's, then any the tables hold."""

    def __init__(self, ctx: PageContext):
        self.ctx = ctx
        self.rows: list[list[str]] = []
        self.at: dict[str, int] = {}
        for status, how in _map(ctx.wording.get("statuses")).items():
            self.at[str(status)] = len(self.rows)
            self.rows.append([str(status), one_line(_map(how).get("badge")), one_line(_map(how).get("text"))])

    def of(self, status: str) -> int:
        if status not in self.at:
            self.at[status] = len(self.rows)
            self.rows.append([status, "", ""])
            self.ctx.counts["statuses with no wording"] += 1
        return self.at[status]


def _syllabus(ctx: PageContext, lects: list[str]) -> tuple[list[dict], dict[str, list[int]]]:
    """(the chapters as [{id, title, o, slots}], lexeme -> the place of the first chapter
    each lect's edition meets it in, -1 where none does)."""
    how = _map(ctx.wording.get("syllabus"))
    if not how.get("path"):
        return [], {}
    rel = one_line(how["path"])
    if not (ctx.store / rel).is_file():
        ctx.counts["not gated: no syllabus file"] = 1
        return [], {}
    name = {k: one_line(how.get(k) or k) for k in SYLLABUS}
    shared = one_line(how.get("shared"))
    chapters, first = [], {}
    for o, c in enumerate(_list(_load(ctx, rel, rel).get(name["chapters"]))):
        c = _map(c)
        slots = sorted({str(s) for p in _list(c.get(name["points"])) for s in _list(_map(p).get(name["slots"]))})
        chapters.append({"id": one_line(c.get(name["id"])), "title": one_line(c.get(name["title"]) or c.get(name["id"])),
                         "o": o, "slots": slots})
        words = _map(c.get(name["words"]))
        for i, lect in enumerate(lects):
            for lid in [*_list(words.get(lect)), *(_list(c.get(shared)) if shared else [])]:
                row = first.setdefault(str(lid), [-1] * len(lects))
                if row[i] < 0:
                    row[i] = o
    return chapters, first


def _page_of(ctx: PageContext, kind: dict) -> tuple[str, PageContext, str]:
    """(the kind's id, its paradigm page as a context, that page's paradigm)."""
    kid = _need(ctx, kind, "id", "kinds: id")
    page = _need(ctx, kind, "page", f"kinds: {kid}: page")
    rel = f"{PAGES_REL}/{page}.yaml"
    if not (ctx.store / rel).is_file():
        raise RenderError(f"page {ctx.page}: kind {kid} names a page ({page}) the store has no wording for")
    sub = PageContext(con=ctx.con, page=page, wording=_load(ctx, rel, rel), lang=ctx.lang, files=ctx.files,
                      store=ctx.store)
    return kid, sub, paradigm_pages._need(sub, "paradigm")


def _drills(ctx: PageContext, kid: str, kind: dict, slot_at: dict[str, int]) -> list[list]:
    """A kind's further drills as [id, label, the given slot, the slots asked for, wording]."""
    out = []
    for d in _list(kind.get("drills")):
        d = _map(d)
        did = _need(ctx, d, "id", f"kinds: {kid}: drills: id")
        named = [one_line(d.get("given")), *(one_line(s) for s in _list(d.get("ask")))]
        if len(named) < 2 or any(s not in slot_at for s in named):
            raise RenderError(f"page {ctx.page}: kind {kid}: drill {did} needs a given slot and slots to ask "
                              f"for, each a slot the kind drills")
        words = {k: str(v) if k == "join" else one_line(v) for k, v in _map(d.get("wording")).items()
                 if k in DRILL_WORDS and one_line(v)}
        out.append([did, one_line(d.get("label") or did), slot_at[named[0]], [slot_at[s] for s in named[1:]], words])
    return out


def _evidence(ctx: PageContext, cited, statuses: Statuses, status: str, heard: list, lect: str,
              units: dict, unit_rows: list) -> list:
    """[the status a cell is drilled under, and where it is recorded the place of its
    citation block among the file's]: the first of its units the citing-block checks
    accept. A recorded cell with none is not drilled as recorded."""
    if status != RECORDED:
        return [statuses.of(status)]
    block = cited.first(heard, lect)
    if block is None:
        ctx.counts[paradigm_pages.UNCREDITED_COUNT] += 1
        return [statuses.of(paradigm_pages.UNCREDITED)]
    if block not in units:
        units[block] = len(unit_rows)
        unit_rows.append(block)
    return [statuses.of(status), units[block]]


def _closed_kind(ctx: PageContext, kind: dict, lects: list[str], statuses: Statuses, cited) -> dict:
    """The file of a kind that is a closed table of the model: its families as rows, and
    each cell a lexeme fills as that lexeme's own cell spelled as its headword."""
    con = ctx.con
    kid, sub, paradigm = _page_of(ctx, kind)
    conf = _map(kind.get("closed"))
    ptr = _map(conf.get("table"))
    where = (str(ptr.get("file")), str(ptr.get("section")))
    labels = {str(k): one_line(_map(v).get("label") if isinstance(v, dict) else v)
              for k, v in _map(conf.get("cells")).items()}
    slot_at = {cell: i for i, cell in enumerate(labels)}
    lect_at = {lect: i for i, lect in enumerate(lects)}
    known = {r["id"]: r for r in con.execute("SELECT id, headword, gloss FROM lexeme")}
    claimed: dict[str, set[int]] = {}
    for r in con.execute("SELECT lexeme_id, lect FROM lexeme_attestation WHERE claimed > 0 OR attested > 0"):
        if r[1] in lect_at:
            claimed.setdefault(r[0], set()).add(lect_at[r[1]])
    only = bool(kind.get("claimed_only"))
    not_drilled = [str(s) for s in _list(ctx.wording.get("not_drilled"))]
    filled: dict[str, list] = {}
    for r in con.execute("SELECT family, cell, filled_by FROM closed_paradigm_cell WHERE file = ? AND section = ?"
                         " AND filled_by IS NOT NULL ORDER BY family, ord", where):
        if r["cell"] in slot_at and r["filled_by"] in known:
            filled.setdefault(r["family"], []).append((r["cell"], r["filled_by"]))
    units: dict[str, int] = {}
    unit_rows: list[str] = []
    common: Counter = Counter()
    rows, n_cells, n_recorded = [], 0, 0
    marks_q = ",".join("?" * len(lects))
    for fam in con.execute("SELECT family FROM closed_paradigm WHERE file = ? AND section = ? ORDER BY ord", where):
        fam = fam["family"]
        how = _map(conf.get("families")).get(fam)
        how = how if isinstance(how, dict) else {"label": how}
        allowed = {lect_at[str(x)] for x in _list(how.get("lects")) if str(x) in lect_at} if how.get("lects") \
            else set(lect_at.values())
        forms: dict[str, int] = {}
        mine: dict[int, list] = {}
        own: dict[str, list] = {}
        for cell, filler in filled.get(fam, []):
            head = known[filler]["headword"]
            for r in con.execute(
                    "SELECT f.id, f.lect, f.surface, f.segmented, a.status"
                    "  FROM form f JOIN cell_attestation a ON a.form_id = f.id"
                    f" WHERE f.lexeme_id = ? AND f.surface = ? AND f.lect IN ({marks_q}) ORDER BY f.id",
                    (filler, head, *lects)):
                at = lect_at[r["lect"]]
                if at not in allowed or r["status"] in not_drilled or (only and at not in claimed.get(filler, ()))                         or mine.get(slot_at[cell], [-1] * len(lects))[at] != -1:      # the first by id stands
                    continue
                b = forms.setdefault(r["segmented"] or r["surface"], len(forms))
                heard = [u[0] for u in con.execute(
                    "SELECT utterance_id FROM cell_utterance WHERE form_id = ? ORDER BY ord", (r["id"],))]
                c = [b, *_evidence(ctx, cited, statuses, r["status"], heard, r["lect"], units, unit_rows)]
                mine.setdefault(slot_at[cell], [-1] * len(lects))[at] = c
                own[str(slot_at[cell])] = [one_line(known[filler]["gloss"]), filler]
        if not mine:
            continue
        for row in mine.values():
            for c in row:
                if c != -1:
                    common[c[1]] += 1
                    n_cells += 1
                    n_recorded += statuses.rows[c[1]][0] == RECORDED
        label = one_line(how.get("label") or fam)
        head = list(forms)[min(c[0] for c in mine[min(mine)] if c != -1)]
        row = [fam, head, label, label, "", "", sorted(allowed) if how.get("lects") else 0, list(forms), mine,
               0, 0, 0, own]
        syl = [m[1] if m else "" for m in map(ctx.mark, forms)]
        if any(syl):
            row[11] = syl
            ctx.counts[f"{kid}: forms marked for the script"] += sum(1 for s in syl if s)
        rows.append(row)
    default = common.most_common(1)[0][0] if common else -1
    for row in rows:
        row[8] = {slot: [c if c == -1 else c[0] if c[1:] == [default] else c for c in cells]
                  for slot, cells in row[8].items()}
    ctx.counts[f"{kid}: families"] = len(rows)
    ctx.counts[f"{kid}: cells"] = n_cells
    ctx.counts[f"{kid}: cells recorded"] = n_recorded
    doc = {"page": one_line(sub.wording.get("file")), "slots": [[c, labels[c] or c, "", 0] for c in labels],
           "groups": [["", ""]], "dflt": default, "classes": [], "u": unit_rows, "lex": rows}
    if one_line(kind.get("prompt")):
        doc["prompt"] = one_line(kind.get("prompt"))
    return doc


def _kind(ctx: PageContext, kind: dict, lects: list[str], statuses: Statuses, first: dict,
          cited) -> dict:
    """One kind's file, as a mapping."""
    con = ctx.con
    kid, sub, paradigm = _page_of(ctx, kind)
    pw = sub.wording
    table = paradigm_pages._need(sub, "slot_table")
    lect_at = {lect: i for i, lect in enumerate(lects)}
    marks_q = ",".join("?" * len(lects))

    used = [r[0] for r in con.execute(
        "SELECT slot FROM form WHERE paradigm = ? GROUP BY slot ORDER BY min(id)", (paradigm,))]
    groups, slot_rows = paradigm_pages.slots(sub, table, used)
    keep_groups = [str(g) for g in _list(kind.get("groups"))]
    slot_rows = [s for s in slot_rows
                 if (not keep_groups or groups[s[3]][0] in keep_groups)
                 and (not kind.get("slots") or _fits(s[0], kind.get("slots")))
                 and not _fits(s[0], kind.get("skip_slots"))]
    slot_at = {s[0]: i for i, s in enumerate(slot_rows)}

    want_pos = [str(p) for p in _list(kind.get("pos"))]
    pos: dict[str, set[str]] = {}
    for r in con.execute("SELECT lexeme_id, pos FROM lexeme_pos"):
        pos.setdefault(r[0], set()).add(one_line(r[1]))
    lexemes = [r for r in con.execute(
        "SELECT lp.lexeme_id AS id, lp.class, lp.subtype, lp.stem, x.headword, x.gloss"
        "  FROM lexeme_paradigm lp JOIN lexeme x ON x.id = lp.lexeme_id"
        " WHERE lp.paradigm = ? AND lp.built = 1 ORDER BY x.file, x.ord, x.id", (paradigm,))
        if (not want_pos or pos.get(r["id"], set()) & set(want_pos))
        and not pos.get(r["id"], set()) & {str(p) for p in _list(kind.get("not_pos"))}]
    claimed: dict[str, list[int]] = {}
    for r in con.execute("SELECT lexeme_id, lect FROM lexeme_attestation WHERE claimed > 0 OR attested > 0"):
        if r[1] in lect_at:
            claimed.setdefault(r[0], []).append(lect_at[r[1]])
    only = bool(kind.get("claimed_only"))

    alternants: dict[int, list[str]] = {}
    for r in con.execute("SELECT a.form_id, a.surface, a.segmented FROM form_alternant a JOIN form f"
                         " ON f.id = a.form_id WHERE f.paradigm = ? ORDER BY a.form_id, a.ord", (paradigm,)):
        alternants.setdefault(r[0], []).append(r[2] or r[1])
    heard: dict[int, list[int]] = {}
    for r in con.execute("SELECT cu.form_id, cu.utterance_id FROM cell_utterance cu JOIN form f"
                         " ON f.id = cu.form_id WHERE f.paradigm = ? ORDER BY cu.form_id, cu.ord",
                         (paradigm,)):
        heard.setdefault(r[0], []).append(r[1])

    not_drilled = [str(s) for s in _list(ctx.wording.get("not_drilled"))]
    cells: dict[str, dict[int, list]] = {}              # lexeme -> slot -> per lect
    forms: dict[str, dict[str, int]] = {}               # lexeme -> a form as written -> its number
    units: dict[str, int] = {}
    unit_rows: list[str] = []
    common: Counter = Counter()
    n_cells = n_recorded = 0
    ids = {r["id"] for r in lexemes}
    for r in con.execute(
            "SELECT f.id, f.lexeme_id, f.slot, f.lect, f.surface, f.segmented, a.status"
            "  FROM form f JOIN cell_attestation a ON a.form_id = f.id"
            f" WHERE f.paradigm = ? AND f.surface != '' AND f.lect IN ({marks_q}) ORDER BY f.id",
            (paradigm, *lects)):
        lid = r["lexeme_id"]
        if lid not in ids or r["slot"] not in slot_at or r["status"] in not_drilled:
            continue
        if only and lect_at[r["lect"]] not in claimed.get(lid, []):
            continue
        form = [r["segmented"] or r["surface"], *alternants.get(r["id"], [])]
        b = forms.setdefault(lid, {}).setdefault(_dump(form), len(forms[lid]))
        cell = [b, *_evidence(ctx, cited, statuses, r["status"], heard.get(r["id"], []), r["lect"],
                              units, unit_rows)]
        cells.setdefault(lid, {}).setdefault(slot_at[r["slot"]], [-1] * len(lects))[lect_at[r["lect"]]] = cell
        common[cell[1]] += 1
        n_cells += 1
        n_recorded += len(cell) > 2
    default = common.most_common(1)[0][0] if common else -1

    class_labels = _map(pw.get("class_labels"))
    cut = str(pw.get("gloss_cut") or "")
    drills = _drills(ctx, kid, kind, slot_at)
    carded = bool(drills) or bool({"fix_other", "card"} & set(_map(ctx.wording.get("labels"))))
    skip = [str(x) for x in _list(pw.get("subtype_skip"))]
    rows = []
    for r in lexemes:
        mine = cells.get(r["id"])
        if not mine:
            continue
        packed = {}
        for slot, row in mine.items():
            row = [c if c == -1 else c[0] if c[1:] == [default] else c for c in row]
            packed[slot] = row[0] if isinstance(row[0], int) and row[0] >= 0 and len(set(map(str, row))) == 1 \
                else row
        cls = r["class"] or ""
        text = paradigm_pages._fill(pw.get("class_pattern") or "{class}",
                                    **{"class": one_line(class_labels.get(cls, cls))}) if cls else ""
        gloss = one_line(r["gloss"])
        head = re.split("[" + re.escape(cut) + "]", gloss)[0].strip() if cut else gloss
        row = [r["id"], one_line(r["headword"]), gloss, head.lower() if pw.get("gloss_lower") else head,
               cls, text, sorted(claimed.get(r["id"], [])) if only else 0,
               [f[0] if len(f) == 1 else f for f in map(json.loads, forms[r["id"]])], packed]
        if r["id"] in first:
            row.append(first[r["id"]])
        stem = one_line(r["stem"]) if carded or STEM & set(_map(ctx.wording.get("labels"))) else ""
        syl = [m[1] if m else "" for m in (ctx.mark(f[0]) for f in map(json.loads, forms[r["id"]]))]
        card = text
        if carded and cls and r["subtype"] and r["subtype"] not in skip and pw.get("subtype_pattern"):
            card += " " + paradigm_pages._fill(pw["subtype_pattern"], subtype=r["subtype"])
        # at fixed places after the chapter, which may be absent: the stem, the syllables,
        # (a closed kind's own glosses) and the name of the class and subtype
        tail = {10: stem, 11: syl if any(syl) else 0, 13: card if carded else 0}
        last = max((at for at, v in tail.items() if v), default=0)
        if last:
            row += [0] * (10 - len(row)) + [tail.get(at, 0) for at in range(10, last + 1)]
            ctx.counts[f"{kid}: forms marked for the script"] += sum(1 for s in syl if s)
        rows.append(row)
    classes = list(dict.fromkeys(r[4] for r in rows if r[4]))
    ctx.counts[f"{kid}: lexemes"] = len(rows)
    ctx.counts[f"{kid}: cells"] = n_cells
    ctx.counts[f"{kid}: cells recorded"] = n_recorded
    doc = {"page": one_line(pw.get("file")), "slots": slot_rows, "groups": [g[:2] for g in groups], "dflt": default,
           "classes": [[c, one_line(class_labels.get(c, c))] for c in classes],
           "u": unit_rows, "lex": rows}
    if drills:
        doc["drills"] = drills
    if one_line(kind.get("prompt")):
        doc["prompt"] = one_line(kind.get("prompt"))
    return doc


def _orthography(ctx: PageContext) -> dict:
    con = ctx.con
    file = one_line(ctx.wording.get("orthography")) or next(iter(
        r[0] for r in con.execute("SELECT file FROM grapheme ORDER BY rowid LIMIT 1")), "")
    records = {}
    for r in con.execute("SELECT section, key, data FROM model_record WHERE file = ? ORDER BY ord", (file,)):
        records.setdefault(r["section"], []).append((r["key"], json.loads(r["data"])))
    brk = next((v for _, v in records.get("break_marker", [])), "")
    fold = {k: bool(v) for k, v in records.get("fold", [])}
    return {"g": [r[0] for r in con.execute("SELECT grapheme FROM grapheme WHERE file = ? ORDER BY ord", (file,))],
            "brk": brk, "marks": [v for _, v in records.get("segment_markers", []) if v != brk],
            "strip": int(fold.get("marks", True)), "case": int(fold.get("case", True))}


def _control(key: str, label: str, inner: str) -> str:
    return (f'<div class="lkd-ctl" id="lkd-{key}-ctl"><label for="lkd-{key}">{escape(label)}</label>'
            f'{inner}</div>\n')


def render(ctx: PageContext) -> str:
    wording = ctx.wording
    labels = _map(wording.get("labels"))
    for key in NEEDED:
        _need(ctx, labels, key, f"labels: {key}")
    # a label that joins the items of a list keeps the spaces around it
    W = {str(k): str(v) if str(k).endswith("_join") else one_line(v) for k, v in labels.items() if one_line(v)}
    lects = [str(x) for x in _list(wording.get("lects"))]
    kinds = [k for k in _list(wording.get("kinds")) if isinstance(k, dict)]
    if not lects or not kinds:
        raise RenderError(f"page {ctx.page}: its wording needs {'kinds' if lects else 'lects'!r}")
    names = dict(ctx.con.execute("SELECT id, name FROM lect"))
    statuses = Statuses(ctx)
    chapters, first = _syllabus(ctx, lects)

    kind_rows, drilled, cited = [], [], paradigm_pages.Cited(ctx)
    for kind in kinds:
        closed = isinstance(kind.get("closed"), dict)
        doc = _closed_kind(ctx, kind, lects, statuses, cited) if closed \
            else _kind(ctx, kind, lects, statuses, first, cited)
        file = _need(ctx, kind, "file", f"kinds: {kind['id']}: file")
        target = doc.pop("page")
        ctx.add_file(file, _dump(doc) + "\n")
        drilled.append(set() if closed else {s[0] for s in doc["slots"]})
        if doc.get("drills"):
            for key in ("drill", "drill_forms"):
                _need(ctx, labels, key, f"labels: {key}")
        kind_rows.append([one_line(kind["id"]), one_line(kind.get("label") or kind["id"]), file,
                          target, int(bool(kind.get("claimed_only")))])
    shown = []
    for c in chapters:
        teaches = [i for i, slots in enumerate(drilled) if slots & set(c["slots"])]
        if teaches:
            shown.append([c["id"], c["title"], c["o"], sorted(set(c["slots"]) & set().union(*drilled)), teaches])
    ctx.counts["chapters"] = len(shown)

    data = {"w": W, "kinds": kind_rows, "lects": [[x, one_line(names.get(x) or x)] for x in lects],
            "statuses": statuses.rows, "recorded": statuses.at.get(RECORDED, -1), "chapters": shown,
            "orth": _orthography(ctx)}
    if ctx.tagger is not None:
        data["langs"] = [ctx.mark_lang(x) for x in lects]
    select = '<select id="lkd-{0}"></select>'
    controls = "".join(_control(key, W.get(key, ""), select.format(key))
                       for key in ("kind", "drill", "lect", "chapter", "pool", "group", "class") if W.get(key))
    notes = "".join(
        f'<details><summary>{escape(one_line(n.get("heading")))}</summary>\n'
        + "".join(f"<p>{marks(p)}</p>\n" for p in (_list(n.get("text")) or [n.get("text")]) if one_line(p))
        + "</details>\n" for n in _list(wording.get("notes")) if isinstance(n, dict) and one_line(n.get("heading")))
    answer = escape(W["answer"])
    body = (
        f'<div class="lkd"{" " + DRAWN if ctx.tagger is not None else ""}>\n'
        f'<div class="lkd-panel lkd-controls">\n{controls}'
        f'<div class="lkd-ctl"><button type="button" id="lkd-restart">{escape(W["restart"])}</button></div>\n'
        + (f'<div class="lkd-ctl"><button type="button" id="lkd-classcard">{escape(W["card"])}</button></div>\n'
           if W.get("card") else "")
        + f'<p class="note" id="lkd-note"></p></div>\n'
        f'<div class="lkd-panel" id="lkd-card">\n<p class="mute" id="lkd-prompt"></p>\n'
        f'<h2 id="lkd-hw"></h2>\n<p id="lkd-given" hidden></p>\n<p id="lkd-ask"></p>\n'
        f'<p class="mute" id="lkd-sub"></p>\n'
        f'<div class="lkd-row"><input id="lkd-guess" autocomplete="off" autocapitalize="off" autocorrect="off"'
        f' spellcheck="false" placeholder="{answer}" aria-label="{answer}">'
        f'<button type="button" id="lkd-check">{escape(W["check"])}</button>'
        f'<button type="button" id="lkd-show">{escape(W["show"])}</button>'
        + (f'<button type="button" id="lkd-hint">{escape(W["hint"])}</button>' if W.get("hint") else "")
        + '</div>\n' + ('<p class="note" id="lkd-hinted" aria-live="polite"></p>\n' if W.get("hint") else "") +
        f'<div id="lkd-verdict" aria-live="polite" hidden></div>\n'
        f'<p><button type="button" id="lkd-next" hidden>{escape(W["next"])}</button></p>\n</div>\n'
        f'<div class="lkd-panel lkd-meters">'
        + "".join(f'<div class="lkd-meter"><b id="lkd-m-{k}">0</b><span>{escape(W[k])}</span></div>'
                  for k in ("attempted", "got_right", "streak", "met"))
        + ('<div class="lkd-meter lkd-cover"><b id="lkd-m-coverage">0</b><span id="lkd-m-coverage-label"></span>'
           '<i class="lkd-bar"><i id="lkd-m-bar"></i></i></div>' if W.get("coverage") else "")
        + "</div>\n" + (f'<div class="lkd-panel">{notes}</div>\n' if notes else "") + "</div>\n"
        + (f'<noscript><p>{ctx.opt("noscript")}</p></noscript>\n' if ctx.opt("noscript") else "")
        + f'<script type="application/json" id="lkd-data">{_dump(data).replace("<", chr(92) + "u003c")}</script>\n'
        + f'<script>{(ASSETS / "trainer.js").read_text(encoding="utf-8")}</script>\n'
        + cited.switch())
    ctx.counts += Counter()                 # drop the counts that stayed at nothing
    return ctx.shell(body, (ASSETS / "trainer.css").read_text(encoding="utf-8") + paradigm_pages.cited_css())


PAGE = Page("paradigm-trainer", render)
