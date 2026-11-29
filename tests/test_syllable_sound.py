"""Tests for the sound of marked words, on abstract fixture stores (tier fx-open, made-up
graphemes, symbols, manners, numbers and wording). A fixture stage fills the tables the
sound model reads, with the columns the model stage gives them. The engine's scripts are
run under Node by tests/js/sound_node.js; those tests are skipped where Node is absent."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from lectkit import db, pipeline, site, sound  # noqa: E402
from lectkit.phonetics import Phonology, Rule  # noqa: E402
from lectkit.pipeline import Stage  # noqa: E402
from lectkit.site import RenderError  # noqa: E402
from lectkit.syllables import Syllabifier  # noqa: E402

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")
HELPER = ROOT / "tests/js/sound_node.js"
ASSETS = ROOT / "lectkit/assets"

DDL = """
CREATE TABLE model_file (path TEXT NOT NULL, format TEXT, tier TEXT NOT NULL);
CREATE TABLE grapheme (file TEXT NOT NULL, grapheme TEXT NOT NULL, ord INTEGER NOT NULL,
    kind TEXT, tier TEXT NOT NULL);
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
CREATE TABLE phon_contour (file TEXT NOT NULL, syllables TEXT NOT NULL, long_at TEXT NOT NULL,
    confidence TEXT, data TEXT NOT NULL, tier TEXT NOT NULL);
"""
F, O = "paradigm/fx-sounds.yaml", "paradigm/fx-letters.yaml"
MARK = "·"

# phoneme, type, manner, length, phonetic
SEGMENTS = [
    ("a", "vowel", None, "fx-brief", "A"), ("aa", "vowel", None, "fx-held", "AA"),
    ("i", "vowel", None, "fx-brief", "I"),
    ("t", "fx-other", "fx-shut", None, "T"), ("k", "fx-other", "fx-shut", None, "K"),
    ("m", "fx-other", "fx-hum", None, "M"), ("n", "fx-other", "fx-hum", None, "N"),
    ("ng", "fx-other", "fx-hum", None, "NG"), ("l", "fx-other", "fx-flow", None, "L"),
    ("rr", "fx-other", "fx-roll", None, "RR"), ("w", "fx-other", "fx-slide", None, "W"),
    ("s", "fx-other", "fx-hiss", None, "S"),
    ("q", "fx-other", "fx-odd", None, "Q"),          # no class maps its manner
    ("h", "fx-other", "fx-hum", None, "H"),          # a class, and no targets for its symbol
    ("x", "fx-other", "fx-hum", None, None),         # no symbol at all
]
RULES = [
    ("r-open", ["a"], "E", "on", {"right": ["n"], "syllable": "second"}),
    ("r-tap", ["rr"], "R1", "on", {"between_vowels": True}),
    ("r-off", ["i"], "Z", "off", {}),
    ("r-end", ["m", "zz"], {"m": "MM"}, "on", {"word_final": True}),
]
CONTOURS = [
    ("2", "fx-none", {"pitch": {"median": [0.5, -0.5]}, "loudness": {"median": [1.0, -1.0]},
                      "length": {"median": [4.0, -4.0]}}),
    ("2", "2", {"pitch": {"median": [0.2, -0.2]}, "loudness": {"median": [0.0, 0.0]},
                "length": {"median": [-30.0, 30.0]}}),
    ("2", "fx-late", {"confidence": "none"}),
    ("3", "fx-none", {"pitch": {"median": [0.1, 0.2]}}),
]
RECORDS = [
    (F, "fx-shape", "engine", {"on": True, "off": False, "range": [1200, 2300], "gap": 350, "front": 1700,
                               "edge_in": {"t": 1500, "n": 1850}, "edge_out": {"n": 1750},
                               "zeros": {"m": [1000, 150], "n": [1300, 200]}, "dip": 1.7, "text": "fx"}),
    (F, "fx-tune", "start", 120.0), (F, "fx-tune", "start", 118.0), (F, "fx-tune", "held_ms", 130),
    (F, "fx-tune", "words", "high"), (F, "fx-tune", "pole", [270, 100]),
    (F, "fx-measures", "open", {"A": {"f": [500, 1400, 2200], "n": 9}, "note": "text"}),
    (F, "fx-measures", "shut", {"t": {"f": [300, 1400, 2300], "closure_ms": 20}, "k": {},
                                "zz": {"f": [1, 2, 3], "closure_ms": 5}}),
    (F, "fx-measures", "lengths", {"each": {"w": {"ms": 90.0}, "m": {"ms": 108.0}},
                                   "applied": ["w"]}),
    (O, "break_marker", None, "."), (O, "segment_markers", None, "-"),
    (O, "fold", "case", True), (O, "fold", "marks", True),
]

CONF = """\
enabled: true
wording:
  label: "Made by rule & not a recording"
  note: "Press a word <to> hear it."
  what: Fixture sound, made by rule.
  word: Whole
  syllables: Parts
  previous: Back
  next: "On"
  close: Shut
classes:
  vowel: {type: [vowel]}
  stop: {manner: [fx-shut]}
  nasal: {manner: fx-hum, type: [fx-other]}
  liquid: {manner: [fx-flow]}
  trill: {manner: [fx-roll]}
  glide: {manner: [fx-slide]}
  fricative: {manner: [fx-hiss]}
  tap: {}
long: [fx-held]
voice:
  pitch_start: {section: fx-tune, key: start}
  pitch_end: 96
  declination: 1.5
  upper_formants: [[3400, 300]]
  flutter: 0.25
  closing_phase: 0.05
  burst: {level: 31, bypass: 13}
  nasal: {pole: {section: fx-tune, key: pole}, zero: 450}
timing:
  vowel_ms: {short: 70, long: {section: fx-tune, key: held_ms}}
  final_vowel: {short: [1.2, 1.1], long: 0.9}
  minimum_vowel_ms: 45
  length_contrast: 1.3
  coda_weight: 0.2
  minimum_closure_ms: 20
  post_pause_voiced: 0.4
  voiced_release: true
defaults:
  vowel: {bandwidths: [80, 110, 170], level: 80}
  stop: {bandwidths: [120, 160, 220], level: 48, ms: 55, burst_ms: 12, release_level: 70}
  nasal: {bandwidths: [150, 200, 250], level: 70, ms: 75}
  liquid: {bandwidths: [90, 120, 180], level: 76, ms: 70}
  glide: {bandwidths: [90, 120, 180], level: 76, ms: 60}
  trill: {bandwidths: [90, 130, 190], level: 74, ms: 110, rate: 27, depth: 16}
  tap: {bandwidths: [90, 130, 190], level: 60, ms: 38}
  fricative: {bandwidths: [120, 160, 220], ms: 90}
sounds:
  A: {formants: [600, 1200, 2400]}
  AA: {formants: [700, 1100, 2400]}
  I: {formants: [300, 2200, 2900]}
  E: {formants: [500, 1800, 2600], ms: 80}
  T: {formants: [300, 1800, 2700], burst: [3800, 1600]}
  K: {formants: [300, 1600, 2400], burst: [1700, 900], voiced: false, burst_ms: 18}
  M: {formants: [250, 1100, 2200]}
  MM: {formants: [250, 1000, 2200]}
  N: {formants: [250, 1700, 2700]}
  NG: {formants: [250, 1500, 2400]}
  L: {formants: [350, 1200, 2600]}
  RR: {formants: [400, 1300, 2200]}
  R1: {class: tap, formants: [400, 1400, 2300]}
  W: {formants: [300, 700, 2200]}
  S: {formants: [300, 1700, 2600], burst: [4000, 1500], voiced: false}
measured:
  formants:
    - {section: fx-measures, key: open, by: phonetic, field: f}
    - {section: fx-measures, key: shut, by: grapheme, field: f}
  durations:
    - {section: fx-measures, key: lengths, path: [each], by: grapheme, field: ms, only: [applied]}
  closures:
    - {section: fx-measures, key: shut, by: grapheme, field: closure_ms}
contours: {none: fx-none, later: fx-late, below: 5}
"""


def make(tmp_path, conf: str | None = CONF, segments=SEGMENTS, rules=RULES, places: dict | None = None) -> Path:
    """A fixture store with a sealed database and, unless None, a sound file."""
    store = tmp_path / "fx-open"
    store.mkdir(parents=True)

    def fill(ctx):
        tier = ctx.sources[-1].tier
        put = lambda table, *v: ctx.con.execute(      # noqa: E731
            f"INSERT INTO {table} VALUES ({', '.join('?' * (len(v) + 1))})", (*v, tier))
        put("model_file", F, "phonology")
        put("model_file", O, "orthography")
        for n, (ph, kind, manner, length, sym) in enumerate(segments):
            put("grapheme", O, ph, n, None)
            put("phon_segment", F, ph, n, kind, (places or {}).get(ph), manner, length, ph, sym, "[]", None, "{}")
        put("phon_resolution", F, "fx-read", 0, "n", json.dumps(["k"]), "ng", None, "{}")
        for n, (rid, segs, becomes, default, env) in enumerate(rules):
            put("phon_rule", F, rid, n, json.dumps(segs), json.dumps(becomes), default, None,
                json.dumps(env), "{}")
        for count, long_at, data in CONTOURS:
            put("phon_contour", F, count, long_at, None, json.dumps(data))
        for n, (file, section, key, data) in enumerate(RECORDS):
            put("model_record", None, file, "phonology" if file == F else "orthography", section,
                key, n, json.dumps(data))

    reg, audience = pipeline.single_store(store)
    pipeline.build(reg, audience, [Stage("fx-sounds", DDL, fill)])
    if conf is not None:
        write(store, conf)
    return store


def write(store: Path, conf: str) -> None:
    f = store / "render/sound.yaml"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(conf, encoding="utf-8")


def built(store: Path) -> dict:
    con = db.connect_ro(store)
    try:
        return sound.model(con, sound.load_config(store))
    finally:
        con.close()


def stops(tmp_path, old: str, new: str, *said: str, **kw) -> None:
    """The model stops, naming the file and each of `said`, when `old` in the fixture file
    is `new`."""
    assert old in CONF
    store = make(tmp_path, CONF.replace(old, new), **kw)
    with pytest.raises(RenderError) as e:
        built(store)
    assert "render/sound.yaml" in str(e.value)
    for text in said:
        assert text in str(e.value)


def rep():
    return SimpleNamespace(did=[], counts=Counter())


# --- the store's file ------------------------------------------------------------------------

def test_no_file_or_off(tmp_path):
    """@AC-syllable_sound-1. Nothing is offered, changed or reported without the file, or with it off."""
    for n, conf in enumerate((None, CONF.replace("enabled: true", "enabled: false"))):
        store = make(tmp_path / str(n), conf)
        assert sound.load_config(store) is None
        con = db.connect_ro(store)
        assert sound.files(con, store) == {}
        con.close()
        out = store / "renderings"
        out.mkdir()
        page = out / "p.html"
        page.write_text('<html><head></head><body><b data-syl="ka">ka</b></body></html>', encoding="utf-8")
        r = rep()
        sound.apply(store, out, r)
        assert "lectkit-sound" not in page.read_text(encoding="utf-8") and not r.did and not r.counts
        assert sound.check(store) == []


@pytest.mark.parametrize("old, new, said", [
    (CONF, "- a list\n", ["must be a mapping"]),
    (CONF, "enabled: [true\n", ["not valid YAML"]),
    ("wording:\n", "wording: words\nworded:\n", ["wording", "mapping"]),
    ('  label: "Made by rule & not a recording"\n', "", ["wording: label"]),
    ("  close: Shut\n", "  close: 3\n", ["wording: close"]),
    ("classes:\n", "classes: {}\nclassed:\n", ["classes", "mapping"]),
    ("  tap: {}\n", "  fx-buzz: {}\n", ["classes: fx-buzz", "no such class"]),
    ("  tap: {}\n", "  tap: [fx-roll]\n", ["classes: tap", "mapping"]),
    ("stop: {manner: [fx-shut]}", "stop: {fx-way: [fx-shut]}", ["classes: stop: fx-way", "no such field"]),
    ("measured:\n  formants:", "measured: [a]\nmeasure:\n  formants:", ["measured", "mapping"]),
])
def test_file_the_kit_cannot_read(tmp_path, old, new, said):
    """@AC-syllable_sound-2. The message names the file and the key at fault."""
    store = make(tmp_path, CONF.replace(old, new))
    with pytest.raises(RenderError) as e:
        sound.load_config(store)
    assert "render/sound.yaml" in str(e.value)
    for text in said:
        assert text in str(e.value)


# --- the model -------------------------------------------------------------------------------

def test_segment_classes(tmp_path):
    """@AC-syllable_sound-3. A segment takes the class its description maps to, or none."""
    m = built(make(tmp_path))
    seg = m["segments"]
    assert seg["t"] == {"class": "stop", "phonetic": "T", "vowel": False, "long": False}
    assert seg["m"]["class"] == "nasal" and seg["rr"]["class"] == "trill" and seg["s"]["class"] == "fricative"
    assert seg["aa"] == {"class": "vowel", "phonetic": "AA", "vowel": True, "long": True}
    assert seg["q"]["class"] is None        # no mapping names its manner
    assert seg["h"]["class"] is None        # a class, and its symbol has no targets
    assert seg["x"]["class"] is None and seg["x"]["phonetic"] is None
    assert "Q" not in m["sounds"] and "H" not in m["sounds"]
    assert m["sounds"]["K"] == {"class": "stop", "f": [300.0, 1600.0, 2400.0], "long": False,
                                "bw": [120.0, 160.0, 220.0], "ms": 55.0, "voiced": False,
                                "burst": [1700.0, 900.0], "burst_ms": 18.0, "release_level": 70.0}
    assert m["sounds"]["RR"]["rate"] == 27.0 and m["sounds"]["RR"]["depth"] == 16.0
    assert m["sounds"]["R1"]["class"] == "tap" and m["sounds"]["R1"]["ms"] == 38.0


def test_numbers_from_the_model(tmp_path):
    """@AC-syllable_sound-4. Pointed-to numbers are the model's, over the borrowed defaults."""
    m = built(make(tmp_path))
    assert m["voice"]["pitch_start"] == 118.0 and m["voice"]["pitch_end"] == 96.0   # the last record
    assert m["voice"]["lead_ms"] == 40.0 and m["voice"]["upper_formants"] == [[3400.0, 300.0]]
    assert m["voice"]["burst"] == {"level": 31.0, "bypass": 13.0}
    assert m["voice"]["nasal"] == {"pole": [270.0, 100.0], "zero": 450.0}
    assert m["sounds"]["A"]["f"] == [500.0, 1400.0, 2200.0]      # measured, by phonetic symbol
    assert m["sounds"]["T"]["f"] == [300.0, 1400.0, 2300.0]      # measured, by grapheme
    assert m["sounds"]["I"]["f"] == [300.0, 2200.0, 2900.0]      # the file's own
    assert m["sounds"]["AA"]["ms"] == 130.0 and m["sounds"]["A"]["ms"] == 70.0
    assert m["sounds"]["E"]["ms"] == 80.0 and m["sounds"]["E"]["long"] is False
    assert m["durations"] == {"w": 90.0}                         # m is measured and not applied
    assert m["closures"] == {"t": 20.0}
    assert m["timing"]["final_vowel"] == {"short": 1.32, "long": 0.9}
    assert m["timing"]["voiced_release"] is True and m["timing"]["post_pause_voiced"] == 0.4


def test_sparse_file(tmp_path):
    """@AC-syllable_sound-4. A file that states little gets the engine's neutral settings."""
    conf = CONF[:CONF.index("voice:")] + (
        "voice: {pitch_start: 110, pitch_end: 100}\n"
        "sounds:\n  A: {formants: [600, 1200, 2400], bandwidths: [80, 110, 170], level: 80, ms: 70}\n")
    m = built(make(tmp_path, conf))
    assert set(m["sounds"]) == {"A"} and "burst" not in m["voice"] and "nasal" not in m["voice"]
    assert m["voice"]["declination"] == 0.0 and m["voice"]["upper_formants"] == []
    assert m["timing"]["final_vowel"] == {"short": 1.0, "long": 1.0} and m["timing"]["voiced_release"] is False
    assert m["durations"] == {} and "contours" not in m
    assert m["what"] == "Fixture sound, made by rule."


@pytest.mark.parametrize("old, new, said", [
    ("key: start}", "key: fx-absent}", ["voice: pitch_start", "'fx-tune'", "'fx-absent'"]),
    ("key: start}", "key: start, path: [deep]}", ["voice: pitch_start", "no 'deep'"]),
    ("key: start}", "key: words}", ["voice: pitch_start", "expected a number"]),
    ("  pitch_end: 96\n", "", ["voice: pitch_end", "needed"]),
    ("pitch_end: 96", "pitch_end: true", ["voice: pitch_end", "expected a number"]),
    ("upper_formants: [[3400, 300]]", "upper_formants: [[3400]]", ["voice: upper_formants", "list of 2"]),
    ("key: open, by: phonetic", "key: open, by: fx-sound", ["measured: formants: 1", "phonetic or grapheme"]),
    ("key: open, by: phonetic", "key: lengths, path: [applied], by: phonetic", ["measured: formants: 1", "not a mapping"]),
    ("only: [applied]", "only: [each]", ["measured: durations: 1", "list"]),
    ("field: closure_ms}", "field: f}", ["measured: closures: 1", "expected a number"]),
    ("final_vowel: {short: [1.2, 1.1]", "final_vowel: {short: [1.2, fast]", ["timing: final_vowel: short"]),
])
def test_pointer_the_model_lacks(tmp_path, old, new, said):
    """@AC-syllable_sound-5. The message names the key, and the section and key looked for."""
    stops(tmp_path, old, new, *said)


@pytest.mark.parametrize("old, new, said", [
    ("  vowel: {bandwidths: [80, 110, 170], level: 80}\n", "", ["sounds: A", "bandwidths"]),
    ("  nasal: {bandwidths: [150, 200, 250], level: 70, ms: 75}\n",
     "  nasal: {bandwidths: [150, 200, 250], level: 70}\n", ["sounds: M", "needs ms"]),
    ("vowel: {bandwidths: [80, 110, 170], level: 80}", "vowel: {bandwidths: [80, 110, 170]}",
     ["sounds: A", "needs level"]),
    ("T: {formants: [300, 1800, 2700], burst: [3800, 1600]}", "T: {formants: [300, 1800, 2700]}", ["sounds: T", "burst"]),
    ("level: 48, ms: 55, burst_ms: 12,", "level: 48, ms: 55,", ["sounds: T", "burst_ms"]),
    ("level: 74, ms: 110, rate: 27,", "level: 74, ms: 110,", ["sounds: RR", "needs rate"]),
    ("  burst: {level: 31, bypass: 13}\n", "", ["voice: burst", "needed"]),
    ("burst: {level: 31, bypass: 13}", "burst: {level: 31}", ["voice: burst: bypass"]),
    ("R1: {class: tap,", "R1: {class: fx-buzz,", ["sounds: R1: class", "no such class"]),
    ("A: {formants: [600, 1200, 2400]}", "A: {formants: [600, 1200]}", ["sounds: A: formants"]),
])
def test_sound_missing_a_number(tmp_path, old, new, said):
    """@AC-syllable_sound-6. The message names the symbol's key and what it needs."""
    if old.startswith("A: "):       # the vowel's own targets count only when none are measured
        new_conf = CONF.replace(old, new).replace("    - {section: fx-measures, key: open, by: phonetic, field: f}\n", "")
        store = make(tmp_path, new_conf)
        with pytest.raises(RenderError) as e:
            built(store)
        assert all(text in str(e.value) for text in said)
    else:
        stops(tmp_path, old, new, *said)


def test_readings_and_rules(tmp_path):
    """@AC-syllable_sound-7. Readings and the rules that are on are carried unchanged; a rule that is off is not."""
    m = built(make(tmp_path))
    assert m["resolutions"] == [{"segment": "n", "followed_by": ["k"], "becomes": "ng"}]
    assert m["rules"] == [
        {"id": "r-open", "segments": ["a"], "becomes": "E", "environment": {"right": ["n"], "syllable": "second"}},
        {"id": "r-tap", "segments": ["rr"], "becomes": "R1", "environment": {"between_vowels": True}},
        {"id": "r-end", "segments": ["m", "zz"], "becomes": {"m": "MM"}, "environment": {"word_final": True}},
    ]
    assert "Z" not in m["sounds"] and {"E", "R1", "MM"} <= set(m["sounds"])


def test_contours(tmp_path):
    """@AC-syllable_sound-8. Cells with medians are carried by count and position; others, and unasked ones, are not."""
    m = built(make(tmp_path))
    c = m["contours"]
    assert (c["none"], c["later"], c["below"]) == ("fx-none", "fx-late", 5)
    assert set(c["cells"]) == {"2"} and set(c["cells"]["2"]) == {"fx-none", "2"}
    assert c["cells"]["2"]["fx-none"] == {"pitch": [0.5, -0.5], "loudness": [1.0, -1.0], "length": [4.0, -4.0]}
    store = make(tmp_path / "b", CONF.replace("contours: {none: fx-none, later: fx-late, below: 5}\n", ""))
    assert "contours" not in built(store)


def test_site_files(tmp_path):
    """@AC-syllable_sound-9. The site gets the model and the engine's scripts and style."""
    store = make(tmp_path)
    con = db.connect_ro(store)
    files = sound.files(con, store)
    con.close()
    assert set(files) == {"sound/model.json", "assets/lk_sound.js", "assets/lk_klatt.js", "assets/lk_sound.css"}
    assert files["assets/lk_klatt.js"] == (ASSETS / "lk_klatt.js").read_text(encoding="utf-8")
    m = json.loads(files["sound/model.json"])
    assert m["what"] == "Fixture sound, made by rule."
    assert m["wording"]["label"] == "Made by rule & not a recording" and m["wording"]["close"] == "Shut"
    o = m["orthography"]
    assert "ng" in o["graphemes"] and o["break_marker"] == "." and o["segment_markers"] == ["-"]


# --- the pages -------------------------------------------------------------------------------

PAGE = ('<!DOCTYPE html>\n<html lang="en"><head><title>t</title></head>\n<body><main>\n'
        '<p><code lang="und-x-fx1" data-syl="ka·ti _">kati zz</code></p>\n</main></body></html>\n')


def site_of(store: Path, pages: dict[str, str], words: bool = True, model: bool = True) -> Path:
    out = store / "renderings"
    for rel, text in pages.items():
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text(text, encoding="utf-8")
    if model:
        con = db.connect_ro(store)
        for rel, text in sound.files(con, store).items():
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            (out / rel).write_text(text, encoding="utf-8")
        con.close()
    if words:
        (out / "assets").mkdir(parents=True, exist_ok=True)
        (out / "assets/words.json").write_text(json.dumps(
            {"syllable_marker": MARK, "placeholder": "_"}), encoding="utf-8")
    return out


def test_pages_given_sound(tmp_path):
    """@AC-syllable_sound-10. Marked pages get links, one mount and the note; others are untouched."""
    store = make(tmp_path)
    plain = "<html><head></head><body><main><p>nothing marked</p></main></body></html>"
    out = site_of(store, {"top.html": PAGE, "deep/in.html": PAGE, "plain.html": plain})
    r = rep()
    sound.apply(store, out, r)
    top, deep = (out / "top.html").read_text(encoding="utf-8"), (out / "deep/in.html").read_text(encoding="utf-8")
    assert (out / "plain.html").read_text(encoding="utf-8") == plain
    assert r.did == [("sound", "2 page(s)")]
    head = top[top.index("<head>"):top.index("</head>")]
    assert ('<link rel="stylesheet" href="assets/lk_sound.css"><script src="assets/lk_klatt.js" defer></script>'
            '<script src="assets/lk_sound.js" defer></script>') in head
    assert 'href="../assets/lk_sound.css"' in deep and 'data-model="../sound/model.json"' in deep
    assert top.count("data-lectkit-sound") == 1
    for attr in ('data-model="sound/model.json"', 'data-words="assets/words.json"',
                 'data-words-src="assets/lk_words.js"', 'data-label="Made by rule &amp; not a recording"',
                 'data-word="Whole"', 'data-syllables="Parts"', 'data-previous="Back"', 'data-next="On"',
                 'data-close="Shut"'):
        assert attr in top
    note = ('<p class="lectkit-sound-note">Press a word &lt;to&gt; hear it. '
            '<span class="lectkit-sound-label">Made by rule &amp; not a recording</span></p>')
    assert note in top and top.index(note) < top.index("</main>")
    assert sound.check(store) == []


def test_second_run_replaces(tmp_path):
    """@AC-syllable_sound-11. A second run leaves one set of links, one mount and one note, with the new wording."""
    store = make(tmp_path)
    bare = '<p data-syl="ka">ka</p>'
    no_main = '<html><head></head><body><b data-syl="ka">ka</b></body></html>'
    out = site_of(store, {"top.html": PAGE, "bare.html": bare, "nomain.html": no_main})
    sound.apply(store, out, rep())
    once = (out / "top.html").read_text(encoding="utf-8")
    sound.apply(store, out, rep())
    assert (out / "top.html").read_text(encoding="utf-8") == once
    write(store, CONF.replace("Press a word <to> hear it.", "Another note."))
    r = rep()
    sound.apply(store, out, r)
    top = (out / "top.html").read_text(encoding="utf-8")
    assert "Another note." in top and "Press a word" not in top
    assert top.count("lk_sound.js") == 1 and top.count("data-lectkit-sound") == 1 and top.count("lectkit-sound-note") == 1
    assert (out / "bare.html").read_text(encoding="utf-8") == bare
    assert r.counts == {"sound: marked pages with no head or body": 1} and r.did == [("sound", "2 page(s)")]
    assert "data-lectkit-sound" in (out / "nomain.html").read_text(encoding="utf-8")
    write(store, CONF.replace('  note: "Press a word <to> hear it."\n', ""))
    sound.apply(store, out, rep())
    assert "lectkit-sound-note" not in (out / "top.html").read_text(encoding="utf-8")
    assert not [f for f in sound.check(store) if f.path == "top.html"]


def test_page_without_the_label(tmp_path):
    """@AC-syllable_sound-12. Sound without the store's label, or without its note, is an error; no mount is a warning."""
    store = make(tmp_path)
    out = site_of(store, {"ok.html": PAGE, "unlabelled.html": PAGE, "noteless.html": PAGE, "unmounted.html": PAGE})
    sound.apply(store, out, rep())
    for rel, old in (("unlabelled.html", 'data-label="Made by rule &amp; not a recording"'),
                     ("noteless.html", '<span class="lectkit-sound-label">')):
        text = (out / rel).read_text(encoding="utf-8")
        assert old in text
        (out / rel).write_text(text.replace(old, ""), encoding="utf-8")
    (out / "unmounted.html").write_text(PAGE, encoding="utf-8")
    found = {(f.level, f.path): f.message for f in sound.check(store)}
    assert set(found) == {("ERROR", "unlabelled.html"), ("ERROR", "noteless.html"), ("WARN", "unmounted.html")}
    assert "synthesised" in found[("ERROR", "unlabelled.html")]
    shutil.rmtree(out)
    with pytest.raises(RenderError):
        sound.check(store)


def test_no_recorded_audio(tmp_path):
    """@AC-syllable_sound-13. An audio file in the sound folder, or named by a page's sound block, is an error."""
    store = make(tmp_path)
    out = site_of(store, {"ok.html": PAGE, "clip.html": PAGE, "head.html": PAGE})
    sound.apply(store, out, rep())
    (out / "sound/fx-clip.MP3").write_bytes(b"0")
    (out / "sound/notes.txt").write_text("text", encoding="utf-8")
    for rel, old, new in (("clip.html", 'data-model="sound/model.json"', 'data-model="sound/fx-word.wav"'),
                          ("head.html", "assets/lk_klatt.js", "assets/fx.ogg")):
        text = (out / rel).read_text(encoding="utf-8")
        (out / rel).write_text(text.replace(old, new), encoding="utf-8")
    found = sorted((f.level, f.path) for f in sound.check(store))
    assert found == [("ERROR", "clip.html"), ("ERROR", "head.html"), ("ERROR", "sound/fx-clip.MP3")]


def test_grapheme_with_no_class(tmp_path):
    """@AC-syllable_sound-14. Marked words the model cannot sound are counted for the page, never quoted."""
    store = make(tmp_path)
    page = PAGE.replace('data-syl="ka·ti _"', 'data-syl="ka·ti _ qa·ti ka·zi wi·kaat"') \
        + '<i data-syl="ha san.ka -ti"></i>'
    out = site_of(store, {"p.html": page})
    sound.apply(store, out, rep())
    errors = [f for f in sound.check(store) if f.level == "ERROR"]
    assert [(f.path, f.message) for f in errors] == [
        ("p.html", "has 3 marked word(s) with a grapheme the model gives no class of sound")]
    assert "qa" not in str(errors[0]) and "zi" not in str(errors[0])
    (out / "assets/words.json").unlink()
    found = sound.check(store)
    assert [(f.level, f.path) for f in found] == [("WARN", "assets/words.json")]
    (out / "sound/model.json").unlink()
    assert [(f.level, f.path) for f in sound.check(store)] == [("ERROR", "sound/model.json")]


# --- the engine, under Node ------------------------------------------------------------------

def node(tmp_path, job: dict) -> object:
    f = tmp_path / "job.json"
    f.write_text(json.dumps(job), encoding="utf-8")
    done = subprocess.run([NODE, str(HELPER), str(f)], capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def job_of(store: Path, **more) -> dict:
    m = built(store)
    conf = {"orthography": m["orthography"], "syllable_marker": MARK, "placeholder": "_"}
    return {"model": m, "conf": conf, **more}


def engine(tmp_path, *entries, conf: str = CONF) -> list[dict]:
    rows = [{"entry": e} if isinstance(e, str) else {"entry": e[0], "syllable": e[1]} for e in entries]
    return node(tmp_path, job_of(make(tmp_path, conf), mode="engine", entries=rows))


@needs_node
def test_engine_renders_a_word(tmp_path):
    """@AC-syllable_sound-15. A made-up word renders to samples that are not silent, of about the model's length, the same each time."""
    for r in engine(tmp_path, "sa·wim", "ka·rrat", "wi·kaat", "ta", "san·ka·lim"):
        clip = r["clip"]
        assert r["speakable"] and clip["float"] and clip["finite"] and clip["sr"] == 44100
        assert clip["peak"] > 0.3 and clip["rms"] > 0.02
        length = 1000 * clip["n"] / clip["sr"]
        assert 0.6 * r["ms"] < length < r["ms"] + 2 * 40 + 1, r["entry"]
        assert 60 < r["ms"] < 1500 and r["same"]


@needs_node
def test_engine_without_extras(tmp_path):
    """@AC-syllable_sound-15. With no contours, murmur, flutter or contrast stated the engine still renders."""
    conf = CONF
    for old in ("contours: {none: fx-none, later: fx-late, below: 5}\n", "  flutter: 0.25\n",
                "  closing_phase: 0.05\n", "  nasal: {pole: {section: fx-tune, key: pole}, zero: 450}\n",
                "  length_contrast: 1.3\n", "  coda_weight: 0.2\n", "  voiced_release: true\n",
                "  post_pause_voiced: 0.4\n"):
        assert old in conf
        conf = conf.replace(old, "")
    for r in engine(tmp_path, "sa·wim", "wi·kaat", "ta·ti", conf=conf):
        assert r["speakable"] and r["clip"]["peak"] > 0.3 and r["same"]


@needs_node
def test_unspeakable_entries(tmp_path):
    """@AC-syllable_sound-16. An entry with an unclassed grapheme, the placeholder and an empty entry cannot be spoken."""
    for r in engine(tmp_path, "qa·ti", "ha", "ka·zi", "_", "", MARK, ("ka·ti", 7)):
        assert (r["speakable"], r["clip"]) == (r["entry"] == "ka·ti", None), r["entry"]


@needs_node
def test_readings_and_rules_in_the_browser(tmp_path):
    """@AC-syllable_sound-17. The engine's segments and symbols are the ones lectkit's transcriber gives."""
    store = make(tmp_path)
    m = built(store)
    syl = Syllabifier({"digraphs": ["aa", "ng", "rr"], "vowels": ["a", "aa", "i"], "division": {"onset": 1}}, ".")
    py = Phonology({g: {"type": "vowel" if s["vowel"] else "fx-other", "phonemic": g, "phonetic": s["phonetic"] + " "}
                    for g, s in m["segments"].items() if s["phonetic"]},
                   [(r["segment"], r["followed_by"], r["becomes"]) for r in m["resolutions"]],
                   [Rule(r["id"], tuple(r["segments"]), r["becomes"] + " " if isinstance(r["becomes"], str)
                         else {k: v + " " for k, v in r["becomes"].items()}, True, r["environment"])
                    for r in m["rules"]], syl)
    words = ["kati", "kasan", "sanka", "karrat", "rrak", "sawim", "mami", "san.ka", "wikaat", "anan", "natanam"]
    entries = [MARK.join(syl.syllables(w)) for w in words]
    assert entries[:3] == ["ka·ti", "ka·san", "san·ka"]
    got = node(tmp_path, job_of(store, mode="engine", entries=[{"entry": e} for e in entries]))
    for word, r in zip(words, got):
        t = py.transcribe(word)
        assert r["segments"] == t.segments and r["symbols"] == t.phonetic.split(), word
    by = {r["entry"]: r["symbols"] for r in got}
    assert by["ka·san"] == ["K", "A", "S", "E", "N"] and by["san·ka"] == ["S", "A", "NG", "K", "A"]
    assert by["ka·rrat"] == ["K", "A", "R1", "A", "T"] and by["sa·wim"][-1] == "MM"


@needs_node
def test_a_syllable_alone(tmp_path):
    """@AC-syllable_sound-18. A syllable said alone is shorter than its word and keeps the symbol the word gives it."""
    whole, second, first = engine(tmp_path, "ka·san", ("ka·san", 1), ("ka·san", 0))
    assert set(second["rows"]) == {"S", "E", "N"} and set(first["rows"]) == {"K", "A"}
    assert 0 < second["clip"]["n"] < whole["clip"]["n"] and second["clip"]["peak"] > 0.3
    assert second["ms"] < whole["ms"] and second["same"]


MOUNT = {"data-lectkit-sound": "", "data-model": "sound/model.json", "data-words": "assets/words.json",
         "data-words-src": "assets/lk_words.js", "data-label": "Made by rule", "data-word": "Whole",
         "data-syllables": "Parts", "data-previous": "Back", "data-next": "On", "data-close": "Shut"}
ELEMENTS = [{"syl": "ka·ti _ wi·kaat", "text": "kati zz wikaat"}, {"syl": "ka·ti", "text": "kati"},
            {"syl": "ta·ti", "text": "tati"}, {"syl": "_ qa", "text": "zz qa"}]


def page(tmp_path, **more) -> dict:
    return node(tmp_path, job_of(make(tmp_path), mode="page", mount=MOUNT, elements=ELEMENTS,
                                 click_at=9, **more))


@needs_node
def test_click_plays_and_opens(tmp_path):
    """@AC-syllable_sound-19. A click plays the word under the pointer and opens one popover of buttons."""
    log = page(tmp_path)
    assert log["ready"] is True and log["mount_ready"] == "1"
    pop = log["clicked"]
    assert pop["n"] == 1 and pop["role"] == "dialog" and pop["aria"] == "Made by rule"
    assert pop["buttons"] == [["prev", "‹", "Back"], ["word", "wikaat", "Whole"], ["next", "›", "On"],
                              ["close", "×", "Shut"], ["syl", "wi", None], ["syl", "kaat", None]]
    assert pop["label"] == ["Made by rule"] and pop["group"] == ["Parts"] and pop["top"] == "44px"
    word = log["after_click"]
    assert len(word) == 1 and word[0] > 1000
    assert len(log["after_syllable"]) == 2 and log["after_syllable"][1] < word[0]
    assert log["after_word"][2] == word[0]
    assert (log["next"], log["next_again"], log["prev"]) == ("kati", "wikaat", "kati")
    assert log["one_popover"] == 1 and log["no_caret"] == "kati" and log["outside"] == 0


@needs_node
def test_keyboard(tmp_path):
    """@AC-syllable_sound-20. Marked elements outside a link take focus; Enter and Space open and play; Escape closes."""
    log = page(tmp_path)
    assert log["tabindex"] == ["0", None, "0", None]
    assert log["after_escape"] == {"open": 0, "focus": True}
    enter = log["enter"]
    assert enter["prevented"] == 1 and [b[:2] for b in enter["shape"]["buttons"]] == [
        ["word", "tati"], ["close", "×"], ["syl", "ta"], ["syl", "ti"]]
    assert log["after_close"] == {"open": 0, "focus": True}
    assert log["space"] == {"open": 1, "prevented": 2}
    assert log["ignored"] == {"open": 0, "prevented": 2}


@needs_node
def test_scripts_hold_no_wording(tmp_path):
    """@AC-syllable_sound-21. The scripts pass a syntax check, take their words from the mount, and count what they play."""
    for name in ("lk_sound.js", "lk_klatt.js"):
        assert subprocess.run([NODE, "--check", str(ASSETS / name)], capture_output=True).returncode == 0
        text = (ASSETS / name).read_text(encoding="utf-8")
        code = "\n".join(line for line in text.split("\n") if not line.lstrip().startswith(("//", "/*", "*")))
        assert "textContent = word(" in text if name == "lk_sound.js" else "document" not in code
    log = page(tmp_path)
    assert log["api"]["speakable"] is True and log["api"]["placeholder"] is False
    assert log["api"]["played"] is True and log["api"]["unplayed"] is False and log["api"]["started"] == 1
    assert log["api"]["clip"]["float"] and log["stats"]["started"] == len(log["started"])
    assert 0 < log["stats"]["rendered"] <= log["stats"]["started"]
    assert page(tmp_path / "a", no_words=True)["loaded"] == ["assets/lk_words.js"]
    for more in ({"no_mount": True}, {"fail": True}):
        quiet = page(tmp_path / str(len(more)) / next(iter(more)), **more)
        assert quiet == {"ready": False, "speakable": False}


def test_model_sounds_of_several_graphemes():
    """@AC-syllable_sound-22. Letters the orthography keeps as separate graphemes are one segment where
    the model names them as one sound; letters that are a grapheme together are never joined."""
    segments, own = {"tq", "ng", "n", "g", "a", "t"}, {"t", "q", "n", "g", "ng", "a"}
    assert sound.regroup(["a", "t", "q", "a"], segments, own) == ["a", "tq", "a"]
    assert sound.regroup(["a", "n", "g", "a"], segments, own) == ["a", "n", "g", "a"]
    assert sound.regroup([], segments, own) == []
    script = (Path(sound.__file__).parent / "assets/lk_sound.js").read_text(encoding="utf-8")
    assert "function regroup(gs)" in script and "regroup(gs)) segs.push" in script


def test_a_page_that_draws_marked_forms_gets_sound(tmp_path):
    """@AC-syllable_sound-23. A page saying its script draws marked forms is given the sound and held to it."""
    store = make(tmp_path)
    drawn = f'<html><head></head><body><main><div {sound.DRAWN}></div></main></body></html>'
    out = site_of(store, {"drawn.html": drawn})
    r = rep()
    sound.apply(store, out, r)
    text = (out / "drawn.html").read_text(encoding="utf-8")
    assert r.did == [("sound", "1 page(s)")] and "data-lectkit-sound" in text and "lk_sound.js" in text
    assert sound.check(store) == []
    (out / "drawn.html").write_text(text.replace('data-label="', 'data-label="x'), encoding="utf-8")
    assert [f.message for f in sound.check(store)] == ["has sound without the store's statement that it is synthesised"]


# --- the place rules, the pitch dip and slow playback ------------------------------------------

PLACES = {"t": "fx-tip", "n": "fx-tip", "k": "fx-back", "ng": "fx-back", "m": "fx-lip"}
PLACE = """
slow: 1.5
place:
  applied: {section: fx-shape, key: engine, path: [on]}
  places: [fx-tip, fx-back]
  edge_ms: 1
  front_f2: {section: fx-shape, key: engine, path: [front]}
  follow:
    - places: [fx-back]
      range: {section: fx-shape, key: engine, path: [range]}
      gap: {section: fx-shape, key: engine, path: [gap]}
      gap_back: 550
      gap_from: 1300
      front: {applied: true, raise: 300, gap: 200}
  edges:
    - {side: in, table: {section: fx-shape, key: engine, path: [edge_in]}, after_vowel: true, release: false}
    - {side: out, table: {section: fx-shape, key: engine, path: [edge_out]}, classes: [nasal]}
  bursts:
    - {places: [fx-back], follow: {range: [1200, 3000]}, bandwidth: 300, bypass_db: -18, level_db: 10,
       front: {applied: true, offset: 100, bandwidth: 250}}
    - {places: [fx-tip], centre: 4500, bandwidth: 1000, bypass_db: -12}
  nasal: {zeros: {section: fx-shape, key: engine, path: [zeros]}, ratio: 1.2, rest: [1500, 300], murmur_zero: 300}
dip: {semitones: {section: fx-shape, key: engine, path: [dip]}, at: 0.3, back: 0.75}
"""


def placed(tmp_path, conf: str = CONF + PLACE) -> Path:
    return make(tmp_path, conf, places=PLACES)


def test_a_store_turns_on_the_place_rules(tmp_path):
    """@AC-syllable_sound-24. The rules with every number read; the segment's place; the murmur zero; nothing where not applied; a bad value names the key."""
    m = built(placed(tmp_path))
    p = m["place"]
    assert (p["classes"], p["places"], p["edge_ms"], p["front_f2"]) == (["stop", "nasal"], ["fx-tip", "fx-back"], 1.0, 1700.0)
    assert p["follow"] == [{"places": ["fx-back"], "range": [1200.0, 2300.0], "gap": 350.0, "gap_back": 550.0,
                            "gap_from": 1300.0, "front": {"raise": 300.0, "gap": 200.0}}]
    assert p["edges"] == [{"side": "in", "f2": {"t": 1500.0, "n": 1850.0}, "classes": [], "after_vowel": True, "release": False},
                          {"side": "out", "f2": {"n": 1750.0}, "classes": ["nasal"], "after_vowel": False, "release": True}]
    assert p["bursts"] == [{"places": ["fx-back"], "bw": 300.0, "bypass_db": -18.0, "level_db": 10.0,
                            "range": [1200.0, 3000.0], "front": {"offset": 100.0, "bw": 250.0}},
                           {"places": ["fx-tip"], "bw": 1000.0, "bypass_db": -12.0, "level_db": 0.0, "centre": 4500.0}]
    assert p["nasal"] == {"zeros": {"m": [1000.0, 150.0], "n": [1300.0, 200.0]}, "ratio": 1.2, "rest": [1500.0, 300.0],
                          "murmur_zero": 300.0}
    assert m["voice"]["nasal"]["zero"] == 300.0 and m["voice"]["place_nasal"] == {"ratio": 1.2, "rest": [1500.0, 300.0]}
    assert m["segments"]["k"]["place"] == "fx-back" and "place" not in m["segments"]["a"]
    assert m["dip"] == {"st": 1.7, "at": 0.3, "back": 0.75, "recovery_ms": 0.0, "classes": ["stop"], "voiced": True}
    assert m["slow"] == 1.5
    off = built(placed(tmp_path / "off", CONF + PLACE.replace("path: [on]", "path: [off]")))
    assert "place" not in off and "place_nasal" not in off["voice"] and off["voice"]["nasal"]["zero"] == 450.0
    plain = built(make(tmp_path / "plain"))
    assert not {"place", "dip", "slow"} & set(plain)
    lean = PLACE.split("dip:")[0].replace("      front: {applied: true, raise: 300, gap: 200}\n", "") \
        .replace("  nasal: {zeros", "  fx: {zeros").replace("  front_f2: {section: fx-shape, key: engine, path: [front]}\n", "")
    m = built(placed(tmp_path / "lean", CONF + lean))
    assert m["place"]["follow"][0]["front"] is None and "nasal" not in m["place"] and "front_f2" not in m["place"]
    m = built(placed(tmp_path / "front-off", CONF + PLACE.replace("front: {applied: true, raise", "front: {applied: false, raise")))
    assert m["place"]["follow"][0]["front"] is None
    for n, (old, new, said) in enumerate((
            ("path: [on]", "path: [text]", "place: applied"), ("side: in,", "side: across,", "place: edges: 1: side"),
            ("path: [edge_out]", "path: [text]", "place: edges: 2: table"), ("centre: 4500", "centre: high", "place: bursts: 2: centre"),
            ("range: [1200, 3000]", "range: [1200]", "place: bursts: 1: follow: range"),
            ("dip: {semitones: {section", "dip: {semitones: {section: fx-none, key: x}, fx: {section", "dip: semitones"))):
        with pytest.raises(site.RenderError, match=re.escape(said)):
            built(placed(tmp_path / f"bad{n}", CONF + PLACE.replace(old, new)))
    for n, text in enumerate(("place: on\n", "dip: [1]\n")):
        with pytest.raises(site.RenderError, match=text.split(":")[0] + ": expected a mapping"):
            built(placed(tmp_path / f"shape{n}", CONF + text))
    m = built(placed(tmp_path / "dip-off", CONF + "dip: {semitones: 1, at: 0.5, classes: [nasal], voiced: false}\n"))
    assert m["dip"] == {"st": 1.0, "at": 0.5, "recovery_ms": 0.0, "classes": ["nasal"], "voiced": False}


def plan_of(tmp_path, *entries, conf: str = CONF + PLACE) -> dict:
    rows = [e if isinstance(e, dict) else {"entry": e} for e in entries]
    return node(tmp_path, job_of(placed(tmp_path, conf), mode="plan", entries=rows))


@needs_node
def test_a_consonants_place_shapes_the_vowels_beside_it(tmp_path):
    """@AC-syllable_sound-25. Edge formants that follow the vowel inside the range, F3 the gap above; front vowels; edge tables; bursts; the nasal antiformant; other places as they were."""
    got = {e["entry"]: e["rows"] for e in plan_of(tmp_path, "sa·kas", "si·kis", "sa·tas", "san·tas", "sa·mas", "sa·las", "kas")["entries"]}
    k = [r for r in got["sa·kas"] if r["sym"] == "K"]
    assert len(k) == 2 and all(r["f_in"] == [300, 1400, 1750] and r["f_out"] == [300, 1400, 1750] and r["edge_ms"] == 1 for r in k)
    assert k[0].get("burst") is None and k[1]["burst"] == [1400, 300] and (k[1]["burst_db"], k[1]["bypass_db"]) == (10, -18)
    ki = [r for r in got["si·kis"] if r["sym"] == "K"]
    assert ki[0]["f_in"] == [300, 2300, 2500] and ki[1]["burst"] == [2300, 250]          # beside a front vowel, held to the range
    t = [r for r in got["sa·tas"] if r["sym"] == "T"]
    assert t[0]["f_in"] == [300, 1500, 2300] and t[0]["f_out"] == [300, 1400, 2300]     # the edge facing the vowel before it
    assert t[-1]["f_in"] == [300, 1400, 2300] and t[-1]["burst"] == [4500, 1000] and t[-1]["bypass_db"] == -12
    n = next(r for r in got["san·tas"] if r["sym"] == "N")
    assert n["f_in"] == [250, 1850, 2700] and n["f_out"] == [250, 1750, 2700] and n["zero"] == [1300, 200]
    m = next(r for r in got["sa·mas"] if r["sym"] == "M")
    assert m["zero"] == [1000, 150] and "f_in" not in m                                   # an unshaped place keeps its murmur's zero
    assert all("f_in" not in r for r in got["sa·las"])
    first = next(r for r in got["kas"] if r["sym"] == "K")
    assert first["f_in"] == [300, 1600, 2400] and first["f_out"] == [300, 1400, 1750]     # no vowel before: its own targets


@needs_node
def test_the_synthesiser_follows_the_place_rows(tmp_path):
    """@AC-syllable_sound-26. Formant points at the row's edges, burst offsets on the level and bypass, a finite clip the same twice that differs without the antiformant."""
    one, nasal = plan_of(tmp_path, "sa·kas", "san·tas")["entries"]
    g, rows = one["grid"], one["rows"]
    lead = 0.04
    start = lead + sum(r["ms"] for r in rows[:2]) / 1000          # the closure's start
    f2 = dict((round(t, 5), v) for t, v in g["oralFormants"]["2"]["f"])
    assert f2[round(start + 0.001, 5)] == 1400 and f2[round(start + rows[2]["ms"] / 1000 - 0.001, 5)] == 1400
    f3 = dict((round(t, 5), v) for t, v in g["oralFormants"]["3"]["f"])
    assert f3[round(start + 0.001, 5)] == 1750
    assert max(v for _, v in g["fricationAmplitude"]) == 41 and min(v for _, v in g["fricationBypass"]) == -5
    assert all(seg.get("zero") is None for seg in g["segments"])
    assert [s.get("zero") for s in nasal["grid"]["segments"] if s["nasal"]] == [[1300, 200]]
    assert nasal["clip"]["finite"] and nasal["same"] and nasal["differs"] and not one["differs"]


@needs_node
def test_the_pitch_dips_in_a_voiced_consonant(tmp_path):
    """@AC-syllable_sound-27. The closure's dip from the contour, the track down at its point and back; none word-initially, voiceless or with no contour; a recovery into the vowel."""
    got = {e["entry"]: e for e in plan_of(tmp_path, "sa·tas", "tas·kis", "sa·kas", "sa·ta·tas")["entries"]}
    rows = got["sa·tas"]["rows"]
    closure = rows[2]
    assert closure["dip"] == {"st": 1.7, "at": 0.3, "back": 0.75} and closure["level"] is True and closure["st"] == -0.5
    t0 = 0.04 + sum(r["ms"] for r in rows[:2]) / 1000
    span = closure["ms"] / 1000
    pitch = dict((round(t, 5), v) for t, v in got["sa·tas"]["grid"]["pitch"])
    low, back = pitch[round(t0 + span * 0.3, 5)], pitch[round(t0 + span * 0.75, 5)]
    assert 0.9 * back < low < back and abs(12 * __import__("math").log2(back / low) - 1.7) < 0.05
    assert all("dip" not in r for r in got["tas·kis"]["rows"]) and all("dip" not in r for r in got["sa·kas"]["rows"])
    assert [r.get("level") for r in got["sa·ta·tas"]["rows"] if r.get("dip")] == [False, False]    # no contour, no dip in the track
    held = plan_of(tmp_path / "held", "sa·tas", conf=CONF + PLACE.replace(", back: 0.75}", ", recovery_ms: 30}"))["entries"][0]
    vowel = held["rows"][4]
    assert held["rows"][2]["dip"].get("back") is None and vowel["onset"] == {"st": 1.7, "ms": 30}
    t = 0.04 + sum(r["ms"] for r in held["rows"][:4]) / 1000
    track = dict((round(x, 5), v) for x, v in held["grid"]["pitch"])
    assert track[round(t + 0.0005, 5)] < track[round(t + 0.03, 5)]
    closure_end = dict((round(x, 5), v) for x, v in held["grid"]["pitch"])
    closed = 0.04 + sum(r["ms"] for r in held["rows"][:2]) / 1000
    assert closure_end[round(closed + held["rows"][2]["ms"] / 1000 * 0.92, 5)] < track[round(t + 0.03, 5)]


@needs_node
def test_a_clip_can_be_played_slowly(tmp_path):
    """@AC-syllable_sound-28. Every row the factor longer, targets unchanged, cached apart; the page's sound says it can; without a factor at speed."""
    got = plan_of(tmp_path, "sa·kas", {"entry": "sa·kas", "slow": True}, {"entry": "sa·kas", "slow": True, "syllable": 1})
    at, slow, part = got["entries"]
    assert got["slow"] == 1.5
    assert [round(r["ms"] * 1.5, 6) for r in at["rows"]] == [round(r["ms"], 6) for r in slow["rows"]]
    assert [(r["f"], r.get("st")) for r in at["rows"]] == [(r["f"], r.get("st")) for r in slow["rows"]]
    assert slow["clip"]["n"] > 1.3 * at["clip"]["n"] and part["rows"] and part["clip"]["n"] < slow["clip"]["n"]
    plain = node(tmp_path / "plain", job_of(make(tmp_path / "plain"), mode="plan", entries=[{"entry": "sa·kas", "slow": True}]))
    assert plain["slow"] == 0 and plain["entries"][0]["clip"]["n"] < slow["clip"]["n"]


@needs_node
def test_the_pages_sound_says_whether_it_can_play_slowly(tmp_path):
    """@AC-syllable_sound-28. The page's sound carries the model's slow factor, or 0 where it has none."""
    assert page(tmp_path)["api"]["slow"] == 0
    store = placed(tmp_path / "slow")
    log = node(tmp_path / "slow", job_of(store, mode="page", mount=MOUNT, elements=ELEMENTS, click_at=9))
    assert log["api"]["slow"] == 1.5
