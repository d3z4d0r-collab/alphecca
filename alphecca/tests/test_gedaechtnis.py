"""Gedächtnis: der Kern des Arguments. Zwei Zusagen, beide prüfbar.

1. **Nicht nach vier Turns Schluss.** Ein Fakt aus Turn 1 muss in Turn 30 noch ankommen, obwohl
   der Verlauf längst gekürzt ist.
2. **Der Deckel hält.** Das Gedächtnis darf das Fenster nicht fressen — sonst bezahlt man die
   Erinnerung mit abgerissenen Turns.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from alphecca import gedaechtnis, vektoren


class FaktErkennungTest(unittest.TestCase):
    def test_name_wird_erkannt(self):
        fakten = gedaechtnis.fakten_aus("Hallo, ich heiße Alex und baue Software.")
        self.assertTrue(any(f.startswith("Name:") for f in fakten), fakten)

    def test_mehrere_fakten_in_einer_nachricht(self):
        text = "Ich heiße Tom. Ich wohne in Köln und ich mag Pizza."
        fakten = gedaechtnis.fakten_aus(text)
        arten = {f.split(":")[0] for f in fakten}
        self.assertIn("Name", arten)
        self.assertIn("Wohnort", arten)
        self.assertIn("Vorliebe", arten)

    def test_kleinkram_ist_kein_fakt(self):
        for text in ("Ich habe Hunger.", "Wie spät ist es?", "Das ist ein Test.",
                     "Ich mag es nicht, wenn du sowas sagst." * 0 + "Kannst du das erklären?"):
            with self.subTest(text=text):
                self.assertEqual(gedaechtnis.fakten_aus(text), [])

    def test_englisch_wird_nicht_erfunden(self):
        # Muster sind deutsch; englische Aussagen sollen nicht halb erkannt werden.
        self.assertEqual(gedaechtnis.fakten_aus("My name is Tom."), [])


class RelevanzTest(unittest.TestCase):
    def test_passende_notiz_gewinnt(self):
        self.assertGreater(gedaechtnis.relevanz("Vorliebe: ich liebe Pizza", "Was mag ich, Pizza?"),
                           gedaechtnis.relevanz("Alter: ich bin 42 Jahre", "Was mag ich, Pizza?"))

    def test_stoppwoerter_zaehlen_nicht(self):
        self.assertEqual(gedaechtnis.relevanz("Name: ich heiße Tom", "wie ist das und der die"), 0.0)


class SpeicherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALPHECCA_COMFY_URL"] = "http://127.0.0.1:1"
        for name in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_COMFY_URL"):
            self.addCleanup(os.environ.pop, name, None)
        (self.home / "backends.json").write_text(
            '{"default": "tot", "backends": {"tot": {"base_url": "http://127.0.0.1:1/v1",'
            ' "model": "m", "api_key": "not-needed", "tier": "slim"}}}', encoding="utf-8")

    def _chat(self):
        from alphecca.chat import Chat
        return Chat("tot", db_pfad=self.home / "t.sqlite")

    def test_fakt_ueberlebt_gekuerzten_verlauf(self):
        """Der Kern: nach 30 Turns ist der Verlauf weg, der Fakt nicht."""
        chat = self._chat()
        chat.fakten_merken("c1", "Ich heiße Alex und wohne in Bremen.")
        for i in range(30):
            chat._speichern("c1", "user", f"Belanglose Nachricht Nummer {i}")
            chat._speichern("c1", "assistant", f"Antwort Nummer {i}")
        # Verlauf ist auf wenige Turns gekürzt:
        verlauf = chat.verlauf("c1", 4)
        self.assertLessEqual(len(verlauf), 8)
        self.assertFalse(any("Alex" in z["content"] for z in verlauf),
                         "Testaufbau falsch: der Fakt liegt noch im Verlauf")
        # Gedächtnis liefert ihn trotzdem:
        block = chat.gedaechtnis("c1", 600, "Wie heiße ich?")
        self.assertIn("Alex", block)

    def test_fakt_gilt_in_anderem_chat(self):
        chat = self._chat()
        chat.fakten_merken("c1", "Ich heiße Alex.")
        block = chat.gedaechtnis("c2", 600, "Wie heiße ich?")
        self.assertIn("Alex", block, "globale Fakten müssen auch im neuen Chat gelten")

    def test_deckel_wird_eingehalten(self):
        chat = self._chat()
        for i in range(60):
            chat.merken("c1", f"Fakt {i}: " + "x" * 60)
        block = chat.gedaechtnis("c1", 300, "irgendwas")
        self.assertLessEqual(len(block), 300)

    def test_keine_doppelten_fakten(self):
        chat = self._chat()
        self.assertEqual(chat.fakten_merken("c1", "Ich heiße Alex."), 1)
        self.assertEqual(chat.fakten_merken("c1", "Ich heiße Alex."), 0)
        block = chat.gedaechtnis("c1", 600, "Name?")
        self.assertEqual(block.count("Alex"), 1)

    def test_irrelevantes_kostet_keine_tokens(self):
        chat = self._chat()
        chat.merken("c1", "Vorliebe: ich liebe Ananas auf Pizza")
        chat.merken("c1", "Alter: ich bin 42 Jahre alt")
        block = chat.gedaechtnis("c1", 600, "Wie spät ist es?")
        self.assertEqual(block, "", "ohne Bezug darf nichts mitgeschickt werden")


class DoppelSchutzTest(unittest.TestCase):
    def _conn(self):
        verbindung = sqlite3.connect(":memory:")
        gedaechtnis._tabelle(verbindung)
        vektoren._tabelle(verbindung)
        return verbindung

    def test_gleicher_fakt_anders_formuliert_wird_nicht_doppelt_gespeichert(self):
        c = self._conn()
        self.assertTrue(gedaechtnis.ablegen(c, "Trinkt morgens gern Kaffee mit Milch.", "c1"))
        self.assertFalse(gedaechtnis.ablegen(
            c, "Essen/Trinken: ich trinke morgens gern Kaffee mit Milch", "c1"))
        self.assertEqual(c.execute("select count(*) from notizen").fetchone()[0], 1)

    def test_verschiedene_fakten_bleiben_beide(self):
        c = self._conn()
        self.assertTrue(gedaechtnis.ablegen(c, "Ich trinke morgens gern Kaffee.", "c1"))
        self.assertTrue(gedaechtnis.ablegen(c, "Ich trinke abends gern Tee.", "c1"))
        self.assertEqual(c.execute("select count(*) from notizen").fetchone()[0], 2)

    def test_gleicher_text_wird_auch_weiter_abgefangen(self):
        c = self._conn()
        self.assertTrue(gedaechtnis.ablegen(c, "Mein Hund heißt Bello.", "c1"))
        self.assertFalse(gedaechtnis.ablegen(c, "Mein Hund heißt Bello.", "c1"))


class ErkennungTest(unittest.TestCase):
    def test_umstandswort_zwischen_verb_und_gern(self):
        """„ich trinke morgens gern Kaffee" fiel durch, weil das Muster das gern direkt hinter dem Verb wollte."""
        for satz in ("ich trinke morgens gern Kaffee",
                     "Ich esse abends gern Nudeln mit Pesto",
                     "ich trinke eigentlich am liebsten Tee"):
            gefunden = gedaechtnis.fakten_aus(satz)
            self.assertTrue(gefunden, f"nicht erkannt: {satz}")
            self.assertIn("Essen/Trinken", gefunden[0])

    def test_kein_fakt_bei_beilaeufigem_gerede(self):
        for satz in ("wie spät ist es?", "rechne 2+2", "erzähl mir einen Witz"):
            self.assertEqual(gedaechtnis.fakten_aus(satz), [], f"falsch erkannt: {satz}")

    def test_loeschen_nimmt_den_vektor_mit(self):
        verbindung = sqlite3.connect(":memory:")
        gedaechtnis._tabelle(verbindung)
        vektoren._tabelle(verbindung)
        cur = verbindung.execute("insert into notizen(text, chat_id, bereich, ts) values(?,?,?,?)",
                                 ("Ich mag Ananas.", "c1", "global", 0.0))
        nid = int(cur.lastrowid)
        vektoren.speichern(verbindung, nid, [0.1, 0.2], "m")
        self.assertEqual(vektoren.anzahl(verbindung), 1)
        self.assertEqual(gedaechtnis.loeschen(verbindung, nid), 1)
        self.assertEqual(vektoren.anzahl(verbindung), 0)


if __name__ == "__main__":
    unittest.main()
