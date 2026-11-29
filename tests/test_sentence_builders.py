"""Tests for sentence builders in a chapter, on an abstract fixture store (tier fx-open).

The syllabus's field names, the lexemes, roles, hosts, slots, wording and every form are
made up. The store and its corpus are test_guide_pages's.
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import builder_checks, guide_builders, pipeline, site  # noqa: E402
from lectkit.stages import cells, join  # noqa: E402
from test_guide_pages import CONF, CORPUS_MAP, SLOTS, block, guide, make, out, render  # noqa: E402

pytestmark = pytest.mark.usefixtures("kit_schemas")

LEXICON = """\
words:
  - {lexeme_id: hA, headword: hA-hw, gloss: "act; do", pos: fx-verb}
  - {lexeme_id: hB, headword: hB-hw, gloss: later, pos: fx-verb}
  - {lexeme_id: nC, headword: nC-hw, gloss: "thing C, more", pos: fx-noun, fx_kind: fx-person}
  - {lexeme_id: nD, headword: nD-hw, gloss: thing D, pos: fx-noun}
  - {lexeme_id: nE, headword: nE-hw, pos: fx-noun}
  - {lexeme_id: nF, headword: nF-hw, pos: fx-noun}
  - {lexeme_id: p1, headword: meko, gloss: pro one, pos: fx-pro}
  - {lexeme_id: p2, headword: motek, gloss: pro two, pos: fx-pro}
  - {lexeme_id: p3, headword: sss, pos: fx-pro}
  - {lexeme_id: p4, headword: tekot, pos: fx-pro}
  - {lexeme_id: aG, headword: aG-hw, gloss: quality, pos: fx-adj}
  - {lexeme_id: dH, headword: dH-hw, gloss: way, pos: fx-adv}
"""
CLOSED = """\
pronoun_paradigm:
  - {family: F1, cells: {fx-subj: p1, fx-obj: p2}}
  - {family: F2, cells: {fx-subj: p3, fx-obj: fx-nobody}}
  - {family: F3, cells: {fx-subj: p4}}
"""
DOER = ("{name: fx_doer, macro: FX-DOER, required: true, fx_takes: [fx-person], marking: "
        "[{host: fx-pro, slot: fx-pro.fx-subj}, {host: fx-nom, slot: slot-1}, fx-text, {host: fx-nom}]}")
THING = ("{name: fx_thing, macro: FX-THING, marking: [{host: fx-pro, slot: fx-pro.fx-obj}, "
         "{host: fx-nom, slot: slot_two}, {host: fx-nom, slot: slot-1}, "
         "{host: fx-adv, slot: slot-1, lexemes: [dH]}]}")
PLAIN = ("      - {name: fx_doer, macro: FX-DOER, marking: [{host: fx-nom, slot: slot-1}]}\n"
         "      - {name: fx_thing, macro: FX-THING, marking: [{host: fx-nom, slot: slot-1}]}\n")
CONSTRUCTIONS = f"""\
constructions:
  - id: fx-act
    name: Fx acting
    gloss_frame: "<fx_doer> acts on <fx_thing>"
    licence: {{lexeme: hA}}
    roles:
      - {DOER}
      - {THING}
  - id: fx-act-too
    licence: {{lexeme: hA}}
    roles:
{PLAIN}      - {{name: fx_where, macro: FX-PLACE, marking: [{{host: fx-nom, slot: slot-1}}]}}
  - id: fx-later
    licence: {{lexeme: [hB]}}
    roles:
{PLAIN}  - id: fx-three
    licence: {{lexeme: hA}}
    roles:
{PLAIN}      - {{name: fx_other, macro: FX-OTHER, required: true}}
  - id: fx-must
    licence: {{lexeme: hA}}
    roles:
{PLAIN}      - {{name: fx_to, macro: FX-TO}}
  - id: fx-is
    name: Fx being
    gloss_frame: "<fx_doer> is <fx_what>"
    licence: {{none: true}}
    roles:
      - {{name: fx_doer, macro: FX-DOER, marking: [{{host: fx-pro, slot: fx-pro.fx-subj}}, {{host: fx-nom, slot: slot-1}}]}}
      - {{name: fx_what, macro: FX-IS, marking: [{{host: fx-nom, slot: slot-1}}]}}
  - id: fx-cell-only
    licence: {{cell: [slot-1]}}
    roles:
{PLAIN}  - id: fx-narrow
    licence: {{lexeme: hB, cell: [slot-3]}}
    roles:
{PLAIN}  - id: fx-way
    licence: {{lexeme: hA}}
    roles:
      - {{name: fx_thing, macro: FX-THING, marking: [{{host: fx-adv, slot: slot-1, lexemes: [dH]}}]}}
  - {{id: fx-free}}
"""
FORMS = [  # lexeme, slot, lect, surface, segmented, status, why
    ("hA", "slot-1", "fx-a", "tekos", "teko-s", "attested", None),
    ("hA", "slot_two", "fx-a", "tekot", None, "unexamined", None),
    ("hA", "slot-3", "fx-a", "tekom", None, "unexamined", "contested"),
    ("hA", "slot-1", "fx-b", "tekop", None, "unexamined", None),
    ("hB", "slot-1", "fx-a", "pokos", None, "unexamined", None),
    ("nC", "slot-1", "fx-a", "somes", None, "attested", None),
    ("nC", "slot_two", "fx-a", "somet", None, "unexamined", None),
    ("nC", "slot-1", "fx-b", "somep", None, "unexamined", None),
    ("nD", "slot-1", "fx-a", "ketes", None, "unexamined", None),
    ("nD", "slot_two", "fx-a", "ketet", None, "unexamined", None),
    ("nE", "slot-1", "fx-a", None, None, "not_predicted", None),
    ("nF", "slot-1", "fx-a", "motos", None, "unexamined", None),
    ("aG", "slot-1", "fx-a", "omes", None, "unexamined", None),
    ("dH", "slot-1", "fx-a", "opes", None, "unexamined", None),
]


def _fill_cells(ctx) -> None:
    t = ctx.sources[-1].tier
    ctx.con.executemany(
        "INSERT INTO form VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 0, 'fx-words', ?)",
        [(n, lex, slot, lect, surface, seg, surface, t)
         for n, (lex, slot, lect, surface, seg, _, _) in enumerate(FORMS, 1)])
    ctx.con.executemany("INSERT INTO lexeme_paradigm VALUES (?, 'fx-words', ?, ?, ?, '[]', 1, ?)", [
        ("hA", "teko", "fx-c", "fx-s", t), ("hB", "poko", "fx-d", None, t)])


def _fill_join(ctx) -> None:
    t = ctx.sources[-1].tier
    ctx.con.executemany("INSERT INTO cell_attestation VALUES (?, ?, ?, NULL, NULL, 0, 0, NULL, ?)",
                        [(n, status, why, t) for n, (*_, status, why) in enumerate(FORMS, 1)])


STAGES = [pipeline.Stage("cells", cells.SCHEMA, _fill_cells), pipeline.Stage("join", join.SCHEMA, _fill_join)]
BUILDERS = {
    "syllabus": "guides/course/fx-syllabus.yaml", "folder": "fx-builders",
    "fields": {"chapters": "fx_chapters", "id": "key", "points": "fx_points", "builder": "fx_builder",
               "slots": "fx_slots", "words": "fx_words", "shared_words": ["fx_shared"],
               "point_words": ["fx_extra"], "always_slots": "fx_from_start", "always_words": "fx_known"},
    "specification": {"roles": "fx_roles", "optional": "fx_may_drop", "unsaid": "fx_unsaid", "lexemes": "fx_heads",
             "slots": "fx_cells", "class": "fx_class", "subtype": "fx_sub", "kinds": "fx_kinds",
             "only": "fx_only", "editions": "fx_eds", "section": "fx_section"},
    "ignore": ["fx_note"],
    "cells": [{"match": r"fx-pro\.(fx-subj)", "closed": "{1}"},
              {"match": r"fx-pro\.(.+)", "closed": "{1}", "taught": "{1}"},
              {"match": "slot_two", "taught": "fx-second"}, "fx-not-a-rule"],
    "hosts": {"fx-pro": [{"kind": "fx-p", "pos": ["fx-pro"], "open": True, "uncapped": True}],
              "fx-nom": [{"kind": "fx-who", "pos": ["fx-noun"], "property": {"fx_kind": ["fx-person"]}},
                         {"kind": "fx-n", "pos": ["fx-noun"]},
                         {"kind": "fx-q", "pos": ["fx-adj"], "macros": ["FX-IS"], "open": True}]},
    "admits": {"role": "fx_takes", "property": "fx_kind"},
    "must_show": ["FX-TO"], "subject": ["FX-DOER"],
    "headless": {"word": "fx-headless", "macros": ["FX-IS"]},
    "gloss_until": [";", ","],
    "place": {"under": "Fx grammar", "number": r"^(\d+)\."},
    "wording": {"title": "Fx builder", "failed": "Fx builder not loaded", "states": {"recorded": "fx-said"}},
}
BOTH = ["FX-DOER", "FX-THING"]
SYLLABUS = {
    "fx_from_start": ["slot-1"], "fx_known": ["p1"],
    "fx_chapters": [
        {"key": "c1", "fx_words": {"ea": ["hA", "nC", "nD", "nE"], "eb": ["hA"]}, "fx_shared": ["aG"],
         "fx_points": [{"fx_extra": ["dH"], "fx_builder": {"fx_roles": BOTH}}, {"name": "fx-plain"}, "fx-text"]},
        {"key": "c2", "fx_words": {"ea": ["hB", "nF", "p3", "p4"]},
         "fx_points": [{"fx_slots": ["fx-second", "slot-3", "fx-obj"]}]},
        {"fx_no_key": 1},
    ],
}
CHAPTER = "# Fx chapter\n\n## Fx grammar\n\n### 1. Fx point\n\nFx prose.\n\n### 2. Fx other\n\nFx.\n\n## Fx after\n\nFx.\n"


def conf(builders: object = BUILDERS, **change: object) -> str:
    c = yaml.safe_load(CONF)
    if builders is not None:
        c["families"][2]["builders"] = {**copy.deepcopy(builders), **change} \
            if isinstance(builders, dict) else builders
    return yaml.safe_dump(c, allow_unicode=True)


def syllabus(*points: dict, chapter: int = 1) -> str:
    """The syllabus, with these builder specs as the points of its second chapter (or first)."""
    doc = copy.deepcopy(SYLLABUS)
    if points:
        doc["fx_chapters"][chapter]["fx_points"] += [
            p if "fx_builder" in p or not p else {"fx_builder": p} for p in points]
    return yaml.safe_dump(doc)


def store_of(tmp_path: Path, files: dict | None = None, config: str | None = None,
             plan: str | None = None) -> Path:
    return make(tmp_path, {
        **SLOTS, "paradigm/constructions.yaml": CONSTRUCTIONS, "paradigm/lexicon-fy.yaml": LEXICON,
        "paradigm/fx-closed.yaml": CLOSED,
        ".lectkit/formats.yaml": "files:\n  - {path: paradigm/fx-closed.yaml, format: closed-paradigms}\n",
        "guides/course/fx-syllabus.yaml": syllabus() if plan is None else plan,
        "guides/course/c1_ea.md": CHAPTER, "guides/course/c2_ea.md": CHAPTER, **(files or {})},
        conf() if config is None else config, STAGES)


def built(store: Path, stem: str = "c1_ea") -> dict:
    return json.loads(out(store, f"fx-builders/{stem}.json"))


def menu(frame: dict, macro: str) -> list[tuple]:
    role = next(r for r in frame["roles"] if r["macro"] == macro)
    return [(f["lexeme"], f["form"], f["state"], f["kind"], f["cell"]) for f in role["fillers"]]


def second(store: Path, n: int = 2) -> dict:
    """The n-th point's builder of the second chapter (its first point holds no builder)."""
    return next(b for b in built(store, "c2_ea")["builders"] if b["point"] == n)


def test_no_builders_configured(tmp_path):
    """@AC-sentence_builders-1. With no builders section nothing is written and the page is as it was."""
    store = store_of(tmp_path, config=conf(None))
    rep = render(store)
    assert "lkb" not in out(store, "ea/c1_ea.html") and "sentence_builder" not in out(store, "ea/c1_ea.html")
    assert not [f for f in rep.more["fx-course"] if f.startswith(("fx-builders", "assets"))]


def test_no_syllabus_is_counted(tmp_path):
    """@AC-sentence_builders-2. With no syllabus file the chapters render without builders, and that is counted."""
    store = store_of(tmp_path, config=conf(syllabus="guides/course/fx-none.yaml"))
    rep = render(store)
    assert rep.more["fx-course"] == ["ea/c1_ea.html", "ea/c2_ea.html"]
    assert rep.counts["fx-course"]["builders: the store has no syllabus"] == 1
    assert "lkb" not in out(store, "ea/c1_ea.html")


def test_syllabus_is_read_by_the_stores_names(tmp_path):
    """@AC-sentence_builders-3 @AC-sentence_builders-23. A builder for each builder point of a chapter with a page; a chapter the syllabus doesn't list is counted."""
    store = store_of(tmp_path, {"guides/course/c9_ea.md": CHAPTER, "guides/course/c1_eb.md": CHAPTER})
    rep = render(store)
    assert [b["point"] for b in built(store)["builders"]] == [1]
    assert (built(store)["chapter"], built(store)["edition"], built(store)["lect"]) == ("c1_ea", "ea", "fx-a")
    counts = rep.counts["fx-course"]
    assert counts["builders built"] == 1 and counts["builders: chapters the syllabus doesn't list"] == 1
    # the other edition has reached the head word and nothing to put beside it
    assert counts["builder points with no builder: nothing the chapter has reached fills it"] == 1
    assert "fx-builders/c2_ea.json" not in rep.more["fx-course"] and "lkb" not in out(store, "ea/c2_ea.html")


def test_frame_for_a_reached_head_word(tmp_path):
    """@AC-sentence_builders-4 @AC-sentence_builders-13 @AC-sentence_builders-22. One frame for the reached head word, of every construction of it that fits; none for a later one; glosses cut."""
    store = store_of(tmp_path)
    render(store)
    frames = built(store)["builders"][0]["frames"]
    assert [f["constructions"] for f in frames] == [["fx-act", "fx-act-too"]]
    assert frames[0]["head"] == {"lexeme": "hA", "word": "hA-hw", "gloss": "act",
                                 "cells": [["slot-1", "teko-s", "recorded"]]}
    assert (frames[0]["name"], frames[0]["gloss_frame"]) == ("Fx acting", "<fx_doer> acts on <fx_thing>")
    assert [r["name"] for r in frames[0]["roles"]] == ["fx_doer", "fx_thing"]
    assert [f["gloss"] for f in frames[0]["roles"][0]["fillers"]] == ["thing D", "thing C", "pro one"]


def test_menus_hold_reached_words_in_reached_cells(tmp_path):
    """@AC-sentence_builders-5 @AC-sentence_builders-6 @AC-sentence_builders-7 @AC-sentence_builders-8. Reached words by host, each in the role's reached cell; a closed table's word from the start."""
    store = store_of(tmp_path)
    render(store)
    frame = built(store)["builders"][0]["frames"][0]
    assert menu(frame, "FX-DOER") == [
        ("nD", "ketes", "built", "fx-n", "slot-1"), ("nC", "somes", "recorded", "fx-who", "slot-1"),
        ("p1", "meko", "recorded", "fx-p", "fx-pro.fx-subj")]
    assert menu(frame, "FX-THING") == [
        ("dH", "opes", "built", "fx-adv", "slot-1"), ("nD", "ketes", "built", "fx-n", "slot-1"),
        ("nC", "somes", "recorded", "fx-who", "slot-1")]
    assert [r["optional"] for r in frame["roles"]] == [False, False]


def test_later_chapter_reaches_more(tmp_path):
    """@AC-sentence_builders-6 @AC-sentence_builders-7 @AC-sentence_builders-9. Once their slots are taught, the role's own cell, the closed cell and the head's cells are offered; states are recorded, built, shared or listed."""
    store = store_of(tmp_path, plan=syllabus({"fx_roles": BOTH}))
    render(store)
    frames = second(store)["frames"]
    assert [(f["head"]["lexeme"], f["constructions"]) for f in frames] == [
        ("hA", ["fx-act", "fx-act-too"]), ("hB", ["fx-later"])]
    assert frames[0]["head"]["cells"] == [["slot-1", "teko-s", "recorded"], ["slot_two", "tekot", "built"],
                                          ["slot-3", "tekom", "shared"]]
    assert menu(frames[0], "FX-THING") == [
        ("nF", "motos", "built", "fx-n", "slot-1"), ("dH", "opes", "built", "fx-adv", "slot-1"),
        ("nD", "ketet", "built", "fx-n", "slot_two"), ("nD", "ketes", "built", "fx-n", "slot-1"),
        ("nC", "somet", "built", "fx-who", "slot_two"), ("nC", "somes", "recorded", "fx-who", "slot-1"),
        ("p1", "motek", "recorded", "fx-p", "fx-pro.fx-obj")]
    # a closed table's word the lect has only as a headword is listed; one it has no trace of isn't offered
    assert menu(frames[0], "FX-DOER")[:2] == [("p4", "tekot", "built", "fx-p", "fx-pro.fx-subj"),
                                               ("p3", "sss", "listed", "fx-p", "fx-pro.fx-subj")]
    assert built(store, "c2_ea")["labels"] == {"slot-1": "Slot one", "slot_two": "slot two", "slot-3": "slot-3"}


def test_other_patterns_are_not_offered(tmp_path):
    """@AC-sentence_builders-10. A construction with a required role, or a must-show role, the builder doesn't show is left out unless the point says the role goes unsaid."""
    store = store_of(tmp_path, plan=syllabus({"fx_roles": BOTH, "fx_heads": ["hA"], "fx_unsaid": ["FX-TO"]},
                                             {"fx_roles": BOTH, "fx_heads": ["hA"]}))
    render(store)
    assert second(store, 2)["frames"][0]["constructions"] == ["fx-act", "fx-act-too", "fx-must"]
    assert second(store, 3)["frames"][0]["constructions"] == ["fx-act", "fx-act-too"]


def test_a_point_narrows_its_builder(tmp_path):
    """@AC-sentence_builders-11. Lexemes, slots, class, subtype, kinds, words for a role, optional roles and editions each narrow the builder."""
    store = store_of(tmp_path, plan=syllabus(
        {"fx_roles": BOTH, "fx_heads": ["hA"], "fx_cells": ["slot_two"], "fx_may_drop": ["FX-THING"],
         "fx_kinds": ["fx-n"], "fx_note": "fx-ignored"},
        {"fx_roles": BOTH, "fx_class": "fx-d"}, {"fx_roles": BOTH, "fx_sub": "fx-s"},
        {"fx_roles": BOTH, "fx_only": {"FX-THING": ["nD"]}, "fx_kinds": {"FX-DOER": ["fx-p"]}},
        {"fx_roles": BOTH, "fx_eds": ["eb"]}, {"fx_roles": BOTH, "fx_cells": ["slot-9"]},
        {"fx_roles": BOTH, "fx_sub": "fx-zz"}, {"fx_roles": BOTH, "fx_class": "fx-zz"}))
    rep = render(store)
    a = second(store, 2)["frames"]
    assert [f["head"]["lexeme"] for f in a] == ["hA"] and a[0]["head"]["cells"] == [["slot_two", "tekot", "built"]]
    assert [x[0] for x in menu(a[0], "FX-THING")] == ["nF", "nD", "nD"] and a[0]["roles"][1]["optional"] is True
    assert len(menu(a[0], "FX-DOER")) == 6                      # the subject is free of the kinds list
    assert [f["head"]["lexeme"] for f in second(store, 3)["frames"]] == ["hB"]
    assert [f["head"]["lexeme"] for f in second(store, 4)["frames"]] == ["hA"]
    d = second(store, 5)["frames"][0]
    assert {x[0] for x in menu(d, "FX-THING")} == {"nD"} and {x[3] for x in menu(d, "FX-DOER")} == {"fx-p"}
    assert [b["point"] for b in built(store, "c2_ea")["builders"]] == [2, 3, 4, 5]
    assert rep.counts["fx-course"]["builder points with no builder: nothing the chapter has reached fills it"] == 3


def test_headless_construction_where_the_point_asks(tmp_path):
    """@AC-sentence_builders-12. A construction no word licenses is a frame where the point shows a listed role or names the store's word, and nowhere else."""
    store = store_of(tmp_path, plan=syllabus(
        {"fx_roles": ["FX-DOER", "FX-IS"]}, {"fx_roles": ["FX-DOER"], "fx_heads": ["fx-headless"]},
        {"fx_roles": ["FX-DOER"]}, {"fx_roles": ["FX-DOER", "FX-IS"], "fx_heads": ["hA"]}))
    render(store)
    a = second(store, 2)["frames"]
    assert [(f["head"], f["constructions"], f["name"]) for f in a] == [(None, ["fx-is"], "Fx being")]
    assert ("aG", "omes", "built", "fx-q", "slot-1") in menu(a[0], "FX-IS")
    assert [f["head"] for f in second(store, 3)["frames"]] == [None]
    assert all(f["head"] for f in second(store, 4)["frames"])
    assert [b["point"] for b in built(store, "c2_ea")["builders"]] == [2, 3, 4]


def test_menus_are_capped_newest_first(tmp_path):
    """@AC-sentence_builders-14. A menu holds at most `cap` words of a kind, the newest first; an uncapped way keeps all."""
    store = store_of(tmp_path, config=conf(cap=1), plan=syllabus({"fx_roles": BOTH}))
    render(store)
    frame = second(store)["frames"][0]
    assert [x[:2] for x in menu(frame, "FX-THING")] == [("nF", "motos"), ("dH", "opes"), ("nC", "somet"),
                                                         ("p1", "motek")]
    assert [x[3] for x in menu(frame, "FX-DOER")].count("fx-p") == 3


def test_unread_and_unfilled_points_are_counted(tmp_path):
    """@AC-sentence_builders-15. A point nothing fills and a point with an unmapped key get no builder, each counted."""
    store = store_of(tmp_path, plan=syllabus({"fx_roles": ["FX-NONE"]}, {"fx_roles": BOTH, "fx_strange": 1},
                                             chapter=0))
    rep = render(store)
    assert [b["point"] for b in built(store)["builders"]] == [1]
    counts = rep.counts["fx-course"]
    assert counts["builder points with no builder: nothing the chapter has reached fills it"] == 1
    assert counts["builder points with no builder: a key the configuration doesn't map"] == 1


def test_builder_is_mounted_in_its_section(tmp_path):
    """@AC-sentence_builders-16 @AC-sentence_builders-17. A mount at the end of the point's section, or of the chapter where it has none; the file carries the wording; the page holds no form."""
    store = store_of(tmp_path, plan=syllabus({"fx_roles": BOTH, "fx_section": 1}, {"fx_roles": BOTH},
                                             {"fx_roles": BOTH}))
    rep = render(store)
    mount = ('<div class="lkb" hidden data-builders="../fx-builders/{}.json" data-point="{}" '
             'data-failed="Fx builder not loaded"></div>\n')
    page = out(store, "ea/c1_ea.html")
    assert f'<p>Fx prose.</p>\n{mount.format("c1_ea", 1)}<h3 id="2-fx-other">' in page
    assert page.count('class="lkb"') == 1 and "teko" not in page and "<script>" not in page
    assert page.count('<script src="../assets/sentence_builder.js" defer></script>') == 1
    two = out(store, "ea/c2_ea.html")
    assert f'<p>Fx prose.</p>\n{mount.format("c2_ea", 2)}<h3 id="2-fx-other">' in two
    assert f'<p>Fx.</p>\n{mount.format("c2_ea", 3)}{mount.format("c2_ea", 4)}<script src=' in two
    assert rep.counts["fx-course"]["builders with no section of their number, put at the end"] == 2
    data = built(store)
    assert data["w"] == BUILDERS["wording"] and data["head_first"] is False
    assert {"assets/sentence_builder.js", "assets/sentence_builder.css"} <= set(rep.more["fx-course"])
    script = out(store, "assets/sentence_builder.js")
    assert script == (guide_builders.ASSETS / "sentence_builder.js").read_text(encoding="utf-8")
    assert "Fx builder" not in script


@pytest.mark.parametrize("change", [{"place": {"under": "Fx nowhere", "number": r"^(\d+)\."}},
                                    {"place": {"under": "Fx grammar"}}, {"place": None, "head": "first"}])
def test_builder_with_no_place_goes_to_the_end(tmp_path, change):
    """@AC-sentence_builders-16. With no heading to go under, or no number pattern, the builder sits at the end of the chapter."""
    store = store_of(tmp_path, config=conf(**change))
    rep = render(store)
    assert '<p>Fx.</p>\n<div class="lkb"' in out(store, "ea/c1_ea.html")
    assert rep.counts["fx-course"]["builders with no section of their number, put at the end"] == 1
    assert built(store)["head_first"] is (change.get("head") == "first")


def test_place_with_no_under_reads_every_heading(tmp_path):
    """@AC-sentence_builders-16. With no heading to look under, the numbered section anywhere in the chapter takes the builder."""
    store = store_of(tmp_path, config=conf(place={"number": r"^(\d+)\."}))
    render(store)
    assert '<p>Fx prose.</p>\n<div class="lkb"' in out(store, "ea/c1_ea.html")


def test_hosts_are_the_stores(tmp_path):
    """@AC-sentence_builders-8. With no hosts, rules or restrictions configured, only a marking that lists its own lexemes admits a word."""
    store = store_of(tmp_path, config=conf(hosts="fx-text", admits=None, headless=None, cells=None,
                                           specification={"roles": "fx_roles"}, must_show=None),
                     plan=syllabus({"fx_roles": ["FX-THING"]}, chapter=0))
    rep = render(store)
    frame = built(store)["builders"][0]["frames"][0]
    assert menu(frame, "FX-THING") == [("dH", "opes", "built", "fx-adv", "slot-1")]
    assert rep.counts["fx-course"]["builder points with no builder: nothing the chapter has reached fills it"] == 1


@pytest.mark.parametrize("builders, says", [
    ("fx-text", "expected a mapping"), ({"folder": "f"}, "needs 'syllabus'"),
    ({"syllabus": "s.yaml", "folder": ""}, "needs 'folder'"),
    ({"syllabus": "s.yaml", "folder": "f", "place": {"number": "x"}}, "place: number must be a pattern with a group"),
    ({"syllabus": "s.yaml", "folder": "f", "place": {"number": "("}}, "place: number must be a pattern with a group"),
])
def test_bad_builders_section_stops_the_render(tmp_path, builders, says):
    """@AC-sentence_builders-18. A builders section the module can't read stops the render, naming the family."""
    store = store_of(tmp_path)
    (store / "render/guides.yaml").write_text(conf(builders), encoding="utf-8")
    with pytest.raises(site.RenderError, match=f"family fx-course: builders: {says}"):
        render(store)


def test_bad_syllabus_and_wrong_family_stop_the_render(tmp_path):
    """@AC-sentence_builders-18. A syllabus that isn't valid YAML, and builders outside a chapters family, stop the render."""
    store = store_of(tmp_path, plan="fx: [")
    with pytest.raises(site.RenderError, match="guides/course/fx-syllabus.yaml is not valid YAML"):
        render(store)
    c = yaml.safe_load(conf(None))
    c["families"][1]["builders"] = BUILDERS
    (store / "render/guides.yaml").write_text(yaml.safe_dump(c), encoding="utf-8")
    with pytest.raises(site.RenderError, match="family fx-prose: builders: only a chapters family"):
        render(store)


def test_syllabus_that_is_no_mapping_has_no_chapters(tmp_path):
    """@AC-sentence_builders-23. A syllabus with no chapter list lists no chapter, so every chapter is counted."""
    store = store_of(tmp_path, plan="- fx\n")
    assert render(store).counts["fx-course"]["builders: chapters the syllabus doesn't list"] == 2


def found(store: Path) -> list[tuple[str, str, str]]:
    return [(f.level, f.path, f.message) for f in builder_checks.check(store)]


def test_check_reports_what_the_chapter_has_not_reached(tmp_path):
    """@AC-sentence_builders-19. A lexeme taught later, and a head cell or role cell not yet reached, are errors that name the file and the point."""
    store = store_of(tmp_path)
    render(store)
    assert found(store) == []
    path = store / "renderings/fx-builders/c1_ea.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    frame = data["builders"][0]["frames"][0]
    frame["roles"][0]["fillers"].append({"lexeme": "nF", "form": "motos", "cell": "slot_two"})
    frame["roles"][0]["fillers"].append({"lexeme": "p1", "form": "motek", "cell": "fx-pro.fx-obj"})
    frame["head"]["cells"].append(["slot-3", "tekom", "shared"])
    data["builders"].append({"point": 7, "frames": [{"head": {"lexeme": "hB", "cells": []}, "roles": []},
                                                     {"head": None}]})
    path.write_text(json.dumps(data), encoding="utf-8")
    assert found(store) == [
        ("ERROR", "fx-builders/c1_ea.json", "builder 1 offers 1 word(s) the chapter hasn't reached"),
        ("ERROR", "fx-builders/c1_ea.json", "builder 1 offers 3 cell(s) the chapter hasn't reached"),
        ("ERROR", "fx-builders/c1_ea.json", "builder 7 offers 1 word(s) the chapter hasn't reached")]
    assert "nF" not in str(found(store)) and "slot" not in str(found(store))


def test_check_reports_a_point_with_no_builder(tmp_path):
    """@AC-sentence_builders-20. A builder point of a rendered chapter with no builder is an error; one with an unmapped key is a warning; the command exits 1."""
    store = store_of(tmp_path, {"guides/course/c1_eb.md": CHAPTER},
                     plan=syllabus({"fx_roles": ["FX-NONE"]}, {"fx_roles": BOTH, "fx_strange": 1}, {}))
    render(store)
    assert found(store) == [
        ("ERROR", "fx-builders/c2_ea.json", "builder point 2 got no builder"),
        ("WARN", "fx-builders/c2_ea.json",
         "builder point 3 got no builder: its spec uses a key the configuration doesn't map"),
        ("ERROR", "fx-builders/c1_eb.json", "builder point 1 got no builder")]
    r = subprocess.run([sys.executable, str(ROOT / "scripts/check_site.py"), "--store", str(store)],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1 and "[ERROR] fx-builders/c2_ea.json: builder point 2 got no builder" in r.stdout
    assert "2 error(s), 1 warning(s)" in r.stdout


def test_check_has_nothing_to_say_without_builders(tmp_path):
    """@AC-sentence_builders-21. No guide configuration, no builders section, an unfinished one or no syllabus: nothing is reported."""
    store = store_of(tmp_path, config=conf(None))
    render(store)
    assert found(store) == []
    (store / "render/guides.yaml").write_text(conf({"syllabus": "", "folder": "f"}), encoding="utf-8")
    assert found(store) == []
    (store / "render/guides.yaml").write_text(conf(syllabus="guides/course/fx-none.yaml"), encoding="utf-8")
    assert found(store) == []
    (store / "render/guides.yaml").write_text("- fx-list\n", encoding="utf-8")
    assert found(store) == []
    (store / "render/guides.yaml").write_text("fx: [", encoding="utf-8")
    with pytest.raises(site.RenderError, match="render/guides.yaml is not valid YAML"):
        builder_checks.check(store)
    (store / "render/guides.yaml").unlink()
    assert found(store) == []


# --- builders of other shapes ---------------------------------------------------------------

MORE = {
    "specification": {**BUILDERS["specification"], "word": "fx_word", "finals": "fx_finals", "marked": "fx_marked",
             "fixed": "fx_fixed", "fixed_menu": "fx_fixed_menu", "clitic": "fx_clitic",
             "role_cells": "fx_role_cells", "either": "fx_either", "clauses": "fx_clauses"},
    "parts": {"lexeme": "fx_id", "cell": "fx_cell", "sets": "fx_sets", "on": "fx_on", "cells": "fx_cells"},
    "fixed_role": "fx_front", "marked_property": "fx_kind", "word_kinds": ["fx-n"],
}
ACT = {"fx_roles": BOTH, "fx_heads": ["hA"]}


def shaped(tmp_path, *points: dict, **change) -> tuple[Path, object]:
    store = store_of(tmp_path, config=conf(**{**MORE, **change}), plan=syllabus(*points))
    return store, render(store)


def heads(builder: dict) -> list[tuple]:
    return [(f["head"]["lexeme"], f["head"]["cells"], f["roles"]) for f in builder["frames"]]


def unfilled(rep) -> int:
    return rep.counts["fx-course"]["builder points with no builder: nothing the chapter has reached fills it"]


def test_a_word_and_its_endings(tmp_path):
    """@AC-sentence_builders-24. A frame for each reached word of the kinds, newest first, in the reached cells it has."""
    store, rep = shaped(tmp_path, {"fx_word": ["slot-1", "slot_two", "slot-9"]},
                        {"fx_word": ["slot-1"], "fx_kinds": ["fx-who"]},
                        {"fx_word": ["slot-1"], "fx_marked": ["fx-person"]},
                        {"fx_word": ["slot-1"], "fx_only": ["nD"]}, {"fx_word": ["slot-9"]})
    assert heads(second(store, 2)) == [
        ("nF", [["slot-1", "motos", "built"]], []),
        ("nD", [["slot-1", "ketes", "built"], ["slot_two", "ketet", "built"]], []),
        ("nC", [["slot-1", "somes", "recorded"], ["slot_two", "somet", "built"]], [])]
    assert second(store, 2)["frames"][0]["name"] == "nF-hw"
    assert [h[0] for h in heads(second(store, 3))] == ["nC"]
    assert [h[0] for h in heads(second(store, 4))] == ["nC"]
    assert [h[0] for h in heads(second(store, 5))] == ["nD"]
    assert unfilled(rep) == 1
    assert [f.message for f in builder_checks.check(store)] == ["builder point 6 got no builder"]


def test_a_word_builder_by_class_and_capped(tmp_path):
    """@AC-sentence_builders-24. Words of listed classes only; with no kinds named anywhere, every reached word; capped."""
    store, _ = shaped(tmp_path, {"fx_word": ["slot-1"], "fx_finals": ["fx-c"]}, {"fx_word": ["slot-1"]},
                      {"fx_word": ["slot-1"], "fx_kinds": ["fx-q"]}, word_kinds=[], cap=2)
    assert [h[0] for h in heads(second(store, 2))] == ["hA"]
    assert [h[0] for h in heads(second(store, 3))] == ["nF", "hB"]
    assert [h[0] for h in heads(second(store, 4))] == ["aG"]    # a way kept to some roles still names a kind


def test_a_fixed_word_before_the_sentence(tmp_path):
    """@AC-sentence_builders-25. The first reached of the point's fixed words opens every frame, as its headword or in a cell."""
    store, rep = shaped(tmp_path, {**ACT, "fx_fixed": "aG"}, {**ACT, "fx_fixed": {"fx_id": "aG", "fx_cell": "slot-1"}},
                        {**ACT, "fx_fixed": ["fx-unreached", "dH"]}, {**ACT, "fx_fixed": "fx-unreached"},
                        {**ACT, "fx_fixed": {"fx_id": "nD", "fx_cell": "slot-9"}})
    front = second(store, 2)["frames"][0]["roles"][0]
    assert (front["name"], front["macro"], front["optional"]) == ("fx_front", None, False)
    assert [(f["lexeme"], f["kind"], f["cell"], f["form"], f["gloss"]) for f in front["fillers"]] == [
        ("aG", "fixed", None, "aG-hw", "quality")]
    assert front["fillers"][0]["state"] in ("listed", "recorded", "built") and "sets" not in front["fillers"][0]
    assert [r["name"] for r in second(store, 2)["frames"][0]["roles"]] == ["fx_front", "fx_doer", "fx_thing"]
    assert menu(second(store, 3)["frames"][0], None) == [("aG", "omes", "built", "fixed", "slot-1")]
    assert menu(second(store, 4)["frames"][0], None)[0][0] == "dH"
    assert unfilled(rep) == 2
    # a headword stands in no cell, so the check has nothing to say of the fixed words
    assert [f.message for f in builder_checks.check(store)] == [
        "builder point 5 got no builder", "builder point 6 got no builder"]


def test_a_menu_of_fixed_words(tmp_path):
    """@AC-sentence_builders-26. Each reached word of the menu, naming the head cell it goes with; none reached, no builder."""
    store, rep = shaped(tmp_path, {**ACT, "fx_fixed_menu": [
        {"fx_id": "aG", "fx_sets": "slot-1"}, {"fx_id": "fx-unreached"}, {"fx_id": "dH", "fx_sets": "slot_two"}]},
        {**ACT, "fx_fixed_menu": [{"fx_id": "fx-unreached"}]})
    front = second(store, 2)["frames"][0]["roles"][0]
    assert [(f["lexeme"], f["sets"]) for f in front["fillers"]] == [("aG", "slot-1"), ("dH", "slot_two")]
    assert unfilled(rep) == 1


def test_a_clitic_on_the_fixed_word_or_a_role(tmp_path):
    """@AC-sentence_builders-27. The carrier's words in each reached cell they have; a word with none leaves the menu."""
    store, rep = shaped(
        tmp_path,
        {**ACT, "fx_fixed": "nD", "fx_clitic": {"fx_cells": ["slot_two", "slot-9"], "fx_on": "fx_front"}},
        {**ACT, "fx_clitic": {"fx_cells": ["slot_two"], "fx_on": "FX-THING"}},
        {**ACT, "fx_clitic": {"fx_cells": ["slot-9"], "fx_on": "FX-THING"}},
        {**ACT, "fx_fixed": "aG", "fx_clitic": {"fx_cells": ["slot_two"], "fx_on": "fx_front"}})
    assert menu(second(store, 2)["frames"][0], None) == [("nD", "ketet", "built", "fixed", "slot_two")]
    assert menu(second(store, 3)["frames"][0], "FX-THING") == [
        ("nD", "ketet", "built", "fx-n", "slot_two"), ("nC", "somet", "built", "fx-who", "slot_two")]
    assert len(menu(second(store, 3)["frames"][0], "FX-DOER")) > 2      # the other role is as it was
    assert unfilled(rep) == 2


def test_a_role_given_one_cell(tmp_path):
    """@AC-sentence_builders-28. Every reached word of the store's word kinds with the cell; no builder where none has it."""
    store, rep = shaped(tmp_path, {**ACT, "fx_role_cells": {"FX-THING": "slot_two"}},
                        {**ACT, "fx_role_cells": {"FX-THING": "slot-9"}})
    assert menu(second(store, 2)["frames"][0], "FX-THING") == [
        ("nD", "ketet", "built", "fx-n", "slot_two"), ("nC", "somet", "built", "fx-who", "slot_two")]
    assert unfilled(rep) == 1


def test_alternatives(tmp_path):
    """@AC-sentence_builders-29. The first alternative for the edition that fills; an unmapped key inside leaves the point unread."""
    store, rep = shaped(tmp_path, {"fx_either": [
        {"fx_eds": ["eb"], **ACT}, {"fx_roles": BOTH, "fx_heads": ["fx-unreached"]}, {"fx_word": ["slot-1"]}, ACT]},
        {"fx_either": [{"fx_eds": ["eb"], **ACT}]}, {"fx_either": [{"fx_unmapped": 1}]}, {"fx_either": "fx-text"},
        {"fx_either": [{"fx_roles": BOTH, "fx_heads": ["fx-unreached"]}]})
    assert [h[0] for h in heads(second(store, 2))] == ["nF", "nD", "nC"]
    assert unfilled(rep) == 1        # the last; the point for another edition alone is no point here
    assert [f.message for f in builder_checks.check(store) if f.level == "ERROR"] == [
        "builder point 6 got no builder"]
    assert rep.counts["fx-course"]["builder points with no builder: a key the configuration doesn't map"] == 2


def test_two_clauses(tmp_path):
    """@AC-sentence_builders-30. One builder at the point's place holding each clause's frames; both clauses or none."""
    store, rep = shaped(tmp_path, {"fx_clauses": [ACT, {"fx_word": ["slot-1"]}]},
                        {"fx_clauses": [ACT, {"fx_word": ["slot-9"]}]},
                        {"fx_clauses": [{"fx_clauses": [ACT, ACT]}, ACT]})
    made = built(store, "c2_ea")["builders"]
    assert [b["point"] for b in made] == [2, 4] and "frames" not in made[0]
    first, last = made[0]["clauses"]
    assert first["frames"][0]["head"]["lexeme"] == "hA" and last["frames"][0]["roles"] == []
    assert last["frames"][0]["head"]["kind"] == "fx-n" and "join" not in made[0] and "pairs" not in made[0]
    assert len(made[1]["clauses"]) == 3                      # clauses inside a clause are clauses of the one builder
    assert out(store, "ea/c2_ea.html").count('class="lkb"') == 2
    assert unfilled(rep) == 1 and rep.counts["fx-course"]["builders built"] == 3
    assert built(store, "c2_ea")["labels"].keys() >= {"slot-1"}
    assert [f.message for f in builder_checks.check(store)] == ["builder point 3 got no builder"]


LINES = {"specification": {**MORE["specification"], "join": "fx_join", "pairs": "fx_pairs", "english": "fx_line",
                  "reorder": "fx_reorder", "ask": "fx_ask"},
         "parts": {**MORE["parts"], "wrap": "fx_wrap", "english": "fx_line"}}
ANY = {"fx_roles": BOTH}


def test_clauses_carry_their_join_and_pairs(tmp_path):
    """@AC-sentence_builders-31. The join as written; the pairs of reached head words of the first and last clause."""
    store, _ = shaped(tmp_path, {"fx_clauses": [ANY, ANY], "fx_join": "{A} fx {b}", "fx_pairs": [
        ["hA", "hB"], ["hA", "fx-unreached"], "fx-text", ["hA"], ["hB", "hA"]]},
        {"fx_clauses": [ACT, ANY], "fx_pairs": [["hB", "hA"]]}, **LINES)
    assert second(store, 2)["join"] == "{A} fx {b}" and second(store, 2)["pairs"] == [["hA", "hB"], ["hB", "hA"]]
    assert "pairs" not in second(store, 3)                   # the first clause has no such head word


def test_a_point_says_how_its_line_reads(tmp_path):
    """@AC-sentence_builders-32. Cell templates, the fixed word's template, the two switches; a menu word's own template; none where the point gives none."""
    store, _ = shaped(
        tmp_path, {**ACT, "fx_line": {"slot-1": "fx {S}", "fx_wrap": "fx {X}"}, "fx_fixed": "aG",
                   "fx_reorder": True, "fx_ask": True},
        {**ACT, "fx_fixed_menu": [{"fx_id": "aG", "fx_line": "fx own {x}"}, {"fx_id": "dH"}], "fx_line": "fx-text",
         "fx_reorder": False}, **LINES)
    b = second(store, 2)
    assert (b["english"], b["wrap"], b["reorder"], b["ask"]) == ({"slot-1": "fx {S}"}, "fx {X}", True, True)
    plain = second(store, 3)
    assert not {"english", "wrap", "reorder", "ask"} & set(plain)
    assert [f.get("wrap") for f in plain["frames"][0]["roles"][0]["fillers"]] == ["fx own {x}", None]


def test_the_question_word(tmp_path):
    """@AC-sentence_builders-33. Carried once reached, as its headword or in a cell, with the cells never asked; the check reports one not reached."""
    store, _ = shaped(tmp_path, question={"lexeme": "aG", "not_cells": ["slot-3"]})
    q = built(store)["question"]
    assert (q["lexeme"], q["cell"], q["form"], q["gloss"], q["not_cells"]) == ("aG", None, "aG-hw", "quality", ["slot-3"])
    store, _ = shaped(tmp_path / "cell", question={"lexeme": "aG", "cell": "slot-1"})
    assert [built(store)["question"][k] for k in ("form", "state", "cell", "not_cells")] == ["omes", "built", "slot-1", []]
    store, _ = shaped(tmp_path / "later", question={"lexeme": "hB"})
    assert "question" not in built(store) and found(store) == []
    path = store / "renderings/fx-builders/c1_ea.json"
    path.write_text(json.dumps({**built(store), "question": {"lexeme": "hB"}}), encoding="utf-8")
    assert found(store) == [("ERROR", "fx-builders/c1_ea.json", "the question word is one the chapter hasn't reached")]


def test_gloss_rules(tmp_path):
    """@AC-sentence_builders-34. Text added where the whole gloss fits a pattern, and a pattern's find taken out of the cut gloss."""
    store, _ = shaped(tmp_path, gloss_rules=[{"match": "more$", "add": " fx-plus"}, {"strip": r"\s+D$"}, "fx-text",
                                             {"match": "fx-never", "add": "fx-no"}])
    glosses = {f["lexeme"]: f["gloss"] for f in built(store)["builders"][0]["frames"][0]["roles"][0]["fillers"]}
    assert (glosses["nC"], glosses["nD"], glosses["p1"]) == ("thing C fx-plus", "thing", "pro one")


LINE = {
    "subject": ["FX-DOER"], "fallback": "{S} {V}{R} [{cell}] {fx-none}",
    "headless": "{S} fxis{R}", "headless_cell": "fx-bare",
    "cells": {"slot-1": ["{S} {be} {Ving}{R}", "{Be} {S} {Ving}{R}"], "slot_two": "{S} {Vd} {FX-THING}{R} {n}{odd}"},
    "tokens": {"S": {"subject": "subj"}, "V": {"head": ""}, "Ving": {"head": "fxing"},
               "Vd": {"head": [{"when": {"first": ["pro"]}, "say": "fxed"}, {"say": ""}]},
               "be": {"subject": "be"}, "Be": {"subject": "be", "capital": True}, "R": {"rest": True},
               "cell": {"label": True}, "n": {"of_head": "bare"}, "odd": {"fx": 1}},
    "classes": {"fx-pron": {"kind": ["fx-p"]}},
    "choices": {"subj": [{"when": {"none": True}, "say": ""}, {"when": {"is": "fx-pron"}, "say": "{x}"}, {"say": "dd {x}"}],
                "be": [{"when": {"first": ["pro"]}, "say": "fxam"}, {"say": "fxis"}],
                "obj": [{"when": {"not": "fx-pron", "gloss": "^thing", "cell": ["slot-1"]}, "say": "dd {x} {x:fx-map} {nn}"},
                        {"when": {"none": True}, "say": "fx-nobody"}, {"say": "{x:fx-map}"}],
                "bare": "{x}"},
    "maps": {"fx-map": {"thing": "thang"}},
    "roles": {"FX-THING": "{obj}"}, "order": ["FX-THING"],
    "inflect": {"fxing": {"words": {"act": "acting", "later on": "fx-whole"}, "rules": [["(", "x"], ["r$", "rring"]]},
                "fxed": {"words": {"fx-other": "fx"}, "then": "fxing"}},
    "overrides": [{"when": {"construction": ["fx-never"]}, "roles": {"FX-THING": "fx-never"}},
                  {"when": {"head": ["hB"], "cell": ["slot-1"], "roles": {"FX-THING": {"kind": ["fx-who"]}}},
                   "roles": {"FX-THING": "fxwho {x}"}, "finish": {"stop": "!"}}],
    "fixed": [{"cells": ["slot-1"], "say": "fxnot {x}"}],
    "no_subject": {"say": " (fx who)", "not_cells": ["slot-3"]},
    "finish": {"capital": True, "stop": ".", "ask": "?", "stopped": "[.?!]$", "fixes": [["\\bpro\\b", "Pro"], ["(", "x"]],
               "keep_capital": "^Pro\\b"},
}
WORDS = {**BUILDERS["wording"], "ask": "Fx ask", "say": "Fx say", "reorder": "Fx reorder", "left_out": "(fx out)"}


def drive(store: Path, page: str, steps: list, sound: bool = False) -> dict:
    import subprocess
    done = subprocess.run(["node", str(ROOT / "tests/js/sentence_builder_browser.js"), str(store / "renderings"),
                           page, json.dumps(steps)] + (["sound"] if sound else []),
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got["errors"] == [] and got["storage"] == 0
    return got


def _playwright() -> bool:
    import shutil
    import subprocess
    return shutil.which("node") is not None and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


browser = pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")


def pick(mount: int, what: str, value: int, nth: int = 0) -> dict:
    sel = what if what.startswith(".") else f"select[data-role={what}]"
    return {"mount": mount, "pick": sel, "value": value, "nth": nth}


def lined(tmp_path, *points: dict, steps: list = (), **change) -> dict:
    store = store_of(tmp_path, config=conf(**{**MORE, **LINES, "english": LINE, "wording": WORDS, **change}),
                     plan=syllabus(*points))
    render(store)
    return drive(store, "ea/c2_ea.html", list(steps))


@browser
def test_the_line_is_made_by_the_stores_rules(tmp_path):
    """@AC-sentence_builders-35. In a browser: cell templates, a point's own first, spelling rules, agreement, phrases in order, a left-out role and subject, a fitting rule; no line where it is off; the gloss frame with no rules."""
    got = lined(tmp_path, {"fx_roles": BOTH, "fx_may_drop": BOTH, "fx_line": {"slot-3": "fx own {S}"}},
                {"fx_word": ["slot-1", "slot_two"]}, steps=[
        pick(0, "fx_doer", 6), pick(0, "fx_thing", 7), pick(0, ".lkb-cell", 1), pick(0, ".lkb-cell", 2),
        pick(0, ".lkb-cell", 0), pick(0, "fx_doer", 0), pick(0, ".lkb-frame", 1), pick(0, "fx_thing", 3),
        pick(0, "fx_thing", 0), pick(1, ".lkb-frame", 1), pick(1, ".lkb-cell", 1)])
    assert got["open"][0]["line"] == "Tekot fxis acting motos."       # a word with no gloss stands as its form
    assert [m[3][-1] for m in got["open"][0]["menus"][1:3]] == ["meko — pro one", "motek — pro two"]
    assert got["open"][0]["menus"][2][3][4] == "ketes — dd thing D thang D {nn}"      # a role's phrase on its menu
    assert [s["line"] for s in got["steps"]] == [
        "Pro one fxam acting motos.",                  # agreement by the subject's first word; a fix
        "Pro one fxam acting Pro two.",
        "Pro one acting Pro two act{odd}.",            # a spelling table chosen by the subject, a role placed, an unknown token left
        "Fx own Pro one.",                             # the point's own template
        "Pro one fxam acting Pro two.",
        "Fxis acting Pro two. (fx who)",               # the subject left out
        "Fxis laterring motos. (fx who)",              # another head word, by rule; the subject stays left out
        "Fxis laterring fxwho thing C! (fx who)",      # a rule that fits the words chosen
        "Fxis laterring. (fx who)",                    # a role left out
        "Fxis thing D.", "Thing D {FX-THING} thing D{odd}."]
    assert got["open"][0]["buttons"] == []             # no question word, no order switch
    off = lined(tmp_path / "off", ACT, english={"show": False})
    assert (off["open"][0]["line"], off["open"][0]["lineHidden"]) == ("", True)
    none = lined(tmp_path / "none", ACT, {"fx_roles": BOTH, "fx_heads": ["hB"]}, english=None)
    assert [b["line"] for b in none["open"]] == ["tekot acts on motos — Slot one", "Slot one"]


@browser
def test_a_reader_reorders_asks_and_picks_a_fixed_word(tmp_path):
    """@AC-sentence_builders-36. In a browser: the order switch keeps the fixed word first; the question switch puts the question word first and asks; a fixed word moves the head cell and wraps the line; a cell never asked hides the switch."""
    got = lined(tmp_path, {**ACT, "fx_reorder": True, "fx_fixed_menu": [
        {"fx_id": "aG", "fx_sets": "slot_two", "fx_line": "fxso {x} {X}"}, {"fx_id": "dH", "fx_sets": "slot-1"}]},
        {"fx_roles": ["FX-DOER", "FX-IS"], "fx_heads": ["fx-headless"], "fx_ask": True,
         "fx_line": {"fx-bare": "{S} fxbare{R}"}}, ACT,
        question={"lexeme": "aG", "not_cells": ["slot-3"]}, steps=[
            pick(0, "fx_doer", 3), {"mount": 0, "click": ".lkb-reorder"}, {"mount": 0, "click": ".lkb-ask"},
            pick(0, "fx_front", 1), {"mount": 1, "click": ".lkb-ask"}, {"mount": 2, "click": ".lkb-ask"},
            pick(2, ".lkb-cell", 2)])
    first, steps = got["open"][0], got["steps"]
    assert first["menus"][-1][2] == "1"                         # the first fixed word names the second cell
    assert first["line"] == "fxso tekot act motos act{odd} Tekot act motos act{odd}"
    assert first["buttons"] == [["lkb-ask", "Fx ask", "false", False], ["lkb-reorder", "Fx reorder", None, False]]
    assert steps[0]["sentences"] == [["aG-hw", "ketes", "motos", "tekot"]]
    assert steps[1]["sentences"][0][0] == "aG-hw" and steps[1]["sentences"][0] != steps[0]["sentences"][0]
    assert sorted(steps[1]["sentences"][0]) == sorted(steps[0]["sentences"][0])
    assert steps[2]["buttons"][0] == ["lkb-ask", "Fx say", "true", False]
    assert steps[2]["sentences"] == steps[1]["sentences"]       # a fixed word in front: the question word isn't added
    assert steps[3]["menus"][-1][2] == "0" and steps[3]["line"] == "fxnot fxis dd thing D acting motos"
    headless = got["open"][1]
    assert headless["sentences"][0][0] == "aG-hw" and headless["line"] == "Tekot fxbare motos?"
    assert headless["buttons"] == [["lkb-ask", "Fx say", "true", False]]
    assert (steps[4]["sentences"], steps[4]["line"]) == ([["tekot", "motos"]], "Tekot fxbare motos.")
    assert steps[5]["sentences"] == [["aG-hw", "tekot", "motos", "teko-s"]] and steps[5]["line"] == "Fxis tekot acting motos?"
    assert steps[6]["sentences"] == [["tekot", "motos", "tekom"]] and steps[6]["buttons"][0][3] is True
    assert steps[6]["line"] == "Tekot act motos [slot-3] {fx-none}."


@browser
def test_two_clauses_read_as_one_line(tmp_path):
    """@AC-sentence_builders-37. In a browser: each clause's menus and words, one line by the join, and the paired head word following either way."""
    got = lined(tmp_path, {"fx_clauses": [ANY, ANY], "fx_join": "{A} fxand {b} / {a} {B}",
                           "fx_pairs": [["hA", "hB"], ["hB", "hA"]]}, {"fx_clauses": [ACT, ACT]},
                steps=[pick(0, ".lkb-frame", 1), pick(0, ".lkb-frame", 1, nth=1)])
    one = got["open"][0]
    assert one["clauses"] == 2 and one["sentences"] == [["tekot", "motos", "teko-s"], ["motos", "motos", "pokos"]]
    assert one["line"] == ("Tekot fxis acting motos fxand dd motos fxis laterring motos / "
                           "tekot fxis acting motos Dd motos fxis laterring motos")
    assert [m[0] for m in one["menus"]].count("lkb-frame") == 2
    assert got["open"][1]["line"] == "Tekot fxis acting motos. Tekot fxis acting motos."     # no join: side by side
    assert got["steps"][0]["sentences"] == [["motos", "motos", "pokos"], ["motos", "motos", "teko-s"]]   # the doer kept
    assert got["steps"][1]["sentences"] == [["motos", "motos", "teko-s"], ["motos", "motos", "pokos"]]


def test_the_engine_holds_no_words():
    """@AC-sentence_builders-38. Outside its comments the script shows no text of its own, and it parses."""
    import re
    import shutil
    import subprocess
    js = (ROOT / "lectkit/assets/sentence_builder.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    shown = [x for x in re.findall(r'"((?:[^"\\]|\\.)*)"', code) if " " in x.strip() and re.search(r"[A-Za-z]{3}", x)]
    assert [x for x in shown if not x.startswith(("lkb-", "use strict"))] == []
    assert "localStorage" not in code and "sessionStorage" not in code
    if shutil.which("node"):
        assert subprocess.run(["node", "--check", str(ROOT / "lectkit/assets/sentence_builder.js")]).returncode == 0


# --- recorded sentences, another sentence, kept words, a clitic subject, colours, sound -----

SAID = {"corpus/tr/two.md": "\n".join([
    "- `T2 5.00` **Speaker Two:** motos tekot ketes somet",
    "- `T2 9.00` **Speaker Two:** motos tekot ketes",
    "- `T2 12.00` **Speaker Two:** motos tekom", ""])}
DROP = {"fx_roles": BOTH, "fx_heads": ["hA"], "fx_may_drop": ["FX-THING"]}
HB = {"fx_roles": BOTH, "fx_heads": ["hB"]}


def said(tmp_path, *points: dict, files: dict | None = None, **change) -> Path:
    store = store_of(tmp_path, {**SAID, **(files or {})},
                     config=conf(**{**MORE, **LINES, "english": LINE, "wording": WORDS, **change}), plan=syllabus(*points))
    render(store)
    return store


def cited(text: str, at: int, gloss: str = "") -> str:
    """The citation block the guide pages show for a unit of reel T2."""
    return (f'<div class="cited">\n<p class="c-text"><code>{text}</code></p>\n'
            + (f'<p class="c-gloss"><em>{gloss}</em></p>\n' if gloss else "")
            + f'<p class="c-cite">Speaker Two ~ Reel T2 at {at} <span class="c-lect">&lt;A&gt;</span></p>\n</div>')


def test_a_builder_knows_what_was_recorded(tmp_path):
    """@AC-sentence_builders-39. The frame, cell and words a held unit bears out, the shortest such unit, no token for two words, a role left out, the rule's number, none where nothing bears it out, nothing without the rule."""
    store = said(tmp_path, ACT, DROP, HB, recorded={"maximum": 5})
    act, drop, hb = second(store, 2), second(store, 3), second(store, 4)
    unit = {"frame": 0, "cell": 1, "picks": [2, 3], "block": cited("motos tekot ketes", 9)}
    assert act["recorded"] == [unit]              # the head word's own token is not also the doer's
    assert drop["recorded"] == [unit, {"frame": 0, "cell": 2, "picks": [2, -1], "block": cited("motos tekom", 12)}]
    assert "recorded" not in hb
    assert second(said(tmp_path / "one", DROP, recorded={"maximum": 1}), 2)["recorded"] == [unit]
    assert "recorded" not in second(said(tmp_path / "off", ACT), 2)


@browser
def test_a_builder_opens_on_a_recorded_sentence(tmp_path):
    """@AC-sentence_builders-40. In a browser: the builder opens on the recorded sentence with the unit under it; it goes when a word changes and comes back with the words."""
    store = said(tmp_path, ACT, recorded={}, wording={**WORDS, "recorded": "Fx heard:"})
    got = drive(store, "ea/c2_ea.html", [pick(0, "fx_doer", 0), pick(0, "fx_doer", 2)])
    first = got["open"][0]
    assert first["sentences"] == [["motos", "ketes", "tekot"]]
    assert first["heard"] == [["Fx heard:\nmotos tekot ketes\nSpeaker Two ~ Reel T2 at 9 <A>\n", False]]
    assert got["steps"][0]["heard"] == [["", True]] and got["steps"][1]["heard"] == first["heard"]
    plain = drive(said(tmp_path / "plain", ACT), "ea/c2_ea.html", [])
    assert plain["open"][0]["heard"] == [["", True]] and plain["open"][0]["sentences"] == [["tekot", "motos", "teko-s"]]


DOUBT_MAP = (CORPUS_MAP.replace("block_fields: {gloss: gloss}",
                                "block_fields: {gloss: gloss, spelling: text, lect: lect}\n  no_lect: [fx-none]")
             .replace("    reader: transcript\n", "    reader: transcript\n    notation: fx\n")
             .replace("documents:\n", "documents:\n  - id: an\n    files: [\"corpus/an/*.md\"]\n    reader: transcript\n"
                                      "    lect: fx-a\n    attests: false\n"
                                      "    anchor_parts: '(?P<source>\\S+)\\s+(?P<time>[\\d.]+)$'\n")
             + 'notations:\n  - {id: fx, doubt: "?"}\n')
DOUBTED = {
    ".lectkit/corpus.yaml": DOUBT_MAP,
    "corpus/tr/two.md": "\n".join([
        "- `T2 9.00` **Speaker Two:** motos tekot ketes ?somet",
        "- `T2 12.00` **Speaker Two:** motos tekkom", "",
        "**Reading** (2030-01-02)", "unit: T2 9.00", "gloss: Fx project gloss.", "",
        "**Reading** (2030-01-03)", "unit: T2 12.00", "spelling: motos tekom", ""]),
    "guides/entries/stema.md": guide("### stemA", block("fx-quote", dict(reel="T2", at="9s"), dict(reel="T2", at="12s"))),
}


def test_a_recorded_sentence_is_the_guides_citation_block(tmp_path):
    """@AC-sentence_builders-46. The builder's file carries the very block a guide's citing block of the unit shows: the doubt mark as written, the project's gloss and reading, the citation line; marked and behind the reveal as the page's is."""
    store = said(tmp_path, DROP, files=DOUBTED, recorded={})
    got = [r["block"] for r in second(store, 2)["recorded"]]
    assert got == [cited("motos tekot ketes ?somet", 9, "Fx project gloss."), cited("motos tekom", 12)]
    assert "\n".join(got) in out(store, "fx-dict.html")
    hide = {"hide": True, "default": "a hidden speaker", "switch": "Fx names", "reveal": "Fx show"}
    c = yaml.safe_load(conf(**{**MORE, **LINES, "english": LINE, "wording": WORDS, "recorded": {}}))
    c["speakers"] = hide
    marked = store_of(tmp_path / "marked", {**DOUBTED, **SOUNDED}, config=yaml.safe_dump(c), plan=syllabus(DROP))
    render(marked)
    got = [r["block"] for r in second(marked, 2)["recorded"]]
    assert 'lang="und-x-fxa" data-syl="mo-tos te-kom"' in got[1] and 'class="speaker-name"' in got[1]
    assert "\n".join(got) in out(marked, "fx-dict.html")


@browser
def test_the_script_draws_the_block_as_it_is(tmp_path):
    """@AC-sentence_builders-46. In a browser: the block under the sentence is the file's, unchanged."""
    store = said(tmp_path, DROP, files=DOUBTED, recorded={})
    first = drive(store, "ea/c2_ea.html", [])["open"][0]
    assert first["blocks"] == [second(store, 2)["recorded"][0]["block"]]


def test_a_unit_the_checks_reject_is_not_offered(tmp_path):
    """@AC-sentence_builders-47. A unit of a document that doesn't attest, one whose place fits another unit too, and one the project gives no lect are not offered, and are counted; a sound unit still is."""
    line = "- `T2 9.00` **Speaker Two:** motos tekot ketes"
    files = {".lectkit/corpus.yaml": DOUBT_MAP,
             "corpus/tr/two.md": "\n".join([line, "- `T2 12.00` **Speaker Two:** motos tekom",
                                           "- `T2 20.00` **Speaker Two:** motos tekot ketes", "",
                                           "**Reading** (2030-01-02)", "unit: T2 20.00", "lect: fx-none", ""]),
             "corpus/tr/three.md": line + "\n",
             "corpus/an/four.md": "- `T4 9.00` **Speaker Two:** motos tekot ketes\n"}
    store = store_of(tmp_path, files, config=conf(**{**MORE, **LINES, "english": LINE, "wording": WORDS, "recorded": {}}),
                     plan=syllabus(ACT, DROP))
    rep = render(store)
    assert "recorded" not in second(store, 2)
    assert second(store, 3)["recorded"] == [{"frame": 0, "cell": 2, "picks": [2, -1], "block": cited("motos tekom", 12)}]
    assert rep.counts["fx-course"]["builders: recorded units the citing-block checks hold back"] == 4


@browser
def test_a_reader_asks_for_another_sentence(tmp_path):
    """@AC-sentence_builders-41. In a browser: another sentence that isn't the one on show, the recorded one first where it isn't on show; no control without the words."""
    store = said(tmp_path, ACT, recorded={}, wording={**WORDS, "another": "Fx another"})
    got = drive(store, "ea/c2_ea.html", [{"mount": 0, "click": ".lkb-another"}, {"mount": 0, "click": ".lkb-another"}])
    first, other, back = got["open"][0], got["steps"][0], got["steps"][1]
    assert ["lkb-another", "Fx another", None, False] in first["buttons"]
    assert (other["sentences"], other["heard"][0][1]) != (first["sentences"], False) and other["heard"][0][1] is True
    assert back["sentences"] == first["sentences"] and back["heard"] == first["heard"]
    assert all(b[0] != "lkb-another" for b in drive(said(tmp_path / "bare", ACT), "ea/c2_ea.html", [])["open"][0]["buttons"])


@browser
def test_changing_the_head_word_keeps_the_other_words(tmp_path):
    """@AC-sentence_builders-42. In a browser: a role keeps its word where the new head word's menu has it, and the cell; otherwise the menu's first."""
    got = lined(tmp_path, ANY, steps=[pick(0, "fx_doer", 2), pick(0, "fx_thing", 3), pick(0, ".lkb-frame", 1),
                                      pick(0, ".lkb-frame", 0), pick(0, "fx_doer", 0), pick(0, ".lkb-frame", 1)])
    s = got["steps"]
    assert s[1]["sentences"] == [["motos", "ketes", "teko-s"]]
    assert s[2]["sentences"] == [["motos", "ketes", "pokos"]]          # both words kept; the cell too
    assert s[3]["sentences"] == [["motos", "ketes", "teko-s"]]
    assert s[5]["sentences"][0][0] != "tekot"                           # a word the new head word's menu lacks


CLITICS = {**LINE, "clitics": {"slot-1": {"gloss": "fxclitic", "kind": "fx-p"}}}
POINT_CLITIC = {"fx_cells": ["slot-1"], "fx_on": "FX-THING", "subject": {"slot-1": "fxpointsub"}}


def test_frames_say_whether_a_clitic_may_stand_for_the_subject(tmp_path):
    """@AC-sentence_builders-43. Where the english rules name clitics, each frame says whether every construction of it leaves the subject optional."""
    store = said(tmp_path, ANY, english=CLITICS)
    frames = {f["head"]["lexeme"]: f.get("subject_open") for f in second(store, 2)["frames"]}
    assert frames == {"hA": False, "hB": True}
    assert all("subject_open" not in f for f in second(said(tmp_path / "plain", ANY), 2)["frames"])
    own = second(said(tmp_path / "own", {**ANY, "fx_clitic": POINT_CLITIC}), 2)
    assert own["clitic_subject"] == {"slot-1": "fxpointsub"} and [f.get("subject_open") for f in own["frames"]] == [False, True]


@browser
def test_a_clitic_stands_in_for_the_subject(tmp_path):
    """@AC-sentence_builders-43. In a browser: the subject left out and a word in a clitic's cell chosen, the line takes the clitic's subject and no note; not where a construction requires the subject."""
    store = said(tmp_path, {"fx_roles": BOTH, "fx_may_drop": ["FX-DOER"]}, english=CLITICS)
    got = drive(store, "ea/c2_ea.html", [pick(0, "fx_doer", 0), pick(0, ".lkb-frame", 1), pick(0, "fx_doer", 0)])
    assert got["steps"][0]["line"].endswith("(fx who)")                  # hA: its construction requires the doer
    assert got["steps"][2]["line"] == "Fxclitic fxis laterring motos."
    plain = drive(said(tmp_path / "plain", {"fx_roles": BOTH, "fx_may_drop": ["FX-DOER"]}), "ea/c2_ea.html",
                  [pick(0, ".lkb-frame", 1), pick(0, "fx_doer", 0)])
    assert plain["steps"][1]["line"].endswith("(fx who)")
    mine = drive(said(tmp_path / "own", {"fx_roles": BOTH, "fx_may_drop": ["FX-DOER"], "fx_clitic": POINT_CLITIC},
                      english=CLITICS), "ea/c2_ea.html", [pick(0, ".lkb-frame", 1), pick(0, "fx_doer", 0)])
    assert mine["steps"][1]["line"] == "Fxpointsub fxis laterring motos."       # the point's own word first


@browser
def test_roles_have_their_colours(tmp_path):
    """@AC-sentence_builders-44. In a browser: each role's word, menu and phrase share a class, the head word another; none without the setting."""
    store = said(tmp_path, ACT, colours=True)
    first = drive(store, "ea/c2_ea.html", [])["open"][0]
    assert [w[1] for w in first["words"]] == ["lkb-word lkb-recorded lkb-c0", "lkb-word lkb-built lkb-c1",
                                              "lkb-word lkb-recorded lkb-ch"]
    assert first["picks"] == ["lkb-pick lkb-c0", "lkb-pick lkb-c1", "lkb-pick lkb-ch"]
    assert first["painted"] == [["Tekot", "lkb-c0"], ["acting", "lkb-ch"], ["motos", "lkb-c1"]]   # agreement is not the subject
    plain = drive(said(tmp_path / "plain", ACT), "ea/c2_ea.html", [])["open"][0]
    assert all("lkb-c" not in w[1] for w in plain["words"]) and plain["painted"] == [] and plain["picks"] == ["lkb-pick"] * 3


SOUNDED = {"paradigm/syllabifier.yaml": "vowels: [e, o]\nconsonants: [p, t, k, s, m]\ndivision:\n  onset: 1\n",
           ".lectkit/formats.yaml": ("files:\n  - {path: paradigm/fx-closed.yaml, format: closed-paradigms}\n"
                                     "  - {path: paradigm/syllabifier.yaml, format: syllabifier}\n"),
           "render/words.yaml": 'language: {default: und-x-fx, lects: {fx-a: und-x-fxa}}\nsyllable_marker: "-"\n'}


def test_forms_carry_their_syllables(tmp_path):
    """@AC-sentence_builders-45. With the words marked, every form a builder offers carries its syllables, the file its language tag, the mount the drawn mark; nothing without marking."""
    store = said(tmp_path, ACT, files=SOUNDED)
    doc = built(store, "c2_ea")
    frame = doc["builders"][0]["frames"][0]
    assert doc["lang"] == "und-x-fxa" and frame["head"]["cells"][1] == ["slot_two", "tekot", "built", "te-kot"]
    assert [(f["form"], f["syl"]) for f in frame["roles"][0]["fillers"]][:3] == [("tekot", "te-kot"), ("sss", ""), ("motos", "mo-tos")]
    assert 'class="lkb" hidden data-lectkit-drawn data-builders=' in out(store, "ea/c2_ea.html")
    asked = built(said(tmp_path / "asked", {**ACT, "fx_fixed": "aG"}, files=SOUNDED, question={"lexeme": "aG"},
                       recorded={}), "c2_ea")
    assert asked["question"]["syl"] == "" and "recorded" not in asked["builders"][0]   # a word nothing keys bears out nothing
    plain = built(said(tmp_path / "plain", ACT), "c2_ea")
    assert "lang" not in plain and len(plain["builders"][0]["frames"][0]["head"]["cells"][1]) == 3
    assert "data-lectkit-drawn" not in out(said(tmp_path / "plain2", ACT), "ea/c2_ea.html")


@browser
def test_a_built_sentence_is_heard(tmp_path):
    """@AC-sentence_builders-45. In a browser: each word marked for the site's sound, the play control playing them in turn; no control without the words or the marking."""
    store = said(tmp_path, ACT, files=SOUNDED, wording={**WORDS, "play": "Fx play"})
    got = drive(store, "ea/c2_ea.html", [{"mount": 0, "click": ".lkb-play"}, {"mount": 0, "wait": 800}], sound=True)
    first = got["open"][0]
    assert [w[2:] for w in first["words"]] == [["und-x-fxa", "te-kot"], ["und-x-fxa", "mo-tos"], ["und-x-fxa", "te-kos"]]
    assert ["lkb-play", "Fx play", None, False] in first["buttons"]
    assert got["steps"][1]["played"] == ["te-kot", "mo-tos", "te-kos"]
    bare = drive(said(tmp_path / "bare", ACT, wording={**WORDS, "play": "Fx play"}), "ea/c2_ea.html", [], sound=True)
    assert all(b[0] != "lkb-play" for b in bare["open"][0]["buttons"]) and bare["open"][0]["words"][0][2:] == [None, None]
