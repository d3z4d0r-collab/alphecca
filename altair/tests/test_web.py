"""Dashboard: prüft die Endpunkte, die ein Nutzer wirklich anfasst.

Der Server läuft dabei echt auf einem freien Port in einem Thread — kein Mock des HTTP-Teils, denn
genau dort sitzen die Fehler, die man beim Klicken merkt (Token, JSON, Status, Löschen).
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

from altair import web


class SpracheOhneEndpunktTest(unittest.TestCase):
    """Ohne Eintrag muss das Dashboard sagen, WAS fehlt — und wo es hingehört."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALTAIR_HOME", "ALTAIR_BACKENDS", "ALTAIR_DB",
                                                   "ALTAIR_WHISPER_URL", "ALTAIR_TTS_URL")}
        for name in ("ALTAIR_WHISPER_URL", "ALTAIR_TTS_URL"):
            os.environ.pop(name, None)
        os.environ["ALTAIR_HOME"] = str(self.home)
        os.environ["ALTAIR_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALTAIR_DB"] = str(self.home / "altair.sqlite")
        self.server = web.bauen("127.0.0.1", 0, token="t")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.basis = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        for schluessel, wert in self.alt.items():
            if wert is None:
                os.environ.pop(schluessel, None)
            else:
                os.environ[schluessel] = wert

    def _ruf(self, pfad, methode="GET", daten=None):
        rumpf = json.dumps(daten).encode() if daten is not None else None
        anfrage = urllib.request.Request(self.basis + pfad, data=rumpf, method=methode)
        anfrage.add_header("X-Altair-Token", "t")
        if rumpf:
            anfrage.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(anfrage, timeout=20) as antwort:
                return antwort.status, antwort.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as fehler:
            return fehler.code, fehler.read().decode("utf-8", "replace")

    def test_status_zeigt_platzhalter_und_beispiel(self):
        code, roh = self._ruf("/api/status")
        self.assertEqual(code, 200)
        sprache = json.loads(roh)["sprache"]
        self.assertFalse(sprache["whisper"]["gesetzt"])
        self.assertFalse(sprache["tts"]["gesetzt"])
        self.assertIn("whisper_url", sprache["beispiel"])
        self.assertIn("tts_url", sprache["beispiel"])

    def test_whisper_ohne_endpunkt_sagt_wohin(self):
        anfrage = urllib.request.Request(self.basis + "/api/whisper", data=b"RIFFxxxx",
                                        method="POST")
        anfrage.add_header("X-Altair-Token", "t")
        anfrage.add_header("X-Dateiname", "aufnahme.webm")
        try:
            urllib.request.urlopen(anfrage, timeout=20)
            self.fail("hätte 501 sein müssen")
        except urllib.error.HTTPError as fehler:
            self.assertEqual(fehler.code, 501)
            daten = json.loads(fehler.read().decode())
            self.assertIn("nicht eingerichtet", daten["fehler"])
            self.assertIn("sprache.whisper_url", daten["hinweis"])

    def test_tts_ohne_endpunkt_sagt_wohin(self):
        code, roh = self._ruf("/api/tts", "POST", {"text": "hallo"})
        self.assertEqual(code, 501)
        daten = json.loads(roh)
        self.assertIn("nicht eingerichtet", daten["fehler"])
        self.assertIn("sprache.tts_url", daten["hinweis"])


class SpracheMitEndpunktTest(unittest.TestCase):
    """Mit gesetztem Endpunkt muss der Umweg wirklich funktionieren — gegen einen echten Server."""

    def setUp(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALTAIR_HOME", "ALTAIR_BACKENDS", "ALTAIR_DB")}
        os.environ["ALTAIR_HOME"] = str(self.home)
        os.environ["ALTAIR_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALTAIR_DB"] = str(self.home / "altair.sqlite")
        self.gesehen = {}

        aeussere = self

        class SprachServer(BaseHTTPRequestHandler):
            def log_message(self, format, *args):                     # noqa: A002,A003
                return

            def do_POST(self):                                        # noqa: N802
                laenge = int(self.headers.get("Content-Length") or 0)
                rumpf = self.rfile.read(laenge)
                aeussere.gesehen[self.path] = {"rumpf": rumpf,
                                               "art": self.headers.get("Content-Type"),
                                               "auth": self.headers.get("Authorization"),
                                               "ua": self.headers.get("User-Agent")}
                if self.path.endswith("/audio/transcriptions"):
                    antwort = json.dumps({"text": "hallo welt"}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                else:
                    antwort = b"RIFF0024WAVEfmt "
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(antwort)))
                self.end_headers()
                self.wfile.write(antwort)

        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), SprachServer)
        self.fake.daemon_threads = True
        threading.Thread(target=self.fake.serve_forever, daemon=True).start()
        self.addCleanup(self.fake.server_close)
        self.addCleanup(self.fake.shutdown)
        basis = f"http://127.0.0.1:{self.fake.server_port}/v1"
        os.environ["ALTAIR_WHISPER_URL"] = basis
        os.environ["ALTAIR_TTS_URL"] = basis + "/audio/speech"

        self.server = web.bauen("127.0.0.1", 0, token="t")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.basis = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        for schluessel, wert in self.alt.items():
            if wert is None:
                os.environ.pop(schluessel, None)
            else:
                os.environ[schluessel] = wert
        os.environ.pop("ALTAIR_WHISPER_URL", None)
        os.environ.pop("ALTAIR_TTS_URL", None)

    def test_whisper_leitet_multipart_weiter(self):
        anfrage = urllib.request.Request(self.basis + "/api/whisper", data=b"audio-daten",
                                        method="POST")
        anfrage.add_header("X-Altair-Token", "t")
        anfrage.add_header("X-Dateiname", "aufnahme.webm")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            self.assertEqual(json.loads(antwort.read().decode())["text"], "hallo welt")
        gesehen = self.gesehen["/v1/audio/transcriptions"]
        self.assertIn("multipart/form-data", gesehen["art"])
        self.assertIn(b"audio-daten", gesehen["rumpf"])
        self.assertIn(b'name="model"', gesehen["rumpf"])

    def test_schluessel_geht_als_bearer_mit(self):
        """Groq und andere Cloud-Endpunkte brauchen den Key — env: wird aufgelöst."""
        os.environ["ALTAIR_WHISPER_KEY"] = "env:MEIN_GROQ_KEY"
        os.environ["MEIN_GROQ_KEY"] = "gsk_test_123"
        self.addCleanup(os.environ.pop, "ALTAIR_WHISPER_KEY", None)
        self.addCleanup(os.environ.pop, "MEIN_GROQ_KEY", None)
        anfrage = urllib.request.Request(self.basis + "/api/whisper", data=b"audio", method="POST")
        anfrage.add_header("X-Altair-Token", "t")
        anfrage.add_header("X-Dateiname", "aufnahme.webm")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            antwort.read()
        self.assertEqual(self.gesehen["/v1/audio/transcriptions"]["auth"], "Bearer gsk_test_123")
        # Ohne eigenen User-Agent antwortet Groq mit 403 "Access denied".
        kennung = self.gesehen["/v1/audio/transcriptions"].get("ua") or ""
        self.assertTrue(kennung.startswith("altair/"), kennung)

    def test_ohne_schluessel_kein_authorization_header(self):
        anfrage = urllib.request.Request(self.basis + "/api/whisper", data=b"audio", method="POST")
        anfrage.add_header("X-Altair-Token", "t")
        anfrage.add_header("X-Dateiname", "aufnahme.webm")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            antwort.read()
        self.assertIsNone(self.gesehen["/v1/audio/transcriptions"]["auth"])

    def test_tts_liefert_audio_zurueck(self):
        rumpf = json.dumps({"text": "hallo"}).encode()
        anfrage = urllib.request.Request(self.basis + "/api/tts", data=rumpf, method="POST")
        anfrage.add_header("X-Altair-Token", "t")
        anfrage.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            self.assertEqual(antwort.headers.get("Content-Type"), "audio/wav")
            self.assertTrue(antwort.read().startswith(b"RIFF"))
        self.assertIn(b'"input": "hallo"', self.gesehen["/v1/audio/speech"]["rumpf"])


MP3_STUECK = b"ID3\x03\x00\x00\x00\x00\x00\x00fake-mp3"      # 18 Bytes pro Aufruf


class GoogleTtsTest(unittest.TestCase):
    """Google Translate TTS: kein JSON, keine Key-Verwaltung, dafür Stücke aneinandergehängt."""

    def setUp(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALTAIR_HOME", "ALTAIR_BACKENDS", "ALTAIR_DB",
                                                   "ALTAIR_TTS_URL", "ALTAIR_WHISPER_URL")}
        for name in ("ALTAIR_TTS_URL", "ALTAIR_WHISPER_URL"):
            os.environ.pop(name, None)
        os.environ["ALTAIR_HOME"] = str(self.home)
        os.environ["ALTAIR_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALTAIR_DB"] = str(self.home / "altair.sqlite")
        self.anfragen = []

        aeussere = self

        class Google(BaseHTTPRequestHandler):
            def log_message(self, format, *args):                     # noqa: A002,A003
                return

            def do_GET(self):                                          # noqa: N802
                aeussere.anfragen.append({"pfad": self.path,
                                          "ua": self.headers.get("User-Agent")})
                rumpf = MP3_STUECK
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(rumpf)))
                self.end_headers()
                self.wfile.write(rumpf)

        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), Google)
        self.fake.daemon_threads = True
        threading.Thread(target=self.fake.serve_forever, daemon=True).start()
        self.addCleanup(self.fake.server_close)
        self.addCleanup(self.fake.shutdown)
        basis = f"http://127.0.0.1:{self.fake.server_port}/translate_tts"
        (self.home / "backends.json").write_text(json.dumps({
            "default": "lokal",
            "backends": {"lokal": {"base_url": "http://127.0.0.1:1/v1", "model": "x"}},
            "sprache": {"tts_art": "google", "tts_sprache": "de", "tts_url": basis},
        }), encoding="utf-8")

        self.server = web.bauen("127.0.0.1", 0, token="t")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.basis = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        for schluessel, wert in self.alt.items():
            if wert is None:
                os.environ.pop(schluessel, None)
            else:
                os.environ[schluessel] = wert

    def _tts(self, text):
        rumpf = json.dumps({"text": text}).encode()
        anfrage = urllib.request.Request(self.basis + "/api/tts", data=rumpf, method="POST")
        anfrage.add_header("X-Altair-Token", "t")
        anfrage.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return antwort.headers.get("Content-Type"), antwort.read()

    def test_kurzer_text_geht_in_einem_aufruf(self):
        art, audio = self._tts("Hallo Welt")
        self.assertEqual(art, "audio/mpeg")
        self.assertTrue(audio.startswith(b"ID3"))
        self.assertEqual(len(self.anfragen), 1)
        self.assertIn("tl=de", self.anfragen[0]["pfad"])
        self.assertIn("q=Hallo%20Welt", self.anfragen[0]["pfad"])
        self.assertTrue(self.anfragen[0]["ua"].startswith("altair/"))

    def test_langer_text_wird_gestueckelt(self):
        art, audio = self._tts("Wort " * 200)          # 1.000 Zeichen
        self.assertEqual(art, "audio/mpeg")
        self.assertGreater(len(self.anfragen), 1)      # mehrere Aufrufe
        self.assertEqual(len(audio), len(MP3_STUECK) * len(self.anfragen))
        for anfrage in self.anfragen:
            self.assertLessEqual(len(anfrage["pfad"]), 400)

    def test_stuecke_bleiben_an_wortgrenzen(self):
        stuecke = web._text_stuecke("a" * 30 + " " + "b" * 30, groesse=40)
        self.assertEqual(stuecke, ["a" * 30, "b" * 30])


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALTAIR_HOME", "ALTAIR_BACKENDS", "ALTAIR_DB")}
        os.environ["ALTAIR_HOME"] = str(self.home)
        os.environ["ALTAIR_DB"] = str(self.home / "altair.sqlite")
        os.environ["ALTAIR_BACKENDS"] = str(self.home / "backends.json")

        self.server = web.bauen("127.0.0.1", 0, token="testtoken")
        self.token = "testtoken"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.basis = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        for schluessel, wert in self.alt.items():
            if wert is None:
                os.environ.pop(schluessel, None)
            else:
                os.environ[schluessel] = wert

    # ---- Hilfen ------------------------------------------------------------------------
    def _ruf(self, pfad: str, methode: str = "GET", daten: Optional[dict] = None,
             token: Any = None):
        rumpf = json.dumps(daten).encode() if daten is not None else None
        anfrage = urllib.request.Request(self.basis + pfad, data=rumpf, method=methode)
        if token is not False:
            anfrage.add_header("X-Altair-Token", token or self.token)
        if rumpf:
            anfrage.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(anfrage, timeout=15) as antwort:
                return antwort.status, antwort.read().decode("utf-8")
        except urllib.error.HTTPError as fehler:
            return fehler.code, fehler.read().decode("utf-8")

    # ---- Tests -------------------------------------------------------------------------
    def test_seite_enthaelt_token(self):
        code, seite = self._ruf("/", token=False)
        self.assertEqual(code, 200)
        self.assertIn("altair", seite.lower())
        self.assertIn(self.token, seite)          # das HTML muss sich selbst authentifizieren
        self.assertNotIn("__TOKEN__", seite)

    def test_api_ohne_token_ist_gesperrt(self):
        code, _ = self._ruf("/api/status", token=False)
        self.assertEqual(code, 401)
        code, _ = self._ruf("/api/status", token="falsch")
        self.assertEqual(code, 401)

    def test_status_liefert_json_ohne_absturz(self):
        code, roh = self._ruf("/api/status")
        self.assertEqual(code, 200)
        daten = json.loads(roh)
        self.assertTrue(daten["version"].startswith("altair "))
        self.assertIn("fakten", daten)
        # ohne backends.json muss der Status trotzdem stehen, nur ohne Backend
        self.assertIn("fehler", daten["backend"])
        self.assertIn("eingerichtet", daten["backend"]["fehler"])

    def test_fakt_merken_auflisten_vergessen(self):
        code, roh = self._ruf("/api/memory", "POST", {"text": "ich teste das dashboard", "global": True})
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(roh)["neu"])

        code, roh = self._ruf("/api/memory")
        self.assertEqual(code, 200)
        fakten = json.loads(roh)["fakten"]
        self.assertEqual(len(fakten), 1)
        self.assertEqual(fakten[0]["text"], "ich teste das dashboard")
        self.assertEqual(fakten[0]["bereich"], "global")

        code, _ = self._ruf(f"/api/memory/{fakten[0]['id']}", "DELETE")
        self.assertEqual(code, 200)
        _, roh = self._ruf("/api/memory")
        self.assertEqual(json.loads(roh)["fakten"], [])

        code, _ = self._ruf("/api/memory/999", "DELETE")
        self.assertEqual(code, 404)

    def test_chat_geht_durch_den_server(self):
        from altair import chat as chat_mod

        klasse = chat_mod.Chat

        class Attrappe:
            def __init__(self, *a, **k):
                pass

            def antworten(self, chat_id, text):
                return chat_mod.Antwort(f"Antwort auf {text}", 1, 120, 4, 0.0, [])

        chat_mod.Chat = Attrappe                                # type: ignore[assignment]
        self.addCleanup(setattr, chat_mod, "Chat", klasse)

        code, roh = self._ruf("/api/chat", "POST", {"chat": "t1", "text": "hallo"})
        self.assertEqual(code, 200)
        daten = json.loads(roh)
        self.assertEqual(daten["antwort"], "Antwort auf hallo")
        self.assertIn("[TURN] 1 Aufruf(e)", daten["quittung"])

        code, roh = self._ruf("/api/chat", "POST", {"chat": "t1", "text": "  "})
        self.assertEqual(code, 400)

    def test_unbekannter_pfad_ist_404(self):
        code, _ = self._ruf("/api/gibtsnicht")
        self.assertEqual(code, 404)

    # ---- Dateien -----------------------------------------------------------------------
    def test_datei_hochladen_auflisten_loeschen(self):
        code, roh = self._ruf("/api/dateien", "POST",
                              {"name": "notizen.md", "inhalt": "# Titel\nInhalt"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(roh)["name"], "notizen.md")

        code, roh = self._ruf("/api/dateien")
        self.assertEqual(code, 200)
        dateien = json.loads(roh)["dateien"]
        self.assertEqual([d["name"] for d in dateien], ["notizen.md"])
        self.assertGreater(dateien[0]["zeichen"], 5)

        code, _ = self._ruf("/api/dateien/notizen.md", "DELETE")
        self.assertEqual(code, 200)
        _, roh = self._ruf("/api/dateien")
        self.assertEqual(json.loads(roh)["dateien"], [])

        code, _ = self._ruf("/api/dateien/gibtsnicht.md", "DELETE")
        self.assertEqual(code, 404)

    def test_dateiname_wird_entschaerft(self):
        """Pfadangaben dürfen nicht aus dem Datenordner herausführen."""
        code, roh = self._ruf("/api/dateien", "POST",
                              {"name": "../../boese.txt", "inhalt": "x"})
        self.assertEqual(code, 200)
        name = json.loads(roh)["name"]
        self.assertNotIn("/", name)
        self.assertNotIn("..", name)
        self.assertFalse((self.home / ".." / "boese.txt").exists())

    def test_zu_grosse_datei_wird_abgelehnt(self):
        gross = "x" * (web.MAX_DATEI_BYTES + 10)
        code, roh = self._ruf("/api/dateien", "POST", {"name": "gross.txt", "inhalt": gross})
        self.assertEqual(code, 400)
        self.assertIn("zu groß", json.loads(roh)["fehler"])

    def test_datei_landet_im_prompt(self):
        self._ruf("/api/dateien", "POST",
                  {"name": "vertrag.md", "inhalt": "Kündigungsfrist: 3 Monate."})
        from altair import chat as chat_mod

        klasse = chat_mod.Chat
        gesehen = {}

        class Attrappe:
            def __init__(self, *a, **k):
                pass

            def antworten(self, chat_id, text):
                gesehen["prompt"] = text
                return chat_mod.Antwort("ok", 1, 10, 1, 0.0, [])

        chat_mod.Chat = Attrappe                                # type: ignore[assignment]
        self.addCleanup(setattr, chat_mod, "Chat", klasse)

        code, roh = self._ruf("/api/chat", "POST",
                              {"chat": "t2", "text": "Was steht in @datei:vertrag.md ?"})
        self.assertEqual(code, 200)
        self.assertIn("Kündigungsfrist: 3 Monate.", gesehen["prompt"])
        self.assertIn("[Datei vertrag.md]", gesehen["prompt"])
        self.assertIn("Was steht in", gesehen["prompt"])          # Frage bleibt erhalten
        self.assertEqual(json.loads(roh)["dateien"], ["vertrag.md"])

    def test_fehlende_datei_wird_benannt(self):
        text, benutzt = web.datei_kontext("@datei:gibtsnicht.txt bitte lesen")
        self.assertIn("nicht gefunden", text)
        self.assertEqual(benutzt, [])
