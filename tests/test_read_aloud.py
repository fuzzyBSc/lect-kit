"""Tests for reading a page aloud, on made-up pages, wording and graphemes.

The page script runs under Node against a stand-in document (tests/js/read_aloud_run.js);
those tests are skipped where there is no Node.
"""
from __future__ import annotations

import copy
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import read_aloud, shell, site  # noqa: E402

RUNNER = ROOT / "tests/js/read_aloud_run.js"
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="no Node here")

PAGE = ('<!DOCTYPE html>\n<html lang="en"><head><title>{t}</title></head>\n'
        '<body class="fx"><main>\n<h1>{t}</h1>\n<p>Fx text.</p>\n</main></body></html>\n')
WORDING = {"start": "Fx start", "stop": "Fx stop", "toolbar": "Fx bar", "back": "Fx back",
           "pause": "Fx pause", "resume": "Fx resume", "forward": "Fx on", "end": "Fx end",
           "position": "Fx {n} of {total}", "paused": "Fx held at {n} of {total}",
           "back_label": "Fx back one", "forward_label": "Fx on one", "notice": "Fx <notice> & more"}
CONF = {
    "wording": WORDING,
    "voices": ["fx-AA", "fx"],
    "without_sound": "say",
    "root": ["main"],
    "place": ["h1"],
    "skip": [".fx-skip", "nav"],
    "not_lect": [".fx-plain"],
    "sentences": {"end": ".!?;"},
    "pauses": {"short": 10, "long": 20, "short_marks": ",", "long_marks": ".;"},
    "say": [{"match": r"\s*=\s*", "say": " fx-equals "}],
    "marks": {"within": ["code"], "names": {"-": "fx-dash"}},
    "tables": {"header_first": True},
    "pages": {"skip": ["skipped.html"]},
}
TABLES = {"orthography": {"graphemes": ["s", "t", "e", "m", "a", "b", "q", "qh", "x"], "break_marker": ".",
                          "segment_markers": ["-", "\u00b7"], "fold": {"case": True, "marks": True}},
          "syllable_marker": "\u00b7", "placeholder": "_"}


def make(tmp_path: Path, conf: object = CONF) -> tuple[Path, Path]:
    store = tmp_path / "fx-open"
    out = store / "renderings"
    for rel in ("one.html", "skipped.html", "sub/three.html"):
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(PAGE.format(t=rel), encoding="utf-8")
    (out / "sub/fragment.html").write_text("<section><p>fx</p></section>\n", encoding="utf-8")
    (out / "sub/unclosed.html").write_text("<body><p>fx</p>\n", encoding="utf-8")
    (out / "assets").mkdir()
    (out / "assets/old.html").write_text(PAGE.format(t="asset"), encoding="utf-8")
    (store / "render").mkdir(parents=True)
    if conf is not None:
        (store / "render/read_aloud.yaml").write_text(
            conf if isinstance(conf, str) else yaml.safe_dump(conf, allow_unicode=True), encoding="utf-8")
    return store, out


def read(out: Path, rel: str) -> str:
    return (out / rel).read_text(encoding="utf-8")


def without(*keys: str, **changed: object) -> dict:
    c = copy.deepcopy(CONF)
    for k in keys:
        c.pop(k)
    c.update(changed)
    return c


def run(tmp_path: Path, steps: list, body: str = "", conf: object = None, **job: object) -> list:
    job.update(conf=browser() if conf is None else conf, html=body, steps=steps)
    f = tmp_path / "job.json"
    f.write_text(json.dumps(job), encoding="utf-8")
    done = subprocess.run(["node", str(RUNNER), str(f)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def browser(**changed: object) -> dict:
    return read_aloud.browser_conf(without(**changed))


def lect(text: str, syl: str, tag: str = "span") -> str:
    return f'<{tag} lang="fx1" data-syl="{syl}">{text}</{tag}>'


# -- the step that puts the control on the pages --

def test_no_file_no_read_aloud(tmp_path):
    """@AC-read_aloud-1. With no file nothing is written, changed or reported."""
    store, out = make(tmp_path, None)
    before = read(out, "one.html")
    rep = shell.ShellReport()
    assert read_aloud.load_config(store) is None
    read_aloud.apply(store, out, rep)
    assert read(out, "one.html") == before and not (out / "assets/lk_read_aloud.js").exists()
    assert rep.did == [] and not rep.counts


def test_mount_and_script_on_reading_pages(tmp_path):
    """@AC-read_aloud-2. Each reading page gets one mount and the script, reached from where it is."""
    store, out = make(tmp_path)
    rep = shell.ShellReport()
    read_aloud.apply(store, out, rep)
    one, three = read(out, "one.html"), read(out, "sub/three.html")
    assert re.search(r'<!-- lectkit-read-aloud --><div class="lectkit-read-aloud" data-words="assets/words.json" '
                     r'data-finder="assets/lk_words.js" data-conf="[^"]+"></div>'
                     r'<script src="assets/lk_read_aloud.js" defer></script><!-- /lectkit-read-aloud -->\n</body>', one)
    assert 'data-words="../assets/words.json" data-finder="../assets/lk_words.js"' in three
    assert '<script src="../assets/lk_read_aloud.js" defer></script>' in three
    assert "LKReadAloud" in read(out, "assets/lk_read_aloud.js") and ".lectkit-read-aloud-bar" in read(out, "assets/lk_read_aloud.css")
    assert rep.did == [("read aloud", "2 page(s)")]
    assert rep.counts == {"read aloud: pages with the control": 2}


def test_other_pages_are_left_alone_and_a_second_run_changes_nothing(tmp_path):
    """@AC-read_aloud-3. Skipped pages, fragments and assets keep their bytes; a second run adds nothing."""
    store, out = make(tmp_path)
    kept = ("skipped.html", "sub/fragment.html", "sub/unclosed.html", "assets/old.html")
    before = {rel: read(out, rel) for rel in kept}
    read_aloud.apply(store, out, shell.ShellReport())
    first = read(out, "one.html")
    rep = shell.ShellReport()
    read_aloud.apply(store, out, rep)
    assert {rel: read(out, rel) for rel in kept} == before
    assert read(out, "one.html") == first and first.count("lectkit-read-aloud -->") == 2
    assert rep.did == [("read aloud", "2 page(s)")]


def test_the_mount_carries_the_stores_words(tmp_path):
    """@AC-read_aloud-4. The configuration reads back as written, less which pages get the control."""
    store, out = make(tmp_path)
    read_aloud.apply(store, out, shell.ShellReport())
    text = read(out, "one.html")
    raw = re.search(r'data-conf="([^"]+)"', text).group(1)
    assert "<notice>" not in raw and "&lt;notice&gt; &amp; more" in raw
    got = json.loads(html.unescape(raw))
    assert got == {k: v for k, v in CONF.items() if k != "pages"}
    assert got["wording"]["notice"] == "Fx <notice> & more" and "pages" not in got


@pytest.mark.parametrize("conf, message", [
    ("a: [1", "render/read_aloud.yaml is not valid YAML"),
    ("- a\n", "render/read_aloud.yaml must be a mapping"),
    (without(fx="x"), "render/read_aloud.yaml: names a section the kit doesn't have (fx)"),
    (without(skip="nav"), "render/read_aloud.yaml: skip: is not the shape the kit reads"),
    (without("wording"), "render/read_aloud.yaml: wording: is needed"),
    (without(wording={**WORDING, "pause": " "}), "render/read_aloud.yaml: wording: pause: is needed"),
    (without(voices=[]), "render/read_aloud.yaml: voices: needs at least one language tag"),
    (without("voices"), "render/read_aloud.yaml: voices: needs at least one language tag"),
    (without(voices=[1]), "render/read_aloud.yaml: voices: must be a list of text"),
    (without(pages={"skip": "x.html"}), "render/read_aloud.yaml: pages: skip: must be a list of text"),
    (without(marks={"within": [""]}), "render/read_aloud.yaml: marks: within: must be a list of text"),
    (without(without_sound="hum"), "render/read_aloud.yaml: without_sound: must be one of say, skip"),
    (without(say=[{"say": "x"}]), "render/read_aloud.yaml: say: rule 1: needs match and say"),
    (without(say=[{"match": "a", "say": "b"}, "c"]), "render/read_aloud.yaml: say: rule 2: needs match and say"),
    (without(pauses={"short": "long"}), "render/read_aloud.yaml: pauses: short: must be a whole number of milliseconds"),
    (without(pauses={"long": True}), "render/read_aloud.yaml: pauses: long: must be a whole number of milliseconds"),
    (without(marks={"names": ["-"]}), "render/read_aloud.yaml: marks: names: must map each mark to its words"),
    (without(marks={"names": {"-": 1}}), "render/read_aloud.yaml: marks: names: must map each mark to its words"),
])
def test_a_malformed_file_names_the_file_and_the_key(tmp_path, conf, message):
    """@AC-read_aloud-5. The error names the file and the key at fault."""
    store, out = make(tmp_path, conf)
    with pytest.raises(site.RenderError) as e:
        read_aloud.apply(store, out, shell.ShellReport())
    assert str(e.value) == message


def test_a_file_with_only_what_is_needed_loads(tmp_path):
    """@AC-read_aloud-2 @AC-read_aloud-5. Wording and voices are enough; every page is then a reading page."""
    store, out = make(tmp_path, {"wording": WORDING, "voices": ["fx"]})
    rep = shell.ShellReport()
    read_aloud.apply(store, out, rep)
    assert rep.did == [("read aloud", "3 page(s)")] and "lectkit-read-aloud" in read(out, "skipped.html")


# -- the script's text functions --

@needs_node
def test_sentences(tmp_path):
    """@AC-read_aloud-6. Brackets, quotes and an initial don't end a part; a quoted sentence does."""
    end = ".!?;"
    got = run(tmp_path, [
        ["sentences", "One two. Three four! Five; six", end],
        ["sentences", "A gloss (who is it? asked) goes on. Next.", end],
        ["sentences", "Fx K. Stema wrote it. Done.", end],
        ["sentences", '"Stop." Then more. "not. split" here', end],
        ["sentences", "\u201cStop.\u201d \u201cGo on.\u201d no end", end],
        ["sentences", "No end v.2 here... Then. ", end],
        ["sentences", "all one, no stops", ""],
        ["sentences", "close ] alone. [ open. never closed", end],
    ])
    assert got[0] == ["One two.", "Three four!", "Five;", "six"]
    assert got[1] == ["A gloss (who is it? asked) goes on.", "Next."]
    assert got[2] == ["Fx K. Stema wrote it.", "Done."]
    assert got[3] == ['"Stop."', "Then more.", '"not. split" here']
    assert got[4] == ["\u201cStop.\u201d", "\u201cGo on.\u201d no end"]
    assert got[5] == ["No end v.2 here...", "Then."]
    assert got[6] == ["all one, no stops"]
    assert got[7] == ["close ] alone.", "[ open. never closed"]


@needs_node
def test_substitutions(tmp_path):
    """@AC-read_aloud-7. Each rule replaces its matches, in order, with groups shaped as the rule says."""
    rules = [{"match": r"\s*=\s*", "say": " fx-equals "},
             {"match": r"\b(fxid)\s+(\d+)", "flags": "gi", "say": "$1 ${spaced:2}"},
             {"match": r"(\d+(?:\.\d+)?)u\b", "say": "${round:1} fx-units"},
             {"match": r"\b[A-Z]{3,}\b", "say": "${sentence:0}"},
             {"match": r"(Q)(x)?", "say": "${lower:1}${lower:2}${fx:1}$9"},
             {"match": "(", "say": "never"},
             {"match": "first", "flags": "i", "say": "1st"}]
    got = run(tmp_path, [
        ["substitute", "a=b, FXID 402 at 7.6u; LOUD Q first First", rules],
        ["substitute", "kept", None],
        ["substitute", "9.4u and xu", [{"match": r"([\w.]+)u\b", "say": "${round:1}"}]],
        ["tidy", '.; Fx said: . It ended?. "Quoted" . More.. .'],
        ["balance", "left open ("], ["balance", ") closed first"], ["balance", "one) too many"],
        ["fill", "{n} of {total} {other}", {"n": 2, "total": 5}],
    ])
    assert got[0] == "a fx-equals b, Fxid 4 0 2 at 8 fx-units; Loud qQ 1st 1st"
    assert got[1] == "kept" and got[2] == "9 and x"
    assert got[3] == 'Fx said: It ended? "Quoted". More.'
    assert got[4:7] == ["left open", "closed first", "one too many"]
    assert got[7] == "2 of 5 {other}"


# -- walking a page --

BODY = ('<main><h1>Fx title</h1><div class="lectkit-read-aloud"></div>'
        '<p>One two. Three ' + lect("stema and", "ste\u00b7ma _") + ', four = five.</p>'
        '<p class="fx-skip">never</p><nav>never</nav><script>never()</script>'
        '<details><summary>Fx fold</summary><p>closed</p></details>'
        '<details open><summary>Fx open</summary><p>shown</p></details>'
        '<p hidden>never</p><p><span style="display:none">never</span>seen<br>after</p></main>')


@needs_node
def test_a_page_is_walked_into_parts(tmp_path):
    """@AC-read_aloud-8 @AC-read_aloud-14. Lect words are parts with their entries; skipped, closed and undisplayed elements give none."""
    got = run(tmp_path, [["create"], ["parts"], ["words", TABLES], ["parts"], ["parts", "h1"]], BODY)
    want = [{"text": "Fx title."}, {"text": "One two."}, {"text": "Three"},
            {"text": "stema", "entry": "ste\u00b7ma", "el": "SPAN", "punct": ","},
            {"text": "and"}, {"text": "four fx-equals five."}, {"text": "Fx open."}, {"text": "shown."},
            {"text": "seen after."}]
    assert got[1] == [{"text": "Fx title."}, {"text": "One two."}, {"text": "Three"},
                      {"text": "stema", "entry": "ste\u00b7ma", "el": "SPAN"},
                      {"text": "and, four fx-equals five."}, *want[6:]]
    assert got[3] == [*want[:3], {"text": "stema", "entry": "ste\u00b7ma", "el": "SPAN"},
                      {"text": "and, four fx-equals five."}, *want[6:]]
    assert got[4] == [{"text": "Fx title"}]


@needs_node
def test_words_are_found_as_the_tagging_found_them(tmp_path):
    """@AC-read_aloud-8. With the site's word finder a word is cut where the tagging cut it; entries that don't number the words are read as text."""
    body = ('<main><p>' + lect("(stema), stemb-x!", "ste\u00b7ma stemb\u00b7x") + ' '
            + lect("stema stemb", "ste\u00b7ma") + " " + lect("stema/stemb", "ste\u00b7ma stemb") + '</p></main>')
    got = run(tmp_path, [["create"], ["parts"], ["words", TABLES], ["parts"]], body)
    assert got[1] == [{"text": "stema", "entry": "ste\u00b7ma", "el": "SPAN", "punct": ","},
                      {"text": "stemb-x", "entry": "stemb\u00b7x", "el": "SPAN", "punct": "!"},
                      {"text": "stema stemb stema/stemb."}]
    assert got[3] == [{"text": "stema", "entry": "ste\u00b7ma", "el": "SPAN", "punct": ","},
                      {"text": "stemb-x", "entry": "stemb\u00b7x", "el": "SPAN", "punct": "!"},
                      {"text": "stema stemb"}, {"text": "stema", "entry": "ste\u00b7ma", "el": "SPAN"},
                      {"text": "stemb", "entry": "stemb", "el": "SPAN", "punct": "."}]


@needs_node
def test_text_that_is_never_lect_material(tmp_path):
    """@AC-read_aloud-9. A tagged word inside such an element is read with the text around it."""
    body = '<main><p>Fx old <span class="fx-plain">' + lect("stema", "ste\u00b7ma") + '</span> spelling</p></main>'
    got = run(tmp_path, [["create"], ["parts"]], body)
    assert got[1] == [{"text": "Fx old stema spelling."}]


TABLE = ('<main><table><thead><tr><th>Fx a</th><th>Fx b</th><th></th></tr></thead><tbody>'
         '<tr><td>x</td><td></td><td>' + lect("stema", "ste\u00b7ma") + '</td></tr><tr><th>y</th><td>z</td></tr>'
         '</tbody></table><table><tbody><tr><td>plain</td><td>cells</td></tr></tbody></table>'
         '<table><thead><tr><th></th><th>Fx c</th></tr></thead><tbody><tr><td>row</td><td>v</td></tr></tbody></table></main>')


@needs_node
def test_a_table_is_read_after_its_headers(tmp_path):
    """@AC-read_aloud-10. Each filled cell follows its header; with the rule off the cells are read as they stand."""
    got = run(tmp_path, [["create"], ["parts"]], TABLE)
    assert got[1] == [{"text": "Fx a, x;"}, {"text": "stema", "entry": "ste\u00b7ma", "el": "SPAN", "punct": "."},
                      {"text": "Fx a, y;"}, {"text": "Fx b, z."}, {"text": "plain."}, {"text": "cells."},
                      {"text": "row:"}, {"text": "Fx c, v."}]
    off = run(tmp_path, [["create"], ["parts"]], TABLE, conf=browser(tables={"header_first": False}))
    assert [p["text"] for p in off[1]][:4] == ["Fx a.", "Fx b.", "x.", "stema"]


@needs_node
def test_a_mark_on_its_own_is_said_by_name(tmp_path):
    """@AC-read_aloud-16. An element showing one mark is read as the mark's words; other code is read as it is."""
    body = "<main><p>Fx the <code>-</code> and <code>x-y</code> and <em style=\"display:inline-block\">boxed</em>in</p></main>"
    got = run(tmp_path, [["create"], ["parts"]], body)
    assert got[1] == [{"text": "Fx the fx-dash and x-y and boxed in."}]
    bare = run(tmp_path, [["bare"]], body, conf={"wording": WORDING, "voices": ["fx"]})
    assert bare[0] == [{"text": "Fx the - and x-y and boxedin."}]


# -- the control --

READ = ('<main><h1>Fx title</h1><p>One. ' + lect("stema", "ste\u00b7ma") + ', two; '
        + lect("stemb", "stemb") + '</p><p><a href="x.html">a link</a> last words here</p></main>'
        '<div class="lectkit-read-aloud" data-words="assets/words.json" data-finder="assets/lk_words.js"></div>')
VOICES = [{"lang": "fx-BB", "name": "v0"}, {"lang": "FX-aa", "name": "v1"}]


@needs_node
def test_the_control_starts_pauses_steps_and_stops(tmp_path):
    """@AC-read_aloud-12. The store's labels, the position pattern, pause, step, stop, Escape and the voice."""
    got = run(tmp_path, [
        ["boot"], ["snapshot"],
        ["press", ".lectkit-read-aloud-start"], ["flush"], ["snapshot"],          # 4: reading part 1
        ["press", ".lectkit-read-aloud-toggle"], ["snapshot"],                    # 6: paused
        ["press", ".lectkit-read-aloud-forward"], ["press", ".lectkit-read-aloud-forward"], ["snapshot"],   # 9: paused at part 3
        ["press", ".lectkit-read-aloud-toggle"], ["flush"], ["snapshot"],         # 12: resumed, speaking part 3
        ["press", ".lectkit-read-aloud-back"], ["flush"], ["snapshot"],           # 15: playing part 2, the lect word
        ["press", ".lectkit-read-aloud-stop", 0, True], ["snapshot"],             # 17: stopped
        ["press", ".lectkit-read-aloud-start"], ["flush"], ["key", "Enter"], ["key", "Escape"], ["snapshot"],   # 22
        ["press", ".lectkit-read-aloud-start"], ["flush"], ["press", ".lectkit-read-aloud-start"], ["snapshot"],             # 26
    ], READ, voices=VOICES, sound={}, hold=True, script_src="assets/lk_read_aloud.js?v=1", height=30)
    idle, first, paused, third, resumed, back, stopped, escaped, again = (got[i] for i in (1, 4, 6, 9, 12, 15, 17, 22, 26))
    assert got[0] is True and idle["button"] == {"text": "Fx start", "pressed": "false"}
    assert idle["notice"] == " Fx <notice> & more" and idle["bar"] is None
    assert idle["mount_after"] == "H1" and idle["mount_in"] == "MAIN"
    assert idle["links"] == ["assets/lk_read_aloud.css"]
    assert idle["api"] == ["parts", "start", "state", "stop"]
    assert idle["state"] == {"can_speak": True, "reading": False, "paused": False, "index": 0, "total": 0}
    assert first["button"] == {"text": "Fx stop", "pressed": "true"}
    assert first["bar"] == {"label": "Fx bar", "pos": "Fx 1 of 6", "buttons": [
        {"text": "Fx back", "label": "Fx back one", "disabled": True},
        {"text": "Fx pause", "label": None, "disabled": False},
        {"text": "Fx on", "label": "Fx on one", "disabled": False},
        {"text": "Fx end", "label": None, "disabled": False}]}
    assert first["spoken"] == ["Fx title."] and first["voices"] == [["v1", "FX-aa"]] and first["lit"] == ["Fx title"]
    assert first["stopped"] == 1 and first["state"]["total"] == 6
    assert paused["bar"]["pos"] == "Fx held at 1 of 6" and paused["bar"]["buttons"][1]["text"] == "Fx resume"
    assert paused["spoken"] == ["Fx title."] and paused["lit"] == []
    assert paused["state"] == {"can_speak": True, "reading": True, "paused": True, "index": 0, "total": 6}
    assert third["bar"]["pos"] == "Fx held at 3 of 6" and third["spoken"] == ["Fx title."]
    assert resumed["bar"]["pos"] == "Fx 3 of 6" and resumed["played"] == ["ste\u00b7ma"]
    assert back["bar"]["pos"] == "Fx 2 of 6" and back["spoken"][-1] == "One."
    assert stopped["bar"] is None and stopped["button"] == {"text": "Fx start", "pressed": "false"}
    assert stopped["state"]["reading"] is False and stopped["padding"] == ""
    assert escaped["bar"] is None and escaped["button"]["text"] == "Fx start"
    assert again["bar"] is None and again["state"]["reading"] is False


@needs_node
def test_the_toolbar_is_one_tab_stop(tmp_path):
    """@AC-read_aloud-12. Arrow keys, Home and End move between the buttons, passing over a disabled one; the tab stop never rests on one."""
    got = run(tmp_path, [
        ["boot"], ["press", ".lectkit-read-aloud-start"], ["flush"], ["snapshot"],            # 3: part 1, back disabled
        ["keyon", ".lectkit-read-aloud-toggle", 0, "ArrowLeft"], ["snapshot"],                 # 5: past back, to stop
        ["keyon", ".lectkit-read-aloud-stop", 0, "ArrowRight"], ["snapshot"],                  # 7: past back, to pause
        ["keyon", ".lectkit-read-aloud-toggle", 0, "End"], ["keyon", ".lectkit-read-aloud-stop", 0, "Home"], ["snapshot"],   # 10
        ["keyon", ".lectkit-read-aloud-toggle", 0, "ArrowRight"], ["keyon", ".lectkit-read-aloud-forward", 0, "x"], ["snapshot"],   # 13: on forward
        ["step", 9], ["snapshot"],                                                # 15: last part, forward disabled
        ["keyon", ".lectkit-read-aloud-position", 0, "End"],
    ], READ, voices=VOICES, sound={}, hold=True)
    assert got[3]["tabs"] == ["-1", "0", "-1", "-1"]
    assert got[4]["prevented"] is True and got[5]["focus"] == "lectkit-read-aloud-stop" and got[5]["tabs"] == ["-1", "-1", "-1", "0"]
    assert got[7]["focus"] == "lectkit-read-aloud-toggle" and got[10]["focus"] == "lectkit-read-aloud-toggle"
    assert got[12]["prevented"] is False and got[13]["focus"] == "lectkit-read-aloud-forward" and got[13]["tabs"] == ["-1", "-1", "0", "-1"]
    assert got[15]["bar"]["pos"] == "Fx 6 of 6" and got[15]["bar"]["buttons"][2]["disabled"] is True
    assert got[15]["focus"] == "lectkit-read-aloud-toggle" and got[15]["tabs"] == ["-1", "0", "-1", "-1"]
    assert got[16]["prevented"] is False


@needs_node
def test_reading_runs_to_the_end(tmp_path):
    """@AC-read_aloud-11 @AC-read_aloud-14. Lect words go to the sound, the mark after one is a pause, and the control resets at the end."""
    got = run(tmp_path, [["boot"], ["press", ".lectkit-read-aloud-start"], ["flush", 60], ["snapshot"]],
              READ, voices=[{"lang": "zz", "name": "v9"}], sound={"unspeakable": ["stemb"]})
    done = got[3]
    assert done["played"] == ["ste\u00b7ma"]
    assert done["spoken"] == ["Fx title.", "One.", "two;", "stemb", "a link last words here."]
    assert done["voices"][0] == [None, "fx-AA"]
    assert done["waits"] == [10, 20] and done["bar"] is None and done["button"]["text"] == "Fx start"
    assert done["lit"] == [] and done["state"]["reading"] is False


@needs_node
def test_a_lect_word_while_it_plays(tmp_path):
    """@AC-read_aloud-11. The word's element is marked while its clip plays, and stopping cuts the clip off."""
    body = '<main><p>' + lect("stema", "ste\u00b7ma") + '</p></main><div class="lectkit-read-aloud"></div>'
    got = run(tmp_path, [["boot"], ["start"], ["flush"], ["snapshot"], ["stop"], ["end"], ["flush"], ["snapshot"],
                         ["start"], ["flush"], ["end"], ["flush"], ["snapshot"]],
              body, sound={"fails": True}, hold=True)
    assert got[1] is True and got[3]["played"] == ["ste\u00b7ma"] and got[3]["lit"] == ["stema"]
    assert got[3]["mount_in"] == "MAIN" and got[3]["mount_after"] is None
    assert got[7]["lit"] == [] and got[7]["stopped"] == 2 and got[7]["state"]["reading"] is False
    assert got[12]["played"] == ["ste\u00b7ma", "ste\u00b7ma"] and got[12]["state"]["reading"] is False


@needs_node
@pytest.mark.parametrize("rule, sound, spoken", [("say", None, ["stema"]), ("skip", None, []),
                                                 ("skip", {"unspeakable": ["ste\u00b7ma"]}, [])])
def test_a_lect_word_with_no_sound(tmp_path, rule, sound, spoken):
    """@AC-read_aloud-11. Without a clip the word is spoken by the system voice or left out, as the store says."""
    body = '<main><p>' + lect("stema", "ste\u00b7ma") + '</p></main><div class="lectkit-read-aloud"></div>'
    job = {"sound": sound} if sound else {}
    got = run(tmp_path, [["boot"], ["start"], ["flush", 20], ["snapshot"]], body,
              conf=browser(without_sound=rule), **job)
    assert got[3]["spoken"] == spoken and got[3]["played"] == [] and got[3]["state"]["reading"] is False


@needs_node
def test_no_system_voice_shows_nothing(tmp_path):
    """@AC-read_aloud-13. No control, and the parts can still be listed."""
    got = run(tmp_path, [["boot"], ["snapshot"], ["page_parts"], ["start"]], READ, speech=False)
    assert got[0] is True and got[1]["button"] is None and got[1]["bar"] is None
    assert got[1]["state"]["can_speak"] is False and got[1]["mount_in"] == "BODY"
    assert [p["text"] for p in got[2]][:3] == ["Fx title.", "One.", "stema"] and got[3] is False


@needs_node
def test_a_page_with_no_mount_or_a_broken_one(tmp_path):
    """@AC-read_aloud-13. A page without the mount, or whose configuration can't be read, gets nothing; an empty page starts nothing."""
    assert run(tmp_path, [["boot"], ["snapshot"]], "<main><p>x</p></main>")[1]["api"] is None
    broken = run(tmp_path, [["boot"], ["snapshot"]], '<div class="lectkit-read-aloud"></div>', conf="{not json")
    assert broken[0] is False and broken[1]["button"] is None
    empty = run(tmp_path, [["boot"], ["start"], ["pause"], ["resume"], ["step", 1], ["snapshot"]],
                '<div class="lectkit-read-aloud"></div>', conf={"wording": WORDING, "voices": []})
    assert empty[1] is False and empty[5]["bar"] is None and empty[5]["mount_in"] == "BODY"


@needs_node
def test_a_click_moves_the_reading(tmp_path):
    """@AC-read_aloud-15. A click on a lect word or on text reads from there; links and controls keep their own behaviour."""
    body = ('<main><h1>Fx title</h1><p>First one. Second one. Third one.</p><p>x ' + lect("stema", "ste\u00b7ma")
            + ' y <a href="x.html">a link</a></p></main><div class="lectkit-read-aloud"></div>')
    got = run(tmp_path, [
        ["boot"], ["click", "p"], ["press", ".lectkit-read-aloud-start"], ["flush"],
        ["click", "span"], ["flush"], ["snapshot"],                    # 6: the lect word
        ["click", "a"], ["snapshot"],                                  # 8: a link: nothing moves
        ["click", "p", 0, "caret", 14], ["flush"], ["snapshot"],       # 11: the sentence under the pointer
        ["press", ".lectkit-read-aloud-toggle"], ["click", "h1", 0, "range", 0], ["snapshot"],   # 14: paused, moved
        ["click", "h1", 0, None, 0, {"button": 2}], ["click", ".lectkit-read-aloud-position"], ["click", ".lectkit-read-aloud-notice"],
        ["click", "p", 1], ["snapshot"],                               # 19: a container: its first part
        ["click", ".lectkit-read-aloud-start"], ["snapshot"],
    ], body, voices=VOICES, sound={}, hold=True)
    assert got[1] == {"prevented": False, "stopped": False}
    assert got[4] == {"prevented": True, "stopped": True}
    assert got[6]["played"] == ["ste\u00b7ma"] and got[6]["bar"]["pos"] == "Fx 6 of 7"
    assert got[7] == {"prevented": False, "stopped": False} and got[8]["bar"]["pos"] == "Fx 6 of 7"
    assert got[11]["bar"]["pos"] == "Fx 3 of 7" and got[11]["spoken"][-1] == "Second one."
    assert got[14]["bar"]["pos"] == "Fx held at 1 of 7"
    assert [got[i]["stopped"] for i in (15, 16, 17)] == [False, False, False]
    assert got[19]["bar"]["pos"] == "Fx held at 5 of 7"
    assert got[21]["bar"] is None


@needs_node
def test_the_sites_word_finder_is_fetched(tmp_path):
    """@AC-read_aloud-8. The script loads the site's word finder and tables, and goes on without them when they can't be had."""
    body = '<main><p>' + lect("(stema)", "ste\u00b7ma") + '</p></main>' + READ[READ.index('<div class="lectkit-read-aloud"'):]
    for job in ({}, {"finder_on_page": True}):
        got = run(tmp_path, [["boot"], ["flush"], ["snapshot"], ["page_parts"]], body, tables=TABLES, **job)
        assert got[2]["fetched"] == ["assets/words.json"] and got[3][0]["entry"] == "ste\u00b7ma"
    for job in ({"finder_fails": True}, {"no_tables": True}):
        got = run(tmp_path, [["boot"], ["flush"], ["snapshot"], ["page_parts"]], body, tables=TABLES, **job)
        assert got[3] == [{"text": "stema", "entry": "ste\u00b7ma", "el": "SPAN", "punct": "."}]


PARTS = ('<main><h1>Fx title</h1><section class="fx-part"><h2>One</h2><p>First part.</p></section>'
         '<section class="fx-part"><p>Second part. More.</p></section></main>'
         '<div class="lectkit-read-aloud" data-words="assets/words.json" data-finder="assets/lk_words.js"></div>')
PART_CONF = {"parts": {"each": ["section.fx-part", ".fx-part"], "place": ["h2"]},
             "wording": {**WORDING, "part_start": "Fx part"}}


@needs_node
def test_a_page_of_parts_has_a_control_on_each(tmp_path):
    """@AC-read_aloud-17. A button on each part and none for the whole; one part is read at a time."""
    conf = browser(**PART_CONF)
    got = run(tmp_path, [
        ["boot"], ["buttons"],
        ["press", ".lectkit-read-aloud-part", 1], ["flush"], ["buttons"], ["snapshot"],      # 5: reading the second part
        ["press", ".lectkit-read-aloud-part", 0], ["flush"], ["buttons"], ["snapshot"],      # 9: the first, the second stopped
        ["press", ".lectkit-read-aloud-part", 0], ["buttons"], ["snapshot"],                 # 12: stopped by its own button
        ["press", ".lectkit-read-aloud-part", 0], ["flush"], ["key", "Escape"], ["buttons"],  # 16: stopped by Escape
    ], PARTS, conf, voices=VOICES, sound={}, hold=True)
    assert got[1] == [["Fx part", "false", "H2", "SECTION"], ["Fx part", "false", None, "SECTION"]]
    assert [b[:2] for b in got[4]] == [["Fx part", "false"], ["Fx stop", "true"]]
    assert got[5]["spoken"] == ["Second part."] and got[5]["state"]["total"] == 2 and got[5]["button"]["text"] == "Fx part"   # the first start button on the page is a part's
    assert [b[:2] for b in got[8]] == [["Fx stop", "true"], ["Fx part", "false"]]
    assert got[9]["spoken"][-1] == "One." and got[9]["state"]["total"] == 2
    assert [b[:2] for b in got[11]] == [["Fx part", "false"], ["Fx part", "false"]] and got[12]["state"]["reading"] is False
    assert [b[:2] for b in got[16]] == [["Fx part", "false"], ["Fx part", "false"]]
    whole = run(tmp_path, [["boot"], ["buttons"], ["snapshot"]], READ, conf, voices=VOICES, sound={})
    assert whole[1] == [] and whole[2]["button"] == {"text": "Fx start", "pressed": "false"}


@pytest.mark.parametrize("change, message", [
    ({"parts": {"each": ["section"]}}, "render/read_aloud.yaml: wording: part_start: is needed where the file has parts"),
    ({"parts": {"place": ["h2"]}, "wording": {**WORDING, "part_start": "Fx"}}, "render/read_aloud.yaml: parts: each: is needed"),
    ({"parts": {"each": "section"}}, "render/read_aloud.yaml: parts: each: must be a list of text"),
    ({"parts": {"each": ["section"], "place": [1]}}, "render/read_aloud.yaml: parts: place: must be a list of text"),
    ({"parts": ["section"]}, "render/read_aloud.yaml: parts: is not the shape the kit reads"),
])
def test_parts_need_their_label(tmp_path, change, message):
    """@AC-read_aloud-17. Parts with no label, or selectors that aren't text, are an error naming the file and the key."""
    store, _ = make(tmp_path, without(**change))
    with pytest.raises(site.RenderError) as e:
        read_aloud.load_config(store)
    assert str(e.value) == message
    store, _ = make(tmp_path / "ok", without(**PART_CONF))
    assert read_aloud.load_config(store)["parts"]["place"] == ["h2"]
