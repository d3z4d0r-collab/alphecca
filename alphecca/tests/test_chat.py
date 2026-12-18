"""Die Chat-Schleife gegen ein echtes HTTP-Backend: Werkzeugrunde, Budget, Gedächtnis.

Der Testserver antwortet wie ein llama.cpp: erst ein Werkzeugaufruf, dann die Antwort. Damit
ist bewiesen, dass die Schleife wirklich zwei Runden dreht und das Werkzeugergebnis
zurückfüttert — nicht nur, dass sie einen Text durchreicht.
"""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CAPS_65K = {"supports_tools": True, "supports_parallel_tool_calls": True,
            "supports_system_role": True, "supports_reasoning_effort": False}
CAPS_8K = {"supports_tools": True, "supports_parallel_tool_calls": False,
           "supports_system_role": True}


def _handler(n_ctx: int, caps: dict, gesehen: list):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):                                        # noqa: N802
            pfad = self.path.rstrip("/")
            if pfad.endswith("/models"):
                self._json({"data": [{"id": "fake", "owned_by": "llama.cpp",
                                      "architecture": {"input_modalities": ["text"]}}]})
            elif pfad.endswith("/props"):
                self._json({"default_generation_settings": {"n_ctx": n_ctx},
                            "model_ftype": "Q4_K_M", "chat_template_caps": caps})
            else:
                self.send_error(404)

        def do_POST(self):                                       # noqa: N802
            laenge = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(laenge).decode("utf-8"))
            gesehen.append(payload)
            nachrichten = payload.get("messages") or []
            letzte = nachrichten[-1] if nachrichten else {}
            hat_tool_ergebnis = any(m.get("role") == "tool" for m in nachrichten)
            # Wie ein vernünftiges Modell: liegt der Fakt schon im Prompt, wird das
            # Werkzeug nicht noch einmal gerufen.
            hat_fakten = "Bereits ermittelte Fakten" in json.dumps(nachrichten,
                                                                 ensure_ascii=False)
            if payload.get("tools") and not hat_tool_ergebnis and not hat_fakten:
                self._json({"choices": [{"message": {
                    "role": "assistant", "content": "",
                    "tool_calls": [{"id": "c1", "type": "function",
                                    "function": {"name": "rechnen",
                                                 "arguments": json.dumps({"ausdruck": "6*7"})}}],
                }}], "usage": {"prompt_tokens": 100, "completion_tokens": 10}})
                return
            self._json({"choices": [{"message": {"role": "assistant", "content": "42"}}],
                        "usage": {"prompt_tokens": 120, "completion_tokens": 5}})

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


class ChatTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.sqlite"

    def _starte(self, n_ctx: int, caps: dict):
        self.gesehen: list = []
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _handler(n_ctx, caps, self.gesehen))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        url = f"http://127.0.0.1:{srv.server_address[1]}/v1"
        pfad = Path(self.tmp.name) / "backends.json"
        pfad.write_text(json.dumps({"default": "fake", "backends": {"fake": {
            "base_url": url, "model": "fake", "api_key": "not-needed", "tier": "slim"}}}))
        import os
        os.environ["ALPHECCA_BACKENDS"] = str(pfad)
        self.addCleanup(os.environ.pop, "ALPHECCA_BACKENDS", None)
        from alphecca.chat import Chat
        return Chat("fake", db_pfad=self.db)

    def test_werkzeugrunde_und_antwort(self):
        chat = self._starte(65536, CAPS_65K)
        antwort = chat.antworten("c1", "Was ist 6*7?")
        self.assertEqual(antwort.text, "42")
        self.assertEqual(antwort.aufrufe, 2)                  # Werkzeug, dann Antwort
        self.assertIn("rechnen", antwort.werkzeuge_genutzt)
        # Das Werkzeugergebnis muss im zweiten Aufruf stecken, sonst war es nur Zierde.
        ergebnisse = [m["content"] for m in self.gesehen[1]["messages"] if m.get("role") == "tool"]
        self.assertEqual(ergebnisse, ["42"])

    def test_keine_werkzeuge_unter_8k(self):
        # Tabelle in budget.py: < 8000 Tokens gibt es keine Werkzeuge, nur Chat.
        chat = self._starte(4096, CAPS_8K)
        chat.antworten("c1", "Sag hallo")
        self.assertNotIn("tools", self.gesehen[0])

    def test_genau_drei_werkzeuge_bei_8k(self):
        chat = self._starte(8192, CAPS_8K)
        chat.antworten("c1", "Sag hallo")
        self.assertEqual(len(self.gesehen[0]["tools"]), 3)

    def test_werkzeuge_bei_grossem_fenster(self):
        chat = self._starte(65536, CAPS_65K)
        chat.antworten("c1", "Sag hallo")
        self.assertIn("tools", self.gesehen[0])
        self.assertLessEqual(len(self.gesehen[0]["tools"]), 8)   # Tier slim deckelt

    def test_gedaechtnis_wird_eingehalten(self):
        chat = self._starte(8192, CAPS_8K)
        for i in range(20):
            chat.merken("c1", f"Fakt Nummer {i} " + "x" * 40)
        chat.antworten("c1", "Was weißt du?")
        system = self.gesehen[0]["messages"][0]["content"]
        # Budget bei 8k: 400 Zeichen. Der Block darf nicht darüber hinauswachsen.
        self.assertLessEqual(len(system), len(system.split("Bekanntes über diesen Nutzer:")[0]) + 450)

    def test_verlauf_waechst_und_ist_getrennt(self):
        chat = self._starte(65536, CAPS_65K)
        chat.antworten("c1", "eins")
        chat.antworten("c1", "zwei")
        chat.antworten("c2", "anderer chat")
        self.assertEqual(len(chat.verlauf("c1", 10)), 4)
        self.assertEqual(len(chat.verlauf("c2", 10)), 2)
        self.assertEqual(chat.verlauf_loeschen("c1"), 4)
        self.assertEqual(chat.verlauf("c1", 10), [])

    def test_zeitfrage_wird_nicht_aus_dem_verlauf_beantwortet(self):
        chat = self._starte(65536, CAPS_65K)
        chat.antworten("c1", "Wie spät ist es?")
        erster = len(self.gesehen)
        zweite = chat.antworten("c1", "Wie spät ist es jetzt?")
        # Zweiter Turn: genau EIN Aufruf (kein Werkzeug), und der Wert steht vorab im
        # Prompt — sonst wiederholt das Modell die alte Antwort aus dem Verlauf.
        self.assertEqual(len(self.gesehen), erster + 1)
        self.assertEqual(zweite.aufrufe, 1)
        system = self.gesehen[erster]["messages"][0]["content"]
        self.assertIn("Bereits ermittelte Fakten", system)
        self.assertRegex(system, r"\d{2}:\d{2}")

    def test_hilfreiche_fehlerdiagnose(self):
        pfad = Path(self.tmp.name) / "leer.json"
        pfad.write_text('{"default": "x", "backends": {"x": {"base_url": "http://127.0.0.1:1/v1"'
                        ', "model": "m"}}}')
        import os
        os.environ["ALPHECCA_BACKENDS"] = str(pfad)
        self.addCleanup(os.environ.pop, "ALPHECCA_BACKENDS", None)
        from alphecca.chat import Chat
        with self.assertRaises(RuntimeError) as ctx:
            Chat("x", db_pfad=self.db).antworten("c1", "hallo")
        self.assertIn("nicht erreichbar", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
