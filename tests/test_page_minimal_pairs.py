"""Tests for the minimal pairs page (features/page_minimal_pairs.feature), on a fixture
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
from lectkit import pipeline, site  # noqa: E402
from lectkit.pages import minimal_pairs  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

SCHEMA = """
CREATE TABLE lect (id TEXT, name TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme (id TEXT, headword TEXT, gloss TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_pos (lexeme_id TEXT, ord INTEGER, pos TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_sense (lexeme_id TEXT, ord INTEGER, sense TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_variant (lexeme_id TEXT, form TEXT, tier TEXT NOT NULL);
CREATE TABLE lexeme_attestation (lexeme_id TEXT, lect TEXT, attested INTEGER, tier TEXT NOT NULL);
CREATE TABLE grapheme (file TEXT, grapheme TEXT, ord INTEGER, tier TEXT NOT NULL);
CREATE TABLE model_record (file TEXT, section TEXT, key TEXT, ord INTEGER, data TEXT, tier TEXT NOT NULL);
CREATE TABLE form (id INTEGER, lexeme_id TEXT, slot TEXT, tier TEXT NOT NULL);
CREATE TABLE cell_attestation (form_id INTEGER, status TEXT, tier TEXT NOT NULL);
CREATE TABLE syllabification (word TEXT, syllables TEXT, tier TEXT NOT NULL);
"""

# Each statement ends with the tier, bound when the stage runs.
ROWS = """
INSERT INTO lect VALUES ('fx1', 'Lect One', ?);
INSERT INTO lect VALUES ('fx2', 'Lect Two', ?);
INSERT INTO lexeme VALUES ('pano-x', 'pa-no', 'thing, item', ?);
INSERT INTO lexeme VALUES ('paano-x', 'paano', 'other', ?);
INSERT INTO lexeme VALUES ('pana-x', 'pana', 'third', ?);
INSERT INTO lexeme VALUES ('pan-x', 'pan', 'short', ?);
INSERT INTO lexeme VALUES ('far-x', 'paana', 'far off', ?);
INSERT INTO lexeme VALUES ('none-x', 'paan', 'never heard', ?);
INSERT INTO lexeme VALUES ('odd-x', 'pazo', 'not of the orthography', ?);
INSERT INTO lexeme VALUES ('bare-x', 'paak', NULL, ?);
INSERT INTO lexeme_pos VALUES ('pano-x', 0, 'fx-verb', ?);
INSERT INTO lexeme_pos VALUES ('pano-x', 1, 'fx-other', ?);
INSERT INTO lexeme_sense VALUES ('paano-x', 0, 'Item; more', ?);
INSERT INTO lexeme_attestation VALUES ('pano-x', 'fx1', 1, ?);
INSERT INTO lexeme_attestation VALUES ('pano-x', 'fx2', 1, ?);
INSERT INTO lexeme_attestation VALUES ('paano-x', 'fx2', 1, ?);
INSERT INTO lexeme_attestation VALUES ('pana-x', 'fx1', 1, ?);
INSERT INTO lexeme_attestation VALUES ('pan-x', 'fx1', 1, ?);
INSERT INTO lexeme_attestation VALUES ('far-x', 'fx9', 1, ?);
INSERT INTO lexeme_attestation VALUES ('none-x', 'fx1', 0, ?);
INSERT INTO lexeme_attestation VALUES ('odd-x', 'fx1', 1, ?);
INSERT INTO lexeme_attestation VALUES ('bare-x', 'fx1', 1, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'p', 0, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'n', 1, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'g', 2, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'ng', 3, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'a', 4, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'aa', 5, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'o', 6, ?);
INSERT INTO grapheme VALUES ('fx/orth.yaml', 'k', 7, ?);
INSERT INTO model_record VALUES ('fx/orth.yaml', 'break_marker', NULL, 0, '"."', ?);
INSERT INTO model_record VALUES ('fx/orth.yaml', 'segment_markers', NULL, 1, '"-"', ?);
INSERT INTO syllabification VALUES ('pano', 'pa-no', ?);
INSERT INTO syllabification VALUES ('paano', NULL, ?);
"""

WORDING = {
    "file": "fx-pairs.html", "title": "Fx pairs", "lede": "About it",
    "lects": ["fx2", "fx1"],
    "contrasts": [{"id": "nasal", "title": "One or the other", "pairs": [["n", "ng"]]},
                  {"id": "length", "title": "Long or short", "pairs": [["a", "aa"], ["o", "oo"]]}],
    "labels": {"sense": "<{gloss}> in {lects}", "count": "({n})", "none": "No pairs yet."},
    "pos_notes": {"fx-verb": "(a doing word)"},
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


def render(store: Path, wording: dict | None = None):
    f = store / "render/pages/minimal-pairs.yaml"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(yaml.safe_dump(WORDING if wording is None else wording, sort_keys=False, allow_unicode=True),
                 encoding="utf-8")
    rep = site.render(store, [minimal_pairs.PAGE])
    text = (store / "renderings/fx-pairs.html").read_text(encoding="utf-8")
    return rep, text.split("<body>")[1]


def worded(**changes) -> dict:
    w = copy.deepcopy(WORDING)
    for key, value in changes.items():
        if value is None:
            w.pop(key, None)
        else:
            w[key] = value
    return w


def lexeme(lid: str, headword: str, gloss: str, lect: str = "fx1") -> str:
    return (f"INSERT INTO lexeme VALUES ('{lid}', '{headword}', '{gloss}', ?);\n"
            f"INSERT INTO lexeme_attestation VALUES ('{lid}', '{lect}', 1, ?);\n")


@pytest.fixture
def store(tmp_path):
    return build(tmp_path)


def test_pair_under_its_contrast(store):
    """@AC-page_minimal_pairs-1. The pair, its contrast's title and count, the differing sound marked."""
    rep, body = render(store)
    assert '<h2 id="mp-length">Long or short <span class="lkm-count">(1)</span></h2>' in body
    assert '<span class="lkm-form">p<mark>aa</mark>no</span>' in body
    assert '<span class="lkm-form">p<mark>a</mark>no</span>' in body
    assert '<nav class="toc"><a href="#mp-length">Long or short</a></nav>' in body
    counts = rep.counts["minimal-pairs"]
    assert counts["pairs"] == 1 and counts["pairs: length"] == 1 and counts["words"] == 4


def test_other_differences_are_no_pair(store):
    """@AC-page_minimal_pairs-2. Another sound, two sounds, or another length: no pair."""
    _, body = render(store)
    assert body.count('class="lkm-pair"') == 1          # pano/pana, pana/paano and pan pair with nothing
    assert ">pana<" not in body and ">pan<" not in body


def test_only_recorded_lexemes_of_the_wordings_lects(store):
    """@AC-page_minimal_pairs-3. Attested in a listed lect; gloss and lect names in the wording's pattern."""
    rep, body = render(store)
    assert "far off" not in body and "never heard" not in body       # pana/paana would be a pair
    assert '<span class="lkm-sense">&lt;other&gt; in Lect Two</span>' in body
    assert "&lt;thing, item&gt; in Lect Two, Lect One</span>" in body
    assert rep.counts["minimal-pairs"]["headwords outside the orthography"] == 1
    _, body = render(store, worded(lects=["fx1", "fx9"]))
    assert "&lt;far off&gt; in fx9" in body and "in Lect One, fx9" not in body


def test_word_is_the_headword_without_markers(tmp_path):
    """@AC-page_minimal_pairs-4. Markers out; the headword and a part-of-speech note beside the gloss; the break marker kept."""
    store = build(tmp_path, lexeme("dot-x", "pan.go", "dotted") + lexeme("dot2-x", "paan.go", "dotted long")
                  + lexeme("ng-x", "pango", "fused"))
    _, body = render(store)
    assert '<span class="lkm-sense">pa-no (a doing word) &lt;thing, item&gt; in Lect Two, Lect One</span>' in body
    assert '<span class="lkm-form">p<mark>a</mark>n.go</span>' in body
    assert '<span class="lkm-form">p<mark>aa</mark>n.go</span>' in body
    # p-a-ng-o is a sound shorter than p-a-n-g-o: its pair is p-a-n-o, not the dotted word
    assert '<span class="lkm-form">pa<mark>ng</mark>o</span>' in body and body.count("n.go</span>") == 2
    assert '<h2 id="mp-nasal">One or the other <span class="lkm-count">(1)</span></h2>' in body


def test_names_and_bound_bases_left_out(tmp_path):
    """@AC-page_minimal_pairs-5. Capitalised headwords and lexemes whose bare cell is ruled out, where asked."""
    extra = (lexeme("cap-x", "Paana", "a name") + lexeme("bound-x", "paan", "a base")
             + "INSERT INTO form VALUES (1, 'bound-x', 's-bare', ?);\nINSERT INTO form VALUES (2, 'bound-x', 's-bare', ?);\n"
               "INSERT INTO form VALUES (3, 'pan-x', 's-bare', ?);\nINSERT INTO form VALUES (4, 'pan-x', 's-bare', ?);\n"
               "INSERT INTO cell_attestation VALUES (1, 'impossible', ?);\nINSERT INTO cell_attestation VALUES (2, 'impossible', ?);\n"
               "INSERT INTO cell_attestation VALUES (3, 'impossible', ?);\nINSERT INTO cell_attestation VALUES (4, 'unexamined', ?);\n")
    store = build(tmp_path, extra)
    _, body = render(store, worded(skip_capitals=True, bound={"slot": "s-bare", "status": "impossible"}))
    assert "a name" not in body and "a base" not in body and body.count('class="lkm-pair"') == 1
    _, body = render(store)
    assert "&lt;a name&gt;" in body and "&lt;a base&gt;" in body and body.count('class="lkm-pair"') == 3


def test_lexemes_spelt_alike_are_senses_of_one_word(tmp_path):
    """@AC-page_minimal_pairs-6. One word, each lexeme's own gloss and lects."""
    store = build(tmp_path, lexeme("pano2-x", "pano", "another thing"))
    _, body = render(store)
    assert body.count('<span class="lkm-form">p<mark>a</mark>no</span>') == 1
    assert "&lt;thing, item&gt; in Lect Two, Lect One</span><span class=\"lkm-sense\">&lt;another thing&gt; in Lect One" in body


def test_pair_the_register_calls_one_word(tmp_path):
    """@AC-page_minimal_pairs-7. A variant of one spells the other: left out and counted."""
    store = build(tmp_path, "INSERT INTO lexeme_variant VALUES ('pano-x', 'paan-o', ?);\n"
                            "INSERT INTO lexeme_variant VALUES ('pano-x', 'pano', ?);\n"
                            "INSERT INTO lexeme_variant VALUES ('pano-x', 'pazo', ?);\n")
    rep, body = render(store)
    assert 'class="lkm-pair"' not in body and "No pairs yet." in body
    assert rep.counts["minimal-pairs"]["pairs left out: one word"] == 1


def test_pair_with_a_shared_meaning(store):
    """@AC-page_minimal_pairs-8. A meaning in common, split at the wording's separators: left out and counted."""
    rep, body = render(store, worded(meaning_separators=",;"))
    assert 'class="lkm-pair"' not in body
    assert rep.counts["minimal-pairs"]["pairs left out: shared meaning"] == 1
    rep, body = render(store)                           # unsplit, the glosses differ
    assert body.count('class="lkm-pair"') == 1


def test_syllables_where_the_build_has_them(store):
    """@AC-page_minimal_pairs-9. Syllables under a word that has a row with some."""
    _, body = render(store)
    assert body.count('class="lkm-syl"') == 1 and '<span class="lkm-syl">pa-no</span>' in body


def test_no_sound_and_says_so(store):
    """@AC-page_minimal_pairs-10. The wording's note; no script, no audio."""
    _, body = render(store, worded(notes=["No **sound** here.", ""]))
    assert '<p class="note">No <strong>sound</strong> here.</p>' in body
    assert "<script" not in body and "<audio" not in body


def test_contrast_with_no_pair_is_not_shown(store):
    """@AC-page_minimal_pairs-11. No title for an empty contrast; the wording's words where none has a pair."""
    _, body = render(store)
    assert "One or the other" not in body
    _, body = render(store, worded(contrasts=[WORDING["contrasts"][0]]))
    assert "<p>No pairs yet.</p>" in body and "<h2" not in body
    _, body = render(store, worded(labels={"sense": "{gloss}"}))
    assert '<span class="lkm-count">1</span>' in body


def test_missing_wording_stops_the_render(store):
    """@AC-page_minimal_pairs-12. Contrasts, lects, a contrast's title and the sense pattern."""
    with pytest.raises(site.RenderError, match="minimal-pairs.*'contrasts'"):
        render(store, worded(contrasts=None))
    with pytest.raises(site.RenderError, match="'lects'"):
        render(store, worded(lects=None))
    with pytest.raises(site.RenderError, match="contrasts: length: title"):
        render(store, worded(contrasts=[{"id": "length", "pairs": [["a", "aa"]]}]))
    with pytest.raises(site.RenderError, match="labels: sense"):
        render(store, worded(labels={"count": "{n}"}))


# ── the listening drill ──

DRILL = {k: f"D {k}" for k in minimal_pairs.DRILL}
DRILL.update(all="All ({n})", contrast="{title} ({n})", round_note="{title}: listen", pick="It was {form}",
             right="Yes: {form}", wrong="No: {form}", hidden="?")


class Marks:
    """The site's word marking, as far as the page asks it."""
    default, langs = "und-x-fx", {"fx1": "und-x-fx1"}

    def __init__(self):
        from collections import Counter
        self.counts, self.forms = Counter(), set()

    def entries(self, text: str) -> str | None:
        return None if text == "pan" else text[:2] + "+" + text[2:]

    def page(self, rel: str, html: str) -> str:
        return html

    def files(self) -> dict:
        return {}


def sounded(monkeypatch, marked: bool = True, on: bool = True) -> None:
    from lectkit import sound, words
    monkeypatch.setattr(words.Tagger, "open", classmethod(lambda cls, con, store: Marks() if marked else None))
    monkeypatch.setattr(sound, "files", lambda con, store: {})
    monkeypatch.setattr(sound, "load_config", lambda store: {} if on else None)


def data_of(body: str) -> dict:
    return json.loads(re.search(r'<script type="application/json" id="lkm-data">(.*?)</script>', body, re.S).group(1))


def test_the_page_opens_with_a_listening_drill(tmp_path, monkeypatch):
    """@AC-page_minimal_pairs-13. The mount, the data (wording, contrasts, words with their marks, pairs) and the script."""
    from lectkit import sound
    store = build(tmp_path, lexeme("pang-x", "pango", "fourth <thing>"))
    sounded(monkeypatch)
    rep, body = render(store, worded(drill=DRILL))
    assert f'<section id="lkm-drill" {sound.DRAWN} hidden></section>' in body
    assert (ROOT / "lectkit/assets/minimal_pairs.js").read_text(encoding="utf-8") in body
    data = data_of(body)
    assert data["w"] == DRILL and data["contrasts"] == [["nasal", "One or the other"], ["length", "Long or short"]]
    by_form = {w["f"]: w for w in data["words"]}
    assert by_form["pano"] == {"f": "pano", "l": "und-x-fx", "s": "pa+no",
                               "n": ["pa-no (a doing word) <thing, item> in Lect Two, Lect One"]}
    assert by_form["pango"]["l"] == "und-x-fx1" and by_form["pango"]["s"] == "pa+ngo"
    forms = [w["f"] for w in data["words"]]
    assert sorted([c, forms[a], forms[b]] for c, a, b in data["pairs"]) == [[0, "pango", "pano"], [1, "paano", "pano"]]
    assert len(forms) == len(set(forms)) and rep.counts["minimal-pairs"]["drill: pairs"] == 2
    assert "\\u003cthing>" in body and body.index("lkm-drill") < body.index('class="toc"')
    assert '<span class="lkm-form"><span lang="und-x-fx" data-syl="pa+no">pa<mark>n</mark>o</span></span>' in body
    assert '<span class="lkm-form"><span lang="und-x-fx" data-syl="pa+no">p<mark>a</mark>no</span></span>' in body
    assert ".lkm-x{" in (store / "renderings/fx-pairs.html").read_text(encoding="utf-8")


def test_with_no_sound_there_is_no_drill(tmp_path, monkeypatch):
    """@AC-page_minimal_pairs-14. No marks or no sound: no drill, counted; an undividable word's pair is left out."""
    store = build(tmp_path, lexeme("pang-x", "pang", "fourth"))
    left = "drill left out: the site's words aren't marked or it has no sound"
    for marked, on in ((False, True), (True, False)):
        sounded(monkeypatch, marked, on)
        rep, body = render(store, worded(drill=DRILL))
        assert "lkm-drill" not in body and "<script" not in body and rep.counts["minimal-pairs"][left] == 1
    sounded(monkeypatch)
    rep, body = render(store, worded(drill=DRILL))
    assert [p[0] for p in data_of(body)["pairs"]] == [1]                    # pan / pang is not in the drill
    assert rep.counts["minimal-pairs"]["drill: pairs with a word the model can't divide"] == 1
    rep, body = render(store, worded(drill=DRILL, contrasts=[WORDING["contrasts"][0]]))
    assert "lkm-drill" not in body and "One or the other" in body           # every pair of the drill was left out
    rep, body = render(store, worded(drill=DRILL, contrasts=[{"id": "x", "title": "None", "pairs": [["k", "p"]]}]))
    assert "lkm-drill" not in body and left not in rep.counts["minimal-pairs"]
    with pytest.raises(site.RenderError, match="minimal-pairs.*drill: play"):
        render(store, worded(drill={k: v for k, v in DRILL.items() if k != "play"}))
    rep, body = render(store, worded(drill="yes"))
    assert "lkm-drill" not in body


def _playwright() -> bool:
    import shutil
    import subprocess
    return shutil.which("node") is not None and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_a_learner_hears_one_and_picks(tmp_path, monkeypatch):
    """@AC-page_minimal_pairs-15. In a browser: the statement, two marked words, the hidden word played by its syllables, the verdict, a contrast chosen, nothing stored."""
    import subprocess
    store = build(tmp_path, lexeme("pang-x", "pango", "fourth"))
    sounded(monkeypatch)
    render(store, worded(drill=DRILL))
    done = subprocess.run(["node", str(ROOT / "tests/js/minimal_pairs_browser.js"), str(store / "renderings"),
                           "fx-pairs.html"], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout)
    assert got["errors"] == [] and got["hiddenBefore"] is True and got["shownAfter"] is True
    assert got["statement"] == "D statement" and got["legend"] == "D choose"
    assert got["choices"] == ["All (2)", "One or the other (1)", "Long or short (1)"]
    first = got["rounds"][0]
    assert first["chip"] == "?" and len(first["words"]) == 2 and first["labels"] == ["D a ", "D b "]
    assert all(w[1].startswith("und-x-fx") and w[2] == w[0][:2] + "+" + w[0][2:] for w in first["words"])
    assert first["played"] in [w[2] for w in first["words"]]
    assert first["picks"] == ["It was " + w[0] for w in first["words"]]
    hidden = next(w[0] for w in first["words"] if w[2] == first["played"])
    assert first["rightResult"] == "Yes: " + hidden and first["chipAfter"] == hidden and first["disabled"] is True
    assert got["wrongResult"][0] == "No: " + got["wrongResult"][1]
    assert got["narrowed"] and all(n == "One or the other: listen" for n in got["narrowed"])
    assert got["stored"] == [0, 0] and got["neverReady"] is True


def test_the_drills_script_holds_no_words():
    """@AC-page_minimal_pairs-16. Outside its comments the script shows no text of its own, and it parses."""
    import shutil
    import subprocess
    js = (ROOT / "lectkit/assets/minimal_pairs.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    shown = [x for x in re.findall(r'"((?:[^"\\]|\\.)*)"', code) if " " in x.strip() and re.search(r"[A-Za-z]{3}", x)]
    assert [x for x in shown if not x.startswith(("lkm-", "use strict", "note lkm-"))] == []
    assert "localStorage" not in code and "sessionStorage" not in code and "indexedDB" not in code
    if shutil.which("node"):
        assert subprocess.run(["node", "--check", str(ROOT / "lectkit/assets/minimal_pairs.js")]).returncode == 0


@pytest.mark.skipif(not _playwright(), reason="no Node with playwright here")
def test_the_drill_can_play_slowly(tmp_path, monkeypatch):
    """@AC-page_minimal_pairs-17. In a browser: the slow button plays the hidden word slowly; no button without its wording or without a slow factor."""
    import subprocess
    store = build(tmp_path, lexeme("pang-x", "pango", "fourth"))
    sounded(monkeypatch)

    def seen(drill: dict, factor: str) -> dict:
        _, body = render(store, worded(drill=drill))
        done = subprocess.run(["node", str(ROOT / "tests/js/minimal_pairs_browser.js"), str(store / "renderings"),
                               "fx-pairs.html", factor], capture_output=True, text=True, encoding="utf-8")
        assert done.returncode == 0, done.stderr
        got = json.loads(done.stdout)
        assert got["errors"] == []
        return got
    got = seen({**DRILL, "slow": "D slowly"}, "1.5")
    assert data_of(render(store, worded(drill={**DRILL, "slow": "D slowly"}))[1])["w"]["slow"] == "D slowly"
    assert got["slowButton"] == ["D slowly"]
    slowly, at_speed = got["slowPlayed"]
    assert len(slowly) == 1 and at_speed == slowly             # the same hidden word, once slowly and once at speed
    assert got["rounds"][0]["played"] in [w[2] for w in got["rounds"][0]["words"]]
    assert seen({**DRILL, "slow": "D slowly"}, "0")["slowButton"] == []
    assert seen(DRILL, "1.5")["slowButton"] == []
    assert "slow" not in data_of(render(store, worded(drill={**DRILL, "slow": " "}))[1])["w"]
