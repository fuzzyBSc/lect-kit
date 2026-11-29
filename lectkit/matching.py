"""The matching key of a written form (knowledge/spec_workflow.md, "1. Corpus").

A token and a predicted form meet on a key computed from the lect's orthography file. The
grapheme splitting is `lectkit.hgrep.Orthography`'s; nothing here knows a spelling system.
"""
from __future__ import annotations

from lectkit.hgrep import Orthography

_CUT = "\0"


class Matcher:
    """Keys under one orthography. The grapheme split is the orthography's own
    (`Orthography.tokenize`: longest grapheme first, the break marker ending a grapheme),
    done here in one pass over the folded form with the graphemes folded once."""

    def __init__(self, orth: Orthography):
        self.orth = orth
        self.graphemes = {orth.fold(g) for g in orth.graphemes}
        self.letters = {c for g in self.graphemes for c in g}
        # A segment marker that is also the break marker is the break marker.
        self.markers = [m for m in orth.segment_markers if m != orth.break_marker]
        self._keys: dict[str, str | None] = {}
        self._by_first: dict[str, list[str]] = {}
        for g in sorted(self.graphemes, key=lambda g: (-len(g), g)):
            self._by_first.setdefault(g[0], []).append(g)
        self._longest = max([len(g) for g in self.graphemes] + [1])

    def _tokens(self, piece: str) -> list[str]:
        """The graphemes of a folded stretch with no segment marker in it."""
        out, i, n, brk = [], 0, len(piece), self.orth.break_marker
        while i < n:
            if brk and piece.startswith(brk, i):
                i += len(brk)
                continue
            g = next((g for g in self._by_first.get(piece[i], ()) if piece.startswith(g, i)),
                     piece[i])
            out.append(g)
            i += len(g)
        return out

    def split(self, written: str) -> tuple[str, ...] | None:
        """The graphemes of a written form, or None when its letters aren't all graphemes.
        A segment marker ends a grapheme, so letters on either side of one never join."""
        w = self.orth.fold(written)
        for m in self.markers:
            w = w.replace(m, _CUT)
        out: list[str] = []
        for piece in w.split(_CUT):
            out += self._tokens(piece)
        return tuple(out) if out and all(g in self.graphemes for g in out) else None

    def _fuses(self, tail: list[str], g: str) -> bool:
        """Whether the graphemes at the end of a key would read differently with `g`
        written straight after them: some grapheme starts inside them and runs into `g`."""
        rest = g
        for t in reversed(tail):
            rest = t + rest
            reach = len(rest) - len(g)
            if reach >= self._longest:
                break
            if any(len(h) > reach and rest.startswith(h) for h in self._by_first.get(rest[0], ())):
                return True
        return False

    def key(self, written: str) -> str | None:
        """The graphemes joined, with the break marker only where two neighbours would
        otherwise read as other graphemes. None when the form isn't lect material."""
        if written not in self._keys:
            gs = self.split(written)
            if gs is None:
                self._keys[written] = None
            else:
                parts: list[str] = []
                run: list[str] = []          # the graphemes since the last break marker
                for g in gs:
                    if run and self._fuses(run[-self._longest:], g):
                        parts.append(self.orth.break_marker)
                        run = []
                    parts.append(g)
                    run.append(g)
                self._keys[written] = "".join(parts)
        return self._keys[written]


_MATCHERS: dict[int, Matcher] = {}


def form_key(orth: Orthography, form: str) -> str | None:
    """The matching key of `form` under `orth`: the one function every stage keys with,
    so a generated form and a token of the same spelling always meet. None when the form's
    letters aren't all graphemes of the orthography."""
    m = _MATCHERS.get(id(orth))
    if m is None or m.orth is not orth:
        m = _MATCHERS[id(orth)] = Matcher(orth)
    return m.key(form)
