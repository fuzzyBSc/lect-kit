#!/usr/bin/env python3
"""Render a store's pages from its database (knowledge/spec_build.md, "Rendering pages").

Usage:
    python scripts/render.py --store STORE [--page NAME]
    python scripts/render.py --register REG --audience T [--page NAME]

Pages are written under renderings/ in the store: the kit's own pages, and a page per
family of guides the store's render/guides.yaml names. Then the shell steps the store's
render/shell.yaml asks for run over the whole site (lectkit/shell.py). Prints file names and
counts only. Exit 1 on any error. Check the result with scripts/check_site.py.

With a register and an audience, the wording is composed across the stores the audience
reads and the pages go to the audience's own store (lectkit/audience.py). A build above
the tier the site belongs to marks every page with its audience and writes audience.json.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit import audience, guide_pages, shell, site  # noqa: E402
from lectkit.pages import PAGES  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    audience.add_arguments(ap)
    ap.add_argument("--page")
    a = ap.parse_args(argv)
    try:
        store = audience.store_for(a)
        rep = site.render(store, PAGES + guide_pages.pages(store), a.page)
        done = shell.apply(store)
    except (site.RenderError, audience.AudienceError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    for page, name in rep.written:
        print(f"[WROTE] {page}: {name}")
        if rep.more[page]:
            print(f"[WROTE] {page}: {len(rep.more[page])} further files")
        for key, n in sorted(rep.counts[page].items()):
            print(f"[COUNT] {page}: {key}: {n}")
    for page in rep.unwritten:
        print(f"[NOT WRITTEN] {page}: the store has nothing for it to show")
        for key, n in sorted(rep.counts[page].items()):
            print(f"[COUNT] {page}: {key}: {n}")
    for rel in rep.removed:
        print(f"[REMOVED] {rel}")
    for page in rep.skipped:
        print(f"[SKIPPED] {page}: the store has no wording for it")
    for step, what in done.did:
        print(f"[SHELL] {step}: {what}")
    for key, n in sorted(done.counts.items()):
        print(f"[COUNT] shell: {key}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
