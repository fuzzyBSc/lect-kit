"""The build's stages, in the order they run (knowledge/spec_build.md)."""
from __future__ import annotations

from lectkit.pipeline import Stage
from lectkit.stages import cells, corpus, derived, join, model

STAGES: list[Stage] = [corpus.STAGE, model.STAGE, cells.STAGE, join.STAGE,
                       derived.STAGE]
