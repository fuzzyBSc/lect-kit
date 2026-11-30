"""Tests for the paradigm pages (features/page_paradigm_pages.feature), on a fixture store
whose one stage creates and fills just the tables the page reads."""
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
from lectkit.pages import paradigm_pages  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402
from lectkit.site import Page  # noqa: E402

SCHEMA = """
CREATE TABLE lect (id TEXT, name TEXT, ord INTEGER, tier TEXT NOT NULL);
CREATE TABLE lexeme (id TEXT, headword TEXT, gloss TEXT, file TEXT, ord INTEGER, tier TEXT NOT NULL);
CREATE TABLE lexeme_pos (lexeme_id TEXT, ord INTEGER, pos TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_derivation (base_id TEXT, lexeme_id TEXT, status TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_paradigm (lexeme_id TEXT, paradigm TEXT, stem TEXT, class TEXT, subtype TEXT,
    kinds TEXT, built INTEGER, tier TEXT NOT NULL);
CREATE TABLE lexeme_summary (lexeme_id TEXT, paradigm TEXT, cells INTEGER, built INTEGER,
    attested INTEGER, lects TEXT, evidence TEXT, root TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_meaning (lexeme_id TEXT, ord INTEGER, gloss TEXT, basis TEXT, utterance_id INTEGER,
    lect TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_attestation (lexeme_id TEXT, lect TEXT, claim TEXT, claimed INTEGER,
    attested INTEGER, tier TEXT NOT NULL);
CREATE TABLE slot (slot_table TEXT, name TEXT, ord INTEGER, grp TEXT, tier TEXT NOT NULL);
CREATE TABLE inflection_class (file TEXT, class TEXT, subtype TEXT, description TEXT, tier TEXT NOT NULL);
CREATE TABLE model_record (file TEXT, format TEXT, section TEXT, key TEXT, ord INTEGER, data TEXT,
    tier TEXT NOT NULL);
CREATE TABLE form (id INTEGER PRIMARY KEY, lexeme_id TEXT, slot TEXT, lect TEXT, surface TEXT,
    segmented TEXT, reason TEXT, listed INTEGER NOT NULL DEFAULT 0, paradigm TEXT, key TEXT,
    tier TEXT NOT NULL);
CREATE TABLE form_step (form_id INTEGER, alt INTEGER, pos INTEGER, rule TEXT, shape TEXT, env TEXT,
    tier TEXT NOT NULL);
CREATE TABLE form_alternant (form_id INTEGER, ord INTEGER, surface TEXT, segmented TEXT, key TEXT,
    tier TEXT NOT NULL);
CREATE TABLE cell_attestation (form_id INTEGER, status TEXT, why TEXT, utterance_id INTEGER,
    alternant INTEGER, tokens INTEGER NOT NULL DEFAULT 0, elsewhere INTEGER NOT NULL DEFAULT 0,
    reason TEXT, tier TEXT NOT NULL);
CREATE TABLE cell_utterance (form_id INTEGER, ord INTEGER, utterance_id INTEGER, tokens INTEGER,
    tier TEXT NOT NULL);
CREATE TABLE speaker (id TEXT, name TEXT, role TEXT, tier TEXT NOT NULL);
CREATE TABLE work (id TEXT, cite_as TEXT, tier TEXT NOT NULL);
CREATE TABLE document (id INTEGER, path TEXT, rule TEXT, work TEXT, attests INTEGER, tier TEXT NOT NULL);
CREATE TABLE utterance (id INTEGER, document_id INTEGER, speaker_id TEXT, lect TEXT, project_lect TEXT,
    lect_withheld INTEGER NOT NULL DEFAULT 0, tier TEXT NOT NULL);
CREATE TABLE token (utterance_id INTEGER, ord INTEGER, status TEXT, written TEXT, key TEXT,
    tier TEXT NOT NULL);
CREATE TABLE lexeme_property (lexeme_id TEXT, name TEXT, ord INTEGER, value TEXT, tier TEXT NOT NULL);
CREATE TABLE rule_row (id INTEGER PRIMARY KEY, file TEXT, section TEXT, headword TEXT, ord INTEGER,
    data TEXT, tier TEXT NOT NULL);
CREATE TABLE closed_paradigm (file TEXT, section TEXT, family TEXT, ord INTEGER, stem TEXT, note TEXT,
    tier TEXT NOT NULL);
CREATE TABLE closed_paradigm_cell (file TEXT, section TEXT, family TEXT, cell TEXT, ord INTEGER,
    filled_by TEXT, data TEXT, tier TEXT NOT NULL);
CREATE TABLE citation (utterance_id INTEGER, anchor TEXT, source TEXT, locator TEXT, seconds INTEGER,
    text TEXT, historical_text TEXT, translation TEXT, project_gloss TEXT, tier TEXT NOT NULL);
"""

# Each statement ends with the tier, bound when the stage runs.
ROWS = """
INSERT INTO lect VALUES ('fx2', 'Lect Two', 1, ?);
INSERT INTO lect VALUES ('fx1', 'Lect One', 0, ?);
INSERT INTO lect VALUES ('fx3', 'Lect Three', 2, ?);
INSERT INTO lexeme VALUES ('stemB-x', 'stemB', 'second thing', 'fx/reg.yaml', 1, ?);
INSERT INTO lexeme VALUES ('stemA-x', 'stemA', 'First thing, other', 'fx/reg.yaml', 0, ?);
INSERT INTO lexeme VALUES ('stemC-x', 'stemC', 'third', 'fx/reg.yaml', 2, ?);
INSERT INTO lexeme VALUES ('stemD-x', 'stemD', 'fourth', 'fx/reg.yaml', 3, ?);
INSERT INTO lexeme_pos VALUES ('stemA-x', 1, 'fx-adj', ?);
INSERT INTO lexeme_pos VALUES ('stemA-x', 0, 'fx-noun', ?);
INSERT INTO lexeme_paradigm VALUES ('stemA-x', 'fxp', 'stemA', 'ca', 's1', '[]', 1, ?);
INSERT INTO lexeme_paradigm VALUES ('stemB-x', 'fxp', 'stemB', 'cb', NULL, '[]', 1, ?);
INSERT INTO lexeme_paradigm VALUES ('stemC-x', 'fxq', 'stemC', 'cz', NULL, '[]', 1, ?);
INSERT INTO lexeme_paradigm VALUES ('stemD-x', 'fxp', 'stemD', 'ca', NULL, '[]', 0, ?);
INSERT INTO lexeme_summary VALUES ('stemA-x', 'fxp', 8, 5, 2, '["fx1"]', 'attested', 'stema', ?);
INSERT INTO lexeme_summary VALUES ('stemB-x', 'fxp', 2, 2, 0, '[]', 'absent', NULL, ?);
INSERT INTO lexeme_meaning VALUES ('stemA-x', 0, 'First thing, other', 'register', NULL, NULL, ?);
INSERT INTO lexeme_meaning VALUES ('stemA-x', 1, 'thing', 'recorded', 1, 'fx1', ?);
INSERT INTO lexeme_attestation VALUES ('stemA-x', 'fx1', 'fx-yes', 1, 1, ?);
INSERT INTO lexeme_attestation VALUES ('stemA-x', 'fx2', 'fx-no', 0, 0, ?);
INSERT INTO lexeme_attestation VALUES ('stemA-x', 'fx3', 'fx-yes', 1, 0, ?);
INSERT INTO lexeme_attestation VALUES ('stemB-x', 'fx2', 'fx-yes', 1, 0, ?);
INSERT INTO slot VALUES ('fx_slots', 's-two', 1, 'g-a', ?);
INSERT INTO slot VALUES ('fx_slots', 's-one', 0, 'g-a', ?);
INSERT INTO slot VALUES ('fx_slots', 's-three', 2, 'g-b', ?);
INSERT INTO slot VALUES ('other_slots', 'z-one', 0, 'g-z', ?);
INSERT INTO inflection_class VALUES ('fx/classes.yaml', 'cb', NULL, 'Class b note', ?);
INSERT INTO inflection_class VALUES ('fx/classes.yaml', 'ca', NULL, 'Class a note', ?);
INSERT INTO inflection_class VALUES ('fx/classes.yaml', 'ca', 's1', 'Subtype one note', ?);
INSERT INTO inflection_class VALUES ('fx/classes.yaml', 'cc', NULL, NULL, ?);
INSERT INTO inflection_class VALUES ('fx/other.yaml', 'ca', NULL, 'Another file', ?);
INSERT INTO model_record VALUES ('fx/gen.yaml', 'generation-rules', 'paradigm', NULL, 0, '"fxp"', ?);
INSERT INTO model_record VALUES ('fx/gen.yaml', 'generation-rules', 'namespaces', 'n1', 0, '{"classes": "fx/classes.yaml"}', ?);
INSERT INTO model_record VALUES ('fx/gen.yaml', 'generation-rules', 'namespaces', 'n2', 1, '{"literal": true}', ?);
INSERT INTO model_record VALUES ('fx/genq.yaml', 'generation-rules', 'paradigm', NULL, 0, '"fxq"', ?);
INSERT INTO model_record VALUES ('fx/genq.yaml', 'generation-rules', 'namespaces', 'n1', 0, '{"classes": "fx/other.yaml"}', ?);
INSERT INTO form VALUES (1, 'stemA-x', 's-one', 'fx1', 'stemAka', 'stemA-ka', NULL, 0, 'fxp', 'stemAka', ?);
INSERT INTO form VALUES (2, 'stemA-x', 's-one', 'fx2', 'stemAka', 'stemA-ka', NULL, 0, 'fxp', 'stemAka', ?);
INSERT INTO form VALUES (3, 'stemA-x', 's-two', 'fx1', 'stemAkato', 'stemA-ka-to', NULL, 0, 'fxp', 'stemAkato', ?);
INSERT INTO form VALUES (4, 'stemA-x', 's-two', 'fx2', NULL, NULL, 'ruled `out` here', 0, 'fxp', NULL, ?);
INSERT INTO form VALUES (5, 'stemA-x', 's-three', 'fx1', NULL, NULL, NULL, 0, 'fxp', NULL, ?);
INSERT INTO form VALUES (6, 'stemA-x', 's-three', 'fx2', NULL, NULL, NULL, 0, 'fxp', NULL, ?);
INSERT INTO form VALUES (7, 'stemA-x', 's-one_s-three', 'fx1', 'stemAkazo', NULL, NULL, 0, 'fxp', 'stemAkazo', ?);
INSERT INTO form VALUES (8, 'stemA-x', 'fxv_1', 'fx1', 'stemAv', NULL, NULL, 0, 'fxp', 'stemAv', ?);
INSERT INTO form VALUES (9, 'stemA-x', 'fxv_2', 'fx2', 'stemAw', NULL, NULL, 0, 'fxp', 'stemAw', ?);
INSERT INTO form VALUES (10, 'stemA-x', 's-x', 'fx2', 'stemAx', NULL, NULL, 1, 'fxp', 'stemAx', ?);
INSERT INTO form VALUES (11, 'stemB-x', 's-one', 'fx2', 'stemBka', 'stemB-ka', NULL, 0, 'fxp', 'stemBka', ?);
INSERT INTO form VALUES (12, 'stemB-x', 's-one', 'fx1', 'stemBka', 'stemB-ka', NULL, 0, 'fxp', 'stemBka', ?);
INSERT INTO form VALUES (13, 'stemC-x', 'z-one', 'fx3', 'stemCzz', NULL, NULL, 0, 'fxq', 'stemCzz', ?);
INSERT INTO form VALUES (14, 'stemD-x', 's-one', 'fx1', 'stemDka', NULL, NULL, 0, 'fxp', 'stemDka', ?);
INSERT INTO form VALUES (15, 'stemA-x', 's-placed', 'fx1', 'stemApa', NULL, NULL, 0, 'fxp', 'stemApa', ?);
INSERT INTO form_step VALUES (1, 0, 0, 'r.one', 'ka', 'env-a', ?);
INSERT INTO form_step VALUES (2, 0, 0, 'r.one', 'ka', 'env-a', ?);
INSERT INTO form_step VALUES (3, 0, 1, 'r.two', 'to', NULL, ?);
INSERT INTO form_step VALUES (3, 0, 0, 'r.one', 'ka', 'env-a', ?);
INSERT INTO form_step VALUES (3, 1, 0, 'r.two', 'ta', NULL, ?);
INSERT INTO form_alternant VALUES (3, 0, 'stemAkata', 'stemA-ka-ta', 'stemAkata', ?);
INSERT INTO cell_attestation VALUES (1, 'attested', NULL, 1, NULL, 2, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (2, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (3, 'attested', 'default', 1, 0, 1, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (4, 'impossible', NULL, NULL, NULL, 0, 0, 'ruled `out` here', ?);
INSERT INTO cell_attestation VALUES (5, 'not_predicted', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (6, 'not_predicted', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (7, 'unexamined', 'contested', NULL, NULL, 0, 2, NULL, ?);
INSERT INTO cell_attestation VALUES (8, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (9, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (10, 'unattested', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (11, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (12, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (13, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (14, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_attestation VALUES (15, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);
INSERT INTO cell_utterance VALUES (1, 1, 2, 1, ?);
INSERT INTO cell_utterance VALUES (1, 0, 1, 1, ?);
INSERT INTO cell_utterance VALUES (3, 0, 1, 1, ?);
INSERT INTO speaker VALUES ('sp1', 'Fx Speaker', 'speaker', ?);
INSERT INTO work VALUES ('fxwork', 'Fx Work 1900', ?);
INSERT INTO document VALUES (1, 'corpus/fxrec.md', 'fx-timed', NULL, 1, ?);
INSERT INTO document VALUES (2, 'corpus/fxdoc.md', 'fx-units', 'fxwork', 1, ?);
INSERT INTO utterance VALUES (1, 1, 'sp1', 'fx1', NULL, 0, ?);
INSERT INTO utterance VALUES (2, 2, NULL, 'fx1', NULL, 0, ?);
INSERT INTO token VALUES (1, 0, NULL, 'stemAka', 'stemAka', ?);
INSERT INTO token VALUES (1, 1, NULL, 'fxword', 'fxword', ?);
INSERT INTO token VALUES (2, 0, NULL, 'StemAka', 'stemAka', ?);
INSERT INTO citation VALUES (1, 'a1', 'fxrec', '12.6', 12, 'stemAka  fxword', NULL, 'a first thing', NULL, ?);
INSERT INTO citation VALUES (2, 'a2', 'fxdoc', '3', NULL, 'stemAka again', NULL, 'not this', 'again the thing', ?);
"""

GUIDES = {"citation": {"separator": " · ", "timed": "Rec {source}, {seconds}s", "unit": "{work}, {locator}",
                       "unnamed_work": "a work", "locators": [{"match": r"\d+", "show": "§{0}"}]}}
WORDING = {
    "file": "fx-paradigm.html", "title": "Fx paradigm", "lede": "About it",
    "paradigm": "fxp", "slot_table": "fx_slots", "folder": "fxdata/fxp",
    "labels": {"search": "Find <one>", "all": "Every", "count": "{n} listed", "slot_heading": "Cell",
               "empty": "none", "utterances": "Heard", "steps": "Built", "load_failed": "No {word}",
               "stem": "Base"},
    "groups": {"g-a": "Group A", "g-b": {"heading": "Group B", "collapse": True, "hide_empty": True}},
    "slots": {"s-one": {"label": "One (first) / uno", "gloss": "at {gloss} / by {gloss}"},
              "s-three": {"label": "Three", "gloss": "from {gloss}"}},
    "statuses": {"attested": {"mark": "heard", "note": "It was heard."}, "unexamined": {"note": "Not looked at."},
                 "impossible": "barred"},
    "whys": {"contested": {"mark": "open", "note": "Two lexemes spell it."}},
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
    f.write_text(doc if isinstance(doc, str) else yaml.safe_dump(doc, sort_keys=False, allow_unicode=True),
                 encoding="utf-8")


def render(store: Path, wording: dict | None = None, guides: dict | None = GUIDES, name: str = "fx-page"):
    """(report, the page's text, its data block, a reader of its lexeme files)."""
    put(store, f"render/pages/{name}.yaml", WORDING if wording is None else wording)
    if guides is not None:
        put(store, "render/guides.yaml", guides)
    rep = site.render(store, [paradigm_pages.page(name)])
    out = store / "renderings"
    text = (out / "fx-paradigm.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script type="application/json" id="lkp-data">(.*?)</script>', text, re.S).group(1))

    def lexeme(name: str) -> dict:
        return json.loads((out / data["folder"] / f"{name}.json").read_text(encoding="utf-8"))
    return rep, text, data, lexeme


def cited(text: str, gloss: str, cite: str, other: str = "", lect: str = "", lang: str = "") -> str:
    """A citation block as guide_blocks.Blocks.cited prints it (tests/test_guide_pages.py holds
    a guide page to the same markup). `text` is the line's own HTML."""
    return ('<div class="cited">\n'
            f'<p class="c-text"><code{lang}>{text}</code>' + (f' <span class="c-hist">{other}</span>' if other else "") + "</p>\n"
            + (f'<p class="c-gloss"><em>{gloss}</em></p>\n' if gloss else "")
            + f'<p class="c-cite">{cite}' + (f' <span class="c-lect">{lect}</span>' if lect else "") + "</p>\n</div>")


def hit(word: str) -> str:
    return f'<mark class="c-hit">{word}</mark>'


def playwright() -> bool:
    import shutil
    import subprocess
    return shutil.which("node") is not None and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


def drawn(store: Path, file: str, steps: list[dict]) -> dict:
    """What tests/js/cited_browser.js saw of the citation blocks a page's script drew."""
    import subprocess
    done = subprocess.run(["node", str(ROOT / "tests/js/cited_browser.js"), str(store / "renderings"), file,
                           json.dumps(steps)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got.pop("errors") == []
    return got


def own_rules(css: str) -> list[str]:
    """The selectors of a page's own stylesheet that name the citation block or a part of it."""
    return [sel for sel in re.findall(r"([^{}]+)\{", re.sub(r"/\*.*?\*/", "", css, flags=re.S))
            if re.search(r"\.cited\b|\.c-(text|gloss|cite|hist|lect|note|hit)\b|\bblockquote\b", sel)]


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


def test_lexemes_listed_in_register_order(store):
    """@AC-page_paradigm_pages-1. Built lexemes of the paradigm, in the register's order."""
    rep, _, data, _ = render(store)
    assert [row[:4] for row in data["lex"]] == [
        ["stemA-x", "stemA", "First thing, other", "ca"], ["stemB-x", "stemB", "second thing", "cb"]]
    assert rep.counts["fx-page"]["lexemes"] == 2
    assert [row[4] for row in data["lex"]] == [[0], [1]]        # the lects each is claimed in


def test_files_in_an_owned_folder(store):
    """@AC-page_paradigm_pages-2. One file per lexeme; a stale file in the folder is removed."""
    stale = store / "renderings/fxdata/fxp/stemZ-x.json"
    stale.parent.mkdir(parents=True)
    stale.write_text("{}", encoding="utf-8")
    rep, _, data, _ = render(store)
    assert data["folder"] == "fxdata/fxp/"
    assert rep.more["fx-page"] == ["fxdata/fxp/stemA-x.json", "fxdata/fxp/stemB-x.json"]
    assert rep.removed == ["fxdata/fxp/stemZ-x.json"] and not stale.exists()


def test_slots_follow_the_slot_table(store):
    """@AC-page_paradigm_pages-3. Groups and slots in the table's order, worded by the store."""
    rep, _, data, _ = render(store)
    assert data["groups"][:2] == [["g-a", "Group A", 0, 0], ["g-b", "Group B", 1, 1]]
    assert data["slots"][:3] == [["s-one", "One (first) / uno", "at {gloss} / by {gloss}", 0],
                                 ["s-two", "s-two", "", 0], ["s-three", "Three", "from {gloss}", 1]]
    assert rep.counts["fx-page"]["slots with no label"] == 6      # s-two and five the table lacks
    assert rep.counts["fx-page"]["groups with no heading"] == 1


def test_slot_outside_the_table_is_placed_by_the_wording(store):
    """@AC-page_paradigm_pages-4. A composed label and gloss, the compose group, and a slot placed by name."""
    how = {"group": "g-b", "separator": "_", "join": " + ", "cut": [" (", " / "], "alternatives": " / ",
           "fallback": "{gloss} [{label}]"}
    slots = {**WORDING["slots"], "s-placed": {"label": "Placed", "group": "g-a"},
             "s-two": "Two", "s-x": {"group": "g-z"}}
    _, _, data, _ = render(store, worded(compose=how, slots=slots, other_group="g-rest", hide_slots=["fxv_*"]))
    by_name = {s[0]: s for s in data["slots"]}
    groups = [g[0] for g in data["groups"]]
    assert by_name["s-one_s-three"][1:3] == ["One + Three", "from at {gloss}"]
    assert groups[by_name["s-one_s-three"][3]] == "g-b"
    assert [s[0] for s in data["slots"]] == ["s-one", "s-two", "s-placed", "s-three", "s-one_s-three", "s-x"]
    assert by_name["s-two"][1] == "Two"
    assert groups[by_name["s-x"][3]] == "g-z"
    # no slot of its own gloss to set the first inside: the fallback names the suffix
    slots = {"s-one": {"label": "One"}, "s-three": {"label": "Three (x)"}}
    _, _, data, _ = render(store, worded(compose={"fallback": "{gloss} [{label}]", "cut": [" ("]}, slots=slots))
    by_name = {s[0]: s for s in data["slots"]}
    assert by_name["s-one_s-three"][1:3] == ["One + Three", "{gloss} [One] [Three]"]
    assert [g[0] for g in data["groups"]][by_name["s-one_s-three"][3]] == ""
    # a group sorted by label, and a slot whose name joins nothing the wording labels
    _, _, data, _ = render(store, worded(compose={"group": "g-a"}, groups={"g-a": {"heading": "A", "sort": "label"}},
                                         slots={"s-one": "Zed", "s-three": "Three", "s-two": "Alpha"}))
    assert [s[1] for s in data["slots"] if s[3] == 0] == ["Alpha", "Zed", "Zed + Three"]
    assert [s[1] for s in data["slots"] if s[0] in ("s-x", "s-placed")] == ["s-placed", "s-x"]


def test_hidden_slots_are_left_out(store):
    """@AC-page_paradigm_pages-5. Slots the wording hides are in no data, no file and no count."""
    rep, _, data, lexeme = render(store, worded(hide_slots=["fxv_*", "s-two"]))
    names = [s[0] for s in data["slots"]]
    assert "fxv_1" not in names and "fxv_2" not in names and "s-two" not in names
    assert not {"fxv_1", "fxv_2", "s-two"} & set(lexeme("stemA-x")["c"])
    assert rep.counts["fx-page"]["cells"] == 9


def test_columns_are_the_paradigms_lects(tmp_path):
    """@AC-page_paradigm_pages-6. Lects with forms, in the lect table's order, under its names."""
    store = build(tmp_path, "INSERT INTO form VALUES (20, 'stemB-x', 's-two', 'fx9', 'stemBq', NULL, NULL, 0, 'fxp', 'stemBq', ?);\n"
                            "INSERT INTO cell_attestation VALUES (20, 'unexamined', NULL, NULL, NULL, 0, 0, NULL, ?);\n")
    _, _, data, lexeme = render(store, worded(lect_codes={"fx1": "F1"}, lect_column="{name} [{code}]"))
    assert data["lects"] == [["fx1", "Lect One", "F1", "Lect One [F1]"], ["fx2", "Lect Two", "fx2", "Lect Two [fx2]"],
                             ["fx9", "fx9", "fx9", "fx9 [fx9]"]]
    assert lexeme("stemB-x")["c"]["s-two"] == [None, None, 1]
    _, _, data, _ = render(store)
    assert data["lects"][0] == ["fx1", "Lect One", "fx1", "Lect One"]


def test_equal_builds_are_stored_once(store):
    """@AC-page_paradigm_pages-7. Two lects built alike share one build, written with its segments."""
    _, _, _, lexeme = render(store)
    f = lexeme("stemA-x")
    one = f["c"]["s-one"]
    assert one[0][0] == one[1] == 0
    assert f["b"][0][0] == "stemA-ka" and [b[0] for b in f["b"]].count("stemA-ka") == 1
    assert f["b"][f["c"]["s-one_s-three"][0][0]] == ["stemAkazo"]       # no segmented form: the surface


def test_cells_carry_what_the_record_says(store):
    """@AC-page_paradigm_pages-8. Status, why, reason and counts; the commonest state is bare."""
    rep, _, data, lexeme = render(store)
    ids = [s[0] for s in data["statuses"]]
    assert ids == ["attested", "unexamined", "impossible", "not_predicted", "unattested"]
    assert data["statuses"][0] == ["attested", "heard", "It was heard."]
    assert data["statuses"][2] == ["impossible", "barred", ""]
    assert data["dflt"] == [ids.index("unexamined"), ids.index("not_predicted")]
    assert data["whys"] == {"contested": ["open", "Two lexemes spell it."], "default": ["", ""]}
    assert rep.counts["fx-page"]["statuses with no wording"] == 2
    assert rep.counts["fx-page"]["whys with no wording"] == 1
    c = lexeme("stemA-x")["c"]
    assert c["s-one"][0][1]["s"] == 0 and c["s-one"][0][1]["n"] == 2
    assert c["s-one"][1] == 0                                        # unexamined, built: no mark
    assert c["s-two"][1] == [-1, {"s": ids.index("impossible"), "r": "ruled out here"}]
    assert c["s-three"] == 0                                         # not predicted in every lect
    assert c["s-one_s-three"][0][1] == {"w": "contested", "e": 2}
    assert c["s-x"][1][1] == {"s": ids.index("unattested"), "x": 1}
    assert c["s-x"][0] is None                                       # no cell in that lect
    assert rep.counts["fx-page"]["cells: attested"] == 2 and rep.counts["fx-page"]["cells"] == 13


def test_recorded_cell_opens_to_its_utterances(store):
    """@AC-page_paradigm_pages-9. Text, translation and the kit's one citation line, names behind the reveal."""
    _, text, _, lexeme = render(store)
    f = lexeme("stemA-x")
    heard = f["c"]["s-one"][0][1]["u"]
    assert [f["u"][i] for i in heard] == [
        cited(hit("stemAka") + " fxword", "a first thing", "Fx Speaker · Rec fxrec, 12s"),
        cited("stemAka again", "again the thing", "Fx Work 1900, §3")]
    for part in ("citation_line", "place", "locator", "work_name", "unit", "cited", "accepts"):   # the guide pages' own
        assert getattr(paradigm_pages.Lines, part) is getattr(guide_blocks.Blocks, part)
    assert "sn-toggle" not in text
    hide = {**GUIDES, "speakers": {"hide": True, "default": "a speaker", "switch": "Show names", "reveal": "Show"}}
    _, text, _, lexeme = render(store, guides=hide)
    f = lexeme("stemA-x")
    block = f["u"][f["c"]["s-one"][0][1]["u"][0]]
    assert '<span class="sn-hidden">a speaker</span><span class="sn-shown">Fx Speaker</span>' in block
    assert " · Rec fxrec, 12s</p>" in block and 'class="sn-toggle"' in text


def test_built_cell_opens_to_its_steps(store):
    """@AC-page_paradigm_pages-10. Steps in order with rule, shape and environment; alternants; the recorded shape."""
    _, _, data, lexeme = render(store, worded(rule_labels={"r.two": "Rule two"}))
    f = lexeme("stemA-x")
    b, mark = f["c"]["s-two"][0]
    form, steps, alts = f["b"][b]
    assert form == "stemA-ka-to"
    assert [[data["rules"][s[0]], s[1]] + [data["envs"][e] for e in s[2:]] for s in steps] == [
        ["r.one", "ka", "env-a"], ["Rule two", "to"]]
    assert [(a[0], [[data["rules"][s[0]], s[1]] for s in a[1]]) for a in alts] == [
        ("stemA-ka-ta", [["Rule two", "ta"]])]
    assert mark["a"] == 0 and mark["w"] == "default"


def test_lexeme_file_says_what_the_tables_hold(store):
    """@AC-page_paradigm_pages-11. Stem, parts of speech, summary, meanings, claims and evidence."""
    w = worded(evidence={"absent": {"badge": "none", "heading": "Nothing heard", "text": "All built."}},
               bases={"register": "the list"}, claims={"fx-yes": "claimed"}, gloss_cut=",;", gloss_lower=True,
               columns="claimed")
    _, _, data, lexeme = render(store, w)
    f = lexeme("stemA-x")
    assert f["st"] == "stemA" and f["p"] == ["fx-noun", "fx-adj"] and f["s"] == [8, 5, 2, "stema"]
    assert f["sg"] == "first thing"
    assert [m[:3] for m in f["m"]] == [["First thing, other", "register", None], ["thing", "recorded", 0]]
    assert f["m"][0][3] is None                                 # and the utterance a recorded meaning rests on
    assert f["u"][f["m"][1][3]] == cited("stemAka fxword", "a first thing", "Fx Speaker · Rec fxrec, 12s")
    assert f["l"] == [[0, "claimed", 1], [1, "fx-no", 0]]
    assert f["cols"] == [0] and lexeme("stemB-x")["cols"] == [1]
    assert data["evidence"] == {"absent": ["none", "Nothing heard", "All built."]}
    assert data["bases"] == {"register": "the list"}
    assert [row[5] for row in data["lex"]] == ["", "absent"]
    assert lexeme("stemB-x")["sg"] == "second thing"
    _, _, _, lexeme = render(store)
    assert lexeme("stemA-x")["sg"] == "First thing, other" and "cols" not in lexeme("stemA-x")


def test_classes_are_named_from_the_table_and_the_wording(store):
    """@AC-page_paradigm_pages-12. Class order and descriptions from the paradigm's class file; labels by pattern."""
    w = worded(class_labels={"ca": "A"}, class_pattern="{class}-kind", subtype_pattern="({subtype} sort)")
    _, _, data, lexeme = render(store, w)
    assert data["classes"] == [["cb", "cb"], ["ca", "A"]]
    assert lexeme("stemA-x")["k"] == "A-kind (s1 sort)"
    assert lexeme("stemA-x")["kn"] == ["Class a note", "Subtype one note"]
    assert lexeme("stemB-x")["k"] == "cb-kind" and lexeme("stemB-x")["kn"] == ["Class b note"]
    _, _, _, lexeme = render(store, worded(subtype_pattern="({subtype})", subtype_skip=["s1"]))
    assert lexeme("stemA-x")["k"] == "ca"


def test_legend_counts_cells_by_status(store):
    """@AC-page_paradigm_pages-13. The totals sentence over the cells shown, and the legend, intro and noscript text."""
    w = worded(totals="{attested} of {cells} heard ({attested_pct}); {unexamined_noted} open, {unexamined_plain} "
                      "plain; {lexemes} lexemes; {fx_other}",
               legend=["How to <read> it", "Second"], intro="Choose one", noscript=["Needs a script"])
    _, text, _, _ = render(store, w)
    assert '<p class="lkp-totals">2 of 13 heard (15.4%); 1 open, 6 plain; 2 lexemes; {fx_other}</p>' in text
    assert "<p>How to &lt;read&gt; it</p>\n<p>Second</p>" in text
    assert '<div class="lkp-main" id="lkp-main" aria-live="polite">\n<p>Choose one</p>' in text
    assert "<noscript><p>Needs a script</p>\n</noscript>" in text
    _, text, _, _ = render(store)
    assert '<section class="lkp-legend">' not in text and "<noscript>" not in text


@pytest.mark.parametrize("change, needle", [
    ({"paradigm": None}, "page fx-page: its wording needs 'paradigm'"),
    ({"slot_table": None}, "page fx-page: its wording needs 'slot_table'"),
    ({"folder": " "}, "page fx-page: its wording needs 'folder'"),
    ({"labels": {"search": "Find"}}, "page fx-page: its wording needs 'labels: all'"),
    ({"labels": None}, "page fx-page: its wording needs 'labels: search'"),
])
def test_missing_wording_stops_the_render(store, change, needle):
    """@AC-page_paradigm_pages-14. A missing key is an error naming the page and the key."""
    with pytest.raises(site.RenderError, match=re.escape(needle)):
        render(store, worded(**change))


def test_unsafe_ids_get_safe_file_names(tmp_path):
    """@AC-page_paradigm_pages-15. Ids that differ by case or hold a refused character each get a file."""
    extra = ""
    for n, lid in enumerate(("fx:Stem", "fx:stem")):
        extra += (f"INSERT INTO lexeme VALUES ('{lid}', 'stemE', NULL, 'fx/reg.yaml', {5 + n}, ?);\n"
                  f"INSERT INTO lexeme_paradigm VALUES ('{lid}', 'fxp', NULL, NULL, NULL, '[]', 1, ?);\n")
    store = build(tmp_path, extra)
    rep, _, data, lexeme = render(store)
    rows = {row[0]: row for row in data["lex"]}
    assert rows["fx:Stem"][6] == "fx~3a.~53.tem" and rows["fx:stem"][6] == "fx~3a.stem"
    assert len(rows["stemA-x"]) == 6
    assert rows["fx:Stem"][3] == "" and rows["fx:Stem"][2] == ""
    assert lexeme("fx~3a.~53.tem") == {"b": [], "c": {}} == lexeme("fx~3a.stem")
    names = [Path(f).name for f in rep.more["fx-page"]]
    assert len({n.lower() for n in names}) == len(names) == 4
    assert paradigm_pages.file_name("stemA-x", True) == "stem~41.-x" and paradigm_pages.file_name("fx-1_B") == "fx-1_B"


def test_wording_reaches_the_script_as_data(store):
    """@AC-page_paradigm_pages-16. Labels are in the data block beside the kit's script and style."""
    _, text, data, _ = render(store, worded(title="Fx </script> paradigm"))
    assert data["w"]["search"] == "Find <one>" and data["w"]["count"] == "{n} listed"
    assert data["w"]["stem"] == "Base" and data["recorded"] == "attested"
    block = re.search(r'id="lkp-data">(.*?)</script>', text, re.S).group(1)
    assert "<" not in block and "Find \\u003cone>" in block
    assert 'placeholder="Find &lt;one&gt;"' in text
    assert (paradigm_pages.ASSETS / "paradigm_page.js").read_text(encoding="utf-8") in text
    assert (paradigm_pages.ASSETS / "paradigm_page.css").read_text(encoding="utf-8") in text
    assert guide_blocks.cited_css() in text
    assert "<h1>Fx &lt;/script&gt; paradigm</h1>" in text


def test_script_and_style_hold_no_words():
    """@AC-page_paradigm_pages-16. Outside its comments, the script has no text of its own to show."""
    js = (paradigm_pages.ASSETS / "paradigm_page.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    shown = [s for s in re.findall(r'"((?:[^"\\]|\\.)*)"', code) if " " in s.strip() and re.search(r"[A-Za-z]{3}", s)]
    assert [s for s in shown if not s.startswith(("lkp-", "use strict"))] == []


def test_a_further_paradigm_needs_only_wording(store):
    """@AC-page_paradigm_pages-17. A wording file that says it is a paradigm page is a page."""
    put(store, "render/pages/fx-third.yaml", {**WORDING, "kind": "paradigm", "file": "fx-third.html"})
    put(store, "render/pages/fx-other.yaml", {"file": "fx-other.html", "title": "Other"})
    put(store, "render/pages/fx-bad.yaml", "file: [\n")
    put(store, "render/guides.yaml", GUIDES)
    found = paradigm_pages.pages(store)
    assert [p.name for p in found] == ["fx-third"] and all(isinstance(p, Page) for p in found)
    rep = site.render(store, found)
    assert rep.written == [("fx-third", "fx-third.html")]
    assert [p.name for p in paradigm_pages.PAGES] == list(paradigm_pages.NAMES)


def test_no_citation_wording_is_needed_until_something_is_cited(tmp_path):
    """@AC-page_paradigm_pages-18. Nothing attested: no guide configuration is read. Attested: it is needed."""
    quiet = ("DELETE FROM cell_utterance;\nUPDATE lexeme_meaning SET utterance_id = NULL;\n"
             "UPDATE cell_attestation SET status = 'unexamined', why = NULL, reason = NULL;\n"
             "UPDATE form SET surface = 'stemAq', reason = NULL WHERE surface IS NULL;\n")
    store = build(tmp_path / "a", quiet)
    rep, text, data, lexeme = render(store, guides=None)
    assert rep.written == [("fx-page", "fx-paradigm.html")] and "sn-toggle" not in text
    assert data["dflt"] == [1, -1] and '"u":' not in json.dumps(lexeme("stemA-x")["c"])
    loud = build(tmp_path / "b")
    with pytest.raises(site.RenderError, match="render/guides.yaml: citation needs 'timed'"):
        render(loud, guides=None)


# ── what the model says of a lexeme beside its cells ──

def rec(file: str, section: str, key: str | None, ord_: int, value: object) -> str:
    return (f"INSERT INTO model_record VALUES ('{file}', 'fx-format', '{section}', "
            f"{'NULL' if key is None else repr(key)}, {ord_}, '{json.dumps(value)}', ?);\n")


def row(file: str, section: str, head: str, ord_: int, value: object) -> str:
    return f"INSERT INTO rule_row VALUES (NULL, '{file}', '{section}', '{head}', {ord_}, '{json.dumps(value)}', ?);\n"


SUB = ("INSERT INTO lexeme_property VALUES ('stemA-x', 'fx-sub', 0, 'sub-one', ?);\n"
       "INSERT INTO lexeme_property VALUES ('stemB-x', 'fx-sub', 0, 'sub-zed', ?);\n"
       "INSERT INTO lexeme_property VALUES ('stemC-x', 'fx-sub', 0, 'sub-two', ?);\n"
       + rec("fx/sub.yaml", "described", "sub-two", 0, "Second kind")
       + rec("fx/sub.yaml", "described", "sub-one", 1, "First kind")
       + rec("fx/facts.yaml", "kinds", "sub-one", 0, {"fx_marks": True, "fx_other": "odd"})
       + rec("fx/facts.yaml", "kinds", "sub-zed", 1, {"fx_other": 3})
       + rec("fx/facts.yaml", "kinds", "sub-bad", 2, "not a mapping"))
SUB_NOTES = {"subclass": {"property": "fx-sub", "descriptions": {"file": "fx/sub.yaml", "section": "described"}}}
LABELLED = {**WORDING["labels"], "subclass": "Kind:", "subclass_filter": "Kind"}


def test_subclass_is_a_badge_and_a_filter(tmp_path):
    """@AC-page_paradigm_pages-19. The property's value on the row and in the file; the described subclasses."""
    store = build(tmp_path, SUB)
    rep, _, data, lexeme = render(store, worded(notes=SUB_NOTES, labels=LABELLED))
    rows = {r[0]: r for r in data["lex"]}
    assert rows["stemA-x"][6:] == ["", "sub-one", 0] and rows["stemB-x"][7] == "sub-zed"
    assert data["subs"] == [["sub-one", "First kind"], ["sub-zed", ""]]
    assert lexeme("stemA-x")["sc"] == "sub-one" and data["w"]["subclass_filter"] == "Kind"
    with pytest.raises(site.RenderError, match="page fx-page: its wording needs 'labels: subclass'"):
        render(store, worded(notes=SUB_NOTES))
    _, _, data, lexeme = render(store)                    # no notes: nothing of them goes out
    assert "subs" not in data and "sc" not in lexeme("stemA-x") and len(data["lex"][0]) == 6


def test_subclass_facts_in_the_wordings_words(tmp_path):
    """@AC-page_paradigm_pages-20. A field of the subclass's record under a label, its value worded."""
    store = build(tmp_path, SUB)
    facts = {"record": {"file": "fx/facts.yaml", "section": "kinds"},
             "show": [{"field": "fx_marks", "label": "Marks:", "values": {True: "It is marked.", "false": "Not."}},
                      {"field": "fx_other", "label": "Other:", "values": {"odd": "Odd one."}}, "not a mapping"]}
    notes = {"subclass": {**SUB_NOTES["subclass"], "facts": facts}}
    rep, _, _, lexeme = render(store, worded(notes=notes, labels=LABELLED))
    assert lexeme("stemA-x")["fa"] == [["Marks:", "It is marked."], ["Other:", "Odd one."]]
    assert lexeme("stemB-x")["fa"] == [["Other:", "3"]]
    assert rep.counts["fx-page"]["subclass facts with no wording"] == 1


PAIRS = (rec("fx/pairs.yaml", "pairs", None, 0, {"kind": "fx-type", "how": "fx-mech", "sure": "fx-maybe",
                                                 "of": [{"head": "stemA"}, {"head": "stemB"}, {"head": "stemQ"},
                                                        {"nohead": 1}, "text"]})
         + rec("fx/pairs.yaml", "pairs", None, 1, {"kind": "fx-bare", "how": "fx-quiet", "sure": "fx-sure",
                                                   "of": [{"head": "stemA"}, {"head": "stemB"}]})
         + rec("fx/pairs.yaml", "pairs", None, 2, "not a mapping")
         + "INSERT INTO lexeme VALUES ('stemE-x', 'stemE', 'fifth', 'fx/reg.yaml', 5, ?);\n"
         + "INSERT INTO lexeme_paradigm VALUES ('stemE-x', 'fxp', 'stemE', 'ca', NULL, '[]', 1, ?);\n"
         + row("fx/own.yaml", "words", "stemE", 0, {"fx_pair": "stemF (other)"})
         + row("fx/own.yaml", "words", "stemA", 1, {"fx_pair": "never shown"})
         + row("fx/own.yaml", "words", "stemB", 2, ["not a mapping"]))
PAIR_NOTES = {"pairs": {"records": {"file": "fx/pairs.yaml", "section": "pairs"}, "members": "of", "member": "head",
                        "type": "kind", "mechanism": "how", "confidence": "sure",
                        "types": {"fx-type": "A type of pair"}, "mechanisms": {"fx-mech": "by a suffix"},
                        "mechanism_skip": ["fx-quiet"], "flags": {"fx-maybe": "unsure"},
                        "fallback": {"rows": {"file": "fx/own.yaml", "section": "words"}, "field": "fx_pair"}}}


def test_pairs_come_from_the_pairing_records(tmp_path):
    """@AC-page_paradigm_pages-21. Type, members, mechanism and flag in the wording's words; the fallback text."""
    store = build(tmp_path, PAIRS)
    rep, _, _, lexeme = render(store, worded(notes=PAIR_NOTES))
    assert lexeme("stemA-x")["pr"] == [
        ["A type of pair", "unsure", [["stemB-x", "stemB", "second thing"], [None, "stemQ", ""]], "by a suffix"],
        ["fx-bare", "", [["stemB-x", "stemB", "second thing"]], ""]]
    assert lexeme("stemB-x")["pr"][0][2][0] == ["stemA-x", "stemA", "First thing, other"]
    assert lexeme("stemE-x")["pr"] == [["", "", [[None, "stemF (other)", ""]], ""]]
    assert rep.counts["fx-page"]["pair types with no wording"] == 1
    bare = {"pairs": {**PAIR_NOTES["pairs"], "fallback": None}}
    _, _, _, lexeme = render(store, worded(notes=bare))
    assert "pr" not in lexeme("stemE-x")


EXC = (row("fx/exc.yaml", "listed", "stemA", 0, {"marks": ["fx-odd", "fx-plain"]})
       + row("fx/exc.yaml", "listed", "stemB", 1, {"other": 1})
       + rec("fx/exc.yaml", "described", "fx-odd", 0, "An odd `one`"))


def test_exceptions_are_marked(tmp_path):
    """@AC-page_paradigm_pages-22. The row is flagged, the file holds each label's description or the label."""
    store = build(tmp_path, EXC)
    notes = {"exceptions": {"rows": {"file": "fx/exc.yaml", "section": "listed"}, "labels": "marks",
                            "descriptions": {"file": "fx/exc.yaml", "section": "described"}, "mark": "[!]"}}
    _, _, data, lexeme = render(store, worded(notes=notes))
    rows = {r[0]: r for r in data["lex"]}
    assert rows["stemA-x"][6:] == ["", "", 1] and len(rows["stemB-x"]) == 6
    assert lexeme("stemA-x")["x"] == ["An odd `one`", "fx-plain"] and "x" not in lexeme("stemB-x")
    assert data["xmark"] == "[!]"


def test_merged_lexemes_are_named(tmp_path):
    """@AC-page_paradigm_pages-23. A merged lexeme still in the register by headword and gloss; one no table names is left out."""
    store = build(tmp_path, "INSERT INTO lexeme_property VALUES ('stemA-x', 'fx-from', 1, 'stemGone-x', ?);\n"
                            "INSERT INTO lexeme_property VALUES ('stemA-x', 'fx-from', 0, 'stemC-x', ?);\n"
                            "INSERT INTO lexeme_property VALUES ('stemA-x', 'fx-from', 2, NULL, ?);\n"
                            "INSERT INTO lexeme_property VALUES ('stemB-x', 'fx-from', 0, 'stemLost-x', ?);\n")
    notes = {"merged": {"property": "fx-from"}}
    rep, _, _, lexeme = render(store, worded(notes=notes, labels={**WORDING["labels"], "merged": "Also {items}"}))
    assert lexeme("stemA-x")["mg"] == [["stemC", "third"]] and "mg" not in lexeme("stemB-x")
    assert rep.counts["fx-page"]["merged lexemes no table names"] == 2
    with pytest.raises(site.RenderError, match="labels: merged"):
        render(store, worded(notes=notes))


def closed(family: str, ord_: int, cells: list) -> str:
    out = f"INSERT INTO closed_paradigm VALUES ('fx/closed.yaml', 'fx-table', '{family}', {ord_}, 'st-', 'A `note`', ?);\n"
    for n, (cell, by) in enumerate(cells):
        out += (f"INSERT INTO closed_paradigm_cell VALUES ('fx/closed.yaml', 'fx-table', '{family}', '{cell}', {n}, "
                f"{'NULL' if by is None else repr(by)}, "
                f"{'NULL' if by else repr(json.dumps({'note': 'Expected `x`'}))}, ?);\n")
    return out


def test_closed_table_of_a_lexeme_that_fills_a_cell(tmp_path):
    """@AC-page_paradigm_pages-24. The family's cells in order, each naming its lexeme; an empty cell is empty."""
    store = build(tmp_path, closed("fx-fam", 0, [("c-one", "stemA-x"), ("c-two", "stemB-x"), ("c-three", "stemC-x"),
                                                 ("c-four", None), ("c-five", "stemGone-x")])
                  + closed("fx-zed", 1, [("c-one", "stemZ-x")]))
    notes = {"closed": {"table": {"file": "fx/closed.yaml", "section": "fx-table"},
                        "cells": {"c-one": {"label": "One", "gloss": "the one"}, "c-two": "Two",
                                  "c-three": "Three", "c-four": "Four"}}}
    labels = {**WORDING["labels"], "closed_heading": "Table of {family}"}
    rep, _, _, lexeme = render(store, worded(notes=notes, labels=labels))
    t = lexeme("stemA-x")["pd"]
    assert (t["f"], t["st"], t["n"]) == ("fx-fam", "st-", "A note")
    assert t["c"] == [["One", "the one", "", "stemA", "First thing, other", [0], 2, "stemA-x"],
                      ["Two", "", "", "stemB", "second thing", [1], 1, "stemB-x"],
                      ["Three", "", "", "stemC", "third", [], 0, "stemC-x"], ["Four", "", "Expected x"],
                      ["c-five", "", ""]]
    assert lexeme("stemB-x")["pd"]["c"][1][6] == 2 and lexeme("stemB-x")["pd"]["c"][0][6] == 1
    assert rep.counts["fx-page"]["closed cells with no label"] == 2       # c-five, for each of the two lexemes
    with pytest.raises(site.RenderError, match="labels: closed_heading"):
        render(store, worded(notes=notes))
    _, _, _, lexeme = render(build(tmp_path / "none"), worded(notes=notes, labels=labels))
    assert "pd" not in lexeme("stemA-x")


def test_working_notes_of_a_closed_table_stay_off_the_page(tmp_path):
    """@AC-page_paradigm_pages-29. A note the store's internal patterns find is held back and counted."""
    sql = (closed("fx-fam", 0, [("c-one", "stemA-x"), ("c-four", None)])
           + closed("fx-two", 1, [("c-one", "stemB-x"), ("c-four", None)])
           + "UPDATE closed_paradigm SET note = 'See fx-notes/a.md part 1' WHERE family = 'fx-fam';\n"
           + "UPDATE closed_paradigm_cell SET data = '{\"note\": \"As fx-notes/b.md says\"}'"
             " WHERE family = 'fx-two' AND cell = 'c-four';\n")
    store = build(tmp_path, sql)
    conf = {"table": {"file": "fx/closed.yaml", "section": "fx-table"}, "cells": {"c-one": "One", "c-four": "Four"}}
    labels = {**WORDING["labels"], "closed_heading": "Table of {family}"}
    rep, _, _, lexeme = render(store, worded(notes={"closed": {**conf, "internal": [r"fx-notes/\S+\.md"]}}, labels=labels))
    a, b = lexeme("stemA-x")["pd"], lexeme("stemB-x")["pd"]
    assert (a["n"], a["c"][1][2]) == ("", "Expected x") and (b["n"], b["c"][1][2]) == ("A note", "")
    assert rep.counts["fx-page"]["closed table notes held back as internal"] == 2
    rep, _, _, lexeme = render(store, worded(notes={"closed": conf}, labels=labels))
    assert lexeme("stemA-x")["pd"]["n"] == "See fx-notes/a.md part 1"
    assert "closed table notes held back as internal" not in rep.counts["fx-page"]
    with pytest.raises(site.RenderError, match="fx-page: notes: closed: internal"):
        render(store, worded(notes={"closed": {**conf, "internal": ["("]}}, labels=labels))


def test_a_lect_that_departs_is_flagged(tmp_path):
    """@AC-page_paradigm_pages-25. The named lect's cell where its form differs from another column's."""
    store = build(tmp_path, "UPDATE form SET surface = 'stemAki', segmented = 'stemA-ki' WHERE id = 2;\n"
                            "UPDATE form SET surface = 'stemBko' WHERE id = 12;\n")
    notes = {"differs": {"lect": "fx1", "note": "Lect One departs."}}
    _, _, data, lexeme = render(store, worded(notes=notes))
    cells = lexeme("stemA-x")["c"]
    assert cells["s-one"][0][1]["d"] == 1 and isinstance(cells["s-one"][1], int)
    assert '"d"' not in json.dumps(cells["s-two"]) and data["differs"] == [0, "Lect One departs."]
    assert lexeme("stemB-x")["c"]["s-one"][0] == [0, {"d": 1}]           # a cell with no other mark
    # stemB-x is claimed in fx2 alone: with its own columns the fx1 cell is compared with nothing
    _, _, _, lexeme = render(store, worded(notes=notes, columns="claimed"))
    assert lexeme("stemB-x")["c"]["s-one"][0] == 0
    _, _, data, _ = render(store, worded(notes={"differs": {"lect": "fx-none"}}))
    assert "differs" not in data


def test_both_spellings_of_a_form(store):
    """@AC-page_paradigm_pages-26. With the switch's label a build carries the segmented and the plain form."""
    _, _, data, lexeme = render(store, worded(labels={**WORDING["labels"], "hyphens": "Show marks"}))
    f = lexeme("stemA-x")
    forms = [b[0] for b in f["b"]]
    assert ["stemA-ka", "stemAka"] in forms and "stemAkazo" in forms        # one spelling where they agree
    assert [a[0] for b in f["b"] if len(b) > 2 for a in b[2]] == [["stemA-ka-ta", "stemAkata"]]
    assert data["w"]["hyphens"] == "Show marks"
    _, _, _, lexeme = render(store)
    assert "stemA-ka" in [b[0] for b in lexeme("stemA-x")["b"]]


def test_cited_word_is_placed_in_its_utterance(store):
    """@AC-page_paradigm_pages-27. Where the token stands in the utterance's text; none where it isn't as written."""
    _, _, _, lexeme = render(store)
    f = lexeme("stemA-x")
    first, second = (f["u"][i] for i in f["c"]["s-one"][0][1]["u"])
    assert f'<code>{hit("stemAka")} fxword</code>' in first
    assert "<code>stemAka again</code>" in second            # written StemAka, and the text has stemAka
    assert paradigm_pages.places is guide_blocks.places


class FakeTagger:
    """The site's word marking, as far as a page asks it."""
    default, langs = "und-x-fx", {"fx1": "und-x-fx1"}

    def __init__(self):
        from collections import Counter
        self.counts, self.forms = Counter(), set()

    def entries(self, text: str) -> str | None:
        return None if "zo" in text else text.replace("-", "").replace("A", "·A")

    def page(self, rel: str, html: str) -> str:
        return html

    def files(self) -> dict:
        return {}


def test_drawn_forms_carry_the_sites_marks(store, monkeypatch):
    """@AC-page_paradigm_pages-28. Each form's syllables and each lect's language tag, where words are marked."""
    from lectkit import sound, words
    monkeypatch.setattr(words.Tagger, "open", classmethod(lambda cls, con, store: FakeTagger()))
    monkeypatch.setattr(sound, "files", lambda con, store: {})
    rep, text, data, lexeme = render(store)
    f = lexeme("stemA-x")
    assert ["stemA-ka", "", "stem·Aka"] in [b[0] for b in f["b"]] and "stemAkazo" in [b[0] for b in f["b"]]
    assert f["hs"] == "stem·A" and data["langs"] == ["und-x-fx", "und-x-fx1", "und-x-fx"]
    assert f'<div class="lkp" {paradigm_pages.DRAWN}>' in text and paradigm_pages.DRAWN == sound.DRAWN
    assert rep.counts["fx-page"]["forms marked for the script"] > 0
    monkeypatch.undo()
    _, text, data, lexeme = render(store)
    assert '<div class="lkp">' in text and "langs" not in data and "hs" not in lexeme("stemA-x")


# ── a recorded unit is the guides' citation block, held to the citing-block checks ──

# char(63) is the doubt mark: the fixture binds a value at every question mark a statement writes out
DOUBT = ("UPDATE citation SET text = 'stemAka ' || char(63) || 'fxword', historical_text = 'stemakah fxvord',"
         " project_gloss = 'A <first> thing' || char(63) WHERE utterance_id = 1;\n")
LECTED = {**GUIDES, "lect_label": {"codes": {"fx1": "<One>"}, "wrap": "[{label}]"}}
WAYS = {"citing": {"fx-quote": None}, "cite_by": [{"source": "reel", "time": "at"}, {"source": "doc", "locator": "unit"}]}


def test_a_recorded_unit_is_the_guides_citation_block(tmp_path):
    """@AC-page_paradigm_pages-30. A cell's utterance and a meaning's are the block a guide shows: the doubt mark as written, the other spelling, the project gloss, the citation line and the lect's label; the cited word marked in it; the one rule set on the page."""
    store = build(tmp_path, DOUBT)
    put(store, ".lectkit/guides.yaml", WAYS)
    _, text, _, lexeme = render(store, guides=LECTED)
    f = lexeme("stemA-x")
    want = cited("stemAka ?fxword", "A &lt;first&gt; thing?", "Fx Speaker · Rec fxrec, 12s", "stemakah fxvord", "[&lt;One&gt;]")
    assert f["u"][f["m"][1][3]] == want                                  # a meaning's: the block as a guide shows it
    marked = f["u"][f["c"]["s-one"][0][1]["u"][0]]
    assert marked == want.replace("<code>stemAka ", f'<code>{hit("stemAka")} ')   # the same block, the word marked
    assert f["c"]["s-two"][0][1]["u"] == [f["u"].index(want)]            # no token of that cell's key: no word marked
    assert guide_blocks.cited_css() in text
    assert own_rules((paradigm_pages.ASSETS / "paradigm_page.css").read_text(encoding="utf-8")) == []
    js = re.sub(r"/\*.*?\*/", "", (paradigm_pages.ASSETS / "paradigm_page.js").read_text(encoding="utf-8"), flags=re.S)
    assert not re.search(r"c-(text|gloss|cite|hit)|lkp-u|lkp-hit|innerHTML", js)


def test_a_recorded_units_block_is_marked_as_the_page_is(store, monkeypatch):
    """@AC-page_paradigm_pages-30. Where the store marks the words of the lect, the block's words are marked as the page's printed words are."""
    from lectkit import sound, words

    class Marking(FakeTagger):
        def page(self, rel: str, html: str) -> str:
            return html.replace("<code>", f'<code data-fx="{rel}">')
    monkeypatch.setattr(words.Tagger, "open", classmethod(lambda cls, con, store: Marking()))
    monkeypatch.setattr(sound, "files", lambda con, store: {})
    _, _, _, lexeme = render(store)
    assert '<code data-fx="fx-paradigm.html">' in lexeme("stemA-x")["u"][0]


@pytest.mark.skipif(not playwright(), reason="no Node with playwright here")
def test_the_script_inserts_the_block_as_it_is(tmp_path):
    """@AC-page_paradigm_pages-30. In a browser: a recorded cell's panel and a meaning hold the file's blocks unchanged, with nothing of the page's own in them."""
    store = build(tmp_path, DOUBT)
    w = worded(labels={**WORDING["labels"], "meanings": "Means"})
    _, _, _, lexeme = render(store, w, guides=LECTED)
    f = lexeme("stemA-x")
    got = drawn(store, "fx-paradigm.html", [{"wait": ".lkp-table"}, {"snap": "open"}, {"click": "td.lkp-s-attested .lkp-cell"},
                                            {"snap": "cell"}])
    assert [b["html"] for b in got["open"]] == [f["u"][f["m"][1][3]]] and got["open"][0]["parent"] == "li"
    panel = [b for b in got["cell"] if b["parent"] == "lkp-detail"]
    assert [b["html"] for b in panel] == [f["u"][i] for i in f["c"]["s-one"][0][1]["u"]]
    assert panel[0]["before"] == "h4" and not any(b["inside"] for b in got["cell"])
    assert {b["margin"] for b in got["cell"]} == {"2.4px 3px"}          # the shared rule set's, in the panel and in the list


def test_a_unit_the_checks_reject_is_not_a_cells_utterance(tmp_path):
    """@AC-page_paradigm_pages-31. A unit with no lect, of a document that doesn't attest, or at a place another unit shares is left out and counted; a recorded cell left with none is shown as unexamined."""
    store = build(tmp_path, "UPDATE utterance SET lect_withheld = 1 WHERE id = 1;\n")
    rep, _, data, lexeme = render(store)
    ids = [s[0] for s in data["statuses"]]
    f = lexeme("stemA-x")
    assert f["u"] == [cited("stemAka again", "again the thing", "Fx Work 1900, §3")]
    assert f["c"]["s-one"][0][1] == {"s": 0, "n": 2, "u": [0]}             # the other utterance alone
    two = f["c"]["s-two"][0]                                               # its only utterance is held back
    assert isinstance(two, list) and two[1] == {"n": 1} and ids[data["dflt"][0]] == "unexamined"
    assert f["m"][1] == ["thing", "recorded", 0, None]
    counts = rep.counts["fx-page"]
    assert counts[paradigm_pages.HELD_BACK] == 1 and counts[paradigm_pages.UNCREDITED_COUNT] == 1
    assert counts["cells: attested"] == 1 and counts["cells: unexamined"] == 8
    # a document that doesn't attest; and a store whose way of citing finds two units at one place
    rep, _, _, lexeme = render(build(tmp_path / "b", "UPDATE document SET attests = 0 WHERE id = 2;\n"))
    assert len(lexeme("stemA-x")["c"]["s-one"][0][1]["u"]) == 1 and rep.counts["fx-page"][paradigm_pages.HELD_BACK] == 1
    twin = ("INSERT INTO utterance VALUES (3, 2, NULL, 'fx1', NULL, 0, ?);\n"
            "INSERT INTO citation VALUES (3, 'a3', 'fxdoc', '3', NULL, 'fxword', NULL, 'twin', NULL, ?);\n")
    store = build(tmp_path / "c", twin)
    rep, _, _, lexeme = render(store)                      # the store doesn't say how a block cites: not asked
    assert len(lexeme("stemA-x")["c"]["s-one"][0][1]["u"]) == 2 and paradigm_pages.HELD_BACK not in rep.counts["fx-page"]
    put(store, ".lectkit/guides.yaml", WAYS)
    rep, _, _, lexeme = render(store)
    assert len(lexeme("stemA-x")["c"]["s-one"][0][1]["u"]) == 1 and rep.counts["fx-page"][paradigm_pages.HELD_BACK] == 1
    put(store, ".lectkit/guides.yaml", "citing: [\n")
    with pytest.raises(site.RenderError):
        render(store)


def test_a_cell_with_no_unit_at_all_brings_its_status_where_the_tables_lack_it(tmp_path):
    """@AC-page_paradigm_pages-31. Where no cell of the paradigm is unexamined, the status still reaches the page for the cell shown as not recorded."""
    store = build(tmp_path, "UPDATE cell_attestation SET status = 'not_predicted' WHERE status = 'unexamined';\n"
                            "UPDATE cell_utterance SET utterance_id = 99 WHERE form_id = 3;\n")
    _, _, data, lexeme = render(store)
    ids = [s[0] for s in data["statuses"]]
    assert "unexamined" in ids and lexeme("stemA-x")["c"]["s-two"][0][1]["s"] == ids.index("unexamined")
    assert "w" not in lexeme("stemA-x")["c"]["s-two"][0][1] and "a" not in lexeme("stemA-x")["c"]["s-two"][0][1]


@pytest.mark.parametrize("change, listed", [
    ({"pos": ["fx-noun"]}, ["stemA-x"]), ({"not_pos": "fx-noun"}, ["stemB-x"]),
    ({"pos": ["fx-verb"]}, []), ({}, ["stemA-x", "stemB-x"])])
def test_wording_narrows_lexemes_by_part_of_speech(store, change, listed):
    """@AC-page_paradigm_pages-32. stemA is a noun and an adjective, stemB has no part of
    speech: `pos` keeps only words with one listed, `not_pos` drops them, and the cell count
    follows the lexemes listed."""
    rep, _, data, _ = render(store, worded(**change))
    assert [row[0] for row in data["lex"]] == listed
    assert rep.counts["fx-page"]["lexemes"] == len(listed)
    full = render(store)[0].counts["fx-page"].get("cells", 0)
    got = rep.counts["fx-page"].get("cells", 0)
    assert (got == full) if len(listed) == 2 else (got < full)

