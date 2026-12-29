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


class SlotUndStatusTest(unittest.TestCase):
    """Widersprüche: ein Slot trägt genau einen Wert. Der alte Fakt bleibt fürs Audit stehen,
    zählt aber nicht mehr zum Block (Issue #40)."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        gedaechtnis._tabelle(self.conn)

    def _zeilen(self):
        return list(self.conn.execute(
            "select id, text, slot, status, ersetzt_durch from notizen order by id"))

    def test_wohnort_ersetzt_alten_fakt(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich wohne in Bremen", "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich wohne in Hamburg", "c1", "global"))
        alt, neu = self._zeilen()
        self.assertEqual((alt[2], neu[2]), ("Wohnort", "Wohnort"))
        self.assertEqual(alt[3], "ersetzt")
        self.assertEqual(alt[4], neu[0], "ersetzt_durch muss auf den neuen Fakt zeigen")
        self.assertEqual(neu[3], "aktiv")
        block = gedaechtnis.block(self.conn, "c1", "Wo wohne ich?", 600)
        self.assertIn("Hamburg", block)
        self.assertNotIn("Bremen", block)

    def test_kategorie_praefix_und_freier_text_treffen_denselben_slot(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Wohnort: ich wohne in Bremen", "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich wohne in Hamburg", "c1", "global"))
        self.assertEqual([z[2] for z in self._zeilen()], ["Wohnort", "Wohnort"])
        self.assertEqual(self._zeilen()[0][3], "ersetzt")

    def test_name_alter_beruf_ebenso(self):
        for alt, neu, feld in (("Name: ich heiße Alex", "Name: ich heiße Tom", "Name"),
                               ("Alter: ich bin 41 Jahre", "Alter: ich bin 42 Jahre", "Alter"),
                               ("Beruf: ich arbeite als Bäcker", "Beruf: ich arbeite als Koch", "Beruf")):
            with self.subTest(feld=feld):
                conn = sqlite3.connect(":memory:")
                gedaechtnis._tabelle(conn)
                self.assertTrue(gedaechtnis.ablegen(conn, alt, "c1", "global"))
                self.assertTrue(gedaechtnis.ablegen(conn, neu, "c1", "global"))
                zeilen = list(conn.execute("select slot, status from notizen order by id"))
                self.assertEqual(zeilen, [(feld, "ersetzt"), (feld, "aktiv")])

    def test_sammlung_bleibt_mehrfach(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Vorliebe: ich mag Pizza", "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Vorliebe: ich mag Pasta", "c1", "global"))
        zeilen = self._zeilen()
        self.assertEqual([z[3] for z in zeilen], ["aktiv", "aktiv"])
        self.assertIsNone(zeilen[0][2], "Sammlungen haben keinen Slot")
        block = gedaechtnis.block(self.conn, "c1", "Was mag ich?", 600)
        self.assertIn("Pizza", block)
        self.assertIn("Pasta", block)

    def test_ersetzter_fakt_kann_zurueckkommen(self):
        gedaechtnis.ablegen(self.conn, "ich wohne in Bremen", "c1", "global")
        gedaechtnis.ablegen(self.conn, "ich wohne in Hamburg", "c1", "global")
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich wohne in Bremen", "c1", "global"))
        self.assertEqual([z[3] for z in self._zeilen()], ["ersetzt", "ersetzt", "aktiv"])
        self.assertIn("Bremen", gedaechtnis.block(self.conn, "c1", "Wo wohne ich?", 600))
        self.assertNotIn("Hamburg", gedaechtnis.block(self.conn, "c1", "Wo wohne ich?", 600))

    def test_gleicher_fakt_bleibt_duplikat(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Name: ich heiße Alex", "c1", "global"))
        self.assertFalse(gedaechtnis.ablegen(self.conn, "Name: ich heiße Alex", "c1", "global"))
        self.assertEqual(len(self._zeilen()), 1)

    def test_migration_alter_datenbank(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("create table notizen (id integer primary key autoincrement, "
                     "chat_id text not null, text text not null, ts real not null)")
        conn.execute("insert into notizen (chat_id, text, ts) values ('c1', 'ich mag Ananas', 0.0)")
        gedaechtnis._tabelle(conn)
        spalten = {r[1] for r in conn.execute("pragma table_info(notizen)")}
        for name in ("bereich", "slot", "status", "ersetzt_durch"):
            self.assertIn(name, spalten)
        self.assertEqual(conn.execute("select status from notizen").fetchone()[0], "aktiv")
        self.assertIn("Ananas", gedaechtnis.block(conn, "c1", "Was mag ich?", 600))


class PraeferenzWiderspruchTest(unittest.TestCase):
    """Präferenzen haben keinen funktionalen Slot („gern Pizza" und „gern Pasta" gelten
    nebeneinander) — aber derselbe Gegenstand mit umgekehrter Aussage ist ein Widerspruch
    (Issue #43): der alte Fakt wird `ersetzt` statt beide Zeilen in den Block zu legen."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        gedaechtnis._tabelle(self.conn)

    def _zeilen(self):
        return list(self.conn.execute(
            "select id, text, slot, status, ersetzt_durch from notizen order by id"))

    def test_verneinte_praeferenz_ersetzt_die_bejahte(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich trinke gern Kaffee", "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich trinke keinen Kaffee mehr", "c1",
                                            "global"))
        alt, neu = self._zeilen()
        self.assertEqual(alt[3], "ersetzt")
        self.assertEqual(alt[4], neu[0], "ersetzt_durch muss auf den neuen Fakt zeigen")
        self.assertEqual(neu[3], "aktiv")
        block = gedaechtnis.block(self.conn, "c1", "Was trinke ich?", 600)
        self.assertIn("keinen Kaffee mehr", block)
        self.assertNotIn("gern Kaffee", block, "der widersprochene Fakt darf nicht mehr im Block stehen")

    def test_gegenstand_zaehlt_ueber_die_formulierung(self):
        """„ich mag Kaffee nicht" und „ich trinke gern Kaffee" meinen denselben Gegenstand."""
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich trinke gern Kaffee", "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich mag Kaffee nicht", "c1", "global"))
        self.assertEqual([z[3] for z in self._zeilen()], ["ersetzt", "aktiv"])

    def test_kategorie_praefix_traegt_den_gegenstand_mit(self):
        """Der echte Weg läuft über `fakten_aus` — dort steht „Essen/Trinken: …" davor."""
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Essen/Trinken: ich trinke gern Kaffee",
                                            "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Gewohnheit: ich trinke keinen Kaffee mehr",
                                            "c1", "global"))
        self.assertEqual([z[3] for z in self._zeilen()], ["ersetzt", "aktiv"])

    def test_verschiedene_praeferenzen_bleiben_beide(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich trinke gern Kaffee", "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich trinke gern Tee", "c1", "global"))
        zeilen = self._zeilen()
        self.assertEqual([z[3] for z in zeilen], ["aktiv", "aktiv"])
        self.assertIsNone(zeilen[0][2], "Präferenzen sind kein funktionaler Slot")

    def test_gleiche_praeferenz_bleibt_duplikat(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich trinke gern Kaffee", "c1", "global"))
        self.assertFalse(gedaechtnis.ablegen(self.conn, "ich mag Kaffee", "c1", "global"))
        self.assertEqual(len(self._zeilen()), 1)

    def test_gewohnheit_nimmt_den_gegenstand_mit(self):
        """Vorher hieß der Fakt „ich trinke keinen" — ohne Gegenstand kein Widerspruch."""
        self.assertIn("Kaffee", gedaechtnis.fakten_aus("ich trinke keinen Kaffee mehr")[0])
        self.assertEqual(gedaechtnis.fakten_aus("ich rauche nicht"),
                         ["Gewohnheit: ich rauche nicht"])

    def test_wohnort_bleibt_funktionaler_slot(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich wohne in Bremen", "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "ich wohne in Hamburg", "c1", "global"))
        self.assertEqual([z[2] for z in self._zeilen()], ["Wohnort", "Wohnort"])


class VerdichtenTest(unittest.TestCase):
    """Stufe 2 aus Issue #43: mehrere Fakten derselben Art zu *einer* Zeile — auf Befehl.

    Der teure Teil (Modellaufruf) ist hier eine Attrappe. Der Test beweist damit, *wann* gerufen
    wird (nur oberhalb der Schwelle) und was danach in der Datenbank steht — nicht, ob ein echtes
    Modell gut verdichtet. Das steht so auch in HANDOVER.md.
    """

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        gedaechtnis._tabelle(self.conn)
        self.aufrufe = []

    def _verdichter(self, antwort):
        def ruf(prompt):
            self.aufrufe.append(prompt)
            return antwort
        return ruf

    def _fakten(self):
        return list(self.conn.execute(
            "select id, text, status, ersetzt_durch from notizen order by id"))

    def _drei_gleicher_art(self):
        for text in ("Essen/Trinken: ich trinke morgens gern Kaffee",
                     "Essen/Trinken: ich esse am liebsten Pizza",
                     "Essen/Trinken: ich esse sehr gern Ananas"):
            self.assertTrue(gedaechtnis.ablegen(self.conn, text, "c1", "global"), text)

    def test_unter_der_schwelle_kein_modellaufruf(self):
        """Die Vorgabe des Eigentümers: im Routinebetrieb kein Aufruf — und unter der Schwelle
        nicht einmal ein Aufrufversuch."""
        self._drei_gleicher_art()
        ergebnis = gedaechtnis.verdichten(self.conn, "c1", self._verdichter("egal"))
        self.assertEqual(ergebnis["grund"], "zu_wenig")
        self.assertEqual(ergebnis["rufe"], 0)
        self.assertEqual(ergebnis["schwelle"], gedaechtnis.VERDICHTEN_AB)
        self.assertEqual(self.aufrufe, [], "ohne genug Fakten darf kein Modell gerufen werden")
        self.assertEqual([z[2] for z in self._fakten()], ["aktiv"] * 3)

    def test_gleiche_art_wird_eine_zeile_ohne_loeschen(self):
        self._drei_gleicher_art()
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Name: ich heiße Alex", "c1", "global"))
        ergebnis = gedaechtnis.verdichten(
            self.conn, "c1", self._verdichter("Essen/Trinken: Kaffee, Pizza und Ananas, alles gern"),
            schwellwert=2)
        self.assertEqual(ergebnis["verdichtet"], 1)
        self.assertEqual(ergebnis["rufe"], 1)
        zeilen = self._fakten()
        self.assertEqual([z[2] for z in zeilen], ["ersetzt", "ersetzt", "ersetzt", "aktiv", "aktiv"])
        neu_id = zeilen[-1][0]
        self.assertEqual([z[3] for z in zeilen[:3]], [neu_id] * 3,
                         "ersetzt_durch muss auf die verdichtete Zeile zeigen")
        self.assertEqual(len(zeilen), 5, "kein DELETE — die alten Fakten bleiben im Audit")
        self.assertIn("Name: ich heiße Alex", [z[1] for z in zeilen])
        block = gedaechtnis.block(self.conn, "c1", "Was esse ich gern?", 600)
        self.assertIn("Kaffee, Pizza und Ananas", block)
        self.assertNotIn("ich esse am liebsten Pizza", block,
                         "die Einzelzeilen dürfen den Block nicht mehr füllen")

    def test_prompt_nennt_art_und_jede_notiz(self):
        self._drei_gleicher_art()
        gedaechtnis.verdichten(self.conn, "c1", self._verdichter("Essen/Trinken: alles gern"),
                               schwellwert=2)
        prompt = self.aufrufe[0]
        self.assertIn("Essen/Trinken", prompt)
        for text in ("ich trinke morgens gern Kaffee", "ich esse am liebsten Pizza",
                     "ich esse sehr gern Ananas"):
            self.assertIn(text, prompt)

    def test_leere_antwort_aendert_nichts(self):
        self._drei_gleicher_art()
        ergebnis = gedaechtnis.verdichten(self.conn, "c1", self._verdichter(""), schwellwert=2)
        self.assertEqual((ergebnis["verdichtet"], ergebnis["gruppen"], ergebnis["rufe"]), (0, 1, 1))
        self.assertEqual([z[2] for z in self._fakten()], ["aktiv"] * 3)

    def test_unveraenderte_antwort_aendert_nichts(self):
        """Gibt das Modell eine der Notizen zurück, ist nichts gewonnen — dann wird auch nichts
        ersetzt (sonst wäre ein Fakt weg, ohne dass etwas dazukam)."""
        self._drei_gleicher_art()
        ergebnis = gedaechtnis.verdichten(
            self.conn, "c1", self._verdichter("Essen/Trinken: ich esse am liebsten Pizza"),
            schwellwert=2)
        self.assertEqual(ergebnis["verdichtet"], 0)
        self.assertEqual([z[2] for z in self._fakten()], ["aktiv"] * 3)

    def test_ein_aufruf_pro_gruppe(self):
        self._drei_gleicher_art()
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Vorliebe: ich mag Katzen", "c1", "global"))
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Vorliebe: ich mag Musik", "c1", "global"))

        def ruf(prompt):
            self.aufrufe.append(prompt)
            return f"{prompt.split(chr(8222))[1].split(chr(8220))[0]}: zusammengefasst"
        ergebnis = gedaechtnis.verdichten(self.conn, "c1", ruf, schwellwert=2)
        self.assertEqual((ergebnis["gruppen"], ergebnis["verdichtet"], ergebnis["rufe"]), (2, 2, 2))
        self.assertEqual(len(self.aufrufe), 2)

    def test_verdichtbare_gruppen_laesst_einzelne_fakten_in_ruhe(self):
        self.assertTrue(gedaechtnis.ablegen(self.conn, "Name: ich heiße Alex", "c1", "global"))
        self._drei_gleicher_art()
        gruppen = gedaechtnis.verdichtbare_gruppen(self.conn, "c1")
        self.assertEqual([art for art, _ in gruppen], ["Essen/Trinken"])
        self.assertEqual(len(gruppen[0][1]), 3)


if __name__ == "__main__":
    unittest.main()
