"""The forms the composed paradigm builds for chosen lexemes, worked out inside a scan.

Carries out knowledge/spec_classification.md, "Releasing a lexeme's forms" (project
custodian's ruling, 2026-11-13). A tier releases `lexeme:<id>` to a lower tier: a whole word
of the lower store that is a form of that lexeme is then no match against the releasing
tier's material, while the free word of the same spelling still is.

The forms are built here, by the kit's own model and cells stages, from the stores the scan
is reading: the lower tree as it is being screened, and the layers of the tiers above it.
They go into a scratch database that no store holds (lectkit/pipeline.py, `scratch`), for
the lexemes needed and no others. No store's built database is read: it was built from the
lower store as it stood, so it is always out of date when a new lower tree is screened.

Everything fails closed. A lexeme the paradigm doesn't hold, one that builds no form, and a
paradigm that can't be generated all release nothing; the scan says which release, never
which forms.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field

from lectkit import audience_db, layers, material_cache
from lectkit.hgrep import Orthography
from lectkit.matching import form_key
from lectkit.pipeline import BuildError, Source, Stage, scratch
from lectkit.stages import cells, model

# Raised whenever the forms a given set of paradigm files gives would come out differently.
# The kit's own code is digested into the key as well, so this is for changes of meaning
# that leave the stored shape readable.
GENERATOR_VERSION = "1"
CACHE_NAME = "lexeme-forms"
# A written word that names a file ends where the file's suffix begins: the suffix of a text
# file the kit reads is no part of the word before it, though an orthography may use the dot.
_FILE_NAME = re.compile(r"(.*\w)((?:" + "|".join(sorted(
    re.escape(s) for s in audience_db.MARKDOWN_SUFFIXES | audience_db.YAML_SUFFIXES)) + r"))(\W*)", re.I)


class FormsError(ValueError):
    pass


@dataclass
class Forms:
    """The forms of some lexemes, as matching keys under the orthographies they are spelt in."""
    orths: list[Orthography]
    tier: dict[str, str]                           # lexeme id -> the tier that added its record
    keys: dict[str, set[tuple[int, str, str]]]     # lexeme id -> {(orthography, key, form's tier)}
    owners: dict = field(init=False, repr=False)   # (orthography, key) -> {lexeme id: {form tiers}}
    word: re.Pattern = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.owners = {}
        for lex, ks in self.keys.items():
            for g, key, tier in ks:
                self.owners.setdefault((g, key), {}).setdefault(lex, set()).add(tier)
        marks = sorted({m for o in self.orths for m in (*o.segment_markers, o.break_marker) if m},
                       key=lambda m: (-len(m), m))
        # A written word: letters and digits, with the orthographies' own markers inside it.
        self.word = re.compile("(?:" + "|".join([r"\w"] + [re.escape(m) for m in marks]) + ")+")

    def to_doc(self) -> dict:
        return {"orths": [[o.graphemes, o.break_marker, o.segment_markers, o.fold_case, o.fold_marks]
                          for o in self.orths],
                "tier": self.tier,
                "keys": {lex: sorted(map(list, ks)) for lex, ks in self.keys.items()}}

    @classmethod
    def from_doc(cls, doc: dict) -> "Forms":
        return cls([Orthography(list(g), b, list(m), bool(c), bool(k)) for g, b, m, c, k in doc["orths"]],
                   dict(doc["tier"]),
                   {lex: {(g, key, tier) for g, key, tier in ks} for lex, ks in doc["keys"].items()})

    def written(self, text: str, words: list[str]) -> tuple[list[int], list[str]] | None:
        """For each of `words` (the words of `text` as the scan counts them), the index of
        the whole written word it is part of, and the written words. None when the two ways
        of splitting the text don't line up, so that nothing is cleared on a guess."""
        at, whole = [], []
        for m in self.word.finditer(unicodedata.normalize("NFC", text)):
            named = _FILE_NAME.fullmatch(m.group())
            for part in named.groups() if named else (m.group(),):
                inner = re.findall(r"\w+", part)
                if inner:
                    at += [len(whole)] * len(inner)
                    whole.append(part)
        mine = [x.casefold() for m in whole for x in re.findall(r"\w+", m)]
        return (at, whole) if mine == words else None


def sources(reg, audience: str) -> list[Source]:
    return [Source(t, reg.tiers[t].store_path) for t in layers.order(reg, audience)]


def inputs_key(reg, audience: str) -> str:
    """A digest of everything the forms are built from: the content of every paradigm file
    the model stage reads, in every store the audience reads, with the tiers' order, the
    generator's version and the kit's own code. Never a commit or a time."""
    order = layers.order(reg, audience)
    h = hashlib.sha256(f"{GENERATOR_VERSION}\0{material_cache.kit_digest()}\0{audience}\0".encode())
    h.update(repr([(t, sorted(reg.tiers[t].sees)) for t in order]).encode())
    held, maps = model.inputs(sources(reg, audience))
    for rel, files in sorted({**held, "": maps}.items()):
        for t, f in files.items():
            h.update(f"\0{rel}\0{t}\0".encode() + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def generate(reg, audience: str, wanted: set[str], hidden: set[str]) -> Forms:
    """Build the forms of the `wanted` lexemes and of every lexeme whose record a `hidden`
    tier adds, from the paradigm `audience` reads in `reg`'s stores."""
    def choose(ctx) -> None:
        marks = ",".join("?" * len(hidden))
        added = {r[0] for r in ctx.con.execute(
            f"SELECT id FROM lexeme WHERE tier IN ({marks})", sorted(hidden))}
        ctx.lexemes = frozenset(added | set(wanted))

    stages = [model.STAGE, Stage("lexeme-choice", "", choose), cells.STAGE]
    try:
        with scratch(reg, audience, stages) as con:
            by_paradigm, by_lect = cells.matchers(con)
            orths: list[Orthography] = []
            index: dict[tuple, int] = {}
            tier = {lid: t for lid, t in con.execute("SELECT id, tier FROM lexeme")
                    if lid in wanted or t in hidden}
            keys: dict[str, set] = {lid: set() for lid in tier}
            for lid, lect, paradigm, key, t in con.execute(
                    "SELECT lexeme_id, lect, paradigm, key, tier FROM form WHERE key IS NOT NULL "
                    "UNION ALL SELECT f.lexeme_id, f.lect, f.paradigm, a.key, a.tier "
                    "FROM form_alternant a JOIN form f ON f.id = a.form_id WHERE a.key IS NOT NULL"):
                o = by_paradigm.get(paradigm) or by_lect.get(lect)
                if o is None or lid not in keys:
                    continue
                spec = (tuple(o.graphemes), o.break_marker, tuple(o.segment_markers),
                        o.fold_case, o.fold_marks)
                if spec not in index:
                    index[spec] = len(orths)
                    orths.append(o)
                keys[lid].add((index[spec], key, t))
    except BuildError:
        raise FormsError("the paradigm can't be generated") from None
    return Forms(orths, tier, keys)


def load(reg, audience: str, wanted: set[str], hidden: set[str], cache=None,
         name: str = "") -> Forms:
    """`generate`, kept in `cache` (material_cache.MaterialCache) under a key made from the
    paradigm inputs and what was asked for, and built again whenever that key differs."""
    if cache is None:
        return generate(reg, audience, wanted, hidden)
    key = hashlib.sha256("\0".join([inputs_key(reg, audience), *sorted(wanted), "",
                                    *sorted(hidden)]).encode()).hexdigest()
    doc = cache.get_named(f"{CACHE_NAME}:{name}", key)
    if doc is not None:
        return Forms.from_doc(doc)
    forms = generate(reg, audience, wanted, hidden)
    cache.put_named(f"{CACHE_NAME}:{name}", key, forms.to_doc())
    return forms


class Releases:
    """What the hidden tiers' lexeme releases clear in one lower store."""

    def __init__(self, forms: Forms, released: dict[str, set[str]], hidden: set[str], reg):
        self.forms = forms
        self.released = released                   # releasing tier -> the lexeme ids it released
        self.sees = {t: {t, *reg.tiers[t].sees} for t in released}
        # A form another hidden lexeme also builds stays held, whoever released the first.
        self.blocking = {lex for lex, t in forms.tier.items() if t in hidden}
        self._memo: dict[tuple[str, str], bool] = {}

    def usable(self, tier: str, lex: str) -> str | None:
        """Why `tier`'s release of `lex` applies to nothing, or None when it applies."""
        if self.forms.tier.get(lex) not in self.sees[tier]:
            return "unknown"                       # no such lexeme in what the tier reads
        if not any(t in self.sees[tier] for _, _, t in self.forms.keys[lex]):
            return "formless"
        return None

    def clears(self, tier: str, word: str) -> bool:
        """Whether the whole written `word` is a form of a lexeme `tier` released, and of no
        other lexeme a hidden tier adds."""
        if (tier, word) not in self._memo:
            mine, held = set(), set()
            for g, orth in enumerate(self.forms.orths):
                for lex, tiers in self.forms.owners.get((g, form_key(orth, word)), {}).items():
                    if lex in self.blocking:
                        held.add(lex)
                    if lex in self.released.get(tier, ()) and tiers & self.sees[tier]:
                        mine.add(lex)
            self._memo[(tier, word)] = any(not held - {lex} for lex in mine)
        return self._memo[(tier, word)]

    def counts(self, tier: str, lex: str) -> tuple[int, int]:
        """(forms of `lex` the release covers, forms left out because another hidden lexeme
        builds them too), as matching keys. For a report; nothing is decided from it."""
        mine = {(g, k) for g, k, t in self.forms.keys.get(lex, ()) if t in self.sees.get(tier, ())}
        lost = {gk for gk in mine if set(self.forms.owners[gk]) & self.blocking - {lex}}
        return len(mine) - len(lost), len(lost)
