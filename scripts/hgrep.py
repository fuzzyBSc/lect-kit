#!/usr/bin/env python3
"""Search old sources for a word by its modern spelling. See lectkit/hgrep.py.

  python scripts/hgrep.py --paradigm examples/demo/japanese/paradigm いう examples/demo/japanese/corpus
  python scripts/hgrep.py --tiers jp-tiers.yaml --as jp-a -n こえ corpus/
  python scripts/hgrep.py --list-systems
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lectkit.hgrep import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
