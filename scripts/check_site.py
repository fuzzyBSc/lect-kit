#!/usr/bin/env python3
"""Check a store's rendered site (knowledge/spec_build.md, "Checking the site").

Usage:
    python scripts/check_site.py --store STORE
    python scripts/check_site.py --register REG --audience T

Reads renderings/ and the `checks` section of render/site.yaml, and holds the chapters'
sentence builders to the store's syllabus (lectkit/builder_checks.py), and the marks on the
words of the lect to the model (lectkit/words.py); checks that a page with sound says the
sound is synthesised and publishes no recording (lectkit/sound.py), and that every marked
form survives braille and back (lectkit/braille.py); and, where the store has a media
manifest or a database, that every audio file on the site is one the manifest allows
this audience (lectkit/media.py). Prints a line per
finding, naming a file and what was found, never the page's text. Exit 1 on any error.
With a register and an audience it checks the audience's own renderings under the composed
configuration, and that the pages say whose they are (lectkit/audience.py).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit import (audience, braille, builder_checks, db, media, site, site_checks,  # noqa: E402
                     sound, words)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    audience.add_arguments(ap)
    a = ap.parse_args(argv)
    try:
        store = audience.store_for(a)
        rep = site_checks.check(store)
        rep.findings += builder_checks.check(store)
        rep.findings += words.check(store)
        rep.findings += sound.check(store)
        rep.findings += braille.check(store)
        if (store / media.MANIFEST_REL).is_file() or db.live_path(store).is_file():
            rep.findings += media.check(store)
    except (site.RenderError, audience.AudienceError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1
    for f in rep.findings:
        print(f)
    print(f"{rep.pages} page(s), {rep.count('ERROR')} error(s), {rep.count('WARN')} warning(s)")
    return 1 if rep.count("ERROR") else 0


if __name__ == "__main__":
    sys.exit(main())
