#!/usr/bin/env python3
"""Check that a rendered site keeps to its audience (features/audience_site.feature).

Usage:
    python scripts/check_audience_site.py --register REG --audience T

For the tier the site belongs to, this is the general-build test of the consumers: the
tier is rendered as a single store and again as the register's audience, and every file
that differs is named. For an audience above it, the audience's site is rendered and every
file of a lower store the render wrote, changed or removed is named. Either way the
audience's site is rendered afresh, into its own store. Prints paths and counts, never a
page's text.

Exit 0: nothing differs. 1: a file differs, or the check couldn't run. 2: the general-build
test passed but a store of the register isn't on this machine, so it wasn't made with every
store present.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit import audience, audience_checks, guide_checks, guides, site, tiers  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--register", required=True)
    ap.add_argument("--audience", required=True)
    a = ap.parse_args(argv)
    reg = tiers.load(a.register)
    if reg.problems:
        for p in reg.problems:
            print(f"[ERROR] register: {p}", file=sys.stderr)
        return 1
    try:
        if audience.marked(audience.compose_view(reg, a.audience)) is None:
            rep = audience_checks.general_build(reg, a.audience)
            for rel in rep.differ:
                print(f"[DIFFERS] {rel}")
            for t in rep.absent:
                print(f"[ABSENT] {t}: store not on this machine")
            print(f"general-build test: {a.audience} rendered alone and as the register's "
                  f"audience, {rep.files} file(s) compared, {len(rep.differ)} differ")
            return 1 if rep.differ else 2 if rep.absent else 0
        changed = audience_checks.contained(reg, a.audience)
        for t, rel in changed:
            print(f"[OUTSIDE] {t}: {rel}")
        print(f"containment: {a.audience} rendered, {len(changed)} file(s) changed in the "
              f"stores below it")
        return 1 if changed else 0
    except (site.RenderError, audience.AudienceError, audience_checks.CheckError,
            guide_checks.CheckError, guides.GuideError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
