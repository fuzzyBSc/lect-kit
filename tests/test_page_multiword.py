"""Tests for the multi-word patterns page, on an abstract fixture store (constructions
fx-give and fx-aux, made-up roles, slots and hosts). A fixture stage creates and fills
just the tables the page reads."""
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
from lectkit.pages import multiword  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

SCHEMA = """
CREATE TABLE construction (file TEXT, id TEXT, section TEXT, ord INTEGER, name TEXT,
                           meaning TEXT, gloss_frame TEXT, claim TEXT, falsifier TEXT,
                           data TEXT, tier TEXT NOT NULL);
CREATE TABLE construction_role (file TEXT, construction_id TEXT, name TEXT, ord INTEGER,
                                macro TEXT, core INTEGER, marking TEXT, tier TEXT NOT NULL);
CREATE TABLE construction_verdict (construction_id TEXT, verdict TEXT, tier TEXT NOT NULL);
"""
F1, F2 = "paradigm/fx-patterns.yaml", "paradigm/fx-other.yaml"
AUX = {"dependent": {"sub_class": "K1", "cell": ["s_one", "s-two"]}, "head": {"final": "ns.r_fut"},
       "empty": {}}
MARKING = [{"host": "h1", "slot": "s_one"}, {"host": "h2", "slot": "ns.s_two"},
           {"host": "h2", "slot": "ns.s_two"}, {"host": "h3", "unmarked": True}, "loose",
           {"host": "h1", "slot": "s-lab"}, {"slot_open": "s_open"}]
ROWS = {
    "construction": [
        (F1, "fx-take", "rows", 1, "Taking", None, None, None, None, "{}"),
        (F1, "fx-give", "rows", 0, "Giving & more", "one passes a thing to another",
         "<r_one> does to <r_two>", None, None, "{}"),
        (F1, "fx-aux", "links", 0, "Helper pattern", None, None,
         "the helper `pano-ka` goes with a head", "a helper <with> no head", json.dumps(AUX)),
        (F1, "fx-agree", "links", 1, None, None, None, None, None,
         json.dumps({"dependent": {"labels": ["M1"]}})),
        (F1, "fx-hidden", "unlisted", 0, "Hidden", None, None, None, None, "{}"),
        (F2, "fx-far", "rows", 0, "Elsewhere", None, None, None, None, "{}")],
    "construction_role": [
        (F1, "fx-give", "r_two", 1, None, 0, None),
        (F1, "fx-give", "r_one", 0, "M1", 1, json.dumps(MARKING)),
        (F2, "fx-give", "r_far", 0, "M9", 1, None)],
    "construction_verdict": [("fx-aux", "holds")] * 3 + [("fx-aux", "refuted"), ("fx-aux", "ambiguous")]
    + [("fx-aux", "unlinked")] * 2,
}
WORDING = {
    "file": "fx-multi.html", "title": "Patterns", "lede": "About them",
    "intro": "More *about* them", "model_file": F1,
    "sections": [{"section": "links", "heading": "Linked words"}, {"section": "rows"},
                 {"section": "fx-nothing", "heading": "Nothing here"}],
    "role_core": "always", "role_optional": "sometimes", "default_host": "h1",
    "slot_labels": {"s-lab": "Labelled"}, "marking_keys": ["slot", "slot_open"],
    "dependent_label": "lower end", "head_label": "upper end",
    "claim_label": "Claim:", "falsifier_label": "Wrong if:",
    "verdict_pattern": "{holds} hold, **{refuted} against**, {undecided} open of {tested}",
}


def page(tmp_path: Path, wording: dict | None = None, rows: dict | None = None) -> str:
    store = tmp_path / "fx-open"
    (store / "render/pages").mkdir(parents=True)
    (store / "render/pages/multiword-patterns.yaml").write_text(
        json.dumps(wording or WORDING), encoding="utf-8")
    rows = rows or ROWS

    def fill(ctx):
        tier = ctx.sources[-1].tier
        for table, values in rows.items():
            for v in values:
                ctx.con.execute(f"INSERT INTO {table} VALUES ({','.join('?' * (len(v) + 1))})",
                                (*v, tier))
    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("fixture", SCHEMA, fill)])
    rep = site.render(store, [multiword.PAGE])
    assert rep.counts["multiword-patterns"]["constructions"] >= 1
    return (store / "renderings/fx-multi.html").read_text(encoding="utf-8")


def block(html: str, cid: str) -> str:
    return re.search(rf'<div class="lex" id="{cid}">(.*?)</div>', html, re.S).group(1)


def test_constructions_shown_in_order(tmp_path):
    """@AC-page_multiword-1. The named file's constructions, sections in wording order, rows in file order."""
    html = page(tmp_path)
    assert re.findall(r'<div class="lex" id="([^"]+)">', html) == [
        "fx-aux", "fx-agree", "fx-give", "fx-take"]
    assert "Elsewhere" not in html and "Hidden" not in html


def test_name_frame_and_meaning(tmp_path):
    """@AC-page_multiword-2. The name heads it; the frame shows roles in small capitals; the meaning follows."""
    html = page(tmp_path)
    give = block(html, "fx-give")
    assert give.startswith("<h3>Giving &amp; more</h3>")
    assert ('<p><i><span class="sc">r one</span> does to <span class="sc">r two</span></i></p>'
            "<p>one passes a thing to another</p>") in give
    assert block(html, "fx-agree").startswith("<h3>fx-agree</h3>")
    assert block(html, "fx-take") == "<h3>Taking</h3>"


def test_roles(tmp_path):
    """@AC-page_multiword-3. A role's line: its name, macro-role and core or optional, and the forms it takes."""
    give = block(page(tmp_path), "fx-give")
    assert ('<ul><li><b>r one</b> <span class="note">(m1, always)</span>: s one, '
            's two <span class="note">(h2)</span>, Labelled, s open</li>'
            '<li><b>r two</b> <span class="note">(sometimes)</span></li></ul>') in give
    assert "r far" not in give and "loose" not in give and "(h3)" not in give
    w = {k: v for k, v in WORDING.items() if k not in ("marking_keys", "default_host", "slot_labels")}
    plain = block(page(tmp_path / "plain", w), "fx-give")
    assert ': s one <span class="note">(h1)</span>, s two <span class="note">(h2)</span>, ' \
           's-lab <span class="note">(h1)</span></li>' in plain


def test_linked_ends(tmp_path):
    """@AC-page_multiword-4. A dependent and a head are listed by the row's own words, or the wording's."""
    html = page(tmp_path)
    assert ("<ul><li><b>lower end</b>: sub class: K1; cell: s one, s-two</li>"
            "<li><b>upper end</b>: final: r fut</li></ul>") in block(html, "fx-aux")
    assert "<ul><li><b>lower end</b>: labels: M1</li></ul>" in block(html, "fx-agree")
    w = dict(WORDING, operators={"fx-aux": {"dependent_label": "helper", "dependent": "a *helping* word",
                                            "head": "the word helped"}})
    own = block(page(tmp_path / "own", w), "fx-aux")
    assert ("<li><b>helper</b>: a <em>helping</em> word</li>"
            "<li><b>upper end</b>: the word helped</li>") in own


def test_claim_and_falsifier(tmp_path):
    """@AC-page_multiword-5. The claim and the falsifier sit under the wording's labels, quoted forms as code."""
    aux = block(page(tmp_path), "fx-aux")
    assert "<p><b>Claim:</b> the helper <code>pano-ka</code> goes with a head</p>" in aux
    assert "<p><b>Wrong if:</b> a helper &lt;with&gt; no head</p>" in aux
    assert "Claim:" not in block(page(tmp_path / "again"), "fx-give")


def test_verdict_line(tmp_path):
    """@AC-page_multiword-6. A tested construction shows the pattern filled with its counts; an untested one, nothing."""
    html = page(tmp_path)
    assert ('<p class="note">3 hold, <strong>1 against</strong>, 3 open of 7</p>'
            in block(html, "fx-aux"))
    assert "hold" not in block(html, "fx-agree") and "hold" not in block(html, "fx-give")


def _without(*path) -> dict:
    w = copy.deepcopy(WORDING)
    at = w
    for p in path[:-1]:
        at = at[p]
    del at[path[-1]]
    return w


@pytest.mark.parametrize("path, key", [
    (("model_file",), "model_file"), (("sections",), "sections"),
    (("sections", 0, "section"), "section"), (("role_core",), "role_core"),
    (("role_optional",), "role_optional"), (("dependent_label",), "dependent_label"),
    (("head_label",), "head_label"), (("claim_label",), "claim_label"),
    (("falsifier_label",), "falsifier_label"), (("verdict_pattern",), "verdict_pattern")])
def test_missing_wording_stops_the_render(tmp_path, path, key):
    """@AC-page_multiword-7. Wording the page needs and lacks stops the render, naming page and key."""
    with pytest.raises(site.RenderError, match=rf"page multiword-patterns: .* needs '{key}'"):
        page(tmp_path, _without(*path))


def test_intro_and_section_headings(tmp_path):
    """@AC-page_multiword-8. The introduction leads; a section's heading shows above its constructions only."""
    html = page(tmp_path)
    assert html.index('<p class="note">More <em>about</em> them</p>') < html.index(
        "<h2>Linked words</h2>") < html.index('id="fx-aux"')
    assert html.count("<h2>") == 1 and "Nothing here" not in html
    bare = page(tmp_path / "bare", {k: v for k, v in WORDING.items() if k != "intro"})
    assert "about" not in bare.split("<h2>")[0].split("</h1>")[1].replace("About them", "")
