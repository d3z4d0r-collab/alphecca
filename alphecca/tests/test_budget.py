"""Budget- und Dialektregeln: die Teile, die bei fremden Backends still kaputtgehen."""
from __future__ import annotations

import unittest

from alphecca import budget, registry


class BudgetTest(unittest.TestCase):
    def test_winziges_fenster_ohne_werkzeuge(self):
        b = budget.budget_fuer(4096)
        self.assertEqual(b.werkzeuge, 0)
        self.assertEqual(b.memory_chars, 200)
        self.assertEqual(b.verlauf_turns, 2)
        self.assertIn("zu klein", b.hinweis)

    def test_unbekanntes_fenster_wird_konservativ(self):
        # None heißt: Backend verrät nichts. Dann wie 8k rechnen, nicht wie 128k.
        self.assertEqual(budget.budget_fuer(None).werkzeuge, 3)

    def test_stufen_wachsen_mit_dem_fenster(self):
        self.assertLessEqual(budget.budget_fuer(8192).werkzeuge, budget.budget_fuer(16384).werkzeuge)
        self.assertLessEqual(budget.budget_fuer(16384).werkzeuge, budget.budget_fuer(65536).werkzeuge)
        self.assertLessEqual(budget.budget_fuer(8192).memory_chars,
                             budget.budget_fuer(65536, "full").memory_chars)

    def test_grosses_fenster_mit_tier_deckel(self):
        # Kapazität vs. Kosten: das Fenster erlaubt viel, der Tier begrenzt trotzdem.
        self.assertEqual(budget.budget_fuer(65536, "slim").memory_chars, 600)
        self.assertEqual(budget.budget_fuer(65536, "full").memory_chars, 1600)

    def test_grosses_fenster_schuetzt_den_verlauf(self):
        b = budget.budget_fuer(65536, "full")
        self.assertGreaterEqual(b.verlauf_turns, 8)
        self.assertLessEqual(b.digest_chars, 8000)


class DialektTest(unittest.TestCase):
    def test_ohne_tools_keine_werkzeuge(self):
        d = budget.dialekt_fuer({"supports_tools": False}, lokal=True)
        self.assertTrue(d.get("werkzeuge_aus"))
        self.assertTrue(d["warnungen"])

    def test_ohne_system_rolle_wird_gefaltet(self):
        d = budget.dialekt_fuer({"supports_system_role": False}, lokal=False)
        self.assertTrue(d.get("system_falten"))

    def test_lokal_denkblock_aus(self):
        d = budget.dialekt_fuer({"supports_tools": True}, lokal=True)
        self.assertEqual(d["extra_body"]["chat_template_kwargs"], {"enable_thinking": False})

    def test_cloud_reasoning_nie_medium_als_erste_wahl(self):
        # Refuseless lehnt "medium" mit HTTP 400 ab — also low/none, wenn angeboten.
        d = budget.dialekt_fuer({"reasoning_effort_levels": ["low", "high", "max"]}, lokal=False)
        self.assertEqual(d["extra_body"]["reasoning_effort"], "low")

    def test_cloud_nimmt_sonst_die_erste_angebotene_stufe(self):
        d = budget.dialekt_fuer({"reasoning_effort_levels": ["none", "medium"]}, lokal=False)
        self.assertEqual(d["extra_body"]["reasoning_effort"], "none")

    def test_ohne_angaben_trotzdem_generation_sicher(self):
        # Kein /props, keine caps: der Denkblock bleibt aus, Reasoning fällt auf low.
        self.assertIn("enable_thinking", budget.dialekt_fuer({}, lokal=True)["extra_body"]["chat_template_kwargs"])
        self.assertEqual(budget.dialekt_fuer({}, lokal=False)["extra_body"]["reasoning_effort"], "low")


class RegistryTest(unittest.TestCase):
    """Prüft die AUSGELIEFERTE Datei, nicht was ALPHECCA_BACKENDS gerade zeigt.

    Erste Fassung nutzte registry.alle() und wurde rot, sobald die Umgebungsvariable auf eine
    andere Registry zeigte — ein Test, der von der Umgebung abhängt, ist kein Test.
    """

    def test_beispiel_datei_ist_gueltig(self):
        # Geprueft wird die ausgelieferte Vorlage, NICHT die private backends.json des Nutzers
        # (die darf fehlen, kaputt sein oder auf eine LAN-Adresse zeigen).
        from alphecca.registry import BEISPIEL_PFAD
        namen = registry.alle(BEISPIEL_PFAD)
        self.assertIn("lokal", namen)
        self.assertIn("cloud", namen)
        for alias in namen:
            e = registry.eintrag(alias, BEISPIEL_PFAD)
            self.assertTrue(e.get("base_url"))
            self.assertTrue(e.get("model"))

    def test_beispiel_default_zeigt_auf_vorhandenes_backend(self):
        from alphecca.registry import BEISPIEL_PFAD
        self.assertIn(registry.default(BEISPIEL_PFAD), registry.alle(BEISPIEL_PFAD))

    def test_unbekannter_alias_ist_leer(self):
        """Ohne eigene Konfiguration (CI!) darf der Test nicht in die Registry des Nutzers greifen."""
        from alphecca.registry import BEISPIEL_PFAD
        self.assertEqual(registry.eintrag("gibtsnicht", BEISPIEL_PFAD), {})


if __name__ == "__main__":
    unittest.main()
