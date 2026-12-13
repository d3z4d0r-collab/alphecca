#!/usr/bin/env python3
"""altair — Einstiegspunkt. Die Befehle leben in altair/cli.py.

  altair                        Chat (mit Assistent beim ersten Start)
  altair "Sag nur: ok"          ein Turn
  altair memory list            was es sich gemerkt hat
  altair --help                 Übersicht

Altformen bleiben gültig: python -m altair --backend cloud "Frage".
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from altair import cli                                            # noqa: E402


def main() -> int:
    return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
