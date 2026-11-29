#!/usr/bin/env python3
"""Build a store's database (knowledge/spec_build.md).

Usage:
    python scripts/build.py --store STORE [--tier ID]
    python scripts/build.py --register REG --audience T

The database is written to data/lect.db in the audience's store. Prints counts only.
Exit 1 on any error.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit import layers, pipeline, tiers  # noqa: E402
from lectkit.stages import STAGES  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--store", type=Path)
    ap.add_argument("--tier")
    ap.add_argument("--register")
    ap.add_argument("--audience")
    a = ap.parse_args(argv)
    if a.store and not a.register:
        reg, audience = pipeline.single_store(a.store, a.tier)
    elif a.register and a.audience and not a.store:
        reg, audience = tiers.load(a.register), a.audience
        if reg.problems:
            for p in reg.problems:
                print(f"[ERROR] register: {p}", file=sys.stderr)
            return 1
    else:
        print("[ERROR] give --store, or --register with --audience", file=sys.stderr)
        return 1
    try:
        rep = pipeline.build(reg, audience, STAGES)
    except (pipeline.BuildError, layers.LayerError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    print(f"[BUILT] {rep.audience} ({', '.join(rep.tiers)})")
    for name, rows in rep.stages:
        print(f"  {name}: {rows} row(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
