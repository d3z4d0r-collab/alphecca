"""Vor dem Ausrollen: die Dinge, die ein Fremder als Erstes erwischt.

Drei Fehler, die ein Repository in Sekunden verbrannt hätten:
1. Ein `git add .` lädt backends.json, alphecca.sqlite und bilder/ mit hoch — also `.gitignore`.
2. Ohne LICENSE darf niemand den Code benutzen, egal wie gut er ist.
3. Auf einem alten Interpreter (3.8) soll eine klare Meldung kommen, kein Traceback.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

import alphecca
from alphecca import konsole, paket

ROOT = Path(__file__).resolve().parent.parent.parent


class AuslieferungTest(unittest.TestCase):
    def test_gitignore_schuetzt_daten(self):
        datei = ROOT / ".gitignore"
        self.assertTrue(datei.is_file(), ".gitignore fehlt — git add . würde Daten hochladen")
        text = datei.read_text(encoding="utf-8")
        for eintrag in ("backends.json", "keys.json", "*.sqlite", "bilder/", "__pycache__"):
            self.assertIn(eintrag, text, f".gitignore deckt {eintrag} nicht ab")

    def test_lizenz_vorhanden(self):
        datei = ROOT / "LICENSE"
        self.assertTrue(datei.is_file(), "ohne LICENSE darf niemand den Code nutzen")
        text = datei.read_text(encoding="utf-8").lower()
        self.assertIn("mit license", text)
        self.assertIn("permission is hereby granted", text)

    def test_paketdatei_nennt_python_und_lizenz(self):
        datei = ROOT / "pyproject.toml"
        self.assertTrue(datei.is_file())
        text = datei.read_text(encoding="utf-8")
        self.assertIn('requires-python = ">=3.11"', text)
        self.assertIn("MIT", text)
        self.assertIn("alphecca = \"alphecca.__main__:main\"", text)

    def test_readme_beispielausgabe_nennt_aktuellen_stand(self):
        """Die Beispielausgabe des Paketbaus muss den Code-Stand zeigen, nicht 1.0.1.

        Die Versionsnummer steht in der README an drei Stellen (Plattform-Absatz,
        `## Stand`, Beispielausgabe); #48/#49 zogen zwei davon nach, die Beispielzeile
        blieb auf 1.0.1 stehen. Geprüft werden Version und Dateizahl — die KB-Größe
        hängt vom Build ab und bleibt ungeprüft.
        """
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        treffer = re.findall(r"\[OK\] (alphecca-(\S+)\.zip) — (\d+) Dateien", text)
        self.assertEqual(len(treffer), 1,
                         f"README: genau eine Beispielausgabe erwartet, gefunden {len(treffer)}")
        name, version, anzahl = treffer[0]
        self.assertEqual(version, alphecca.__version__,
                         f"README zeigt {name}, Code steht auf {alphecca.__version__}")
        self.assertEqual(int(anzahl), len(paket.dateien()),
                         "README nennt eine andere Dateizahl als der Paketbau")


class PythonVersionTest(unittest.TestCase):
    def test_zu_alt_wird_abgefangen(self):
        ok, meldung = konsole.python_ok((3, 8, 10))
        self.assertFalse(ok)
        self.assertIn("3.11", meldung)
        self.assertIn("3.8", meldung)

    def test_aktuell_ist_ok(self):
        ok, _ = konsole.python_ok((3, 11, 0))
        self.assertTrue(ok)
        self.assertTrue(konsole.python_ok()[0])          # der laufende Interpreter


if __name__ == "__main__":
    unittest.main()
