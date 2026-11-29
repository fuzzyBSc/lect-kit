"""The identifiers a tier writes only to attach to a record a lower tier holds.

Carries out knowledge/spec_classification.md, "A higher tier never restates", "An
attaching identifier is used, then released back" (project custodian's ruling,
2026-11-14). A higher tier keeps
writing a lower record's identifier to add to it, and releases that identifier back to the
lower tier in its own accepted matches. This module lists the candidates for a person to
read. It writes nothing, and never a release.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lectkit import audience_db, denylist, format_words, formats, grants, layers, scan, yamlio
from lectkit.tiers import Register

# Files of a tier's store that are never its material (audience_db._fill, `model`). Its
# scan key and reports are left out by the walk itself.
NOT_MATERIAL = audience_db.TIER_KEYED_FILES | {audience_db.EXCLUDE_FILE,
                                               audience_db.STRUCTURE_FILE}
# Why an attached identifier is flagged: releasing its words would release more than the
# join, or it can't be written as a release item at all.
REASONS = {
    "added": "this tier also adds a record identified by the same words",
    "value": "this tier also writes the same words as a value",
    "key": "this tier also writes the same words as a mapping key",
    "comment": "this tier also writes the same words as a comment",
    "line": "this tier also writes the same words as a whole line of a text file",
    "term": "a term register of this tier matches it",
    "bound": "it begins or ends with a hyphen, so as a release item it would release the "
             "free word",
    "lexeme": "as a release item it would be read as a lexeme release",
}
STATUSES = ("release", "flagged", "released", "unscreened")
MARK = {"release": "RELEASE", "flagged": "FLAGGED", "released": "RELEASED",
        "unscreened": "UNSCREENED"}


class AttachError(ValueError):
    pass


def word_key(text: str) -> str:
    """The words a release item is compared by, as the scan reads one
    (scan.load_accepted): NFC, case-folded, its runs of letters and digits joined by one
    space, so punctuation, hyphens and letter case don't count."""
    return scan._key(audience_db.normalise(text))


def screened(text: str) -> bool:
    """Whether the scan ever matches this text: not shorter than its minimum, and not
    only numbers or a single letter (scan.unscreened)."""
    norm = audience_db.normalise(text)
    return len(norm) >= scan.MIN_CHARS and not scan.unscreened(scan._key(norm))


@dataclass(frozen=True)
class Attached:
    lower: str                  # the lowest tier whose layer wrote the record
    rel: str
    line: int                   # the line of the identifier in the tier's own file; 0 unknown
    list_path: str
    identifier: str             # as the tier writes it
    released: bool = False
    screened: bool = True
    reasons: tuple = ()         # (code, file, line): REASONS; file "" and line 0 when none

    @property
    def status(self) -> str:
        if not self.screened:
            return "unscreened"
        if self.released:
            return "released"
        return "flagged" if self.reasons else "release"


@dataclass(frozen=True)
class Added:
    rel: str
    line: int
    list_path: str
    identifier: str


@dataclass
class Report:
    tier: str
    lower: list[str] = field(default_factory=list)     # the tiers below whose stores were read
    absent: list[str] = field(default_factory=list)    # the tiers below with no store here
    files: list[str] = field(default_factory=list)     # the layered files read
    unread: list[str] = field(default_factory=list)    # held below too, but no format claims them
    attached: list[Attached] = field(default_factory=list)
    added: list[Added] = field(default_factory=list)

    def proposed(self) -> dict[str, list[str]]:
        """The release still to make, in the shape of an accepted-matches file: each lower
        tier with its identifiers that are neither released nor flagged."""
        out: dict[str, list[str]] = {}
        for low in self.lower:
            ids = sorted({a.identifier for a in self.attached
                          if a.lower == low and a.status == "release"})
            if ids:
                out[low] = ids
        return out

    def lines(self) -> list[str]:
        out = [f"{self.tier}: identifiers written to attach to a record of "
               f"{', '.join(self.lower) or 'no lower tier'}"]
        for low in self.lower:
            n = {s: sum(1 for a in self.attached if a.lower == low and a.status == s)
                 for s in STATUSES}
            out.append(f"lower tier {low}: {sum(n.values())} attached: {n['release']} to "
                       f"release, {n['flagged']} flagged, {n['released']} released, "
                       f"{n['unscreened']} never screened")
        for rel in self.files:
            out.append(f"file {rel}: {sum(1 for a in self.attached if a.rel == rel)} "
                       f"attached, {sum(1 for a in self.added if a.rel == rel)} added")
        for status in STATUSES:
            for a in self.attached:
                if a.status != status:
                    continue
                why = "; ".join(REASONS[c] + (f" ({r}:{n})" if r else "")
                                for c, r, n in a.reasons)
                out.append(f"[{MARK[status]}] {a.lower}: {a.rel}:{a.line}: {a.list_path}: "
                           f"{a.identifier}" + (f": {why}" if why else ""))
        out += [f"[ADDED] {a.rel}:{a.line}: {a.list_path}: {a.identifier}" for a in self.added]
        out += [f"[UNREAD] {rel}: a lower tier holds it too, but no format claims it"
                for rel in self.unread]
        return out


def _text(path: Path) -> str | None:
    """A file's text, or None when it isn't UTF-8 text."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return None


def _load(tier: str, rel: str, path: Path) -> Any:
    text = _text(path)
    try:
        if text is None:
            raise yamlio.YamlError("not UTF-8 text")
        return yamlio.load(text)
    except yamlio.YamlError:
        raise AttachError(f"{tier}: {rel}: is not valid YAML") from None


def _list_path(path: tuple) -> str:
    return "/".join(s for s in path if isinstance(s, str)) or "<root>"


def _records(node: Any, comp_node: Any, cpath: tuple, wpath: tuple, schema, comp, out: list
             ) -> None:
    """Every record of a keyed list in one tier's layer, as (the tier that added the
    record, composed list path, the record's path in the layer, key field, identifier).

    `comp_node` is the same place in the composition, `cpath` its path there, and `wpath`
    the path in the tier's own document as audience_db._walk and yamlio.source_items
    write it."""
    if isinstance(node, dict):
        for k, v in node.items():
            _records(v, comp_node[k], cpath + (k,), wpath + (k,), schema, comp, out)
    elif isinstance(node, list):
        key = layers._key(schema, cpath)
        keyed = [x for x in comp_node if key and isinstance(x, dict) and key in x]
        by_id = {x[key]: x for x in keyed}
        renamed = {o: x for x in keyed for o in layers._olds(x, cpath)}
        for i, item in enumerate(node):
            wstep = ("id", item[layers.ID]) if isinstance(item, dict) and layers.ID in item \
                else ("#", i)
            if key and isinstance(item, dict) and key in item:
                target = by_id.get(item[key]) or renamed[item[key]]
                cstep = ("id", target[key])
                out.append((comp.tier_of(cpath + (cstep,)), cpath, wpath + (wstep,), key,
                            item[key]))
            else:
                j = next(j for j, x in enumerate(comp_node) if layers._same(item, x))
                target, cstep = comp_node[j], ("#", j)
            _records(item, target, cpath + (cstep,), wpath + (wstep,), schema, comp, out)


def _lines_of(text: str) -> dict:
    """{(kind, place): line} for one YAML text, as audience_db records a value's line."""
    out: dict = {}
    for n, kind, _, path in yamlio.source_items(text):
        out.setdefault((kind, layers.where(path)), n)
    return out


def find(reg: Register, tier: str, schema_dir: Path | None = None) -> Report:
    """The identifiers `tier`'s layers write, sorted into the ones that attach to a record
    a lower tier's layer wrote and the ones `tier` adds itself.

    A layered file is a YAML file `tier`'s store holds, at a path a store below it also
    holds, that a kit format or the project's composed format map claims. It is composed
    for `tier`; a record of a keyed list in `tier`'s own layer is attached when the
    composition says a lower tier added it, and added when `tier` did.

    An attached identifier is flagged when its words, compared by `word_key`, are also
    the whole of something else `tier` writes as its material: a value, a mapping key or a
    comment in any of its YAML files, at any place but the identifier of a record that
    itself attaches; a whole line of one of its other text files; or text a rule of its
    term registers matches. Words that only stand inside a longer value don't count: a
    release clears its own words and never the longer value."""
    if reg.problems:
        raise AttachError("the register has problems")
    if tier not in reg.tiers:
        raise AttachError("the register has no such tier")
    store = reg.tiers[tier].store_path
    if not store.is_dir():
        raise AttachError(f"{tier}: store not on this machine")
    rep = Report(tier=tier)
    below = [t for t in layers.order(reg, tier) if t != tier]
    stores = {tier: store}
    for t in below:
        if reg.tiers[t].store_path.is_dir():
            stores[t] = reg.tiers[t].store_path
            rep.lower.append(t)
        else:
            rep.absent.append(t)
    try:
        return _find(reg, tier, stores, rep, schema_dir or formats.SCHEMA_DIR)
    except (audience_db.BuildError, scan.ScanError) as e:
        raise AttachError(str(e)) from None
    except formats.FormatError as e:
        raise AttachError(f"{tier}: {e}") from None


def _find(reg: Register, tier: str, stores: dict, rep: Report, schema_dir: Path) -> Report:
    store = stores[tier]
    schemas = formats.load_schemas(schema_dir)
    maps = {t: _load(t, formats.MAP_REL, s / formats.MAP_REL) for t, s in stores.items()
            if (s / formats.MAP_REL).is_file()}
    mapped = {}
    if maps:
        try:
            mapped = formats.resolve_map(
                layers.compose(maps, tier, reg, formats.MAP_SCHEMA).doc, schemas)
        except layers.LayerError:
            raise AttachError(f"{tier}: {formats.MAP_REL}: doesn't compose across tiers") from None
    try:
        accepted = scan.load_accepted(store / scan.ACCEPT_FILE, reg, owner=tier)
    except scan.ScanError:
        raise AttachError(f"{tier}: {scan.ACCEPT_FILE}: can't be read as a tier's accepted "
                          f"matches") from None
    exclusions = audience_db.not_material(store)
    own = [p.relative_to(store).as_posix() for p in audience_db.store_files(tier, store, True)]
    own = [rel for rel in own
           if rel not in NOT_MATERIAL and not audience_db.excluded(exclusions, rel)]

    # 1. The records each layered file's own layer writes, by who added them.
    found = []                      # (holder, rel, line, list path, identifier)
    joins: dict[tuple, bool] = {}   # (rel, kind, place) of a record's identifier: attached?
    for rel in own:
        if Path(rel).suffix.lower() not in audience_db.YAML_SUFFIXES:
            continue
        holders = [t for t in rep.lower if (stores[t] / rel).is_file()]
        if not holders:
            continue
        fmt = formats.MAP_SCHEMA if rel == formats.MAP_REL else \
            formats.format_for(rel, schemas, mapped)
        if fmt is None:
            rep.unread.append(rel)
            continue
        docs = {t: _load(t, rel, stores[t] / rel) for t in [*holders, tier]}
        try:
            comp = layers.compose(docs, tier, reg, fmt)
        except layers.LayerError:
            raise AttachError(f"{tier}: {rel}: doesn't compose across tiers "
                              f"(run compose_layers for the detail)") from None
        rep.files.append(rel)
        records: list = []
        _records(docs[tier], comp.doc, (), (), fmt, comp, records)
        line_of = _lines_of(_text(store / rel))
        for holder, cpath, wpath, key, ident in records:
            place = layers.where(wpath + (key,))
            joins[(rel, "scalar", place)] = holder != tier
            if key == layers.ID:
                joins[(rel, "id", layers.where(wpath))] = holder != tier
            found.append((holder, rel, line_of.get(("scalar", place), 0), _list_path(cpath),
                          str(ident)))

    # 2. Where else the tier writes an attached identifier's words, as its material.
    wanted = {word_key(i) for h, _, _, _, i in found if h != tier and screened(i)}
    seen: dict[str, set] = {k: set() for k in wanted}
    rules = scan._rules(reg, tier) if wanted else []
    if wanted:
        _material(reg, tier, store, own, joins, seen)

    order = {t: n for n, t in enumerate(rep.lower)}
    for holder, rel, line, list_path, ident in found:
        if holder == tier:
            rep.added.append(Added(rel, line, list_path, ident))
            continue
        key = word_key(ident)
        reasons = sorted(seen.get(key, ()))
        if any(rx.search(denylist.nfc(ident)) for rx in rules):
            reasons.append(("term", "", 0))
        if grants.hyphen_edged(ident):
            reasons.append(("bound", "", 0))
        if ident.strip().startswith(grants.LEXEME):
            reasons.append(("lexeme", "", 0))
        released = any(key in accepted.get(g, ()) for g in (holder, *reg.tiers[holder].sees))
        rep.attached.append(Attached(holder, rel, line, list_path, ident, released,
                                     screened(ident), tuple(reasons)))
    rep.attached.sort(key=lambda a: (order[a.lower], a.rel, a.line, a.identifier))
    rep.added.sort(key=lambda a: (a.rel, a.line, a.identifier))
    return rep


def _material(reg: Register, tier: str, store: Path, own: list[str], joins: dict,
              seen: dict[str, set]) -> None:
    """Fill `seen` ({word key: {(reason code, file, line)}}) with every place the tier
    writes one of those keys as the whole of a value, key, comment or line of its
    material, other than as the identifier of a record that attaches."""
    me = reg.tiers[tier]
    fw = format_words.load()
    structure = {tier: audience_db.structure_fields(store)}
    term_files = {tier: {p.relative_to(store.resolve()).as_posix() for p in me.terms
                         if store.resolve() in p.parents}}

    def note(code: str, rel: str, line: int, text: str) -> None:
        k = word_key(text)
        if k in seen:
            seen[k].add((code, rel, line))

    for rel in own:
        text = _text(store / rel)
        if text is None:
            continue                # an image, audio or video file: no text to compare
        if Path(rel).suffix.lower() not in audience_db.YAML_SUFFIXES:
            if rel not in term_files[tier]:
                for n, line in enumerate(text.splitlines(), 1):
                    note("line", rel, n, line)
            continue
        doc = _load(tier, rel, store / rel)
        line_of = _lines_of(text)
        for n, c in yamlio.comments(text):
            note("comment", rel, n, c)

        def model(rel, place, kind, s, t, line=None):
            attached = joins.get((rel, kind, place))
            if attached is None:
                note("key" if kind == "key" else "value", rel, line or 0, s)
            elif not attached:
                note("added", rel, line or 0, s)

        audience_db._model_doc(rel, tier, doc, model,
                               lambda t, kind, p: line_of.get((kind, layers.where(p))),
                               fw, term_files, structure, audience_db._named_fields([doc]))
