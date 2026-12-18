#!/usr/bin/env python3
"""alphecca — Einstiegspunkt. Die Befehle leben in alphecca/cli.py.

  alphecca                        Chat (mit Assistent beim ersten Start)
  alphecca "Sag nur: ok"          ein Turn
  alphecca memory list            was es sich gemerkt hat
  alphecca --help                 Übersicht

Altformen bleiben gültig: python -m alphecca --backend cloud "Frage".
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from alphecca import cli                                            # noqa: E402


def main() -> int:
    return cli.main()


if __name__ == "__main__":
    raise SystemExit(main())
