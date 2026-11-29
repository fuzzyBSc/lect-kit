#!/usr/bin/env python3
"""Check a store's guides against its database (features/check_guides.feature).

Usage:
    python scripts/check_guides.py --store STORE [--sources]
    python scripts/check_guides.py --register REG --audience T [--sources]

Reads the store's guides, its .lectkit/guides.yaml and its built database, and writes
nothing. Prints one [ERROR] or [WARN] line per finding, naming a guide and a line and
never quoting text, then a line of counts. Where the configuration names constructed block
kinds, a [CONSTRUCTED] line before it says how many had every word placed, a word unplaced
or outside its lect, and a frame unresolved. With --sources it also prints, for each source
that guides cite and the database holds no unit of, how many citations name it. Exit 1 on
any error. With a register and an audience it reads the guides of every store the
audience reads, under their composed rules, against the audience's own database.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit import audience, guide_checks, guides  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    audience.add_arguments(ap)
    ap.add_argument("--sources", action="store_true")
    a = ap.parse_args(argv)
    try:
        rep = guide_checks.check(audience.store_for(a))
    except (guide_checks.CheckError, guides.GuideError, audience.AudienceError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    for f in rep.findings:
        print(f)
    if a.sources:
        for source, n in rep.unheld.most_common():
            print(f"[SOURCE] {source}: {n} citation(s) of a source the database doesn't hold")
    if rep.constructed:
        c = rep.constructed
        print(f"[CONSTRUCTED] {c['blocks']} block(s): {c['with every word placed']} with every "
              f"word placed, {c['with a word unplaced or outside its lect']} with a word unplaced "
              f"or outside its lect, {c['with a frame unresolved']} with a frame unresolved")
    errors = rep.count("ERROR")
    print(f"{rep.guides} guide(s), {rep.blocks} citing block(s), {errors} error(s), "
          f"{rep.count('WARN')} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
