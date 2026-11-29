"""Sound for the marked words of a rendered site (features/syllable_sound.feature).

A consumer (knowledge/spec_build.md, "Rendering pages" and "The site shell"): it reads the
model tables through a connection it is handed, the rendered pages, and the store's
render/sound.yaml (format site-sound). It writes nothing but site files. The sound is made
in the reader's browser by lectkit/assets/lk_sound.js and lk_klatt.js from the JSON built
here; no audio file is published. Nothing here knows a sound system: every class, target,
length and word is the store's.

render/sound.yaml:

    enabled   true: the site gets sound
    wording   label (the statement that the sound is synthesised, shown wherever a clip
              can be played), note (a sentence shown on each page with marked words;
              optional), what (the statement the model file carries; the label unless
              given), and the button labels word, syllables, previous, next, close
    format    the format of the model file whose records hold numbers (phonology)
    classes   {engine class: {segment field: [values]}}: which segments are which class.
              The classes are vowel, stop, nasal, liquid, trill, tap, glide, fricative; the
              fields are type, place, manner, length. The first class that fits is taken
    long      the values of a segment's `length` that are long
    voice     pitch_start, pitch_end (Hz), declination (semitones a second), lead_ms,
              transition_ms, sample_rate, flutter, closing_phase, upper_formants
              ([[Hz, bandwidth]], fixed formants above the third), burst ({level, bypass},
              dB), nasal ({pole: [Hz, bandwidth], zero: Hz})
    timing    vowel_ms ({short, long}), final_vowel ({short: [factors], long: [factors]},
              multiplied onto the vowels of a word's last syllable), minimum_vowel_ms,
              length_contrast (the least a long vowel is, as a multiple of a short one),
              coda_weight, minimum_closure_ms, post_pause_voiced (the share of a stop's closure
              that is voiced after silence), voiced_release (true or false)
    defaults  {engine class: {bandwidths, level, ms, burst_ms, release_level, rate, depth}}
    sounds    {phonetic symbol: {class, formants, bandwidths, level, ms, burst ([Hz, bandwidth]),
              burst_ms, voiced, release_level, rate, depth}} over its class's defaults. A
              symbol a rule produces has the class of the segment it stands for unless
              `class` says otherwise
    measured  formants, durations, closures: each a list of records of the model that
              are used over the values above: {section, key, path, by, field, only}. `by`
              is `phonetic` or `grapheme` (what the record's keys are), `field` the name
              of the value in each row, `only` a path in the same record to the list of
              keys that apply
    contours  {none, later, below}: the model's contours are used; `none` and `later` are
              the names the contours file gives a word with no long vowel and one whose
              first is past the positions it lists; `below` is the syllable count from
              which no contour applies
    slow      how many times longer every stretch of sound is when a clip is asked for
              slowly. The pitch and the formants stay where they are
    place     how a consonant's place shapes the vowels beside it and its own burst. Off
              unless `applied` is true (or points at a true value of the model):
                applied    true or false, or where the model holds it
                classes    the engine classes it shapes (default stop and nasal)
                places     the segments' `place` values it shapes. A shaped consonant
                           takes its edge formants at its own edges, `edge_ms` inside
                edge_ms    how far inside a consonant's edges its edge formants sit
                front_f2   a vowel with F2 at or above this is front
                follow     [{places, range: [lo, hi], gap, gap_back, gap_from, front:
                           {applied, raise, gap}}]: the consonant's edge F2 follows the
                           vowel on that side, held inside `range`, and its F3 is F2 +
                           `gap` (`gap_back` beside a vowel with F2 below `gap_from`).
                           Beside a front vowel, where `front` is applied, F2 is the
                           vowel's + `raise` and F3 is F2 + its `gap`
                edges      [{side: in | out, table, classes, after_vowel, release}]: the
                           consonant's F2 at the edge facing the vowel before it (in) or
                           after it (out), from a record of the model keyed by grapheme
                           ({section, key, path}). `after_vowel`: only with a vowel before
                           it; `release: false`: not on a stop's release
                bursts     [{places, centre, bandwidth, bypass_db, level_db, follow:
                           {range}, front: {applied, offset, bandwidth}}]: a stop's burst: at `centre`, or
                           at the next vowel's F2 held inside `range` (+ `offset` beside a
                           front vowel); `bypass_db` and `level_db` added to the burst's
                           unfiltered path and to its level
                nasal      {zeros, ratio, rest, murmur_zero}: a place antiformant during a
                           nasal, from a record keyed by grapheme ([Hz, bandwidth]), with
                           its pole `ratio` above it and both at `rest` outside a nasal;
                           `murmur_zero` replaces the voice's nasal zero
    dip       {semitones, at, back, recovery_ms, classes, voiced}: the pitch falls
              `semitones` semitones in a consonant of those classes (default stop) inside
              a word, voiced ones only unless `voiced` is false: lowest at `at` of the
              closure, back by `back` (held to the release where none is given). `recovery_ms`: the vowel after it
              starts that far down and comes back over that time

Wherever a number is wanted it may be written out, or given as where the model holds it:
{section, key, path, format}. `path` is a list of keys inside the record; `format` is the
file's format when it is not the one named at the top.
"""
from __future__ import annotations

import json
import re
import sqlite3
from html import escape
from pathlib import Path

from lectkit import guide_practice, guide_words, renamed, site, yamlio
from lectkit.phonetics import default_on
from lectkit.site import RenderError, one_line
from lectkit.site_checks import Finding

CONF_REL = "render/sound.yaml"
ASSETS = Path(__file__).resolve().parent / "assets"
MODEL_REL = "sound/model.json"
SOUND_DIR = "sound"
SCRIPTS = ("lk_klatt.js", "lk_sound.js")
STYLE = "lk_sound.css"
WORDS_REL, WORDS_SCRIPT = "assets/words.json", "assets/lk_words.js"
CLASSES = ("vowel", "stop", "nasal", "liquid", "trill", "tap", "glide", "fricative")
FIELDS = ("type", "place", "manner", "length")
BUTTONS = ("word", "syllables", "previous", "next", "close")
NOISY = ("stop", "fricative")
AUDIO = (".mp3", ".wav", ".ogg", ".m4a", ".flac")
HEAD = ("<!-- lectkit-sound-head -->", "<!-- /lectkit-sound-head -->")
BODY = ("<!-- lectkit-sound -->", "<!-- /lectkit-sound -->")
TAGGED = "data-syl="
DRAWN = "data-lectkit-drawn"         # on a page whose script draws marked forms from a data file
_SYL = re.compile(r'\bdata-syl="([^"]*)"')
_AUDIO_REF = re.compile(r"[\w%./-]+\.(?:mp3|wav|ogg|m4a|flac)\b", re.I)
_VOICE = {"declination": 0.0, "lead_ms": 40.0, "transition_ms": 25.0, "sample_rate": 44100.0,
          "flutter": 0.0, "closing_phase": 0.0}
_TIMING = {"minimum_vowel_ms": 0.0, "length_contrast": 0.0, "coda_weight": 0.0,
           "minimum_closure_ms": 0.0, "post_pause_voiced": 1.0}


def _bad(key: str, text: str) -> RenderError:
    return RenderError(f"{CONF_REL}: {key}: {text}")


def load_config(store: Path) -> dict | None:
    """The store's sound file, or None when it has none or the file says the sound is off."""
    p = Path(store) / CONF_REL
    if not p.is_file():
        return None
    try:
        conf = yamlio.load_file(p)
    except yamlio.YamlError:
        raise RenderError(f"{CONF_REL} is not valid YAML") from None
    if not isinstance(conf, dict):
        raise RenderError(f"{CONF_REL} must be a mapping")
    renamed.check(conf, "site-sound", CONF_REL, RenderError)
    if conf.get("enabled") is not True:
        return None
    w = conf.get("wording")
    if not isinstance(w, dict):
        raise _bad("wording", "expected a mapping")
    for key in ("label", *BUTTONS):
        if not isinstance(w.get(key), str) or not w[key].strip():
            raise _bad(f"wording: {key}", "needed, as text")
    classes = conf.get("classes")
    if not isinstance(classes, dict) or not classes:
        raise _bad("classes", "expected a mapping from the engine's classes to segment fields")
    for cls, where in classes.items():
        if cls not in CLASSES:
            raise _bad(f"classes: {cls}", f"the engine has no such class ({', '.join(CLASSES)})")
        if not isinstance(where, dict):
            raise _bad(f"classes: {cls}", "expected a mapping from segment fields to values")
        for f in where:
            if f not in FIELDS:
                raise _bad(f"classes: {cls}: {f}", f"segments have no such field ({', '.join(FIELDS)})")
    for key in ("voice", "timing", "defaults", "sounds", "measured", "contours"):
        if not isinstance(conf.get(key) or {}, dict):
            raise _bad(key, "expected a mapping")
    return conf


def _list(v: object) -> list:
    return [] if v is None else list(v) if isinstance(v, (list, tuple)) else [v]


class _Model:
    """Reads numbers for one build of the sound model: written out, or from the records."""

    def __init__(self, con: sqlite3.Connection, conf: dict):
        self.con, self.conf = con, conf
        self.format = str(conf.get("format") or "phonology")

    def record(self, ptr: dict, where: str) -> object:
        """What the model holds where a pointer says: the last record of that section and
        key, then down the pointer's path."""
        section, key = ptr.get("section"), ptr.get("key")
        named = f"section {section!r}, key {key!r}"
        row = self.con.execute(
            "SELECT data FROM model_record WHERE format = ? AND section = ? AND key = ? "
            "ORDER BY id DESC", (str(ptr.get("format") or self.format), str(section), str(key))).fetchone()
        if row is None:
            raise _bad(where, f"the model holds nothing at {named}")
        value = json.loads(row[0])
        for step in _list(ptr.get("path")):
            if not isinstance(value, dict) or step not in value:
                raise _bad(where, f"the record at {named} has no {step!r}")
            value = value[step]
        return value

    def number(self, v: object, where: str) -> float:
        if isinstance(v, dict):
            v = self.record(v, where)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise _bad(where, "expected a number, or where the model holds one")
        return float(v)

    def numbers(self, v: object, where: str, n: int) -> list[float]:
        if isinstance(v, dict):
            v = self.record(v, where)
        if not isinstance(v, list) or len(v) != n:
            raise _bad(where, f"expected a list of {n} numbers, or where the model holds one")
        return [self.number(x, where) for x in v]

    def table(self, ptr: object, where: str) -> dict[str, object]:
        """A record of the model as {key: value}: each row's `field`, for the keys that apply."""
        if not isinstance(ptr, dict) or ptr.get("by") not in ("phonetic", "grapheme"):
            raise _bad(where, "expected {section, key, by: phonetic or grapheme}")
        rows = self.record(ptr, where)
        if not isinstance(rows, dict):
            raise _bad(where, "the record is not a mapping")
        only = None
        if ptr.get("only") is not None:
            only = self.record({**ptr, "path": _list(ptr["only"])}, where)
            if not isinstance(only, list):
                raise _bad(where, "`only` does not lead to a list")
        out = {}
        for k, row in rows.items():
            if only is not None and k not in only:
                continue
            if ptr.get("field") is not None:
                row = row.get(ptr["field"]) if isinstance(row, dict) else None
            if row is not None:
                out[str(k)] = row
        return out


def _flag(m: _Model, v: object, where: str) -> bool:
    if isinstance(v, dict):
        v = m.record(v, where)
    if not isinstance(v, bool):
        raise _bad(where, "expected true or false, or where the model holds one")
    return v


def _keyed(m: _Model, ptr: object, where: str, n: int | None = None) -> dict:
    """A record of the model keyed by grapheme: {key: a number, or a list of n numbers}."""
    rows = m.record(ptr, where) if isinstance(ptr, dict) else ptr
    if not isinstance(rows, dict):
        raise _bad(where, "expected a mapping, or where the model holds one")
    return {str(k): (m.number(v, where) if n is None else m.numbers(v, where, n)) for k, v in rows.items()}


def _place(m: _Model, conf: dict) -> dict | None:
    """The place rules the engine applies, every number read; None where they are off."""
    p = conf.get("place")
    if p is None:
        return None
    if not isinstance(p, dict):
        raise _bad("place", "expected a mapping")
    if not _flag(m, p.get("applied", False), "place: applied"):
        return None
    num = lambda v, w, d=None: m.number(d if v is None else v, f"place: {w}")    # noqa: E731

    def front(f: object, where: str, keys: dict) -> dict | None:
        """The front-vowel numbers under the file's names, as the engine names them."""
        if not isinstance(f, dict) or not _flag(m, f.get("applied", True), f"place: {where}: front: applied"):
            return None
        return {k: num(f.get(name), f"{where}: front: {name}", 0) for name, k in keys.items()}
    out: dict = {"classes": [str(c) for c in _list(p.get("classes") or ["stop", "nasal"])],
                 "places": [str(x) for x in _list(p.get("places"))],
                 "edge_ms": num(p.get("edge_ms"), "edge_ms", 1), "follow": [], "edges": [], "bursts": []}
    if p.get("front_f2") is not None:
        out["front_f2"] = num(p["front_f2"], "front_f2")
    for n, f in enumerate(_list(p.get("follow"))):
        w = f"follow: {n + 1}"
        out["follow"].append({
            "places": [str(x) for x in _list(f.get("places"))],
            "range": m.numbers(f.get("range"), f"place: {w}: range", 2),
            "gap": num(f.get("gap"), f"{w}: gap"), "gap_back": num(f.get("gap_back"), f"{w}: gap_back", f.get("gap")),
            "gap_from": num(f.get("gap_from"), f"{w}: gap_from", 0),
            "front": front(f.get("front"), w, {"raise": "raise", "gap": "gap"})})
    for n, e in enumerate(_list(p.get("edges"))):
        w = f"edges: {n + 1}"
        if e.get("side") not in ("in", "out"):
            raise _bad(f"place: {w}: side", "expected in or out")
        out["edges"].append({"side": e["side"], "f2": _keyed(m, e.get("table"), f"place: {w}: table"),
                             "classes": [str(c) for c in _list(e.get("classes"))],
                             "after_vowel": e.get("after_vowel") is True, "release": e.get("release") is not False})
    for n, b in enumerate(_list(p.get("bursts"))):
        w = f"bursts: {n + 1}"
        row = {"places": [str(x) for x in _list(b.get("places"))],
               "bw": num(b.get("bandwidth"), f"{w}: bandwidth"), "bypass_db": num(b.get("bypass_db"), f"{w}: bypass_db", 0),
               "level_db": num(b.get("level_db"), f"{w}: level_db", 0)}
        if isinstance(b.get("follow"), dict):
            row["range"] = m.numbers(b["follow"].get("range"), f"place: {w}: follow: range", 2)
            row["front"] = front(b.get("front"), w, {"offset": "offset", "bandwidth": "bw"})
        else:
            row["centre"] = num(b.get("centre"), f"{w}: centre")
        out["bursts"].append(row)
    nz = p.get("nasal")
    if isinstance(nz, dict):
        out["nasal"] = {"zeros": _keyed(m, nz.get("zeros"), "place: nasal: zeros", 2),
                        "ratio": num(nz.get("ratio"), "nasal: ratio", 1.2),
                        "rest": m.numbers(nz.get("rest"), "place: nasal: rest", 2)}
        if nz.get("murmur_zero") is not None:
            out["nasal"]["murmur_zero"] = num(nz["murmur_zero"], "nasal: murmur_zero")
    return out


def _dip(m: _Model, conf: dict) -> dict | None:
    d = conf.get("dip")
    if d is None:
        return None
    if not isinstance(d, dict):
        raise _bad("dip", "expected a mapping")
    out = {"st": m.number(d.get("semitones"), "dip: semitones"), "at": m.number(d.get("at"), "dip: at"),
           "recovery_ms": m.number(d.get("recovery_ms", 0), "dip: recovery_ms"),
           "classes": [str(c) for c in _list(d.get("classes") or ["stop"])], "voiced": d.get("voiced") is not False}
    if d.get("back") is not None:
        out["back"] = m.number(d["back"], "dip: back")
    return out


def _class_of(conf: dict, seg) -> str | None:
    for cls, where in conf["classes"].items():
        if where and all(seg[f] in [str(v) for v in _list(values)] for f, values in where.items()):
            return cls
    return None


def _sound(m: _Model, symbol: str, cls: str, long: bool, given: dict, formants: object) -> dict | None:
    """One symbol's targets, complete for its class, or None when it has no formants."""
    where = f"sounds: {symbol}"
    conf = m.conf
    row = {**((conf.get("defaults") or {}).get(cls) or {}), **given}
    f = formants if formants is not None else row.get("formants")
    if f is None:
        return None
    out: dict = {"class": cls, "f": m.numbers(f, f"{where}: formants", 3), "long": long}
    if row.get("bandwidths") is None:
        raise _bad(where, "needs bandwidths, its own or its class's")
    out["bw"] = m.numbers(row["bandwidths"], f"{where}: bandwidths", 3)
    ms = row.get("ms")
    if ms is None and cls == "vowel":
        ms = ((conf.get("timing") or {}).get("vowel_ms") or {}).get("long" if long else "short")
    if ms is None:
        raise _bad(where, "needs ms, its own or its class's")
    out["ms"] = m.number(ms, f"{where}: ms")
    out["voiced"] = row.get("voiced") is not False
    if out["voiced"]:
        if row.get("level") is None:
            raise _bad(where, "needs level, its own or its class's")
        out["level"] = m.number(row["level"], f"{where}: level")
    if cls in NOISY:
        if row.get("burst") is None:
            raise _bad(where, "needs burst: [Hz, bandwidth]")
        out["burst"] = m.numbers(row["burst"], f"{where}: burst", 2)
    if cls == "stop":
        for key in ("burst_ms", "release_level"):
            if row.get(key) is not None:
                out[key] = m.number(row[key], f"{where}: {key}")
        if "burst_ms" not in out:
            raise _bad(where, "needs burst_ms, its own or its class's")
    if cls == "trill":
        for key in ("rate", "depth"):
            if row.get(key) is None:
                raise _bad(where, f"needs {key}, its own or its class's")
            out[key] = m.number(row[key], f"{where}: {key}")
    return out


def _voice(m: _Model, noisy: bool) -> dict:
    v = m.conf.get("voice") or {}
    out = {}
    for key in ("pitch_start", "pitch_end"):
        if v.get(key) is None:
            raise _bad(f"voice: {key}", "needed")
        out[key] = m.number(v[key], f"voice: {key}")
    for key, default in _VOICE.items():
        out[key] = m.number(v.get(key, default), f"voice: {key}")
    out["upper_formants"] = [m.numbers(row, "voice: upper_formants", 2)
                             for row in _list(v.get("upper_formants"))]
    burst = v.get("burst")
    if isinstance(burst, dict):
        out["burst"] = {k: m.number(burst.get(k), f"voice: burst: {k}") for k in ("level", "bypass")}
    elif noisy:
        raise _bad("voice: burst", "needed, {level, bypass}, by the sounds that have a burst")
    nasal = v.get("nasal")
    if isinstance(nasal, dict):
        out["nasal"] = {"pole": m.numbers(nasal.get("pole"), "voice: nasal: pole", 2),
                        "zero": m.number(nasal.get("zero"), "voice: nasal: zero")}
    return out


def _timing(m: _Model) -> dict:
    t = m.conf.get("timing") or {}
    out = {key: m.number(t.get(key, default), f"timing: {key}") for key, default in _TIMING.items()}
    final = t.get("final_vowel") or {}
    out["final_vowel"] = {}
    for length in ("short", "long"):
        factor = 1.0
        for x in _list(final.get(length)):
            factor *= m.number(x, f"timing: final_vowel: {length}")
        out["final_vowel"][length] = round(factor, 6)
    out["voiced_release"] = t.get("voiced_release") is True
    return out


def _contours(con: sqlite3.Connection, conf: dict) -> dict | None:
    c = conf.get("contours")
    if not c:
        return None
    cells: dict = {}
    for count, long_at, data in con.execute(
            "SELECT syllables, long_at, data FROM phon_contour ORDER BY syllables, long_at"):
        d = json.loads(data)
        cues = {cue: (d.get(cue) or {}).get("median") for cue in ("pitch", "loudness", "length")}
        if all(isinstance(v, list) and len(v) == int(count) for v in cues.values()):
            cells.setdefault(str(count), {})[str(long_at)] = cues
    return {"none": one_line(c.get("none")), "later": one_line(c.get("later")),
            "below": int(c.get("below") or 0), "cells": cells}


def model(con: sqlite3.Connection, conf: dict) -> dict:
    """Everything the browser's engine needs, from the model tables and the store's file."""
    m = _Model(con, conf)
    w = conf["wording"]
    long_names = {str(v) for v in _list(conf.get("long"))}
    rows = con.execute("SELECT * FROM phon_segment ORDER BY ord").fetchall()
    rules = [{"id": r["id"], "segments": json.loads(r["segments"]),
              "becomes": json.loads(r["becomes"] or '""'),
              "environment": json.loads(r["environment"] or "{}")}
             for r in con.execute("SELECT * FROM phon_rule ORDER BY ord, id")
             if default_on(r["default_value"])]

    # Each symbol the engine can be asked for, with the segment it stands for.
    stands_for: dict[str, object] = {}
    by_grapheme = {r["phoneme"]: r for r in rows}
    for r in rows:
        if r["phonetic"]:
            stands_for.setdefault(r["phonetic"], r)
    for rule in rules:
        for g in rule["segments"]:
            symbol = rule["becomes"].get(g) if isinstance(rule["becomes"], dict) else rule["becomes"]
            if symbol and g in by_grapheme:
                stands_for.setdefault(symbol, by_grapheme[g])

    measured = conf.get("measured") or {}
    formants: dict[str, object] = {}
    for n, ptr in enumerate(_list(measured.get("formants"))):
        for key, value in m.table(ptr, f"measured: formants: {n + 1}").items():
            symbol = key if ptr["by"] == "phonetic" else (by_grapheme[key]["phonetic"] if key in by_grapheme else None)
            if symbol:
                formants[symbol] = value
    per_grapheme: dict[str, dict[str, float]] = {}
    for name in ("durations", "closures"):
        per_grapheme[name] = {}
        for n, ptr in enumerate(_list(measured.get(name))):
            where = f"measured: {name}: {n + 1}"
            for key, value in m.table(ptr, where).items():
                if ptr["by"] == "grapheme" and key in by_grapheme:
                    per_grapheme[name][key] = m.number(value, where)

    given = conf.get("sounds") or {}
    sounds: dict[str, dict] = {}
    for symbol, seg in stands_for.items():
        own = given.get(symbol) if isinstance(given.get(symbol), dict) else {}
        cls = own.get("class") or _class_of(conf, seg)
        if cls is None:
            continue
        if cls not in CLASSES:
            raise _bad(f"sounds: {symbol}: class", f"the engine has no such class ({', '.join(CLASSES)})")
        s = _sound(m, symbol, cls, seg["length"] in long_names, own, formants.get(symbol))
        if s is not None:
            sounds[symbol] = s

    segments = {}
    for r in rows:
        cls = _class_of(conf, r)
        segments[r["phoneme"]] = {
            "class": cls if cls and r["phonetic"] in sounds else None,
            "phonetic": r["phonetic"], "vowel": r["type"] == "vowel",
            "long": r["length"] in long_names, **({"place": r["place"]} if r["place"] else {})}
    noisy = any("burst" in s for s in sounds.values())
    out = {
        "what": one_line(w.get("what") or w["label"]),
        "wording": {k: one_line(w.get(k)) for k in ("label", "note", *BUTTONS) if w.get(k)},
        "orthography": guide_practice.orthography(guide_words.matcher(con)),
        "segments": segments,
        "sounds": sounds,
        "durations": per_grapheme["durations"],
        "closures": per_grapheme["closures"],
        "resolutions": [{"segment": r["segment"], "followed_by": json.loads(r["followed_by"] or "[]"),
                         "becomes": r["becomes"]}
                        for r in con.execute("SELECT * FROM phon_resolution ORDER BY ord, id")],
        "rules": rules,
        "voice": _voice(m, noisy),
        "timing": _timing(m),
    }
    contours = _contours(con, conf)
    if contours:
        out["contours"] = contours
    if conf.get("slow") is not None:
        out["slow"] = m.number(conf["slow"], "slow")
    place, dip = _place(m, conf), _dip(m, conf)
    if place:
        out["place"] = place
        nz = place.get("nasal")
        if nz:
            out["voice"]["place_nasal"] = {"ratio": nz["ratio"], "rest": nz["rest"]}
            if "murmur_zero" in nz and "nasal" in out["voice"]:
                out["voice"]["nasal"]["zero"] = nz["murmur_zero"]
    if dip:
        out["dip"] = dip
    return out


def files(con: sqlite3.Connection, store: Path) -> dict[str, str]:
    """The site files the sound needs, by path under the site's folder. Empty when the
    store has no sound."""
    conf = load_config(store)
    if conf is None:
        return {}
    out = {MODEL_REL: json.dumps(model(con, conf), ensure_ascii=False, separators=(",", ":")) + "\n"}
    for name in (*SCRIPTS, STYLE):
        out[f"assets/{name}"] = (ASSETS / name).read_text(encoding="utf-8")
    return out


def _blocks(conf: dict, up: str) -> tuple[str, str]:
    """(what goes in a page's head, what goes at the end of its text)."""
    w = conf["wording"]
    text = lambda key: escape(one_line(w.get(key)))      # noqa: E731
    head = (f'<link rel="stylesheet" href="{up}assets/{STYLE}">'
            + "".join(f'<script src="{up}assets/{name}" defer></script>' for name in SCRIPTS))
    words = "".join(f' data-{key}="{text(key)}"' for key in BUTTONS)
    note = (f'<p class="lectkit-sound-note">{text("note")} <span class="lectkit-sound-label">{text("label")}'
            f'</span></p>') if w.get("note") else ""
    body = (f'{note}<div hidden data-lectkit-sound data-model="{up}{MODEL_REL}" '
            f'data-words="{up}{WORDS_REL}" data-words-src="{up}{WORDS_SCRIPT}" '
            f'data-label="{text("label")}"{words}></div>')
    return head, body


def apply(store: Path, out: Path, rep) -> None:
    """Give every rendered page that has marked words the sound's links, mount and note.
    `rep` takes what was done, as the site shell's report does."""
    from lectkit import shell
    conf = load_config(store)
    if conf is None:
        return
    n = 0
    for rel in shell.pages(out):
        text = (out / rel).read_text(encoding="utf-8")
        if TAGGED not in text and DRAWN not in text:
            continue
        if "</head>" not in text or "</body>" not in text:
            rep.counts["sound: marked pages with no head or body"] += 1
            continue
        head, body = _blocks(conf, "../" * rel.count("/"))
        new = shell._between(text, HEAD, head, "</head>", None)
        new = shell._between(new, BODY, body, "</main>" if "</main>" in new else "</body>", None)
        if new != text:
            (out / rel).write_text(new, encoding="utf-8", newline="\n")
        n += 1
    rep.did.append(("sound", f"{n} page(s)"))


def _between(text: str, marks: tuple[str, str]) -> str:
    if marks[0] in text and marks[1] in text:
        return text[text.index(marks[0]):text.index(marks[1])]
    return ""


def regroup(gs, segments: set, graphemes: set) -> list[str]:
    """A written form's graphemes as the model's sounds: a sound the model names with several
    letters that the orthography keeps as separate graphemes is one segment. Letters that
    are a grapheme together were kept apart on purpose, so they are never joined."""
    out, i = [], 0
    while i < len(gs):
        take = next((n for n in range(len(gs) - i, 1, -1)
                     if "".join(gs[i:i + n]) in segments and "".join(gs[i:i + n]) not in graphemes), 1)
        out.append("".join(gs[i:i + take]))
        i += take
    return out


def check(store: Path) -> list[Finding]:
    """What is wrong with the rendered site's sound. Reads only the site and the store's
    sound file. A finding names a file and a count, never a word."""
    from html import unescape

    from lectkit.hgrep import Orthography
    from lectkit.matching import Matcher
    conf = load_config(store)
    if conf is None:
        return []
    _, out = site.locate(store)
    found: list[Finding] = []
    if not out.is_dir():
        raise RenderError("nothing is rendered yet")
    for f in sorted((out / SOUND_DIR).rglob("*")) if (out / SOUND_DIR).is_dir() else []:
        if f.suffix.lower() in AUDIO:
            found.append(Finding("ERROR", f.relative_to(out).as_posix(),
                                 "is an audio file in the sound folder; the sound is synthesised "
                                 "and no recording is published"))
    w = conf["wording"]
    label = f'data-label="{escape(one_line(w["label"]))}"'
    note = (f'<span class="lectkit-sound-label">{escape(one_line(w["label"]))}</span>'
            if w.get("note") else "")
    classes, marker, placeholder, matcher = None, None, "_", None
    if (out / MODEL_REL).is_file():
        doc = json.loads((out / MODEL_REL).read_text(encoding="utf-8"))
        classes = {g for g, s in doc["segments"].items() if s.get("class")}
        segments, own = set(doc["segments"]), set(doc["orthography"]["graphemes"])
        o = doc["orthography"]
        matcher = Matcher(Orthography(sorted(o["graphemes"], key=lambda s: (-len(s), s)),
                                      o["break_marker"], o["segment_markers"],
                                      bool(o["fold"]["case"]), bool(o["fold"]["marks"])))
    else:
        found.append(Finding("ERROR", MODEL_REL, "isn't there, though the store's sound is on"))
    if (out / WORDS_REL).is_file():
        words = json.loads((out / WORDS_REL).read_text(encoding="utf-8"))
        marker, placeholder = words.get("syllable_marker") or None, words.get("placeholder") or "_"
    elif matcher is not None:
        found.append(Finding("WARN", WORDS_REL, "isn't there, so no marked word's graphemes were checked"))
    for f in sorted(out.rglob("*.html")):
        rel = f.relative_to(out).as_posix()
        text = f.read_text(encoding="utf-8")
        if TAGGED not in text and DRAWN not in text:
            continue
        block = _between(text, BODY)
        if "data-lectkit-sound" not in text:
            if "<body" in text:         # a fragment of a page is given no sound of its own
                found.append(Finding("WARN", rel, "has marked words and no sound"))
        elif label not in block or note not in block:
            found.append(Finding("ERROR", rel, "has sound without the store's statement that it is synthesised"))
        if _AUDIO_REF.search(block) or _AUDIO_REF.search(_between(text, HEAD)):
            found.append(Finding("ERROR", rel, "names an audio file in its sound block; no recording is published"))
        if matcher is None or marker is None:
            continue
        unsounded = 0
        for attr in _SYL.findall(text):
            for entry in unescape(attr).split():
                if entry == placeholder:
                    continue
                gs = [matcher.split(s) for s in entry.split(marker) if s]
                unsounded += any(g is None or any(x not in classes for x in regroup(g, segments, own))
                                 for g in gs)
        if unsounded:
            found.append(Finding("ERROR", rel, f"has {unsounded} marked word(s) with a grapheme the "
                                               f"model gives no class of sound"))
    return found
