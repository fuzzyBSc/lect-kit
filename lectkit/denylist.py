"""Deny lists: terms and patterns a community supplies at run time, never stored here.

Shared by scripts/check_content.py (lect-kit's own content screen) and the hooks' check of
a tier's excluded files. See knowledge/content_procedure.md, "Checker behaviour".
"""
from __future__ import annotations

import html
import json
import re
import unicodedata
from pathlib import Path

import yaml

TERM_KEYS = {"term", "terms", "form", "forms", "word", "words", "headword", "lemma"}
REGEX_KEYS = {"pattern", "patterns", "regex"}
# Alternatives matched as whole words, each read as a regex fragment (escaped if invalid).
VARIANT_KEYS = {"variant", "variants"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".pyc"}
# What a deny-list folder is read as.
FOLDER_SUFFIXES = {".yaml", ".yml", ".json"}
# Per-entry options, read from the same mapping as the entry's values (the term registers
# these lists come from): `case_sensitive` true drops the case-insensitive flag for that
# entry's terms, variants and patterns; `suffix_guard` is a regex appended after each of
# that entry's variants, to rule out a look-alike. A pattern is used as written.
CASE_KEY, GUARD_KEY = "case_sensitive", "suffix_guard"
TRUE_TEXT = {"true", "yes", "on", "1"}
# An entry's own name is a term of the entry: its `id` and its `register_name`, matched as
# whole words under the entry's options, as its variants are. A name with no letter in it
# (a number that only counts the entries) names nothing. In an entry restricted in one case
# only, a name that is another case of one of the entry's own terms or variants is that
# term and no second rule: an id is conventionally lowercase, and the case the tier
# restricts is the one its term is written in.
NAME_KEYS = {"id", "register_name"}
# `enforced` false: the tier lists the entry and blocks nothing by it. None of its terms is
# a rule. Every one of them is an allowed use instead (below).
ENFORCED_KEY = "enforced"
FALSE_TEXT = {"false", "no", "off", "0"}
# Word edges that also hold where a term starts or ends with punctuation.
EDGE_L, EDGE_R = r"(?<!\w)", r"(?!\w)"


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


_CODE = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")


def decoded(s: str) -> str:
    """Text with each HTML character code (`&name;`, `&#n;`) read as the character it
    stands for: a code is a way of writing a character, and no word of its own. Only a
    code closed by its semicolon is read, and a name HTML doesn't have stays as written."""
    return _CODE.sub(lambda m: html.unescape(m.group()), s) if "&" in s else s


def plain(s: str) -> str:
    """A line as the rules read it: its character codes decoded, in NFC."""
    return nfc(decoded(s))


def _structured(path: Path, text: str):
    """The parsed deny file, or None when it is a plain list of terms.

    YAML is read with every scalar as a string, so values such as `no`, `on` or `1234`
    stay the text that was written instead of becoming booleans or numbers."""
    try:
        return json.loads(text)
    except ValueError:
        pass
    if path.suffix.lower() in {".yaml", ".yml"}:
        try:
            return yaml.load(text, Loader=yaml.BaseLoader)
        except yaml.YAMLError:
            raise SystemExit(f"[ERROR] cannot parse deny file {path.name}")
    return None


def _compile(src: str, case_sensitive: bool = False) -> re.Pattern:
    return re.compile(nfc(src), 0 if case_sensitive else re.I)


def _options(d: dict, inherited: tuple[bool, str, bool]) -> tuple[bool, str, bool]:
    """The case, guard and enforcement options a mapping sets, falling back to its parent's."""
    case, guard, enforced = inherited
    lowered = {str(k).lower(): v for k, v in d.items()}
    if CASE_KEY in lowered:
        v = lowered[CASE_KEY]
        case = v is True or str(v).strip().lower() in TRUE_TEXT
    if GUARD_KEY in lowered and lowered[GUARD_KEY] is not None:
        guard = str(lowered[GUARD_KEY])
    if ENFORCED_KEY in lowered:
        v = lowered[ENFORCED_KEY]
        enforced = not (v is False or str(v).strip().lower() in FALSE_TEXT)
    return case, guard, enforced


def load_rules(path: Path) -> tuple[set[str], list[re.Pattern], list[re.Pattern]]:
    """(terms, regexes, allowed) from a deny file.

    In JSON or YAML, only values under term, variant, pattern and name keys count, so
    labels, notes and flags are not mistaken for terms. An entry's `case_sensitive` and
    `suffix_guard` options apply to its own values (see CASE_KEY); the returned terms are
    the case-insensitive ones.

    `allowed` are the uses an entry's own exception lets through, each matched whatever
    its case: every term of an entry that isn't enforced, and every term of a
    case-sensitive entry, which a rule only catches in the case it is written in. A line
    one of them matches and no rule does is an allowed use: nothing blocks it, and whoever
    screens for the tier can still be shown it."""
    text = path.read_text(encoding="utf-8-sig")
    terms: set[str] = set()
    regexes: list[re.Pattern] = []
    allowed: list[re.Pattern] = []
    data = _structured(path, text)
    if data is not None:
        def walk(x, key=None, opts=(False, "", True), own=frozenset()):
            if isinstance(x, dict):
                opts = _options(x, opts)
                # What the mapping itself writes as its terms and variants.
                own = frozenset(nfc(str(t).strip()) for k, v in x.items()
                                if str(k).lower() in TERM_KEYS | VARIANT_KEYS
                                for t in (v if isinstance(v, list) else [v])
                                if t is not None and not isinstance(t, (dict, list)))
                for k, v in x.items():
                    walk(v, str(k).lower(), opts, own)
            elif isinstance(x, list):
                for v in x:
                    walk(v, key, opts, own)
            elif x is not None:
                x = str(x)
                case, guard, enforced = opts
                whole = EDGE_L + re.escape(nfc(x.strip())) + EDGE_R
                long_enough = len(re.sub(r"\W", "", x)) >= 3
                if key in REGEX_KEYS:
                    try:
                        re.compile(x)
                        src = x
                    except re.error:
                        src = re.escape(x)
                elif key in VARIANT_KEYS | NAME_KEYS:
                    try:
                        re.compile(guard)
                    except re.error:
                        raise SystemExit(f"[ERROR] deny file {path.name} has a suffix_guard "
                                         "that isn't a valid regular expression") from None
                    if key in NAME_KEYS:
                        if not long_enough or not re.search(r"[^\W\d_]", x):
                            return
                        name = nfc(x.strip())
                        if case and name not in own and name.lower() in {t.lower() for t in own}:
                            return          # the entry's own term in another case
                        src = whole + guard
                    else:
                        try:
                            src = rf"{EDGE_L}(?:{x}){EDGE_R}{guard}"
                            re.compile(src)
                        except re.error:
                            src = EDGE_L + re.escape(x) + EDGE_R + guard
                elif key in TERM_KEYS or key is None:
                    if not long_enough:
                        return
                    if enforced and not case:
                        terms.add(x)
                        return
                    src = whole
                else:
                    return
                if enforced:
                    regexes.append(_compile(src, case))
                if case or not enforced:
                    allowed.append(_compile(src))
        walk(data)
    else:
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                terms.add(line)
    terms = {nfc(t.strip()).lower() for t in terms if len(re.sub(r"\W", "", t)) >= 3}
    return terms, regexes, allowed


def load_deny(path: Path) -> tuple[set[str], list[re.Pattern]]:
    """The terms and regexes of a deny file that are rules (`load_rules`)."""
    return load_rules(path)[:2]


def term_regex(term: str) -> re.Pattern:
    """A literal term matched as a whole word, whatever punctuation it holds."""
    return _compile(EDGE_L + re.escape(term) + EDGE_R)




def deny_files(paths) -> list[Path]:
    """The deny files named, with a folder read as the structured lists under it.

    Only .yaml, .yml and .json files count in a folder, outside hidden folders, so notes
    kept beside the lists can't become terms; a plain text list is named on its own.
    A path that doesn't exist, or a folder with no lists, stops the run. Errors name the
    file only, never its full path."""
    files: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            found = sorted(x for x in p.rglob("*")
                           if x.is_file() and x.suffix.lower() in FOLDER_SUFFIXES
                           and not any(part.startswith(".") for part in x.relative_to(p).parts))
            if not found:
                raise SystemExit(f"[ERROR] deny-list folder {p.name} holds no .yaml, .yml or .json list")
            files += found
        elif p.is_file():
            files.append(p)
        else:
            raise SystemExit(f"[ERROR] deny-list {p.name} does not exist")
    return files


def _loaded(paths) -> list[tuple[set[str], list[re.Pattern], list[re.Pattern]]]:
    out = []
    for p in deny_files(paths):
        try:
            out.append(load_rules(p))
        except UnicodeDecodeError:
            raise SystemExit(f"[ERROR] deny-list {p.name} is not UTF-8 text") from None
    return out


def matchers(paths) -> list[re.Pattern]:
    """Every term and pattern in the given deny files and folders, ready to search lines with."""
    return [rx for terms, regexes, _ in _loaded(paths)
            for rx in [term_regex(t) for t in sorted(terms)] + regexes]


def allowed_matchers(paths) -> list[re.Pattern]:
    """The uses the entries' own exceptions let through (`load_rules`), ready to search with."""
    return [rx for _, _, allowed in _loaded(paths) for rx in allowed]


def hits(lines, pats) -> list[int]:
    """Line numbers (from 1) whose text, decoded and in NFC, matches any pattern."""
    return [n for n, line in enumerate(lines, 1) if any(r.search(plain(line)) for r in pats)]
