"""Tests for practice in a chapter, on an abstract fixture store (tier fx-open).

The orthography, block kinds, lects, headings, wording and every form are made up. The
store, its corpus and its cells are test_guide_pages's.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import guide_practice, guide_words, site  # noqa: E402
from lectkit.hgrep import Orthography  # noqa: E402
from lectkit.matching import form_key  # noqa: E402
from test_guide_pages import CONF, block, cells_store, out, render  # noqa: E402
from test_page_paradigm_pages import cited, own_rules  # noqa: E402

A = "&lt;A&gt;"            # the fixture's label of lect fx-a, as a page prints it

pytestmark = pytest.mark.usefixtures("kit_schemas")

PRACTICE = {
    "heading": "## Fx practice", "answer": "Fx answer", "folder": "fx-items",
    "group": r"^\*\*(?:([A-Z])\.|Fx part)", "number": r"^(\d+)\.\s", "shown": r"`([^`]+)`",
    "open": {"field": "fx_task", "value": "fx-open"}, "options": 3, "extra_tiles": 1,
    "storage_key": "fx.kept",
    "wording": {"choose": "Fx choose", "failed": "Fx not loaded", "sources": {"recorded": "Fx said"}},
}


def conf(practice: object = PRACTICE, **top: object) -> str:
    c = yaml.safe_load(CONF)
    if practice is not None:
        c["families"][2]["practice"] = practice
    c.update(top)
    return yaml.safe_dump(c, allow_unicode=True)


def fold(*inside: str, summary: str = "Fx answer") -> str:
    return (f'<details markdown="1"><summary>{summary}</summary>\n\n' + "\n".join(inside)
            + "\n\n</details>\n")


def made(text: str, gloss: str = "", **more: object) -> str:
    return block("fx-made", text=text, gloss=gloss, frame="none", frame_reason="fx-reason", **more)


def chapter(*parts: str, heading: str = "## Fx practice") -> str:
    return "\n".join(["# Fx chapter", "", "Fx prose.", "", heading, "", *parts])


def store_of(tmp_path: Path, files: dict, config: str | None = None) -> Path:
    return cells_store(tmp_path, files, conf() if config is None else config, stages=("cells", "join"))


def items(store: Path, stem: str = "c1_ea") -> dict:
    return {i["id"]: i for i in json.loads(out(store, f"fx-items/{stem}.json"))["items"]}


THREE = chapter(
    "**A. Fx group one**", "",
    "1. Fx what is `kepo tosem`?", fold(made("Kepo tosem.", "Gloss one.")),
    "2. Fx say it.", fold(made("meko kepo", "Gloss two.")),
    "**B. Fx group two**", "",
    "1. Fx one word.", fold(made("motek", "Gloss three.")),
    "## Fx other", "", fold(made("kepo", "Gloss four.")))


def test_no_practice_configured(tmp_path):
    """@AC-chapter_practice-1. With no practice section nothing is written and the page is as it was."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE}, conf(None))
    rep = render(store)
    page = out(store, "ea/c1_ea.html")
    assert "lkq" not in page and "chapter_practice" not in page
    assert not [f for f in rep.more["fx-course"] if f.startswith(("fx-items", "assets"))]


def test_section_and_fold_are_the_stores(tmp_path):
    """@AC-chapter_practice-2 @AC-chapter_practice-18. Only the configured section's folds are items, marked on the page by group and number."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE, "guides/course/toc_ea.md": THREE,
                                "guides/course/fx-loose.md": THREE})
    rep = render(store)
    assert list(items(store)) == ["A1", "A2", "B1"]
    assert [f for f in rep.more["fx-course"] if f.startswith("fx-items")] == [
        "fx-items/c1_ea.json", "fx-items/orthography.json"]       # no contents guide, no loose guide
    page = out(store, "ea/c1_ea.html")
    assert [page.count(f'<details data-lkq="{i}">') for i in ("A1", "A2", "B1")] == [1, 1, 1]
    assert page.count("data-lkq=") == 3 and page.count("<summary>Fx answer</summary>") == 4
    assert rep.counts["fx-course"]["practice: chapters with items"] == 1


def test_item_ids_by_place_and_made_distinct(tmp_path):
    """@AC-chapter_practice-18. A question with no number is named by its place, a nameless group by its place, and a repeated id is made distinct and counted."""
    text = chapter(
        "Fx bare question.", fold(made("kepo")),
        "**Fx part**", "", "1. Fx.", fold(made("meko")),
        "**A. Fx**", "", "1. Fx.", fold(made("motek")), "1. Fx again.", fold(made("tosem")))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text})
    rep = render(store)
    assert list(items(store)) == ["q1", "g1-1", "A1", "A1-4"]
    assert rep.counts["fx-course"]["practice: item ids repeated and made distinct"] == 1


def test_choose_build_and_form(tmp_path):
    """@AC-chapter_practice-3 @AC-chapter_practice-4 @AC-chapter_practice-5. A quoted line asks its meaning; a longer line is built; one word is given."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE})
    render(store)
    got = items(store)
    assert got["A1"]["type"] == "choose" and got["A1"]["options"] == ["Gloss one.", "Gloss three.", "Gloss two."]
    assert got["A1"]["right"] == 0
    assert got["A2"]["type"] == "build" and got["A2"]["tiles"] == ["kepo", "meko", "motek"]
    assert got["B1"]["type"] == "form" and got["B1"]["answers"] == [{"text": "motek", "keys": ["motek"]}]
    assert "options" not in got["A2"] and "tiles" not in got["B1"]


def test_choose_needs_another_gloss(tmp_path):
    """@AC-chapter_practice-3. With no other gloss in the chapter there is nothing to choose between, and the line is built."""
    text = chapter("1. Fx `kepo tosem`", fold(made("kepo tosem", "Gloss one.")))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text})
    render(store)
    assert items(store)["1"]["type"] == "build"


CITED = dict(reel="T1", at="12s", text="kepo tosem", gloss="Gloss cited.")


def test_recorded_answer_carries_the_citation_line(tmp_path):
    """@AC-chapter_practice-6. A citing block that resolves is recorded, with the page's citation line and the name behind the reveal."""
    text = chapter("1. Fx.", fold(block("fx-quote", **CITED)), "2. Fx.", fold(block("fx-list", dict(CITED))))
    hide = {"hide": True, "default": "Fx hidden", "switch": "Fx names", "reveal": "Fx show"}
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text}, conf(speakers=hide))
    rep = render(store)
    got = items(store)
    assert got["1"]["source"] == "recorded" and "words" not in got["1"]
    assert " ~ Reel T1 at 12 <" in got["1"]["block"] and got["2"]["source"] == "recorded"
    assert '<span class="sn-hidden">Fx hidden</span><span class="sn-shown">Speaker One</span>' in got["1"]["block"]
    assert rep.counts["fx-course"]["practice items from: recorded"] == 2
    plain = store_of(tmp_path / "plain", {"guides/course/c1_ea.md": text})
    render(plain)
    assert items(plain)["1"]["block"] == cited("kepo tosem", "Gloss cited.", "Speaker One ~ Reel T1 at 12", lect=A)


def test_constructed_or_built_by_its_words(tmp_path):
    """@AC-chapter_practice-7. All words recorded in the lect is constructed; a word only a cell builds is built; each word carries its placing."""
    text = chapter("1. Fx.", fold(made("meko kepo")), "2. Fx.", fold(made("meko kepot")))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text})
    render(store)
    got = items(store)
    assert (got["1"]["source"], got["1"]["words"]) == ("constructed", [["meko", "recorded"], ["kepo", "recorded"]])
    assert (got["2"]["source"], got["2"]["words"]) == ("built", [["meko", "recorded"], ["kepot", "built"]])
    assert "block" not in got["1"]


def test_constructed_line_that_is_recorded(tmp_path):
    """@AC-chapter_practice-8. A constructed line that is the unit its frame cites, or a line a citing block of the chapter cites, is recorded."""
    text = chapter(
        "1. Fx.", fold(block("fx-made", text="Kepo tosem.", frame=dict(reel="T1", at="12s", speaker="fx-said"))),
        "2. Fx.", fold(made("meko")),
        "3. Fx.", fold(block("fx-made", text="motek", frame=dict(reel="T1", at="12s"))),
        "## Fx record", "", block("fx-quote", reel="T1", at="20.1", text="meko", gloss="Gloss."))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text, "guides/course/c1_eb.md": text})
    render(store)
    got = items(store)
    assert got["1"]["source"] == "recorded" and got["1"]["block"] == cited("kepo tosem", "", "Speaker One ~ Reel T1 at 12", lect=A)
    assert got["2"]["source"] == "recorded" and got["2"]["block"] == cited("meko", "Gloss.", "Speaker One ~ Reel T1 at 20", lect=A)
    assert got["3"]["source"] == "constructed"
    # in the other edition's lect neither unit is of the lect, so neither line is recorded there
    assert "recorded" not in [i["source"] for i in items(store, "c1_eb").values()]


def test_unplaced_answers_are_withheld(tmp_path):
    """@AC-chapter_practice-9 @AC-chapter_practice-20. A word nothing places, or one placed only in another lect, makes no item and is counted by reason."""
    text = chapter("1. Fx.", fold(made("meko ssss")), "2. Fx.", fold(made("mokes")), "3. Fx.", fold(made("meko")))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text})
    rep = render(store)
    assert list(items(store)) == ["3"]
    page = out(store, "ea/c1_ea.html")
    assert page.count("data-lkq=") == 1 and page.count("<summary>Fx answer</summary>") == 3
    counts = rep.counts["fx-course"]
    assert counts["practice answers withheld: a word nothing places"] == 1
    assert counts["practice answers withheld: a word recorded or built only outside its lect"] == 1
    assert (counts["practice items: form"], counts["practice items from: constructed"]) == (1, 1)


def test_unheld_source_is_withheld(tmp_path):
    """@AC-chapter_practice-10. A cited answer whose unit is not held makes no item and is counted."""
    text = chapter("1. Fx.", fold(block("fx-quote", reel="T9", at="1s", text="kepo")), "2. Fx.", fold(made("meko")))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text})
    rep = render(store)
    assert list(items(store)) == ["2"]
    assert rep.counts["fx-course"]["practice answers withheld: its source is not held"] == 1


def test_answers_with_no_checked_line_stay_reveals(tmp_path):
    """@AC-chapter_practice-11 @AC-chapter_practice-22. Prose, several rows, no text and an open task stay reveals; a chapter of only reveals, or with no section, gets no file."""
    reveals = chapter(
        "1. Fx.", fold("Fx prose answer."),
        "2. Fx.", fold(block("fx-list", dict(CITED), dict(CITED))),
        "3. Fx.", fold(made("")), "4. Fx.", fold(made("...")),
        "5. Fx.", fold(made("meko", fx_task="fx-open")),
        "6. Fx.", fold(block("fx-table", slots=["slot-1"], lexemes=["stemA"])),
        "7. Fx never closed.", '<details markdown="1"><summary>Fx answer</summary>', "", "Fx.")
    store = store_of(tmp_path, {"guides/course/c1_ea.md": reveals, "guides/course/c2_ea.md": "# Fx\n",
                                "guides/course/c3_ea.md": chapter(fold(made("meko")), heading="### Fx practice")})
    rep = render(store)
    assert not [f for f in rep.more["fx-course"] if f.startswith("fx-items")]
    assert "lkq" not in out(store, "ea/c1_ea.html") + out(store, "ea/c2_ea.html") + out(store, "ea/c3_ea.html")
    counts = rep.counts["fx-course"]
    assert counts["practice answers left a reveal: no checked line"] == 6
    assert counts["practice answers left a reveal: an open task"] == 1
    assert "practice: chapters with items" not in counts


def test_keys_are_the_builds_keys(tmp_path):
    """@AC-chapter_practice-12 @AC-chapter_practice-14. Each word's key is the matching key under the model's orthography; an unkeyed word is its folded spelling, marked; a second block in the fold is also right."""
    text = chapter("1. Fx.", fold(made("Ke-po, Zed!", licence={"Zed": "fx-name"}), made("meko"), made("ke.po Zed", licence={"Zed": "fx"}),
                                  made("mokes")))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text})
    render(store)
    answers = items(store)["1"]["answers"]
    orth = Orthography(list("eoptksm"), ".", ["-", "."])
    assert answers == [{"text": "Ke-po, Zed!", "keys": [form_key(orth, "Ke-po"), "?zed"]},
                       {"text": "meko", "keys": [form_key(orth, "meko")]}]
    assert answers[0]["keys"][0] == "kepo" and items(store)["1"]["words"][1] == ["Zed", "licensed"]


def test_orthography_is_data_and_scripts_hold_none(tmp_path):
    """@AC-chapter_practice-13 @AC-chapter_practice-19. The orthography file is the model's; the item file carries the store's wording; the engine holds neither."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE})
    rep = render(store)
    assert json.loads(out(store, "fx-items/orthography.json")) == {
        "graphemes": list("ekmopst"), "break_marker": ".", "segment_markers": ["-", "."],
        "fold": {"case": True, "marks": True}, "unkeyed": "?"}
    assert json.loads(out(store, "fx-items/c1_ea.json"))["w"] == PRACTICE["wording"]
    assert {"assets/chapter_practice.js", "assets/chapter_practice.css"} <= set(rep.more["fx-course"])
    script = out(store, "assets/chapter_practice.js")
    assert script == (guide_practice.ASSETS / "chapter_practice.js").read_text(encoding="utf-8")
    assert "Fx choose" not in script and '"graphemes"' not in script


def test_sister_editions_line_is_right_for_its_lect(tmp_path):
    """@AC-chapter_practice-15. The same question's line in a sister edition is carried under its lect's name, unless the question quotes it or asks its meaning."""
    ea = chapter("1. Fx.", fold(made("meko kepo", "Gloss one.")), "2. Fx not `kepos`.", fold(made("kepo", "Gloss two.")),
                 "3. Fx `motek`", fold(made("motek", "Gloss three.")), "4. Fx.", fold(made("meko", "Gloss four.")))
    eb = chapter("1. Fx.", fold(made("kepo meko", "Gloss one.")), "2. Fx.", fold(made("kepos", "Gloss two.")),
                 "3. Fx.", fold(made("kepos", "Gloss three.")), "4. Fx.", fold(made("meko", "Gloss four.")),
                 "5. Fx.", fold(made("kepom", "Gloss other.")))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": ea, "guides/course/c1_eb.md": eb})
    render(store)
    a, b = items(store), items(store, "c1_eb")
    assert a["1"]["also"] == [{"text": "kepo meko", "keys": ["kepo", "meko"], "lect": "Lect B"}]
    assert b["1"]["also"] == [{"text": "meko kepo", "keys": ["meko", "kepo"], "lect": "Lect A"}]
    assert "also" not in a["2"] and "also" not in a["3"] and "also" not in a["4"] and "also" not in b["5"]
    assert b["2"]["also"][0]["text"] == "kepo"


def test_page_loads_its_items(tmp_path):
    """@AC-chapter_practice-16. One mount under the heading names the item file, the orthography and the script; no answer is in it."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE})
    render(store)
    page = out(store, "ea/c1_ea.html")
    mount = page.split('<h2 id="fx-practice">Fx practice</h2>')[1].split("<p>")[0]
    assert mount == (
        '\n<div class="lkq" hidden data-items="../fx-items/c1_ea.json" '
        'data-orthography="../fx-items/orthography.json" data-key="fx.kept" data-failed="Fx not loaded"></div>'
        '\n<script src="../assets/chapter_practice.js" defer></script>\n')
    assert page.count('class="lkq"') == 1 and "<script>" not in page


def test_folds_that_do_not_line_up_publish_nothing(tmp_path):
    """@AC-chapter_practice-17. A section whose page holds another number of folds than its source gets no file and is counted."""
    text = chapter("1. Fx.", fold(made("meko")), "Fx code:", "",
                   '    <details markdown="1"><summary>Fx answer</summary>', "    </details>")
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text,
                                "guides/course/c2_ea.md": chapter("1. Fx.", fold(made("meko")), heading="## *Fx* practice")})
    rep = render(store)
    assert "fx-items/c1_ea.json" not in rep.more["fx-course"] and "lkq" not in out(store, "ea/c1_ea.html")
    assert rep.counts["fx-course"]["practice: chapters whose answers don't line up with the page, left out"] == 1
    assert "fx-items/c2_ea.json" not in rep.more["fx-course"]


@pytest.mark.parametrize("practice, says", [
    ("fx-text", "expected a mapping"),
    ({"answer": "a", "folder": "f"}, "needs 'heading'"),
    ({"heading": "h", "folder": "f"}, "needs 'answer'"),
    ({"heading": "h", "answer": " ", "folder": "f"}, "needs 'answer'"),
    ({"heading": "h", "answer": "a"}, "needs 'folder'"),
    ({"heading": "h", "answer": "a", "folder": "f", "number": "("}, "number must be a pattern with a group"),
    ({"heading": "h", "answer": "a", "folder": "f", "shown": "x"}, "shown must be a pattern with a group"),
])
def test_bad_practice_section_stops_the_render(tmp_path, practice, says):
    """@AC-chapter_practice-21. A practice section the module can't read stops the render, naming the family."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE})
    (store / "render/guides.yaml").write_text(conf(practice), encoding="utf-8")
    with pytest.raises(site.RenderError, match=f"family fx-course: practice: {says}"):
        render(store)


def test_practice_is_for_chapters_only(tmp_path):
    """@AC-chapter_practice-21. A practice section in a family that isn't chapters stops the render."""
    c = yaml.safe_load(conf(None))
    c["families"][1]["practice"] = PRACTICE
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE}, yaml.safe_dump(c))
    with pytest.raises(site.RenderError, match="family fx-prose: practice: only a chapters family"):
        render(store)


def test_withdrawn_practice_leaves_no_file(tmp_path):
    """@AC-chapter_practice-23. After a chapter's practice section is removed, its item file is gone."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE, "guides/course/c2_ea.md": THREE})
    render(store)
    (store / "guides/course/c1_ea.md").write_text("# Fx chapter\n", encoding="utf-8")
    rep = render(store)
    assert rep.removed == ["fx-items/c1_ea.json"]
    assert not (store / "renderings/fx-items/c1_ea.json").exists() and items(store, "c2_ea")


def test_tiles_keep_case_where_the_orthography_does(tmp_path):
    """@AC-chapter_practice-24. Tiles are lower case where the orthography folds case, and as written where it doesn't."""
    text = chapter("1. Fx.", fold(made("Kepo meko", licence={"Kepo": "fx"})))
    store = store_of(tmp_path, {"guides/course/c1_ea.md": text})
    render(store)
    assert items(store)["1"]["tiles"] == ["kepo", "meko"]
    cased = "graphemes:\n" + "".join(f"  - {{grapheme: {g}}}\n" for g in "eoptksmK") \
        + 'break_marker: "."\nsegment_markers: ["-"]\nfold: {case: false, marks: false}\n'
    keeps = store_of(tmp_path / "cased", {"guides/course/c1_ea.md": text, "paradigm/orthography.yaml": cased})
    render(keeps)
    assert items(keeps)["1"]["tiles"] == ["Kepo", "meko"]
    assert json.loads(out(keeps, "fx-items/orthography.json"))["fold"] == {"case": False, "marks": False}


def test_counts_say_what_became_of_the_answers(tmp_path):
    """@AC-chapter_practice-20. The family's counts give chapters, items by type and source, and reveals."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": THREE, "guides/course/c2_ea.md": chapter(
        "1. Fx.", fold("Fx prose."), "2. Fx.", fold(made("meko kepot")))})
    counts = render(store).counts["fx-course"]
    assert {k: v for k, v in counts.items() if k.startswith("practice")} == {
        "practice: chapters with items": 2, "practice items: choose": 1, "practice items: build": 2,
        "practice items: form": 1, "practice items from: constructed": 3, "practice items from: built": 1,
        "practice answers left a reveal: no checked line": 1}


def test_words_helper_agrees_with_the_keys(tmp_path):
    """@AC-chapter_practice-12. A line's keys are one for each of its words."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": chapter("1. Fx.", fold(made("Meko, kepo!")))})
    render(store)
    answer = items(store)["1"]["answers"][0]
    assert len(answer["keys"]) == len(guide_words.words(answer["text"])) == 2


# ── earlier chapters' missed items, and the chapter's recorded lines as a set ──

MORE_WORDS = {"earlier_heading": "Fx earlier", "earlier_note": "Fx missed before", "earlier_from": "Fx from {title}.",
              "record_heading": "Fx record", "record_note": "Fx said by speakers", "record_lect": "(Fx in {lect})",
              "build": "Fx build", "form": "Fx form", "check": "Fx check", "show": "Fx show", "right": "Fx right",
              "wrong": "Fx wrong", "progress": "{right}/{total}"}
TOC = "# Fx list\n\n- [One](c1_ea.html)\n- [Two](c2_ea.html)\n- [Three](c3_ea.html)\n"
TWO = chapter("1. Fx what is `kepo tosem`?", fold(made("kepo tosem", "Gloss one.")),
              "2. Fx one word.", fold(made("motek", "Gloss three."))).replace("# Fx chapter", "# Fx *second* chapter")


def test_a_file_names_the_chapters_before_it(tmp_path):
    """@AC-chapter_practice-25. The earlier chapters with items, by file, title and link; items carry their gloss."""
    files = {"guides/course/toc_ea.md": TOC, "guides/course/c1_ea.md": THREE, "guides/course/c2_ea.md": TWO,
             "guides/course/c3_ea.md": "# Fx three\n\n## Fx practice\n\nFx nothing to answer.\n",
             "guides/course/c4_ea.md": TWO}
    store = store_of(tmp_path, files, conf({**PRACTICE, "earlier": {"maximum": 2}}))
    render(store)
    doc = lambda stem: json.loads(out(store, f"fx-items/{stem}.json"))      # noqa: E731
    assert doc("c2_ea")["earlier"] == {"max": 2, "chapters": [["c1_ea", "Fx chapter", "c1_ea.html"]]}
    assert "earlier" not in doc("c1_ea") and "earlier" not in doc("c4_ea")   # c4 is not in the contents
    assert [i.get("gloss") for i in doc("c2_ea")["items"]] == ["Gloss one.", "Gloss three."]
    plain = store_of(tmp_path / "plain", files, conf({**PRACTICE, "earlier": {}}))
    render(plain)
    assert json.loads(out(plain, "fx-items/c2_ea.json"))["earlier"]["max"] == 3
    off = store_of(tmp_path / "off", files)
    render(off)
    doc = json.loads(out(off, "fx-items/c2_ea.json"))
    assert "earlier" not in doc and all("gloss" not in i for i in doc["items"])


RECORD = {"kinds": ["fx-quote"], "maximum": 2}
SAID = (block("fx-quote", reel="T1", at="12s", text="kepo tosem", gloss="Gloss cited.")
        + block("fx-quote", ref="[008]", text="meko tosem", gloss="Gloss other.")
        + block("fx-quote", reel="T1", at="20.6s", text="motek", gloss="Gloss asked.")
        + block("fx-quote", reel="T1", at="20.1s", text="meko")
        + block("fx-quote", reel="T9", at="1s", text="kepo", gloss="Gloss gone.")
        + block("fx-key", reel="T1", at="20.1s", text="meko", gloss="Not a kind of the rule."))
LINES = chapter("1. Fx one word.", fold(made("motek", "Gloss three."))) + "\n## Fx after\n\n" + made("kepo tosem meko") + SAID


def test_recorded_lines_are_a_set_of_their_own(tmp_path):
    """@AC-chapter_practice-26. The chapter's citing blocks as items: recorded, cited, in their lect, meaning and build turn about."""
    store = store_of(tmp_path, {"guides/course/c1_ea.md": LINES}, conf({**PRACTICE, "record": RECORD}))
    rep = render(store)
    doc = json.loads(out(store, "fx-items/c1_ea.json"))
    one, two = doc["record"]
    assert (one["id"], one["type"], one["source"], one["gloss"]) == ("R1", "choose", "recorded", "Gloss cited.")
    assert one["answers"] == [{"text": "kepo tosem", "keys": ["kepo", "tosem"]}] and "Reel T1 at 12 <" in one["block"]
    assert one["options"] == ["Gloss cited.", "Gloss other."] and one["right"] == 0 and one["lect"] == "Lect A"
    assert (two["id"], two["type"], two["tiles"]) == ("R2", "build", ["meko", "tosem"])
    counts = rep.counts["fx-course"]
    assert counts["practice: recorded lines asked as a set"] == 2
    assert counts["practice: recorded lines not taken: not held or no gloss"] == 2
    page = out(store, "ea/c1_ea.html")
    assert page.count('class="lkq"') == 1
    # a word no constructed line of the chapter uses; unless the rule says any word will do
    bare = LINES.replace(made("kepo tosem meko"), made("kepo tosem"))
    store = store_of(tmp_path / "bare", {"guides/course/c1_ea.md": bare}, conf({**PRACTICE, "record": RECORD}))
    rep = render(store)
    assert [r["type"] for r in json.loads(out(store, "fx-items/c1_ea.json"))["record"]] == ["build"]
    assert rep.counts["fx-course"]["practice: recorded lines not taken: a word the chapter doesn't use"] == 1
    store = store_of(tmp_path / "any", {"guides/course/c1_ea.md": bare},
                     conf({**PRACTICE, "record": {**RECORD, "known": False, "maximum": 1}}))
    render(store)
    assert [r["type"] for r in json.loads(out(store, "fx-items/c1_ea.json"))["record"]] == ["build"]


def test_a_record_set_takes_the_chapters_own_lect_first(tmp_path):
    """@AC-chapter_practice-26. A sister edition's recorded lines follow the chapter's own; a one-word line is a form; a chapter with only a record set still gets its file."""
    own = "# Fx chapter\n\n## Fx practice\n\nFx nothing asked.\n\n" + made("kepo tosem meko") \
        + block("fx-quote", reel="T1", at="20.1s", text="meko", gloss="Gloss own.")
    sister = chapter("1. Fx.", fold(made("motek", "Gloss three."))) \
        + block("fx-quote", ref="[008]", text="meko tosem", gloss="Gloss other.")
    files = {"guides/course/c1_ea.md": sister.replace("## Fx practice", "## Fx practice\n\n" + made("meko tosem")),
             "guides/course/c1_eb.md": own, "guides/course/c2_ea.md": "# Fx two\n\n" + SAID}
    store = store_of(tmp_path, files, conf({**PRACTICE, "record": {"kinds": ["fx-quote"]}}))
    render(store)
    b = json.loads(out(store, "fx-items/c1_eb.json"))
    assert b["items"] == [] and [(r["answers"][0]["text"], r["type"]) for r in b["record"]] == [("meko", "choose"), ("meko tosem", "build")]
    a = json.loads(out(store, "fx-items/c1_ea.json"))
    # the sister's page cites a unit of this edition's lect, which comes before a unit of no lect
    assert [(r["answers"][0]["text"], r["type"]) for r in a["record"]] == [("meko", "choose"), ("meko tosem", "build")]
    assert a["record"][1]["lect"] == ""
    assert not (store / "renderings/fx-items/c2_ea.json").exists()          # no practice heading to stand under
    alone = store_of(tmp_path / "alone", {"guides/course/c1_eb.md": own}, conf({**PRACTICE, "record": {"kinds": ["fx-quote"]}}))
    render(alone)
    assert [r["type"] for r in json.loads(out(alone, "fx-items/c1_eb.json"))["record"]] == ["form"]   # one word, no other gloss
    for key in ("record", "earlier"):
        with pytest.raises(site.RenderError, match=f"practice: {key} must be a mapping"):
            render(store_of(tmp_path / key, files, conf({**PRACTICE, key: "yes"})))


def _playwright() -> bool:
    import shutil
    import subprocess
    return shutil.which("node") is not None and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_reader_meets_the_record_set_and_earlier_items(tmp_path):
    """@AC-chapter_practice-27. In a browser: the record set, a missed earlier item brought back and kept as right, and a browser that refuses storage."""
    import subprocess
    rule = {**PRACTICE, "earlier": {"maximum": 2}, "record": RECORD, "wording": {**PRACTICE["wording"], **MORE_WORDS}}
    files = {"guides/course/toc_ea.md": TOC, "guides/course/c1_ea.md": THREE,
             "guides/course/c2_ea.md": LINES.replace("# Fx chapter", "# Fx second")}
    store = store_of(tmp_path, files, conf(rule))
    render(store)
    done = subprocess.run(["node", str(ROOT / "tests/js/chapter_practice_browser.js"), str(store / "renderings"),
                           "ea/c2_ea.html", "fx.kept"], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got["errors"] == [] and got["ready"] == "1"
    assert got["record"] == {"heading": "Fx record", "note": "Fx said by speakers",
                             "about": ["kepo tosem (Fx in Lect A)", "Gloss other."],
                             "asks": ["Fx choose", "Fx build"]}
    assert got["earlier"] == {"heading": "Fx earlier", "note": "Fx missed before", "from": "Fx from Fx chapter.",
                              "href": "c1_ea.html", "about": ["Gloss two."], "count": "1"}
    assert got["order"] == ["lkq", "H2"]            # the record set at the head of the section, earlier items at its end
    assert got["afterRight"] == {"said": "Fx right", "kept": "r", "own": "r"} and got["progress"] == "1/3"
    assert got["nextVisit"] == 0
    assert got["refused"] == {"ready": "1", "earlier": 0, "record": 2, "said": "Fx right"}


# --- a record item's fold, what a room uses, and the placement check ------------------------

ROOM_WORDS = {
    **PRACTICE["wording"], **MORE_WORDS, "how": "Fx how", "groups_heading": "Fx groups", "groups_note": "Fx nothing kept",
    "project": "Fx project", "game_pairs": "Fx pairs", "game_tiles": "Fx tiles", "game_bingo": "Fx bingo",
    "group_close": "Fx close", "group_back": "Fx back", "group_next": "Fx next", "group_show": "Fx show answer",
    "group_step": "{n}/{total}", "game_again": "Fx again", "bingo_next": "Fx call", "bingo_print": "Fx print",
    "place_summary": "Fx coming back", "place_intro": "Fx intro", "place_step": "Fx step {n}/{total}",
    "place_unsure": "Fx unsure", "place_next": "Fx onward", "place_start": "Fx start at {title}.",
    "place_all": "Fx carry on from {title}.", "place_done": "Fx all known", "place_again": "Fx again",
    "answer_label": "Fx answer:"}
ROOM = {"project": True, "games": ["pairs", "tiles", "bingo"], "pairs": 2, "cards": 2, "grid": 2}
FOUR = chapter("1. Fx what is `kepo tosem`?", fold(made("kepo tosem", "Gloss one.")),
               "2. Fx say it.", fold(made("meko kepo", "Gloss two.")),
               "3. Fx one word.", fold(made("motek", "Gloss three.")),
               "4. Fx say this.", fold(made("meko tosem", "Gloss five.")))
COURSE = {"guides/course/toc_ea.md": TOC, "guides/course/c1_ea.md": FOUR,
          "guides/course/c2_ea.md": LINES.replace("# Fx chapter", "# Fx second"),
          "guides/course/c3_ea.md": "# Fx three\n\n## Fx practice\n\nFx nothing to answer.\n"}


def room(tmp_path, files: dict | None = None, **rule) -> Path:
    store = store_of(tmp_path, COURSE if files is None else files,
                     conf({**PRACTICE, "record": RECORD, "wording": ROOM_WORDS, **rule}))
    render(store)
    return store


def acted(store: Path, page: str, ready: str, steps: list) -> list[dict]:
    import subprocess
    done = subprocess.run(["node", str(ROOT / "tests/js/chapter_groups_browser.js"), str(store / "renderings"), page,
                           ready, json.dumps(steps)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got["errors"] == []
    return got["snaps"]


def click(sel: str, nth: int = 0) -> dict:
    return {"click": sel, "nth": nth}


def test_a_store_says_what_a_room_may_use(tmp_path):
    """@AC-chapter_practice-29. The mapping as written, glosses on items, the groups script before the engine; neither without; a setting that is no mapping stops the render."""
    store = room(tmp_path, groups=ROOM)
    doc = json.loads(out(store, "fx-items/c1_ea.json"))
    assert doc["groups"] == ROOM and [i["gloss"] for i in doc["items"]][:2] == ["Gloss one.", "Gloss two."]
    page = out(store, "ea/c1_ea.html")
    assert page.index("assets/chapter_groups.js") < page.index("assets/chapter_practice.js")
    assert out(store, "assets/chapter_groups.js") == (guide_practice.ASSETS / "chapter_groups.js").read_text(encoding="utf-8")
    plain = room(tmp_path / "plain")
    assert "groups" not in json.loads(out(plain, "fx-items/c1_ea.json"))
    assert "chapter_groups" not in out(plain, "ea/c1_ea.html") and not (plain / "renderings/assets/chapter_groups.js").exists()
    for key in ("groups", "placement"):
        with pytest.raises(site.RenderError, match=f"practice: {key} must be a mapping"):
            room(tmp_path / key, **{key: "yes"})


def test_a_contents_page_carries_a_placement_check(tmp_path):
    """@AC-chapter_practice-32. A step for each stretch with its item, start and stop; what comes after; a stretch with nothing to ask joins the next; the fold on the contents page; none where nothing can be asked; a bad pattern."""
    store = room(tmp_path, placement={"stops": "^c[12]"})
    doc = json.loads(out(store, "fx-items/placement_ea.json"))
    assert (doc["edition"], doc["lect"], doc["w"]["place_summary"]) == ("ea", "fx-a", "Fx coming back")
    assert [(s["item"]["id"], s["item"]["source"], s["start"], s["stop"]) for s in doc["steps"]] == [
        ("1", "constructed", ["c1_ea", "Fx chapter", "ea/c1_ea.html"], ["c1_ea", "Fx chapter", "ea/c1_ea.html"]),
        ("R1", "recorded", ["c2_ea", "Fx second", "ea/c2_ea.html"], ["c2_ea", "Fx second", "ea/c2_ea.html"])]
    assert doc["after"] == ["c3_ea", "Fx three", "ea/c3_ea.html"]
    page = out(store, "toc_ea.html")
    assert ('<details class="lkq-place"><summary>Fx coming back</summary>\n<div class="lkq-placement" hidden '
            'data-steps="./fx-items/placement_ea.json" data-orthography="./fx-items/orthography.json" '
            'data-failed="Fx not loaded"></div>\n</details>') in page
    assert page.count("assets/chapter_practice.js") == 1 and "chapter_groups" not in page
    assert "lkq-place" not in out(store, "ea/c1_ea.html")
    # the last chapter ends a stretch and has nothing to ask: its chapters stay unplaced, and nothing comes after
    store = room(tmp_path / "joined", placement={"stops": "^c[23]", "name": "fx-where"})
    doc = json.loads(out(store, "fx-items/fx-where_ea.json"))
    assert [(s["start"][0], s["stop"][0]) for s in doc["steps"]] == [("c1_ea", "c2_ea")] and doc["after"][0] == "c3_ea"
    store = room(tmp_path / "third", placement={"stops": "^c3"})
    assert not (store / "renderings/fx-items/placement_ea.json").exists() and "lkq-place" not in out(store, "toc_ea.html")
    store = store_of(tmp_path / "count", COURSE, conf({**PRACTICE, "placement": {"stops": "^c3"}}))
    assert render(store).counts["fx-course"]["practice: editions with no placement check: no stretch has an item"] == 1
    last = room(tmp_path / "last", {k: v for k, v in COURSE.items() if "c3" not in k}, placement={"stops": "^c2"})
    assert json.loads(out(last, "fx-items/placement_ea.json"))["after"] is None
    for bad in ({"stops": "("}, {}):
        with pytest.raises(site.RenderError, match="practice: placement: stops must be a pattern"):
            room(tmp_path / f"bad{len(bad)}", placement=bad)


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_recorded_line_says_how_we_know_it(tmp_path):
    """@AC-chapter_practice-28. In a browser: the fold under an answered record item, with the line, its meaning and its citation; the citation beside the item where there is no wording for the fold."""
    steps = [click(".lkq-record .lkq-option")]
    snaps = acted(room(tmp_path), "ea/c2_ea.html", ".lkq[data-ready]", steps)
    assert snaps[0]["how"] == [] and snaps[1]["how"] == [["Fx how", "kepo tosem", "Gloss cited.", "Speaker One ~ Reel T1 at 12 <A>"]]
    assert snaps[1]["sourcesOnPage"] == ["Fx said"] and [c[1] for c in snaps[1]["cited"]] == ["lkq-how"]
    words = {k: v for k, v in ROOM_WORDS.items() if k != "how"}
    snaps = acted(room(tmp_path / "bare", wording=words), "ea/c2_ea.html", ".lkq[data-ready]", steps)
    assert snaps[1]["how"] == [] and snaps[1]["sourcesOnPage"] == ["Fx said"]
    assert [c[1:3] for c in snaps[1]["cited"]] == [["lkq-item lkq-choose lkq-done", "lkq-source lkq-recorded"]]


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_leader_shows_the_practice_one_item_at_a_time(tmp_path):
    """@AC-chapter_practice-30. In a browser: the screen, recorded first, a pick held and taken back, no check, the answer only when asked, Escape and the close control, nothing stored."""
    snaps = acted(room(tmp_path, groups=ROOM), "ea/c2_ea.html", ".lkq[data-ready]", [
        click(".lkq-record .lkq-option"), click(".lkq-project"), click(".lkq-screen .lkq-option", 1),
        click(".lkq-screen .lkq-option", 1), click(".lkq-screen .lkq-option"), click(".lkq-screen .lkq-reveal"),
        click(".lkq-screen .lkq-next"), {"key": "Escape"}, click(".lkq-project"), click(".lkq-screen .lkq-close")])
    assert snaps[0]["groups"] == ["Fx project", "Fx tiles", "Fx pairs"] and snaps[0]["groupsText"] == ["Fx groups", "Fx nothing kept"]
    first = snaps[2]["screen"]
    assert (first["label"], first["where"], first["about"], first["asks"]) == (
        "Fx project", "Fx project 1/3", ["kepo tosem (Fx in Lect A)"], ["Fx choose"])
    assert first["nav"] == [["Fx back", True], ["Fx show answer", False], ["Fx next", False]] and first["checks"] == 0
    assert [s["screen"]["held"] for s in snaps[3:6]] == [["Gloss other."], [], ["Gloss cited."]]
    assert all(s["screen"]["results"] == [None] and s["screen"]["said"] == [""] for s in snaps[2:6])     # nothing is judged
    shown = snaps[6]["screen"]
    assert (shown["results"], shown["said"], shown["sources"]) == (["shown"], ["Fx answer: Gloss cited."], ["Fx said"])
    assert snaps[7]["screen"]["where"] == "Fx project 2/3" and snaps[7]["screen"]["asks"] == ["Fx build"]
    assert snaps[7]["screen"]["checks"] == 0 and snaps[7]["screen"]["nav"][0] == ["Fx back", False]
    assert snaps[8]["screen"] is None and snaps[9]["screen"] and snaps[10]["screen"] is None
    # the page's own answer was kept before the screen opened; the screen added nothing
    assert {s["storage"] for s in snaps[1:]} == {1} and {s["progress"][0] for s in snaps[1:]} == {"1/3"}


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_leader_runs_the_games(tmp_path):
    """@AC-chapter_practice-31. In a browser: pairs that stay up or turn back, the tile items held, the bingo caller and printed cards; a game with too few lines not offered; nothing stored."""
    store = room(tmp_path, groups=ROOM)
    snaps = acted(store, "ea/c1_ea.html", ".lkq[data-ready]", [
        click(".lkq-game-pairs"), {"pair": 0}, {"pair": 1}, {"pair": 0}, {"pair": 0}, click(".lkq-screen .lkq-again"),
        click(".lkq-screen .lkq-close"), click(".lkq-game-tiles"), click(".lkq-screen .lkq-close"),
        click(".lkq-game-bingo"), click(".lkq-screen .lkq-reveal"), click(".lkq-screen .lkq-next"),
        click(".lkq-screen .lkq-reveal"), click(".lkq-screen .lkq-next"), click(".lkq-screen .lkq-print"),
        click(".lkq-screen .lkq-close")])
    assert snaps[0]["groups"] == ["Fx project", "Fx tiles", "Fx pairs", "Fx bingo"]
    up = lambda n: sorted((c[0], c[1], c[2]) for c in snaps[n]["screen"]["cards"] if c[1] == "1")     # noqa: E731
    assert len(snaps[1]["screen"]["cards"]) == 4 and up(1) == []
    assert up(2) == [("0", "1", False)] and up(3) == [("0", "1", False), ("1", "1", False)]
    assert up(4) == [("0", "1", False)]                    # the two that didn't belong together turned back
    assert up(5) == [("0", "1", True), ("0", "1", True)] and up(6) == []
    tiles = snaps[8]["screen"]
    assert (tiles["where"], tiles["asks"], tiles["checks"]) == ("Fx tiles 1/2", ["Fx build"], 0)
    bingo = [s["screen"] for s in snaps[10:16]]
    assert bingo[0]["nav"] == [["Fx call", False], ["Fx show answer", False], ["Fx print", False]]
    assert bingo[0]["call"] == [""] and bingo[1]["meaning"] == [["", True]]              # nothing called, nothing to show
    lines = {"kepo tosem": "Gloss one.", "meko kepo": "Gloss two.", "motek": "Gloss three.", "meko tosem": "Gloss five."}
    called = bingo[2]["call"][0]
    assert called in lines and bingo[2]["meaning"] == [[lines[called], True]] and bingo[3]["meaning"] == [[lines[called], False]]
    assert bingo[4]["call"][0] != called and bingo[4]["meaning"][0][1] is True
    assert bingo[5]["tables"] == [4, 4] and snaps[15]["printed"] == 1 and snaps[15]["printing"] is True
    assert snaps[16]["screen"] is None and snaps[16]["printing"] is False
    assert {s["storage"] for s in snaps} == {0}
    few = acted(store, "ea/c2_ea.html", ".lkq[data-ready]", [])
    assert few[0]["groups"] == ["Fx project", "Fx tiles", "Fx pairs"]                    # three lines: no bingo
    none = acted(room(tmp_path / "none", groups={"games": ["fx-other"]}), "ea/c1_ea.html", ".lkq[data-ready]", [])
    assert none[0]["groups"] == [] and none[0]["groupsText"] == []


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_reader_coming_back_finds_where_to_start(tmp_path):
    """@AC-chapter_practice-33. In a browser: right goes on, wrong or unsure names the stretch's first chapter, all right names the chapter after, a sister lect's answer is right, again, nothing stored."""
    store = room(tmp_path, placement={"stops": "^c[12]"})
    path = store / "renderings/fx-items/placement_ea.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["steps"][1]["item"] = {"id": "fx", "type": "form", "source": "constructed", "gloss": "Gloss four.",
                               "answers": [{"text": "kepo", "keys": ["kepo"]}], "also": [{"keys": ["motek"], "lect": "Fx B"}]}
    path.write_text(json.dumps(doc), encoding="utf-8")
    snaps = acted(store, "toc_ea.html", ".lkq-placement[data-ready]", [
        click(".lkq-place summary"), click(".lkq-placement .lkq-option", 1), click(".lkq-again"), click(".lkq-unsure"),
        click(".lkq-again"), click(".lkq-placement .lkq-option"), click(".lkq-next"),
        {"fill": ".lkq-placement input", "value": "motek"}, click(".lkq-placement .lkq-check"), click(".lkq-next")])
    place = [s["place"] for s in snaps]
    assert (place[0]["ready"], place[0]["note"], place[0]["step"], place[0]["buttons"]) == (
        "1", ["Fx intro"], ["Fx step 1/2"], ["Fx unsure"])
    assert (place[2]["result"], place[2]["link"], place[2]["placed"]) == (["Fx start at Fx chapter."], ["ea/c1_ea.html"], "c1_ea")
    assert place[3]["step"] == ["Fx step 1/2"] and place[3]["placed"] is None
    assert place[4]["result"] == ["Fx start at Fx chapter."] and place[4]["buttons"] == ["Fx again"]
    assert place[6]["buttons"] == ["Fx unsure", "Fx onward"] and place[7]["step"] == ["Fx step 2/2"]
    assert place[7]["about"] == ["Gloss four."] and place[9]["buttons"] == ["Fx unsure", "Fx onward"]   # the sister lect's word
    assert (place[10]["result"], place[10]["link"], place[10]["placed"]) == (["Fx carry on from Fx three."], ["ea/c3_ea.html"], "c3_ea")
    assert {s["storage"] for s in snaps} == {0}
    del doc["after"]
    path.write_text(json.dumps(doc), encoding="utf-8")
    done = acted(store, "toc_ea.html", ".lkq-placement[data-ready]", [
        click(".lkq-place summary"), click(".lkq-placement .lkq-option"), click(".lkq-next"),
        {"fill": ".lkq-placement input", "value": "kepo"}, click(".lkq-placement .lkq-check"), click(".lkq-next")])
    assert (done[-1]["place"]["result"], done[-1]["place"]["link"], done[-1]["place"]["placed"]) == (["Fx all known"], [], "")


def test_the_groups_script_holds_no_words():
    """@AC-chapter_practice-34. Outside its comments the script shows no text of its own and names no storage, and both scripts parse."""
    import shutil
    import subprocess
    js = (ROOT / "lectkit/assets/chapter_groups.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    shown = [x for x in re.findall(r'"((?:[^"\\]|\\.)*)"', code) if " " in x.strip() and re.search(r"[A-Za-z]{3}", x)]
    assert [x for x in shown if not x.startswith(("lkq-", "use strict"))] == []
    assert "localStorage" not in code and "sessionStorage" not in code and "indexedDB" not in code and "fetch(" not in code
    if shutil.which("node"):
        for name in ("chapter_groups.js", "chapter_practice.js"):
            assert subprocess.run(["node", "--check", str(ROOT / "lectkit/assets" / name)]).returncode == 0


# --- spaced reviews, the printed practice and sound in the games -----------------------------

SPACED = {"maximum": 2, "schedule": [1, 3]}


def test_a_store_spaces_the_reviews(tmp_path):
    """@AC-chapter_practice-35. The schedule is in every chapter's file; one that is no list of numbers of days stops the render."""
    store = room(tmp_path, earlier=SPACED)
    two = json.loads(out(store, "fx-items/c2_ea.json"))
    assert two["earlier"] == {"max": 2, "chapters": [["c1_ea", "Fx chapter", "c1_ea.html"]]} and two["schedule"] == [1, 3]
    assert json.loads(out(store, "fx-items/c1_ea.json"))["schedule"] == [1, 3]      # a first chapter's misses are kept too
    assert "schedule" not in json.loads(out(room(tmp_path / "plain", earlier={"maximum": 2}), "fx-items/c2_ea.json"))
    for n, bad in enumerate(([], "1", [1, -1], [True], ["fx"])):
        with pytest.raises(site.RenderError, match="earlier: schedule must be a list of numbers of days"):
            room(tmp_path / f"bad{n}", earlier={"schedule": bad})


def reviewed(store: Path, visits: list) -> list[dict]:
    import subprocess
    done = subprocess.run(["node", str(ROOT / "tests/js/chapter_reviews_browser.js"), str(store / "renderings"), "fx.kept",
                           json.dumps(visits)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got["errors"] == []
    return got["visits"]


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_missed_item_comes_back_when_due(tmp_path):
    """@AC-chapter_practice-36. In a browser: a review kept when an item is missed, brought back when due and the longest overdue first, moved on by the first answer there, started again by a wrong one, done after the last; a review with no date is due now; storage refused."""
    store = room(tmp_path, earlier=SPACED)
    day = lambda n: 1893456000000 + int(n * 86400000)          # noqa: E731  the driver's clock
    wrong = [{"fill": "input", "value": "fxwrong"}, {"click": ".lkq-check"}]
    built = [{"tile": "meko"}, {"tile": "kepo"}, {"click": ".lkq-check"}]
    form = [{"fill": ".lkq-item.lkq-form input", "value": "fxwrong"}, {"click": ".lkq-item.lkq-form .lkq-check"}]
    visits = reviewed(store, [
        {"page": "ea/c1_ea.html", "day": 0, "seed": {"fx.kept": {"c1_ea": {"2": "w"}}}, "steps": form},
        {"page": "ea/c2_ea.html", "day": 0, "steps": [dict(s, within=0) for s in built]},
        {"page": "ea/c2_ea.html", "day": 1.5, "steps": [dict(s, within=0) for s in wrong]
            + [{"fill": "input", "value": "motek", "within": 0}, {"click": ".lkq-check", "within": 0}]},
        {"page": "ea/c2_ea.html", "day": 5, "steps": [{"fill": "input", "value": "motek", "within": 0},
                                                       {"click": ".lkq-check", "within": 0}] + [dict(s, within=1) for s in built]},
        {"page": "ea/c2_ea.html", "day": 6},
        {"page": "ea/c1_ea.html", "day": 7, "steps": [{"fill": ".lkq-item.lkq-form input", "value": "motek"},
                                                       {"click": ".lkq-item.lkq-form .lkq-check"}]},
        {"page": "ea/c2_ea.html", "day": 30, "refuse": True}])
    first, second, third, fourth, fifth, sixth, refused = visits
    assert first["kept"] == [{"c1_ea": {"2": "w", "3": "w"}}, {"c1_ea": {"3": [0, day(1)]}}]
    assert second["asked"] == ["Gloss two."]                                     # a missed item with no review is due now
    assert second["kept"][1] == {"c1_ea": {"3": [0, day(1)], "2": [1, day(3)]}} and second["kept"][0]["c1_ea"]["2"] == "w"
    assert third["asked"] == ["Gloss three."]                                    # due; the other is not yet
    assert third["kept"][1]["c1_ea"]["3"] == [0, day(2.5)] and third["kept"][0]["c1_ea"]["3"] == "w"   # the first answer counts
    assert fourth["asked"] == ["Gloss three.", "Gloss two."]                    # the longest overdue first
    assert fourth["kept"] == [{"c1_ea": {"2": "r", "3": "w"}}, {"c1_ea": {"3": [1, day(8)]}}]
    assert fifth["asked"] == []
    assert sixth["kept"][0]["c1_ea"]["3"] == "r" and sixth["kept"][1] == {"c1_ea": {}}   # right on its own page: no review left
    assert (refused["asked"], refused["kept"], refused["ready"]) == ([], "refused", "1")


PRINT_WORDS = {**ROOM_WORDS, "print": "Fx print sheet", "print_go": "Fx to paper", "print_back": "Fx back to page",
               "print_key": "Fx key", "print_key_note": "Fx for who leads"}


def test_the_practice_has_a_print_rule(tmp_path):
    """@AC-chapter_practice-37. The rule travels in the chapter's file and items carry their gloss; a rule that is no mapping stops the render."""
    doc = json.loads(out(room(tmp_path, print={"key": True}), "fx-items/c1_ea.json"))
    assert doc["print"] == {"key": True} and [i["gloss"] for i in doc["items"]] == ["Gloss one.", "Gloss two.", "Gloss three.", "Gloss five."]
    assert json.loads(out(room(tmp_path / "nokey", print={}), "fx-items/c1_ea.json"))["print"] == {"key": False}
    plain = json.loads(out(room(tmp_path / "plain"), "fx-items/c1_ea.json"))
    assert "print" not in plain and all("gloss" not in i for i in plain["items"])
    with pytest.raises(site.RenderError, match="practice: print must be a mapping"):
        room(tmp_path / "bad", print="yes")


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_reader_prints_the_practice(tmp_path):
    """@AC-chapter_practice-37. In a browser: the sheet in place of the page, the record set first, each question in its words with options, tiles or a line, no answer; the key after it; printing and going back; the page printed bare; no view without the rule."""
    store = room(tmp_path, print={"key": True}, wording=PRINT_WORDS)
    snaps = acted(store, "ea/c2_ea.html", ".lkq[data-ready]", [
        click(".lkq-print-open"), click(".lkq-print-go"), {"media": "print"}, {"media": "screen"}, click(".lkq-print-back"),
        {"media": "print"}])
    assert snaps[0]["sheet"] is None and snaps[0]["printView"] is False
    sheet = snaps[1]["sheet"]
    assert sheet["h"] == ["Fx second", "Fx record", "Fx second", "Fx key"] and sheet["shown"] == "block" and sheet["page"] == "none"
    assert sheet["questions"] == ["1.kepo tosem", "2.Gloss other.", "1.Fx one word."]       # a list item keeps its number
    assert sheet["options"] == [["Gloss cited.", "Gloss other."]] and sheet["tiles"] == [["meko", "tosem"]] and sheet["write"] == 1
    assert [" ".join(k.split()) for k in sheet["key"]] == [
        "1. Gloss cited.Fx said kepo tosem Gloss cited. Speaker One ~ Reel T1 at 12 <A>",
        "2. meko tosemFx said meko tosem Gloss other. record 008", "1. motekFx said motek Gloss asked. Speaker One ~ Reel T1 at 20 <A>"]
    assert sheet["parts"] == ["Fx record", "Fx second"]
    assert sheet["bar"] == [["Fx to paper", "flex"], ["Fx back to page", "flex"]]
    assert sheet["notes"] == ["Fx for who leads"]
    assert snaps[2]["printed"] == 1 and snaps[3]["sheet"]["bar"][0][1] == "none"         # the sheet's own buttons stay off paper
    assert snaps[5]["sheet"] is None and snaps[5]["printView"] is False and snaps[5]["itemsShown"] > 0
    assert snaps[6]["itemsShown"] == 0 and snaps[6]["folds"] == 1                         # the page on paper: no controls
    own = {**COURSE, "guides/course/c1_ea.md": FOUR.replace("3. Fx one word.", "B3) Fx one word.")}
    nokey = acted(room(tmp_path / "nokey", own, print={}, wording=PRINT_WORDS), "ea/c1_ea.html", ".lkq[data-ready]",
                  [click(".lkq-print-open")])
    assert nokey[1]["sheet"]["key"] == [] and nokey[1]["sheet"]["h"] == ["Fx chapter"]
    assert nokey[1]["sheet"]["questions"][2] == "B3) Fx one word."            # a question that starts with its label
    bare = acted(room(tmp_path / "bare", wording=PRINT_WORDS), "ea/c1_ea.html", ".lkq[data-ready]", [])
    assert "Fx print sheet" not in json.dumps(bare[0]) and bare[0]["sheet"] is None


SYLLABLES = {"paradigm/syllabifier.yaml": "vowels: [e, o]\nconsonants: [p, t, k, s, m]\ndivision:\n  onset: 1\n",
             ".lectkit/formats.yaml": "files:\n  - {path: paradigm/syllabifier.yaml, format: syllabifier}\n",
             "render/words.yaml": 'language: {default: und-x-fx, lects: {fx-a: und-x-fxa}}\nsyllable_marker: "-"\n'}


def test_items_carry_the_marking_of_their_lines(tmp_path):
    """@AC-chapter_practice-38. With the words marked and groups on, each item carries its line's marking and each tile's; the mount says forms are drawn; not without groups or marking."""
    store = room(tmp_path, {**COURSE, **SYLLABLES}, groups=ROOM)
    doc = json.loads(out(store, "fx-items/c1_ea.json"))
    by = {i["id"]: i for i in doc["items"]}
    assert by["1"]["mark"] == ["und-x-fxa", "ke-po to-sem"] and "tile_marks" not in by["1"]
    assert by["2"]["tiles"] == ["kepo", "meko", "motek"] and by["2"]["tile_marks"] == ["ke-po", "me-ko", "mo-tek"]
    assert json.loads(out(store, "fx-items/c2_ea.json"))["record"][0]["mark"] == ["und-x-fxa", "ke-po to-sem"]
    assert '<div class="lkq" hidden data-lectkit-drawn data-items=' in out(store, "ea/c1_ea.html")
    for plain in (room(tmp_path / "nogroups", {**COURSE, **SYLLABLES}), room(tmp_path / "nowords", groups=ROOM)):
        doc = json.loads(out(plain, "fx-items/c1_ea.json"))
        assert all("mark" not in i and "tile_marks" not in i for i in doc["items"])
        assert "data-lectkit-drawn" not in out(plain, "ea/c1_ea.html")


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_the_games_mark_their_lines_for_the_sound(tmp_path):
    """@AC-chapter_practice-38. In a browser: a projected line and its tiles, the line cards and the bingo call carry the marking; meanings and printed cards don't; none without marking."""
    store = room(tmp_path, {**COURSE, **SYLLABLES}, groups=ROOM)
    snaps = acted(store, "ea/c1_ea.html", ".lkq[data-ready]", [
        click(".lkq-project"), click(".lkq-screen .lkq-next"), click(".lkq-screen .lkq-tray .lkq-tile"),
        click(".lkq-screen .lkq-close"), click(".lkq-game-pairs"), click(".lkq-screen .lkq-close"),
        click(".lkq-game-bingo"), click(".lkq-screen .lkq-next"), click(".lkq-screen .lkq-print")])
    marks = lambda n, cls: [m[1:] for m in snaps[n]["marks"] if m[0].startswith(cls)]      # noqa: E731
    assert marks(1, "lkq-about") == [["kepo tosem", "und-x-fxa", "ke-po to-sem"]]
    assert marks(2, "lkq-tile") == [["kepo", "und-x-fxa", "ke-po"], ["meko", "und-x-fxa", "me-ko"], ["motek", "und-x-fxa", "mo-tek"]]
    assert marks(3, "lkq-tile lkq-placed") == [["kepo", "und-x-fxa", "ke-po"]]
    lines = {"kepo tosem": "ke-po to-sem", "meko kepo": "me-ko ke-po", "motek": "mo-tek", "meko tosem": "me-ko to-sem"}
    cards = marks(5, "lkq-card")
    assert len(cards) == 4 and all(c[1:] == (["und-x-fxa", lines[c[0]]] if c[0] in lines else [None, None]) for c in cards)
    assert {c[0] in lines for c in cards} == {True, False}
    call = marks(8, "lkq-call")[0]
    assert call[2] == lines[call[0]] and marks(8, "lkq-meaning")[0][1:] == [None, None]
    assert {tuple(m[2:]) for m in snaps[9]["marks"] if m[0] == "TD"} == {(None, None)}
    bare = acted(room(tmp_path / "bare", groups=ROOM), "ea/c1_ea.html", ".lkq[data-ready]",
                 [click(".lkq-project"), click(".lkq-screen .lkq-next")])
    assert {m[2] for m in bare[1]["marks"] + bare[2]["marks"]} == {None}


# ── a recorded item is the guides' citation block, held to the citing-block checks ──

DOUBTS = {
    ".lectkit/corpus.yaml": None,           # filled below: the builders' corpus map, with a doubt mark and readings
    "corpus/tr/two.md": "\n".join([
        "- `T2 9.00` **Speaker One:** kepo ?tosem",
        "- `T2 12.00` **Speaker One:** mekko tosem", "",
        "**Reading** (2030-01-02)", "unit: T2 9.00", "gloss: Fx project gloss.", "",
        "**Reading** (2030-01-03)", "unit: T2 12.00", "spelling: meko tosem", "gloss: Fx read.", ""]),
}
OURS = chapter("1. Fx.", fold(block("fx-quote", reel="T2", at="12s", text="meko tosem", gloss="Gloss own.")),
               "2. Fx.", fold(block("fx-made", text="motek", frame=dict(reel="T1", at="20.6s"))),
               "3. Fx.", fold(made("kepo tosem meko", "Gloss made."))) \
    + "\n## Fx after\n\n" + block("fx-quote", reel="T2", at="9s") + block("fx-quote", reel="T1", at="20.1s", gloss="Gloss two.")


def doubts() -> dict:
    from test_sentence_builders import DOUBT_MAP
    return {**DOUBTS, ".lectkit/corpus.yaml": DOUBT_MAP}


def test_a_recorded_item_is_the_guides_citation_block(tmp_path):
    """@AC-chapter_practice-39. Each recorded item carries the block its chapter's page shows for the unit and entry: the doubt mark as written, the other spelling, the gloss, the citation line with the lect's label; behind the reveal and marked as the page is; no citation line apart from it."""
    from test_sentence_builders import SOUNDED
    files = {**doubts(), "guides/course/c1_ea.md": OURS}
    rule = {**PRACTICE, "record": {"kinds": ["fx-quote"]}, "placement": {"stops": "^c1"}}
    store = store_of(tmp_path, {**files, "guides/course/toc_ea.md": "# Fx list\n\n- [One](c1_ea.html)\n"}, conf(rule))
    render(store)
    doc = json.loads(out(store, "fx-items/c1_ea.json"))
    page = out(store, "ea/c1_ea.html")
    got = {i["id"]: i for i in doc["items"]}
    said = [r["block"] for r in doc["record"]]
    assert said[0] == cited("kepo ?tosem", "Fx project gloss.", "Speaker One ~ Reel T2 at 9", lect=A)   # the unit's own text
    assert got["1"]["block"] == cited("meko tosem", "Gloss own.", "Speaker One ~ Reel T2 at 12", lect=A)      # the project's reading
    assert got["2"]["block"] == cited("motek", "", "Speaker One ~ Reel T1 at 20", lect=A)                # its frame's unit
    assert all(b in page for b in [*said, got["1"]["block"]])            # the very blocks the chapter's page prints
    assert not any("cite" in i for i in [*doc["items"], *doc["record"]]) and "block" not in got["3"]
    step = json.loads(out(store, "fx-items/placement_ea.json"))["steps"][0]["item"]
    assert step["block"] == said[0]
    assert own_rules((guide_practice.ASSETS / "chapter_practice.css").read_text(encoding="utf-8")) == []
    for name in ("chapter_practice.js", "chapter_groups.js"):
        js = re.sub(r"/\*.*?\*/", "", (guide_practice.ASSETS / name).read_text(encoding="utf-8"), flags=re.S)
        assert not re.search(r"c-(text|gloss|cite)|lkq-(cite|how-line|how-gloss)|\.cite\b", js)
    hide = {"hide": True, "default": "Fx hidden", "switch": "Fx names", "reveal": "Fx show"}
    marked = store_of(tmp_path / "marked", {**files, **SOUNDED}, conf(rule, speakers=hide))
    render(marked)
    doc = json.loads(out(marked, "fx-items/c1_ea.json"))
    block_ = doc["record"][0]["block"]
    assert 'class="speaker-name"' in block_ and 'data-syl="' in block_ and block_ in out(marked, "ea/c1_ea.html")


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_the_engine_inserts_the_block_as_it_is(tmp_path):
    """@AC-chapter_practice-39. In a browser: the block under an answered item and in the fold is the file's, unchanged; an item whose answer fold shows the block gets no second one."""
    words = {**ROOM_WORDS, "show": "Fx show"}
    store = store_of(tmp_path, {**doubts(), "guides/course/c1_ea.md": OURS},
                     conf({**PRACTICE, "record": {"kinds": ["fx-quote"]}, "wording": words}))
    render(store)
    doc = json.loads(out(store, "fx-items/c1_ea.json"))
    steps = [click(".lkq-record .lkq-option"), {"fill": '.lkq-item[data-id="2"] input', "value": "motek"},
             click('.lkq-item[data-id="2"] .lkq-check'), click('.lkq-item[data-id="1"] .lkq-tray .lkq-tile:text-is("meko")'),
             click('.lkq-item[data-id="1"] .lkq-tray .lkq-tile:text-is("tosem")'), click('.lkq-item[data-id="1"] .lkq-check')]
    snaps = acted(store, "ea/c1_ea.html", ".lkq[data-ready]", steps)
    seen = snaps[-1]["cited"]
    assert [c[0] for c in seen] == [doc["record"][0]["block"], doc["items"][1]["block"]]     # none for item 1: its fold is the block
    assert [c[1] for c in seen] == ["lkq-how", "lkq-item lkq-form lkq-done"] and {c[3] for c in seen} == {"2.4px"}


def test_what_the_checks_reject_is_not_shown_as_recorded(tmp_path):
    """@AC-chapter_practice-40. A citing block the guide check faults gives no item, no line of the record set and no citation to a constructed line; a constructed line whose frame's unit the checks hold back says built or constructed; each is counted."""
    text = chapter("1. Fx.", fold(block("fx-quote", reel="T1", at="20.1s", text="meko", gloss="Gloss.", lect="B")),
                   "2. Fx.", fold(made("meko", "Gloss made.")),
                   "3. Fx.", fold(block("fx-made", text="meko kepo", frame=dict(reel="T4", at="9s"))),
                   "4. Fx.", fold(block("fx-key", reel="T4", at="9s", text="meko kepo", gloss="Gloss key."))) \
        + "\n## Fx after\n\n" + made("kepo tosem meko") \
        + block("fx-quote", reel="T1", at="12s", text="kepo tosem", gloss="Gloss cited.", lect="B")
    files = {**doubts(), "corpus/an/four.md": "- `T4 9.00` **Speaker One:** meko kepo\n", "guides/course/c1_ea.md": text}
    store = store_of(tmp_path, files, conf({**PRACTICE, "record": {"kinds": ["fx-quote"]}}))
    rep = render(store)
    doc = json.loads(out(store, "fx-items/c1_ea.json"))
    got = {i["id"]: i for i in doc["items"]}
    counts = rep.counts["fx-course"]
    assert "1" not in got and "4" not in got and counts["practice answers withheld: the citing-block checks fault its block"] == 2
    assert got["2"]["source"] == "constructed" and "block" not in got["2"]            # the faulted block lends it nothing
    assert "record" not in doc and counts["practice: recorded lines not taken: the citing-block checks fault the block"] == 1     # the other is a line the section asks
    assert got["3"]["source"] == "constructed" and "block" not in got["3"]            # its frame's document doesn't attest
    assert counts["practice: lines not shown as recorded: the citing-block checks hold the unit back"] == 1
