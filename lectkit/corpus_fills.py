"""A corpus document several stores hold: gaps, fills and added units.

Carries out knowledge/spec_classification.md, "Layered documents across tiers", as far as
it is built (features/corpus_layers.feature). The lowest store that holds a document holds
the document. A higher store's file at the same path is its layer, and holds only what
that tier adds:

- **Added units.** The layer's body holds whole units the document doesn't have, written
  as the document's own units are. Its frontmatter may say where each goes:
  `layer: {follows: {anchor: the anchor it comes after}}`. A unit with no entry goes by
  its own time, where the corpus map says how an anchor gives a recording and a time
  (`anchor_parts`) and the document has timed units, so nothing of the lower document is
  repeated. Failing that it comes straight after the layer's unit before it, and the
  layer's first such unit opens the document. A unit that sat first under one of the
  document's headings can't be told from its time alone, so the layer may say the unit it
  comes straight before instead (`layer: {precedes: {anchor: anchor}}`), and it then
  reads under that unit's heading. A layer never writes a unit the document already has.
- **Fills.** Where the document is written with a redaction or a substitute, the store's
  corpus map says how such a stretch is marked (`gaps: {mark: pattern}`, a pattern with
  the groups `id` and `shown`). A reader who can't see the fill reads what the mark
  shows. A layer's frontmatter gives what was there: `layer: {fills: {id: text}}`. A
  reader of that tier reads the document with the text in place.

Nothing here reads a store. The corpus stage does (lectkit/stages/corpus.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

KEY = "layer"                   # the frontmatter field of a layer that says what it adds
FOLLOWS = "follows"             # under KEY: {a unit the layer adds: the unit it comes after}
PRECEDES = "precedes"           # under KEY: {a unit the layer adds: the unit it comes straight before}
JOINS = (FOLLOWS, PRECEDES)     # anchors that place a unit: join fields, never material
STAND_IN = "stand-in"           # the status of a word shown in place of one the reader can't see


class FillError(ValueError):
    pass


def mark_pattern(text: object, where: str) -> re.Pattern:
    """A store's gap mark, compiled. It needs the groups `id` and `shown`."""
    try:
        pat = re.compile(str(text))
    except re.error:
        raise FillError(f"{where}: gaps: mark is not a pattern") from None
    if not {"id", "shown"} <= set(pat.groupindex):
        raise FillError(f"{where}: gaps: mark needs the groups id and shown")
    return pat


@dataclass
class Layer:
    """What one higher tier's copy of a document says it adds."""
    tier: str
    fills: dict[str, str] = field(default_factory=dict)
    follows: dict[str, str] = field(default_factory=dict)
    precedes: dict[str, str] = field(default_factory=dict)

    @classmethod
    def of(cls, tier: str, fm: dict, rel: str) -> "Layer":
        said = fm.get(KEY)
        if said is None:
            return cls(tier)
        if not isinstance(said, dict) or set(said) - {"fills", *JOINS}:
            raise FillError(f"{rel}: {tier}'s {KEY} holds fills, follows and precedes, and nothing else")
        out = cls(tier)
        for name in ("fills", *JOINS):
            held = said.get(name) or {}
            if not isinstance(held, dict) or not all(isinstance(v, str) for v in held.values()):
                raise FillError(f"{rel}: {tier}'s {KEY}: {name} maps a name to text")
            setattr(out, name, {str(k): v for k, v in held.items()})
        return out


def resolve(mark: re.Pattern | None, text: str, fills: dict[str, str]) -> str:
    """`text` with each gap mark replaced by its fill, or by what it shows."""
    if mark is None:
        return text
    return mark.sub(lambda m: fills.get(m["id"], m["shown"]), text)


def blanked(mark: re.Pattern, text: str, fills: dict[str, str]) -> str:
    """`text` resolved, with every gap that has no fill left empty."""
    return mark.sub(lambda m: fills.get(m["id"], ""), text)


def shown(mark: re.Pattern, text: str, fills: dict[str, str]) -> list[str]:
    """What each gap of `text` that has no fill shows."""
    return [m["shown"] for m in mark.finditer(text) if m["id"] not in fills]


def gathered(layers: list[Layer], rel: str) -> dict[str, str]:
    """Every fill of the layers. Two tiers can't fill one gap."""
    out: dict[str, str] = {}
    by: dict[str, str] = {}
    for layer in layers:
        for gid, text in layer.fills.items():
            if gid in out:
                raise FillError(f"{rel}: {by[gid]} and {layer.tier} both fill one gap")
            out[gid], by[gid] = text, layer.tier
    return out
