"""An audience's database of everything it can see, with the tier of every value.

Carries out knowledge/spec_classification.md, "Audience database". The database holds
readable restricted text: it's as restricted as the most restricted tier in it, built
outside every store, and ephemeral.
"""
from __future__ import annotations

import hashlib
import os
import posixpath
import re
import sqlite3
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from lectkit import (corpus_fills, corpus_format, denylist, format_words, formats, guides,
                     image_text, layers, shared_lists, yamlio)
from lectkit.tiers import Register

FORMAT = "1"
PASSAGE_WORDS = 5
ROWS_AT_ONCE = 50_000            # a build writes its rows to the database this many at a time
YAML_SUFFIXES = {".yaml", ".yml"}
MARKDOWN_SUFFIXES = {".md", ".markdown"}
# One list of what a media file is, for the database and for the media manifest
# (lectkit/media.py reads AUDIO_SUFFIXES from here).
AUDIO_SUFFIXES = (".mp3", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac", ".3gp", ".webm")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
VIDEO_SUFFIXES = (".mp4", ".webm")
MEDIA_SUFFIXES = {*AUDIO_SUFFIXES, *IMAGE_SUFFIXES, *VIDEO_SUFFIXES}
# A file's name is read as one more line of the file, at line 0 (knowledge/
# spec_classification.md, "A file's name is a line of the file").
NAME_KIND = "file name"
NAME_LINE = 0


def name_parts(rel: str) -> list[str]:
    """A store-relative path as its names: each folder's, then the file's with its extension
    dropped. An underscore is read as a space, since it joins words in a name and the scan's
    words don't break at one; `-` and `.` already break words wherever they are written."""
    parts = rel.split("/")
    parts[-1] = posixpath.splitext(parts[-1])[0]
    return [x.replace("_", " ") for x in parts]


def name_text(rel: str) -> str:
    """The line a file's name is read as."""
    return "/".join(name_parts(rel))

KIT_DIR = ".lectkit"   # kit configuration in a store, such as accepted scan matches
# A tier's recorded decisions about matches. They're scanned as source, but they're neither
# model material (an accepted text would otherwise match the stores below) nor part of a
# store's digest (recording a decision would otherwise make every database above stale).
# Grants, reviews and drafts are read as source like any other file, but are never the
# tier's model material (project custodian's ruling, 2026-11-13; TIER_KEYED_FILES below).
# The scan key is kept out altogether: it is a secret, not knowledge.
DECISION_FILES = {f"{KIT_DIR}/scan_key"}
# Where a scan writes its report about the stores below. Reports are no tier's material, and
# the scanning tier's own aren't read into its database, so writing one makes it neither
# stale nor a match. A lower store's reports folder is still read as its source.
REPORTS_DIR = f"{KIT_DIR}/reports"
# A tier's grants, reviews and drafts map each lower tier to a list (lectkit/grants.py). A
# top-level key there that names a tier of the register is that format's own word, not the
# tier's material: every tier reads the register. The files are never the tier's model
# material, in its own screen or any above it: a granted item is released text, not held
# text, so granting never needs a further grant (project custodian's ruling, 2026-11-13).
# They are still scanned as source where the store is the lower one, so a lower tier's
# grant list can't carry a higher tier's word down.
TIER_KEYED_FILES = {f"{KIT_DIR}/accepted_matches.yaml", f"{KIT_DIR}/reviewed_findings.yaml",
                    f"{KIT_DIR}/proposed_grants.yaml"}


def kit_unread(rel: str) -> bool:
    """Whether a file the scanning tier's own database leaves out: its scan key and its
    reports. Everything else in its .lectkit/ folder is its material, as in every other
    audience's database, so a tier's material is the same whichever tier screens."""
    return rel in DECISION_FILES or rel.startswith(REPORTS_DIR + "/")


# A tier's own list of files in its store that aren't its material (README, agent notes,
# .gitignore...). The tier decides. It's part of the store's digest, since it changes what
# the database holds, but it isn't material itself.
EXCLUDE_FILE = f"{KIT_DIR}/not_material.txt"
# A tier's own list of fields whose values are structure, not knowledge: enumerations and
# bookkeeping (a status, a type, a tag list, a generated-by stamp). It covers YAML keys and
# markdown frontmatter keys; `body_fields` in the same file covers lines of a markdown body.
# Like the exclusion list, it's digested but isn't material.
STRUCTURE_FILE = f"{KIT_DIR}/structure.yaml"
CORPUS_DIR = "corpus"


def structure_fields(store: Path) -> set[str]:
    f = store / STRUCTURE_FILE
    if not f.is_file():
        return set()
    try:
        d = yamlio.load_file(f)
    except yamlio.YamlError:
        raise BuildError(f"{STRUCTURE_FILE} is not valid YAML") from None
    fields = (d or {}).get("fields", []) if isinstance(d, dict) else None
    if not isinstance(fields, list) or not all(isinstance(x, str) and x for x in fields):
        raise BuildError(f"{STRUCTURE_FILE} must be {{fields: [field names]}}")
    return set(fields)


def structure_headings(store: Path) -> set[str]:
    """The heading lines a store declares in its structure file, as written: the section
    headings its documents' format gives every one of them. A line of the store's markdown
    that is exactly one of these is its format, not its material."""
    f = store / STRUCTURE_FILE
    if not f.is_file():
        return set()
    try:
        d = yamlio.load_file(f)
    except yamlio.YamlError:
        raise BuildError(f"{STRUCTURE_FILE} is not valid YAML") from None
    rows = (d or {}).get("headings", []) if isinstance(d, dict) else None
    if not isinstance(rows, list) or not all(isinstance(x, str) and x.strip() for x in rows):
        raise BuildError(f"{STRUCTURE_FILE}: headings must be a list of heading lines")
    return {x.strip() for x in rows}


def structure_body_fields(store: Path) -> set[str]:
    """The fields a store declares, in its structure file, as written in the body of its
    documents: an entry's bookkeeping set out as `field: value` lines or as bold labels."""
    f = store / STRUCTURE_FILE
    if not f.is_file():
        return set()
    try:
        d = yamlio.load_file(f)
    except yamlio.YamlError:
        raise BuildError(f"{STRUCTURE_FILE} is not valid YAML") from None
    rows = (d or {}).get("body_fields", []) if isinstance(d, dict) else None
    if not isinstance(rows, list) or not all(
            isinstance(x, str) and FRONTMATTER_KEY.fullmatch(x + ":") for x in rows):
        raise BuildError(f"{STRUCTURE_FILE}: body_fields must be a list of field names")
    return set(rows)


_BODY_LABEL = re.compile(r"\*\*([^*:]+):\*\*")


def body_structure_line(line: str, fields: set[str]) -> bool:
    """Whether a markdown body line is only declared body fields and their short values.

    Two ways of writing count, each from the margin: `field: value`, and one or more bold
    labels each with its value (`**Field name:** value`), a label naming the field its words
    spell in lower case with `_` for each space. Every value is 3 words or fewer, as a
    structure field's is in a YAML file; a longer one is content, and so is the line."""
    if not fields or not line.strip() or line[0].isspace():
        return False
    short = lambda v: len(v.split()) <= STRUCTURE_MAX_WORDS      # noqa: E731
    m = FRONTMATTER_KEY.match(line)
    if m:
        return m.group(1) in fields and short(line[m.end():])
    parts = _BODY_LABEL.split(line.rstrip())
    if len(parts) < 3 or parts[0]:
        return False
    return all("_".join(label.lower().split()) in fields and short(value)
               for label, value in zip(parts[1::2], parts[2::2]))


_PLACE = re.compile(r"[{][a-z_]+([.]{3})?[}]")
_ONE_RUN, _SEVERAL_WORDS = r"(\S+)", r"(\S(?:.*?\S)?)"


def _sentence(text: str) -> re.Pattern:
    """A declared sentence as a pattern: its fixed words with any run of spaces between
    them, and a group at each place for what is filled in there."""
    parts = _PLACE.split(" ".join(text.split()))    # fixed, place, fixed, place, ... fixed
    out = []
    for i, part in enumerate(parts):
        if i % 2:
            out.append(_SEVERAL_WORDS if part else _ONE_RUN)
        else:
            out.append(r"\s+".join(re.escape(w) for w in part.split(" ")))
    return re.compile("".join(out))


def generated_cells(store: Path) -> list[re.Pattern]:
    """The generated cells a store declares in its structure file: sentences a script
    writes whole into a cell of the project's analysis tables in its corpus documents, each
    with `{name}` where a word is filled in and `{name...}` where several words are. A cell
    is such a sentence only when the whole cell is the sentence, with one run of characters
    without a space at each `{name}` and one word or more at each `{name...}`. Everything a
    place takes stays the tier's material: only the sentence's fixed words are format."""
    f = store / STRUCTURE_FILE
    if not f.is_file():
        return []
    try:
        d = yamlio.load_file(f)
    except yamlio.YamlError:
        raise BuildError(f"{STRUCTURE_FILE} is not valid YAML") from None
    rows = (d or {}).get("generated_cells", []) if isinstance(d, dict) else None
    if not isinstance(rows, list) or not all(
            isinstance(x, str) and "|" not in x
            and len(re.findall(r"[^\W\d_]+", _PLACE.sub(" ", x))) >= 3 for x in rows):
        raise BuildError(f"{STRUCTURE_FILE}: generated_cells must be a list of sentences, each "
                         "with three words or more beside its {places}")
    return [_sentence(x) for x in rows]


def syllable_displays(store: Path) -> list[tuple[str, str, str]]:
    """The syllable displays a store declares in its structure file, as (opens, syllable,
    word): a markdown line that opens with `opens` writes words broken into syllables, with
    `syllable` between the syllables of a word and `word` between words."""
    f = store / STRUCTURE_FILE
    if not f.is_file():
        return []
    try:
        d = yamlio.load_file(f)
    except yamlio.YamlError:
        raise BuildError(f"{STRUCTURE_FILE} is not valid YAML") from None
    rows = (d or {}).get("syllable_displays", []) if isinstance(d, dict) else None
    keys = ("opens", "syllable", "word")
    if not isinstance(rows, list) or not all(
            isinstance(r, dict) and set(r) == set(keys)
            and all(isinstance(r[k], str) and r[k].strip() for k in keys) for r in rows):
        raise BuildError(f"{STRUCTURE_FILE}: syllable_displays must be a list of "
                         "{opens, syllable, word}")
    return [tuple(r[k] for k in keys) for r in rows]


def whole_words(line: str, displays: list[tuple[str, str, str]]) -> str:
    """A syllable display line with each word's syllables joined, so the line is read as
    the words it spells and no syllable stands as a word. Any other line is unchanged."""
    for opens, syllable, word in displays:
        if line.startswith(opens):
            return opens + " " + " ".join(
                "".join(x.strip() for x in w.split(syllable)) for w in line[len(opens):].split(word))
    return line


# In a YAML file a structure field's value is cleared only when it is short: a sentence
# under a field named `type` or `status` is still content.
STRUCTURE_MAX_WORDS = 3
# The keys of a term register whose values are rules (terms, variants, patterns).
RULE_KEYS = {"term", "terms", "form", "forms", "word", "words", "headword", "lemma",
             "variant", "variants", "pattern", "patterns", "regex",
             "suffix_guard",   # a regex appended to a pattern to rule out a look-alike
             *denylist.NAME_KEYS}   # an entry's own name: a term of the entry, under its options

FRONTMATTER_KEY = re.compile(r"^([A-Za-z_][\w-]*)\s*:")


def frontmatter_structure_lines(lines: list[str], fields: set[str]) -> set[int]:
    """Line numbers (from 1) of frontmatter lines whose key is a structure field."""
    if not fields or not lines or lines[0].strip() != "---":
        return set()
    out = set()
    for n, line in enumerate(lines[1:], 2):
        if line.strip() == "---":
            return out
        m = FRONTMATTER_KEY.match(line)
        if m and m.group(1) in fields:
            out.add(n)
    return set()                          # never closed: not frontmatter, so nothing is cleared


UNSUPPORTED = set("![]\\")


def parse_patterns(text: str, where: str = EXCLUDE_FILE) -> list[str]:
    """Patterns from the text of an exclusion list.

    One pattern per line. A line starting with `#` is a comment. `*` matches within one
    folder level, `?` one character, `**` any number of folder levels. A pattern without
    a slash, other than a trailing one, matches a name at any depth, so `README.md`
    excludes every README. Use a leading `/` (`/README.md`) to mean only the top-level
    file. A trailing `/` matches a folder and everything in it. Negation (`!`), character
    classes, backslashes and `#` after the start of a line aren't supported. They are
    errors rather than guesses, because a misread pattern can hide material."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if UNSUPPORTED & set(line) or "#" in line:
            raise BuildError(f"{where}:{n}: unsupported pattern syntax (no !, [ ], \\ or #)")
        out.append(line)
    return out


def not_material(store: Path) -> list[str]:
    """The patterns in a store's EXCLUDE_FILE, as it is on disk."""
    f = store / EXCLUDE_FILE
    if not f.is_file():
        return []
    return parse_patterns(f.read_text(encoding="utf-8-sig"))


def _pattern_re(pat: str) -> re.Pattern:
    folder = pat.endswith("/")
    body = pat.rstrip("/")
    anchored = "/" in body                 # a leading or middle slash anchors, as in .gitignore
    p = body.lstrip("/")
    rx = ""
    i = 0
    while i < len(p):
        if p.startswith("**/", i):
            rx += "(?:.*/)?"               # zero or more whole folders
            i += 3
        elif p.startswith("**", i):
            rx += ".*"                     # a trailing ** : everything below
            i += 2
        elif p[i] == "*":
            rx += "[^/]*"
            i += 1
        elif p[i] == "?":
            rx += "[^/]"
            i += 1
        else:
            rx += re.escape(p[i])
            i += 1
    head = "" if anchored else r"(?:.*/)?"
    tail = r"/.*" if folder else r"(?:/.*)?"
    return re.compile(rf"^{head}{rx}{tail}$")


def excluded(patterns: list[str], rel: str) -> bool:
    return any(_pattern_re(p).match(rel) for p in patterns)

SCHEMA = """
-- Every table has a `tier` column, and every row carries the tier its content belongs to.
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL, tier TEXT NOT NULL);
CREATE TABLE source_value (
  tier TEXT NOT NULL, rel TEXT NOT NULL, line INTEGER NOT NULL,
  kind TEXT NOT NULL,            -- key | scalar | comment | line | format | fence | file name
  text TEXT NOT NULL, norm TEXT NOT NULL,
  field TEXT);                   -- the field a YAML scalar is written under, if any
CREATE TABLE model_value (
  id INTEGER PRIMARY KEY, rel TEXT NOT NULL, path TEXT NOT NULL,
  kind TEXT NOT NULL,            -- id | key | scalar | comment | line | paragraph | file name
  text TEXT NOT NULL, norm TEXT NOT NULL, tier TEXT NOT NULL,
  line INTEGER);                 -- where the adding tier's file writes it, if known
CREATE TABLE model_passage (norm TEXT NOT NULL, value_id INTEGER NOT NULL, tier TEXT NOT NULL);
CREATE TABLE skipped_file (tier TEXT NOT NULL, rel TEXT NOT NULL);
-- A picture whose file carries no description: nothing in it can be screened.
CREATE TABLE undescribed_picture (tier TEXT NOT NULL, rel TEXT NOT NULL);
"""
# Made once the tables are full: an index built over finished rows costs a fraction of one
# kept up to date row by row.
INDEXES = """
CREATE INDEX source_norm ON source_value (norm);
CREATE INDEX model_norm ON model_value (norm, tier);
CREATE INDEX passage_norm ON model_passage (norm, tier);
"""


class BuildError(ValueError):
    pass


def normalise(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", denylist.decoded(text)).casefold().split())


WORD = re.compile(r"\w+")


def passages(text: str) -> Iterator[str]:
    """Every run of PASSAGE_WORDS words. A run never crosses a table's cell border (`|`):
    words joined across neighbouring cells aren't what anyone wrote (project custodian's
    ruling, 2026-11-10)."""
    for cell in normalise(text).split("|"):
        w = WORD.findall(cell)
        for i in range(len(w) - PASSAGE_WORDS + 1):
            yield " ".join(w[i:i + PASSAGE_WORDS])


def store_files(tier: str, store: Path, skip_kit: bool = False) -> Iterator[Path]:
    """Every file in a store, outside .git. A symbolic link anywhere is an error: it could
    pull in material from outside the store, or hide material the walk wouldn't reach.
    `skip_kit` leaves out what the scanning tier's own database doesn't read (`kit_unread`):
    its scan key and its reports. A lower store's files are all read, so it can't hide
    material in its kit folder.

    In a store that is a git checkout of its own, the store's files are the ones git
    tracks plus new ones it doesn't ignore: ignored files (editor folders, caches, build
    output) aren't part of the store. Elsewhere every file is read."""
    listed = _git_listed(store)
    if listed is not None:
        for rel in listed:
            p = store / rel
            parts = Path(rel).parts
            if skip_kit and kit_unread(rel):
                continue
            for i in range(1, len(parts) + 1):
                if (store.joinpath(*parts[:i])).is_symlink():
                    raise BuildError(f"{tier}: {Path(*parts[:i]).as_posix()}: "
                                     f"symbolic links aren't allowed in a store")
            if p.is_file():
                yield p
        return
    for root, dirs, files in os.walk(store, followlinks=False):
        rp = Path(root)
        if rp == store:
            dirs[:] = [d for d in dirs if d != ".git"]
        for name in dirs + files:
            if (rp / name).is_symlink():
                raise BuildError(f"{tier}: {(rp / name).relative_to(store).as_posix()}: "
                                 f"symbolic links aren't allowed in a store")
        dirs.sort()
        for name in sorted(files):
            if not (skip_kit and kit_unread((rp / name).relative_to(store).as_posix())):
                yield rp / name


def _git_listed(store: Path) -> list[str] | None:
    """Tracked and untracked-but-not-ignored paths, if `store` is the top of its own
    git checkout; None otherwise."""
    top = subprocess.run(["git", "-C", str(store), "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True)
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != store.resolve():
        return None
    r = subprocess.run(["git", "-C", str(store), "ls-files", "-z", "--cached", "--others",
                        "--exclude-standard"], capture_output=True)
    if r.returncode != 0:
        raise BuildError("git ls-files failed in a store")
    return sorted({x.decode("utf-8", "surrogateescape")
                   for x in r.stdout.split(chr(0).encode()) if x})


def store_digest(tier: str, store: Path, skip_kit: bool = False) -> str:
    """A digest of every file the database reads from a store, by path and content."""
    h = hashlib.sha256()
    for p in store_files(tier, store, skip_kit):
        if p.relative_to(store).as_posix() in DECISION_FILES:
            continue
        h.update(p.relative_to(store).as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def _walk(node: Any, path: tuple) -> Iterator[tuple[tuple, Any]]:
    yield path, node
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, path + (k,))
    elif isinstance(node, list):
        for i, item in enumerate(node):
            step = ("id", item[layers.ID]) if isinstance(item, dict) and layers.ID in item else ("#", i)
            yield from _walk(item, path + (step,))


@dataclass
class BuildReport:
    audience: str
    tiers: list[str] = field(default_factory=list)
    files: int = 0
    skipped_media: int = 0
    undescribed_pictures: int = 0
    source_values: int = 0
    model_values: int = 0


def _inside_a_store(reg: Register, out: Path) -> str | None:
    o = out.resolve()
    for t in reg.tiers.values():
        if t.store_path is not None and (o == t.store_path or t.store_path in o.parents):
            return t.id
    for d in o.parents:
        if (d / ".git").exists():
            return f"a git working tree at {d.name}"
    return None


def build(reg: Register, audience: str, out: Path, source_tiers: set[str] | None = None,
          model_tiers: set[str] | None = None, cache=None) -> BuildReport:
    """Build `audience`'s database into the SQLite file `out`, replacing any earlier one.
    A screen limits it to the tiers it needs (`_fill`)."""
    inside = _inside_a_store(reg, out)
    if inside:
        raise BuildError(f"the database can't be written inside a store or a git working "
                         f"tree (it lies in {inside})")
    order = layers.order(reg, audience)
    absent = [t for t in order if reg.tiers[t].store_path is None
              or not reg.tiers[t].store_path.is_dir()]
    if absent:
        raise BuildError(f"stores not on this machine: {', '.join(absent)}")
    rep = BuildReport(audience=audience, tiers=order)

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".building")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    ok = False
    try:
        # The file being built is thrown away unless the build ends well, so nothing is
        # spent on being able to recover it half-written.
        con.execute("PRAGMA journal_mode = OFF")
        con.execute("PRAGMA synchronous = OFF")
        con.executescript(SCHEMA)
        # The database as a whole is the audience's. Its description (format, audience,
        # the tiers read) is register information, so it carries the lowest tier read.
        base = order[0]
        con.executemany("INSERT INTO meta VALUES (?, ?, ?)",
                        [("format", FORMAT, base), ("audience", audience, base),
                         ("tiers", " ".join(order), base), ("classification", audience, base)]
                        + [(f"digest:{t}", store_digest(t, reg.tiers[t].store_path, t == audience), t)
                           for t in order])
        _fill(con, reg, order, audience, rep, source_tiers, model_tiers, cache)
        con.executescript(INDEXES)
        verify(con, order)
        con.commit()
        con.close()
        os.replace(tmp, out)
        ok = True
    finally:
        con.close()
        if not ok and tmp.exists():
            tmp.unlink()
    return rep


def _fill(con: sqlite3.Connection, reg: Register, order: list[str], audience: str,
          rep: BuildReport, source_tiers: set[str] | None = None,
          model_tiers: set[str] | None = None, cache=None) -> None:
    """Fill the tables. `source_tiers` and `model_tiers` limit which tiers' source rows and
    model rows are written (all when None). A tier's material depends on its own store
    only, since a higher tier never restates, so `cache` (material_cache.MaterialCache)
    can hold it between builds."""
    source_tiers = set(order) if source_tiers is None else source_tiers
    model_tiers = set(order) if model_tiers is None else model_tiers
    cached = {t: cache.get(t) for t in model_tiers} if cache is not None else {}
    cached = {t: rows for t, rows in cached.items() if rows is not None}
    rows_of: dict[str, list[tuple]] = {t: [] for t in model_tiers if t not in cached}
    texts: dict[str, dict[str, str]] = {}   # rel -> {tier: text}
    named: list[tuple[str, str]] = []       # (tier, rel) of every file, media included
    for t in order:
        store = reg.tiers[t].store_path
        for p in store_files(t, store, t == audience):
            rel = p.relative_to(store).as_posix()
            rep.files += 1
            named.append((t, rel))
            try:
                text = p.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                if p.suffix.lower() in MEDIA_SUFFIXES:
                    rep.skipped_media += 1
                    con.execute("INSERT INTO skipped_file VALUES (?, ?)", (t, rel))
                    if p.suffix.lower() in IMAGE_SUFFIXES:
                        # A picture is read by the description its own file carries: that
                        # is the picture's one line. One with none can't be screened.
                        said = image_text.description(p.read_bytes())
                        if said:
                            texts.setdefault(rel, {})[t] = said
                        else:
                            rep.undescribed_pictures += 1
                            con.execute("INSERT INTO undescribed_picture VALUES (?, ?)", (t, rel))
                    continue
                raise BuildError(f"{t}: {rel}: can't be read as UTF-8 text") from None
            texts.setdefault(rel, {})[t] = text

    # Rows are written many at a time, in the order they were found.
    sourced: list[tuple] = []

    def write_sources():
        con.executemany("INSERT INTO source_value VALUES (?, ?, ?, ?, ?, ?, ?)", sourced)
        sourced.clear()

    def source(t, rel, line, kind, s, own=None):
        if t not in source_tiers:
            return
        sourced.append((t, rel, line, kind, s, normalise(s), own))
        if len(sourced) >= ROWS_AT_ONCE:
            write_sources()
        rep.source_values += 1

    # Format words: the kit's declared field names and enum values (format_words.py). The
    # kit may not declassify on its own, so the build stops while any tier treats one as
    # material.
    fw = format_words.load()
    clash = format_words.conflicts(reg, fw)
    if clash:
        raise BuildError("a lect-kit format word is material in a tier: " + "; ".join(clash))
    clash = shared_lists.conflicts(reg)
    if clash:
        raise BuildError("a shared list entry is material in a tier: " + "; ".join(clash))
    vocab = fw.all_words()
    exclusions = {t: not_material(reg.tiers[t].store_path) for t in order}
    structure = {t: structure_fields(reg.tiers[t].store_path) for t in order}
    displays = {t: syllable_displays(reg.tiers[t].store_path) for t in order}
    headings = {t: structure_headings(reg.tiers[t].store_path) for t in order}
    body_fields = {t: structure_body_fields(reg.tiers[t].store_path) for t in order}
    # How each tier's corpus documents are written, by the corpus map it reads.
    written = {t: corpus_format.load(reg, t, texts) for t in order}
    for t in order:
        if written[t]:
            # The sentences a tier's own scripts write into its analysis cells.
            written[t].cells = generated_cells(reg.tiers[t].store_path)
    # A tier's term registers are rules, applied as rules by the scan, not text to match.
    term_files = {t: {p.relative_to(reg.tiers[t].store_path.resolve()).as_posix()
                      for p in reg.tiers[t].terms
                      if reg.tiers[t].store_path.resolve() in p.parents} for t in order}

    def model(rel, path, kind, s, tier, line=None, said=None):
        """One value of a tier's material. `said` is what the value says where that is
        less than what it writes: its passages are cut from that."""
        if tier not in rows_of:
            return                        # not wanted, or already held in the cache
        if rel in DECISION_FILES or rel in (EXCLUDE_FILE, STRUCTURE_FILE) \
                or rel in TIER_KEYED_FILES or rel.startswith(REPORTS_DIR + "/"):
            return                        # scanned as source, never as model: no knowledge
        if excluded(exclusions[tier], rel):
            return                        # the tier says this file isn't its material
        if not re.search(r"[^\W_]", s):
            return                        # no letter or digit (a fence, a rule): no knowledge
        if kind == "id" and s in vocab and reg.tiers[tier].terms:   # a restricted tier
            raise BuildError(f"{tier}: {rel}: writes the lect-kit format word '{s}' as an "
                             f"identifier, so the kit can't treat it as format")
        # A row holds what its passages are cut from, never the passages: they are five
        # times the text, and cutting them again is quick.
        rows_of[tier].append((rel, path, kind, s, normalise(s), line,
                              None if said is None or said == s else said))

    # Every file's name is a line of that file, at line 0. A media file is presumed to hold
    # what its name says, so its names (each folder's and its own) are its tier's material
    # too; its bytes are never read. A top folder the kit's layout declares is the kit's.
    layout = {d["path"] for d in formats.load_layout()}
    held_names: set[tuple[str, str]] = set()
    for t, rel in named:
        source(t, rel, NAME_LINE, NAME_KIND, name_text(rel))
        if Path(rel).suffix.lower() not in MEDIA_SUFFIXES:
            continue
        parts = name_parts(rel)
        for i, part in enumerate(parts):
            if i == 0 and len(parts) > 1 and part in layout:
                continue
            if (t, normalise(part)) not in held_names:
                held_names.add((t, normalise(part)))
                model(rel, "#name", NAME_KIND, part, t, NAME_LINE)

    for rel in sorted(texts):
        by_tier = texts[rel]
        is_yaml = Path(rel).suffix.lower() in YAML_SUFFIXES
        # A copy is read when its source or material is wanted, or when its layers have to
        # be checked to compose with another tier's copy.
        # A tier's kit folder holds its own decisions, never a layer of a shared file.
        kit_file = rel.startswith(KIT_DIR + "/")
        layered = is_yaml and len(by_tier) > 1 and not kit_file
        by_tier = {t: x for t, x in by_tier.items()
                   if t in source_tiers or t in rows_of or layered}
        docs, line_of = {}, {}
        # Everything a tier's own copy of a file writes is that tier's material, whatever a
        # lower copy holds: a higher tier never restates (project custodian's ruling,
        # 2026-11-10). Crediting a restated value to the lower tier let a commit make a
        # higher tier's value its own by writing it into the same file. Repeats within one
        # tier's copy are recorded once.
        for t in [x for x in order if x in by_tier]:
            held: set[tuple[str, str]] = set()

            def added(kind, text, held=held):
                k = (kind, normalise(text))
                if k in held:
                    return False
                held.add(k)
                return True

            text = by_tier[t]
            lines = text.splitlines()
            # A markdown file's frontmatter and data blocks are read by their shape, in
            # every tier's copy alike: the fence lines are structure, and the content is
            # keys and values, as in a YAML file.
            markdown = Path(rel).suffix.lower() in MARKDOWN_SUFFIXES
            if markdown and displays[t]:
                # A line the store declares as a syllable display spells whole words.
                lines = [whole_words(x, displays[t]) for x in lines]
            shapes = markdown_shapes(lines) if markdown else []
            fences = {n for s in shapes for n in (s.first, s.last)}
            inside = {n for s in shapes for n in range(s.first, s.last + 1)}
            for n, line in enumerate(lines, 1):
                if n in fences:
                    source(t, rel, n, "fence", line)
                elif line.strip() and n not in inside:
                    source(t, rel, n, "line", line)
            if not is_yaml:
                skip = frontmatter_structure_lines(lines, structure[t])
                if markdown and headings[t]:
                    # A heading line the store declares is its documents' format.
                    skip = skip | {n for n, line in enumerate(lines, 1) if line.strip() in headings[t]}
                if markdown and body_fields[t]:
                    # A body line that is only fields the store declares, with short values.
                    skip = skip | {n for n, line in enumerate(lines, 1) if n not in inside
                                   and body_structure_line(line, body_fields[t])}
                wanted = t in rows_of     # else only its source rows are written
                said = lines
                if wanted and markdown and written[t] and rel.startswith(CORPUS_DIR + "/"):
                    # A corpus document's material is what its lines say once the format
                    # the corpus map declares is taken out (lectkit/corpus_format.py).
                    said = written[t].content(rel, lines)
                for n, (line, content) in enumerate(zip(lines, said) if wanted else (), 1):
                    if not content.strip() or n in skip | inside:
                        continue
                    # A table row is its cells, so it is held as what they say. Any other
                    # line is held as written, so a copy of it is still found whole, and
                    # its passages are cut from what it says.
                    held_as = content if line.lstrip().startswith("|") else line
                    if added("line", held_as):
                        model(rel, f"#line{n}", "line", held_as, t, n, content)
                for s in shapes:
                    _fill_shape(rel, t, s, source, model, added, fw, term_files, structure, skip,
                                joins=s.first == 1 and rel.startswith(CORPUS_DIR + "/"),
                                wanted=wanted)
                # A line with format in it is a unit or a row of its own, not wrapped prose.
                kept = ["" if n in skip | inside or line != content else line
                        for n, (line, content) in enumerate(zip(lines, said), 1)] if wanted else []
                for start, para in _paragraphs(kept):
                    if added("paragraph", para):
                        model(rel, f"#para{start}", "paragraph", para, t, start)
                continue
            try:
                items = yamlio.source_items(text)
                for n, c in yamlio.comments(text):
                    source(t, rel, n, "comment", c)
                    if added("comment", c):
                        model(rel, f"#line{n}", "comment", c, t, n)
                docs[t] = yamlio.load(text)
            except yamlio.YamlError as e:
                what = "holds more than one YAML document" if "more than one" in str(e) else \
                    "is not valid YAML"
                raise BuildError(f"{t}: {rel}: {what}") from None
            line_of[t] = {}
            tier_keys = frozenset(reg.tiers) if rel in TIER_KEYED_FILES else frozenset()
            for n, kind, s, path in items:
                # A format word is the kit's wherever a store writes it in its place: a
                # declared field name as a key, a declared value under its field
                # (format_words.py). It is read as `format`, which the scan never matches.
                own = _own_field(path)
                named = _named_fields(docs.values())
                fmt = (fw.is_key(s) or s in named or (len(path) == 1 and s in tier_keys)) \
                    if kind == "key" else (
                    fw.is_value(own, s) or (own == "spelling_field" and s in named))
                source(t, rel, n, "format" if fmt else kind, s, own if kind == "scalar" else None)
                line_of[t].setdefault((kind, layers.where(path)), n)
        if not is_yaml or rel in DECISION_FILES:
            continue
        try:
            if not kit_file:
                layers.compose(docs, audience, reg)    # the layers must still compose
        except layers.LayerError:
            raise BuildError(f"{rel}: doesn't compose across tiers "
                             f"(run compose_layers for the detail)") from None

        def at(tier, kind, p):
            return line_of.get(tier, {}).get((kind, layers.where(p)))

        for t, own_doc in docs.items():
            if t not in rows_of:
                continue                  # its material isn't wanted, or is already kept
            _model_doc(rel, t, own_doc, model, at, fw, term_files, structure,
                       _named_fields(docs.values()),
                       frozenset(reg.tiers) if rel in TIER_KEYED_FILES else frozenset())

    write_sources()
    values: list[tuple] = []
    cut: list[tuple] = []

    def write_model():
        con.executemany("INSERT INTO model_value (id, rel, path, kind, text, norm, tier, line) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", values)
        con.executemany("INSERT INTO model_passage VALUES (?, ?, ?)", cut)
        values.clear()
        cut.clear()

    for t in sorted(model_tiers):
        # Kept rows are read from the cache a row at a time, and a tier's own rows are let
        # go once written, so one tier's material is never held twice.
        rows = cached.pop(t) if t in cached else rows_of.pop(t)
        if isinstance(rows, list) and cache is not None:
            cache.put(t, rows)
        for rel, path, kind, s, norm, line, said in rows:
            rep.model_values += 1
            values.append((rep.model_values, rel, path, kind, s, norm, t, line))
            cut.extend((x, rep.model_values, t) for x in passages(s if said is None else said))
            if len(values) + len(cut) >= ROWS_AT_ONCE:
                write_model()
        write_model()
        del rows


def _named_fields(docs) -> frozenset[str]:
    """Field names a file declares for itself: a register's `source.spelling_field` names the
    field its rows write the source's spelling under (lectkit/model_readers.py). Within that
    file the named field is a field name like one the kit's schema declares, and the name
    written under `spelling_field` is format too."""
    out = set()
    for d in docs:
        src = d.get("source") if isinstance(d, dict) else None
        v = src.get("spelling_field") if isinstance(src, dict) else None
        if isinstance(v, str) and v.strip():
            out.add(v.strip())
    return frozenset(out)


def _model_doc(rel, t, doc, model, at, fw, term_files, structure, named=frozenset(),
               tier_keys=frozenset()) -> None:
    """Every key, id and value tier `t`'s own copy of `rel` writes, as `t`'s material.
    Identifiers it uses to attach to a lower record are its material too. A top-level key in
    `tier_keys` (a grant file's tier) is the file's format."""
    register = rel in term_files[t]
    # In a term register an entry is named by its id. A value that is another entry's id
    # points at that entry, so it is the register's own structure too.
    names = {str(n[layers.ID]) for _, n in _walk(doc, ()) if isinstance(n, dict) and layers.ID in n} \
        if register else set()
    for path, node in _walk(doc, ()):
        if isinstance(node, dict):
            # Every key: in a free-form mapping a key can be content.
            for k in node:
                if register:
                    continue          # a term register's keys are its format, not material
                if fw.is_key(k) or k in named or (not path and k in tier_keys):
                    continue          # a field name the kit's schema declares, or the file names: format
                model(rel, layers.where(path + (k,)), "key", str(k), t,
                      at(t, "key", path + (k,)))
            if layers.ID in node and path and isinstance(path[-1], tuple) and path[-1][0] == "id" \
                    and not register:
                model(rel, layers.where(path), "id", str(node[layers.ID]), t,
                      at(t, "scalar", path + (layers.ID,)))
        elif node is not None and not isinstance(node, (list, bool)):
            # The scalar's own field: its key, or the key of the list it sits in.
            own = _own_field(path)
            if register and (own in RULE_KEYS or str(node) in names):
                continue              # a term, a pattern or an entry's name: the scan applies
                                      # it as a rule under the entry's own options
            if fw.is_value(own, node) or (own == "spelling_field" and node in named):
                continue              # a value the field's declared enumeration fixes
            if own in structure[t] and len(str(node).split()) <= STRUCTURE_MAX_WORDS:
                continue              # a short value of a structure field: structure
            model(rel, layers.where(path), "scalar", str(node), t, at(t, "scalar", path))


@dataclass(frozen=True)
class Shape:
    """Frontmatter or one data block of a markdown file, as lectkit/guides.py defines them."""
    first: int                # the file line of its opening fence, from 1
    last: int                 # the file line of its closing fence
    items: list               # (line in the content, kind, text, path), from yamlio.source_items
    comments: list            # (line in the content, text)
    data: Any                 # a mapping, or for a block a mapping or a list


def markdown_shapes(lines: list[str]) -> list[Shape]:
    """The frontmatter and the data blocks of a markdown file's lines, in file order.

    The shapes are the kit's own (lectkit/guides.py): frontmatter is a `---` line at the top
    closed by another, holding a YAML mapping; a data block is a fenced block whose opening
    fence names a kind, closed by a bare fence, holding a YAML mapping or list. Anything
    else is left out and stays prose: a fence with no kind (code), a block or frontmatter
    that is never closed, isn't valid YAML, or holds neither a mapping nor a list."""
    out: list[Shape] = []
    body = 0
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                out += _shape(lines, 0, i, (dict,))
                body = i + 1
                break
    kind, in_code, start = None, False, 0
    for i in range(body, len(lines)):
        m = guides.FENCE.match(lines[i])
        if kind is None and not in_code:
            if m:
                kind, in_code, start = m.group(1), m.group(1) is None, i
            continue
        if not (m and m.group(1) is None):
            continue
        if kind is not None:
            out += _shape(lines, start, i, (dict, list))
        kind, in_code = None, False
    return out


def _shape(lines: list[str], first: int, last: int, holds: tuple) -> list[Shape]:
    text = "\n".join(lines[first + 1:last])
    try:
        items, comments, data = yamlio.source_items(text), yamlio.comments(text), yamlio.load(text)
    except yamlio.YamlError:
        return []
    return [Shape(first + 1, last + 1, items, comments, data)] if isinstance(data, holds) else []


def _fill_shape(rel, t, shape, source, model, added, fw, term_files, structure, skip,
                joins: bool = False, wanted: bool = True) -> None:
    """One frontmatter or data block of tier `t`'s markdown file `rel`: source rows for its
    keys, values and comments at their file lines, and its values and comments as `t`'s
    material. A key there is structure, read as source only: the fields of a block are its
    format, as its fence is. `skip` holds the frontmatter lines of the tier's structure
    fields, which aren't material whatever their length. `joins` says the shape is the
    frontmatter of a corpus document: where it places a layer's units (`layer: follows`
    and `precedes`, lectkit/corpus_fills.py), the anchors are the kit's join fields and no
    material. Without `wanted` only the source rows are written."""
    off = shape.first
    for n, c in shape.comments:
        source(t, rel, n + off, "comment", c)
        if wanted and added("comment", c):
            model(rel, f"#line{n + off}", "comment", c, t, n + off)
    line_of: dict[tuple[str, str], int] = {}
    for n, kind, s, path in shape.items:
        own = _own_field(path)
        fmt = fw.is_key(s) if kind == "key" else fw.is_value(own, s)
        source(t, rel, n + off, "format" if fmt else kind, s, own if kind == "scalar" else None)
        if wanted:
            line_of.setdefault((kind, layers.where(path)), n + off)
    if not wanted:
        return

    def value(rel, path, kind, s, tier, line=None):
        if kind == "scalar" and line not in skip and added(kind, s):
            model(rel, f"#block{off}:{path}", kind, s, tier, line)

    data = shape.data
    if joins and isinstance(data, dict) and isinstance(data.get(corpus_fills.KEY), dict):
        data = {**data, corpus_fills.KEY: {k: v for k, v in data[corpus_fills.KEY].items()
                                           if k not in corpus_fills.JOINS}}
    _model_doc(rel, t, data, value, lambda tier, kind, p: line_of.get((kind, layers.where(p))),
               fw, term_files, structure)


def _own_field(path: tuple):
    """The field a scalar at `path` is written under: its key, or the key of the list it
    sits in."""
    if path and isinstance(path[-1], str):
        return path[-1]
    return path[-2] if len(path) > 1 and isinstance(path[-2], str) else None


def _paragraphs(lines: list[str]) -> Iterator[tuple[int, str]]:
    """Blocks of two or more non-blank lines, joined, with the first line's number, so a
    passage that wraps across lines still matches."""
    block, start = [], 0
    for n, line in enumerate(lines + [""], 1):
        if line.strip():
            if not block:
                start = n
            block.append(line.strip())
        else:
            if len(block) > 1:
                yield start, " ".join(block)
            block = []


def verify(con: sqlite3.Connection, order: list[str]) -> None:
    """Every table has a `tier` column, and every row's tier is one the audience reads.
    A passage carries the tier of the value it was cut from."""
    allowed = set(order)
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for t in tables:
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
        if "tier" not in cols:
            raise BuildError(f"table {t} has no tier column")
        bad = {r[0] for r in con.execute(f"SELECT DISTINCT tier FROM {t}")} - allowed
        if bad:
            raise BuildError(f"table {t} holds rows of a tier the audience doesn't read")
    if con.execute("SELECT count(*) FROM model_passage p JOIN model_value v ON v.id = p.value_id "
                   "WHERE p.tier != v.tier").fetchone()[0]:
        raise BuildError("a passage's tier differs from its value's")


class AudienceDB:
    """Read-only access to a built audience database."""

    def __init__(self, path: Path):
        if not Path(path).is_file():
            raise BuildError(f"no database at {path}")
        self.con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
        meta = {k: v for k, v, _ in self.con.execute("SELECT key, value, tier FROM meta")}
        if meta.get("format") != FORMAT:
            raise BuildError("not an audience database of this format")
        self.audience: str = meta["audience"]
        self.tiers: list[str] = meta["tiers"].split()
        self.classification: str = meta["classification"]
        self.digests: dict[str, str] = {k.split(":", 1)[1]: v for k, v in meta.items()
                                        if k.startswith("digest:")}
        verify(self.con, self.tiers)

    def close(self) -> None:
        self.con.close()

    def __enter__(self) -> "AudienceDB":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def model_tiers(self, text: str) -> set[str]:
        """The tiers whose model material includes this exact (normalised) text."""
        return {r[0] for r in self.con.execute(
            "SELECT DISTINCT tier FROM model_value WHERE norm = ?", (normalise(text),))}
