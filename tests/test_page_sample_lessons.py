"""Tests for the sample lessons page (features/page_sample_lessons.feature), on a fixture
store whose one stage creates and fills just the tables the page reads."""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import guide_blocks, pipeline, site  # noqa: E402
from lectkit.pages import sample_lessons  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402
from test_page_paradigm_pages import cited, drawn, own_rules, playwright  # noqa: E402

SCHEMA = """
CREATE TABLE lect (id TEXT, name TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme (id TEXT, headword TEXT, gloss TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_paradigm (lexeme_id TEXT, stem TEXT, tier TEXT NOT NULL);
CREATE TABLE form (id INTEGER, lexeme_id TEXT, slot TEXT, lect TEXT, surface TEXT, segmented TEXT, tier TEXT NOT NULL);
CREATE TABLE cell_attestation (form_id INTEGER, status TEXT, tier TEXT NOT NULL);
CREATE TABLE cell_utterance (form_id INTEGER, ord INTEGER, utterance_id INTEGER, tier TEXT NOT NULL);
CREATE TABLE speaker (id TEXT, name TEXT, role TEXT, tier TEXT NOT NULL);
CREATE TABLE work (id TEXT, cite_as TEXT, tier TEXT NOT NULL);
CREATE TABLE document (id INTEGER, path TEXT, rule TEXT, work TEXT, attests INTEGER, tier TEXT NOT NULL);
CREATE TABLE utterance (id INTEGER, document_id INTEGER, speaker_id TEXT, lect TEXT, project_lect TEXT,
    lect_withheld INTEGER NOT NULL DEFAULT 0, tier TEXT NOT NULL);
CREATE TABLE token (utterance_id INTEGER, status TEXT, written TEXT, tier TEXT NOT NULL);
CREATE TABLE citation (utterance_id INTEGER, anchor TEXT, source TEXT, locator TEXT, seconds INTEGER,
    text TEXT, historical_text TEXT, translation TEXT, project_gloss TEXT, tier TEXT NOT NULL);
"""

# Each statement ends with the tier, bound when the stage runs.
ROWS = """
INSERT INTO lect VALUES ('fx1', 'Lect One', ?);
INSERT INTO lect VALUES ('fx2', 'Lect Two', ?);
INSERT INTO lexeme VALUES ('stemA-x', 'stemA', 'first thing', ?);
INSERT INTO lexeme VALUES ('stemB-x', 'stemB', 'second thing', ?);
INSERT INTO lexeme VALUES ('stemC-x', 'stemC', 'third', ?);
INSERT INTO lexeme VALUES ('stemD-x', 'stemD', 'fourth', ?);
INSERT INTO lexeme_paradigm VALUES ('stemA-x', 'stemA', ?);
INSERT INTO lexeme_paradigm VALUES ('stemB-x', 'stemB', ?);
INSERT INTO form VALUES (1, 'stemA-x', 's-one', 'fx1', 'stemAka', 'stemA-ka', ?);
INSERT INTO form VALUES (2, 'stemA-x', 's-one', 'fx2', 'stemAka', 'stemA-ka', ?);
INSERT INTO form VALUES (3, 'stemB-x', 's-one', 'fx1', 'stemBzo', NULL, ?);
INSERT INTO form VALUES (4, 'stemB-x', 's-one', 'fx3', 'stemBzu', NULL, ?);
INSERT INTO form VALUES (5, 'stemD-x', 's-one', 'fx2', 'stemDq', NULL, ?);
INSERT INTO form VALUES (6, 'stemD-x', 's-two', 'fx2', 'stemDqq', NULL, ?);
INSERT INTO cell_attestation VALUES (1, 'attested', ?);
INSERT INTO cell_attestation VALUES (2, 'unexamined', ?);
INSERT INTO cell_attestation VALUES (3, 'fx-odd', ?);
INSERT INTO cell_attestation VALUES (4, 'unexamined', ?);
INSERT INTO cell_attestation VALUES (5, 'attested', ?);
INSERT INTO cell_attestation VALUES (6, 'unexamined', ?);
INSERT INTO cell_utterance VALUES (1, 1, 2, ?);
INSERT INTO cell_utterance VALUES (1, 0, 1, ?);
INSERT INTO speaker VALUES ('sp1', 'Fx Speaker', 'speaker', ?);
INSERT INTO document VALUES (1, 'corpus/fxrec.md', 'fx-timed', NULL, 1, ?);
INSERT INTO utterance VALUES (1, 1, 'sp1', 'fx1', NULL, 0, ?);
INSERT INTO utterance VALUES (2, 1, NULL, 'fx1', 'fx2', 0, ?);
INSERT INTO utterance VALUES (3, 1, NULL, 'fx9', NULL, 0, ?);
INSERT INTO utterance VALUES (4, 1, NULL, 'fx1', NULL, 1, ?);
INSERT INTO citation VALUES (1, 'a1', 'fxrec', '12.6', 12, 'unit one', NULL, 'unit one gloss', NULL, ?);
INSERT INTO citation VALUES (2, 'a2', 'fxrec', '40.2', 40, 'unit two', NULL, 'not this', 'unit two gloss', ?);
INSERT INTO citation VALUES (3, 'a3', 'fxrec', '80.0', 80, 'unit three', NULL, 'unit three gloss', NULL, ?);
INSERT INTO citation VALUES (4, 'a4', 'fxrec', '90.0', 90, 'unit four', NULL, NULL, NULL, ?);
"""

GUIDE = """---
title: Fx entry
---

Some prose.

```fx-said
- text: "StemAka, stemBzo!"
  gloss: First said
  rec: fxrec
  at: 12s
  slots:
    - {text: "StemAka,", lexeme: stemA-x}
    - {text: "stemBzo!"}
    - {note: no word here}
- text: stemCka stemAzo
  rec: fxrec
  at: 40
  who: someone
```

```fx-other
- text: not a sentence of the lessons
```

```fx-said
text: stemDq stemEq stemAka
gloss: Third said
ref: a3
slots: [{text: stemDq, lexeme: stemD-x}, {text: stemEq, lexeme: stemB-x}, {text: stemAka, lexeme: stemA-x}]
```

```fx-said
- text: gone away
  gloss: Not held
  rec: fxnone
  at: 3
- text: no gloss anywhere
  ref: a4
- gloss: no text
  ref: a1
```
"""

SPEC = {"lessons": [
    {"id": "l-one", "title": "Lesson <one>", "subtitle": "The first", "intro": "Read these.",
     "sentences": [{"entry": "fx-entry", "seq": 1}, {"entry": "fx-entry", "seq": 2}, {"entry": "fx-entry", "seq": 3}]},
    {"id": "l-bad", "title": "Nothing held",
     "sentences": [{"entry": "fx-none", "seq": 1}, {"entry": "fx-entry", "seq": 9}, {"entry": "fx-entry", "seq": "x"},
                   {"entry": "fx-entry", "seq": 4}, {"entry": "fx-entry", "seq": 5}, {"entry": "fx-entry", "seq": 6}]},
    {"id": "l-solo", "title": "One alone", "sentences": [{"entry": "fx-entry", "seq": 2}]},
    {"id": "l-table", "title": "A table", "subtitle": "Forms", "intro": "Look.",
     "paradigm": {"slot": "s-one", "label": "the one", "words": ["stemA-x", "stemB-x", "stemZ-x", "stemC-x", "stemD-x"]}},
    {"id": "l-empty", "title": "No rows", "paradigm": {"slot": "s-none", "words": ["stemA-x"]}},
]}
CHECK = {"cite_by": [{"source": "rec", "time": "at"}, {"anchor": "ref"}]}
GUIDES = {"citation": {"separator": " · ", "timed": "Rec {source}, {seconds}s", "unit": "{work}, {locator}",
                       "unnamed_work": "a work"}}
LABELS = {k: f"L {k}" for k in sample_lessons.NEEDED}
WORDING = {
    "file": "fx-lessons.html", "title": "Fx lessons", "lede": "About it",
    "specification": "fxguides/lessons.yaml", "entries": "fxguides/entries/", "kind": "fx-said",
    "fields": {"speaker": "who"}, "lects": ["fx1", "fx2"],
    "statuses": {"attested": "heard", "unexamined": "not heard"},
    "labels": {**LABELS, "wrong": "No <{answer}>"},
}


def put(store: Path, rel: str, doc: object) -> None:
    f = store / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(doc if isinstance(doc, str) else yaml.safe_dump(doc, sort_keys=False, allow_unicode=True),
                 encoding="utf-8")


@pytest.fixture
def store(tmp_path):
    s = tmp_path / "fx-open"
    s.mkdir(parents=True)

    def fill(ctx):
        for stmt in ROWS.split(";\n"):
            if stmt.strip():
                ctx.con.execute(stmt, (ctx.sources[-1].tier,) * stmt.count("?"))
    reg, audience = pipeline.single_store(s)
    pipeline.build(reg, audience, [Stage("fx", SCHEMA, fill)])
    put(s, "fxguides/entries/fx-entry.md", GUIDE)
    put(s, "fxguides/lessons.yaml", SPEC)
    put(s, ".lectkit/guides.yaml", CHECK)
    put(s, "render/guides.yaml", GUIDES)
    return s


def render(store: Path, wording: dict | None = None):
    """(report, the page's text, its data block, its lessons by id)."""
    put(store, "render/pages/sample-lessons.yaml", WORDING if wording is None else wording)
    rep = site.render(store, [sample_lessons.PAGE])
    text = (store / "renderings/fx-lessons.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="lkl-data">(.*?)</script>', text, re.S).group(1))
    return rep, text, data, {l["id"]: l for l in data["lessons"]}


def worded(**changes) -> dict:
    w = copy.deepcopy(WORDING)
    for key, value in changes.items():
        if value is None:
            w.pop(key, None)
        else:
            w[key] = value
    return w


def test_no_lessons_file_no_page(store):
    """@AC-page_sample_lessons-1 @AC-render-15. Not written, counted, and the command says so."""
    put(store, "render/pages/sample-lessons.yaml", worded(specification="fxguides/none.yaml"))
    rep = site.render(store, [sample_lessons.PAGE])
    assert rep.written == [] and rep.unwritten == ["sample-lessons"]
    assert rep.counts["sample-lessons"] == {"no lessons file": 1}
    assert not (store / "renderings/fx-lessons.html").exists()
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "render.py"), "--store", str(store),
                        "--page", "sample-lessons"], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert "[NOT WRITTEN] sample-lessons" in r.stdout and "[COUNT] sample-lessons: no lessons file: 1" in r.stdout


def test_sentence_is_the_block_the_file_names(store):
    """@AC-page_sample_lessons-2. The block's text and gloss, the unit's lect, the one citation line."""
    _, _, _, lessons = render(store)
    one, two, three = lessons["l-one"]["sentences"]
    assert one == {"text": "StemAka, stemBzo!", "tokens": ["StemAka", "stemBzo"], "gloss": "First said",
                   "words": [["StemAka", "first thing"], ["stemBzo", ""]],
                   "block": cited("StemAka, stemBzo!", "First said", "Fx Speaker · Rec fxrec, 12s")}
    assert two["gloss"] == "unit two gloss" and two["words"] == []             # the unit's gloss
    assert two["block"] == cited("stemCka stemAzo", "unit two gloss", "someone · Rec fxrec, 40s")
    assert three["block"] == cited("stemDq stemEq stemAka", "Third said", "Rec fxrec, 80s")
    assert sample_lessons.Cited.printed is not None and sample_lessons.Cited.__module__ == "lectkit.pages.paradigm_pages"
    assert lessons["l-one"]["title"] == "Lesson <one>" and lessons["l-one"]["intro"] == "Read these."


def test_words_carry_the_registers_gloss(store):
    """@AC-page_sample_lessons-3. A word's gloss is its lexeme's; a word naming none has none."""
    _, _, _, lessons = render(store)
    assert lessons["l-one"]["sentences"][0]["words"] == [["StemAka", "first thing"], ["stemBzo", ""]]
    assert lessons["l-one"]["sentences"][2]["words"] == [["stemDq", "fourth"], ["stemEq", "second thing"],
                                                         ["stemAka", "first thing"]]


def test_sentence_not_held_is_left_out(store):
    """@AC-page_sample_lessons-4. No guide, no block, no unit, no gloss: left out and counted; so is the lesson."""
    rep, _, _, lessons = render(store)
    counts = rep.counts["sample-lessons"]
    assert "l-bad" not in lessons
    assert counts["sentences left out: no such guide"] == 1 and counts["sentences left out: no such block"] == 2
    assert counts["sentences left out: not held"] == 2 and counts["sentences left out: no gloss"] == 1
    assert counts["lessons left out: nothing held"] == 2                 # l-bad and the paradigm with no row
    (store / ".lectkit/guides.yaml").unlink()                            # nothing says how a block cites
    rep, _, _, lessons = render(store)
    assert list(lessons) == ["l-table"] and rep.counts["sample-lessons"]["sentences left out: not held"] == 7


def test_drills_from_the_lessons_own_sentences(store):
    """@AC-page_sample_lessons-5. Read, meaning, word and build drills, in a fixed order."""
    _, _, _, lessons = render(store)
    ex = lessons["l-one"]["exercises"]
    assert [e["type"] for e in ex] == ["read", "read", "read", "meaning", "word", "build", "meaning", "build",
                                       "meaning", "word", "build"]
    assert ex[3] == {"type": "meaning", "s": 0, "options": ["First said", "unit two gloss", "Third said"], "answer": 0}
    assert ex[4] == {"type": "word", "s": 0, "word": "StemAka",
                     "options": ["fourth", "second thing", "first thing"], "answer": 2}
    assert ex[5] == {"type": "build", "s": 0, "tiles": ["stemBzo", "StemAka", "stemCka"],
                     "answer": ["StemAka", "stemBzo"]}
    assert ex[6]["options"][ex[6]["answer"]] == "unit two gloss"
    for e in (x for x in ex if x["type"] == "build"):
        assert sorted(e["tiles"])[:0] == [] and e["tiles"][:len(e["answer"])] != e["answer"]
        assert len(e["tiles"]) == len(e["answer"]) + 1
    solo = lessons["l-solo"]["exercises"]
    assert [e["type"] for e in solo] == ["read", "meaning", "build"]
    assert solo[2]["tiles"] == ["stemAzo", "stemCka"] and solo[1]["options"] == ["unit two gloss"]


def test_paradigm_lesson(store):
    """@AC-page_sample_lessons-6. A row for each lexeme, a cell for each lect, and a drill on the ending."""
    _, _, data, lessons = render(store)
    pg = lessons["l-table"]["paradigm"]
    assert pg["label"] == "the one" and data["lects"] == ["Lect One", "Lect Two"]
    assert pg["rows"][0] == {"hw": "stemA", "gloss": "first thing", "cells": [
        ["stemA-ka", "attested", cited("unit one", "unit one gloss", "Fx Speaker · Rec fxrec, 12s")],
        ["stemA-ka", "unexamined"]]}
    assert pg["rows"][1] == {"hw": "stemB", "gloss": "second thing", "cells": [["stemBzo", "fx-odd"], None]}
    assert lessons["l-table"]["exercises"] == [
        {"type": "table"}, {"type": "form", "row": 0, "options": ["stemAka", "stemAzo"], "answer": 0},
        {"type": "form", "row": 1, "options": ["stemBzo", "stemBka"], "answer": 0}]
    assert "sentences" not in lessons["l-table"]


def test_paradigm_row_the_model_cannot_fill(store):
    """@AC-page_sample_lessons-7. No such lexeme, or no form of the slot: no row, counted."""
    rep, _, _, lessons = render(store)
    counts = rep.counts["sample-lessons"]
    assert [r["hw"] for r in lessons["l-table"]["paradigm"]["rows"]] == ["stemA", "stemB", "stemD"]
    assert counts["paradigm rows left out: no such lexeme"] == 1
    assert counts["paradigm rows left out: no form"] == 2 and "l-empty" not in lessons


def test_page_is_data_and_script(store):
    """@AC-page_sample_lessons-8. One data block, the kit's script, counts; names behind the reveal."""
    rep, text, data, _ = render(store, worded(intro=["Short lessons.", ""], notes="A note.", noscript="Needs scripts"))
    assert data["w"] == WORDING["labels"] and data["statuses"] == WORDING["statuses"] and data["recorded"] == "attested"
    assert (ROOT / "lectkit/assets/lessons.js").read_text(encoding="utf-8") in text
    markup = re.sub(r"<script\b.*?</script>", "", text, flags=re.S)
    assert "stemA" not in markup and '<div id="lkl-app"' in markup
    assert '<p class="lede">Short lessons.</p>' in markup and '<p class="note">A note.</p>' in markup
    assert "<noscript><p>Needs scripts</p></noscript>" in markup and "sn-toggle" not in markup
    assert "No \\u003c{answer}>" in text and "Lesson \\u003cone>" in text
    counts = rep.counts["sample-lessons"]
    assert counts["lessons"] == 3 and counts["sentences"] == 4 and counts["drills"] == 17
    put(store, "render/guides.yaml", {**GUIDES, "speakers": {"hide": True, "default": "a speaker",
                                                             "switch": "Show names", "reveal": "Show"}})
    _, text, _, lessons = render(store)
    assert 'class="speaker-name"' in lessons["l-one"]["sentences"][0]["block"] and 'class="sn-toggle"' in text


def test_missing_wording_stops_the_render(store):
    """@AC-page_sample_lessons-9. A needed label, the lessons file, the folder, the kind; a broken file."""
    labels = {k: v for k, v in WORDING["labels"].items() if k != "check"}
    with pytest.raises(site.RenderError, match="sample-lessons.*labels: check"):
        render(store, worded(labels=labels))
    for key in ("specification", "entries", "kind"):
        with pytest.raises(site.RenderError, match=f"'{key}'"):
            render(store, worded(**{key: None}))
    put(store, "fxguides/lessons.yaml", "lessons: [")
    with pytest.raises(site.RenderError, match="fxguides/lessons.yaml is not valid YAML"):
        render(store)
    put(store, "fxguides/lessons.yaml", SPEC)
    put(store, ".lectkit/guides.yaml", {"fx-unknown": 1})
    with pytest.raises(site.RenderError, match="guides.yaml"):
        render(store)


# ── a sentence and a recorded cell are the guides' citation block, held to the citing-block checks ──

MARKED = ("UPDATE citation SET text = 'stemAka ' || char(63) || 'stemBzo', historical_text = 'stemakah stembzoh'"
          " WHERE utterance_id = 1;\n")       # char(63) is the doubt mark: the fixture binds at each one written out
LECTED = {**GUIDES, "lect_label": {"codes": {"fx1": "<One>"}, "wrap": "[{label}]"}}


def more(store: Path, sql: str) -> None:
    """Change the fixture's built database, for a case the rows don't hold."""
    import sqlite3
    from lectkit import db
    con = sqlite3.connect(db.live_path(store))
    con.executescript(sql)
    con.commit()
    con.close()


def test_a_sentence_is_the_guides_citation_block(store, monkeypatch):
    """@AC-page_sample_lessons-10. A sentence and a recorded cell carry the block a guide shows: the doubt mark as written, the other spelling, the gloss, the citation line with the lect's label; the one rule set; marked as the page is."""
    more(store, MARKED)
    put(store, "render/guides.yaml", LECTED)
    _, text, _, lessons = render(store)
    one = lessons["l-one"]["sentences"][0]["block"]
    assert one == cited("StemAka, stemBzo!", "First said", "Fx Speaker · Rec fxrec, 12s", "stemakah stembzoh", "[&lt;One&gt;]")
    cell = lessons["l-table"]["paradigm"]["rows"][0]["cells"][0][2]            # nobody wrote a citation: the unit's own text
    assert cell == cited("stemAka ?stemBzo", "unit one gloss", "Fx Speaker · Rec fxrec, 12s", "stemakah stembzoh",
                         "[&lt;One&gt;]")
    assert guide_blocks.cited_css() in text and "data-lectkit-drawn" not in text
    assert own_rules((ROOT / "lectkit/assets/lessons.css").read_text(encoding="utf-8")) == []
    js = re.sub(r"/\*.*?\*/", "", (ROOT / "lectkit/assets/lessons.js").read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"c-(text|gloss|cite)|lkl-(text|gloss|cite|passage)|innerHTML = (?!markup)", js)
    from lectkit import sound, words
    from test_page_paradigm_pages import FakeTagger

    class Marking(FakeTagger):
        def page(self, rel: str, html: str) -> str:
            return html.replace("<code>", f'<code data-fx="{rel}">')
    monkeypatch.setattr(words.Tagger, "open", classmethod(lambda cls, con, store: Marking()))
    monkeypatch.setattr(sound, "files", lambda con, store: {})
    _, text, _, lessons = render(store)
    assert '<code data-fx="fx-lessons.html">' in lessons["l-one"]["sentences"][0]["block"]
    assert '<div id="lkl-app" class="lkl" data-lectkit-drawn' in text and sound.DRAWN == "data-lectkit-drawn"


@pytest.mark.skipif(not playwright(), reason="no Node with playwright here")
def test_the_script_inserts_the_block_as_it_is(store):
    """@AC-page_sample_lessons-10. In a browser: the sentence to read, the checked build drill and a recorded cell hold the data's blocks unchanged."""
    more(store, MARKED)
    put(store, "render/guides.yaml", LECTED)
    _, _, _, lessons = render(store)
    got = drawn(store, "fx-lessons.html", [
        {"wait": ".lkl-lesson"}, {"click": ".lkl-lesson", "nth": 1}, {"snap": "read"},       # the lesson of one sentence
        {"click": ".lkl-primary"}, {"click": ".lkl-opt"}, {"click": ".lkl-primary"}, {"click": ".lkl-primary"},
        {"click": ".lkl-tiles .lkl-tile"}, {"click": ".lkl-primary"}, {"snap": "built"},
        {"click": ".lkl-close"}, {"click": ".lkl-lesson", "nth": 2}, {"snap": "table"}])
    solo = lessons["l-solo"]["sentences"][0]["block"]
    assert [b["html"] for b in got["read"]] == [solo] and got["read"][0]["parent"] == "lkl"
    assert [b["html"] for b in got["built"]] == [solo] and got["built"][0]["before"].startswith("lkl-feedback")
    assert [b["html"] for b in got["table"]] == [lessons["l-table"]["paradigm"]["rows"][0]["cells"][0][2]]
    assert got["table"][0]["parent"] == "td" and got["table"][0]["before"].startswith("lkl-badge")
    assert not any(b["inside"] for k in got for b in got[k]) and {b["margin"] for k in got for b in got[k]} == {"2.4px 3px"}


def test_what_the_checks_reject_is_not_shown_as_recorded(store):
    """@AC-page_sample_lessons-11. A block the guide check faults is in no lesson; a recorded cell with no unit the checks accept is shown as unexamined; both are counted."""
    put(store, ".lectkit/guides.yaml", {**CHECK, "citing": {"fx-said": {"attests": True}}, "lect_field": "lect",
                                        "lects": {"two": "fx2"}})
    put(store, "fxguides/entries/fx-entry.md", GUIDE.replace('  gloss: First said\n', '  gloss: First said\n  lect: Two\n'))
    more(store, "UPDATE utterance SET lect_withheld = 1 WHERE id IN (1, 2);")
    rep, _, _, lessons = render(store)
    assert [s["text"] for s in lessons["l-one"]["sentences"]] == ["stemCka stemAzo", "stemDq stemEq stemAka"]
    counts = rep.counts["sample-lessons"]
    assert counts["sentences left out: the citing-block checks fault the block"] == 1
    rows = lessons["l-table"]["paradigm"]["rows"]
    assert rows[0]["cells"][0] == ["stemA-ka", "unexamined"]               # both its units have no lect to show
    assert rows[2]["cells"] == [None, ["stemDq", "unexamined"]]            # recorded, with no utterance kept
    assert counts[sample_lessons.UNCREDITED_COUNT] == 2
    more(store, "UPDATE document SET attests = 0;")
    rep, _, _, lessons = render(store)
    assert "l-one" not in lessons
