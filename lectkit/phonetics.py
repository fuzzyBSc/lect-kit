"""Transcribing a written form from a store's sound tables.

Carries out knowledge/spec_build.md, "The derived stage". Nothing here knows a sound
system. The tables (format phonology) give each segment a phonemic and a phonetic value,
resolutions that read one segment as another before named segments, and ordered rules
that change a segment's phonetic value in an environment. The first rule that fits a
segment wins. A rule's environment may name: `left` and `right` (the neighbouring
segments), `right_is_coda` (the right neighbour isn't followed by a vowel), `syllable`
(first, non_first, second, final, non_final), `word_final`, `between_vowels`, and
`position: word_initial`. Any other condition is an error, so a rule is never applied
with part of its environment unread.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from lectkit.syllables import Syllabifier

EDGE = "#"
ENVIRONMENT = {"left", "right", "right_is_coda", "syllable", "word_final", "between_vowels",
               "position"}
SYLLABLE = {"first": lambda i, last: i == 0, "non_first": lambda i, last: i > 0,
            "second": lambda i, last: i == 1, "final": lambda i, last: i == last,
            "non_final": lambda i, last: i < last}


class PhoneticsError(ValueError):
    pass


@dataclass(frozen=True)
class Rule:
    id: str
    segments: tuple[str, ...]
    becomes: object              # text, or a mapping from segment to symbol
    on: bool
    environment: dict


@dataclass
class Transcription:
    word: str
    segments: list[str]          # after the resolutions
    unknown: list[str]           # segments the tables have no value for
    syllables: list[str]
    phonemic: str = ""
    phonetic: str = ""
    applied: list[str] = field(default_factory=list)


def default_on(value) -> bool:
    """Whether a rule's `default` field, as the file wrote it, turns the rule on."""
    return str(value).strip().lower() in ("on", "true", "yes", "1")


class Phonology:
    def __init__(self, segments: dict[str, dict], resolutions: list[tuple[str, list, str]],
                 rules: list[Rule], syllabifier: Syllabifier, syllable_break: str = ""):
        self.seg, self.resolutions, self.rules = segments, resolutions, rules
        self.syl, self.brk = syllabifier, syllable_break or ""
        for r in rules:
            extra = set(r.environment) - ENVIRONMENT
            if extra or r.environment.get("syllable", "first") not in SYLLABLE \
                    or r.environment.get("position", "word_initial") != "word_initial":
                raise PhoneticsError(
                    f"rule {r.id}: its environment names a condition that isn't one "
                    f"({', '.join(sorted(extra)) or 'a position'})")

    def _vowel(self, s: str) -> bool:
        return (self.seg.get(s) or {}).get("type") == "vowel"

    def _fits(self, rule: Rule, segs: list[str], i: int, syllable: int, last: int) -> bool:
        env = rule.environment
        at = lambda k: segs[k] if 0 <= k < len(segs) else EDGE      # noqa: E731
        left, right = at(i - 1), at(i + 1)
        return not (
            ("left" in env and left not in env["left"])
            or ("right" in env and right not in env["right"])
            or (env.get("right_is_coda") and (right == EDGE or self._vowel(at(i + 2))))
            or ("syllable" in env and not SYLLABLE[env["syllable"]](syllable, last))
            or (env.get("word_final") and i != len(segs) - 1)
            or (env.get("between_vowels") and not (self._vowel(left) and self._vowel(right)))
            or ("position" in env and i != 0))

    def transcribe(self, word: str, switch: dict[str, bool] | None = None) -> Transcription:
        """The word's phonemic form, and its phonetic form with the syllable break between
        syllables. `switch` turns rules on or off by id; the rest keep their default."""
        switch = switch or {}
        core = word.strip().lower()
        raw = [u.text for u in self.syl.units(core)]
        segs = list(raw)
        for i, s in enumerate(segs):
            nxt = segs[i + 1] if i + 1 < len(segs) else None
            segs[i] = next((to for frm, before, to in self.resolutions
                            if s == frm and nxt in before), s)
        syllables = self.syl.syllables(core)
        t = Transcription(word, segs, [s for s in raw if s not in self.seg], syllables)
        counts = [self.syl.count(s) for s in syllables]
        where = [n for n, c in enumerate(counts) for _ in range(c)]
        symbols = []
        for i, s in enumerate(segs):
            syllable = where[i] if i < len(where) else max(len(counts) - 1, 0)
            hit = next((r for r in self.rules if switch.get(r.id, r.on) and s in r.segments
                        and self._fits(r, segs, i, syllable, len(counts) - 1)), None)
            if hit:
                symbols.append(hit.becomes[s] if isinstance(hit.becomes, dict) else hit.becomes)
                t.applied.append(hit.id)
            else:
                symbols.append((self.seg.get(s) or {}).get("phonetic") or f"⟨{s}⟩")
        t.applied = sorted(set(t.applied))
        t.phonemic = "".join((self.seg.get(s) or {}).get("phonemic") or f"⟨{s}⟩" for s in segs)
        parts, seen = [], 0
        for c in counts:
            parts.append("".join(symbols[seen:seen + c]))
            seen += c
        parts.append("".join(symbols[seen:]))
        t.phonetic = self.brk.join(p for p in parts if p)
        return t
