"""Telegram-Bridge gegen eine nachgebaute Bot-API: Offset, Textfilter, Befehle, Turn.

Kein echter Token, kein echtes Telegram. Geprüft wird das, was sonst still kaputtgeht:
der Offset (sonst antwortet der Bot doppelt), der Textfilter (Kanäle und Bots), die Befehle
und dass ein normaler Turn wirklich beim Backend landet.
"""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UPDATES = [
    {"update_id": 10, "message": {"chat": {"id": 1, "type": "private"},
                                  "from": {"is_bot": False}, "text": "/hilfe"}},
    {"update_id": 11, "message": {"chat": {"id": 1, "type": "private"},
                                  "from": {"is_bot": False}, "text": "Sag nur: ok"}},
    {"update_id": 12, "message": {"chat": {"id": -9, "type": "channel"},
                                  "from": {"is_bot": False}, "text": "Kanalpost"}},
    {"update_id": 13, "message": {"chat": {"id": 2, "type": "private"},
                                  "from": {"is_bot": True}, "text": "Botpost"}},
]


def _tg_handler(gesehen: list):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):                                        # noqa: N802
            laenge = int(self.headers.get("Content-Length") or 0)
            felder = json.loads(self.rfile.read(laenge).decode() or "{}")
            methode = self.path.rsplit("/", 1)[-1]
            gesehen.append((methode, felder))
            if methode == "getUpdates":
                self._json({"ok": True, "result": UPDATES})
            else:
                self._json({"ok": True, "result": {"message_id": 1}})

        def _json(self, daten):
            roh = json.dumps(daten).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

        def log_message(self, *a):
            pass

    return H


def _backend_handler(gesehen: list):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):                                         # noqa: N802
            pfad = self.path.rstrip("/")
            if pfad.endswith("/models"):
                self._json({"data": [{"id": "fake", "owned_by": "llama.cpp",
                                      "architecture": {"input_modalities": ["text"]}}]})
            elif pfad.endswith("/props"):
                self._json({"default_generation_settings": {"n_ctx": 65536},
                            "chat_template_caps": {"supports_tools": True}})
            else:
                self.send_error(404)

        def do_POST(self):                                        # noqa: N802
            laenge = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(laenge).decode())
            gesehen.append(payload)
            self._json({"choices": [{"message": {"role": "assistant", "content": "ok"}}],
                        "usage": {"prompt_tokens": 50, "completion_tokens": 2}})

        def _json(self, daten):
            roh = json.dumps(daten).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

        def log_message(self, *a):
            pass

    return H


def _serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class TelegramTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tg_seen: list = []
        self.be_seen: list = []
        self.srv_tg, self.tg_url = _serve(_tg_handler(self.tg_seen))
        self.srv_be, self.be_url = _serve(_backend_handler(self.be_seen))
        self.addCleanup(self.srv_tg.server_close)
        self.addCleanup(self.srv_be.server_close)
        self.addCleanup(self.srv_tg.shutdown)
        self.addCleanup(self.srv_be.shutdown)
        pfad = Path(self.tmp.name) / "backends.json"
        pfad.write_text(json.dumps({"default": "fake", "backends": {"fake": {
            "base_url": f"{self.be_url}/v1", "model": "fake", "tier": "slim"}}}))
        import os
        os.environ["ALPHECCA_BACKENDS"] = str(pfad)
        os.environ["ALPHECCA_DB"] = str(Path(self.tmp.name) / "tg.sqlite")
        self.addCleanup(os.environ.pop, "ALPHECCA_BACKENDS", None)
        self.addCleanup(os.environ.pop, "ALPHECCA_DB", None)

    def test_filter(self):
        from alphecca import telegram
        self.assertEqual(telegram.text_aus_update(UPDATES[0]), ("1", "/hilfe"))
        self.assertIsNone(telegram.text_aus_update(UPDATES[2]))   # Kanal
        self.assertIsNone(telegram.text_aus_update(UPDATES[3]))   # Bot
        self.assertIsNone(telegram.text_aus_update({"update_id": 99}))

    def test_foto_wird_erkannt(self):
        from alphecca import telegram
        foto_update = {"update_id": 50, "message": {
            "chat": {"id": 7, "type": "private"},
            "from": {"id": 7, "is_bot": False},
            "caption": "Was ist das?",
            "photo": [{"file_id": "klein", "width": 90, "height": 60},
                      {"file_id": "gross", "width": 1280, "height": 853}]}}
        self.assertEqual(telegram.foto_aus_update(foto_update), ("7", "Was ist das?", "gross"))
        self.assertIsNone(telegram.foto_aus_update(UPDATES[0]))      # Text ohne Foto

    def test_befehle(self):
        from alphecca import telegram
        from alphecca.chat import Chat
        chats = {"1": Chat("fake", db_pfad=Path(self.tmp.name) / "t.sqlite")}
        self.assertIn("/backend", telegram.befehl("1", "/hilfe", chats))
        self.assertIn("Backend", telegram.befehl("1", "/backend", chats))
        self.assertIn("Unbekanntes Backend", telegram.befehl("1", "/backend nixda", chats))
        self.assertIsNone(telegram.befehl("1", "Sag nur ok", chats))
        self.assertIn("Zeilen Verlauf", telegram.befehl("1", "/neu", chats))

    def test_update_zu_antwort(self):
        from alphecca import telegram
        from alphecca.chat import Chat
        chats = {"1": Chat("fake", db_pfad=Path(self.tmp.name) / "t2.sqlite")}
        # Genau der Ablauf der Bridge, nur ohne Endlosschleife.
        offset = 0
        for update in telegram.hole_updates(self.tg_url, "T", offset):
            offset = max(offset, int(update["update_id"]) + 1)
            paar = telegram.text_aus_update(update)
            if not paar:
                continue
            chat_id, text = paar
            antwort = telegram.befehl(chat_id, text, chats)
            if antwort is None:
                antwort = chats[chat_id].antworten(chat_id, text).text
            telegram.sende(self.tg_url, "T", chat_id, antwort)
        self.assertEqual(offset, 14)
        gesendet = [f for m, f in self.tg_seen if m == "sendMessage"]
        self.assertEqual(len(gesendet), 2)                 # /hilfe und der echte Turn
        self.assertEqual(gesendet[1]["text"], "ok")
        self.assertEqual(len(self.be_seen), 1)             # nur der echte Turn kostet


class PollBremseTest(unittest.TestCase):
    def test_sofort_leere_antwort_bremst(self):
        """Ein Server, der sofort leer antwortet, darf keine heiße Schleife auslösen."""
        import time as zeit
        from unittest import mock
        from alphecca import telegram

        aufrufe = []

        def schnell(*a, **k):
            aufrufe.append(zeit.time())
            return {"ok": True, "result": []}

        with mock.patch.object(telegram, "_api", schnell):
            for _ in range(3):
                telegram.hole_updates("http://x", "t", 0)
        self.assertGreaterEqual(aufrufe[-1] - aufrufe[0], 1.0,
                                "drei leere Abrufe in unter einer Sekunde = heiße Schleife")


if __name__ == "__main__":
    unittest.main()
