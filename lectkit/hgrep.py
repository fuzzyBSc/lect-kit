"""Search old sources for a word by its modern spelling, in every plausible historical spelling.

Carries out knowledge/spec_workflow.md, "Orthography and historical spelling search". The
lect's modern spelling comes from its orthography file and each recorder's spellings from
a historical-spelling register, so the tool holds no spelling system of its own. A hit
points to a line to read. It isn't a citation.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from lectkit import formats, layers, tiers, yamlio

ORTHOGRAPHY = "orthography.yaml"
REGISTER_GLOB = "historical_spelling_*.yaml"
REGISTER_PREFIX = "historical_spelling_"
GRAPHEME_SECTIONS = ("grapheme_correspondences", "grapheme_rules")
TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".tsv", ".csv", ".json", ".html", ".eaf", ""}


class HgrepError(ValueError):
    pass


def warn(msg: str) -> None:
    print(f"hgrep: warning: {msg}", file=sys.stderr)


# ─── Orthography ──────────────────────────────────────────────────────────────

@dataclass
class Orthography:
    graphemes: list[str]
    break_marker: str = ""
    segment_markers: list[str] = field(default_factory=list)
    fold_case: bool = True
    fold_marks: bool = True

    @classmethod
    def from_doc(cls, doc: object, source: str) -> "Orthography":
        if not isinstance(doc, dict) or not isinstance(doc.get("graphemes"), list):
            raise HgrepError(f"{source}: an orthography needs a graphemes list")
        gs = []
        for g in doc["graphemes"]:
            v = g.get("grapheme") if isinstance(g, dict) else None
            if not isinstance(v, str) or not v:
                raise HgrepError(f"{source}: every grapheme needs a grapheme field")
            gs.append(v)
        fold = doc.get("fold") or {}
        return cls(sorted(set(gs), key=lambda s: (-len(s), s)),
                   str(doc.get("break_marker") or ""),
                   [str(m) for m in doc.get("segment_markers") or [] if m],
                   bool(fold.get("case", True)), bool(fold.get("marks", True)))

    def fold(self, s: str) -> str:
        """Case- and mark-fold, one character in, one character out, so offsets survive."""
        out = []
        for c in s:
            if self.fold_marks:
                base = unicodedata.normalize("NFD", c)
                if base and not unicodedata.combining(base[0]):
                    c = base[0]
            out.append(c.lower() if self.fold_case else c)
        return "".join(out)

    def tokenize(self, word: str) -> tuple[str, ...]:
        """Split a modern form into graphemes, longest first. The break marker ends a
        grapheme without being one, and segment markers are dropped."""
        w = self.fold(word)
        for m in self.segment_markers:
            if m != self.break_marker:
                w = w.replace(m, "")
        graphemes = [self.fold(g) for g in self.graphemes]
        toks, i = [], 0
        while i < len(w):
            if self.break_marker and w.startswith(self.break_marker, i):
                i += len(self.break_marker)
                continue
            for g in graphemes:
                if w.startswith(g, i):
                    toks.append(g)
                    i += len(g)
                    break
            else:
                toks.append(w[i])
                i += 1
        return tuple(toks)


# ─── Registers ────────────────────────────────────────────────────────────────

def _alts(v) -> list[str]:
    if v is None:
        return []
    vals = v if isinstance(v, (list, tuple)) else [v]
    return [str(x).strip() for x in vals if x is not None]


def _clean(s: str) -> str:
    """Drop a trailing annotation in brackets: "o (unstressed)" → "o"."""
    return re.sub(r"\s*\(.*$", "", s).strip()


@dataclass
class Register:
    name: str
    graph: dict[tuple[str, ...], set[str]] = field(default_factory=dict)
    words: dict[tuple[str, ...], set[str]] = field(default_factory=dict)

    def merge(self, other: "Register") -> None:
        for k, v in other.graph.items():
            self.graph.setdefault(k, set()).update(v)
        for k, v in other.words.items():
            self.words.setdefault(k, set()).update(v)


def read_register(name: str, doc: object, orth: Orthography) -> Register:
    reg = Register(name)
    if not isinstance(doc, dict):
        return reg
    for sec in GRAPHEME_SECTIONS:
        rows = doc.get(sec)
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict):
                continue
            hist, mod = _alts(r.get("historical")), _alts(r.get("modern"))
            if "historical" in r and "modern" in r and not (hist and mod):
                continue    # stated on purpose: a deletion, or a mark not to convert
            if not hist or not mod:
                warn(f"{name}: rule {r.get('id', '?')} names no historical or no modern "
                     f"spelling in the fields the schema declares")
                continue
            edge = "".join(orth.segment_markers)   # a marker at an edge marks a position
            for m in mod:
                key = orth.tokenize(_clean(m))
                for h in hist:
                    h = _clean(h).strip(edge)
                    if key and h and " " not in h:
                        reg.graph.setdefault(key, set()).add(h)
    src = doc.get("source") if isinstance(doc.get("source"), dict) else {}
    own = src.get("spelling_field") or "historical"   # the register's own name for its spelling column
    rows = doc.get("word_list")
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        hist = _alts(r.get("historical", r.get(own)))
        for m in _alts(r.get("modern")) + _alts(r.get("alternatives")):
            key = orth.tokenize(m)
            for h in hist:
                if key and h:
                    reg.words.setdefault(key, set()).add(h)
    return reg


# ─── Loading a paradigm, plain or composed for an audience ────────────────────

@dataclass
class Paradigm:
    orthography: Orthography
    registers: dict[str, Register]
    _all: Register | None = None

    def universal(self) -> Register:
        if self._all is None:
            self._all = Register("ALL")
            for r in self.registers.values():
                self._all.merge(r)
        return self._all

    def register_for_path(self, path: Path) -> Register:
        """The register a folder on the path names, innermost first. A register with no
        year in its name covers that recorder's dated folders. No match → the union."""
        regs = self.registers
        for part in reversed(Path(path).resolve().parts):
            p = part.lower()
            if p in regs:
                return regs[p]
            undated = [n for n in regs if not re.search(r"\d", n) and p.startswith(n)
                       and re.fullmatch(r"\d{4}[a-z]?", p[len(n):] or "x")]
            if undated:
                return regs[max(undated, key=len)]
        return self.universal()


def _read(path: Path) -> object:
    return yamlio.load_file(path)


def load_paradigm(dirs: dict[str, Path], audience: str | None = None,
                  reg: tiers.Register | None = None) -> Paradigm:
    """Load from {tier: paradigm folder}. With one folder and no audience, files are read
    as they are; otherwise each file is composed for `audience` from the tiers holding it."""
    schemas = formats.load_schemas()

    def doc_for(rel: str, schema_name: str) -> object | None:
        found = {t: d / rel for t, d in dirs.items() if (d / rel).is_file()}
        if not found:
            return None
        if reg is None or audience is None:
            return _read(list(found.values())[0])
        return layers.compose({t: _read(p) for t, p in found.items()}, audience, reg,
                              schemas.get(schema_name)).doc

    try:
        odoc = doc_for(ORTHOGRAPHY, "orthography")
    except (yamlio.YamlError, layers.LayerError) as e:
        raise HgrepError(f"{ORTHOGRAPHY}: {e}") from e
    if odoc is None:
        where = ", ".join(str(d / ORTHOGRAPHY) for d in dirs.values())
        raise HgrepError(f"no orthography: {where} not found. hgrep needs the lect's "
                         f"modern graphemes and doesn't guess them")
    orth = Orthography.from_doc(odoc, ORTHOGRAPHY)

    names = sorted({p.name for d in dirs.values() for p in d.glob(REGISTER_GLOB)})
    regs: dict[str, Register] = {}
    for rel in names:
        name = rel[len(REGISTER_PREFIX):-len(".yaml")].lower()
        try:
            regs[name] = read_register(name, doc_for(rel, "historical-spelling"), orth)
        except (yamlio.YamlError, layers.LayerError) as e:
            warn(f"skipping {rel}: {e}")
    return Paradigm(orth, regs)


# ─── Regex ────────────────────────────────────────────────────────────────────

def build_regex(word: str, reg: Register, orth: Orthography, sep: str) -> str:
    toks = orth.tokenize(word)
    graph = {k: sorted({orth.fold(h) for h in v}, key=lambda s: (-len(s), s))
             for k, v in reg.graph.items()}
    maxspan = max((len(k) for k in graph), default=1)

    @lru_cache(maxsize=None)
    def from_pos(i: int) -> str:
        if i >= len(toks):
            return ""
        branches = []
        for n in range(1, min(maxspan, len(toks) - i) + 1):
            span = toks[i:i + n]
            opts = list(graph.get(span, ()))
            if n == 1 and toks[i] not in opts:
                opts.append(toks[i])
            if not opts:
                continue
            opts.sort(key=lambda s: (-len(s), s))
            piece = "(?:" + "|".join(re.escape(x) for x in opts) + ")"
            rest = from_pos(i + n)
            branches.append(piece + (sep + rest if rest else ""))
        return branches[0] if len(branches) == 1 else "(?:" + "|".join(branches) + ")"

    core = from_pos(0)
    whole = sorted({orth.fold(h) for h in reg.words.get(toks, ())}, key=lambda s: (-len(s), s))
    if whole:
        core = "(?:" + "|".join(re.escape(h) for h in whole) + "|" + core + ")"
    return core


# ─── Command line ─────────────────────────────────────────────────────────────

def iter_files(paths, recursive: bool, include, exclude):
    for p in map(Path, paths):
        if p.is_file():
            yield p
        elif p.is_dir():
            if not recursive:
                print(f"hgrep: {p}: Is a directory", file=sys.stderr)
                continue
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for f in sorted(files):
                    fp = Path(root) / f
                    if include and not any(fnmatch.fnmatch(f, g) for g in include):
                        continue
                    if not include and fp.suffix.lower() not in TEXT_SUFFIXES:
                        continue
                    if exclude and any(fnmatch.fnmatch(f, g) for g in exclude):
                        continue
                    yield fp
        else:
            print(f"hgrep: {p}: No such file or directory", file=sys.stderr)


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        add_help=False,
        description="grep for a modern-spelling word in every plausible historical spelling, "
                    "chosen by the recorder whose folder each file is in.")
    ap.add_argument("word", nargs="?", help="the word in modern spelling")
    ap.add_argument("paths", nargs="*", default=["corpus"], help="files or folders (default: corpus)")
    ap.add_argument("--paradigm", default="paradigm", metavar="DIR",
                    help="the folder holding orthography.yaml and the registers (default: paradigm)")
    ap.add_argument("--tiers", metavar="REGISTER",
                    help="a tier register: read each readable tier's paradigm/ and compose for --as")
    ap.add_argument("--as", dest="audience", metavar="TIER", help="the tier to search as, with --tiers")
    ap.add_argument("-n", "--line-number", action="store_true", help="prefix each line with its number")
    ap.add_argument("-c", "--count", action="store_true", help="print a count of matching lines per file")
    ap.add_argument("-l", "--files-with-matches", action="store_true", help="print only names of files with a match")
    ap.add_argument("-L", "--files-without-match", action="store_true", help="print only names of files with no match")
    ap.add_argument("-o", "--only-matching", action="store_true", help="print only the matched spelling")
    ap.add_argument("-w", "--word-regexp", action="store_true", help="match whole words only")
    ap.add_argument("-H", "--with-filename", action="store_true", default=None, help="print the file name for each match")
    ap.add_argument("-h", "--no-filename", action="store_false", dest="with_filename", help="suppress file names")
    ap.add_argument("-A", "--after-context", type=int, default=0, metavar="N")
    ap.add_argument("-B", "--before-context", type=int, default=0, metavar="N")
    ap.add_argument("-C", "--context", type=int, default=None, metavar="N")
    ap.add_argument("-r", "--recursive", action="store_true", default=True, help="recurse into folders (default)")
    ap.add_argument("--no-recursive", action="store_false", dest="recursive")
    ap.add_argument("--include", action="append", metavar="GLOB", help="search only files matching GLOB")
    ap.add_argument("--exclude", action="append", metavar="GLOB", help="skip files matching GLOB")
    ap.add_argument("-s", "--case-sensitive", action="store_true", help="don't fold case")
    ap.add_argument("--keep-diacritics", action="store_true", help="don't fold combining marks")
    ap.add_argument("--separator", default=None,
                    help="regex allowed between graphemes (default: one optional segment marker "
                         "from the orthography; pass '' for none)")
    ap.add_argument("--system", metavar="NAME", help="force one register, or ALL")
    ap.add_argument("--show-system", action="store_true", help="tag each output line with the register used")
    ap.add_argument("--show-regex", action="store_true", help="print the regex for each register used, then search")
    ap.add_argument("--list-systems", action="store_true", help="list the known registers and exit")
    ap.add_argument("--help", action="help", help="show this help and exit")
    return ap


def _load(a) -> Paradigm:
    if a.tiers:
        if not a.audience:
            raise HgrepError("--tiers needs --as TIER")
        reg = tiers.load(a.tiers)
        if reg.problems:
            raise HgrepError(f"{a.tiers}: {reg.problems[0]}")
        try:
            readable = layers.order(reg, a.audience)
        except layers.LayerError as e:
            raise HgrepError(str(e)) from e
        dirs = {t: reg.tiers[t].store_path / "paradigm" for t in readable
                if reg.tiers[t].store_path is not None}
        return load_paradigm(dirs, a.audience, reg)
    return load_paradigm({"": Path(a.paradigm)})


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = parser()
    a = ap.parse_args(argv)
    try:
        par = _load(a)
    except HgrepError as e:
        print(f"hgrep: {e}", file=sys.stderr)
        return 2
    orth = par.orthography
    if a.case_sensitive:
        orth.fold_case = False
    if a.keep_diacritics:
        orth.fold_marks = False

    if a.list_systems:
        for n, r in par.registers.items():
            print(f"{n:22} {len(r.graph):3} grapheme mappings  {len(r.words):4} word-list forms")
        print(f"{'ALL':22} fallback: the union of every register above")
        return 0
    if not a.word:
        ap.error("a word is required")

    if a.context is not None:
        a.after_context = a.before_context = a.context
    sep = a.separator
    if sep is None:
        sep = ("[" + "".join(re.escape(m) for m in orth.segment_markers) + "]?"
               if orth.segment_markers else "")
    forced = None
    if a.system:
        forced = par.universal() if a.system.upper() == "ALL" else par.registers.get(a.system.lower())
        if forced is None:
            ap.error(f"unknown system {a.system!r}; see --list-systems")

    compiled: dict[str, re.Pattern] = {}

    def pattern_for(reg: Register) -> re.Pattern:
        if reg.name not in compiled:
            rx = build_regex(a.word, reg, orth, sep)
            if a.word_regexp:
                rx = r"(?<!\w)" + rx + r"(?!\w)"
            compiled[reg.name] = re.compile(rx)
            if a.show_regex:
                print(f"[{reg.name}] {rx}", file=sys.stderr)
        return compiled[reg.name]

    files = list(iter_files(a.paths, a.recursive, a.include, a.exclude))
    show_name = a.with_filename if a.with_filename is not None else (
        len(files) > 1 or any(Path(p).is_dir() for p in a.paths))
    any_match = False

    for fp in files:
        reg = forced or par.register_for_path(fp)
        rx = pattern_for(reg)
        try:
            lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as e:
            print(f"hgrep: {fp}: {e}", file=sys.stderr)
            continue
        hits = [i for i, ln in enumerate(lines) if rx.search(orth.fold(ln))]
        any_match = any_match or bool(hits)
        name = fp.as_posix()
        tag = f"[{reg.name}] " if a.show_system else ""
        if a.files_with_matches or a.files_without_match:
            if bool(hits) == bool(a.files_with_matches):
                print(tag + name)
            continue
        if a.count:
            print(f"{tag}{name + ':' if show_name else ''}{len(hits)}")
            continue
        hitset, shown, last = set(hits), set(), -2
        for i in hits:
            lo, hi = max(0, i - a.before_context), min(len(lines), i + a.after_context + 1)
            if (a.before_context or a.after_context) and last >= 0 and lo > last + 1:
                print("--")
            for j in range(lo, hi):
                if j in shown:
                    continue
                shown.add(j)
                is_hit = j in hitset
                sepch = ":" if is_hit else "-"
                prefix = tag + (name + sepch if show_name else "") + (f"{j + 1}{sepch}" if a.line_number else "")
                if a.only_matching and is_hit:
                    for m in rx.finditer(orth.fold(lines[j])):
                        print(prefix + lines[j][m.start():m.end()])
                elif not a.only_matching:
                    print(prefix + lines[j])
                last = j
    return 0 if any_match else 1
