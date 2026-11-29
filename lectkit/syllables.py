"""Dividing a written form into syllables, from a store's syllabifier data.

Carries out knowledge/spec_build.md, "The derived stage". Nothing here knows a spelling
system. The data (format syllabifier) gives the letter groups that are one sound
(`digraphs`, matched in the order listed), the `vowels`, and under `division` how the
consonants between two vowels are shared out: `onset` is how many of them open the next
syllable, `closing` lists consonants that stay with a named vowel before them, and
`prefixes` lists openings that are split off whole before the rest is divided. The break
marker is the orthography's.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Unit:
    """One sound of a written form: its letters, whether it is a vowel, and whether the
    break marker in front of it is what keeps it apart from the sound before."""
    text: str
    vowel: bool
    marked: bool = False


class Syllabifier:
    def __init__(self, data: dict, break_marker: str = ""):
        self.digraphs = [str(d) for d in data.get("digraphs") or []]
        self._fused = set(self.digraphs)
        self.vowels = {str(v) for v in data.get("vowels") or []}
        division = data.get("division") or {}
        self.onset = int(division.get("onset", 1))
        self.closing = [({str(c) for c in _list(r.get("coda"))}, {str(v) for v in _list(r.get("after"))})
                        for r in division.get("closing") or []]
        self.prefixes = [str(p) for p in division.get("prefixes") or []]
        self.brk = break_marker or ""

    def units(self, word: str) -> list[Unit]:
        """The sounds of a word in order. A character that is no letter carries no sound;
        a letter the data doesn't list is taken as a consonant."""
        w, out, i, pending = word.lower(), [], 0, False
        while i < len(w):
            if self.brk and w.startswith(self.brk, i):
                pending, i = True, i + len(self.brk)
                continue
            text = next((d for d in self.digraphs if w.startswith(d, i)), w[i])
            i += len(text)
            if not text.isalpha():
                continue
            marked = pending and bool(out) and (out[-1].text[-1] + text[0]) in self._fused
            out.append(Unit(text, text in self.vowels, marked))
            pending = False
        return out

    def _closes(self, coda: Unit, before: Unit) -> bool:
        return any(coda.text in codas and before.text in after for codas, after in self.closing)

    def syllables(self, word: str) -> list[str]:
        """The syllables of a word as written, the break marker kept in front of a sound
        it holds apart from the one before."""
        w = word.lower()
        letters = "".join(c for c in w if c.isalpha() or (self.brk and c in self.brk))
        for p in self.prefixes:
            if letters.startswith(p) and len(letters) > len(p):
                return [p] + self.syllables(letters[len(p):])
        units = self.units(w)
        spell = lambda us: "".join((self.brk if u.marked else "") + u.text for u in us)   # noqa: E731
        out, cur, i, n = [], [], 0, len(units)
        while i < n and not units[i].vowel:
            cur.append(units[i])
            i += 1
        while i < n:
            cur.append(units[i])
            i += 1
            coda = []
            while i < n and not units[i].vowel:
                coda.append(units[i])
                i += 1
            if i >= n or (len(coda) == 1 and self._closes(coda[0], cur[-1])):
                keep = len(coda)
            else:
                keep = max(len(coda) - self.onset, 0)
            out.append(spell(cur + coda[:keep]))
            cur = coda[keep:]
        if cur:
            out.append(spell(cur))
        return out

    def count(self, syllable: str) -> int:
        """How many sounds a syllable holds."""
        return len(self.units(syllable))


def _list(v) -> list:
    return [] if v is None else list(v) if isinstance(v, (list, tuple)) else [v]
