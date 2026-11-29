"""Tests for the core grammar paradigms page, on an abstract fixture store (lects fx1 to
fx3, made-up stems, slots and rule names). A fixture stage creates and fills just the
tables the page reads."""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import pipeline, site  # noqa: E402
from lectkit.pages import core_grammar  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

SCHEMA = """
CREATE TABLE lect (id TEXT PRIMARY KEY, name TEXT, tier TEXT NOT NULL);
CREATE TABLE rule (id INTEGER PRIMARY KEY, file TEXT, class TEXT, subtype TEXT, slot TEXT,
                   suffix TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme (id TEXT PRIMARY KEY, headword TEXT, gloss TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_pos (lexeme_id TEXT, pos TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_paradigm (lexeme_id TEXT, paradigm TEXT, tier TEXT NOT NULL);
CREATE TABLE form (id INTEGER PRIMARY KEY, lexeme_id TEXT, slot TEXT, lect TEXT, surface TEXT,
                   segmented TEXT, tier TEXT NOT NULL);
CREATE TABLE form_step (form_id INTEGER, alt INTEGER, pos INTEGER, rule TEXT, shape TEXT,
                        tier TEXT NOT NULL);
CREATE TABLE cell_attestation (form_id INTEGER PRIMARY KEY, status TEXT, tier TEXT NOT NULL);
CREATE TABLE closed_paradigm (section TEXT, family TEXT, ord INTEGER, tier TEXT NOT NULL);
CREATE TABLE closed_paradigm_cell (section TEXT, family TEXT, cell TEXT, ord INTEGER,
                                   filled_by TEXT, tier TEXT NOT NULL);
"""
RULES = "paradigm/fx-rules.yaml"
ROWS = {
    "lect": [("fx1", "Lect One"), ("fx2", "Lect Two"), ("fx3", "Lect Three")],
    "rule": [(1, RULES, "c1", None, "s-one", "ka"), (2, RULES, "c1", None, "s_two", "to"),
             (3, RULES, "c2", None, "s-one", "?"), (4, RULES, "c3", "sub", "s-one", "na"),
             (5, "paradigm/fx-other.yaml", "c9", None, "s-nine", "zu")],
    "lexeme": [("A", "pano", "gloss-a"), ("B", "kena", "gloss-b"), ("C", "tepa", "gloss-c"),
               ("D", "kopa", "gloss-d"), ("E", "pane", "gloss-e"), ("F", "goke", "gloss-f")],
    "lexeme_pos": [("A", "p-one"), ("B", "p two"), ("C", "p two"), ("C", "p-one"),
                   ("D", "p-three"), ("E", "p-one"), ("F", "p-four")],
    "lexeme_paradigm": [("A", "par1"), ("B", "par1"), ("C", "par1"), ("D", "par1"),
                        ("E", "par2"), ("F", "par1")],
    "form": [(1, "A", "s-one", "fx1", "panoka", "pano-ka"),
             (2, "A", "s-one", "fx2", "panoka", None),
             (3, "A", "s_two", "fx1", "panotone", "pano-to-ne"),
             (4, "A", "s-three", "fx1", None, None),
             (5, "A", "s-one", "fx3", "panoxe", "pano-xe"),
             (6, "B", "s_bare", "fx1", "kena", "kena"),
             (7, "C", "s-lab", "fx1", "tepapa", "tepa-pa"),
             (8, "C", "s-one", "fx2", "tepaka", "tepa-ka"),
             (9, "D", "s-one", "fx1", "kopaka", "kopa-ka"),
             (10, "E", "s-one", "fx1", "paneka", "pane-ka"),
             (11, "F", "s-one", "fx1", None, None)],
    "form_step": [(1, 0, 0, "n1.r-one", "ka"), (2, 0, 0, "n1.r-one", "ka"),
                  (3, 0, 0, "n1.r-one", "to"), (3, 0, 1, "n1.r_two", "ne"),
                  (3, 1, 0, "n1.r-alt", "ze"), (5, 0, 0, "n1.r-one", "xe"),
                  (7, 0, 0, "n2.r-x", "pa"), (8, 0, 0, "n1.r-one", "ka"),
                  (9, 0, 0, "bare", "ka"), (10, 0, 0, "n1.r-zero", "")],
    "cell_attestation": [(1, "attested"), (3, "unexamined"), (6, "attested")],
    "closed_paradigm": [("fx-closed", "F2", 1), ("fx-closed", "F1", 0), ("fx-else", "F9", 0)],
    "closed_paradigm_cell": [("fx-closed", "F1", "c-one", 0, "A"),
                             ("fx-closed", "F1", "c-two", 1, None),
                             ("fx-closed", "F2", "c-one", 0, "ZZ"),
                             ("fx-closed", "F2", "c-three", 1, "B"),
                             ("fx-else", "F9", "c-nine", 0, "D")],
}
WORDING = {
    "file": "fx-core.html", "title": "Core page", "lede": "About it",
    "legend_attested": "found", "legend_predicted": "built only", "legend_none": "~ nothing",
    "none_mark": "~",
    "lects": [{"id": "fx1", "label": "L1"}, {"id": "fx2"}],
    "model_heading": "The model", "model_intro": "A *strong* word <b",
    "case_heading": "Suffixes", "case_rules": RULES, "column_class": "Class",
    "class_pattern": "={class}", "class_labels": {"c2": "Class Two"},
    "suffix_pattern": "+{suffix}", "unknown_marks": ["?"],
    "inventory_heading": "Inventory", "inventory_intro": "All of it",
    "inventory": [{"namespace": "n1", "heading": "Space one"}],
    "column_slot": "Slot", "column_shapes": "Shapes", "column_lexemes": "Lexemes",
    "closed": [{"section": "fx-closed", "id": "grid", "heading": "Closed grid",
                "intro": "Its intro", "column_family": "Family", "gap": "hole",
                "cell_labels": {"c-one": "Cell One"}}],
    "paradigm": "par1",
    "groups": [{"pos": "p-one", "heading": "Group one", "intro": "First group"},
               {"pos": "p two", "heading": "Group two"},
               {"pos": "p-four", "heading": "Group four"}],
    "column_cell": "Cell", "count_pattern": "{cells} rows, {attested} found",
    "slot_labels": {"s-lab": "Labelled"},
}


def build(tmp_path: Path, wording: dict, rows: dict | None = None) -> Path:
    store = tmp_path / "fx-open"
    (store / "render/pages").mkdir(parents=True)
    (store / "render/pages/core-grammar.yaml").write_text(json.dumps(wording), encoding="utf-8")
    rows = rows or ROWS

    def fill(ctx):
        tier = ctx.sources[-1].tier
        for table, values in rows.items():
            for v in values:
                ctx.con.execute(f"INSERT INTO {table} VALUES ({','.join('?' * (len(v) + 1))})",
                                (*v, tier))
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("fixture", SCHEMA, fill)])
    return store


def page(tmp_path: Path, wording: dict | None = None, rows: dict | None = None) -> str:
    store = build(tmp_path, wording or WORDING, rows)
    site.render(store, [core_grammar.PAGE])
    return (store / "renderings/fx-core.html").read_text(encoding="utf-8")


def section(html: str, sid: str) -> str:
    m = re.search(rf'<section id="{sid}">(.*?)</section>', html, re.S)
    return m.group(1) if m else ""


def details(html: str, lid: str) -> str:
    return re.search(rf'<details id="{lid}">(.*?)</details>', html, re.S).group(1)


def test_suffix_table(tmp_path):
    """@AC-page_core_grammar-1. Classes by slots in rule order; suffixes in the pattern; no rule, the mark."""
    model = section(page(tmp_path), "model")
    assert "<h3>Suffixes</h3>" in model
    assert "<th>Class</th><th>s-one</th><th>s two</th>" in model
    assert "<tr><th>=c1</th><td>+ka</td><td>+to</td></tr>" in model
    assert model.index("=c1") < model.index("Class Two") < model.index("=c3 sub")
    assert '<tr><th>=c3 sub</th><td>+na</td><td class="none">~</td></tr>' in model
    assert "c9" not in model and "zu" not in model


def test_class_names(tmp_path):
    """@AC-page_core_grammar-2. A class is named by the pattern, by its label, and with its subtype."""
    model = section(page(tmp_path), "model")
    assert "<th>=c1</th>" in model and "<th>Class Two</th>" in model and "<th>=c3 sub</th>" in model
    w = {k: v for k, v in WORDING.items() if k not in ("class_pattern", "class_labels", "suffix_pattern")}
    plain = section(page(tmp_path / "plain", w), "model")
    assert "<tr><th>c1</th><td>ka</td>" in plain


def test_unknown_mark(tmp_path):
    """@AC-page_core_grammar-3. A suffix the wording lists as a mark is shown alone."""
    assert "<tr><th>Class Two</th><td>?</td>" in section(page(tmp_path), "model")


def test_inventory(tmp_path):
    """@AC-page_core_grammar-4 @AC-page_core_grammar-5. Rules of a named namespace, shapes by reach, lexemes counted; shown lects only."""
    model = section(page(tmp_path), "model")
    assert "<h3>Inventory</h3>" in model and '<p class="lede">All of it</p>' in model
    assert "<h3>Space one</h3>" in model
    assert "<th>Slot</th><th>Shapes</th><th>Lexemes</th>" in model
    assert '<tr><td>r-one</td><td>+ka, +to</td><td class="num">2</td></tr>' in model
    assert '<tr><td>r two</td><td>+ne</td><td class="num">1</td></tr>' in model
    assert '<tr><td>r-zero</td><td></td><td class="num">1</td></tr>' in model
    assert model.index("<td>r-alt</td>") < model.index("<td>r-one</td>") < model.index("<td>r two</td>")
    assert "r-x" not in model and "+xe" not in model and "bare" not in model


def test_lect_columns(tmp_path):
    """@AC-page_core_grammar-5. A column for each listed lect, by the wording's label or the lect's name."""
    a = details(page(tmp_path), "A")
    assert "<th>Cell</th><th>L1</th><th>Lect Two</th></tr>" in a
    assert "panoxe" not in a and "Lect Three" not in a
    w = dict(WORDING, lects=[{"id": "fx9"}])
    assert "<th>fx9</th>" not in page(tmp_path / "none", w)       # no lexeme has a form there
    w = dict(WORDING, lects=[{"id": "fx9"}, {"id": "fx1"}])
    assert "<th>Cell</th><th>fx9</th><th>Lect One</th>" in page(tmp_path / "id", w)


def test_closed_paradigm(tmp_path):
    """@AC-page_core_grammar-6. Families in table order, cells in cell order, labels from the wording, lexemes shown."""
    html = page(tmp_path)
    grid = section(html, "grid")
    assert '<a href="#grid">Closed grid</a>' in html and "<p>Its intro</p>" in grid
    assert "<th>Family</th><th>Cell One</th><th>c-two</th><th>c-three</th>" in grid
    assert grid.index("<th>F1</th>") < grid.index("<th>F2</th>") and "F9" not in grid
    assert ('<tr><th>F1</th><td><span class="w">pano</span><span class="seg">gloss-a</span></td>'
            in grid)
    assert '<span class="w">kena</span><span class="seg">gloss-b</span>' in grid
    closed = [{k: v for k, v in WORDING["closed"][0].items() if k not in ("id", "cell_labels")}]
    bare = page(tmp_path / "bare", dict(WORDING, closed=closed))
    assert "<th>Family</th><th>c-one</th>" in section(bare, "fx-closed")


def test_gaps(tmp_path):
    """@AC-page_core_grammar-7. An unfilled cell, a lexeme not held and a missing cell each show the gap word."""
    grid = section(page(tmp_path), "grid")
    gap = '<td class="none">hole</td>'
    assert f'gloss-a</span></td>{gap}{gap}</tr>' in grid          # F1: c-two unfilled, no c-three
    assert f"<tr><th>F2</th>{gap}{gap}<td>" in grid               # F2: ZZ not held, no c-two


def test_groups(tmp_path):
    """@AC-page_core_grammar-8. Groups in wording order with heading and intro; first group wins; others left out."""
    html = page(tmp_path)
    one, two = section(html, "p-one"), section(html, "p-two")
    assert html.index('<section id="p-one"><h2>Group one</h2>') < html.index(
        '<section id="p-two"><h2>Group two</h2>')
    assert '<p class="lede">First group</p>' in one and 'class="lede"' not in two
    assert one.index('<span class="hw">pano</span>') < one.index('<span class="hw">tepa</span>')
    assert '<span class="gl">gloss-a</span>' in one
    assert "kena" in two and "tepa" not in two
    assert 'id="D"' not in html and 'id="E"' not in html
    w = {k: v for k, v in WORDING.items() if k != "paradigm"}
    w["groups"] = [dict(WORDING["groups"][0], id="first")]
    assert 'id="E"' in section(page(tmp_path / "all", w), "first")


def test_lexeme_rows(tmp_path):
    """@AC-page_core_grammar-9. A row per slot with a surface, in build order; surface and segments; no form, the mark."""
    a = details(page(tmp_path), "A")
    assert a.count("<tr><th>") == 3 and "s-three" not in a     # the head and two rows
    assert a.index("panoka") < a.index("panotone")
    assert '<span class="w">panoka</span><span class="seg">pano-ka</span>' in a
    assert '<span class="w">panoka</span><span class="seg">panoka</span>' in a   # no segmented spelling
    assert '<span class="seg">pano-to-ne</span></td><td class="none">~</td></tr>' in a


def test_row_labels(tmp_path):
    """@AC-page_core_grammar-10. A row is labelled by its rules, by its slot's name, or by the wording's label."""
    html = page(tmp_path)
    assert "<tr><th>r-one + r two</th>" in details(html, "A")
    assert "<tr><th>s bare</th>" in details(html, "B")
    assert "<tr><th>Labelled</th>" in details(html, "C")
    w = {k: v for k, v in WORDING.items() if k not in ("paradigm", "slot_labels")}
    w["groups"] = [{"pos": "p-three", "heading": "Group three"}]
    assert "<tr><th>bare</th>" in details(page(tmp_path / "bare", w), "D")


def test_attested_cells(tmp_path, capsys):
    """@AC-page_core_grammar-11. Attested cells are marked, the rest predicted, and the summary counts them."""
    store = build(tmp_path, WORDING)
    rep = site.render(store, [core_grammar.PAGE])
    a = details((store / "renderings/fx-core.html").read_text(encoding="utf-8"), "A")
    assert '<td class="att"><span class="w">panoka</span><span class="seg">pano-ka</span>' in a
    assert '<td class="pred"><span class="w">panoka</span><span class="seg">panoka</span>' in a
    assert '<td class="pred"><span class="w">panotone</span>' in a
    assert '<span class="ct">2 rows, 1 found</span>' in a
    assert dict(rep.counts["core-grammar"]) == {"lexemes": 3, "rows": 5, "cells attested": 2}


def test_empty_group_is_left_out(tmp_path):
    """@AC-page_core_grammar-12. A group whose lexemes have no form has no section and no contents entry."""
    html = page(tmp_path)
    assert "Group four" not in html and "goke" not in html
    assert re.findall(r'<a href="#([^"]+)">', html) == ["model", "grid", "p-one", "p-two"]


def _without(key: str, sub: str | None = None) -> dict:
    w = copy.deepcopy(WORDING)
    if sub is None:
        del w[key]
    else:
        del w[key][0][sub]
    return w


@pytest.mark.parametrize("key, sub", [
    ("lects", None), ("lects", "id"), ("none_mark", None), ("column_class", None),
    ("case_heading", None), ("model_heading", None), ("inventory_heading", None),
    ("column_shapes", None), ("inventory", "namespace"), ("inventory", "heading"),
    ("closed", "section"), ("closed", "heading"), ("closed", "gap"), ("closed", "column_family"),
    ("groups", "pos"), ("groups", "heading"), ("column_cell", None), ("count_pattern", None),
    ("legend_attested", None), ("legend_predicted", None)])
def test_missing_wording_stops_the_render(tmp_path, key, sub):
    """@AC-page_core_grammar-13. Wording the page needs and lacks stops the render, naming page and key."""
    with pytest.raises(site.RenderError, match=rf"page core-grammar: .* needs '{sub or key}'"):
        page(tmp_path, _without(key, sub))


def test_parts_not_asked_for(tmp_path):
    """@AC-page_core_grammar-14. With no rule file, inventory, closed paradigms or groups, only title and legend show."""
    w = {k: WORDING[k] for k in ("file", "title", "lects", "legend_attested", "legend_predicted")}
    html = page(tmp_path, w)
    assert "<h1>Core page</h1>" in html and "<section" not in html and 'class="toc"' not in html
    assert ('<div class="legend"><span class="att">found</span><span class="pred">built only</span>'
            '</div>') in html
    assert "<span>~ nothing</span></div>" in page(tmp_path / "full")
    only_table = section(page(tmp_path / "t", dict(w, case_rules=RULES, model_heading="M", none_mark="~",
                                                  case_heading="S", column_class="C")), "model")
    assert "<table" in only_table and 'class="cols"' not in only_table
    only_inv = section(page(tmp_path / "i", dict(
        w, model_heading="M", inventory=WORDING["inventory"], inventory_heading="I",
        column_slot="a", column_shapes="b", column_lexemes="c")), "model")
    assert 'class="cols"' in only_inv and 'class="grid"' not in only_inv


def test_wording_marks(tmp_path):
    """@AC-page_core_grammar-15. Emphasis marks in an introduction become elements; everything else is escaped."""
    assert "<p>A <em>strong</em> word &lt;b</p>" in section(page(tmp_path), "model")
