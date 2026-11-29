#!/usr/bin/env python3
"""Screen a tier's finished pages for every higher tier on this machine.

Usage:
    python scripts/screen_site.py --register REG --tier L [--for T ...]

Everything under renderings/ in L's store is copied outside every store and screened as a
proposal is (knowledge/spec_classification.md, "Proposal scan"): each higher tier present
screens it in its own process against its own material and term registers, and only a
verdict crosses back. Prints, per higher tier, its outcome and, on a hold, the file and
line under renderings/, never the matched text. --for screens for the named tiers only;
the others are listed as not screened.

Exit 0: no match from every higher tier. 1: a hold. 2: a higher tier wasn't screened.
3: the screen couldn't run.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit import audience_checks  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--register", required=True, type=Path)
    ap.add_argument("--tier", required=True)
    ap.add_argument("--for", dest="only", action="append")
    a = ap.parse_args(argv)
    try:
        res = audience_checks.screen(a.register, a.tier, a.only)
    except audience_checks.CheckError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 3
    for v in res.verdicts:
        causes = ", ".join(f"{n} {k}" for k, n in v["causes"].items())
        print(f"[{v['outcome'].upper()}] screened for {v['screened_for']}"
              + (f": {len(v['locations'])} line(s) ({causes})" if v["locations"] else ""))
        for loc in v["locations"]:
            print(f"  {loc['rel']}:{loc['line']}: not allowed in {res.tier}")
    for t in res.gaps:
        print(f"[GAP] {t}: store not on this machine; not screened for it")
    for t in res.left_out:
        print(f"[LEFT OUT] {t}: not screened for it")
    print(f"{res.files} file(s) screened for {len(res.verdicts)} higher tier(s)")
    if res.held:
        return 1
    return 2 if res.gaps or res.left_out or not res.verdicts else 0


if __name__ == "__main__":
    sys.exit(main())
