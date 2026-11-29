"""Checking a rendered site's sentence builders (features/sentence_builders.feature).

A consumer run by scripts/check_site.py. It reads the builder files a render wrote, the
store's render/guides.yaml and the syllabus that file names, and works out again, by its
own reading of the syllabus, what each chapter has reached. Errors: a menu offering a
lexeme the chapter hasn't reached, a head cell or a role's cell whose syllabus slot it
hasn't reached (a fixed word shown as its headword stands in no cell), a question word
the chapter hasn't reached, and a builder point of a rendered chapter that got no builder. A point
whose spec uses a key the configuration doesn't map is a warning: the kit was never asked
to build it. A finding names a file and a point's number, never a word.
"""
from __future__ import annotations

import json
from pathlib import Path

from lectkit import guide_builders, renamed, site, yamlio
from lectkit.guide_blocks import CONF_REL
from lectkit.site_checks import Finding


def _reached(syllabus: guide_builders.Syllabus, chapter: str, edition: str) -> tuple[set, set]:
    """The lexemes and slots a chapter has reached, read off the syllabus chapter by
    chapter. Deliberately not `Syllabus.reached`, which the builders were made with."""
    f, doc = syllabus.f, syllabus.doc
    words = set(guide_builders.lists(doc.get(f["always_words"])))
    slots = set(guide_builders.lists(doc.get(f["always_slots"])))
    for c in syllabus.chapters:
        taught = c.get(f["words"]) if isinstance(c.get(f["words"]), dict) else {}
        words |= set(guide_builders.lists(taught.get(edition)))
        for key in syllabus.more["shared_words"]:
            words |= set(guide_builders.lists(c.get(key)))
        for p in syllabus.points(c):
            slots |= set(guide_builders.lists(p.get(f["slots"])))
            for key in syllabus.more["point_words"]:
                words |= set(guide_builders.lists(p.get(key)))
        if str(c[f["id"]]) == chapter:
            break
    return words, slots


def check(store: Path) -> list[Finding]:
    """The findings about every family's builders in the store's rendered site."""
    store = Path(store)
    conf_path = store / CONF_REL
    if not conf_path.is_file():
        return []
    try:
        conf = yamlio.load_file(conf_path)
    except yamlio.YamlError:
        raise site.RenderError(f"{CONF_REL} is not valid YAML") from None
    renamed.check(conf, "guide-pages", CONF_REL, site.RenderError)
    _, out = site.locate(store)
    found: list[Finding] = []
    for fam in (conf.get("families") if isinstance(conf, dict) else None) or []:
        rule = fam.get("builders") if isinstance(fam, dict) else None
        if not isinstance(rule, dict) or not rule.get("syllabus") or not rule.get("folder"):
            continue
        syllabus = guide_builders.load_syllabus(store, rule)
        if syllabus is None:
            continue
        folder = str(rule["folder"]).strip("/")
        for ed in fam.get("editions") or []:
            code = str(ed.get("code"))
            for chapter in syllabus.ids:
                stem = f"{chapter}{ed.get('suffix') or ''}"
                if not (out / str(ed.get("folder") or code) / f"{stem}.html").is_file():
                    continue
                rel = f"{folder}/{stem}.json"
                held = json.loads((out / rel).read_text(encoding="utf-8")) \
                    if (out / rel).is_file() else {}
                made = {b.get("point"): b for b in held.get("builders") or []}
                words, slots = _reached(syllabus, chapter, code)
                for n, _, spec in syllabus.builder_points(chapter, code):
                    if n not in made:
                        found.append(Finding(
                            "WARN" if spec is None else "ERROR", rel,
                            f"builder point {n} got no builder" + (
                                ": its spec uses a key the configuration doesn't map"
                                if spec is None else "")))
                for n, b in sorted(made.items()):
                    found += _menus(rel, n, b, rule, words, slots)
                if held.get("question") and held["question"].get("lexeme") not in words:
                    found.append(Finding("ERROR", rel, "the question word is one the chapter hasn't reached"))
    return found


def _menus(rel: str, n: object, builder: dict, rule: dict, words: set, slots: set) -> list[Finding]:
    unreached, cells = set(), set()

    def taught(cell: object) -> bool:
        return guide_builders.needs(rule.get("cells"), str(cell))[1] in (None, *slots)
    for frame in (f for c in builder.get("clauses") or [builder] for f in c.get("frames") or []):
        head = frame.get("head") or {}
        if head and head.get("lexeme") not in words:
            unreached.add(head.get("lexeme"))
        cells |= {cell[0] for cell in head.get("cells") or [] if not taught(cell[0])}
        for role in frame.get("roles") or []:
            for f in role.get("fillers") or []:
                if f.get("lexeme") not in words:
                    unreached.add(f.get("lexeme"))
                if f.get("cell") is not None and not taught(f.get("cell")):
                    cells.add(f.get("cell"))
    out = []
    if unreached:
        out.append(Finding("ERROR", rel, f"builder {n} offers {len(unreached)} word(s) the chapter "
                                         f"hasn't reached"))
    if cells:
        out.append(Finding("ERROR", rel, f"builder {n} offers {len(cells)} cell(s) the chapter "
                                         f"hasn't reached"))
    return out
