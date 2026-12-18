"""Erststart-Assistent und Paketprüfung: keine fremde Adresse, kein fremder Key im Paket.

Bewiesen wird:
1. Der Assistent schreibt eine gültige backends.json in den Datenordner (nicht neben das
   Programm) und legt den Key NICHT dort ab, sondern in keys.json.
2. Die Paketprüfung erkennt eine private IP und bricht ab — ein Paket, das nur so aussieht,
   als wäre es sauber, ist keins.
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from alphecca import paket, pfade, registry


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "daten"
        os.environ["ALPHECCA_HOME"] = str(self.home)
        # Zusaetzliche Absicherung: selbst wenn die HOME-Logik mal kippt, zeigt ALPHECCA_BACKENDS
        # ins Temp-Verzeichnis. Ein Testlauf hat die echte backends.json auf dem Rig mit
        # Testeintraegen gefuellt — das darf sich nicht wiederholen.
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        for name in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS"):
            self.addCleanup(os.environ.pop, name, None)

    def _konfig(self) -> Path:
        return pfade.config_pfad()

    def test_lokal_schreibt_eintrag_ohne_key(self):
        from alphecca import setup
        rc = setup.main(["--lokal", "--name", "testlokal",
                         "--url", "http://127.0.0.1:1/v1", "--model", "m1"])
        self.assertEqual(rc, 0)
        ziel = self._konfig()
        self.assertTrue(ziel.exists())
        self.assertEqual(ziel.parent, self.home)          # im Datenordner, nicht im Programm
        daten = json.loads(ziel.read_text(encoding="utf-8"))
        self.assertEqual(daten["default"], "testlokal")
        self.assertEqual(daten["backends"]["testlokal"]["model"], "m1")
        self.assertEqual(daten["backends"]["testlokal"]["api_key"], "not-needed")

    def test_cloud_legt_key_ausserhalb_der_backends_json_ab(self):
        from alphecca import setup
        rc = setup.main(["--cloud", "--preset", "eigene", "--name", "testcloud",
                         "--url", "http://127.0.0.1:1/v1", "--model", "m2",
                         "--key", "sk-testschluessel-123456"])
        self.assertEqual(rc, 0)
        roh = self._konfig().read_text(encoding="utf-8")
        self.assertNotIn("sk-testschluessel-123456", roh)          # Key steht NICHT drin
        e = json.loads(roh)["backends"]["testcloud"]
        self.assertTrue(e["api_key"].startswith("config:"))        # nur der Verweis
        abgelegt = json.loads(pfade.keys_pfad().read_text(encoding="utf-8"))
        self.assertEqual(abgelegt["testcloud-key"], "sk-testschluessel-123456")
        self.assertEqual(registry.api_key(e), "sk-testschluessel-123456")

    def test_key_ueber_umgebungsvariable(self):
        from alphecca import setup
        rc = setup.main(["--cloud", "--preset", "eigene", "--name", "testenv",
                         "--url", "http://127.0.0.1:1/v1", "--model", "m3",
                         "--key-env", "MEIN_KEY"])
        self.assertEqual(rc, 0)
        e = json.loads(self._konfig().read_text(encoding="utf-8"))["backends"]["testenv"]
        self.assertEqual(e["api_key"], "env:MEIN_KEY")
        os.environ["MEIN_KEY"] = "abc"
        self.addCleanup(os.environ.pop, "MEIN_KEY", None)
        self.assertEqual(registry.api_key(e), "abc")
        # nichts wurde in keys.json geschrieben
        self.assertFalse(pfade.keys_pfad().exists())

    def test_bestehende_eintraege_bleiben(self):
        from alphecca import setup
        setup.main(["--lokal", "--name", "eins", "--url", "http://127.0.0.1:1/v1", "--model", "a"])
        setup.main(["--lokal", "--name", "zwei", "--url", "http://127.0.0.1:1/v1", "--model", "b"])
        daten = json.loads(self._konfig().read_text(encoding="utf-8"))
        self.assertEqual(sorted(daten["backends"]), ["eins", "zwei"])
        self.assertEqual(daten["default"], "zwei")


class PaketTest(unittest.TestCase):
    def test_whitelist_enthaelt_keine_privatdateien(self):
        namen = [p.relative_to(paket.ROOT).as_posix() for p in paket.dateien()]
        for verboten in ("backends.json", "alphecca.sqlite", "lan_backends.json", "keys.json"):
            self.assertNotIn(verboten, namen)
        self.assertIn("alphecca/chat.py", namen)
        self.assertIn("backends.example.json", namen)

    def test_privat_ip_wird_erkannt(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "boese.md"
            # Adresse zusammensetzen: die Testdatei selbst darf kein IP-Muster enthalten,
            # sonst schlägt die Paketprüfung auf ihr eigenes Testmaterial an.
            ip = ".".join(["10", "1", "2", "3"])
            probe.write_text(f"Backend: http://{ip}:1234/v1", encoding="utf-8")
            sauber, befunde = paket.pruefen([probe])
            self.assertFalse(sauber)
            self.assertTrue(any("LAN-IP" in b for b in befunde), befunde)

    def test_schluessel_muster_wird_erkannt(self):
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "key.py"
            probe.write_text('KEY = "' + "sk-" + "a" * 24 + '"', encoding="utf-8")
            sauber, _ = paket.pruefen([probe])
            self.assertFalse(sauber)

    def test_literaler_schluessel_wird_erkannt(self):
        """Genau die Form, die ein durchgesickerter TAMS-Token hätte."""
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "cfg.py"
            probe.write_text('api_key = "' + "a1b2c3d4e5" * 4 + '"', encoding="utf-8")
            sauber, befunde = paket.pruefen([probe])
            self.assertFalse(sauber)
            self.assertTrue(any("literaler" in b for b in befunde), befunde)

    def test_ausgelieferte_dateien_sind_sauber(self):
        sauber, befunde = paket.pruefen()
        self.assertTrue(sauber, "Paket enthält Privates: " + "; ".join(befunde[:5]))

    def test_trufflehog_auswertung(self):
        zeile = ('{"DetectorName":"AWS","Verified":false,"SourceMetadata":'
                 '{"Data":{"Filesystem":{"file":"alphecca/x.py"}}}}')
        befunde = paket.trufflehog_auswerten(zeile + "\nkein json\n")
        self.assertEqual(befunde, ["alphecca/x.py: AWS (unverifiziert)"])

    def test_bilder_link_ist_tams_nicht_die_hauptseite(self):
        from alphecca import links
        self.assertEqual(links.bilder_link(), "https://tams.tensor.art/")
        self.assertNotIn("tensorart.art", links.bilder_link())

    def test_affiliate_platzhalter_gewinnt_sobald_gesetzt(self):
        from alphecca import links
        alt = links.AFFILIATE
        self.addCleanup(setattr, links, "AFFILIATE", alt)
        links.AFFILIATE = "https://example.org/ref/abc"
        self.assertEqual(links.bilder_link(), "https://example.org/ref/abc")

    def test_ohne_trufflehog_wird_uebersprungen(self):
        os.environ["ALPHECCA_TRUFFLEHOG"] = "/gibt/es/nicht/trufflehog"
        self.addCleanup(os.environ.pop, "ALPHECCA_TRUFFLEHOG", None)
        sauber, hinweise = paket.trufflehog_pruefen([])
        self.assertTrue(sauber)                     # fehlendes Werkzeug blockiert nicht
        self.assertTrue(hinweise)
        self.assertIn("nicht", hinweise[0].lower())


if __name__ == "__main__":
    unittest.main()
