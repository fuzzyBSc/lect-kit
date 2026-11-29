"""Reading a guide: frontmatter, data blocks and links (features/guides.feature).

Guides are published writing in a store's `guides/` folder. No build stage reads them and
no table holds them (knowledge/spec_build.md); a consumer reads the file with this module.
A data block is a fenced block whose fence names a kind and whose content is YAML.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from lectkit import yamlio

GUIDES_DIR = "guides"
_FENCE = re.compile(r"^```([A-Za-z][A-Za-z0-9-]*)?\s*$")
FENCE = _FENCE   # the audience database reads a markdown file by the same fence
_LINK = re.compile(r"\[\[([^\[\]|]+)(?:\|([^\[\]]*))?\]\]")


class GuideError(ValueError):
    pass


@dataclass(frozen=True)
class Block:
    kind: str
    line: int                 # the line its fence opens on, from 1, counted in the file
    data: Any                 # a mapping, or a list

    @property
    def items(self) -> list:
        """The block's entries: the list's mappings, or the one mapping."""
        return [x for x in self.data] if isinstance(self.data, list) else [self.data]


@dataclass(frozen=True)
class Link:
    target: str
    label: str | None
    line: int


@dataclass
class Guide:
    path: str
    frontmatter: dict = field(default_factory=dict)
    body: str = ""
    body_line: int = 1        # the file line the body starts on
    prose: str = ""           # the body with every fenced block's lines blanked
    blocks: list[Block] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    problems: list[tuple[int, str]] = field(default_factory=list)

    def of_kind(self, *kinds: str) -> list[Block]:
        return [b for b in self.blocks if b.kind in kinds]


def _split_frontmatter(text: str, guide: Guide) -> None:
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for n in range(1, len(lines)):
            if lines[n].strip() == "---":
                try:
                    fm = yamlio.load("\n".join(lines[1:n]))
                except yamlio.YamlError:
                    guide.problems.append((1, "the frontmatter isn't valid YAML"))
                    fm = None
                guide.frontmatter = fm if isinstance(fm, dict) else {}
                guide.body = "\n".join(lines[n + 1:])
                guide.body_line = n + 2
                return
        guide.problems.append((1, "the frontmatter is never closed"))
    guide.body = text


def parse(text: str, path: str = "") -> Guide:
    guide = Guide(path=path)
    _split_frontmatter(text.replace("\r\n", "\n"), guide)
    prose: list[str] = []
    kind: str | None = None
    in_code = False
    start = 0
    held: list[str] = []
    for n, line in enumerate(guide.body.split("\n"), guide.body_line):
        m = _FENCE.match(line)
        if kind is None and not in_code:
            if m:
                kind, in_code, start, held = m.group(1), m.group(1) is None, n, []
                prose.append("")
            else:
                prose.append(line)
                for lm in _LINK.finditer(line):
                    guide.links.append(Link(lm.group(1).strip(), lm.group(2), n))
            continue
        prose.append("")
        if not (m and m.group(1) is None):
            held.append(line)
            continue
        if kind is not None:
            try:
                data = yamlio.load("\n".join(held))
            except yamlio.YamlError:
                data = None
                guide.problems.append((start, f"the {kind} block isn't valid YAML"))
            else:
                if isinstance(data, (dict, list)):
                    guide.blocks.append(Block(kind, start, data))
                else:
                    guide.problems.append((start, f"the {kind} block holds no mapping or list"))
        kind, in_code = None, False
    guide.prose = "\n".join(prose)
    return guide


def read(path: Path, rel: str = "") -> Guide:
    return parse(Path(path).read_text(encoding="utf-8"), rel or Path(path).name)


def find(sources: list[tuple[str, Path]]) -> Iterator[tuple[str, Path, str]]:
    """(tier, file, store-relative path) of every guide in the stores, in path order.
    `sources` are (tier, store path) pairs. A path two stores both hold is an error."""
    seen: dict[str, tuple[str, Path]] = {}
    for tier, store in sources:
        for f in sorted((Path(store) / GUIDES_DIR).rglob("*.md")):
            rel = f.relative_to(store).as_posix()
            if rel in seen:
                raise GuideError(f"{rel}: held by two stores ({seen[rel][0]} and {tier})")
            seen[rel] = (tier, f)
    for rel in sorted(seen):
        yield seen[rel][0], seen[rel][1], rel
