"""A lower tier's heading, named by a layer without being written again.

Carries out knowledge/spec_classification.md, "What a layer repeats". A higher tier's
copy of a document adds under the lower document's headings. A heading is the lower
tier's text, and a higher tier doesn't restate lower text, so the copy names the heading
by a code worked out from it: a line that holds the section mark and the code, and
nothing else, with or without markdown's heading marks before it. Whoever reads the copy
beside the lower document finds the heading the code names there.

The code is the first CODE_LENGTH hexadecimal digits of the SHA-256 of the heading's
name in UTF-8, its runs of whitespace each made one space and its ends trimmed. The name
is what the heading line holds beside its marks: for a markdown heading the text after
the `#`s, and for a guide whose store gives a heading pattern, the pattern's first group.

A table's header row is the lower tier's text too. A layer of a corpus document that adds
rows to a table names the header row the same way: the mark and the code of the whole
header line, on a line of its own, where the header row would stand. The layer's own rule
row and rows follow it.
"""
from __future__ import annotations

import hashlib
import re

MARK = "§"
CODE_LENGTH = 12
REF = re.compile(rf"^(?:#{{1,6}}\s+)?{MARK}([0-9a-f]{{{CODE_LENGTH}}})\s*$")


def code(name: str) -> str:
    """The code that names the heading called `name`."""
    return hashlib.sha256(" ".join(name.split()).encode("utf-8")).hexdigest()[:CODE_LENGTH]


def line(name: str, level: int = 2) -> str:
    """The line a layer writes to name the heading called `name`."""
    return f"{'#' * level} {MARK}{code(name)}"


def named(text: str) -> str | None:
    """The code a line holds, where the line names a heading, else None."""
    m = REF.match(text)
    return m.group(1) if m else None
