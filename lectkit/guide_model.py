"""What a guide page draws from the cells, the join and the constructions
(features/guide_pages.feature): an entry's paradigm, its construction frames, and whether
a cell was recorded or built.

A consumer: tables in, HTML out. A cell's state is the join's verdict on it
(`cell_attestation.status`) read with whether the cells stage built it a form:

    recorded    attested: a unit of the record holds the form
    shared      built, and a recorded spelling of it has not been told apart from another cell's
    built       a form, with no unit recorded for it
    ruled_out   a rule builds it and another forbids it
    empty       no rule reaches the cell

The words for each are the store's (`wording.paradigm`, `wording.cell_marks`,
`wording.frame` in render/guides.yaml); the kit holds none.
"""
from __future__ import annotations

import json
import re
import sqlite3
from html import escape

from lectkit import guide_checks, guide_words
from lectkit.site import RenderError, one_line

STATES = ("recorded", "shared", "built", "ruled_out", "empty")
_ROLE = re.compile(r"&lt;([^\W\d][\w-]*)&gt;")
CELLS = """
SELECT f.id, f.lexeme_id, f.slot, f.lect, f.surface, COALESCE(f.segmented, f.surface) AS shown,
       f.reason, {attested}
  FROM form f {join} WHERE f.lexeme_id = ?
"""


def fill(pattern: object, **values: object) -> str:
    out = str(pattern)
    for k, v in values.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def state(status: object, why: object, has_form: bool) -> str:
    """A cell's state, from the join's status for it and whether it has a form."""
    if status == "attested":
        return "recorded"
    if status == "impossible":
        return "ruled_out"
    if not has_form:
        return "empty"
    return "shared" if why in ("ambiguous", "contested") else "built"


class Model:
    """The model, cell and join tables as a guide page reads them."""

    def __init__(self, con: sqlite3.Connection, conf: dict, record: guide_checks.Record):
        self.con, self.conf, self.record = con, conf, record
        have = guide_words.tables(con)
        self.has_forms = "form" in have
        self.has_marks = "cell_attestation" in have
        self.has_frames = "construction_frame_cell" in have
        self._held: tuple[str | None, list] = (None, [])
        self.slots: dict[str, tuple[int, str]] = {}
        for name, ord_, grp in con.execute("SELECT name, ord, grp FROM slot ORDER BY slot_table, ord"):
            self.slots.setdefault(name, (ord_, grp or ""))
        self.lect_ord = {r[0]: (r[1], r[2]) for r in con.execute("SELECT id, ord, name FROM lect")}
        self.classes = {}
        if "lexeme_paradigm" in have:
            for lid, name, cls, sub in con.execute(
                    "SELECT lexeme_id, paradigm, class, subtype FROM lexeme_paradigm ORDER BY rowid"):
                self.classes.setdefault(lid, (name, cls, sub))
        self.by_headword: dict[str, list[str]] = {}
        for lid, hw in con.execute("SELECT id, headword FROM lexeme WHERE lect IS NULL ORDER BY ord"):
            self.by_headword.setdefault(one_line(hw), []).append(lid)
        self.licensed: dict[str, list] = {}
        for row in con.execute("SELECT file, id, name, gloss_frame, licence FROM construction "
                               "WHERE licence IS NOT NULL ORDER BY file, ord"):
            lic = json.loads(row["licence"])
            named = lic.get("lexeme") if isinstance(lic, dict) else None
            for lex in named if isinstance(named, list) else [named]:
                if lex:
                    self.licensed.setdefault(str(lex), []).append(row)

    # ── wording ──
    def words(self, section: str) -> dict:
        w = (self.conf.get("wording") or {}).get(section)
        if not isinstance(w, dict):
            raise RenderError(f"render/guides.yaml: wording needs {section!r}")
        return w

    def lect_code(self, lect: str) -> str:
        codes = (self.conf.get("lect_label") or {}).get("codes") or {}
        return one_line(codes.get(lect) or self.lect_ord.get(lect, (0, None))[1] or lect)

    def slot_label(self, slot: str, of: dict | None = None) -> str:
        """The words for a slot: a table's from `wording.slot_labels`, a paradigm's from
        its own wording's `slot_labels`. A slot with none is its name, spaced."""
        labels = (self.conf.get("wording") or {} if of is None else of).get("slot_labels") or {}
        return one_line(labels.get(slot) or slot.replace("_", " "))

    # ── cells ──
    def cells(self, lexeme: str) -> list[sqlite3.Row]:
        """A lexeme's cells in every lect, each with the join's verdict where there is one."""
        if not self.has_forms:
            return []
        if self._held[0] == lexeme:
            return self._held[1]
        sql = CELLS.format(
            attested="a.status, a.why, a.utterance_id, a.alternant, a.reason AS ruled"
            if self.has_marks else "NULL AS status, NULL AS why, NULL AS utterance_id, "
                                   "NULL AS alternant, NULL AS ruled",
            join="LEFT JOIN cell_attestation a ON a.form_id = f.id" if self.has_marks else "")
        self._held = (lexeme, self.con.execute(sql, (lexeme,)).fetchall())
        return self._held[1]

    def cell(self, lexeme: str, slot: str, lect: str | None) -> sqlite3.Row | None:
        return next((c for c in self.cells(lexeme) if c["slot"] == slot and c["lect"] == lect), None)

    def steps(self, form_id: int) -> list[sqlite3.Row]:
        return self.con.execute("SELECT rule, shape, env FROM form_step WHERE form_id = ? AND alt = 0 "
                                "ORDER BY pos", (form_id,)).fetchall()

    def alternants(self, form_id: int) -> list[str]:
        return [r[0] for r in self.con.execute(
            "SELECT COALESCE(segmented, surface) FROM form_alternant WHERE form_id = ? ORDER BY ord",
            (form_id,))]

    def stacked(self, slot: str) -> set[str]:
        """The slots built on a slot, as the slot tables themselves say:

        - a slot whose `stem` is the slot (the generation rules' base link, written
          `<namespace>.<slot>`);
        - the cell a generation file's `continuations` operation names for a pair the
          continuation table lets follow the slot;
        - a slot of the same table whose parts begin with all of the slot's parts but its
          last, where the slot has more than one part: it shares the slot's stem-building
          parts and ends differently.

        And the slots built on those. Nothing is read from a slot's name."""
        if not hasattr(self, "_built_on"):
            on: dict[str, set[str]] = {}
            parts: dict[tuple[str, str], list[str]] = {}
            rows = self.con.execute("SELECT slot_table, name, data FROM slot").fetchall()
            for table, name, part in self.con.execute(
                    "SELECT slot_table, slot, part FROM slot_part WHERE alt = 0 ORDER BY slot_table, slot, ord"):
                parts.setdefault((table, name), []).append(part)
            names = {(t, n) for t, n, _ in rows}
            for table, name, data in rows:
                stem = str(json.loads(data).get("stem") or "")
                if "." in stem and (table, stem.partition(".")[2]) in names:
                    on.setdefault(stem.partition(".")[2], set()).add(name)
            for (table, name), mine in parts.items():
                for (other_table, other), theirs in parts.items():
                    lead = theirs[:-1]
                    if table == other_table and name != other and lead and mine[:len(lead)] == lead:
                        on.setdefault(other, set()).add(name)
            have = guide_words.tables(self.con)
            if "continuation" in have and "model_record" in have:
                for (data,) in self.con.execute("SELECT data FROM model_record WHERE section = 'build'"):
                    op = json.loads(data)
                    if not isinstance(op, dict) or op.get("operation") != "continuations" or not op.get("cell"):
                        continue
                    src = [str(x) for x in op.get("rows") or []][:2]
                    for frm, to in self.con.execute(
                            "SELECT from_slot, to_slot FROM continuation WHERE file = ? AND section = ?"
                            " AND from_slot IS NOT NULL AND to_slot IS NOT NULL", (src + ["", ""])[:2]):
                        on.setdefault(frm, set()).add(str(op["cell"]).replace("{from}", frm).replace("{to}", to))
            self._built_on = on
        out, todo = set(), [slot]
        while todo:
            for nxt in self._built_on.get(todo.pop(), ()):
                if nxt != slot and nxt not in out:
                    out.add(nxt)
                    todo.append(nxt)
        return out

    def order(self, slot: str) -> tuple:
        return (slot not in self.slots, self.slots.get(slot, (0, ""))[0], slot)


# ── the mark on a cell of a table ──
def mark(m: Model, cell: sqlite3.Row | None, used: dict[str, dict]) -> tuple[str, str]:
    """(class, mark HTML) for one cell of a table, by the store's `wording.cell_marks`. The
    marks used are gathered in `used`, for the key under the table."""
    marks = (m.conf.get("wording") or {}).get("cell_marks")
    if cell is None or not m.has_marks or not isinstance(marks, dict):
        return "", ""
    st = state(cell["status"], cell["why"], cell["surface"] is not None)
    how = marks.get(st) if isinstance(marks.get(st), dict) else {}
    if how:
        used[st] = how
    sign = one_line(how.get("mark"))
    return f"is-{st.replace('_', '-')}", f'<sup class="c-m">{escape(sign)}</sup>' if sign else ""


def legend(used: dict[str, dict]) -> str:
    """The key to the marks a table used: each mark and what the store says it means."""
    items = [f'<span class="c-key">{("<sup>" + escape(one_line(how.get("mark"))) + "</sup> ") if how.get("mark") else ""}'
             f'{escape(one_line(how.get("label")))}</span>'
             for st, how in ((s, used[s]) for s in STATES if s in used) if how.get("label")]
    return f'<p class="c-legend">{" ".join(items)}</p>' if items else ""


# ── an entry's paradigm ──
def _lect_cell(m: Model, b, w: dict, c: sqlite3.Row, own_form: bool) -> tuple[str, str]:
    """(state, HTML) of one lect's cell of a paradigm row."""
    st = state(c["status"], c["why"], c["surface"] is not None)
    b.counts[f"paradigm cells {st.replace('_', ' ')}"] += 1
    parts = [f'<span class="p-mark">{escape(one_line(w.get(st) or st.replace("_", " ")))}</span>']
    if own_form and c["surface"] is not None:
        parts.insert(0, f"<code>{escape(c['shown'])}</code>")
    if st == "recorded":
        alts = m.alternants(c["id"])
        if c["alternant"] is not None and c["alternant"] < len(alts) and w.get("recorded_as"):
            parts.append(f'{escape(one_line(w["recorded_as"]))} <code>{escape(alts[c["alternant"]])}</code>')
        row = m.record.by_utterance.get(c["utterance_id"])
        if row is not None:
            parts.append(f'<span class="c-cite">{b.citation_line(row)}</span>')
    elif st in ("ruled_out", "empty") and (c["ruled"] or c["reason"]):
        parts.append(f'<span class="p-why">{b.inline(c["ruled"] or c["reason"])}</span>')
    elif own_form:
        parts.append(_steps(m, w, c["id"]))
    return st, " ".join(p for p in parts if p)


def _steps(m: Model, w: dict, form_id: int) -> str:
    """How a form was built: each rule and the shape it added, in the store's wording."""
    pattern = w.get("step")
    steps = m.steps(form_id) if pattern else []
    text = str(w.get("step_join") or " + ").join(
        fill(pattern, rule=s["rule"], shape=s["shape"], env=s["env"] or "") for s in steps)
    return f'<span class="p-steps">{escape(" ".join(text.split()))}</span>' if steps else ""


def _row(m: Model, b, w: dict, label: str, cells: list[sqlite3.Row], lects: list[str]) -> str:
    by = {c["lect"]: c for c in cells}
    forms = {by[x]["shown"] for x in lects if x in by and by[x]["surface"] is not None}
    shared = len(forms) == 1 and len({tuple(tuple(s) for s in m.steps(by[x]["id"]))
                                      for x in lects if x in by and by[x]["surface"] is not None}) == 1
    first = next((by[x] for x in lects if x in by and by[x]["surface"] is not None), None)
    form = ""
    if shared:
        alts = list(dict.fromkeys(a for x in lects if x in by for a in m.alternants(by[x]["id"])))
        also = f' <span class="p-alt">{escape(one_line(w.get("also")))} ' \
               + ", ".join(f"<code>{escape(a)}</code>" for a in alts) + "</span>" \
            if alts and w.get("also") else ""
        built = any(state(by[x]["status"], by[x]["why"], True) in ("built", "shared")
                    for x in lects if x in by and by[x]["surface"] is not None)
        form = f"<code>{escape(first['shown'])}</code>{also}" \
               + (" " + _steps(m, w, first["id"]) if built else "")
    made = [_lect_cell(m, b, w, by[x], not shared) if x in by else ("empty", "") for x in lects]
    tds, at = "", 0
    while at < len(made):          # neighbours that say the same thing are one cell
        end = at + 1
        while end < len(made) and made[end] == made[at]:
            end += 1
        st, inner = made[at]
        span = f' colspan="{end - at}"' if end - at > 1 else ""
        tds += f'<td class="is-{st.replace("_", "-")}"{span}>{inner}</td>'
        at = end
    return f'<tr><th scope="row">{label}</th><td class="p-form">{form.strip()}</td>{tds}</tr>'


def _shown(m: Model, slot: str, cells: list[sqlite3.Row], rule: object) -> bool:
    """Whether a row of the paradigm is shown, by the store's `paradigm.show` rule. With no
    rule, every row that has a form or a reason is."""
    states = {state(c["status"], c["why"], c["surface"] is not None) for c in cells}
    if not isinstance(rule, dict):
        return any(c["surface"] is not None or c["reason"] or c["ruled"] for c in cells)
    if m.slots.get(slot, (0, ""))[1] in [str(g) for g in rule.get("groups") or []]:
        return True
    if (rule.get("recorded") and "recorded" in states) or (rule.get("ruled_out") and "ruled_out" in states):
        return True
    return bool(rule.get("differing")) and len({c["shown"] for c in cells if c["surface"] is not None}) > 1


def _table(m: Model, b, w: dict, head: list[str], rows: list[str], lects: list[str]) -> str:
    cols = "".join(f'<th scope="col">{escape(m.lect_code(x))}</th>' for x in lects)
    line = " · ".join(h for h in head if h)
    return ('<div class="paradigm">\n' + (f'<p class="p-head">{line}</p>\n' if line else "")
            + f'<table class="forms"><thead><tr><th scope="col">{escape(one_line(w.get("slot")))}</th>'
              f'<th scope="col">{escape(one_line(w.get("form")))}</th>{cols}</tr></thead>\n'
              f'<tbody>{"".join(rows)}</tbody></table>\n</div>')


def _lects(m: Model, cells: list[sqlite3.Row]) -> list[str]:
    return sorted({c["lect"] for c in cells}, key=lambda x: (m.lect_ord.get(x, (1 << 30, None))[0], x))


def paradigm_of(m: Model, b, lexeme: str, only: str | None = None) -> str:
    """One lexeme's paradigm as a table: a row per slot, a column per lect the cells stage
    built it in. `only` keeps the one slot a derived word is the form of, and the slots the
    slot tables build on it (`Model.stacked`), which are the derived word's own cells. The
    one slot always shows; the cells built on it show by the store's rule, as any row."""
    w = m.words("paradigm")
    keep = None if only is None else {only} | m.stacked(only)
    cells = [c for c in m.cells(lexeme) if keep is None or c["slot"] in keep]
    if only is not None:
        b.counts["cells stacked on a derived word's slot"] += len(
            {c["slot"] for c in cells if c["slot"] != only and (c["surface"] or c["reason"] or c["ruled"])})
        cells = [c for c in cells if c["slot"] == only or c["surface"] or c["reason"] or c["ruled"]]
    by_slot: dict[str, list] = {}
    for c in cells:
        by_slot.setdefault(c["slot"], []).append(c)
    lects = _lects(m, cells)
    rule = (m.conf.get("paradigm") or {}).get("show")
    shown = [s for s in sorted(by_slot, key=m.order) if s == only or _shown(m, s, by_slot[s], rule)]
    if not shown:
        return ""
    name, cls, sub = m.classes.get(lexeme, (None, None, None))
    patterns = w.get("class") if isinstance(w.get("class"), dict) else {}
    head = [escape(fill(patterns[name], **{"class": f"{cls}({sub})" if sub else cls}))
            if cls and patterns.get(name) else "",
            escape(fill(w["shown"], shown=len(shown), cells=len(by_slot))) if w.get("shown") else ""]
    b.counts["paradigm rows shown"] += len(shown)
    b.counts["paradigm rows not shown"] += len(by_slot) - len(shown)
    return _table(m, b, w, head, [_row(m, b, w, escape(m.slot_label(s, w)), by_slot[s], lects)
                                  for s in shown], lects)


def exemplars(m: Model, b, spec: object) -> str:
    """A paradigm for an entry about no one lexeme: the slots its frontmatter names, on the
    lexemes it names as examples ({label: a lexeme's id or its headword})."""
    w = m.words("paradigm")
    spec = spec if isinstance(spec, dict) else {}
    slots = [str(s) for s in spec.get("slots") or []]
    named = spec.get("exemplars") if isinstance(spec.get("exemplars"), dict) else {}
    found = []
    for label, name in named.items():
        ids = [str(name)] if m.cells(str(name)) else m.by_headword.get(one_line(name), [])
        cells = m.cells(ids[0]) if len(ids) == 1 else []
        hw = b.lexemes.get(ids[0], (name, None))[0] if cells else name
        for s in slots:
            mine = [c for c in cells if c["slot"] == s]
            if not mine:
                b.counts["paradigm examples with no cell"] += 1
                continue
            found.append((f"<code>{escape(one_line(hw))}</code> <span class=\"p-of\">"
                          f"{escape(m.slot_label(s, w))} · {escape(one_line(label))}</span>", mine))
    lects = _lects(m, [c for _, mine in found for c in mine])
    rows = [_row(m, b, w, label, mine, lects) for label, mine in found]
    b.counts["paradigm rows shown"] += len(rows)
    return _table(m, b, w, [], rows, lects) if rows else ""


def paradigm(m: Model, b, lexemes: list[str], spec: object = None) -> str:
    """The paradigm of the lexemes a guide is about, or of the examples it names."""
    out = []
    for lex in lexemes:
        base = m.con.execute("SELECT base_id, slot FROM lexeme_derivation WHERE lexeme_id = ?",
                             (lex,)).fetchone()
        own = paradigm_of(m, b, lex)
        if not own and base is not None and base["base_id"] and base["slot"]:
            own = paradigm_of(m, b, base["base_id"], base["slot"])
            note = m.words("paradigm").get("form_of")
            if own and note:
                hw = b.lexemes.get(base["base_id"], (base["base_id"], None))[0]
                own = f'<p class="p-of">{escape(fill(note, slot=m.slot_label(base["slot"], m.words("paradigm")), base=one_line(hw)))}</p>\n' + own
        out += [own] if own else []
    if not lexemes and spec:
        made = exemplars(m, b, spec)
        out += [made] if made else []
    b.counts["entries given a paradigm"] += bool(out)
    return "\n".join(out)


# ── construction frames ──
def _marking(m: Model, raw: object) -> str:
    out = []
    for alt in json.loads(raw) if raw else []:
        slot = alt.get("slot") or alt.get("slot_unmodelled") if isinstance(alt, dict) else None
        if slot:
            out.append(f"{alt['host']}: {slot}" if alt.get("host") else str(slot))
    return " | ".join(out)


def frames(m: Model, b, lexemes: list[str]) -> str:
    """The constructions the guide's lexemes license: each one's name and frame, its roles
    and how each is marked, and what the record says of the frame in each lect."""
    out = []
    for lex in lexemes:
        for con in m.licensed.get(lex, []):
            w = m.words("frame")
            roles = "".join(
                f"<tr><td>{escape(one_line(r['name']))}</td><td>{escape(_marking(m, r['marking']))}</td></tr>"
                for r in m.con.execute("SELECT name, marking FROM construction_role WHERE file = ? "
                                       "AND construction_id = ? ORDER BY ord", (con["file"], con["id"])))
            said = _ROLE.sub(lambda r: f"<var>{r.group(1).replace('_', ' ')}</var>",
                             escape(one_line(con["gloss_frame"]), quote=False))
            words = w.get("statuses") if isinstance(w.get("statuses"), dict) else {}
            held = sorted(m.con.execute(
                "SELECT lect, status, utterances FROM construction_frame_cell "
                "WHERE construction_id = ? AND lexeme = ?", (con["id"], lex)).fetchall()
                if m.has_frames else [], key=lambda c: (m.lect_ord.get(c["lect"], (1 << 30,))[0], c["lect"]))
            cells = [fill(w.get("cell") or "{lect}: {status}", lect=m.lect_code(c["lect"]),
                          status=one_line(words.get(c["status"]) or c["status"]), units=c["utterances"])
                     for c in held]
            b.counts["frames shown"] += 1
            out.append(
                f'<div class="frame">\n<p><strong>{b.inline(con["name"] or con["id"])}</strong>'
                + (f" — {said}" if said else "") + "</p>\n"
                + (f'<table class="forms"><thead><tr><th scope="col">{escape(one_line(w.get("role")))}</th>'
                   f'<th scope="col">{escape(one_line(w.get("marking")))}</th></tr></thead>'
                   f"<tbody>{roles}</tbody></table>\n" if roles else "")
                + (f'<p class="c-frame">{escape("; ".join(cells))}</p>\n' if cells else "") + "</div>")
    return "\n".join(out)
