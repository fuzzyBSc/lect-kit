"""Placing the words of a line nobody was recorded saying (features/guide_pages.feature,
features/check_guides.feature).

A consumer: it reads the database's tables and nothing else. A word is keyed the way a
token and a built form are (lectkit/matching.py), under the orthography the model tables
hold, and is then one of

    recorded    a unit of the declared lect holds a word of that key
    built       a cell of the declared lect, or one of its alternants, builds the key
    headword    the register lists a word of that key, as a headword or a variant
    elsewhere   the key is recorded or built, but not in the declared lect
    licensed    the block names the word as one nothing need place, with a reason
    unplaced    none of the above

The first that holds is the word's placing. Nothing a guide file carries about its own
words is read.
"""
from __future__ import annotations

import json
import re
import sqlite3

from lectkit.hgrep import Orthography
from lectkit.matching import Matcher

PLACINGS = ("recorded", "built", "headword", "elsewhere", "licensed", "unplaced")
WORST = ("unplaced", "elsewhere", "headword", "built", "licensed", "recorded")
_EDGES = re.compile(r"^\W+|\W+$")


def tables(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def matcher(con: sqlite3.Connection) -> Matcher:
    """The matching key's orthography, from the model tables. A model with none keys nothing."""
    graphemes = [r[0] for r in con.execute(
        "SELECT g.grapheme FROM grapheme g JOIN model_file f ON f.path = g.file "
        "WHERE f.format = 'orthography' ORDER BY g.ord")]
    rest: dict[str, list] = {}
    for section, key, data in con.execute(
            "SELECT section, key, data FROM model_record WHERE format = 'orthography' ORDER BY ord"):
        rest.setdefault(section, []).append((key, json.loads(data)))
    fold = {k: v for k, v in rest.get("fold", [])}
    brk = next((str(v) for _, v in rest.get("break_marker", [])), "")
    return Matcher(Orthography(
        sorted(set(graphemes), key=lambda s: (-len(s), s)), brk,
        [str(v) for _, v in rest.get("segment_markers", []) if v],
        bool(fold.get("case", True)), bool(fold.get("marks", True))))


def words(text: object) -> list[str]:
    """The words of a line: its runs of letters, without the marks at their edges."""
    return [w for w in (_EDGES.sub("", p) for p in str(text or "").split()) if w]


class Words:
    """Where the database places a word, held for the length of one check or render."""

    def __init__(self, con: sqlite3.Connection):
        self.con = con
        self.matcher = matcher(con)
        self.has_forms = "form" in tables(con)
        self.lects = [r[0] for r in con.execute("SELECT id FROM lect ORDER BY ord")]
        self.recorded: dict[str, set] = {}
        for key, lect in con.execute(
                "SELECT DISTINCT t.key, COALESCE(u.project_lect, u.lect) FROM token t "
                "JOIN utterance u ON u.id = t.utterance_id JOIN document d ON d.id = u.document_id "
                "WHERE t.status IS NULL AND d.attests = 1"):
            self.recorded.setdefault(key, set()).add(lect)
        self.listed: dict[str, set] = {}          # key -> the lects whose register lists it
        for form, lect in con.execute(
                "SELECT headword, lect FROM lexeme WHERE headword IS NOT NULL UNION ALL "
                "SELECT v.form, x.lect FROM lexeme_variant v JOIN lexeme x ON x.id = v.lexeme_id"):
            key = self.matcher.key(str(form))
            if key:
                self.listed.setdefault(key, set()).add(lect)
        self._built: dict[str, set] = {}

    def key(self, word: str) -> str | None:
        return self.matcher.key(word)

    def built(self, key: str) -> set:
        """The lects in which a cell or an alternant builds the key."""
        if key not in self._built:
            found: set = set()
            for lect in self.lects if self.has_forms else []:
                hit = self.con.execute("SELECT 1 FROM form WHERE lect = ? AND key = ? LIMIT 1",
                                       (lect, key)).fetchone()
                if hit is None:
                    hit = self.con.execute(
                        "SELECT 1 FROM form_alternant a JOIN form f ON f.id = a.form_id "
                        "WHERE a.key = ? AND f.lect = ? LIMIT 1", (key, lect)).fetchone()
                if hit is not None:
                    found.add(lect)
            self._built[key] = found
        return self._built[key]

    def place(self, word: str, lect: str | None, licensed: object = None) -> str:
        """The placing of one word in a lect. With no lect, any lect's record or cell places it."""
        if isinstance(licensed, dict) and str(licensed.get(word) or "").strip():
            return "licensed"
        key = self.key(word)
        if not key:
            return "unplaced"
        said, made = self.recorded.get(key, set()), self.built(key)
        if lect in said or (lect is None and said):
            return "recorded"
        if lect in made or (lect is None and made):
            return "built"
        if self.listed.get(key, set()) & {None, lect}:
            return "headword"
        return "elsewhere" if said or made else "unplaced"

    def line(self, text: object, lect: str | None, licensed: object = None) -> list[tuple[str, str]]:
        """(word, placing) for each word of a line."""
        return [(w, self.place(w, lect, licensed)) for w in words(text)]


def worst(placings: list[str]) -> str:
    """The placing that says most about a line: the weakest its words have."""
    return next((p for p in WORST if p in placings), "unplaced")
