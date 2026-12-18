"""Bildwünsche: erkennen, freundlich erklären, nichts erfinden.

Der Test prüft drei Dinge, die alle drei schiefgehen können:
1. Echte Bildwünsche werden erkannt (auch ohne Verb: "ein Bild von einem Hund, bitte").
2. Deutsche Komposita lösen NICHT aus (Vorbild, Bildschirm, Bilderrätsel) — sonst antwortet
   alphecca auf "Du bist mein Vorbild" mit einem TAMS-Verkaufstext.
3. Die Antwort kostet nichts und braucht kein Backend: ein Chat mit unerreichbarem Backend
   muss den Hinweis trotzdem liefern, mit 0 Aufrufen.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from alphecca import bilder, links, pfade

BILD_WUENSCHE = [
    "Mach mir ein Bild von einer Katze",
    "zeichne einen Drachen im Schnee",
    "Kannst du ein Foto von einem Berg generieren?",
    "generiere bitte ein logo für alphecca",
    "Ein Bild von einem Hund, bitte",
    "draw a picture of a castle",
    "erstelle mir eine Illustration dazu",
]

KEINE_BILDWUENSCHE = [
    "Wie spät ist es?",
    "Du bist mein Vorbild",
    "Der Bildschirm flackert",
    "Das Bilderrätsel war schwer",
    "rechne 1234*0.19+7",
    "Sag mal, wie spät ist es?",        # "mal" ist kein Zeichenverb
    "Wie male ich mir die Zukunft aus?", # Konjunktiv, keine Bildbitte
    "Was ist ein Abbild in der Philosophie?",
    "Fasse den Text zusammen",
]


class ErkennungTest(unittest.TestCase):
    def test_wuensche_werden_erkannt(self):
        for prompt in BILD_WUENSCHE:
            with self.subTest(prompt=prompt):
                self.assertIsNotNone(bilder.bild_antwort(prompt), prompt)

    def test_komposita_loesen_nicht_aus(self):
        for prompt in KEINE_BILDWUENSCHE:
            with self.subTest(prompt=prompt):
                self.assertIsNone(bilder.bild_antwort(prompt), prompt)


class HinweisTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["ALPHECCA_HOME"] = self.tmp.name
        os.environ.pop("TENSORART_TOKEN", None)
        os.environ.pop("TAMS_API_KEY", None)
        os.environ["ALPHECCA_COMFY_URL"] = "http://127.0.0.1:1"
        for name in ("ALPHECCA_HOME", "ALPHECCA_COMFY_URL"):
            self.addCleanup(os.environ.pop, name, None)

    def test_ohne_quelle_mit_link_und_wegen(self):
        text = bilder.hinweis_text()
        self.assertIn(links.bilder_link(), text)          # Link ist drin
        self.assertIn("ComfyUI", text)                    # lokaler Weg genannt
        self.assertIn("TENSORART_TOKEN", text)            # Cloud-Weg konkret
        self.assertIn("nicht selbst erzeugen", text)      # ehrlich, kein "gleich fertig"
        self.assertNotIn("tensorart.art", text)           # nicht die Hauptseite

    def test_mit_token_andere_formulierung(self):
        os.environ["TENSORART_TOKEN"] = "test-token"
        self.addCleanup(os.environ.pop, "TENSORART_TOKEN", None)
        text = bilder.hinweis_text()
        self.assertIn("TAMS-Zugang", text)
        self.assertIn(links.bilder_link(), text)
        self.assertNotIn("test-token", text)              # Token wird nie ausgegeben

    def test_quelle_wird_erkannt(self):
        self.assertFalse(bilder.lage().quelle_gefunden)
        os.environ["TENSORART_TOKEN"] = "x"
        self.addCleanup(os.environ.pop, "TENSORART_TOKEN", None)
        lage = bilder.lage()
        self.assertTrue(lage.quelle_gefunden)
        self.assertEqual(lage.tams_quelle, "Umgebung")


class ChatTest(unittest.TestCase):
    """Bildwunsch ohne erreichbares Backend: muss trotzdem antworten, mit 0 Aufrufen."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_COMFY_URL"] = "http://127.0.0.1:1"
        os.environ.pop("TENSORART_TOKEN", None)
        for name in ("ALPHECCA_HOME", "ALPHECCA_COMFY_URL"):
            self.addCleanup(os.environ.pop, name, None)
        (self.home / "backends.json").write_text(
            '{"default": "tot", "backends": {"tot": {"base_url": "http://127.0.0.1:1/v1", '
            '"model": "m", "api_key": "not-needed", "tier": "slim"}}}', encoding="utf-8")

    def test_bildwunsch_ohne_backend(self):
        from alphecca.chat import Chat
        chat = Chat("tot", db_pfad=self.home / "t.sqlite")
        antwort = chat.antworten("c1", "Mach mir ein Bild von einem Fuchs")
        self.assertEqual(antwort.aufrufe, 0)
        self.assertEqual(antwort.tokens_in, 0)
        self.assertEqual(antwort.kosten_ct, 0.0)
        self.assertIn(links.bilder_link(), antwort.text)

    def test_normaler_turn_geht_weiter_zum_modell(self):
        from alphecca.chat import Chat
        chat = Chat("tot", db_pfad=self.home / "t.sqlite")
        with self.assertRaises(RuntimeError):          # Backend ist tot -> beweist: er ruft an
            chat.antworten("c1", "Fasse das zusammen")


if __name__ == "__main__":
    unittest.main()
