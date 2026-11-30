"""Cells from one lect's inflection file (format lect-inflection).

A slot holds ordered rows (`allomorphs`): the first whose `when` holds gives the shape, and
may drop graphemes, rewrite the stem, say there is no form (`none`), or move the stem to
another class (`yields`). A slot with `after` is built on the forms of the slots it names.
A slot with `paradigm` is a closed table: listed, not built. A template orders slots into
positions, and each word is built through them. A cell a slot builds on a word names the
lect as its paradigm, the name its words are filed under; a template's names the template. The engine reads these fields of the
format and no others.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from lectkit.generator import Cell, Form, Orth, apply_row, as_list, first_row

MAX_STACK = 4      # slots stacked by `after`, so the predicted set stays finite
MAX_PATH = 12      # slots along one template path
MAX_OVERT = 1      # overt suffixes in a template cell: the cells are a table, not a parse

_NONE = object()   # a row said there is no such form


@dataclass
class Host:
    """What a slot attaches to: a lexeme, or a filled cell of a closed table."""
    id: str
    form: Form
    feats: dict
    tier: str
    table: bool = False


def _admits(want, pos) -> bool:
    return want is None or str(pos) in {str(o) for o in as_list(want)}


class Inflection:
    def __init__(self, lect: str, slots: list[tuple[dict, str]],
                 templates: list[tuple[dict, str]], orth: Orth):
        self.lect, self.orth = lect, orth
        self.slots = [s for s, _ in slots]
        self.by_id = {s["id"]: s for s in self.slots}
        self.tier = {s["id"]: t for s, t in slots}
        self.templates = templates
        self.followers: dict[str, list[dict]] = {}
        for sl in self.slots:
            for prev in sl.get("after") or []:
                self.followers.setdefault(prev, []).append(sl)

    def apply(self, sl: dict, form: Form, feats: dict, prev: str):
        """(form, features) after the slot, None when no row matches, _NONE when the first
        matching row says the form doesn't exist."""
        hit = first_row(sl.get("allomorphs"), self.orth, form, feats, prev)
        if hit is None:
            return None
        i, row = hit
        if row.get("none"):
            return _NONE
        new = apply_row(self.orth, form, row,
                        (f"{sl['id']}#{i}", str(row.get("form") or ""), None, self.tier[sl["id"]]))
        nf = {**feats, **(sl.get("features") or {}), **(sl.get("yields") or {}),
              **(row.get("yields") or {})}
        return new, nf

    def cells(self, words: list[Host]) -> Iterator[Cell]:
        yield from self._slot_cells(words)
        yield from self._table_cells()
        for t, tier in self.templates:
            yield from self._template_cells(t, tier, words)

    # --- slots on the stem, and slots that follow them ---------------------------------

    def _slot_cells(self, words: list[Host]) -> Iterator[Cell]:
        for w in words:
            for sl in self.slots:
                after = sl.get("after")
                if "paradigm" in sl or not _admits(sl.get("pos"), w.feats.get("pos")) \
                        or (after and "stem" not in after):
                    continue
                got = self.apply(sl, w.form, w.feats, "stem")
                if got is _NONE:
                    continue
                if got is None:
                    yield Cell(w.id, sl["id"], self.lect, None, (w.tier, self.tier[sl["id"]]),
                               paradigm=self.lect)
                    continue
                form, feats = got
                if not sl.get("bound"):
                    yield Cell(w.id, sl["id"], self.lect, form, (w.tier,), paradigm=self.lect)
                yield from self._extend(w, form, feats, [sl["id"]])

    def _extend(self, host: Host, form: Form, feats: dict, path: list[str]) -> Iterator[Cell]:
        if len(path) >= MAX_STACK:
            return
        for nxt in self.followers.get(path[-1], []):
            if not host.table and not _admits(nxt.get("pos"), feats.get("pos")):
                continue
            got = self.apply(nxt, form, feats, path[-1])
            if got is None or got is _NONE:
                continue
            new, nf = got
            if not nxt.get("bound"):
                yield Cell(host.id, "+".join(path + [nxt["id"]]), self.lect, new, (host.tier,),
                           paradigm=None if host.table else self.lect)
            yield from self._extend(host, new, nf, path + [nxt["id"]])

    # --- closed tables -----------------------------------------------------------------

    def _table_hosts(self, tab: dict) -> Iterator[Host]:
        for cell, written in (tab.get("paradigm") or {}).items():
            if written:
                feats = {"pos": tab.get("pos"), "cell": cell, "table": tab["id"],
                         **(tab.get("features") or {}), **((tab.get("cells") or {}).get(cell) or {})}
                yield Host(f"{self.lect}:{tab['id']}.{cell}", Form(self.orth.split(str(written))),
                           feats, self.tier[tab["id"]], table=True)

    def _table_cells(self) -> Iterator[Cell]:
        for tab in self.slots:
            for cell, written in (tab.get("paradigm") or {}).items():
                yield Cell(f"{self.lect}:{tab['id']}", f"{tab['id']}.{cell}", self.lect,
                           Form(self.orth.split(str(written))) if written else None,
                           (self.tier[tab["id"]],), listed=True)
            for host in self._table_hosts(tab):
                yield from self._extend(host, host.form, host.feats, [f"table:{tab['id']}"])

    # --- templates ---------------------------------------------------------------------

    def _template_hosts(self, t: dict, words: list[Host]) -> Iterator[tuple[Host, int]]:
        for w in words:
            if _admits(t.get("pos"), w.feats.get("pos")):
                yield w, 0
        positions = [p["id"] for p in t["positions"]]
        for h in t.get("hosts") or []:
            tab = self.by_id.get(h["table"])
            start = positions.index(h["from"]) if h.get("from") in positions else 0
            for host in self._table_hosts(tab or {}):
                yield host, start

    def _next(self, t: dict, cur: int, used: int, path: list[str]) -> Iterator[tuple[int, int, dict]]:
        """(position, slots used there, slot) for every slot that may come next."""
        positions = t["positions"]
        for j in range(cur if used else cur + 1, len(positions)):
            p = positions[j]
            n_used = used if j == cur else 0
            if n_used < int(p.get("repeat") or 1):
                recent = path[len(path) - n_used:] if n_used else []
                for sid in p.get("slots") or []:
                    if sid not in recent and sid in self.by_id:
                        yield j, n_used + 1, self.by_id[sid]
            if p.get("required") and not (j == cur and used > 0):
                return

    def _template_cells(self, t: dict, tier: str, words: list[Host]) -> Iterator[Cell]:
        positions = t["positions"]

        def go(host, form, feats, path, cur, used, overt) -> Iterator[Cell]:
            if path and not any(p.get("required") for p in positions[cur + 1:]):
                yield Cell(host.id, "+".join(path), self.lect, form, (host.tier, tier),
                           paradigm=t["id"])
            for j, n_used, sl in self._next(t, cur, used, path):
                got = self.apply(sl, form, feats, path[-1] if path else "stem")
                if got is None or got is _NONE:
                    continue
                new, nf = got
                d = overt + (len(new.parts) > len(form.parts) or new.plain() != form.plain())
                if d <= MAX_OVERT and len(path) < MAX_PATH:
                    yield from go(host, new, nf, path + [sl["id"]], j, n_used, d)

        for host, start in self._template_hosts(t, words):
            yield from go(host, host.form, host.feats, [], start - 1, 0, 0)
