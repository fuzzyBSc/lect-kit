"""A stage's settings file, composed across the stores the audience reads.

A higher tier's copy adds to the lower tier's and never has to restate it
(knowledge/spec_classification.md, "Layered files"). Used by the stages whose settings
live in a store's .lectkit/ folder.
"""
from __future__ import annotations

from lectkit import formats, layers, renamed, yamlio
from lectkit.pipeline import Context
from lectkit.tiers import Register, Tier


class SettingsError(ValueError):
    pass


def composed(ctx: Context, rel: str, schema: str) -> dict:
    """The settings at store-relative path `rel`, layered lowest store first under the
    format `schema`. Empty when no store the audience reads holds the file."""
    reg, below = Register(path=ctx.sources[-1].path), []
    for s in ctx.sources:
        reg.tiers[s.tier] = Tier(s.tier, s.tier, tuple(below), s.path, "allowed")
        below.append(s.tier)
    try:
        found = {s.tier: yamlio.load_file(s.path / rel) or {} for s in ctx.sources
                 if (s.path / rel).is_file()}
        if not found:
            return {}
        for tier, held in found.items():
            renamed.check(held, schema, f"{rel} in {tier}", SettingsError)
        doc = layers.compose(found, ctx.audience, reg, formats.load_schemas().get(schema)).doc
    except (yamlio.YamlError, layers.LayerError) as e:
        raise SettingsError(f"{rel}: {e}") from None
    if not isinstance(doc, dict):
        raise SettingsError(f"{rel}: must be a mapping of settings")
    return doc
