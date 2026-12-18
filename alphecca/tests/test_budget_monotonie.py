"""Budget: mehr Fenster darf nie weniger erlauben.

Ein 65k-Backend bekam weniger Gedächtnis als ein 16k-Backend, weil der Tier-Deckel nur im
letzten Zweig griff. Solche Sprünge fallen jedem auf, der die Tabelle liest — und sie zerstören
genau die Zusage, mit der alphecca wirbt ("rechnet mit deinem Fenster").
"""
from __future__ import annotations

import unittest

from alphecca import budget

FENSTER = [2048, 4096, 7999, 8192, 16000, 24000, 32000, 65536, 131072, 262144]


class MonotonieTest(unittest.TestCase):
    def test_mehr_fenster_nie_weniger(self):
        for tier in ("slim", "full"):
            with self.subTest(tier=tier):
                vorher = None
                for n in FENSTER:
                    b = budget.budget_fuer(n, tier)
                    if vorher is not None:
                        self.assertGreaterEqual(b.memory_chars, vorher.memory_chars,
                                                f"Gedächtnis schrumpft von {vorher.n_ctx} auf {n}")
                        self.assertGreaterEqual(b.verlauf_turns, vorher.verlauf_turns)
                        self.assertGreaterEqual(b.werkzeuge, vorher.werkzeuge)
                        self.assertGreaterEqual(b.digest_chars, vorher.digest_chars)
                    vorher = b

    def test_tier_ist_kostendeckel(self):
        klein = budget.budget_fuer(65536, "slim")
        gross = budget.budget_fuer(65536, "full")
        self.assertLessEqual(klein.memory_chars, gross.memory_chars)
        self.assertLessEqual(klein.werkzeuge, gross.werkzeuge)

    def test_unbekanntes_fenster_wird_klein_gerechnet(self):
        b = budget.budget_fuer(None, "slim")
        self.assertEqual(b.n_ctx, 8192)
        self.assertLessEqual(b.werkzeuge, 3)

    def test_sehr_kleines_fenster_ohne_werkzeuge(self):
        b = budget.budget_fuer(4096, "slim")
        self.assertEqual(b.werkzeuge, 0)
        self.assertEqual(b.verlauf_turns, 2)


if __name__ == "__main__":
    unittest.main()
