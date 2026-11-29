"""Record a person's review of a scan finding, so it stays cleared while the entry doesn't change.

Usage, inside the higher tier:
    python scripts/review_finding.py --register REG --db FILE --id ID --reason TEXT --by human:NAME

--id may be given more than once, to record several reviews from one scan with one reason
and one reviewer. Every id is checked before anything is written: if one can't be
recorded, none is. (A recorded review changes the tier's store, so the database has to be
built again before the next call.)

An allowed use (scan_tiers.py --uses) may also be recorded as read by an agent acting for
the tier whose register allows it: --by agent:NAME.

ID is the finding id scan_tiers.py prints. The review is saved in the store of each tier
whose material the finding matched, in .lectkit/reviewed_findings.yaml, so every scanner
above that tier honours it. It is keyed on the lower entry's exact text and the hidden
items it matched (knowledge/spec_classification.md, "Cross-tier scan"). If the
entry or what it matches changes, the finding comes back for review. Exit 0 when recorded,
3 when one couldn't be.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit import audience_db, scan, tiers  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--register", required=True)
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--id", required=True, action="append", dest="ids")
    ap.add_argument("--reason", required=True)
    ap.add_argument("--by", required=True)
    a = ap.parse_args(argv)
    reg = tiers.load(a.register)
    if reg.problems:
        print("[ERROR] the register has problems", file=sys.stderr)
        return 3
    try:
        with audience_db.AudienceDB(a.db) as db:
            rep = scan.scan(db, reg)
        todo = []
        for fid in dict.fromkeys(a.ids):
            hits = [f for f in rep.findings if f.id == fid]
            if not hits:
                print(f"[ERROR] no current finding has id {fid}; scan again", file=sys.stderr)
                return 3
            if len(hits) > 1:
                print(f"[ERROR] more than one finding has id {fid}; review can't tell them apart",
                      file=sys.stderr)
                return 3
            if hits[0].reviewed:
                print(f"[NOTE] {fid} is already reviewed")
            else:
                scan.check_review(hits[0], a.reason, a.by)
                todo.append(hits[0])
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for f in todo:
            scan.record_review(reg, f, a.reason, a.by, at, scanning=db.audience)
    except (scan.ScanError, audience_db.BuildError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 3
    for f in todo:
        print(f"[REVIEWED] {f.id} {f.tier}: {f.rel}:{f.line}, recorded for "
              f"{', '.join(sorted({t for t, _ in f.items}))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
