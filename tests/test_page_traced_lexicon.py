"""Tests for the traced lexicon page (features/page_traced_lexicon.feature), on a fixture
store whose one stage creates and fills just the tables the page reads."""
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
from lectkit import guide_blocks, pipeline, site  # noqa: E402
from lectkit.pages import paradigm_pages, traced_lexicon  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

SCHEMA = """
CREATE TABLE lexeme (id TEXT, headword TEXT, gloss TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_pos (lexeme_id TEXT, ord INTEGER, pos TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_sense (lexeme_id TEXT, ord INTEGER, sense TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_work (lexeme_id TEXT, work TEXT, ref TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_source (lexeme_id TEXT, documents INTEGER, tokens INTEGER, works TEXT, speakers TEXT,
    tier TEXT NOT NULL);
CREATE TABLE speaker (id TEXT, name TEXT, role TEXT, tier TEXT NOT NULL);
CREATE TABLE work (id TEXT, title TEXT, author TEXT, year TEXT, cite_as TEXT, data TEXT, tier TEXT NOT NULL);
CREATE TABLE document (id INTEGER, rule TEXT, work TEXT, attests INTEGER, tier TEXT NOT NULL, path TEXT);
CREATE TABLE utterance (id INTEGER, document_id INTEGER, speaker_id TEXT, tier TEXT NOT NULL, lect TEXT,
    project_lect TEXT, lect_withheld INTEGER DEFAULT 0);
CREATE TABLE citation (utterance_id INTEGER, source TEXT, locator TEXT, seconds INTEGER, tier TEXT NOT NULL,
    anchor TEXT, text TEXT, historical_text TEXT, translation TEXT, project_gloss TEXT);
CREATE TABLE token (id INTEGER, utterance_id INTEGER, ord INTEGER, written TEXT, tier TEXT NOT NULL,
    status TEXT);
CREATE TABLE token_resolution (token_id INTEGER, lexeme_id TEXT, method TEXT, tier TEXT NOT NULL);
"""

# Each statement ends with the tier, bound when the stage runs.
ROWS = """
INSERT INTO lexeme VALUES ('stemB-x', 'stemB', 'second thing', ?);
INSERT INTO lexeme VALUES ('stemA-x', 'stemA', 'First thing', ?);
INSERT INTO lexeme VALUES ('stemC-x', 'stemC', 'third', ?);
INSERT INTO lexeme_pos VALUES ('stemA-x', 1, 'fx-adj', ?);
INSERT INTO lexeme_pos VALUES ('stemA-x', 0, 'fx-noun', ?);
INSERT INTO lexeme_sense VALUES ('stemA-x', 1, 'other thing', ?);
INSERT INTO lexeme_sense VALUES ('stemA-x', 0, 'first thing', ?);
INSERT INTO lexeme_sense VALUES ('stemB-x', 0, 'Second thing', ?);
INSERT INTO lexeme_work VALUES ('stemA-x', 'fxseed', 'm1', ?);
INSERT INTO lexeme_work VALUES ('stemB-x', 'fxother', 'n9', ?);
INSERT INTO lexeme_source VALUES ('stemA-x', 2, 4, '["fxwork"]', '["sp1", "sp9"]', ?);
INSERT INTO lexeme_source VALUES ('stemB-x', 1, 1, '[]', '["sp1"]', ?);
INSERT INTO speaker VALUES ('sp1', 'Fx Speaker', 'speaker', ?);
INSERT INTO speaker VALUES ('sp2', 'Fx Second', 'speaker', ?);
INSERT INTO speaker VALUES ('sp9', 'Fx Asker', 'interviewer', ?);
INSERT INTO work VALUES ('fxwork', 'A Fixture Work', 'Fx Author', '1900', 'Fx Work 1900', '{"holding": "Fx Library"}', ?);
INSERT INTO work VALUES ('fxidle', 'Never cited', NULL, NULL, NULL, '{}', ?);
INSERT INTO document (id, rule, work, attests, tier) VALUES (1, 'fx-timed', NULL, 1, ?);
INSERT INTO document (id, rule, work, attests, tier) VALUES (2, 'fx-units', 'fxwork', 1, ?);
INSERT INTO document (id, rule, work, attests, tier) VALUES (3, 'fx-units', 'fxwork', 0, ?);
INSERT INTO utterance (id, document_id, speaker_id, tier) VALUES (1, 1, 'sp1', ?);
INSERT INTO utterance (id, document_id, speaker_id, tier) VALUES (2, 1, 'sp9', ?);
INSERT INTO utterance (id, document_id, speaker_id, tier) VALUES (3, 2, NULL, ?);
INSERT INTO utterance (id, document_id, speaker_id, tier) VALUES (4, 3, NULL, ?);
INSERT INTO citation (utterance_id, source, locator, seconds, tier) VALUES (1, 'fxrec', '12.6', 12, ?);
INSERT INTO citation (utterance_id, source, locator, seconds, tier) VALUES (2, 'fxrec', '40.2', 40, ?);
INSERT INTO citation (utterance_id, source, locator, seconds, tier) VALUES (3, 'fxdoc', '3', NULL, ?);
INSERT INTO citation (utterance_id, source, locator, seconds, tier) VALUES (4, 'fxnotes', '8', NULL, ?);
INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (1, 1, 0, 'stemAka', ?);
INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (2, 1, 1, 'stemAka', ?);
INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (3, 1, 2, 'stemAzo', ?);
INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (4, 2, 0, 'stemA', ?);
INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (5, 3, 0, 'stemAh', ?);
INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (6, 4, 0, 'stemAq', ?);
INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (7, 1, 3, 'stemB', ?);
INSERT INTO token_resolution VALUES (1, 'stemA-x', 'fx', ?);
INSERT INTO token_resolution VALUES (2, 'stemA-x', 'fx', ?);
INSERT INTO token_resolution VALUES (3, 'stemA-x', 'fx', ?);
INSERT INTO token_resolution VALUES (4, 'stemA-x', 'fx', ?);
INSERT INTO token_resolution VALUES (5, 'stemA-x', 'fx', ?);
INSERT INTO token_resolution VALUES (6, 'stemA-x', 'fx', ?);
INSERT INTO token_resolution VALUES (7, 'stemB-x', 'fx', ?);
"""

GUIDES = {"citation": {"separator": " · ", "timed": "Rec {source}, {seconds}s", "unit": "{work}, {locator}",
                       "unnamed_work": "a work", "locators": [{"match": r"\d+", "show": "§{0}"}]}}
WORDING = {
    "file": "fx-traced.html", "title": "Fx traced", "lede": "About it",
    "labels": {"gloss": "Means <x>", "traces": "Rests on", "where": "Found at", "filter": "Find",
               "count": "{n} listed", "more": "{n} more", "people": "Thanks", "people_one": "speaker {names}"},
    "kinds": {"recording": {"label": "recordings", "rules": ["fx-timed"]},
              "written": {"label": "written records", "rules": ["fx-un*"]}},
    "mixed": "both kinds", "works_heading": "Works",
}


def build(tmp_path: Path, extra: str = "") -> Path:
    store = tmp_path / "fx-open"
    store.mkdir(parents=True)

    def fill(ctx):
        for stmt in (ROWS + extra).split(";\n"):
            if stmt.strip():
                ctx.con.execute(stmt, (ctx.sources[-1].tier,) * stmt.count("?"))
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("fx", SCHEMA, fill)])
    return store


def put(store: Path, rel: str, doc: object) -> None:
    f = store / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")


def render(store: Path, wording: dict | None = None, guides: dict | None = GUIDES):
    """(report, the page's text, its data block, its rows by lexeme id)."""
    put(store, "render/pages/traced-lexicon.yaml", WORDING if wording is None else wording)
    if guides is not None:
        put(store, "render/guides.yaml", guides)
    rep = site.render(store, [traced_lexicon.PAGE])
    text = (store / "renderings/fx-traced.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="lkt-data">(.*?)</script>', text, re.S).group(1))
    return rep, text, data, {r[0]: r for r in data["lex"]}


def worded(**changes) -> dict:
    w = copy.deepcopy(WORDING)
    for key, value in changes.items():
        if value is None:
            w.pop(key, None)
        else:
            w[key] = value
    return w


@pytest.fixture
def store(tmp_path):
    return build(tmp_path)


def test_lexemes_with_a_source_row_by_headword(store):
    """@AC-page_traced_lexicon-1. Rows are the lexemes with a source row, in headword order."""
    rep, _, data, _ = render(store)
    assert [r[0] for r in data["lex"]] == ["stemA-x", "stemB-x"]
    assert rep.counts["traced-lexicon"]["lexemes"] == 2


def test_row_carries_headword_pos_gloss_and_senses(store):
    """@AC-page_traced_lexicon-2. Parts of speech in order; senses that only repeat the gloss dropped."""
    _, _, _, rows = render(store)
    assert rows["stemA-x"][1:5] == ["stemA", "fx-noun, fx-adj", "First thing", ["first thing", "other thing"]]
    assert rows["stemA-x"][9:] == [2, 4]
    assert rows["stemB-x"][2:5] == ["", "second thing", []]


def test_kind_of_evidence_from_document_rules(tmp_path):
    """@AC-page_traced_lexicon-3. One kind, several kinds, and a rule no kind names."""
    store = build(tmp_path, "INSERT INTO lexeme VALUES ('stemD-x', 'stemD', 'fourth', ?);\n"
                            "INSERT INTO lexeme_source VALUES ('stemD-x', 1, 1, '[]', '[]', ?);\n"
                            "INSERT INTO document (id, rule, work, attests, tier) VALUES (5, 'fx-odd', NULL, 1, ?);\n"
                            "INSERT INTO utterance (id, document_id, speaker_id, tier) VALUES (9, 5, NULL, ?);\n"
                            "INSERT INTO citation (utterance_id, source, locator, seconds, tier) VALUES (9, 'fxodd', '2', NULL, ?);\n"
                            "INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (20, 9, 0, 'stemD', ?);\n"
                            "INSERT INTO token (id, utterance_id, ord, written, tier) VALUES (21, 9, 1, 'stemDa', ?);\n"
                            "INSERT INTO token_resolution VALUES (20, 'stemD-x', 'fx', ?);\n"
                            "INSERT INTO token_resolution VALUES (21, 'stemD-x', 'fx', ?);\n")
    rep, _, data, rows = render(store)
    assert data["kinds"][rows["stemB-x"][5]] == "recordings"
    assert data["kinds"][rows["stemA-x"][5]] == "both kinds"
    assert data["kinds"][rows["stemD-x"][5]] == "fx-odd"
    assert rep.counts["traced-lexicon"]["document rules of no kind"] == 1


def test_places_by_source_in_the_one_citation_wording(store):
    """@AC-page_traced_lexicon-4. Places grouped by source, written by the guide pages' own functions."""
    _, _, _, rows = render(store)
    assert rows["stemA-x"][6] == [[[["Rec fxrec, 12s", ["stemAka", "stemAzo"]], ["Rec fxrec, 40s", ["stemA"]]]],
                                  [[["Fx Work 1900, §3", ["stemAh"]]]]]
    for part in ("place", "locator", "work_name"):
        assert getattr(paradigm_pages.Lines, part) is getattr(guide_blocks.Blocks, part)
    assert traced_lexicon.Lines is paradigm_pages.Lines


def test_places_past_the_limit_are_counted(store):
    """@AC-page_traced_lexicon-5. One place a source, the rest counted."""
    _, _, _, rows = render(store, worded(per_source=1))
    assert rows["stemA-x"][6][0] == [[["Rec fxrec, 12s", ["stemAka", "stemAzo"]]], 1]
    assert rows["stemA-x"][6][1] == [[["Fx Work 1900, §3", ["stemAh"]]]]


def test_unit_of_a_document_that_attests_nothing_is_no_place(store):
    """@AC-page_traced_lexicon-6. The token in the non-attesting document gives no place."""
    _, text, _, rows = render(store)
    assert len(rows["stemA-x"][6]) == 2 and "stemAq" not in text


def test_speakers_named_behind_the_reveal(store):
    """@AC-page_traced_lexicon-7. Speakers by name, hidden where the store asks; other roles not named."""
    _, text, data, rows = render(store)
    assert data["speakers"] == ["Fx Speaker"] and rows["stemA-x"][7] == [0] and rows["stemB-x"][7] == [0]
    assert "sn-toggle" not in text and "Fx Asker" not in text
    hide = {**GUIDES, "speakers": {"hide": True, "default": "a speaker", "switch": "Show names", "reveal": "Show"}}
    _, text, data, _ = render(store, guides=hide)
    assert 'class="speaker-name"' in data["speakers"][0] and "a speaker" in data["speakers"][0]
    assert 'class="sn-toggle"' in text and "Show names" in text
    (store / "render/guides.yaml").unlink()
    with pytest.raises(site.RenderError):                # a place needs the citation wording
        site.render(store, [traced_lexicon.PAGE])


def test_lexeme_with_no_place_is_withheld(tmp_path):
    """@AC-page_traced_lexicon-8. A source row no unit bears out is not listed, and is counted."""
    store = build(tmp_path, "INSERT INTO lexeme_source VALUES ('stemC-x', 1, 1, '[]', '[]', ?);\n")
    rep, _, _, rows = render(store)
    assert "stemC-x" not in rows
    assert rep.counts["traced-lexicon"]["lexemes withheld: no place"] == 1


def test_lexeme_naming_an_unrecorded_speaker_is_withheld(tmp_path):
    """@AC-page_traced_lexicon-9. A source row naming a speaker its units lack is not listed."""
    store = build(tmp_path, "UPDATE lexeme_source SET speakers = '[\"sp2\"]' WHERE lexeme_id = 'stemB-x' AND tier = ?;\n")
    rep, _, _, rows = render(store)
    assert "stemB-x" not in rows and "stemA-x" in rows
    assert rep.counts["traced-lexicon"]["lexemes withheld: speaker"] == 1


def test_seed_work(store):
    """@AC-page_traced_lexicon-10. The seed's reference, its wording, the counts; nothing without a seed."""
    seed = {"work": "fxseed", "present": "in the seed", "absent": "not in the seed",
            "url": "https://fx.example/{initial}#{ref}", "link": "seed"}
    rep, _, data, rows = render(store, worded(seed=seed))
    assert rows["stemA-x"][8] == "m1" and rows["stemB-x"][8] == 0
    assert data["seed"] == {k: v for k, v in seed.items() if k != "work"}
    counts = rep.counts["traced-lexicon"]
    assert counts["lexemes in the seed"] == 1 and counts["lexemes not in the seed"] == 1
    rep, _, data, rows = render(store)
    assert "seed" not in data and rows["stemA-x"][8] == 0
    assert "lexemes in the seed" not in rep.counts["traced-lexicon"]


def test_seed_row_with_no_reference(tmp_path):
    """@AC-page_traced_lexicon-10. A seed row with no reference still says the seed has the lexeme."""
    store = build(tmp_path, "INSERT INTO lexeme_work VALUES ('stemB-x', 'fxseed', NULL, ?);\n")
    _, _, _, rows = render(store, worded(seed={"work": "fxseed", "present": "in"}))
    assert rows["stemB-x"][8] == 1


def test_works_cited_are_listed(tmp_path):
    """@AC-page_traced_lexicon-11. A cited work with its fields; none uncited; no section with none."""
    store = build(tmp_path)
    w = worded(works_note="What they are", work_fields=[{"key": "holding", "label": "Held at"},
                                                                               {"key": "missing", "label": "No"}])
    _, text, _, _ = render(store, w)
    assert "<h2>Works</h2>" in text and '<p class="note">What they are</p>' in text
    assert "<li><b>Fx Work 1900</b>: A Fixture Work. Fx Author, 1900. Held at Fx Library</li>" in text
    assert "Never cited" not in text
    with pytest.raises(site.RenderError, match="works_heading"):
        render(store, worded(works_heading=None))
    other = build(tmp_path / "two", "DELETE FROM token_resolution WHERE token_id = 5 AND tier = ?;\n")
    _, text, _, _ = render(other)
    assert "lkt-works" not in text.split("</style>")[1]


def test_intro_is_filled_with_counts(tmp_path):
    """@AC-page_traced_lexicon-12. The opening paragraphs carry the page's numbers."""
    store = build(tmp_path, "INSERT INTO lexeme_source VALUES ('stemC-x', 1, 1, '[]', '[]', ?);\n")
    w = worded(seed={"work": "fxseed"},
               intro=["{lexemes} listed, {seeded} seeded, {unseeded} not, {withheld} held back", ""])
    _, text, _, _ = render(store, w)
    assert '<p class="lede">2 listed, 1 seeded, 1 not, 1 held back</p>' in text
    _, text, _, _ = render(store, worded(intro="{lexemes} <in> all"))
    assert '<p class="lede">2 &lt;in&gt; all</p>' in text


def test_list_is_data_and_script(store):
    """@AC-page_traced_lexicon-13. One data block, the kit's script, no row in the markup, all words from wording."""
    _, text, data, _ = render(store, worded(noscript="Needs scripts", page_size=5))
    assert data["w"] == WORDING["labels"] and data["page"] == 5
    assert (ROOT / "lectkit/assets/traced_lexicon.js").read_text(encoding="utf-8") in text
    markup = re.sub(r"<script\b.*?</script>", "", text, flags=re.S)
    assert "stemA" not in markup and '<div id="lkt-list"' in markup
    assert "<noscript><p>Needs scripts</p></noscript>" in markup
    assert 'placeholder="Find"' in markup
    assert "\\u003cx>" in text and "Means <x>" not in text      # a label can't close the data block
    _, _, data, _ = render(store)
    assert data["page"] == 40


def test_missing_wording_stops_the_render(store):
    """@AC-page_traced_lexicon-14. A needed label, the kinds, a kind's label and the mixed label."""
    labels = {k: v for k, v in WORDING["labels"].items() if k != "gloss"}
    with pytest.raises(site.RenderError, match="traced-lexicon.*labels: gloss"):
        render(store, worded(labels=labels))
    with pytest.raises(site.RenderError, match="'kinds'"):
        render(store, worded(kinds=None))
    with pytest.raises(site.RenderError, match="kinds: written: label"):
        render(store, worded(kinds={**WORDING["kinds"], "written": {"rules": ["fx-units"]}}))
    with pytest.raises(site.RenderError, match="'mixed'"):
        render(store, worded(mixed=None))
