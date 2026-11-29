"""The kit's pages, in the order they render (knowledge/spec_build.md, "Rendering pages")."""
from __future__ import annotations

from lectkit import media
from lectkit.pages import (activity, cards, core_grammar, minimal_pairs, multiword, paradigm_pages,
                           phonology, sample_lessons, spellings, traced_lexicon, trainer)
from lectkit.site import Page

PAGES: list[Page] = [spellings.PAGE, phonology.PAGE, core_grammar.PAGE, multiword.PAGE,
                     *paradigm_pages.PAGES, traced_lexicon.PAGE, trainer.PAGE, minimal_pairs.PAGE,
                     sample_lessons.PAGE, media.PAGE, cards.PAGE, activity.PAGE]
