"""Umzug altair → alphecca: was `notes-1.0.0.md` verspricht, muss auch stimmen.

Das Versprechen lautet: „Daten ziehen automatisch um: alter Datenordner `altair` → `alphecca`,
`altair.sqlite` → `alphecca.sqlite` (einmalig, beim ersten Start; nichts wird gelöscht)" und
„Alte Umgebungsvariablen gelten weiter". Beides lief bisher in keinem Test — der Pfad trifft
Nutzerdaten, ein Fehler dort wäre erst nach dem Update aufgefallen.

Nachgestellt wird der echte Erststart: alter Ordner samt Datenbank und Konfiguration anlegen,
dann `daten_ordner()`/`db_pfad()` aufrufen und den Inhalt Byte für Byte vergleichen.
"""
from __future__ import annotations

import importlib
import os
import tempfile
import unittest
from pathlib import Path

from alphecca import pfade

PROGRAMM_HAT_DATEN = (pfade.PROGRAMM / "alphecca.sqlite").exists() or (
    pfade.PROGRAMM / "altair.sqlite").exists()


class UmzugTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.xdg = Path(self._tmp.name)
        self.addCleanup(os.environ.pop, "ALPHECCA_HOME", None)
        os.environ.pop("ALPHECCA_HOME", None)
        self._alt_env = os.environ.get("XDG_DATA_HOME")
        self._alt_appdata = os.environ.get("LOCALAPPDATA")
        os.environ["XDG_DATA_HOME"] = str(self.xdg)
        os.environ["LOCALAPPDATA"] = str(self.xdg)   # Windows liest LOCALAPPDATA, Linux XDG_DATA_HOME
        self.addCleanup(self._xdg_zurueck)

    def _xdg_zurueck(self):
        for name, alt in (("XDG_DATA_HOME", self._alt_env), ("LOCALAPPDATA", self._alt_appdata)):
            if alt is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = alt

    def _alter_ordner(self) -> Path:
        alt = self.xdg / "altair"
        (alt / "bilder").mkdir(parents=True)
        (alt / "altair.sqlite").write_bytes(b"SQLite format 3\x00alte Daten")
        (alt / "backends.json").write_text('{"backends": [{"name": "alt"}]}', encoding="utf-8")
        (alt / "keys.json").write_text('{"k": "v"}', encoding="utf-8")
        (alt / "bilder" / "bild.png").write_bytes(b"\x89PNG-alte Datei")
        return alt

    @unittest.skipIf(PROGRAMM_HAT_DATEN, "Projektordner enthält Daten, Standardpfad greift nicht")
    def test_alter_datenordner_wandert(self):
        alt = self._alter_ordner()
        ziel = pfade.daten_ordner()
        self.assertEqual(ziel, self.xdg / "alphecca")
        self.assertFalse(alt.exists(), "alter Ordner muss weg sein (umbenannt, nicht kopiert)")
        for name, inhalt in (("backends.json", b'{"backends": [{"name": "alt"}]}'),
                             ("keys.json", b'{"k": "v"}'),
                             ("bilder/bild.png", b"\x89PNG-alte Datei")):
            self.assertEqual((ziel / name).read_bytes(), inhalt, name)

    @unittest.skipIf(PROGRAMM_HAT_DATEN, "Projektordner enthält Daten, Standardpfad greift nicht")
    def test_alte_datenbank_wandert(self):
        self._alter_ordner()
        pfade.daten_ordner()                                   # Ordner umziehen
        db = pfade.db_pfad()
        self.assertEqual(db, self.xdg / "alphecca" / "alphecca.sqlite")
        self.assertEqual(db.read_bytes(), b"SQLite format 3\x00alte Daten")
        self.assertFalse((self.xdg / "alphecca" / "altair.sqlite").exists())

    @unittest.skipIf(PROGRAMM_HAT_DATEN, "Projektordner enthält Daten, Standardpfad greift nicht")
    def test_neue_daten_bleiben_stehen(self):
        """Liegt schon eine alphecca-Datenbank da, wird nichts überschrieben oder verschoben."""
        neu = self.xdg / "alphecca"
        neu.mkdir()
        (neu / "alphecca.sqlite").write_bytes(b"neue Daten")
        alt = self._alter_ordner()
        self.assertEqual(pfade.db_pfad(), neu / "alphecca.sqlite")
        self.assertEqual((neu / "alphecca.sqlite").read_bytes(), b"neue Daten")
        self.assertTrue((alt / "altair.sqlite").exists(), "alte Datei bleibt unangetastet liegen")

    def test_alte_umgebungsvariablen_gelten_weiter(self):
        """ALTAIR_HOME gilt, solange ALPHECCA_HOME nicht gesetzt ist — ohne Umbenennung im Dateisystem."""
        import alphecca
        self.addCleanup(os.environ.pop, "ALTAIR_HOME", None)
        self.addCleanup(os.environ.pop, "ALPHECCA_HOME", None)
        os.environ["ALTAIR_HOME"] = str(self.xdg / "von-altair")
        os.environ.pop("ALPHECCA_HOME", None)
        importlib.reload(alphecca)
        self.assertEqual(os.environ.get("ALPHECCA_HOME"), str(self.xdg / "von-altair"))

    def test_neue_variable_gewinnt(self):
        import alphecca
        self.addCleanup(os.environ.pop, "ALTAIR_HOME", None)
        self.addCleanup(os.environ.pop, "ALPHECCA_HOME", None)
        os.environ["ALTAIR_HOME"] = str(self.xdg / "alt")
        os.environ["ALPHECCA_HOME"] = str(self.xdg / "neu")
        importlib.reload(alphecca)
        self.assertEqual(os.environ.get("ALPHECCA_HOME"), str(self.xdg / "neu"))


if __name__ == "__main__":
    unittest.main()