"""Settings names the kit has renamed (features/renamed_names.feature).

The kit once read some of its settings under abbreviated names, and an abbreviation is
one more spelling of a word to screen and to declare (project custodian's approval,
2026-11-13). Each was renamed to the full word. A store that still writes an old name
must not be read as if the setting were simply missing, so every reader of a renamed
setting asks this module first, and a file that still holds an old name stops the build
or the render with an error naming the file, the old name and its new one.

`RENAMED` is keyed by format name (lectkit/schemas/). Each entry is (where, old, new):
`where` is the path of keys down to the mapping that holds the setting, with `*` for any
item of a list or any value of a mapping, and "" for the top of the file. A name is only
taken for an old setting at that place, so a store's own word that happens to spell it
elsewhere (a slot, a symbol, a column of its own) is left alone.
"""
from __future__ import annotations

from typing import Iterator

_COLUMNS = ("cell", "change", "changed", "class", "confidence", "context", "entry", "example",
            "family", "labels", "language", "lexemes", "model", "modern", "phoneme", "pitch",
            "rate", "reading", "register", "revisions", "rule_words", "rules", "sections",
            "shape", "shapes", "slot", "spelling", "syllables", "where", "words", "written")

RENAMED: dict[str, tuple[tuple[str, str, str], ...]] = {
    "site": (("", "lang", "language"),),
    "site-shell": (
        ("header", "nav", "navigation"),
        ("header.sections.*", "nav", "navigation"),
        ("header.editions", "nav", "navigation"),
        ("landing.search", "max", "maximum"),
        ("landing.search.also", "max", "maximum"),
    ),
    "word-tagging": (("", "lang", "language"), ("prose", "min_syllables", "minimum_syllables")),
    "site-sound": (
        ("timing", "min_vowel_ms", "minimum_vowel_ms"),
        ("timing", "min_closure_ms", "minimum_closure_ms"),
        ("sounds.*", "f", "formants"),
        ("defaults.*", "f", "formants"),
        ("place.bursts.*", "bw", "bandwidth"),
        ("place.bursts.*.front", "bw", "bandwidth"),
        ("dip", "st", "semitones"),
    ),
    "guide-pages": (
        ("families.*.morphology", "min_root", "minimum_root"),
        ("families.*.practice.earlier", "max", "maximum"),
        ("families.*.practice.record", "max", "maximum"),
        ("families.*.builders", "spec", "specification"),
        ("families.*.builders.recorded", "max", "maximum"),
    ),
    "page-wording": (
        *((w, f"col_{c}", f"column_{c}") for w in ("", "*", "*.*") for c in _COLUMNS),
        ("", "spec", "specification"),
        ("kinds.*.drills.*.wording", "sub", "subtitle"),
    ),
    "guide-checks": (("needs.*", "min_words", "minimum_words"),),
    "corpus-map": (("notations.*", "min_length", "minimum_length"),),
    "derived-settings": (
        ("meanings", "max", "maximum"),
        ("meanings.wordlist", "max_length", "maximum_length"),
        ("boundaries", "min_stem", "minimum_stem"),
        ("boundaries.rules", "min_root", "minimum_root"),
        ("evidence", "min_root", "minimum_root"),
        ("unaccounted", "min_length", "minimum_length"),
        ("unaccounted", "min_root", "minimum_root"),
        ("", "phon_examples", "phonology_examples"),
    ),
    "generation-rules": (("build.*", "op", "operation"),),
}


def _at(doc: object, steps: list[str], done: tuple[str, ...]) -> Iterator[tuple[tuple[str, ...], dict]]:
    """(the path walked, the mapping) for each mapping at `steps` below `doc`."""
    if not steps:
        if isinstance(doc, dict):
            yield done, doc
        return
    step, rest = steps[0], steps[1:]
    if step == "*":
        items = doc.items() if isinstance(doc, dict) else enumerate(doc) if isinstance(doc, list) else ()
        for k, v in items:
            yield from _at(v, rest, done + (str(k),))
    elif isinstance(doc, dict) and step in doc:
        yield from _at(doc[step], rest, done + (step,))


def found(doc: object, fmt: str | None) -> list[str]:
    """What the document still writes under an old name, one line each:
    "header: nav is now navigation"."""
    out = []
    for where, old, new in RENAMED.get(fmt or "", ()):
        for path, held in _at(doc, where.split(".") if where else [], ()):
            if old in held:
                out.append(": ".join(path + (f"{old} is now {new}",)))
    return out


def check(doc: object, fmt: str | None, what: str, error: type[Exception]) -> None:
    """Raise `error` naming `what` (the file) and every old name it still writes."""
    old = found(doc, fmt)
    if old:
        raise error(f"{what}: the kit renamed a setting this file still writes under its "
                    f"old name: {'; '.join(old)}")
