"""Tests for the paradigm trainer page (features/page_trainer.feature), on the paradigm
pages' fixture store with an orthography added."""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from lectkit import guide_blocks, pipeline, site  # noqa: E402
from lectkit.pages import paradigm_pages, trainer  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402
from test_page_paradigm_pages import DOUBT, GUIDES, LECTED, ROWS, SCHEMA, cited, drawn, own_rules  # noqa: E402
from test_page_paradigm_pages import WORDING as TABLE  # noqa: E402

MORE_SCHEMA = "CREATE TABLE grapheme (file TEXT, grapheme TEXT, ord INTEGER, tier TEXT NOT NULL);\n"
MORE_ROWS = """
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'k', 1, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'ng', 0, ?);
INSERT INTO grapheme VALUES ('fx/second.yaml', 'q', 0, ?);
INSERT INTO model_record VALUES ('fx/orth.yaml', 'orthography', 'break_marker', NULL, 0, '"."', ?);
INSERT INTO model_record VALUES ('fx/orth.yaml', 'orthography', 'segment_markers', NULL, 1, '"-"', ?);
INSERT INTO model_record VALUES ('fx/orth.yaml', 'orthography', 'segment_markers', NULL, 2, '"."', ?);
INSERT INTO model_record VALUES ('fx/orth.yaml', 'orthography', 'fold', 'marks', 3, 'false', ?);
INSERT INTO model_record VALUES ('fx/second.yaml', 'orthography', 'segment_markers', NULL, 0, '"+"', ?);
"""

LABELS = {k: f"L {k}" for k in trainer.NEEDED}
WORDING = {
    "file": "fx-trainer.html", "title": "Fx trainer", "lede": "About it",
    "labels": {**LABELS, "ask": "Say <{english}>", "chapter": "Chapter", "class": "Class"},
    "lects": ["fx1", "fx2"],
    "kinds": [{"id": "fxk", "label": "Fx words", "page": "fx-table", "file": "fxk.json"}],
    "not_drilled": ["impossible", "not_predicted"],
    "statuses": {"attested": {"badge": "heard", "text": "Someone said it."},
                 "unexamined": {"badge": "not heard", "text": "Nobody is recorded saying it."}},
}
SYLLABUS = {"chapters": [
    {"id": "c-one", "title": "One", "words": {"fx1": ["stemZ-x"]}, "chunks": ["stemB-x"]},
    {"id": "c-two", "points": [{"slots": ["s-one", "s-none"]}, {"name": "no slots"}], "words": {"fx1": ["stemA-x", "stemB-x"]}},
    {"id": "c-three", "title": "Three", "points": [{"slots": ["s-none"]}]},
]}


def build(tmp_path: Path, extra: str = "") -> Path:
    store = tmp_path / "fx-open"
    store.mkdir(parents=True)

    def fill(ctx):
        for stmt in (ROWS + MORE_ROWS + extra).split(";\n"):
            if stmt.strip():
                ctx.con.execute(stmt, (ctx.sources[-1].tier,) * stmt.count("?"))
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("fx", SCHEMA + MORE_SCHEMA, fill)])
    return store


def put(store: Path, rel: str, doc: object) -> None:
    f = store / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")


def render(store: Path, wording: dict | None = None, guides: dict | None = GUIDES, table: dict | None = TABLE):
    """(report, the page's text, its data block, the kind's file by lexeme id, the whole file)."""
    put(store, "render/pages/paradigm-trainer.yaml", WORDING if wording is None else wording)
    if table is not None:
        put(store, "render/pages/fx-table.yaml", table)
    if guides is not None:
        put(store, "render/guides.yaml", guides)
    rep = site.render(store, [trainer.PAGE])
    out = store / "renderings"
    text = (out / "fx-trainer.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="lkd-data">(.*?)</script>', text, re.S).group(1))
    doc = json.loads((out / data["kinds"][0][2]).read_text(encoding="utf-8"))
    return rep, text, data, {r[0]: r for r in doc["lex"]}, doc


def worded(**changes) -> dict:
    w = copy.deepcopy(WORDING)
    for key, value in changes.items():
        if value is None:
            w.pop(key, None)
        else:
            w[key] = value
    return w


def kind(**changes) -> dict:
    return worded(kinds=[{**WORDING["kinds"][0], **changes}])


def cells(doc: dict, row: list) -> dict:
    """A lexeme's cells by slot name."""
    return {doc["slots"][int(s)][0]: c for s, c in row[8].items()}


@pytest.fixture
def store(tmp_path):
    return build(tmp_path)


def test_kind_is_a_paradigm_page_with_a_file(store):
    """@AC-page_trainer-1. The paradigm's built lexemes, under the paradigm page's own slot wording."""
    rep, _, data, rows, doc = render(store)
    assert list(rows) == ["stemA-x", "stemB-x"]
    assert rows["stemA-x"][1:6] == ["stemA", "First thing, other", "First thing, other", "ca", "ca"]
    assert doc["slots"][0] == ["s-one", "One (first) / uno", "at {gloss} / by {gloss}", 0]
    assert doc["groups"][:2] == [["g-a", "Group A"], ["g-b", "Group B"]]
    assert doc["classes"] == [["ca", "ca"], ["cb", "cb"]]
    assert data["kinds"] == [["fxk", "Fx words", "fxk.json", "fx-paradigm.html", 0]]
    assert rep.more["paradigm-trainer"] == ["fxk.json"]
    table = {**TABLE, "gloss_cut": ",", "gloss_lower": True, "class_labels": {"ca": "A"}, "class_pattern": "{class}-kind"}
    _, _, _, rows, doc = render(store, table=table)
    assert rows["stemA-x"][3:6] == ["first thing", "ca", "A-kind"] and doc["classes"][0] == ["ca", "A"]


def test_only_cells_that_can_be_asked_for_travel(store):
    """@AC-page_trainer-2. No cell without a form, none of a status not drilled, no hidden slot."""
    table = {**TABLE, "hide_slots": ["fxv_*"]}
    rep, _, _, rows, doc = render(store, table=table)
    mine = cells(doc, rows["stemA-x"])
    assert set(mine) == {"s-one", "s-two", "s-one_s-three", "s-x", "s-placed"}
    assert mine["s-two"][1] == -1                              # ruled impossible in fx2
    assert "fxv_1" not in [s[0] for s in doc["slots"]]
    assert rep.counts["paradigm-trainer"]["fxk: cells"] == 8
    _, _, _, rows, _ = render(store, worded(not_drilled=["impossible", "not_predicted", "unexamined"]))
    assert list(rows) == ["stemA-x"]                           # stemB-x is left with no cell


def test_cell_written_once_where_lects_agree(store):
    """@AC-page_trainer-3. One reference where lects agree; lect by lect where they differ; -1 for none."""
    _, _, data, rows, doc = render(store)
    assert data["statuses"][doc["dflt"]][0] == "unexamined"
    assert cells(doc, rows["stemB-x"]) == {"s-one": 0} and rows["stemB-x"][7] == ["stemB-ka"]
    mine = cells(doc, rows["stemA-x"])
    assert mine["s-one"] == [[0, 0, 0], 0]
    assert mine["s-placed"] == [rows["stemA-x"][7].index("stemApa"), -1]
    _, _, data, rows, doc = render(store, worded(lects=["fx2", "fx1"]))
    assert cells(doc, rows["stemA-x"])["s-one"] == [0, [0, 0, 0]]


def test_recorded_cell_carries_its_evidence(store):
    """@AC-page_trainer-4. Text, translation and the one citation line; names behind the reveal."""
    rep, text, data, rows, doc = render(store)
    assert data["recorded"] == 0 and data["statuses"][0] == ["attested", "heard", "Someone said it."]
    assert doc["u"] == [cited("stemAka fxword", "a first thing", "Fx Speaker · Rec fxrec, 12s")]
    assert cells(doc, rows["stemA-x"])["s-two"][0][2] == 0
    assert trainer.paradigm_pages.Lines.citation_line is guide_blocks.Blocks.citation_line
    assert rep.counts["paradigm-trainer"]["fxk: cells recorded"] == 2
    assert "sn-toggle" not in text
    hide = {**GUIDES, "speakers": {"hide": True, "default": "a speaker", "switch": "Show names", "reveal": "Show"}}
    _, text, _, _, doc = render(store, guides=hide)
    assert 'class="speaker-name"' in doc["u"][0] and "a speaker" in doc["u"][0]
    assert 'class="sn-toggle"' in text


def test_unrecorded_cell_says_so(store):
    """@AC-page_trainer-5. No utterance; the status's badge and statement; a status with no wording counted."""
    rep, _, data, rows, doc = render(store)
    assert cells(doc, rows["stemB-x"])["s-one"] == 0             # the commonest status, no utterance
    assert ["unexamined", "not heard", "Nobody is recorded saying it."] in data["statuses"]
    assert data["statuses"][-1] == ["unattested", "", ""]
    assert rep.counts["paradigm-trainer"]["statuses with no wording"] == 1
    assert cells(doc, rows["stemA-x"])["s-x"] == [-1, [rows["stemA-x"][7].index("stemAx"), 2]]


def test_alternant_is_another_right_answer(store):
    """@AC-page_trainer-6. The alternant travels beside the cell's form."""
    _, _, _, rows, doc = render(store)
    at = cells(doc, rows["stemA-x"])["s-two"][0][0]
    assert rows["stemA-x"][7][at] == ["stemA-ka-to", "stemA-ka-ta"]


def test_kind_narrowed_by_groups_slots_and_pos(store):
    """@AC-page_trainer-7. Groups, slot patterns and parts of speech narrow a kind."""
    _, _, _, rows, doc = render(store, kind(groups=["g-a"], skip_slots=["s-tw*"], pos=["fx-noun"]))
    assert [s[0] for s in doc["slots"]] == ["s-one"] and list(rows) == ["stemA-x"]
    _, _, _, rows, _ = render(store, kind(not_pos=["fx-adj"]))
    assert list(rows) == ["stemB-x"]
    _, _, _, rows, doc = render(store, kind(slots=["s-t*", "s-x"]))
    assert [s[0] for s in doc["slots"]] == ["s-two", "s-three", "s-x"]


def test_kind_drilled_only_where_claimed(store):
    """@AC-page_trainer-8. A lexeme's lects are those it is claimed or recorded in; none, no row."""
    _, _, data, rows, doc = render(store, kind(claimed_only=True))
    assert data["kinds"][0][4] == 1
    assert rows["stemA-x"][6] == [0] and rows["stemB-x"][6] == [1]
    assert cells(doc, rows["stemA-x"])["s-one"] == [[0, 0, 0], -1]
    _, _, _, rows, _ = render(store, worded(lects=["fx1"], kinds=[{**WORDING["kinds"][0], "claimed_only": True}]))
    assert list(rows) == ["stemA-x"]
    _, _, _, rows, _ = render(store)
    assert rows["stemA-x"][6] == 0


def test_chapters_gate_the_drill(store):
    """@AC-page_trainer-9. Chapters teaching a drilled slot, and each lexeme's first chapter by lect."""
    put(store, "fxguides/syllabus.yaml", SYLLABUS)
    rep, text, data, rows, _ = render(store, worded(syllabus={"path": "fxguides/syllabus.yaml", "shared": "chunks"}))
    assert data["chapters"] == [["c-two", "c-two", 1, ["s-one"], [0]]]
    assert rows["stemA-x"][9] == [1, -1] and rows["stemB-x"][9] == [0, 0]
    assert rep.counts["paradigm-trainer"]["chapters"] == 1
    assert '<select id="lkd-chapter">' in text
    renamed = {"sections": [{"key": "c-two", "name": "Two", "teaches": [{"cells": ["s-two"]}], "met": {"fx2": ["stemA-x"]}}]}
    put(store, "fxguides/syllabus.yaml", renamed)
    how = {"path": "fxguides/syllabus.yaml", "chapters": "sections", "id": "key", "title": "name",
           "points": "teaches", "slots": "cells", "words": "met"}
    _, _, data, rows, _ = render(store, worded(syllabus=how))
    assert data["chapters"] == [["c-two", "Two", 0, ["s-two"], [0]]]
    assert rows["stemA-x"][9] == [-1, 0] and len(rows["stemB-x"]) == 9
    (store / "fxguides/syllabus.yaml").write_text("chapters: [", encoding="utf-8")
    with pytest.raises(site.RenderError, match="not valid YAML"):
        render(store, worded(syllabus=how))


def test_no_syllabus_no_gate(store):
    """@AC-page_trainer-10. No file: no chapters, reported; no syllabus named: the same, unreported."""
    rep, _, data, rows, _ = render(store, worded(syllabus={"path": "fxguides/none.yaml"}))
    assert data["chapters"] == [] and len(rows["stemA-x"]) == 9
    assert rep.counts["paradigm-trainer"]["not gated: no syllabus file"] == 1
    rep, _, data, _, _ = render(store)
    assert data["chapters"] == [] and "not gated: no syllabus file" not in rep.counts["paradigm-trainer"]


def test_orthography_for_the_answer_key(store):
    """@AC-page_trainer-11. Graphemes, break marker, segment markers and folding from the tables."""
    _, _, data, _, _ = render(store)
    assert data["orth"] == {"g": ["ng", "k"], "brk": ".", "marks": ["-"], "strip": 0, "case": 1}
    _, _, data, _, _ = render(store, worded(orthography="fx/second.yaml"))
    assert data["orth"] == {"g": ["q"], "brk": "", "marks": ["+"], "strip": 1, "case": 1}


def test_lects_are_the_wordings(store):
    """@AC-page_trainer-12. The wording's lects in its order, named by the lect table; no other lect's form."""
    _, _, data, rows, doc = render(store, worded(lects=["fx2", "fx1", "fx8"]))
    assert data["lects"] == [["fx2", "Lect Two"], ["fx1", "Lect One"], ["fx8", "fx8"]]
    _, _, _, rows, doc = render(store, worded(lects=["fx2"]))
    assert "stemApa" not in json.dumps(doc) and cells(doc, rows["stemA-x"])["s-one"] == 0


def test_page_is_controls_data_and_script(store):
    """@AC-page_trainer-13. One data block, the kit's script, counts, notes; no form in the markup."""
    notes = [{"heading": "What <it> means", "text": ["One **bold** line", "Two"]}, {"heading": "Short", "text": "One"},
             {"text": "no heading"}]
    rep, text, data, _, _ = render(store, worded(notes=notes, noscript="Needs scripts"))
    assert data["w"] == WORDING["labels"]
    assert (ROOT / "lectkit/assets/trainer.js").read_text(encoding="utf-8") in text
    markup = re.sub(r"<script\b.*?</script>", "", text, flags=re.S)
    assert "stemA" not in markup
    for key in ("kind", "lect", "chapter", "pool", "group", "class"):
        assert f'<select id="lkd-{key}">' in markup
    assert '<button type="button" id="lkd-check">L check</button>' in markup
    assert "<details><summary>What &lt;it&gt; means</summary>\n<p>One <strong>bold</strong> line</p>\n<p>Two</p>" in markup
    assert "<details><summary>Short</summary>\n<p>One</p>" in markup and "no heading" not in markup
    assert "<noscript><p>Needs scripts</p></noscript>" in markup
    assert "Say \\u003c{english}>" in text
    counts = rep.counts["paradigm-trainer"]
    assert counts["fxk: lexemes"] == 2 and counts["fxk: cells"] == 10
    labels = {k: v for k, v in WORDING["labels"].items() if k not in ("chapter", "class")}
    _, text, _, _, _ = render(store, worded(labels=labels))
    assert "lkd-chapter" not in re.sub(r"<script\b.*?</script>", "", text, flags=re.S)


def test_missing_wording_stops_the_render(store):
    """@AC-page_trainer-14. A needed label, kinds, lects, a kind's file, and a kind's paradigm page."""
    labels = {k: v for k, v in WORDING["labels"].items() if k != "check"}
    with pytest.raises(site.RenderError, match="paradigm-trainer.*labels: check"):
        render(store, worded(labels=labels))
    with pytest.raises(site.RenderError, match="'kinds'"):
        render(store, worded(kinds=None))
    with pytest.raises(site.RenderError, match="'lects'"):
        render(store, worded(lects=None))
    with pytest.raises(site.RenderError, match="kinds: fxk: file"):
        render(store, kind(file=None))
    with pytest.raises(site.RenderError, match="kinds: id"):
        render(store, kind(id=None))
    with pytest.raises(site.RenderError, match="fx-other.*no wording"):
        render(store, kind(page="fx-other"))


# ── a hint, a diagnosis, coverage, and the marks on the revealed form ──

HELP = {"hint": "L hint", "hint_stem": "Stem {stem}, {n} letters", "hint_ending": "Ending starts {letter}, {n} letters",
        "hint_start": "Starts {letters}, {n} letters", "right_hinted": "L hinted",
        "fix_heading": "L wrong", "fix_ending": "Stem {stem} right; want -{ending}, not -{given}",
        "fix_nothing": "(none)", "fix_class": "For {class}, {label} is -{ending}",
        "fix_stem": "Stem is {stem}; add -{ending}", "fix_form": "It is {form}",
        "fix_cell": "That is its {label}", "coverage": "heard of {headword} in {lect}",
        "you_wrote": "You wrote {answer}.", "form": "L form"}


def test_stem_travels_only_for_a_hint_or_a_diagnosis(store):
    """@AC-page_trainer-15. With a hint or a diagnosis each row carries its stem and the page has the button."""
    _, text, _, rows, _ = render(store, worded(labels={**WORDING["labels"], "hint": "L hint"}))
    assert rows["stemA-x"][9:] == [0, "stemA"] and rows["stemB-x"][10] == "stemB"
    assert '<button type="button" id="lkd-hint">L hint</button>' in text and 'id="lkd-hinted"' in text
    put(store, "guides/fx-syllabus.yaml", SYLLABUS)
    w = worded(labels={**WORDING["labels"], "fix_heading": "L wrong"},
               syllabus={"path": "guides/fx-syllabus.yaml", "shared": "chunks"})
    _, text, _, rows, _ = render(store, w)
    assert rows["stemA-x"][9] != 0 and rows["stemA-x"][10] == "stemA" and 'id="lkd-hint"' not in text
    _, text, _, rows, _ = render(store, worded(syllabus=None))
    assert len(rows["stemA-x"]) == 9 and 'id="lkd-hint"' not in text


def test_revealed_form_carries_the_sites_marks(store, monkeypatch):
    """@AC-page_trainer-16. Syllables of each form and each lect's language tag, where words are marked."""
    from lectkit import sound, words
    from test_page_paradigm_pages import FakeTagger
    monkeypatch.setattr(words.Tagger, "open", classmethod(lambda cls, con, store: FakeTagger()))
    monkeypatch.setattr(sound, "files", lambda con, store: {})
    rep, text, data, rows, _ = render(store)
    row = rows["stemA-x"]
    assert row[9:11] == [0, ""] and len(row[11]) == len(row[7]) and "stem·Aka" in row[11]
    assert data["langs"] == ["und-x-fx1", "und-x-fx"] and f'<div class="lkd" {sound.DRAWN}>' in text
    assert rep.counts["paradigm-trainer"]["fxk: forms marked for the script"] > 0
    monkeypatch.undo()
    _, text, data, rows, _ = render(store)
    assert len(rows["stemA-x"]) == 9 and "langs" not in data and '<div class="lkd">' in text


def test_coverage_meter_where_the_wording_names_one(store):
    """@AC-page_trainer-17. A meter for the script to fill, only with the label."""
    _, text, data, _, _ = render(store, worded(labels={**WORDING["labels"], "coverage": "heard of {headword}"}))
    assert 'id="lkd-m-coverage"' in text and data["w"]["coverage"] == "heard of {headword}"
    _, text, _, _, _ = render(store)
    assert 'id="lkd-m-coverage"' not in re.sub(r"<script\b.*?</script>", "", text, flags=re.S)


def _playwright() -> bool:
    import shutil
    import subprocess
    return shutil.which("node") is not None and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_the_script_helps_and_explains(tmp_path, monkeypatch):
    """@AC-page_trainer-18. In a browser: two hints, a diagnosis with the letters marked, a right answer after a hint, coverage."""
    import subprocess
    from lectkit import sound, words
    from test_page_paradigm_pages import FakeTagger
    letters = "".join(f"INSERT INTO grapheme VALUES ('fx/orth.yaml', '{g}', {n + 5}, ?);\n" for n, g in enumerate("stemabo"))
    store = build(tmp_path, letters)
    monkeypatch.setattr(words.Tagger, "open", classmethod(lambda cls, con, store: FakeTagger()))
    monkeypatch.setattr(sound, "files", lambda con, store: {})
    w = worded(labels={**WORDING["labels"], **HELP},
               kinds=[{**WORDING["kinds"][0], "slots": ["s-one", "s-two"]}])
    table = {**TABLE, "slots": {**TABLE["slots"], "s-one": {"label": "One", "gloss": "at {gloss}"}, "s-two": "Two"},
             "class_pattern": "{class}-kind"}
    render(store, w, table=table)
    done = subprocess.run(["node", str(ROOT / "tests/js/trainer_browser.js"), str(store / "renderings"), "fx-trainer.html"],
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got["errors"] == [] and got["found"] and got["found2"] and got["found3"]
    assert got["coverage"] == ["2 / 2", "heard of stemA in Lect One"]
    assert got["hint1"] == "Stem stema, 7 letters" and got["hint2"] == "Ending starts k, 7 letters" and got["hintOff"]
    assert got["banner"] == "L wrong"
    assert got["diff"] == [[["lkd-ok", g] for g in "stemaka"] + [["lkd-bad", "t"], ["lkd-bad", "o"]]]
    assert got["diff2"][0][-1] == ["lkd-bad", "o"] and ["lkd-add", "k"] in got["diff2"][1]
    assert got["fix"] == ["L wrong", "That is its Two", "Stem stema right; want -ka, not -kato", "For ca-kind, One is -ka"]
    assert got["formMarks"] == ["und-x-fx1", "stem·Aka"]
    assert got["right"][:2] == ["L right", "L hinted"]
    assert got["fix2"] == ["Stem is stema; add -ka"]


# ── a closed table, further drills, and the endings of each class ──

OWN = """
INSERT INTO form VALUES (30, 'stemA-x', 's-own', 'fx1', 'stemA', NULL, NULL, 0, 'fxp', 'stemA', ?);
INSERT INTO form VALUES (31, 'stemA-x', 's-own', 'fx2', 'stemA', NULL, NULL, 0, 'fxp', 'stemA', ?);
INSERT INTO form VALUES (32, 'stemA-x', 's-own2', 'fx1', 'stemA', 'stem-A', NULL, 0, 'fxp', 'stemA', ?);
INSERT INTO form VALUES (33, 'stemB-x', 's-own', 'fx1', 'stemB', NULL, NULL, 0, 'fxp', 'stemB', ?);
INSERT INTO form VALUES (34, 'stemB-x', 's-own', 'fx2', 'stemB', NULL, NULL, 0, 'fxp', 'stemB', ?);
INSERT INTO cell_attestation VALUES (30, 'attested', NULL, 1, NULL, 1, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (31, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (32, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (33, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (34, 'impossible', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_utterance VALUES (30, 0, 1, 1, ?);
INSERT INTO cell_utterance VALUES (30, 1, 2, 1, ?);
"""
CLOSED = {"id": "fxc", "label": "Fx closed", "page": "fx-table", "file": "fxc.json", "prompt": "{lect}: {gloss}",
          "closed": {"table": {"file": "fx/closed.yaml", "section": "fx-table"},
                     "cells": {"c-one": "One", "c-two": {"label": "Two"}, "c-three": "Three", "c-five": None},
                     "families": {"fx-fam": "The fam", "fx-two": {"label": "Second fam", "lects": ["fx2", "fx-none"]}}}}


def closed_store(tmp_path: Path) -> Path:
    return build(tmp_path, OWN + _closed_rows())


def _closed_rows() -> str:
    from test_page_paradigm_pages import closed
    return (closed("fx-fam", 0, [("c-two", "stemB-x"), ("c-one", "stemA-x"), ("c-three", None),
                                                      ("c-five", "stemGone-x"), ("c-six", "stemA-x")])
                 + closed("fx-two", 1, [("c-one", "stemA-x")]) + closed("fx-zed", 2, [("c-two", "stemB-x")])
                 + closed("fx-none", 3, [("c-three", None)]))


def test_a_kind_can_be_a_closed_table(tmp_path):
    """@AC-page_trainer-20. Families as rows, each filled cell the filling lexeme's own cell, gloss and id."""
    store = closed_store(tmp_path)
    put(store, "fxguides/syllabus.yaml", SYLLABUS)
    w = worded(kinds=[CLOSED, WORDING["kinds"][0]], syllabus={"path": "fxguides/syllabus.yaml"})
    rep, _, data, rows, doc = render(store, w)
    assert data["kinds"][0] == ["fxc", "Fx closed", "fxc.json", "fx-paradigm.html", 0]
    assert doc["slots"] == [["c-one", "One", "", 0], ["c-two", "Two", "", 0], ["c-three", "Three", "", 0],
                            ["c-five", "c-five", "", 0]]
    assert (doc["groups"], doc["classes"], doc["prompt"]) == ([["", ""]], [], "{lect}: {gloss}")
    assert list(rows) == ["fx-fam", "fx-two", "fx-zed"]
    fam = rows["fx-fam"]
    rec, plain = data["recorded"], doc["dflt"]
    assert data["statuses"][plain][0] == "unexamined"
    assert fam[:8] == ["fx-fam", "stemA", "The fam", "The fam", "", "", 0, ["stemB", "stemA"]]
    assert fam[8] == {"1": [0, -1], "0": [[1, rec, 0], 1]}             # stemB-x is ruled out in fx2
    assert fam[12] == {"1": ["second thing", "stemB-x"], "0": ["First thing, other", "stemA-x"]}
    assert doc["u"] == [cited("stemAka fxword", "a first thing", "Fx Speaker · Rec fxrec, 12s")]
    two = rows["fx-two"]
    assert two[6] == [1] and two[8] == {"0": [-1, 0]} and rows["fx-zed"][2] == "fx-zed"
    counts = rep.counts["paradigm-trainer"]
    assert (counts["fxc: families"], counts["fxc: cells"], counts["fxc: cells recorded"]) == (3, 5, 1)
    assert data["chapters"] == [["c-two", "c-two", 1, ["s-one"], [1]]]            # the closed kind is in no chapter
    _, _, _, rows, doc = render(store, worded(kinds=[{**CLOSED, "claimed_only": True, "prompt": None}]))
    assert rows["fx-fam"][8] == {"0": [[0, rec, 0], -1]} and "prompt" not in doc and list(rows) == ["fx-fam"]
    _, _, _, rows, doc = render(store, worded(kinds=[CLOSED], not_drilled=["impossible", "unexamined", "attested"]))
    assert rows == {} and doc["dflt"] == -1


def test_a_closed_kinds_forms_are_marked(tmp_path, monkeypatch):
    """@AC-page_trainer-20 @AC-page_trainer-16. A family's forms carry their syllables where words are marked."""
    from lectkit import sound, words
    from test_page_paradigm_pages import FakeTagger
    store = closed_store(tmp_path)
    monkeypatch.setattr(words.Tagger, "open", classmethod(lambda cls, con, store: FakeTagger()))
    monkeypatch.setattr(sound, "files", lambda con, store: {})
    rep, _, _, rows, _ = render(store, worded(kinds=[CLOSED]))
    assert len(rows["fx-fam"][11]) == 2 and all(rows["fx-fam"][11])
    assert rep.counts["paradigm-trainer"]["fxc: forms marked for the script"] == 4


DRILL = {"id": "fx-from", "label": "From One", "given": "s-one", "ask": ["s-two"],
         "wording": {"given": "One: {form}.", "ask": "What is its {label}?", "subtitle": "From One alone",
                     "lesson": "{given} ends -{given_ending}: {class}, so {label} ends -{ending}",
                     "lesson_shared": "-{given_ending} is shared by {classes}; this is {class}",
                     "lesson_exception": "{headword}: its class gives {expected}, the form is {form}",
                     "maybe_class": "L what the class gives", "same_as_given": "L the given form",
                     "other_lexeme": "That is {headword} ({gloss}); asked: {asked}", "join": " and ",
                     "fx-unknown": "not sent"}}
DRILL_LABELS = {**WORDING["labels"], "drill": "Drill", "drill_forms": "Forms"}


def test_a_kinds_further_drills(store):
    """@AC-page_trainer-21. The drill travels with the places of its slots and its wording; a bad one stops the render."""
    w = worded(labels=DRILL_LABELS, kinds=[{**WORDING["kinds"][0], "prompt": "{lect} / {class}",
                                            "drills": [DRILL, {"id": "fx-b", "given": "s-two", "ask": ["s-one"]}]}])
    _, text, _, _, doc = render(store, w)
    assert doc["prompt"] == "{lect} / {class}"
    at = {s[0]: i for i, s in enumerate(doc["slots"])}
    words_ = {k: v for k, v in DRILL["wording"].items() if k != "fx-unknown"}
    assert doc["drills"] == [["fx-from", "From One", at["s-one"], [at["s-two"]], words_],
                             ["fx-b", "fx-b", at["s-two"], [at["s-one"]], {}]]
    assert '<label for="lkd-drill">Drill</label><select id="lkd-drill"></select>' in text
    assert '<p id="lkd-given" hidden></p>' in text
    _, text, _, _, doc = render(store)
    assert "drills" not in doc and 'id="lkd-drill"' not in re.sub(r"<script\b.*?</script>", "", text, flags=re.S)
    for bad in ({"given": "s-none"}, {"ask": []}, {"ask": ["s-one", "s-none"]}):
        with pytest.raises(site.RenderError, match="kind fxk: drill fx-from needs a given slot"):
            render(store, worded(labels=DRILL_LABELS, kinds=[{**WORDING["kinds"][0], "drills": [{**DRILL, **bad}]}]))
    with pytest.raises(site.RenderError, match="drills: id"):
        render(store, worded(labels=DRILL_LABELS, kinds=[{**WORDING["kinds"][0], "drills": [{"given": "s-one"}]}]))
    with pytest.raises(site.RenderError, match="labels: drill"):
        render(store, worded(kinds=[{**WORDING["kinds"][0], "drills": [DRILL]}]))


def test_rows_name_their_class_for_the_endings(store):
    """@AC-page_trainer-22. The stem and the class with its subtype, only where the script needs them."""
    table = {**TABLE, "class_pattern": "{class}-kind", "subtype_pattern": "({subtype})"}
    _, _, _, rows, _ = render(store, worded(labels={**WORDING["labels"], "fix_other": "L other"}), table=table)
    assert rows["stemA-x"][9:] == [0, "stemA", 0, 0, "ca-kind (s1)"] and rows["stemB-x"][10:] == ["stemB", 0, 0, "cb-kind"]
    w = worded(labels=DRILL_LABELS, kinds=[{**WORDING["kinds"][0], "drills": [DRILL]}])
    _, _, _, rows, _ = render(store, w, table={**table, "subtype_skip": ["s1"]})
    assert rows["stemA-x"][13] == "ca-kind"
    _, _, _, rows, _ = render(store, table=table)
    assert len(rows["stemA-x"]) == 9


MORE_WORDS = """
INSERT INTO lexeme VALUES ('stemE-x', 'stemE', 'fifth', 'fx/reg.yaml', 5, ?);
INSERT INTO lexeme VALUES ('stemF-x', 'stemF', 'sixth', 'fx/reg.yaml', 6, ?);
INSERT INTO lexeme VALUES ('stemG-x', 'stemEg', 'seventh', 'fx/reg.yaml', 7, ?);
INSERT INTO lexeme_paradigm VALUES ('stemE-x', 'fxp', 'stemE', 'cb', NULL, '[]', 1, ?);
INSERT INTO lexeme_paradigm VALUES ('stemF-x', 'fxp', 'stemF', 'cb', NULL, '[]', 1, ?);
INSERT INTO lexeme_paradigm VALUES ('stemG-x', 'fxp', 'stemE', 'cb', NULL, '[]', 1, ?);
INSERT INTO form VALUES (40, 'stemB-x', 's-two', 'fx1', 'stemBmo', 'stemB-mo', NULL, 0, 'fxp', 'stemBmo', ?);
INSERT INTO form VALUES (41, 'stemE-x', 's-one', 'fx1', 'stemEka', 'stemE-ka', NULL, 0, 'fxp', 'stemEka', ?);
INSERT INTO form VALUES (42, 'stemE-x', 's-two', 'fx1', 'stemEmo', 'stemE-mo', NULL, 0, 'fxp', 'stemEmo', ?);
INSERT INTO form VALUES (43, 'stemF-x', 's-one', 'fx1', 'stemFka', 'stemF-ka', NULL, 0, 'fxp', 'stemFka', ?);
INSERT INTO form VALUES (44, 'stemF-x', 's-two', 'fx1', 'stemFto', 'stemF-to', NULL, 0, 'fxp', 'stemFto', ?);
INSERT INTO form VALUES (45, 'stemG-x', 's-one', 'fx1', 'stemEka', 'stemE-ka', NULL, 0, 'fxp', 'stemEka', ?);
INSERT INTO form VALUES (46, 'stemG-x', 's-two', 'fx1', 'stemEbo', 'stemE-bo', NULL, 0, 'fxp', 'stemEbo', ?);
""" + "".join(f"INSERT INTO cell_attestation VALUES ({n}, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);\n"
              for n in range(40, 47))


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_the_script_runs_a_closed_table_and_a_drill(tmp_path, monkeypatch):
    """@AC-page_trainer-23. In a browser: a family's cell asked by its lexeme's gloss; a drill's given cell, lesson and special answers; whose ending a wrong one is."""
    import subprocess
    from lectkit import sound, words
    from test_page_paradigm_pages import FakeTagger, closed
    letters = "".join(f"INSERT INTO grapheme VALUES ('fx/orth.yaml', '{g}', {n + 5}, ?);\n" for n, g in enumerate("stemabofg"))
    store = build(tmp_path, letters + OWN + MORE_WORDS + closed("fx-fam", 0, [("c-one", "stemA-x"), ("c-two", "stemB-x")]))
    monkeypatch.setattr(words.Tagger, "open", classmethod(lambda cls, con, store: FakeTagger()))
    monkeypatch.setattr(sound, "files", lambda con, store: {})
    labels = {**DRILL_LABELS, **HELP, "fix_other": "-{ending} is {uses}", "fix_other_use": "{label} of {class}",
              "fix_other_join": " and ", "table_link": "L table", "ask_label": "What is {label} of {headword}?"}
    w = worded(labels=labels, kinds=[{**WORDING["kinds"][0], "slots": ["s-one", "s-two"], "drills": [DRILL]}, CLOSED])
    table = {**TABLE, "slots": {**TABLE["slots"], "s-one": {"label": "One", "gloss": "at {gloss}"}, "s-two": "Two"},
             "class_pattern": "{class}-kind", "subtype_pattern": "({subtype})"}
    render(store, w, table=table)
    done = subprocess.run(["node", str(ROOT / "tests/js/trainer_drills_browser.js"), str(store / "renderings"),
                           "fx-trainer.html"], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got["errors"] == [] and all(got["found"]), got["found"]
    assert got["shownControls"] == {"drill": True, "class": True, "group": False}
    # whose ending a wrong ending is
    assert got["fix"] == ["L wrong", "Stem stema right; want -kato, not -mo", "-mo is Two of cb-kind",
                          "For ca-kind, Two is -kato"]
    # the drill
    assert got["drillCard"] == {"hw": "First thing, other", "given": "One: stemA-ka. heard", "ask": "What is its Two?",
                                "sub": "From One alone", "givenMarks": ["und-x-fx1", "stem·Aka"]}
    assert got["sameAsGiven"] == ["L the given form", False]
    assert got["lessonShared"] == "-ka is shared by ca-kind (s1) and cb-kind; this is ca-kind (s1)"
    assert got["maybe"] == "L what the class gives"
    assert got["lessonException"] == "stemF: its class gives stemfmo, the form is stemF-to"
    assert got["other"] == ["That is stemEg (seventh); asked: stemE", True]
    assert got["drillRecordedOnly"] == ["First thing, other"] * 2
    # the closed table
    assert got["closedControls"] == {"drill": False, "class": False, "group": False}
    assert got["closedCard"] == {"prompt": "Lect One: The fam", "hw": "stemA The fam", "ask": "Say <First thing, other>", "sub": "One"}
    assert got["closedRight"] == "L right" and got["closedLink"].endswith("fx-paradigm.html#stemA-x")


def test_the_script_still_holds_no_words():
    """@AC-page_trainer-19. Outside its comments the script shows no text of its own, and it parses."""
    import shutil
    import subprocess
    js = (ROOT / "lectkit/assets/trainer.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    shown = [s for s in re.findall(r'"((?:[^"\\]|\\.)*)"', code) if " " in s.strip() and re.search(r"[A-Za-z]{3}", s)]
    assert [s for s in shown if not s.startswith(("lkd-", "use strict"))] == []
    if shutil.which("node"):
        assert subprocess.run(["node", "--check", str(ROOT / "lectkit/assets/trainer.js")]).returncode == 0


CARD = {"card": "L card", "card_heading": "Endings: {kind}, {lect}", "card_class": "Class", "card_ending": "-{ending}",
        "card_none": "(none)", "card_print": "L print", "card_close": "L close", "card_note": "L note"}


def test_a_class_card_is_offered(store):
    """@AC-page_trainer-24. With the card's label each row names its class and the page has the control; without it neither."""
    _, text, _, rows, _ = render(store, worded(labels={**WORDING["labels"], **CARD}))
    assert rows["stemA-x"][13] == "ca" and '<button type="button" id="lkd-classcard">L card</button>' in text
    _, text, _, rows, _ = render(store)
    assert 'id="lkd-classcard"' not in text and len(rows["stemA-x"]) == 9


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_learner_prints_the_class_card(tmp_path, monkeypatch):
    """@AC-page_trainer-25. In a browser: a row a class and a column a slot asked for, the commonest endings and the mark for none; printed alone; closed; following the lect, the group and a drill."""
    import subprocess
    letters = "".join(f"INSERT INTO grapheme VALUES ('fx/orth.yaml', '{g}', {n + 5}, ?);\n" for n, g in enumerate("stemabofg"))
    store = build(tmp_path, letters + OWN + MORE_WORDS)
    w = worded(labels={**DRILL_LABELS, **CARD}, kinds=[{**WORDING["kinds"][0], "slots": ["s-one", "s-two", "s-own"],
                                                        "drills": [DRILL]}])
    table = {**TABLE, "slots": {**TABLE["slots"], "s-one": {"label": "One", "gloss": "at {gloss}"}, "s-two": "Two", "s-own": "Own"}}
    render(store, w, table=table)
    done = subprocess.run(["node", str(ROOT / "tests/js/trainer_card_browser.js"), str(store / "renderings"), "fx-trainer.html",
                           json.dumps([{"open": True}, {"print": True}, {"media": "print"}, {"media": "screen"}, {"close": True},
                                       {"select": "lect", "value": 1}, {"open": True}, {"close": True},
                                       {"select": "lect", "value": 0}, {"select": "drill", "value": "fx-from"},
                                       {"open": True}])],
                          capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    s = got["snaps"]
    assert got["errors"] == [] and s[0]["control"] and s[0]["card"] is None
    card = s[1]["card"]
    assert card["heading"] == "Endings: Fx words, Lect One"
    assert card["head"] == ["Class", "ca", "cb"] and card["note"] == "L note"
    assert card["rows"] == [["One", "-ka", "-ka"], ["Two", "-kato", "-mo"]]       # Own: no class has an ending there
    assert s[1]["printing"] and s[2]["printed"] == 1
    assert s[3]["page"] == "none" and s[3]["card"]["buttons"] == [["L print", "none"], ["L close", "none"]]
    assert s[4]["card"]["buttons"][0][1] == "flex" and s[5]["card"] is None and not s[5]["printing"]
    assert s[7]["card"]["heading"].endswith("Lect Two") and s[7]["card"]["rows"] != card["rows"]
    assert [r[0] for r in s[11]["card"]["rows"]] == ["One", "Two"]                 # a drill's given and asked slots


# ── the reveal's evidence is the guides' citation block, held to the citing-block checks ──

def test_the_evidence_is_the_guides_citation_block(tmp_path):
    """@AC-page_trainer-26. The kind's file carries the block a guide shows for the unit: the doubt mark as written, the other spelling, the project gloss, the citation line and the lect's label; the one rule set on the page."""
    rep, text, _, rows, doc = render(build(tmp_path, DOUBT), guides=LECTED)
    assert doc["u"] == [cited("stemAka ?fxword", "A &lt;first&gt; thing?", "Fx Speaker · Rec fxrec, 12s", "stemakah fxvord",
                              "[&lt;One&gt;]")]
    assert cells(doc, rows["stemA-x"])["s-one"][0][2] == 0 and cells(doc, rows["stemA-x"])["s-two"][0][2] == 0
    assert guide_blocks.cited_css() in text
    assert own_rules((ROOT / "lectkit/assets/trainer.css").read_text(encoding="utf-8")) == []
    js = re.sub(r"/\*.*?\*/", "", (ROOT / "lectkit/assets/trainer.js").read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"c-(text|gloss|cite)|lkd-(text|tr|cite)|blockquote", js)


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_the_reveal_holds_the_block_as_it_is(tmp_path):
    """@AC-page_trainer-26. In a browser: the reveal's block is the file's, unchanged, under the page's own badge."""
    _, _, _, _, doc = render(build(tmp_path, DOUBT), guides=LECTED)
    got = drawn(tmp_path / "fx-open", "fx-trainer.html", [{"wait": "#lkd-hw:not(:empty)"}, {"click": "#lkd-show"},
                                                          {"wait": ".lkd-evidence"}, {"snap": "reveal"}])["reveal"]
    assert [b["html"] for b in got] == doc["u"] and got[0]["parent"] == "lkd-evidence" and got[0]["before"] == "p"
    assert not got[0]["inside"] and got[0]["margin"] == "2.4px 3px"


def test_a_cell_the_checks_reject_is_not_drilled_as_recorded(tmp_path):
    """@AC-page_trainer-27. The first unit the checks accept is the evidence; a recorded cell with none is drilled as unexamined, carries no utterance and is counted, in a closed table too."""
    store = build(tmp_path, "UPDATE utterance SET lect_withheld = 1 WHERE id = 1;\n")
    rep, _, data, rows, doc = render(store)
    mine = cells(doc, rows["stemA-x"])
    assert doc["u"] == [cited("stemAka again", "again the thing", "Fx Work 1900, §3")]      # its second utterance
    assert mine["s-one"][0] == [0, data["recorded"], 0]
    plain = [s[0] for s in data["statuses"]].index("unexamined")
    assert doc["dflt"] == plain and isinstance(mine["s-two"][0], int)                       # no status of its own, no unit
    counts = rep.counts["paradigm-trainer"]
    assert counts["fxk: cells recorded"] == 1 and counts[paradigm_pages.UNCREDITED_COUNT] == 1
    assert counts[paradigm_pages.HELD_BACK] == 1
    closed = build(tmp_path / "closed", OWN + _closed_rows() + "UPDATE utterance SET lect_withheld = 1;\n")
    w = worded(kinds=[CLOSED])
    rep, _, data, rows, doc = render(closed, w)
    assert doc["u"] == [] and rep.counts["paradigm-trainer"]["fxc: cells recorded"] == 0
    assert rep.counts["paradigm-trainer"][paradigm_pages.UNCREDITED_COUNT] == 1
