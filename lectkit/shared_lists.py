"""Shared lists a tier can grant by reference: one list of ordinary English and code words,
approved once, granted in one line.

Project custodian's rulings, 2026-11-09 and 2026-11-29:

- lect-kit keeps each list as a file in `lectkit/lists/<name>.txt`, one item per line. There
  is one English list, `english`, and it holds ordinary English and code words only. A name,
  a source, a file path or a project's own wording is never put in a shared list: lect-kit
  holds no project's material.
- A tier grants a list by writing `list:<name>` as an item under the lower tier, in its own
  `.lectkit/accepted_matches.yaml`. A change to a list is a change to every grant of it, so the
  project custodian approves it for every tier.
- The kit can't release a restricted word this way: every audience build refuses to run while
  any tier's term register matches an entry of any list.
"""
from __future__ import annotations

import re
from pathlib import Path

from lectkit import denylist

LIST_DIR = Path(__file__).resolve().parent / "lists"
REF = re.compile(r"^list:([a-z0-9][a-z0-9-]*)$")


class ListError(ValueError):
    pass


def names(list_dir: Path | None = None) -> list[str]:
    d = LIST_DIR if list_dir is None else list_dir
    return sorted(p.stem for p in d.glob("*.txt"))


def load(name: str, list_dir: Path | None = None) -> list[str]:
    p = (LIST_DIR if list_dir is None else list_dir) / f"{name}.txt"
    if not p.is_file():
        raise ListError(f"no shared list {name!r}")
    out = []
    for n, s in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        s = s.strip()
        if s.startswith("-") or s.endswith("-"):
            raise ListError(f"{p.name}:{n}: an entry can't begin or end with a hyphen; it would "
                            f"release the whole word, not a bound form")
        if s and not s.startswith("#"):
            out.append(s)
    return out


def expand(items: list[str], list_dir: Path | None = None) -> list[str]:
    """`items` with every `list:<name>` followed by that list's entries. Granting a list
    releases the reference too, since every tier that grants it writes the same line."""
    out: list[str] = []
    for x in items:
        m = REF.match(x)
        out += [x] + (load(m.group(1), list_dir) if m else [])
    return out


def conflicts(reg, list_dir: Path | None = None) -> list[str]:
    """Each place a tier's term register matches a shared-list entry. Messages name the list,
    the entry's line and the tier, never the term."""
    out: list[str] = []
    lists = {n: load(n, list_dir) for n in names(list_dir)}
    for tid, t in reg.tiers.items():
        if not t.terms or not lists:
            continue
        try:
            pats = denylist.matchers([p for p in t.terms if Path(p).exists()])
        except SystemExit:
            out.append(f"{tid}: its term register can't be read, so shared lists can't be checked")
            continue
        for n, entries in lists.items():
            for line_no, entry in enumerate(entries, 1):
                if any(rx.search(entry) for rx in pats):
                    out.append(f"{tid}: shared list {n} entry {line_no} matches the tier's term register")
    return out
