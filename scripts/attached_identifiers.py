"""List the identifiers a tier writes only to attach to a record a lower tier holds.

Usage:
    python scripts/attached_identifiers.py --register REG --tier T [--yaml] [--out FILE]

Run inside the higher tier (knowledge/spec_classification.md, "A higher tier never
restates", "An attaching identifier is used, then released back"). Reads T's store and the
stores of the
tiers T sees, and lists the identifiers T's layers repeat to add to a lower record: the
candidates for T to release back, by lower tier. T's own added records are listed apart,
and so is an attached identifier whose words T also writes as content, with the reason.
With --yaml it prints only the proposed release, in the shape of
.lectkit/accepted_matches.yaml, for a person to read and add. It never writes a release.
--out may name a file under T's own .lectkit/reports/ folder or outside every store.

Exit 0: listed. 1: an error, which names a tier and a file and never content. 2: listed,
but a lower store isn't on this machine, so the lists are incomplete.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit import attached, formats, grants, scan, tiers  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--register", required=True)
    ap.add_argument("--tier", required=True)
    ap.add_argument("--yaml", action="store_true",
                    help="print only the proposed release, as an accepted-matches file")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--schemas", type=Path, default=formats.SCHEMA_DIR,
                    help="the directory of format schemas (default: the kit's own)")
    a = ap.parse_args(argv)
    reg = tiers.load(a.register)
    if reg.problems:
        for p in reg.problems:
            print(f"[ERROR] register: {p}", file=sys.stderr)
        return 1
    try:
        rep = attached.find(reg, a.tier, a.schemas)
    except attached.AttachError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    if a.out and not scan.report_path_allowed(reg, a.tier, a.out):
        print("[ERROR] a report goes under the tier's own .lectkit/reports/ folder or "
              "outside every store", file=sys.stderr)
        return 1
    for t in rep.absent:
        print(f"[ABSENT] {t}: store not on this machine; the lists are incomplete",
              file=sys.stderr)
    text = grants.dump(rep.proposed()) if a.yaml else "\n".join(rep.lines()) + "\n"
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 2 if rep.absent else 0


if __name__ == "__main__":
    sys.exit(main())
