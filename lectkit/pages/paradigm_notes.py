"""What the model says of a lexeme beside its cells, for a paradigm page
(features/page_paradigm_pages.feature, scenarios 19 to 25).

Everything here is read from model tables the page's wording points at. The module holds
no property name, record name, label or sentence: the wording's `notes` section gives them.

    notes:
      subclass:    property     the lexeme_property that holds a lexeme's subclass
                   descriptions {file, section}: model records, subclass -> description
                   facts        {record: {file, section}, show: [{field, label, values}]}:
                                a model record for each subclass, and the fields shown as
                                a line each, a value in the words `values` gives it
      pairs:       records      {file, section}: model records, each a set of lexemes
                   members      the field holding the members (a list of mappings)
                   member       the field of a member that names a headword
                   type, mechanism, confidence     the fields of a record
                   types, mechanisms               {value: words}
                   mechanism_skip                  mechanisms left unsaid
                   flags                           {confidence: words}; others are unflagged
                   fallback     {rows: {file, section}, field}: a lexeme in no record takes
                                this field of its own rule row as its pair text
      exceptions:  rows         {file, section}: rule rows by headword
                   labels       the field of a row that lists its labels
                   descriptions {file, section}: model records, label -> description
                   mark         what the list shows beside such a lexeme
      merged:      property     the lexeme_property naming lexemes this one stands for. One is
                                shown where the register still holds it, by its headword and
                                gloss. An id the register no longer holds is named by no
                                table, so it is left out and counted
      closed:      table        {file, section} of closed_paradigm
                   cells        {cell: label, or {label, gloss}}
                   internal     [patterns]: a family's or a cell's note any of these finds
                                is the model's working note (it cites a working file, say),
                                and is held back and counted
      differs:     lect         the lect whose cell is flagged where it departs from another
                   note         the sentence under a table that has such a cell

A pointer `{file, section}` is a file path and a top-level key as the model stage keeps them.
"""
from __future__ import annotations

import json
import re

from lectkit.site import PageContext, RenderError, one_line


def _map(v: object) -> dict:
    return v if isinstance(v, dict) else {}


def _word(v: object) -> str:
    """A model value as a wording file can key it: true, false, or the text."""
    return {True: "true", False: "false"}.get(v, None) if isinstance(v, bool) else one_line(v)


def _keyed(d: object) -> dict[str, str]:
    return {_word(k): one_line(v) for k, v in _map(d).items()}


def _records(ctx: PageContext, ptr: object) -> list[tuple[str, object]]:
    """(key, value) of the model records a pointer names, in the file's order."""
    p = _map(ptr)
    return [(r["key"], json.loads(r["data"])) for r in ctx.con.execute(
        "SELECT key, data FROM model_record WHERE file = ? AND section = ? ORDER BY ord, rowid",
        (str(p.get("file")), str(p.get("section"))))]


def _rows(ctx: PageContext, ptr: object) -> dict[str, dict]:
    """{headword: the row} of the rule rows a pointer names; the first row of a headword."""
    p, out = _map(ptr), {}
    for r in ctx.con.execute("SELECT headword, data FROM rule_row WHERE file = ? AND section = ?"
                             " ORDER BY ord, rowid", (str(p.get("file")), str(p.get("section")))):
        d = json.loads(r["data"])
        if isinstance(d, dict):
            out.setdefault(r["headword"], d)
    return out


def _properties(ctx: PageContext, name: object, ids: set) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for r in ctx.con.execute("SELECT lexeme_id, value FROM lexeme_property WHERE name = ?"
                             " ORDER BY lexeme_id, ord", (str(name),)):
        if r["lexeme_id"] in ids and r["value"] not in (None, ""):
            out.setdefault(r["lexeme_id"], []).append(str(r["value"]))
    return out


class Notes:
    """The notes of one page's lexemes. `lexemes` are the page's rows (id, headword, gloss),
    `lect_at` the place of each lect among the page's columns."""

    def __init__(self, ctx: PageContext, lexemes: list, lect_at: dict, labels: dict):
        self.ctx, self.lect_at = ctx, lect_at
        self.conf = conf = _map(ctx.wording.get("notes"))
        self.rows = {r["id"]: r for r in lexemes}
        self.by_head: dict[str, list[str]] = {}
        for r in lexemes:
            self.by_head.setdefault(r["headword"], []).append(r["id"])
        ids = set(self.rows)

        def need(section: str, key: str) -> None:
            if section in conf and not one_line(labels.get(key)):
                raise RenderError(f"page {ctx.page}: its wording needs 'labels: {key}'")
        need("subclass", "subclass")
        need("merged", "merged")
        need("closed", "closed_heading")

        sub = _map(conf.get("subclass"))
        self.subclass = {k: v[0] for k, v in _properties(ctx, sub.get("property"), ids).items()} if sub else {}
        described = {k: one_line(v) for k, v in _records(ctx, sub.get("descriptions"))} if sub else {}
        self.subclasses = [[s, described.get(s, "")] for s in
                           [*(k for k in described if k in set(self.subclass.values())),
                            *sorted(set(self.subclass.values()) - set(described))]]
        facts = _map(sub.get("facts"))
        self.fact_rows = {k: v for k, v in _records(ctx, facts.get("record")) if isinstance(v, dict)} \
            if facts else {}
        self.fact_show = [f for f in facts.get("show") or [] if isinstance(f, dict)]

        self.pairs = self._pairs(_map(conf.get("pairs")))
        exc = _map(conf.get("exceptions"))
        self.exc_rows = _rows(ctx, exc.get("rows")) if exc else {}
        self.exc_field = str(exc.get("labels") or "")
        self.exc_text = {k: one_line(v) for k, v in _records(ctx, exc.get("descriptions"))} if exc else {}
        self.exc_mark = one_line(exc.get("mark"))
        merged = _map(conf.get("merged"))
        self.merged = _properties(ctx, merged.get("property"), ids) if merged else {}
        self.closed = self._closed(_map(conf.get("closed")))
        differs = _map(conf.get("differs"))
        self.differs = lect_at.get(str(differs.get("lect")), -1) if differs else -1
        self.differs_note = one_line(differs.get("note"))

    # ── pairs ──

    def _pairs(self, conf: dict) -> dict[str, list]:
        ctx, out = self.ctx, {}
        if not conf:
            return out
        field = lambda name: str(conf.get(name) or name)            # noqa: E731
        types, mechs, flags = (_keyed(conf.get(k)) for k in ("types", "mechanisms", "flags"))
        unsaid = {_word(x) for x in conf.get("mechanism_skip") or []}
        for _, rec in _records(ctx, conf.get("records")):
            if not isinstance(rec, dict):
                continue
            names = [one_line(m.get(field("member"))) for m in rec.get(field("members")) or []
                     if isinstance(m, dict) and m.get(field("member"))]
            kind, mech = _word(rec.get(field("type"))), _word(rec.get(field("mechanism")))
            if kind and kind not in types:
                ctx.counts["pair types with no wording"] += 1
            for name in names:
                others = []
                for other in (n for n in names if n != name):
                    there = self.by_head.get(other) or [None]
                    others += [[i, other, one_line(self.rows[i]["gloss"]) if i else ""] for i in there]
                for lid in self.by_head.get(name, []):
                    out.setdefault(lid, []).append([
                        types.get(kind, kind), flags.get(_word(rec.get(field("confidence"))), ""), others,
                        "" if mech in unsaid else mechs.get(mech, mech)])
        fallback = _map(conf.get("fallback"))
        if fallback:
            own = _rows(ctx, fallback.get("rows"))
            for head, ids in self.by_head.items():
                text = one_line(_map(own.get(head)).get(str(fallback.get("field"))))
                for lid in ids:
                    if text and lid not in out:
                        out[lid] = [["", "", [[None, text, ""]], ""]]
        return out

    # ── a closed table ──

    def _closed(self, conf: dict) -> dict[str, dict]:
        ctx, out = self.ctx, {}
        if not conf:
            return out
        ptr = _map(conf.get("table"))
        where = (str(ptr.get("file")), str(ptr.get("section")))
        labels = {str(k): (v if isinstance(v, dict) else {"label": v}) for k, v in _map(conf.get("cells")).items()}
        known = {r["id"]: r for r in ctx.con.execute("SELECT id, headword, gloss FROM lexeme")}
        try:
            internal = [re.compile(str(x)) for x in conf.get("internal") or []]
        except re.error as e:
            raise RenderError(f"page {ctx.page}: notes: closed: internal: a pattern is no regular expression ({e})")
        held = [0]

        def note(v: object) -> str:
            text = one_line(v)
            if text and any(p.search(text) for p in internal):
                held[0] += 1
                return ""
            return text.replace("`", "")
        claimed: dict[str, list[int]] = {}
        for r in ctx.con.execute("SELECT lexeme_id, lect FROM lexeme_attestation WHERE claimed = 1"):
            if r["lect"] in self.lect_at:
                claimed.setdefault(r["lexeme_id"], []).append(self.lect_at[r["lect"]])
        families = ctx.con.execute("SELECT family, stem, note FROM closed_paradigm WHERE file = ?"
                                   " AND section = ? ORDER BY ord", where).fetchall()
        cells: dict[str, list] = {}
        for r in ctx.con.execute("SELECT family, cell, filled_by, data FROM closed_paradigm_cell WHERE file = ?"
                                 " AND section = ? ORDER BY family, ord", where):
            cells.setdefault(r["family"], []).append(
                (r["cell"], r["filled_by"], note(_map(json.loads(r["data"] or "{}")).get("note"))))
        family_note = {fam["family"]: note(fam["note"]) for fam in families}
        if held[0]:
            ctx.counts["closed table notes held back as internal"] += held[0]
        for fam in families:
            mine = cells.get(fam["family"], [])
            for lid in {f for _, f, _ in mine if f in self.rows}:
                rows = []
                for cell, filler, note in mine:
                    w = labels.get(cell, {})
                    if cell not in labels:
                        ctx.counts["closed cells with no label"] += 1
                    k = known.get(filler)
                    rows.append([one_line(w.get("label") or cell), one_line(w.get("gloss")), note,
                                 *([one_line(k["headword"]), one_line(k["gloss"]), sorted(claimed.get(filler, [])),
                                    2 if filler == lid else int(filler in self.rows), filler] if k else [])])
                out.setdefault(lid, {"f": fam["family"], "st": one_line(fam["stem"]),
                                     "n": family_note[fam["family"]], "c": rows})
        return out

    # ── what goes out ──

    def row(self, lid: str) -> list:
        """What a lexeme's row in the page's list carries: its subclass, and whether the
        model lists it as an exception."""
        head = self.rows[lid]["headword"]
        return [self.subclass.get(lid, ""), int(bool(self._labels(head)))]

    def _labels(self, head: str) -> list[str]:
        return [one_line(x) for x in _map(self.exc_rows.get(head)).get(self.exc_field) or []]

    def of(self, lid: str) -> dict:
        """What a lexeme's file carries."""
        ctx, out = self.ctx, {}
        sub = self.subclass.get(lid)
        if sub:
            out["sc"] = sub
            facts = []
            for f in self.fact_show:
                value = _map(self.fact_rows.get(sub)).get(str(f.get("field")))
                if value is None:
                    continue
                words = _keyed(f.get("values"))
                if _word(value) not in words:
                    ctx.counts["subclass facts with no wording"] += 1
                facts.append([one_line(f.get("label")), words.get(_word(value), _word(value))])
            if facts:
                out["fa"] = facts
        labels = self._labels(self.rows[lid]["headword"])
        if labels:
            out["x"] = [self.exc_text.get(x, x) for x in labels]
        if lid in self.pairs:
            out["pr"] = self.pairs[lid]
        if lid in self.merged:
            known = {r["id"]: r for r in ctx.con.execute(
                "SELECT id, headword, gloss FROM lexeme WHERE id IN (%s)"
                % ",".join("?" * len(self.merged[lid])), self.merged[lid])}
            named = [[one_line(known[m]["headword"]), one_line(known[m]["gloss"])]
                     for m in self.merged[lid] if m in known]
            if len(named) < len(self.merged[lid]):
                ctx.counts["merged lexemes no table names"] += len(self.merged[lid]) - len(named)
            if named:
                out["mg"] = named
        if lid in self.closed:
            out["pd"] = self.closed[lid]
        return out

    def flag(self, cells: dict, forms: dict, cols: list[int]) -> None:
        """Flag the chosen lect's cell of each slot where its form departs from another
        column's. `forms` is {slot: [surface or None for each lect]}; `cells` is changed."""
        at = self.differs
        if at < 0 or at not in cols:
            return
        for slot, row in forms.items():
            mine = row[at]
            if mine and any(row[i] and row[i] != mine for i in cols if i != at):
                v = cells[slot][at]
                cells[slot][at] = [v, {"d": 1}] if isinstance(v, int) else [v[0], {**v[1], "d": 1}]

    def data(self) -> dict:
        """What the page's own data carries."""
        out: dict = {}
        if self.subclasses:
            out["subs"] = self.subclasses
        if self.exc_mark:
            out["xmark"] = self.exc_mark
        if self.differs >= 0:
            out["differs"] = [self.differs, self.differs_note]
        return out
