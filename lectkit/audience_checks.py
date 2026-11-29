"""Three checks that a site keeps to its audience (features/audience_site.feature).

Carries out the consumer side of knowledge/spec_classification.md, "Builds are per
audience" and "Checking outputs for leaks":

    general_build   the tier the site belongs to, rendered as a single store and again as
                    the register's audience, must give the same files
    contained       a higher audience's render changes no file in a store below it
    screen          the open tier's finished pages, screened for each higher tier present
                    by the proposal scan (lectkit/proposal.py), one process per tier

Each reports paths and counts, never a page's text.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from lectkit import audience, audience_db, layers, proposal, site, tiers
from lectkit.tiers import Register

Render = Callable[[Path], object]
SKIP_DIRS = (".git", "__pycache__")


class CheckError(ValueError):
    pass


def full_render(store: Path) -> None:
    """Every page of the store and the shell around them, as scripts/render.py does it."""
    from lectkit import guide_pages, shell
    from lectkit.pages import PAGES
    site.render(store, PAGES + guide_pages.pages(store))
    shell.apply(store)


def hashes(root: Path) -> dict[str, str]:
    """{path: digest of its bytes} for every file under a folder."""
    return {f.relative_to(root).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(Path(root).rglob("*")) if f.is_file()}


def _absent(reg: Register, among: list[str]) -> list[str]:
    return [t for t in among if reg.tiers[t].store_path is None
            or not reg.tiers[t].store_path.is_dir()]


@dataclass
class GeneralBuild:
    files: int = 0
    differ: list[str] = field(default_factory=list)     # paths under renderings/
    absent: list[str] = field(default_factory=list)     # tiers whose store wasn't there


def general_build(reg: Register, tier: str, render: Render = full_render) -> GeneralBuild:
    """Render `tier` as a single store, then as the register's audience, and compare."""
    view = audience.compose_view(reg, tier)
    if audience.marked(view):
        raise CheckError(f"{tier} is above the tier its site belongs to "
                         f"({audience.info(view)['site']}); the test is that tier's")
    store = reg.tiers[tier].store_path
    out = store / site.OUT_REL
    render(store)
    alone = hashes(out)
    render(view)
    among = hashes(out)
    return GeneralBuild(files=len(among), absent=_absent(reg, list(reg.tiers)),
                        differ=sorted(k for k in set(alone) | set(among)
                                      if alone.get(k) != among.get(k)))


def _state(store: Path) -> dict[str, tuple[int, int]]:
    """{path: (size, time last written)} for every file of a store, outside git's folder
    and Python's caches."""
    out = {}
    for root, dirs, files in os.walk(store):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            s = (Path(root) / name).stat()
            out[(Path(root) / name).relative_to(store).as_posix()] = (s.st_size, s.st_mtime_ns)
    return out


def contained(reg: Register, tier: str, render: Render = full_render) -> list[tuple[str, str]]:
    """Render audience `tier` and return (tier, path) for every file of a store below it
    that the render wrote, changed or removed."""
    view = audience.compose_view(reg, tier)
    below = [t for t in layers.order(reg, tier) if t != tier]
    before = {t: _state(reg.tiers[t].store_path) for t in below}
    render(view)
    out = []
    for t in below:
        after = _state(reg.tiers[t].store_path)
        out += [(t, k) for k in sorted(set(before[t]) | set(after))
                if before[t].get(k) != after.get(k)]
    return out


@dataclass
class Screen:
    tier: str
    files: int = 0
    verdicts: list[dict] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)        # higher tiers whose store is absent
    left_out: list[str] = field(default_factory=list)    # higher tiers the caller left out

    @property
    def held(self) -> bool:
        return any(v["outcome"] == "hold" for v in self.verdicts)


def screen(register_path: Path, low: str, only: list[str] | None = None) -> Screen:
    """Screen `low`'s renderings for every higher tier present, or those of `only`."""
    reg = tiers.load(register_path)
    if reg.problems:
        raise CheckError("the register has problems; run check_tier_register")
    if low not in reg.tiers:
        raise CheckError(f"unknown tier {low!r}")
    out = reg.tiers[low].store_path / site.OUT_REL
    if not out.is_dir() or not any(f.is_file() for f in out.rglob("*")):
        raise CheckError("nothing is rendered yet")
    res = Screen(tier=low)
    with tempfile.TemporaryDirectory(prefix="lectkit-pages-") as d:
        export = Path(d) / "tree"                 # a copy outside every store, as a proposal is
        shutil.copytree(out, export)
        held = hashes(export)
        res.files = len(held)
        tree = hashlib.sha256("".join(f"{k}\0{v}\n" for k, v in held.items()).encode()).hexdigest()
        (export / proposal.PATHS_REL).write_text("".join(f"{p}\n" for p in held), encoding="utf-8")
        paths = {*held, proposal.PATHS_REL}       # file names are published too
        for t in proposal.higher_tiers(reg, low):
            ts = reg.tiers[t].store_path
            if only is not None and t not in only:
                res.left_out.append(t)
                continue
            if ts is None or not ts.is_dir() or tiers.git_remotes(ts) is None:
                res.gaps.append(t)
                continue
            before = audience_db.store_digest(t, ts, skip_kit=True)
            r = subprocess.run(
                [sys.executable, "-E", str(proposal.SCREENER), "--register", str(register_path),
                 "--tier", t, "--lower", low, "--export", str(export), "--tree", tree],
                capture_output=True, text=True)
            if r.returncode != 0:
                raise CheckError(f"{t}: the screen couldn't run")
            try:
                res.verdicts.append(proposal.accept_verdict(r.stdout, t, tree, paths,
                                                            set(reg.tiers)))
            except proposal.ProposalError as e:
                raise CheckError(str(e)) from None
            if audience_db.store_digest(t, ts, skip_kit=True) != before:
                raise CheckError(f"{t}: the store changed while it was screening; run again")
    return res
