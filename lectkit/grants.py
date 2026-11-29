"""A tier's grants, reviews and drafts, as plain lists per lower tier.

Project custodian's rulings, 2026-11-09 (knowledge/spec_classification.md, "Where a grant
lives", "Grants are plain lists"):

- A grant lives only in the granting (higher) tier's store and names only a tier below it.
- A file holds only what it releases or clears, under the tier it is for. Who approved it and
  when is the granting tier's commit, whose message the hook screens. A reason, a batch number
  or a date in the file would be prose and metadata that the screen then has to clear below.
- The files are screened as the tier's material like any other file. A text is granted only
  where the higher tier grants it: a grant to one tier releases nothing to the tiers beside or below it.

Shapes:

    # .lectkit/accepted_matches.yaml: what this tier releases, by the tier it goes to
    lect-kit: [and, tier, rules]
    fx-open: [a phrase both tiers write]

    # .lectkit/reviewed_findings.yaml: lower lines a person cleared, as hashes and digests only
    general:
    - {rel: <sha256 of the path>, entry: <sha256>, matched: [<mac>], nth: 1}

    # .lectkit/proposed_grants.yaml: drafts awaiting approval, the shape of a grant file;
    # the scan doesn't read them as grants
    general: [x, y]

An item `lexeme:<id>` releases the forms of one lexeme and no word of its own (`lexeme_id`).
"""
from __future__ import annotations

from pathlib import Path

from lectkit import yamlio

ROW_KEYS = {"rel", "entry", "matched", "nth"}


class GrantError(ValueError):
    pass


def _load(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        doc = yamlio.load_file(path)
    except yamlio.YamlError:
        raise GrantError(f"{path.name} is not valid YAML") from None
    if doc is None:
        return {}
    if not isinstance(doc, dict) or any(k in doc for k in ("grants", "reviews", "drafts")):
        raise GrantError(f"{path.name} must map each lower tier to a plain list "
                         f"(lectkit/grants.py); the batch shape is retired")
    return doc


def hyphen_edged(item: str) -> bool:
    """An item written as a bound form: it begins or ends with a hyphen. The scan compares
    items by their words, so such an item would be read as the bare word and release the
    free word too. It is refused wherever items are read (project custodian's ruling,
    2026-11-13). A hyphen inside an item is ordinary."""
    s = item.strip()
    return s.startswith("-") or s.endswith("-")


LEXEME = "lexeme:"


def lexeme_id(item: str) -> str | None:
    """The lexeme a release item names, or None for an ordinary item. `lexeme:<id>` releases
    the forms the composed paradigm builds for that lexeme and no word of its own (project
    custodian's ruling, 2026-11-13; lectkit/lexeme_forms.py). An item that begins `lexeme:`
    and names no id, or holds a space, is malformed, and is refused where items are read."""
    s = item.strip()
    return s[len(LEXEME):] if s.startswith(LEXEME) and not malformed_lexeme(s) else None


def malformed_lexeme(item: str) -> bool:
    s = item.strip()
    return s.startswith(LEXEME) and (len(s) == len(LEXEME) or len(s.split()) != 1)


def item_line(path: Path, test) -> int:
    """The line of the first item of a grant file that `test` holds for; 0 when none does."""
    if not path.is_file():
        return 0
    return next((n for n, kind, s, _ in yamlio.source_items(path.read_text(encoding="utf-8-sig"))
                 if kind == "scalar" and test(s)), 0)


def _items(path: Path, doc: dict) -> dict[str, list[str]]:
    for tier, items in doc.items():
        if not isinstance(tier, str) or not isinstance(items, list) \
                or not all(isinstance(x, str) and x for x in items):
            raise GrantError(f"{path.name}: {tier!s} must hold a list of text")
        if any(hyphen_edged(x) for x in items):
            raise GrantError(f"{path.name}:{item_line(path, hyphen_edged)}: an item can't begin "
                             f"or end with a hyphen; it would release the whole word, not a "
                             f"bound form")
        if any(malformed_lexeme(x) for x in items):
            raise GrantError(f"{path.name}:{item_line(path, malformed_lexeme)}: a lexeme release "
                             f"is written lexeme:<id>, with the id and no space")
    return doc


def load_grants(path: Path) -> dict[str, list[str]]:
    return _items(path, _load(path))


def load_drafts(path: Path) -> dict[str, list[str]]:
    return _items(path, _load(path))


def load_reviews(path: Path) -> dict[str, list[dict]]:
    doc = _load(path)
    for tier, rows in doc.items():
        ok = isinstance(tier, str) and isinstance(rows, list)
        for r in (rows if ok else []):
            ok = ok and isinstance(r, dict) and set(r) - {"id"} == ROW_KEYS \
                and isinstance(r["rel"], str) and isinstance(r["entry"], str) \
                and isinstance(r["matched"], list) and all(isinstance(m, str) for m in r["matched"]) \
                and isinstance(r["nth"], int) and not isinstance(r["nth"], bool) and r["nth"] >= 1
        if not ok:
            raise GrantError(f"{path.name}: {tier!s} must hold rows of {sorted(ROW_KEYS)} "
                             f"(an id is optional)")
    return doc


def dump(doc: dict) -> str:
    import yaml
    return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100)


def write(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".writing")
    tmp.write_text(dump(doc), encoding="utf-8")
    tmp.replace(path)
