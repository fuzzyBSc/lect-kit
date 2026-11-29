"""The form generator's core: one derivation, spelt three ways.

Carries out knowledge/spec_workflow.md, "2. Paradigm". A form is a stem and the ordered
rule steps applied to it. The surface, the segmented form and the matching key all come
from that one derivation and differ only in how a boundary is written. Nothing here knows
a language: graphemes, vowels and markers come from the lect's orthography, and every
shape and condition from the model tables.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

DEFAULT_SEGMENT_MARKER = "-"     # where an orthography names no segment marker of its own


class GenError(ValueError):
    pass


def as_list(v: Any) -> list:
    return [] if v is None else list(v) if isinstance(v, (list, tuple)) else [v]


@dataclass(frozen=True)
class Orth:
    """What the generator needs of a spelling system."""
    graphemes: tuple[str, ...]            # longest first
    vowels: frozenset[str]
    break_marker: str = ""
    marker: str = DEFAULT_SEGMENT_MARKER
    breaks: tuple[str, ...] = ()          # graphemes the break marker stops a boundary spelling

    @classmethod
    def make(cls, graphemes: Iterable[tuple[str, str | None]], vowels: Iterable[str] = (),
             break_marker: str = "", markers: Iterable[str] = (),
             break_kinds: Iterable[str] | None = None, extra_breaks: Iterable[str] = ()) -> "Orth":
        """`graphemes` is (grapheme, kind) pairs. `break_kinds` limits the break marker to
        graphemes of those kinds; `extra_breaks` are letter sequences it also keeps apart."""
        pairs = [(str(g), k) for g, k in graphemes if g]
        kinds = None if break_kinds is None else set(break_kinds)
        breaks = [g for g, k in pairs if len(g) > 1 and (kinds is None or k in kinds)]
        marker = next((m for m in markers if m and m != break_marker), DEFAULT_SEGMENT_MARKER)
        return cls(tuple(sorted({g for g, _ in pairs}, key=lambda g: (-len(g), g))),
                   frozenset(vowels) | {g for g, k in pairs if k == "vowel"},
                   break_marker or "", marker,
                   tuple(dict.fromkeys(breaks + [str(b) for b in extra_breaks])))

    def segments(self, word: str) -> list[str]:
        """The graphemes of a spelling, longest match first. Segment markers are dropped."""
        w, out, i = word.replace(self.marker, ""), [], 0
        while i < len(w):
            g = next((g for g in self.graphemes if w.startswith(g, i)), w[i])
            out.append(g)
            i += len(g)
        return out

    def is_vowel(self, seg: str) -> bool:
        return seg in self.vowels

    def syllables(self, segs: list[str]) -> int:
        n, prev = 0, False
        for s in segs:
            v = self.is_vowel(s)
            n += v and not prev
            prev = v
        return n

    def fuses(self, a: str, b: str) -> bool:
        """Whether the letters either side of a boundary would read as one grapheme."""
        return any(a.endswith(g[:i]) and b.startswith(g[i:])
                   for g in self.breaks for i in range(1, len(g)))

    def spell(self, parts: Iterable[str], marked: bool = False) -> str:
        """Join parts: with the segment marker at each boundary, or unmarked, with the
        break marker only where the boundary letters would otherwise read as one grapheme."""
        out = ""
        for p in parts:
            if not p:
                continue
            if out and marked:
                out += self.marker
            elif out and self.break_marker and self.fuses(out, p):
                out += self.break_marker
            out += p
        return out

    def split(self, written: str) -> tuple[str, ...]:
        """A written form as parts: its own segment markers are boundaries."""
        return tuple(p for p in written.split(self.marker) if p)


Step = tuple          # (rule, shape, environment, tier)


@dataclass(frozen=True)
class Form:
    """A derivation: the parts in order and the rule steps that added or changed them."""
    parts: tuple[str, ...]
    steps: tuple[Step, ...] = ()
    lead: str = ""                        # words carried in front, unchanged

    def add(self, shape: str, *steps: Step) -> "Form":
        return Form(self.parts + ((shape,) if shape else ()), self.steps + steps, self.lead)

    def first(self, *steps: Step) -> "Form":
        return Form(self.parts, steps + self.steps, self.lead)

    def plain(self) -> str:
        return "".join(self.parts)

    def segs(self, orth: Orth) -> list[str]:
        return [g for p in self.parts for g in orth.segments(p)]

    def drop(self, orth: Orth, n: int) -> "Form":
        """Take `n` graphemes off the end."""
        parts = list(self.parts)
        while n > 0 and parts:
            segs = orth.segments(parts[-1])
            if len(segs) > n:
                parts[-1] = "".join(segs[:-n])
                break
            n -= len(segs)
            parts.pop()
        return Form(tuple(parts), self.steps, self.lead)

    def rewrite(self, rules: Any) -> "Form":
        """Apply the first rewrite whose pattern is found. A boundary inside the changed
        stretch is lost; the others keep their place."""
        old = self.plain()
        for rw in as_list(rules):
            if re.search(rw["pattern"], old):
                new = re.sub(rw["pattern"], rw["to"], old)
                break
        else:
            return self
        p = 0
        while p < min(len(old), len(new)) and old[p] == new[p]:
            p += 1
        s = 0
        while s < min(len(old), len(new)) - p and old[-1 - s] == new[-1 - s]:
            s += 1
        cuts, at = [], 0
        for part in self.parts[:-1]:
            at += len(part)
            if at <= p:
                cuts.append(at)
            elif at >= len(old) - s:
                cuts.append(at + len(new) - len(old))
        edges = [0] + sorted(set(cuts)) + [len(new)]
        return Form(tuple(new[a:b] for a, b in zip(edges, edges[1:]) if a < b), self.steps,
                    self.lead)

    def surface(self, orth: Orth) -> str:
        return self.lead + orth.spell(self.parts)

    def segmented(self, orth: Orth) -> str:
        return self.lead + orth.spell(self.parts, marked=True)


@dataclass
class Cell:
    """One (lexeme, slot, lect): its form, or why it has none."""
    lexeme: str
    slot: str
    lect: str
    form: Form | None
    tiers: tuple[str, ...]                # the lexeme's and every input's that isn't a step
    paradigm: str | None = None
    listed: bool = False
    reason: str | None = None
    alternants: list[Form] = field(default_factory=list)
    candidates: list[Form] = field(default_factory=list)   # what a lifted scope would build


_CONDITIONS = {"final", "after", "feature", "class", "syllables", "stem_ends", "lect"}


def matches(when: dict | None, orth: Orth, form: Form, feats: dict, prev: str = "stem") -> bool:
    """Whether a row's every condition holds for the word built so far."""
    if not when:
        return True
    unknown = set(when) - _CONDITIONS
    if unknown:
        raise GenError(f"a row is conditioned on {sorted(unknown)[0]!r}, which isn't a condition")
    segs = form.segs(orth)
    if "final" in when:
        last = segs[-1] if segs else ""
        if not any(o == last or (o == "vowel" and orth.is_vowel(last))
                   or (o == "consonant" and last and not orth.is_vowel(last))
                   for o in as_list(when["final"])):
            return False
    if "after" in when and str(prev) not in {str(o) for o in as_list(when["after"])}:
        return False
    for name, want in (when.get("feature") or {}).items():
        if str(feats.get(name)) not in {str(o) for o in as_list(want)}:
            return False
    for name in ("class", "lect"):
        if name in when and str(feats.get(name)) not in {str(o) for o in as_list(when[name])}:
            return False
    if "syllables" in when:
        n, want = orth.syllables(segs), when["syllables"]
        if (want == "even" and n % 2) or (want == "odd" and not n % 2) \
                or (isinstance(want, int) and n != want):
            return False
    if "stem_ends" in when and not any(form.plain().endswith(str(o))
                                       for o in as_list(when["stem_ends"])):
        return False
    return True


def first_row(rows: list[dict], orth: Orth, form: Form, feats: dict, prev: str = "stem"
              ) -> tuple[int, dict] | None:
    """(place, row) of the first row whose conditions hold, or None."""
    for i, row in enumerate(rows or []):
        if matches(row.get("when"), orth, form, feats, prev):
            return i, row
    return None


def apply_row(orth: Orth, form: Form, row: dict, step: Step) -> Form:
    """The form after a row: its stem changes first, then its shape."""
    if row.get("drop"):
        form = form.drop(orth, int(row["drop"]))
    if row.get("rewrite"):
        form = form.rewrite(row["rewrite"])
    return form.add(str(row.get("form") or ""), step)
