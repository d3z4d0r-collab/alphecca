"""Plattform: Datenordner, Konsole, Beschreibbarkeit — die Dinge, die auf Windows anders sind.

Der Test setzt ALTAIR_HOME um und prüft, dass altair wirklich dort landet. Das ist der Punkt,
an dem ein Produkt typischerweise scheitert: es will neben das Programm schreiben, und das darf
es nach dem Entpacken nicht.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from altair import konsole, pfade


class PlattformTest(unittest.TestCase):
    def test_altair_home_gewinnt(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ALTAIR_HOME"] = tmp
            self.addCleanup(os.environ.pop, "ALTAIR_HOME", None)
            self.assertEqual(pfade.daten_ordner(), Path(tmp))
            self.assertEqual(pfade.db_pfad(), Path(tmp) / "altair.sqlite")
            self.assertTrue(pfade.beschreibbar())

    def test_ordner_wird_angelegt(self):
        with tempfile.TemporaryDirectory() as tmp:
            ziel = Path(tmp) / "unter" / "ordner"
            os.environ["ALTAIR_HOME"] = str(ziel)
            self.addCleanup(os.environ.pop, "ALTAIR_HOME", None)
            pfade.daten_ordner()
            self.assertTrue(ziel.is_dir())

    def test_ohne_override_kein_programmordner(self):
        os.environ.pop("ALTAIR_HOME", None)
        ordner = pfade.daten_ordner(erzeugen=False)
        # Entweder Projektordner (dort liegen schon Daten) oder ein Benutzerordner — nie /tmp.
        self.assertTrue(str(ordner).endswith("altair"))

    def test_konsole_stellt_um_ohne_zu_werfen(self):
        self.assertEqual(konsole.utf8(), "utf-8")
        stand = konsole.stand()
        self.assertIn("stdout_encoding", stand)
        self.assertIn("plattform", stand)


if __name__ == "__main__":
    unittest.main()
