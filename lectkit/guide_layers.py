"""A guide several stores hold, composed for an audience (features/guide_layers.feature).

Carries out knowledge/spec_classification.md, "Layered files", for guides. A tier that
adds to a lower tier's guide keeps a file at the same path holding only what it adds: the
frontmatter fields it adds, and under each section heading the blocks and paragraphs it
adds there. Composing puts each tier's additions at the end of the section they name,
lowest tier first, so a higher tier never changes or reorders what a lower tier wrote.

A section opens on a line the store's heading pattern matches (`sections` in
.lectkit/guides.yaml: `{heading}`, or a list of `{guides, heading}` for guides whose
sections open differently), named by the pattern's first group; with no pattern for a
guide, on a markdown heading line. What comes before any heading is the guide's opening, and a layer's opening
is added to its end. A section the lower guide doesn't have is added after its last one.

A layer doesn't write a lower tier's heading again. It names the section by the heading's
code (lectkit/heading_refs.py), on a line of its own, and that line opens the section in
the layer whatever the store's heading pattern is.
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field

import yaml

from lectkit import heading_refs, yamlio
from lectkit.guides import FENCE, GuideError

DEFAULT_HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
_FRONT_END = "---"


@dataclass
class _Section:
    name: str | None                # None: the opening, before any heading
    heading: str | None             # the heading line as written
    lines: list[str] = field(default_factory=list)


def heading_pattern(text: object, where: str) -> re.Pattern:
    """A store's heading pattern, compiled. It must have a group that names the section."""
    try:
        pat = re.compile(str(text))
    except re.error:
        raise GuideError(f"{where}: sections: heading is not a pattern") from None
    if pat.groups < 1:
        raise GuideError(f"{where}: sections: heading needs a group that names the section")
    return pat


def heading_rules(said: object, where: str) -> list[tuple[str | None, re.Pattern]]:
    """A store's `sections`, checked: (the guides a pattern is for, or None for all, the
    pattern). It is `{heading}` for every guide, or a list of `{guides, heading}` where
    `guides` is a path pattern and the first that matches a guide is used."""
    rows = [said] if isinstance(said, dict) else said
    if not isinstance(rows, list) or not all(
            isinstance(r, dict) and "heading" in r and set(r) <= {"guides", "heading"} for r in rows):
        raise GuideError(f"{where}: sections is {{heading}}, or a list of {{guides, heading}}")
    return [(None if r.get("guides") is None else str(r["guides"]), heading_pattern(r["heading"], where))
            for r in rows]


def heading_for(rules: list[tuple[str | None, re.Pattern]], rel: str) -> re.Pattern | None:
    """The pattern for the guide at `rel`, or None where the store gives it none."""
    return next((pat for glob, pat in rules if glob is None or fnmatch.fnmatchcase(rel, glob)), None)


def _split(text: str, rel: str, tier: str) -> tuple[dict | None, list[str], list[str]]:
    """(frontmatter or None, its lines with their fences, the body's lines)."""
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != _FRONT_END:
        return None, [], lines
    for n in range(1, len(lines)):
        if lines[n].strip() == _FRONT_END:
            try:
                fm = yamlio.load("\n".join(lines[1:n]))
            except yamlio.YamlError:
                raise GuideError(f"{rel}: the frontmatter of {tier}'s copy isn't valid YAML") from None
            if fm is not None and not isinstance(fm, dict):
                raise GuideError(f"{rel}: the frontmatter of {tier}'s copy isn't a mapping")
            return fm or {}, lines[:n + 1], lines[n + 1:]
    raise GuideError(f"{rel}: the frontmatter of {tier}'s copy is never closed")


def _sections(body: list[str], heading: re.Pattern, known: dict[str, _Section] | None = None,
              where: str = "") -> list[_Section]:
    """The sections of a guide's body. `known` is given for a layer: the sections under
    it by their headings' codes, which a line of the layer may name."""
    out = [_Section(None, None)]
    fenced = False
    for line in body:
        m = FENCE.match(line)
        if m and (not fenced or m.group(1) is None):
            fenced = not fenced
        elif not fenced:
            ref = heading_refs.named(line) if known is not None else None
            if ref is not None:
                if ref not in known:
                    raise GuideError(f"{where} names a section the guide doesn't have")
                out.append(_Section(known[ref].name, known[ref].heading))
                continue
            m = heading.match(line)
            if m:
                out.append(_Section(" ".join(m.group(1).split()), line))
                continue
        out[-1].lines.append(line)
    return out


def _trim(lines: list[str]) -> list[str]:
    a, b = 0, len(lines)
    while a < b and not lines[a].strip():
        a += 1
    while b > a and not lines[b - 1].strip():
        b -= 1
    return lines[a:b]


def _add(base: object, more: object, where: str, tier: str) -> object:
    """`base` with what `more` adds: new keys, and new items of a list. A value both hold
    must be the same."""
    if isinstance(base, dict) and isinstance(more, dict):
        out = dict(base)
        for k, v in more.items():
            out[k] = _add(base[k], v, f"{where}{k}: ", tier) if k in base else v
        return out
    if isinstance(base, list) and isinstance(more, list):
        return base + [x for x in more if x not in base]
    if base != more:
        raise GuideError(f"{where}a {tier} layer can't change it")
    return base


def compose(copies: list[tuple[str, str]], heading: re.Pattern | None, rel: str) -> str:
    """The guide at `rel` as an audience reads it. `copies` are (tier, text), lowest tier
    first: the first is the guide, and each other adds to it."""
    heading = heading or DEFAULT_HEADING
    (low, text), layers = copies[0], copies[1:]
    fm, fm_lines, body = _split(text, rel, low)
    sections = _sections(body, heading)
    added_fm = False
    for tier, text in layers:
        more_fm, _, more_body = _split(text, rel, tier)
        if more_fm:
            try:
                fm = _add(fm or {}, more_fm, "", tier)
            except GuideError as e:
                raise GuideError(f"{rel}: frontmatter: {e}") from None
            added_fm = True
        known = {heading_refs.code(s.name): s for s in sections if s.name is not None}
        for sec in _sections(more_body, heading, known, f"{rel}: a {tier} layer"):
            new = _trim(sec.lines)
            if sec.name is None:
                target = sections[0]
            else:
                found = [s for s in sections if s.name == sec.name]
                if len(found) > 1:
                    raise GuideError(f"{rel}: a {tier} layer adds to a section the guide has "
                                     f"{len(found)} of, so nothing says which")
                if not found:
                    last = sections[-1]
                    if last.lines and last.lines[-1].strip():
                        last.lines.append("")
                    blank = next((n for n, x in enumerate(sec.lines) if x.strip()), 0)
                    sections.append(_Section(sec.name, sec.heading, sec.lines[:blank] + new + [""]))
                    continue
                target = found[0]
            if new:
                kept = _trim(target.lines)
                blank = next((n for n, x in enumerate(target.lines) if x.strip()), 0)
                target.lines = target.lines[:blank] + kept + [""] * bool(kept) + new + [""]
    if added_fm:
        dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).rstrip("\n").split("\n")
        fm_lines = [_FRONT_END, *dumped, _FRONT_END]
    out = list(fm_lines)
    for s in sections:
        if s.heading is not None:
            out.append(s.heading)
        out += s.lines
    return "\n".join(out).rstrip("\n") + "\n"
