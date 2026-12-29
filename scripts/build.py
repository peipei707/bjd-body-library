#!/usr/bin/env python3
"""Compatibility wrapper: runs scripts/enrich_bodies.py and build_site.py."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "enrich_bodies.py")], check=True)
    subprocess.run([sys.executable, str(ROOT / "build_site.py")], check=True)


if __name__ == "__main__":
    main()
