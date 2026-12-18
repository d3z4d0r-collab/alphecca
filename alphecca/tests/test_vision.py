"""Bild als Eingabe: Format, Deckel, Marker, Upload — und der Turn gegen ein echtes HTTP-Backend.

Der Kern, der hier bewiesen wird: das Bild kommt als OpenAI-kompatibler Content-Array beim
Backend an (`image_url` mit data-URL) — und ohne Bildmodalitaet wird gar nicht erst gepostet.
"""
from __future__ import annotations

import base64
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from alphecca import vision

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 120
JPG = b"\xff\xd8\xff\xe0" + b"0" * 120
WEBP = b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"0" * 40
GIF = b"GIF89a" + b"0" * 40


class VisionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ordner = Path(self.tmp.name)

    def test_format_per_magic_bytes(self):
        self.assertEqual(vision.mime_aus_bytes(PNG, "x.bin"), "image/png")
        self.assertEqual(vision.mime_aus_bytes(JPG, "x.bin"), "image/jpeg")
        self.assertEqual(vision.mime_aus_bytes(WEBP, "x.bin"), "image/webp")
        self.assertEqual(vision.mime_aus_bytes(GIF, "x.bin"), "image/gif")
        self.assertEqual(vision.mime_aus_bytes(b"hallo welt", "foto.jpg"), "image/jpeg")
        self.assertEqual(vision.mime_aus_bytes(b"hallo welt", "notiz.txt"), "")

    def test_als_data_url_baut_data_url(self):
        p = self.ordner / "bild.png"
        p.write_bytes(PNG)
        url, name = vision.als_data_url(str(p))
        self.assertEqual(name, "bild.png")
        self.assertTrue(url.startswith("data:image/png;base64,"))
        roh = base64.b64decode(url.split(",", 1)[1])
        self.assertEqual(roh, PNG)

    def test_als_data_url_lehnt_ab(self):
        with self.assertRaises(ValueError):
            vision.als_data_url(str(self.ordner / "fehlt.jpg"))
        leer = self.ordner / "leer.jpg"
        leer.write_bytes(b"")
        with self.assertRaises(ValueError):
            vision.als_data_url(str(leer))
        kein = self.ordner / "notiz.txt"
        kein.write_text("hallo", encoding="utf-8")
        with self.assertRaises(ValueError):
            vision.als_data_url(str(kein))

    def test_deckel(self):
        gross = self.ordner / "gross.png"
        gross.write_bytes(PNG + b"0" * (vision.MAX_BILD_BYTES + 1))
        with self.assertRaises(ValueError) as ctx:
            vision.als_data_url(str(gross))
        self.assertIn("zu groß", str(ctx.exception))

    def test_marker_heraus(self):
        rest, pfad = vision.marker_heraus("@bild:C:/foto.jpg Was ist das?")
        self.assertEqual(pfad, "C:/foto.jpg")
        self.assertEqual(rest, "Was ist das?")
        rest, pfad = vision.marker_heraus('@bild:"C:/mein foto.jpg" und?')
        self.assertEqual(pfad, "C:/mein foto.jpg")
        self.assertEqual(rest, "und?")
        self.assertEqual(vision.marker_heraus("nur text"), ("nur text", None))

    def test_speichern_upload(self):
        url = "data:image/png;base64," + base64.b64encode(PNG).decode("ascii")
        pfad = vision.speichern("urlaub bild.png", url, self.ordner / "bilder")
        self.assertTrue(pfad.is_file())
        self.assertEqual(pfad.read_bytes(), PNG)
        self.assertEqual(pfad.parent.name, "bilder")
        with self.assertRaises(ValueError):
            vision.speichern("x.png", "kein datenurl", self.ordner / "bilder")
        with self.assertRaises(ValueError):
            vision.speichern("x.txt", "data:text/plain;base64," + base64.b64encode(b"abc").decode(),
                             self.ordner / "bilder")


class _Backend(BaseHTTPRequestHandler):
    """llama.cpp-Attrappe: meldet Bildmodalitaet nur, wenn der Test es will."""

    multimodal = True
    gesehen: list = []

    def do_GET(self):                                                # noqa: N802
        pfad = self.path.rstrip("/")
        if pfad.endswith("/models"):
            self._json({"data": [{"id": "fake", "owned_by": "llama.cpp",
                                  "architecture": {"input_modalities": ["text"]}}]})
        elif pfad.endswith("/props"):
            self._json({"default_generation_settings": {"n_ctx": 65536},
                        "model_ftype": "Q4_K_M",
                        "chat_template_caps": {"supports_tools": False},
                        "modalities": {"vision": bool(self.multimodal)}})
        else:
            self.send_error(404)

    def do_POST(self):                                               # noqa: N802
        laenge = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(laenge).decode("utf-8"))
        type(self).gesehen.append(payload)
        self._json({"choices": [{"message": {"role": "assistant", "content": "Ein Bild."}}],
                    "usage": {"prompt_tokens": 50, "completion_tokens": 3}})

    def _json(self, daten):
        roh = json.dumps(daten).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def log_message(self, format, *args):                            # noqa: A002
        pass


class VisionChatTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.sqlite"
        self.bild = Path(self.tmp.name) / "foto.png"
        self.bild.write_bytes(PNG)

    def _starte(self, multimodal: bool):
        self.gesehen: list = []
        art = type("B", (_Backend,), {"gesehen": self.gesehen, "multimodal": multimodal})
        srv = ThreadingHTTPServer(("127.0.0.1", 0), art)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        url = f"http://127.0.0.1:{srv.server_address[1]}/v1"
        pfad = Path(self.tmp.name) / "backends.json"
        pfad.write_text(json.dumps({"default": "fake", "backends": {"fake": {
            "base_url": url, "model": "fake", "api_key": "not-needed", "tier": "slim"}}}))
        os.environ["ALPHECCA_BACKENDS"] = str(pfad)
        self.addCleanup(os.environ.pop, "ALPHECCA_BACKENDS", None)
        from alphecca.chat import Chat
        return Chat("fake", db_pfad=self.db)

    def test_bild_kommt_als_content_array_an(self):
        chat = self._starte(True)
        antwort = chat.antworten("c1", "Was ist auf dem Bild?", bild=str(self.bild))
        self.assertEqual(antwort.text, "Ein Bild.")
        self.assertEqual(antwort.aufrufe, 1)
        nachricht = [m for m in self.gesehen[0]["messages"] if m.get("role") == "user"][-1]
        self.assertIsInstance(nachricht["content"], list)
        self.assertEqual(nachricht["content"][0]["type"], "text")
        self.assertEqual(nachricht["content"][0]["text"], "Was ist auf dem Bild?",)
        bild = nachricht["content"][1]
        self.assertEqual(bild["type"], "image_url")
        self.assertTrue(bild["image_url"]["url"].startswith("data:image/png;base64,"))

    def test_verlauf_speichert_kein_base64(self):
        chat = self._starte(True)
        chat.antworten("c1", "Was ist das?", bild=str(self.bild))
        import sqlite3
        conn = sqlite3.connect(self.db)
        texte = [r[0] for r in conn.execute("select text from verlauf")]
        conn.close()
        self.assertTrue(any("[Bild angehängt: foto.png]" in t for t in texte))
        self.assertFalse(any("base64" in t for t in texte))

    def test_ohne_bildmodalitaet_kein_posten(self):
        chat = self._starte(False)
        antwort = chat.antworten("c1", "Was ist auf dem Bild?", bild=str(self.bild))
        self.assertEqual(self.gesehen, [])                     # Backend wurde NICHT gefragt
        self.assertIn("Bildmodalit", antwort.text)
        self.assertEqual(antwort.tokens_in, 0)

    def test_kaputtes_bild_wird_gemeldet(self):
        chat = self._starte(True)
        antwort = chat.antworten("c1", "Was ist das?", bild=str(Path(self.tmp.name) / "fehlt.png"))
        self.assertIn("Bild nicht gelesen", antwort.text)
        self.assertEqual(self.gesehen, [])


if __name__ == "__main__":
    unittest.main()
