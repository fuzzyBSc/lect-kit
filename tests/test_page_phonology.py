"""Tests for the sounds page, on abstract fixture stores (tier fx-open, made-up phonemes,
places, manners and words). A fixture stage creates and fills the tables the page reads,
with the columns the model and derived stages give them."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import pipeline, site  # noqa: E402
from lectkit.pages import phonology  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402

DDL = """
CREATE TABLE model_record (id INTEGER PRIMARY KEY, file TEXT NOT NULL, format TEXT NOT NULL,
    section TEXT NOT NULL, key TEXT, ord INTEGER NOT NULL, data TEXT NOT NULL, tier TEXT NOT NULL);
CREATE TABLE phon_segment (file TEXT NOT NULL, phoneme TEXT NOT NULL, ord INTEGER NOT NULL,
    type TEXT, place TEXT, manner TEXT, length TEXT, phonemic TEXT, phonetic TEXT,
    alternatives TEXT, same_as TEXT, data TEXT NOT NULL, tier TEXT NOT NULL);
CREATE TABLE phon_resolution (file TEXT NOT NULL, id TEXT NOT NULL, ord INTEGER NOT NULL,
    segment TEXT, followed_by TEXT, becomes TEXT, example TEXT, data TEXT NOT NULL,
    tier TEXT NOT NULL);
CREATE TABLE phon_rule (file TEXT NOT NULL, id TEXT NOT NULL, ord INTEGER NOT NULL,
    segments TEXT NOT NULL, becomes TEXT, default_value TEXT, status TEXT, environment TEXT,
    data TEXT NOT NULL, tier TEXT NOT NULL);
CREATE TABLE phon_sequence (id INTEGER PRIMARY KEY, file TEXT NOT NULL, position TEXT NOT NULL,
    ord INTEGER NOT NULL, first TEXT NOT NULL, second TEXT NOT NULL, tier TEXT NOT NULL);
CREATE TABLE phon_contour (file TEXT NOT NULL, syllables TEXT NOT NULL, long_at TEXT NOT NULL,
    confidence TEXT, data TEXT NOT NULL, tier TEXT NOT NULL);
CREATE TABLE phon_example (context TEXT NOT NULL, key TEXT NOT NULL, word TEXT NOT NULL,
    syllables TEXT, phonemic TEXT, phonetic TEXT, rules_applied TEXT, tier TEXT NOT NULL);
"""
F = "paradigm/fx-sounds.yaml"

WORDING = """\
file: fx-sounds.html
title: Sounds
consonants_heading: Shut sounds
consonants_note: A note on them
vowels_heading: Open sounds
also: or else
words_heading: In words
column_spelling: Spelled
column_phoneme: Sound
column_words: Words
spelling_heading: Readings
spelling_intro: How some letters are read
column_written: Written
column_reading: Reading
column_example: Example
reading_written: "{segment} ahead of {following}"
reading_becomes: "is {becomes}"
or: or
rules_heading: Changes
column_change: Change
column_where: Where
column_model: Model
column_rate: Rate
column_rule_words: Words
predicted: applied
not_predicted: left off
everywhere: anywhere
phonotactics_heading: Together
begins: "Begins with:"
ends: "Ends with:"
pairs_heading: Pairs
pairs_note: Row then column
accent_heading: Tune
column_syllables: Count
column_shape: Shape
column_pitch: Pitch
shape: "long at {at}"
shapes: {fx-none: nothing long}
nothing_claimed: no claim
"""


def seg(ph, ord_, place=None, manner=None, length=None, sound=None, alts=(), same_as=None):
    return ("phon_segment", (F, ph, ord_, "fx-type", place, manner, length, ph, sound or ph,
                             json.dumps(list(alts)), same_as, "{}"))


def example(context, key, word, syllables, phonetic=None):
    return ("phon_example", (context, key, word, syllables, f"/{word}/",
                             f"[{phonetic or word}]", "[]"))


def rule(rid, ord_, segments, becomes, default="off", status=None, env=None, rate=None):
    return ("phon_rule", (F, rid, ord_, json.dumps(segments), json.dumps(becomes), default, status,
                          json.dumps(env or {}), json.dumps({"rate": rate} if rate else {})))


def pair(position, first, second):
    return ("phon_sequence", (None, F, position, 0, first, second))


def contour(syllables, long_at, data):
    return ("phon_contour", (F, syllables, long_at, None, json.dumps(data)))


P = seg("p", 0, "fx-front", "fx-shut")
T = seg("t", 1, "fx-back", "fx-shut")
TT = seg("tt", 2, "fx-back", "fx-shut", same_as="t")
A = seg("a", 3, length="fx-brief", sound="A", alts=("E", "I"))
AA = seg("aa", 4, length="fx-held", sound="AA")
AXES = ("places:\n  - {name: fx-back, label: Back there}\n  - {name: fx-front, label: Up front}\n"
        "manners:\n  - {name: fx-shut, label: Shut}\n")


def page(tmp_path, rows, more="", wording=WORDING) -> str:
    store = tmp_path / "fx-open"
    store.mkdir(parents=True)

    def fill(ctx):
        tier = ctx.sources[-1].tier
        for table, values in rows:
            marks = ", ".join("?" * (len(values) + 1))
            ctx.con.execute(f"INSERT INTO {table} VALUES ({marks})", (*values, tier))

    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("fx-sounds", DDL, fill)])
    f = store / "render/pages/phonology.yaml"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(wording + more, encoding="utf-8")
    site.render(store, [phonology.PAGE])
    return (store / "renderings/fx-sounds.html").read_text(encoding="utf-8")


def section(text: str, name: str) -> str:
    m = re.search(rf'<section id="{name}">.*?</section>', text, re.S)
    return m.group(0) if m else ""


def test_consonant_chart(tmp_path):
    """@AC-page_phonology-1. Rows are manners and columns places, in the wording's order and under its labels."""
    s = section(page(tmp_path, [P, T], AXES), "consonants")
    assert "<h2>Shut sounds</h2>" in s and '<p class="note">A note on them</p>' in s
    assert "<thead><tr><th></th><th>Back there</th><th>Up front</th></tr></thead>" in s
    assert s.count("<tbody><tr>") == 1 and s.count("</tr>") == 2
    assert ('<tr><th>Shut</th><td class="ph"><span class="sp">t</span><span class="ipa">/t/</span></td>'
            '<td class="ph"><span class="sp">p</span><span class="ipa">/p/</span></td></tr>') in s


def test_unlisted_place_and_manner(tmp_path):
    """@AC-page_phonology-2. An unlisted place or manner is charted after the listed ones under its own name; with no lists, in segment order."""
    m = seg("m", 2, "fx-mid", "fx-hum")
    s = section(page(tmp_path, [P, T, m], AXES), "consonants")
    assert "<th>Back there</th><th>Up front</th><th>fx-mid</th>" in s
    assert s.index("<tr><th>Shut</th>") < s.index("<tr><th>fx-hum</th><td></td><td></td><td class=\"ph\">")
    s = section(page(tmp_path / "b", [P, T, m]), "consonants")
    assert "<th></th><th>fx-front</th><th>fx-back</th><th>fx-mid</th>" in s
    assert s.index("<tr><th>fx-shut</th>") < s.index("<tr><th>fx-hum</th>")


def test_second_spelling_shares_the_cell(tmp_path):
    """@AC-page_phonology-3. A segment that is the same as another is written in that one's cell."""
    s = section(page(tmp_path, [P, T, TT], AXES), "consonants")
    assert '<span class="sp">t / tt</span>' in s and s.count('class="sp"') == 2


def test_manner_without_consonants_has_no_row(tmp_path):
    """@AC-page_phonology-4. A listed manner no consonant has isn't a row."""
    s = section(page(tmp_path, [P], AXES + "  - {name: fx-buzz, label: Buzzed}\n"), "consonants")
    assert "Buzzed" not in s and "<tr><th>Shut</th>" in s


VOWELS = ("lengths:\n  - {name: fx-held, label: Held}\n  - {name: fx-brief, label: Brief}\n"
          "vowel_columns:\n  - {label: Middle, phonemes: [a, aa]}\n")


def test_vowel_chart(tmp_path):
    """@AC-page_phonology-5. A row per length and the wording's columns; a cell shows spelling, phoneme, usual sound and other sounds."""
    text = page(tmp_path, [P, A, AA], VOWELS)
    s = section(text, "vowels")
    assert "<h2>Open sounds</h2>" in s
    assert "<thead><tr><th></th><th>Middle</th></tr></thead>" in s
    assert s.index("<tr><th>Held</th>") < s.index("<tr><th>Brief</th>")
    assert ('<tr><th>Brief</th><td class="ph"><span class="sp">a</span><span class="ipa">/a/</span> '
            '<span class="ipa">[A]</span><span class="syl">or else <span class="ipa">[E], [I]</span>'
            '</span></td></tr>') in s
    assert '<span class="sp">aa</span><span class="ipa">/aa/</span> <span class="ipa">[AA]</span></td>' in s
    assert "aa" not in section(text, "consonants")


def test_vowel_outside_the_columns(tmp_path):
    """@AC-page_phonology-6. A vowel in no column gets a further unheaded column; with no vowel wording there is one column and the lengths' own names."""
    o = seg("o", 5, length="fx-brief")
    s = section(page(tmp_path, [A, AA, o], VOWELS), "vowels")
    assert "<th></th><th>Middle</th><th></th></tr>" in s
    assert '<tr><th>Held</th><td class="ph"><span class="sp">aa</span>' in s
    assert re.search(r'<tr><th>Held</th><td class="ph">.*?</td><td></td></tr>', s)
    assert re.search(r'<tr><th>Brief</th><td class="ph">.*?</td><td class="ph"><span class="sp">o</span>', s)
    s = section(page(tmp_path / "b", [A, AA, o]), "vowels")
    assert "<thead><tr><th></th><th></th></tr></thead>" in s
    assert s.index("<tr><th>fx-brief</th>") < s.index("<tr><th>fx-held</th>")
    assert re.search(r'<tr><th>fx-brief</th><td class="ph"><span class="sp">a</span>.*<span class="sp">o</span>', s)


def test_formants(tmp_path):
    """@AC-page_phonology-7. Measured values are shown in the wording's sentence, only for a sound that has them and only when the wording names the record."""
    record = ("model_record", (None, F, "phonology", "fx-measured", "fx-open-sounds", 0,
                               json.dumps({"A": {"fx-f": [501, 1402, 9]}})))
    other = ("model_record", (None, F, "fx-other-format", "fx-measured", "fx-open-sounds", 0,
                              json.dumps({"AA": {"fx-f": [1, 2]}})))
    where = ("formants: {section: fx-measured, key: fx-open-sounds, list: fx-f, "
             "text: 'low {1}, high {2} <units>'}\n")
    s = section(page(tmp_path, [A, AA, record, other], where), "vowels")
    assert s.count('<span class="syl">low 501, high 1402 &lt;units&gt;</span>') == 1
    assert "low 1," not in s
    assert "501" not in page(tmp_path / "b", [A, AA, record])


def test_words_for_each_sound(tmp_path):
    """@AC-page_phonology-8. A sound's row lists its example words shortest first with both transcriptions; a sound with none shows a dash."""
    rows = [P, T, example("phoneme", "p", "pana", None, "PANA"), example("phoneme", "p", "pa", "pa"),
            example("rule", "p", "tapa", None)]
    s = section(page(tmp_path, rows), "words")
    assert "<th>Spelled</th><th>Sound</th><th>Words</th>" in s
    assert ('<tr><th>p</th><td><span class="ipa">/p/</span></td><td><span class="ex">'
            '<span class="w" data-syl="pa">pa</span><span class="ipa">/pa/</span> '
            '<span class="ipa">[pa]</span></span><span class="ex"><span class="w">pana</span>'
            '<span class="ipa">/pana/</span> <span class="ipa">[PANA]</span></span></td></tr>') in s
    assert '<tr><th>t</th><td><span class="ipa">/t/</span></td><td>—</td></tr>' in s
    assert "tapa" not in s


def test_capitalised_double_is_dropped(tmp_path):
    """@AC-page_phonology-9. A capitalised word isn't shown beside its lower-case form."""
    rows = [P, example("phoneme", "p", "Pano", None), example("phoneme", "p", "pano", None),
            example("phoneme", "p", "Tapa", None), example("phoneme", "p", "Tapa", None)]
    s = section(page(tmp_path, rows), "words")
    assert s.count('class="ex"') == 2 and ">pano<" in s and ">Pano<" not in s and s.count(">Tapa<") == 1


def test_syllables_under_a_word(tmp_path):
    """@AC-page_phonology-10. A word of several syllables shows them with the wording's break; one syllable shows no second line."""
    rows = [P, example("phoneme", "p", "pano", "pa-no"), example("phoneme", "p", "pa", "pa")]
    s = section(page(tmp_path, rows, "syllable_break: {stored: '-', shown: '+'}\n"), "words")
    assert '<span class="w" data-syl="pa+no">pano</span><span class="syl">pa+no</span>' in s
    assert '<span class="w" data-syl="pa">pa</span><span class="ipa">' in s
    assert '<span class="syl">pa-no</span>' in page(tmp_path / "b", rows)


def test_spelling_readings(tmp_path):
    """@AC-page_phonology-11. A reading's row fills the wording's sentences and shows the example."""
    reading = ("phon_resolution", (F, "r1", 0, "n", '["p", "t"]', "m", "fx-word", "{}"))
    s = section(page(tmp_path, [P, reading]), "spelling")
    assert "<h2>Readings</h2>\n<p>How some letters are read</p>" in s
    assert ("<tr><td><b>n</b> ahead of <b>p or t</b></td><td>is <b>m</b></td>"
            "<td>fx-word</td></tr>") in s


def test_rules_in_order(tmp_path):
    """@AC-page_phonology-12. Rules are rows in the order tried, with the change, whether predicted, status, rate and example words."""
    rows = [P, T, rule("r-b", 1, ["t"], "D", status="fx-guess"),
            rule("r-a", 0, ["p"], "B", default="on", rate=0.471),
            example("rule", "r-a", "pano", None, "Bano")]
    s = section(page(tmp_path, rows), "rules")
    assert s.index("[B]") < s.index("[D]")
    assert ('<tr><td><span class="ipa">/p/</span> → <span class="ipa">[B]</span></td><td>anywhere</td>'
            '<td><span class="on">applied</span></td><td class="num">47%</td>'
            '<td><span class="ex"><span class="w">pano</span>') in s and "[Bano]" in s
    assert ('<td><span class="off">left off</span><span class="syl">fx-guess</span></td>'
            '<td class="num">—</td><td>—</td></tr>') in s


def test_rule_changing_several_phonemes(tmp_path):
    """@AC-page_phonology-13. A mapping rule shows each phoneme's change, without second spellings."""
    rows = [P, T, TT, rule("r-a", 0, ["p", "t", "tt"], {"p": "B", "t": "D", "tt": "D", "x": "Z"})]
    s = section(page(tmp_path, rows), "rules")
    assert ('<td><span class="ipa">/p/</span> → <span class="ipa">[B]</span>, '
            '<span class="ipa">/t/</span> → <span class="ipa">[D]</span></td>') in s
    rows = [P, rule("r-a", 0, ["p", "x"], "B")]
    assert '<span class="ipa">/p/</span>, <span class="ipa">/x/</span> → ' in page(tmp_path / "b", rows)


ENVIRONMENT = """\
environment:
  fx-left: "after {values}"
  fx-right+fx-coda: "before {values} at the close"
  fx-right: "before {values}"
  fx-flag: in the middle
  fx-pos=fx-start: at the start
"""


def test_environment_in_words(tmp_path):
    """@AC-page_phonology-14. The environment is the wording's sentences in its order; an unknown field is shown as written; none is the wording's everywhere."""
    rows = [P, rule("r-a", 0, ["p"], "B", env={"fx-pos": "fx-start", "fx-flag": True, "fx-coda": True,
                                               "fx-right": ["a"], "fx-left": ["p", "t"]}),
            rule("r-b", 1, ["p"], "C", env={"fx-right": ["a", "<o>"], "fx-pos": "fx-end", "fx-odd": 2}),
            rule("r-c", 2, ["p"], "D")]
    s = section(page(tmp_path, rows, ENVIRONMENT), "rules")
    assert "<td>after p or t, before a at the close, in the middle, at the start</td>" in s
    assert "<td>before a or &lt;o&gt;, fx-pos: fx-end, fx-odd: 2</td>" in s
    assert "<td>anywhere</td>" in s
    s = page(tmp_path / "b", rows[:2], ENVIRONMENT, WORDING.replace("or: or\n", ""))
    assert "<td>after p, t, " in s


LISTS = "begin_list: fx-first\nend_list: fx-last\npair_list: fx-mid\n"
PAIRS = [pair("fx-first", "t", "a"), pair("fx-first", "p", "a"), pair("fx-first", "x", "a"),
         pair("fx-last", "a", "t"), pair("fx-last", "p", "a"), pair("fx-mid", "p", "t"),
         pair("fx-mid", "a", "p")]


def test_how_sounds_combine(tmp_path):
    """@AC-page_phonology-15. The first and last sounds are listed in segment order, and the grid ticks the inside pairs of consonants."""
    s = section(page(tmp_path, [P, T, TT, A, *PAIRS], LISTS), "phonotactics")
    assert "<p>Begins with: <b>p</b>, <b>t</b>, <b>x</b>.</p>" in s
    assert "<p>Ends with: <b>t</b>, <b>a</b>.</p>" in s
    assert '<h3>Pairs</h3><p class="lede">Row then column</p>' in s
    assert '<table class="mx"><thead><tr><th></th><th>p</th><th>t</th></tr></thead>' in s
    assert '<tr><th>p</th><td></td><td class="y">✓</td></tr><tr><th>t</th><td></td><td></td></tr>' in s


def test_unnamed_list_is_not_shown(tmp_path):
    """@AC-page_phonology-16. Without an inside list in the wording there is no grid, and with no list named there is no section."""
    s = section(page(tmp_path, [P, T, *PAIRS], "begin_list: fx-first\n"), "phonotactics")
    assert "Begins with:" in s and "Ends with:" not in s and "<table" not in s
    assert 'id="phonotactics"' not in page(tmp_path / "b", [P, T, *PAIRS])


def test_accent_contours(tmp_path):
    """@AC-page_phonology-17. Contours are rows by syllable count then position, with signed pitch or the wording for no claim."""
    rows = [P, contour("3", "1", {"pitch": {"median": [0.4, 0.26, -0.7]}}),
            contour("2", "fx-none", {"pitch": {"median": [0.2, -0.2]}}),
            contour("2", "1", {"note": "fx-nothing"})]
    s = section(page(tmp_path, rows), "accent")
    assert "<th>Count</th><th>Shape</th><th>Pitch</th>" in s
    assert ('<tbody><tr><td class="num">2</td><td>long at 1</td><td><span class="off">no claim</span></td></tr>'
            '<tr><td class="num">2</td><td>nothing long</td><td>+0.2 · -0.2</td></tr>'
            '<tr><td class="num">3</td><td>long at 1</td><td>+0.4 · +0.3 · -0.7</td></tr></tbody>') in s


def test_empty_sections_are_left_out(tmp_path):
    """@AC-page_phonology-18. Only sections with something to show are on the page and in its contents list."""
    text = page(tmp_path, [P, A])
    assert re.findall(r'<section id="([^"]+)"', text) == ["consonants", "vowels", "words"]
    assert ('<nav class="toc"><a href="#consonants">Shut sounds</a><a href="#vowels">Open sounds</a>'
            '<a href="#words">In words</a></nav>') in text
    assert "<h1>Sounds</h1>" in text
