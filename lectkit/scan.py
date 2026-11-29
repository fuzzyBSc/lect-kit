"""Cross-tier scan: find material in a lower store that its readers mustn't see.

Carries out knowledge/spec_classification.md, "Cross-tier scan". Runs inside a higher
tier, on that audience's database. Findings name a store, file and line, never text.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import sqlite3
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from lectkit import denylist, grants, lexeme_forms, shared_lists, yamlio
from lectkit.audience_db import (KIT_DIR, NAME_KIND, PASSAGE_WORDS, REPORTS_DIR, STRUCTURE_MAX_WORDS,
                                 WORD, YAML_SUFFIXES, AudienceDB, normalise, store_digest,
                                 structure_fields)
from lectkit.tiers import Register

MIN_CHARS = 3
MAX_TOKENS = 4      # hidden values and ids up to this many words are also found inside lines
# Only items from structured data are looked for inside lines. A prose line or paragraph is
# matched whole or by passage: the words of a heading aren't lexical items.
# A media file's names are items too: a name is a label, not a line of prose.
STRUCTURED_KINDS = ("id", "key", "scalar", NAME_KIND)
ACCEPT_FILE = f"{KIT_DIR}/accepted_matches.yaml"
REVIEW_FILE = f"{KIT_DIR}/reviewed_findings.yaml"
KEY_FILE = f"{KIT_DIR}/scan_key"   # a secret of the scanning tier; never leaves its store


USE = "use"                     # the kind of match an allowed use is


class ScanError(ValueError):
    pass


@dataclass(frozen=True)
class Finding:
    tier: str                    # the lower store's tier
    rel: str
    line: int                    # from 1; 0 is the file's name
    matches: tuple[str, ...]     # kinds of match: value, token, passage
    hidden: tuple[str, ...]      # every hidden tier matched, most restrictive first
    entry: str = ""              # digest of the lower text the finding covers
    nth: int = 1                 # which copy of this entry in the file, counting from 1
    id: str = ""                 # keyed, so it can't be used to test guesses at hidden text
    accepted: bool = False       # every matched tier's accepted matches cover it
    reviewed: bool = False       # every matched tier's reviews cover it (and not all by accept)
    items: tuple = field(default=(), repr=False, compare=False)  # (tier, text) matched; in memory only
    # Per matched tier, the entry and copy number over that tier's own matches only, so a
    # review a lower screen recorded still holds in a screen that also sees a higher tier.
    per_tier: dict = field(default_factory=dict, repr=False, compare=False)

    @property
    def cleared(self) -> bool:
        return self.accepted or self.reviewed

    @property
    def allowed_use(self) -> bool:
        """A use the matched tier's own register lets through: nothing holds it in a scan
        of a store. A commit screen holds a new one until that tier has read it."""
        return self.matches == (USE,)


# Why a lexeme release applied to nothing (lectkit/lexeme_forms.py). A report says which
# release by the tier that wrote it and the line it is on, never by its forms.
UNAPPLIED = {
    "unknown": "it names no lexeme of the paradigm its tier reads",
    "formless": "the paradigm builds no form for its lexeme",
    "ungenerated": "the paradigm couldn't be generated",
}


@dataclass
class ScanReport:
    audience: str
    scanned: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    # (releasing tier, line in its accepted matches or 0, why) for each lexeme release
    # that released nothing.
    unapplied: list[tuple[str, int, str]] = field(default_factory=list)

    def unapplied_lines(self) -> list[str]:
        return [unapplied_line(*u) for u in self.unapplied]

    @property
    def open_findings(self) -> list[Finding]:
        return [f for f in self.findings if not f.cleared and not f.allowed_use]

    @property
    def unread_uses(self) -> list[Finding]:
        """Allowed uses no review of the matched tier covers yet."""
        return [f for f in self.findings if f.allowed_use and not f.cleared]


def unapplied_line(tier: str, line: int, why: str) -> str:
    """One line for a lexeme release that released nothing."""
    where = f"{ACCEPT_FILE}:{line}" if line else "a release handed to the scan"
    return f"{tier}: {where}: a lexeme release applies to nothing: {UNAPPLIED[why]}"


def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def _mac(key: bytes, *parts: str) -> str:
    return hmac.new(key, "\x1f".join(parts).encode("utf-8"), hashlib.sha256).hexdigest()


def read_key(store: Path) -> bytes | None:
    """A tier's key, or None if it has none yet."""
    f = store / KEY_FILE
    if not f.is_file():
        return None
    try:
        key = bytes.fromhex(f.read_text(encoding="ascii").strip())
    except (UnicodeDecodeError, ValueError):
        key = b""
    if len(key) != 32:
        raise ScanError(f"{KEY_FILE} is damaged; delete it and review findings again")
    return key


def scan_key(store: Path) -> bytes:
    """A tier's secret for finding ids and review digests, made on first use.

    Without it, an id or a review digest could be recomputed from guesses at hidden text
    by anyone holding the report, which would confirm the guess."""
    f = store / KEY_FILE
    if f.is_file():
        try:
            key = bytes.fromhex(f.read_text(encoding="ascii").strip())
        except (UnicodeDecodeError, ValueError):
            key = b""
        if len(key) != 32:
            raise ScanError(f"{KEY_FILE} is damaged; delete it and review findings again")
        return key
    f.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    f.write_text(key.hex() + "\n", encoding="ascii")     # text, so any reader of the store can read it
    return key


def _words(text: str) -> list[str]:
    return WORD.findall(normalise(text))


def _settled(norm: str) -> bool:
    """Whether a text `normalise` wrote is certain to come out of it again unchanged: its
    letters are plain ones and it holds no character code. Nothing is left in such a text
    for a second pass to fold, join or decode, so its words are read straight from it."""
    return norm.isascii() and "&" not in norm


# A value's kinds whose writing is the word itself. An id, a key and a file's name are
# labels, where a hyphen or a dot often stands for the space a label can't hold.
WORD_KINDS = ("scalar",)


def _spaced(norm: str) -> tuple[bool, ...]:
    """For each gap between two words of a normalised text, whether a space stands in it.
    Where none does, the two are parts of one written word: joined by a mark such as a
    dot, a hyphen or an apostrophe."""
    ms = list(re.finditer(r"\w+", norm))
    return tuple(any(c.isspace() for c in norm[a.end():b.start()]) for a, b in zip(ms, ms[1:]))


TIME_CODE = re.compile(r"\d+s")


def unscreened(key: str) -> bool:
    """Whether a matched text is never screened: pure numbers, a run of only numbers, a time
    code, or a single letter (project custodian's rulings, 2026-11-13 and 2026-11-14). None of these can say what a
    tier holds, and screening them only buries the matches that can."""
    words = key.split()
    # A time code is a number of seconds with its unit, as transcripts write a moment: 12s.
    return (not words or all(w.isdigit() or TIME_CODE.fullmatch(w) for w in words)
            or (len(words) == 1 and len(key) == 1))


# Data formats that can't carry anyone's material, so they're taken out of a line before it
# is matched (project custodian's ruling, 2026-11-10). Each is a whole shape, never a word:
# - a hash: 7 to 64 hex characters with at least one digit and one letter, standing alone,
#   as git and every digest print one (a list of hashes could never be kept in lect-kit);
# - a date, or a date-time with its time zone (ISO 8601);
# - git's own timestamp, seconds since 1970 followed by a zone, as in a commit's headers;
# - the ruling-citation formula, "project custodian's ruling(s)": it says who decided, and is
#   nobody's language or knowledge. Its date is masked as a date (project custodian's
#   ruling, 2026-11-30).
FORMATS = re.compile(
    r"(?<![\w-])project custodian(?:['’]s| s)? rulings?(?![\w-])"
    r"|(?<![\w-])(?=[0-9a-f]*[0-9])(?=[0-9a-f]*[a-f])[0-9a-f]{7,64}(?![\w-])"
    r"|(?<![\w-])\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?(?![\w-])"
    r"|(?<![\w-])\d{9,10} [+-]\d{4}(?![\w-])", re.IGNORECASE)


def mask_formats(text: str) -> str:
    """`text` with every hash, date-time, git timestamp and ruling citation replaced by a placeholder word.
    A placeholder, not a space: the words either side of a date must stay apart, as the
    date's own digits kept them, or masking would make passages the line never held."""
    return FORMATS.sub(f" {FORMAT_PLACEHOLDER} ", text)


FORMAT_PLACEHOLDER = "lectkitformatmasked"   # never a word of any tier's material


def load_accepted(path: Path, reg: Register, owner: str | None = None) -> dict[str, set[str]]:
    """{lower tier: {normalised matched text}} from one tier's grants (lectkit/grants.py).

    The file lives in the store of the tier whose material is matched: that tier decides
    that an item of its own is shared with a lower tier, not leaked to it. A grant lives only
    in the granting tier, and only to a tier below it (project custodian's ruling,
    2026-11-09): with `owner` given, a grant to any other tier is refused."""
    try:
        doc = grants.load_grants(path)
    except grants.GrantError as e:
        raise ScanError(f"{ACCEPT_FILE}: {e}") from None
    out: dict[str, set[str]] = {}
    for to, items in doc.items():
        if to not in reg.tiers:
            raise ScanError(f"{ACCEPT_FILE} grants to an unknown tier")
        if owner is not None and to not in reg.tiers[owner].sees:
            raise ScanError(f"{owner}: {ACCEPT_FILE} grants to {to}, which is not "
                            f"a tier below {owner}; a grant goes only from a tier to one it sees")
        try:
            items = shared_lists.expand(items)       # `list:<name>`: a shared list by version
        except shared_lists.ListError as e:
            raise ScanError(f"{ACCEPT_FILE}: {e}") from None
        for x in items:
            # From a shared list; the grant file's own are refused on load.
            if grants.hyphen_edged(x) or grants.malformed_lexeme(x):
                raise ScanError(f"{ACCEPT_FILE}: a shared list holds an item that begins or ends "
                                f"with a hyphen, or a lexeme release that names no lexeme")
            if grants.lexeme_id(x):          # kept as written: it releases forms, not its words
                out.setdefault(to, set()).add(x.strip())
            else:
                out.setdefault(to, set()).add(" ".join(_words(x)) or normalise(x))
    return out


Review = tuple  # (lower tier, rel, entry, frozenset(matched), nth)


def load_reviews(path: Path, reg: Register, owner: str | None = None) -> set[Review]:
    """People's reviews of exact lower entries (lectkit/grants.py). Absent means none. With
    `owner` given, a review of a tier that is not below the owner is refused, as for grants."""
    try:
        doc = grants.load_reviews(path)
    except grants.GrantError as e:
        raise ScanError(f"{REVIEW_FILE}: {e}") from None
    out = set()
    for tier, rows in doc.items():
        if tier not in reg.tiers:
            raise ScanError(f"{REVIEW_FILE} reviews an unknown tier")
        if owner is not None and tier not in reg.tiers[owner].sees:
            raise ScanError(f"{owner}: {REVIEW_FILE} reviews {tier}, which is "
                            f"not a tier below {owner}")
        for r in rows:
            out.add((tier, r["rel"], r["entry"], frozenset(r["matched"]), r["nth"]))
    return out


def _item_digests(key: bytes, tier: str, texts) -> list[str]:
    return sorted({_mac(key, "item", tier, t) for t in texts})


def record_review(reg: Register, f: Finding, reason: str, by: str, at: str,
                  scanning: str | None = None) -> list[Path]:
    """Record a person's review of one finding in the store of each tier whose material it
    matched, so every scanner above that tier honours it. Returns the files written.

    The finding's id is kept only in the scanning tier's own record: elsewhere it would
    tell a lower tier's readers nothing they can use, beyond that someone above looked."""
    check_review(f, reason, by)
    written = []
    by_tier: dict[str, set[str]] = {}
    for tier, text in f.items:
        by_tier.setdefault(tier, set()).add(text)
    for tier, texts in sorted(by_tier.items()):
        store = reg.tiers[tier].store_path
        path = store / REVIEW_FILE
        try:
            doc = grants.load_reviews(path)
        except grants.GrantError as e:
            raise ScanError(f"{tier}: {REVIEW_FILE}: {e}") from None
        entry, nth = f.per_tier.get(tier, (f.entry, f.nth))
        row = {"rel": _digest("rel", f.rel), "entry": entry,
               "matched": _item_digests(scan_key(store), tier, texts), "nth": nth}
        if tier == scanning:
            row = {"id": f.id, **row}
        # Who reviewed it, and why, is the tier's commit; the file holds the row only.
        doc.setdefault(f.tier, []).append(row)
        grants.write(path, doc)
        written.append(path)
    return written


def check_review(f: Finding, reason: str, by: str) -> None:
    """Refuse a review that may not be recorded, before anything is written."""
    # A person reviews a finding. An allowed use is read, not released: the tier's register
    # already lets the word through, and what is recorded is that the line was read and
    # doesn't use it in the restricted sense. An agent acting for that tier may record that.
    if f.allowed_use and by.startswith("agent:"):
        pass
    elif not by.startswith("human:"):
        raise ScanError("a review is recorded for a person: by must be human:<name or role>")
    if not reason.strip():
        raise ScanError("a review needs a reason")
    if not f.items:
        raise ScanError("this finding carries no matched items to review")


def _rules(reg: Register, tier: str, allowed: bool = False) -> list:
    """A tier's term registers as patterns: its rules, or with `allowed` the uses its
    entries' own exceptions let through (lectkit/denylist.py)."""
    t = reg.tiers[tier]
    missing = [p for p in t.terms if not p.is_file()]
    if missing:
        raise ScanError(f"{tier}: a term register named in the register is missing")
    try:
        return denylist.allowed_matchers(t.terms) if allowed else denylist.matchers(t.terms)
    except SystemExit:
        raise ScanError(f"{tier}: a term register can't be read") from None


GLOBAL_FLAGS = re.compile(r"\(\?[aiLmsux]+\)")


def _gates(pats: list) -> tuple[list, list]:
    """(alone, [(gate, members)]) for one tier's term patterns. Each gate is one alternation
    of patterns that share a flag set: a line it doesn't match matches none of its members,
    so only a line it matches is tried member by member, exactly as before. A pattern with
    groups (a backreference would count them across the alternation) or a global inline
    flag can't share an alternation, so it is always tried on its own."""
    alone, by_flags = [], {}
    for rx in pats:
        if rx.groups or GLOBAL_FLAGS.search(rx.pattern):
            alone.append(rx)
        else:
            core = _literal_core(rx)
            # A pattern that is a literal between lookarounds is gated on that literal: the
            # lookarounds take no width, so wherever it matches, its literal matches too
            # under the same flags, and the regex engine applies the same case rules.
            part = core if core else f"(?:{rx.pattern})"
            by_flags.setdefault((rx.flags, core is not None), []).append((part, rx))
    gates = []
    for (flags, literal), members in by_flags.items():
        try:
            gate = _shared_starts([p for p, _ in members]) if literal else \
                "|".join(p for p, _ in members)
            gates.append((re.compile(gate, flags), [rx for _, rx in members]))
        except (re.error, RecursionError):
            alone += [rx for _, rx in members]
    return alone, gates


def _shared_starts(literals: list[str]) -> str:
    """One pattern that matches exactly where any of `literals` does, written so that
    literals with the same beginning share it. Tried at a place in a line, it looks at the
    next character once, where an alternation of the literals tries each of them in turn."""
    end = ""
    tree: dict = {}
    for lit in literals:
        node = tree
        for c in lit:
            node = node.setdefault(c, {})
        node[end] = {}

    def written(node: dict) -> str:
        nexts = [re.escape(c) + written(sub) for c, sub in sorted(node.items()) if c != end]
        if not nexts:
            return ""
        if end in node:
            return "(?:" + "|".join(nexts) + ")?"      # a literal ends here; a longer one may go on
        return nexts[0] if len(nexts) == 1 else "(?:" + "|".join(nexts) + ")"
    return written(tree)


def _literal_core(rx) -> str | None:
    """The literal text of a pattern made only of literals and zero-width assertions."""
    from re import _parser
    try:
        tree = _parser.parse(rx.pattern, rx.flags)
    except Exception:
        return None
    out = []
    for op, av in tree:
        if op is _parser.LITERAL:
            out.append(chr(av))
        elif op not in (_parser.ASSERT, _parser.ASSERT_NOT, _parser.AT):
            return None
    return "".join(out) or None


def check_fresh(db: AudienceDB, reg: Register) -> None:
    for t in db.tiers:
        store = reg.tiers[t].store_path if t in reg.tiers else None
        if store is None or not store.is_dir():
            raise ScanError(f"{t}: store not on this machine")
        if store_digest(t, store, t == db.audience) != db.digests.get(t):
            raise ScanError(f"{t}: store has changed since the database was built; rebuild it")


UNDESCRIBED = "undescribed picture"


def _undescribed(db: AudienceDB, low: str) -> list[str]:
    try:
        return [r[0] for r in db.con.execute(
            "SELECT rel FROM undescribed_picture WHERE tier = ? ORDER BY rel", (low,))]
    except sqlite3.OperationalError:
        raise ScanError("the database was built before pictures were read; rebuild it") from None


def _key(norm: str) -> str:
    return " ".join(_words(norm)) or norm


# Up to this many hidden passages are held in memory, where looking one up is quickest. A
# screen of a small tree against a large tier's material has millions, and holding them
# costs far more than the few lookups it makes: those are answered from the database's index.
PASSAGES_HELD = 200_000
RULED_KEPT = 200_000             # texts whose term-rule answer is kept during a scan
RULED_CHARS = 80                 # a longer text is seldom written twice
RUNS_AT_ONCE = 20_000            # a file's runs of words are asked about this many at a time
_ASKED_AT_ONCE = 500


class _Passages:
    """The five-word passages of the tiers hidden from a store, by the tiers that hold each."""

    def __init__(self, con: sqlite3.Connection, hidden: list[str]):
        self.con, self.hidden = con, list(hidden)
        self.hq = ",".join("?" * len(self.hidden))
        self.held: dict[str, set[str]] | None = None
        (n,) = con.execute(f"SELECT count(*) FROM model_passage WHERE tier IN ({self.hq})",
                           self.hidden).fetchone()
        if n <= PASSAGES_HELD:
            self.held = {}
            self._add(self.held, con.execute(
                f"SELECT norm, tier FROM model_passage WHERE tier IN ({self.hq})", self.hidden))

    @staticmethod
    def _add(out, rows) -> None:
        for norm, tier in rows:
            if not unscreened(norm):
                out.setdefault(norm, set()).add(tier)

    def find(self, runs: list[str]) -> dict[str, set[str]]:
        """Those of `runs` that are hidden passages, each with the tiers that hold it."""
        if self.held is not None:
            return {p: self.held[p] for p in runs if p in self.held}
        out: dict[str, set[str]] = {}
        asked = sorted(set(runs))
        for i in range(0, len(asked), _ASKED_AT_ONCE):
            part = asked[i:i + _ASKED_AT_ONCE]
            self._add(out, self.con.execute(
                f"SELECT DISTINCT norm, tier FROM model_passage WHERE norm IN "
                f"({','.join('?' * len(part))}) AND tier IN ({self.hq})", part + self.hidden))
        return out


def scan(db: AudienceDB, reg: Register,
         accepted: dict[str, dict[str, set[str]]] | None = None,
         reviewed: dict[str, set[Review]] | None = None,
         lows: set[str] | None = None, cache=None) -> ScanReport:
    """Every line of every lower store that matches material hidden from that store.

    A line matches when its whole text equals hidden material, when a run of up to
    MAX_TOKENS words in it equals a short hidden value or id, or when a five-word
    passage, counted across line ends in the file, equals one in hidden material.

    Structure in a lower YAML file isn't that store's copy of a hidden line of prose. A
    mapping key of up to STRUCTURE_MAX_WORDS words, or a value that short under a field the
    hidden tier lists as structure, matches whole only what the hidden tier holds as
    structured data (a value, key or id). A format word in its place (a field name the kit
    declares as a key, a declared value under its field) is the kit's and matches nothing.

    A finding is cleared when, for every tier whose material it matched, that tier has
    accepted those items for the lower tier, or a person's review recorded in that tier's
    store covers this exact entry: the same file, the same text, the same copy and the same
    items. Decisions are read from each tier's store unless `accepted` or `reviewed`
    ({material tier: ...}) is given for it.

    An accepted item `lexeme:<id>` releases no words. It clears a value or token match of
    its tier on a line where every place the item stands is a whole written word that is a
    form of that lexeme (lectkit/lexeme_forms.py), and nothing else: a term, a passage or
    any other item on the line still holds it. The forms are built here, and kept in
    `cache` (material_cache.MaterialCache) when one is given."""
    if db.audience not in reg.tiers or set(db.tiers) - set(reg.tiers):
        raise ScanError("the database was built from a different register")
    check_fresh(db, reg)
    accepted = dict(accepted or {})
    reviewed = dict(reviewed or {})
    for t, d in accepted.items():
        if t not in reg.tiers or not isinstance(d, dict) or not all(
                isinstance(v, (set, frozenset)) for v in d.values()):
            raise ScanError("accepted must be {material tier: {lower tier: set of texts}}")
        if any(grants.hyphen_edged(x) for v in d.values() for x in v):
            raise ScanError("an accepted item can't begin or end with a hyphen")
        if any(grants.malformed_lexeme(x) for v in d.values() for x in v):
            raise ScanError("a lexeme release is written lexeme:<id>, with the id and no space")
    for t, d in reviewed.items():
        if t not in reg.tiers or not isinstance(d, (set, frozenset)):
            raise ScanError("reviewed must be {material tier: set of reviews}")
    keys: dict[str, bytes | None] = {}
    # Decisions are read from the tiers whose material is matched: a tier's own grants
    # release its material to the tiers below it, so they can't bear on a screen of it.
    scanned = [t for t in db.tiers if lows is None or t in lows]
    deciding = {t for low in scanned for t in db.tiers
                if t != low and t not in reg.tiers[low].sees}
    filed = set()                # the tiers whose accepted matches were read from their file
    for t in db.tiers:
        if t not in deciding:
            accepted.setdefault(t, {})
            reviewed.setdefault(t, set())
            keys[t] = None
            continue
        store = reg.tiers[t].store_path
        if t not in accepted:
            accepted[t] = load_accepted(store / ACCEPT_FILE, reg, owner=t)
            filed.add(t)
        if t not in reviewed:
            reviewed[t] = load_reviews(store / REVIEW_FILE, reg, owner=t)
        keys[t] = read_key(store)
    key = scan_key(reg.tiers[db.audience].store_path)
    rank = {t: i for i, t in enumerate(reg.tiers)}
    rep = ScanReport(audience=db.audience)
    # Lexeme releases: the forms are built once, for every lexeme any deciding tier released
    # and every lexeme a tier hidden from a scanned store adds. Any failure releases nothing.
    wanted = {grants.lexeme_id(x) for t in deciding for v in accepted[t].values() for x in v
              if grants.lexeme_id(x)}
    forms = None
    if wanted:
        try:
            forms = lexeme_forms.load(reg, db.audience, wanted, deciding, cache,
                                      ",".join(sorted(scanned)))
        except Exception:        # whatever went wrong, nothing is released
            forms = None
    unapplied = set()

    def unapply(t, item, why):
        line = grants.item_line(reg.tiers[t].store_path / ACCEPT_FILE,
                                lambda s: s.strip() == item) if t in filed else 0
        unapplied.add((t, line, why))

    for low in db.tiers:
        if lows is not None and low not in lows:
            continue             # a screen asks about one lower tree only
        visible = {low, *reg.tiers[low].sees}
        hidden = [t for t in db.tiers if t not in visible]
        if not hidden:
            continue
        rep.scanned.append(low)
        # What each hidden tier released of a lexeme's forms to anything `low` sees.
        lex_items = {t: {x for g in visible for x in accepted[t].get(g, ()) if grants.lexeme_id(x)}
                     for t in hidden}
        lex = None
        if forms is not None and any(lex_items.values()):
            lex = lexeme_forms.Releases(
                forms, {t: {grants.lexeme_id(x) for x in xs} for t, xs in lex_items.items()},
                set(hidden), reg)
        for t, xs in lex_items.items():
            for x in sorted(xs):
                why = "ungenerated" if lex is None else lex.usable(t, grants.lexeme_id(x))
                if why:
                    unapply(t, x, why)
                    if lex is not None:
                        lex.released[t].discard(grants.lexeme_id(x))
        hq = ",".join("?" * len(hidden))
        values: dict[str, set[str]] = {}
        items: dict[str, set[str]] = {}      # structured items, also found inside lines
        # How each item is written, for each tier that holds it: where its words are parts
        # of one written word, it is found in a line only where they are written joined.
        shapes: dict[str, dict[str, set[tuple[bool, ...]]]] = {}
        for norm, tier, kind in db.con.execute(
                f"SELECT norm, tier, kind FROM model_value WHERE tier IN ({hq})", hidden):
            if len(norm) < MIN_CHARS:
                continue
            k = (" ".join(WORD.findall(norm)) or norm) if _settled(norm) else _key(norm)
            if not unscreened(k):
                values.setdefault(k, set()).add(tier)
                if kind in STRUCTURED_KINDS:
                    items.setdefault(k, set()).add(tier)
                    gaps = _spaced(norm)
                    shapes.setdefault(k, {}).setdefault(tier, set()).add(
                        gaps if kind in WORD_KINDS else (True,) * len(gaps))
        longest = max((len(k.split()) for k in items if len(k.split()) <= MAX_TOKENS), default=0)
        # For each word an item of up to `longest` words begins with, the most words such
        # an item has: a run of a line's words is looked up only where it could be one.
        begins: dict[str, int] = {}
        for k in items:
            parts = k.split()
            if len(parts) <= longest and len(parts) > begins.get(parts[0], 0):
                begins[parts[0]] = len(parts)
        hidden_passages = _Passages(db.con, hidden)
        # Each hidden tier's term registers, applied as terms and patterns.
        rules = {t: _rules(reg, t) for t in hidden}
        # The fields each hidden tier lists as structure (its own decision, in its store).
        structure = {t: structure_fields(reg.tiers[t].store_path) for t in hidden}
        gates = {t: _gates(pats) for t, pats in rules.items()}
        # What each hidden tier's own exceptions let through. Such a line is an allowed use,
        # a finding of its own beside any other the line has.
        uses = {t: _gates(_rules(reg, t, allowed=True)) for t in hidden}
        # What the rules make of a line depends on its text alone, and a store writes the
        # same short keys and values many times over, so a short text's answer is kept.
        ruled: dict[str, tuple] = {}

        def termed(raw: str) -> tuple:
            """(kind, tier, pattern) for each rule or allowed use that matches `raw`."""
            known = ruled.get(raw)
            if known is not None:
                return known
            out = []
            for t, (alone, tg) in gates.items():
                found = [rx for rx in alone + [rx for gate, ms in tg if gate.search(raw) for rx in ms]
                         if rx.search(raw)]
                out += [("term", t, "term:" + rx.pattern) for rx in found]
                if found:
                    continue              # a rule holds the line: it is no allowed use
                alone, tg = uses[t]
                out += [(USE, t, "use:" + rx.pattern)
                        for rx in alone + [rx for gate, ms in tg if gate.search(raw) for rx in ms]
                        if rx.search(raw)]
            out = tuple(out)
            if len(raw) <= RULED_CHARS and len(ruled) < RULED_KEPT:
                ruled[raw] = out
            return out

        # Keyed by file, line and whether the hit is an allowed use.
        hits: dict[tuple[str, int, bool], set[tuple[str, str, str]]] = {}
        spans: dict[tuple[str, int, bool], set[int]] = {}
        spans_t: dict[tuple[str, int, bool, str], set[int]] = {}
        # With a lexeme release: for each place an item stands on a line, the whole written
        # word it stands in, or None when it runs over more than one.
        stands: dict[tuple[str, int, str], list] = {}

        fresh: set[tuple[str, int, bool]] = set()    # the hits of the file being read

        def hit(rel, line, kind, tiers, matched, lines=(), word=None):
            if lex is not None:
                stands.setdefault((rel, line, matched), []).append(word)
            use = kind == USE
            fresh.add((rel, line, use))
            for t in tiers:
                hits.setdefault((rel, line, use), set()).add((kind, t, matched))
            spans.setdefault((rel, line, use), {line}).update(lines)
            for t in tiers:
                spans_t.setdefault((rel, line, use, t), {line}).update(lines)

        # What each tier has released to anything `low` sees, keyed once per tier. A grant to
        # a tier is visible to every tier that sees it, so what `tier` released to anything
        # `low` sees is already in `low`'s view. Every tier may name itself: its id and name
        # are in the register every tier reads (project custodian's ruling, 2026-11-09).
        released = {t: {_key(normalise(x)) for g in (low, *reg.tiers[low].sees)
                        for x in accepted[t].get(g, set()) if not grants.lexeme_id(x)}
                    | {_key(normalise(x)) for x in (low, reg.tiers[low].name)}
                    for t in hidden}

        def a_form(rel, line, ms, tier, x):
            """Whether a lexeme release of `tier` clears its item `x` on this line: `x` was
            matched as a value or token only, and everywhere it stands it is a whole written
            word that is a form of a released lexeme."""
            if lex is None or {m[0] for m in ms if m[1:] == (tier, x)} - {"value", "token"}:
                return False
            return all(word is not None and lex.clears(tier, word)
                       for word in stands[(rel, line, x)])

        # One file is held at a time: its run of words, for passages, and its lines as
        # written. Of the lines, only those a finding covers are kept, for its entry.
        texts: dict[tuple[str, int], list[str]] = {}

        def settle():
            """The findings of the file just read, from its matches. A finding is
            counted among its own file's only, so each file is settled as it ends and
            its matches are let go: only the findings are held for the whole store."""
            seen: dict[tuple, int] = {}
            seen_t: dict[tuple, int] = {}
            for (rel, line, use), ms in sorted(hits.items()):
                # The entry is every line the finding covers, so a passage's later lines count.
                entry = _digest(*(t for ln in sorted(spans[(rel, line, use)]) for t in texts.get((rel, ln), [])))
                items = tuple(sorted({(m[1], m[2]) for m in ms}))
                nth = seen[(rel, entry, items)] = seen.get((rel, entry, items), 0) + 1
                by_tier: dict[str, set[str]] = {}
                for tier, text in items:
                    by_tier.setdefault(tier, set()).add(text)
                acc = rev = True
                per_tier = {}
                for tier, texts_t in sorted(by_tier.items()):
                    e_t = _digest(*(x for ln in sorted(spans_t[(rel, line, use, tier)])
                                    for x in texts.get((rel, ln), [])))
                    sk = (rel, e_t, tier, frozenset(texts_t))
                    n_t = seen_t[sk] = seen_t.get(sk, 0) + 1
                    per_tier[tier] = (e_t, n_t)
                    t_acc = all(_key(normalise(x)) in released[tier]              # keyed alike
                                or a_form(rel, line, ms, tier, x) for x in texts_t)
                    k = keys.get(tier)
                    t_rev = k is not None and (
                        (low, _digest("rel", rel), e_t, frozenset(_item_digests(k, tier, texts_t)), n_t)
                        in reviewed[tier])
                    acc = acc and t_acc
                    rev = rev and (t_acc or t_rev)
                rep.findings.append(Finding(
                    low, rel, line,
                    matches=tuple(sorted({m[0] for m in ms})),
                    hidden=tuple(sorted(by_tier, key=lambda t: -rank[t])),
                    entry=entry, nth=nth,
                    id=_mac(key, "id", low, rel, entry, str(nth), *(f"{a}\x1f{b}" for a, b in items))[:12],
                    accepted=acc, reviewed=rev and not acc, items=items, per_tier=per_tier))

        def close(rel, stream, lines):
            last = len(stream) - PASSAGE_WORDS + 1
            said = [x for x, _ in stream]
            for at in range(0, max(last, 0), RUNS_AT_ONCE):
                runs = [" ".join(said[i:i + PASSAGE_WORDS])
                        for i in range(at, min(last, at + RUNS_AT_ONCE))]
                found = hidden_passages.find(runs)
                for i, p in enumerate(runs, at):
                    if p in found:
                        covered = {ln for _, ln in stream[i:i + PASSAGE_WORDS]}
                        hit(rel, stream[i][1], "passage", found[p], p, covered)
            for k in fresh:
                for ln in spans[k]:
                    if ln in lines:
                        texts[(rel, ln)] = lines[ln]
            fresh.clear()
            settle()
            for held in (hits, spans, spans_t, stands, texts):
                held.clear()

        cur, stream, lines, structured = None, [], {}, False
        for rel, line, kind, text, norm, own in db.con.execute(
                "SELECT rel, line, kind, text, norm, field FROM source_value WHERE tier = ? "
                "ORDER BY rel, line, rowid", (low,)):
            if rel != cur:
                if cur is not None:
                    close(cur, stream, lines)
                cur, stream, lines = rel, [], {}
                structured = Path(rel).suffix.lower() in YAML_SUFFIXES
            if structured and kind == "line":
                continue         # a YAML file is read by its keys, scalars and comments
            lines.setdefault(line, []).append(norm)    # entries keep the line as written
            text = mask_formats(text)
            # A part of a markdown file's frontmatter or data block: a fence, a key, a value
            # or a comment. No passage runs into it, out of it or across it; one is cut
            # within a single value.
            # A file's name (line 0) stands apart the same way: it isn't running text with
            # the file's first line.
            shaped = kind == NAME_KIND or (not structured and kind != "line")
            if shaped:
                stream.append((FORMAT_PLACEHOLDER, line))
            if kind == "format":
                # The kit's own word in its place: no tier's material, so it matches nothing.
                # Its words still stand in the file's run of words, for passages.
                stream.extend((x, line) for x in _words(text))
                continue
            norm = normalise(text)
            w = WORD.findall(norm)        # the words of `text`
            k = (" ".join(w) or norm) if _settled(norm) else _key(norm)
            # How the line writes its words is worked out only for a line that matches.
            spaced = at = written = None
            if len(norm) >= MIN_CHARS and k in values:
                if lex is not None:
                    at, written = lex.forms.written(text, w) or ((), ())
                whole = values[k]
                if kind in ("key", "scalar") and len(k.split()) <= STRUCTURE_MAX_WORDS:
                    # A key, or a short value of a field the hidden tier calls structure,
                    # isn't a copy of that tier's prose line of the same word or two.
                    whole = {t for t in whole if t in items.get(k, ())
                             or not (kind == "key" or own in structure[t])}
                if whole:
                    hit(rel, line, "value", whole, k,
                        word=written[0] if written is not None and len(written) == 1 else None)
            for i, first in enumerate(w):
                for n in range(1, min(begins.get(first, 0), len(w) - i) + 1):
                    if all(len(x) == 1 for x in w[i:i + n]):
                        continue   # a run of single letters is never a token match (2026-11-10)
                    g = " ".join(w[i:i + n])
                    if g != k and g in items and len(g) >= MIN_CHARS:
                        if spaced is None:
                            spaced = _spaced(norm)
                        if lex is not None and at is None:
                            at, written = lex.forms.written(text, w) or ((), ())
                        # A tier that only writes the item as one word holds it here only
                        # where the line writes those parts joined too.
                        here = spaced[i:i + n - 1]
                        found = {t for t in items[g]
                                 if any(all(s or not h for s, h in zip(shape, here))
                                        for shape in shapes[g][t])}
                        if not found:
                            continue
                        hit(rel, line, "token", found, g,
                            word=written[at[i]] if at and at[i] == at[i + n - 1] else None)
            if rules:
                for what, t, matched in termed(denylist.plain(text)):
                    hit(rel, line, what, {t}, matched)
            # A passage never crosses a table's cell border: the border breaks the run.
            stream.extend((x, line) for x in (
                _words(text.replace("|", f" {FORMAT_PLACEHOLDER} ")) if "|" in text else w))
            if shaped:
                stream.append((FORMAT_PLACEHOLDER, line))
        if cur is not None:
            close(cur, stream, lines)

        # A picture whose file carries no description says nothing a screen can read, so it
        # is held for every tier hidden from its store. No release or review clears it:
        # only a description written into the file does.
        for rel in _undescribed(db, low):
            entry = _digest(UNDESCRIBED, rel)
            rep.findings.append(Finding(
                low, rel, 0, matches=(UNDESCRIBED,),
                hidden=tuple(sorted(hidden, key=lambda t: -rank[t])), entry=entry,
                id=_mac(key, "id", low, rel, entry, "1", UNDESCRIBED)[:12]))
    rep.unapplied = sorted(unapplied)
    return rep


def report_path_allowed(reg: Register, scanning_tier: str, out: Path) -> bool:
    """A report may go under the scanning tier's own `.lectkit/reports/` folder, which its
    database doesn't read and which is no tier's material, or outside every store. Never
    into any other store, nor elsewhere in its own, where it would be its material."""
    o = out.resolve()
    holders = [t for t in reg.tiers.values()
               if t.store_path is not None and (o == t.store_path or t.store_path in o.parents)]
    if not holders:
        return True
    return all(t.id == scanning_tier for t in holders) and \
        (reg.tiers[scanning_tier].store_path / REPORTS_DIR) in o.parents
