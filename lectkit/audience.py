"""A consumer's view of the stores an audience reads (features/audience_site.feature).

Carries out knowledge/spec_build.md, "Consumers for an audience". A consumer takes one
store folder and reads its configuration and its guides there. For an audience that reads
several stores this module writes that folder, the view, at `data/view/` in the audience's
own store, which is never committed:

    render/**              every file; a YAML file a format claims is composed across the
                           stores, lowest first (lectkit/layers.py), so a higher tier adds
                           to the lower tier's wording
    .lectkit/guides.yaml   composed the same way
    guides/**              every guide of every store read; a guide several stores hold
                           is composed, each higher tier's additions at the end of the
                           section they name (lectkit/guide_layers.py)
    cards/**, media/**     the decks and the clips, and their manifests composed
    lectkit-view.json      the audience, its name, the tiers read and where their stores
                           are, the tier the site belongs to, and whether the pages are
                           marked

A file one store holds is copied byte for byte. A file several stores hold is composed
under its format, and a guide by its sections; any other file is an error, since nothing
says how the copies join.
The database and the renderings are not in the view: `db.home` sends a consumer given a
view to the audience's own store for both.

The site belongs to the lowest tier read that holds anything under render/. A build for
any other audience is above it, and its pages are marked (lectkit/shell.py).
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import yaml

from lectkit import db, formats, guide_layers, guides, layers, tiers, yamlio
from lectkit.tiers import Register

VIEW_REL = "data/view"
FOLDERS = ("render", guides.GUIDES_DIR, "cards", "media")
FILES = (".lectkit/guides.yaml",)
MANIFEST = "audience.json"


class AudienceError(ValueError):
    pass


def info(store: Path) -> dict | None:
    """What a view says of itself, or None for a store that is no view."""
    mark = Path(store) / db.VIEW_MARK
    return json.loads(mark.read_text(encoding="utf-8")) if mark.is_file() else None


def marked(store: Path) -> dict | None:
    """The view's description where its pages must say whose they are, else None."""
    i = info(store)
    return i if i and i["marked"] else None


def checkouts(store: Path) -> list[Path]:
    """The stores whose own history a consumer given `store` may read: the store itself,
    or for a view every store it was written from, lowest first. A view has no history."""
    i = info(store)
    return [Path(s) for s in i["stores"]] if i else [Path(store)]


def _held(sources: list[tuple[str, Path]]) -> dict[str, list[tuple[str, Path]]]:
    """{store-relative path: [(tier, file)], lowest tier first} for what a view holds."""
    held: dict[str, list[tuple[str, Path]]] = {}
    for tier, store in sources:
        found = [f for d in FOLDERS for f in sorted((store / d).rglob("*")) if f.is_file()]
        found += [store / rel for rel in FILES if (store / rel).is_file()]
        for f in found:
            held.setdefault(f.relative_to(store).as_posix(), []).append((tier, f))
    return held


def _format_map(reg: Register, audience: str, sources: list[tuple[str, Path]],
                schemas: dict[str, formats.Schema]) -> dict[str, formats.Schema]:
    try:
        maps = {t: yamlio.load_file(s / formats.MAP_REL) for t, s in sources
                if (s / formats.MAP_REL).is_file()}
        if not maps:
            return {}
        return formats.resolve_map(
            layers.compose(maps, audience, reg, formats.MAP_SCHEMA).doc, schemas)
    except (formats.FormatError, layers.LayerError, yamlio.YamlError) as e:
        raise AudienceError(f"{formats.MAP_REL}: {e}") from None


def _heading(sources: list[tuple[str, Path]]) -> list:
    """What opens a section of a guide, from the lowest store that says."""
    for tier, store in sources:
        f = store / FILES[0]
        try:
            conf = yamlio.load_file(f) if f.is_file() else None
        except yamlio.YamlError:
            raise AudienceError(f"{FILES[0]}: {tier}'s copy is not valid YAML") from None
        if isinstance(conf, dict) and conf.get("sections"):
            return guide_layers.heading_rules(conf["sections"], FILES[0])
    return []


def _contents(reg: Register, audience: str, sources: list[tuple[str, Path]]) -> dict[str, bytes | Path]:
    """{path in the view: its bytes, or the one file it is a copy of}."""
    out: dict[str, bytes | Path] = {}
    schemas = formats.load_schemas()
    mapped = _format_map(reg, audience, sources, schemas)
    try:
        heading = _heading(sources)
    except guides.GuideError as e:
        raise AudienceError(str(e)) from None
    for rel, holders in sorted(_held(sources).items()):
        if len(holders) == 1:
            out[rel] = holders[0][1]
            continue
        if rel.startswith(guides.GUIDES_DIR + "/") and rel.endswith(".md"):
            try:
                out[rel] = guide_layers.compose(
                    [(t, f.read_text(encoding="utf-8-sig")) for t, f in holders],
                    guide_layers.heading_for(heading, rel), rel).encode("utf-8")
            except guides.GuideError as e:
                raise AudienceError(str(e)) from None
            continue
        try:
            fmt = formats.format_for(rel, schemas, mapped) if rel.endswith(".yaml") else None
            if fmt is None:
                raise AudienceError(f"{rel}: held by several stores "
                                    f"({', '.join(t for t, _ in holders)}), and no format says "
                                    f"how they compose")
            doc = layers.compose({t: yamlio.load_file(f) for t, f in holders}, audience,
                                 reg, fmt).doc
        except (formats.FormatError, layers.LayerError) as e:
            raise AudienceError(f"{rel}: {e}") from None
        except yamlio.YamlError:
            raise AudienceError(f"{rel}: a store's copy is not valid YAML") from None
        out[rel] = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True).encode("utf-8")
    return out


def compose_view(reg: Register, audience: str) -> Path:
    """Write the audience's view and return its folder, to hand a consumer as its store."""
    try:
        order = layers.order(reg, audience)
    except layers.LayerError as e:
        raise AudienceError(str(e)) from None
    absent = [t for t in order if reg.tiers[t].store_path is None
              or not reg.tiers[t].store_path.is_dir()]
    if absent:
        raise AudienceError(f"stores not on this machine: {', '.join(absent)}")
    sources = [(t, reg.tiers[t].store_path) for t in order]
    files = _contents(reg, audience, sources)
    site = next((t for t, s in sources if any(f.is_file() for f in (s / "render").rglob("*"))), None)
    files[db.VIEW_MARK] = (json.dumps({
        "audience": audience, "name": reg.tiers[audience].name, "tiers": order, "site": site,
        "stores": [str(s) for _, s in sources],
        "marked": site is not None and site != audience}, ensure_ascii=False, indent=1)
        + "\n").encode("utf-8")
    view = reg.tiers[audience].store_path / VIEW_REL
    view.mkdir(parents=True, exist_ok=True)
    for f in sorted(view.rglob("*"), reverse=True):     # what an earlier view held and this one doesn't
        if f.is_file() and f.relative_to(view).as_posix() not in files:
            f.unlink()
        elif f.is_dir() and not any(f.iterdir()):
            f.rmdir()
    for rel, data in files.items():
        f = view / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, Path):          # a copy keeps its file's time, so it is made once
            was, now = (f.stat() if f.is_file() else None), data.stat()
            if was is None or (was.st_size, was.st_mtime_ns) != (now.st_size, now.st_mtime_ns):
                shutil.copy2(data, f)
        elif not f.is_file() or f.read_bytes() != data:
            f.write_bytes(data)
    return view


def add_arguments(ap: argparse.ArgumentParser) -> None:
    """The three options every consumer command takes: a store, or a register and an audience."""
    ap.add_argument("--store", type=Path)
    ap.add_argument("--register")
    ap.add_argument("--audience")


def store_for(a: argparse.Namespace) -> Path:
    """The folder a consumer reads: the store given, or the view of the audience given."""
    if a.store and not a.register and not a.audience:
        return a.store
    if a.register and a.audience and not a.store:
        reg = tiers.load(a.register)
        if reg.problems:
            raise AudienceError(f"register: {'; '.join(reg.problems)}")
        return compose_view(reg, a.audience)
    raise AudienceError("give --store, or --register with --audience")
