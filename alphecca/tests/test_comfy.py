"""ComfyUI-Anbindung: die ganze Kette ohne echtes ComfyUI prüfen.

Ein nachgebauter ComfyUI-Server antwortet wie das Original (system_stats, object_info, prompt,
history, view). Damit ist bewiesen, dass alphecca die richtigen Anfragen stellt und das PNG
wirklich ankommt — ohne GPU, ohne Netz, ohne Modell.
"""
from __future__ import annotations

import http.server
import json
import os
import socketserver
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

from alphecca import bilder, comfy

# Echtes 1x1-PNG (Signatur + IHDR + IDAT + IEND), damit die Datei ein Bild ist und kein Blob.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")


class FakeComfy(http.server.BaseHTTPRequestHandler):
    """Minimaler ComfyUI-Ersatz mit schaltbaren Eigenheiten."""

    checkpoints = ["modell.safetensors"]
    antwortet_auf_history = True
    erhaelt: list = []

    def log_message(self, *args):                       # Ruhe im Testprotokoll
        pass

    def _json(self, daten, code=200):
        roh = json.dumps(daten).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def do_GET(self):                                    # noqa: N802
        pfad = urllib.parse.urlparse(self.path).path
        if pfad == "/system_stats":
            return self._json({"system": {"comfyui_version": "test"}})
        if pfad == "/object_info/CheckpointLoaderSimple":
            return self._json({"CheckpointLoaderSimple": {"input": {"required":
                              {"ckpt_name": [self.checkpoints, {}]}}}})
        if pfad.startswith("/history/"):
            if not self.antwortet_auf_history:
                return self._json({})
            return self._json({"pid": {"outputs": {"9": {"images": [
                {"filename": "alphecca_0001.png", "subfolder": "", "type": "output"}]}}}})
        if pfad == "/view":
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(PNG)))
            self.end_headers()
            return self.wfile.write(PNG)
        return self._json({"error": "unbekannt"}, 404)

    def do_POST(self):                                   # noqa: N802
        laenge = int(self.headers.get("Content-Length") or 0)
        roh = self.rfile.read(laenge)
        if urllib.parse.urlparse(self.path).path == "/prompt":
            FakeComfy.erhaelt.append(json.loads(roh.decode("utf-8")))
            return self._json({"prompt_id": "pid", "number": 1})
        return self._json({"error": "unbekannt"}, 404)


class ComfyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = socketserver.TCPServer(("127.0.0.1", 0), FakeComfy)
        cls.basis = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["ALPHECCA_HOME"] = self.tmp.name
        self.addCleanup(os.environ.pop, "ALPHECCA_HOME", None)
        FakeComfy.checkpoints = ["modell.safetensors"]
        FakeComfy.antwortet_auf_history = True
        FakeComfy.erhaelt = []

    def test_ganze_kette_liefert_png(self):
        ergebnis = comfy.erzeugen("eine Katze auf dem Sofa", self.basis, deckel_sekunden=10)
        self.assertTrue(ergebnis.ok, ergebnis.fehler)
        self.assertTrue(Path(ergebnis.pfad).is_file())
        self.assertEqual(Path(ergebnis.pfad).read_bytes(), PNG)
        self.assertEqual(Path(ergebnis.pfad).parent.name, "bilder")

    def test_workflow_enthaelt_prompt_und_checkpoint(self):
        comfy.erzeugen("ein Drache", self.basis, deckel_sekunden=10)
        graph = FakeComfy.erhaelt[0]["prompt"]
        self.assertEqual(graph["4"]["inputs"]["ckpt_name"], "modell.safetensors")
        self.assertEqual(graph["6"]["inputs"]["text"], "ein Drache")
        self.assertIn("watermark", graph["7"]["inputs"]["text"])      # Negativ ist gesetzt
        self.assertEqual(graph["9"]["class_type"], "SaveImage")

    def test_ohne_checkpoint_klare_meldung(self):
        FakeComfy.checkpoints = []
        ergebnis = comfy.erzeugen("etwas", self.basis, deckel_sekunden=5)
        self.assertFalse(ergebnis.ok)
        self.assertIn("Checkpoint", ergebnis.fehler)

    def test_zeitdeckel_meldet_sich(self):
        FakeComfy.antwortet_auf_history = False
        ergebnis = comfy.erzeugen("etwas", self.basis, deckel_sekunden=2)
        self.assertFalse(ergebnis.ok)
        self.assertIn("kein Ergebnis", ergebnis.fehler)

    def test_tote_instanz_klare_meldung(self):
        ergebnis = comfy.erzeugen("etwas", "http://127.0.0.1:1", deckel_sekunden=2)
        self.assertFalse(ergebnis.ok)
        self.assertTrue(ergebnis.fehler)

    def test_lage_erkennt_instanz_und_checkpoints(self):
        erreichbar, vorhanden = comfy.lage(self.basis)
        self.assertTrue(erreichbar)
        self.assertEqual(vorhanden, ["modell.safetensors"])
        erreichbar, _ = comfy.lage("http://127.0.0.1:1")
        self.assertFalse(erreichbar)


class PromptBereinigenTest(unittest.TestCase):
    def test_bestellung_wird_entfernt(self):
        faelle = {
            "Mach mir ein Bild von einer Katze auf dem Sofa": "einer Katze auf dem Sofa",
            "zeichne einen Drachen im Schnee": "einen Drachen im Schnee",
            "Generiere bitte ein Logo für alphecca": "ein Logo für alphecca",
            "Kannst du ein Foto von einem Berg generieren": "einem Berg generieren",
        }
        for prompt, erwartet in faelle.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(bilder.prompt_bereinigen(prompt), erwartet)

    def test_kurzer_rest_bleibt_original(self):
        self.assertEqual(bilder.prompt_bereinigen("Bild"), "Bild")


class BildTurnTest(unittest.TestCase):
    """Chat-Ebene: mit ComfyUI entsteht ein Bild, ohne bleibt es beim Hinweis."""

    @classmethod
    def setUpClass(cls):
        cls.server = socketserver.TCPServer(("127.0.0.1", 0), FakeComfy)
        cls.basis = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALPHECCA_COMFY_URL"] = self.basis
        for name in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_COMFY_URL"):
            self.addCleanup(os.environ.pop, name, None)
        (self.home / "backends.json").write_text(json.dumps({
            "default": "tot",
            "backends": {"tot": {"base_url": "http://127.0.0.1:1/v1", "model": "m",
                                 "api_key": "not-needed", "tier": "slim"}}}), encoding="utf-8")
        FakeComfy.checkpoints = ["modell.safetensors"]
        FakeComfy.antwortet_auf_history = True

    def test_bild_turn_erzeugt_datei(self):
        from alphecca.chat import Chat
        chat = Chat("tot", db_pfad=self.home / "t.sqlite")
        antwort = chat.antworten("c1", "Mach mir ein Bild von einer Katze")
        self.assertEqual(antwort.aufrufe, 0)
        self.assertIsNotNone(antwort.bild)
        self.assertTrue(Path(antwort.bild).is_file())
        self.assertIn("0 ct", antwort.text)

    def test_ohne_instanz_bleibt_der_hinweis(self):
        from alphecca.chat import Chat
        os.environ["ALPHECCA_COMFY_URL"] = "http://127.0.0.1:1"
        chat = Chat("tot", db_pfad=self.home / "t.sqlite")
        antwort = chat.antworten("c1", "Mach mir ein Bild von einer Katze")
        self.assertEqual(antwort.aufrufe, 0)
        self.assertIsNone(antwort.bild)
        self.assertIn("nicht selbst erzeugen", antwort.text)


if __name__ == "__main__":
    unittest.main()
