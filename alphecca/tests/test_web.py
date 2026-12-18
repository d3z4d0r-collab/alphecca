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

from alphecca import web


class SpracheOhneEndpunktTest(unittest.TestCase):
    """Ohne Eintrag muss das Dashboard sagen, WAS fehlt — und wo es hingehört."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_DB",
                                                   "ALPHECCA_WHISPER_URL", "ALPHECCA_TTS_URL")}
        for name in ("ALPHECCA_WHISPER_URL", "ALPHECCA_TTS_URL"):
            os.environ.pop(name, None)
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALPHECCA_DB"] = str(self.home / "alphecca.sqlite")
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
        anfrage.add_header("X-Alphecca-Token", "t")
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
        anfrage.add_header("X-Alphecca-Token", "t")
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
        self.alt = {k: os.environ.get(k) for k in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_DB")}
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALPHECCA_DB"] = str(self.home / "alphecca.sqlite")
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
        os.environ["ALPHECCA_WHISPER_URL"] = basis
        os.environ["ALPHECCA_TTS_URL"] = basis + "/audio/speech"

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
        os.environ.pop("ALPHECCA_WHISPER_URL", None)
        os.environ.pop("ALPHECCA_TTS_URL", None)

    def test_whisper_leitet_multipart_weiter(self):
        anfrage = urllib.request.Request(self.basis + "/api/whisper", data=b"audio-daten",
                                        method="POST")
        anfrage.add_header("X-Alphecca-Token", "t")
        anfrage.add_header("X-Dateiname", "aufnahme.webm")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            self.assertEqual(json.loads(antwort.read().decode())["text"], "hallo welt")
        gesehen = self.gesehen["/v1/audio/transcriptions"]
        self.assertIn("multipart/form-data", gesehen["art"])
        self.assertIn(b"audio-daten", gesehen["rumpf"])
        self.assertIn(b'name="model"', gesehen["rumpf"])

    def test_schluessel_geht_als_bearer_mit(self):
        """Groq und andere Cloud-Endpunkte brauchen den Key — env: wird aufgelöst."""
        os.environ["ALPHECCA_WHISPER_KEY"] = "env:MEIN_GROQ_KEY"
        os.environ["MEIN_GROQ_KEY"] = "gsk_test_123"
        self.addCleanup(os.environ.pop, "ALPHECCA_WHISPER_KEY", None)
        self.addCleanup(os.environ.pop, "MEIN_GROQ_KEY", None)
        anfrage = urllib.request.Request(self.basis + "/api/whisper", data=b"audio", method="POST")
        anfrage.add_header("X-Alphecca-Token", "t")
        anfrage.add_header("X-Dateiname", "aufnahme.webm")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            antwort.read()
        self.assertEqual(self.gesehen["/v1/audio/transcriptions"]["auth"], "Bearer gsk_test_123")
        # Ohne eigenen User-Agent antwortet Groq mit 403 "Access denied".
        kennung = self.gesehen["/v1/audio/transcriptions"].get("ua") or ""
        self.assertTrue(kennung.startswith("alphecca/"), kennung)

    def test_ohne_schluessel_kein_authorization_header(self):
        anfrage = urllib.request.Request(self.basis + "/api/whisper", data=b"audio", method="POST")
        anfrage.add_header("X-Alphecca-Token", "t")
        anfrage.add_header("X-Dateiname", "aufnahme.webm")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            antwort.read()
        self.assertIsNone(self.gesehen["/v1/audio/transcriptions"]["auth"])

    def test_tts_liefert_audio_zurueck(self):
        rumpf = json.dumps({"text": "hallo"}).encode()
        anfrage = urllib.request.Request(self.basis + "/api/tts", data=rumpf, method="POST")
        anfrage.add_header("X-Alphecca-Token", "t")
        anfrage.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            self.assertEqual(antwort.headers.get("Content-Type"), "audio/wav")
            self.assertTrue(antwort.read().startswith(b"RIFF"))
        self.assertIn(b'"input": "hallo"', self.gesehen["/v1/audio/speech"]["rumpf"])


MP3_STUECK = b"ID3\x03\x00\x00\x00\x00\x00\x00fake-mp3"      # 18 Bytes pro Aufruf


class ErststartTest(unittest.TestCase):
    """Ohne Backend ist die erste Nachricht im Chat die Frage — die Antwort kommt im Chat an."""

    def setUp(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_DB")}
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALPHECCA_DB"] = str(self.home / "alphecca.sqlite")
        self.alt_hoster = web.HOSTER

        aeussere = self
        self.anfragen = []

        class Modellserver(BaseHTTPRequestHandler):
            def log_message(self, format, *args):                     # noqa: A002,A003
                return

            def do_GET(self):                                          # noqa: N802
                aeussere.anfragen.append({"pfad": self.path,
                                          "auth": self.headers.get("Authorization")})
                rumpf = json.dumps({"data": [{"id": "whisper-large-v3"},
                                             {"id": "mein-lokalmodell"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(rumpf)))
                self.end_headers()
                self.wfile.write(rumpf)

        self.modell = ThreadingHTTPServer(("127.0.0.1", 0), Modellserver)
        self.modell.daemon_threads = True
        threading.Thread(target=self.modell.serve_forever, daemon=True).start()
        self.addCleanup(self.modell.server_close)
        self.addCleanup(self.modell.shutdown)
        self.modell_url = f"http://127.0.0.1:{self.modell.server_port}"

        self.server = web.bauen("127.0.0.1", 0, token="t")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.basis = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        web.HOSTER = self.alt_hoster
        web._ONBOARD.clear()
        for schluessel, wert in self.alt.items():
            if wert is None:
                os.environ.pop(schluessel, None)
            else:
                os.environ[schluessel] = wert

    def _sprechen(self, text):
        anfrage = urllib.request.Request(self.basis + "/api/chat",
                                         data=json.dumps({"text": text}).encode(), method="POST")
        anfrage.add_header("X-Alphecca-Token", "t")
        anfrage.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return json.loads(antwort.read().decode())

    def _status(self):
        anfrage = urllib.request.Request(self.basis + "/api/status?schnell=1")
        anfrage.add_header("X-Alphecca-Token", "t")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return json.loads(antwort.read().decode())

    def _backends(self):
        ziel = self.home / "backends.json"
        return json.loads(ziel.read_text(encoding="utf-8")) if ziel.exists() else {}

    def test_status_ist_uneingerichtet_und_kann_die_frage(self):
        daten = self._status()
        self.assertFalse(daten["eingerichtet"])
        self.assertIn("Backend", daten["frage"])
        self.assertIn("API-Key", daten["frage"])
        self.assertEqual(self._backends(), {})

    def test_erste_nachricht_ist_die_frage(self):
        antwort = self._sprechen("hallo?")
        self.assertIn("Was hast du?", antwort["antwort"])
        self.assertFalse(antwort["eingerichtet"])
        self.assertEqual(antwort["quittung"], "")      # kein Modellaufruf, keine Quittung

    def test_adresse_wird_im_chat_eingetragen(self):
        antwort = self._sprechen(self.modell_url)
        self.assertIn("mein-lokalmodell", antwort["antwort"])
        self.assertTrue(antwort["eingerichtet"])
        datei = self._backends()
        self.assertEqual(datei["default"], "lokal")
        eintrag = datei["backends"]["lokal"]
        self.assertEqual(eintrag["base_url"], self.modell_url + "/v1")
        self.assertEqual(eintrag["model"], "mein-lokalmodell")   # whisper wird übersprungen
        self.assertTrue(self._status()["eingerichtet"])

    def test_adresse_ohne_http_wird_ergaenzt(self):
        ohne_schema = self.modell_url.replace("http://", "")
        self.assertIn("mein-lokalmodell", self._sprechen(ohne_schema)["antwort"])
        self.assertEqual(self._backends()["backends"]["lokal"]["base_url"], self.modell_url + "/v1")

    def test_key_wird_erkannt_und_landet_nicht_in_backends_json(self):
        web.HOSTER = (("tst_", "Testhost", self.modell_url + "/v1"),)
        schluessel = "tst_" + "a" * 30
        antwort = self._sprechen(schluessel)
        self.assertIn("Testhost", antwort["antwort"])
        self.assertIn("keys.json", antwort["antwort"])
        datei = self._backends()
        eintrag = list(datei["backends"].values())[0]
        self.assertTrue(str(eintrag["api_key"]).startswith("config:"))
        self.assertNotIn(schluessel, json.dumps(datei))
        self.assertEqual(self.anfragen[-1]["auth"], "Bearer " + schluessel)

    def test_unbrauchbare_eingabe_fragt_nochmal(self):
        erst = self._sprechen("keine Ahnung")
        self.assertIn("Was hast du?", erst["antwort"])
        self.assertNotIn("Damit komme ich nicht weiter", erst["antwort"])   # höflich beim ersten Mal
        zweit = self._sprechen("immer noch keine Ahnung")
        self.assertIn("Damit komme ich nicht weiter", zweit["antwort"])
        self.assertEqual(self._backends(), {})

    def test_unbekannter_hoster_bekommt_die_frage(self):
        antwort = self._sprechen("xyz_" + "b" * 40)
        self.assertIn("Was hast du?", antwort["antwort"])

    def test_erreichbare_adresse_ohne_modell_fragt_nach_dem_namen(self):
        antwort = self._sprechen("http://127.0.0.1:1/v1")   # antwortet nicht
        self.assertIn("Modellnamen", antwort["antwort"])
        self.assertEqual(self._backends(), {})
        danach = self._sprechen("qwen3-4b")
        self.assertIn("qwen3-4b", danach["antwort"])
        self.assertEqual(self._backends()["backends"]["lokal"]["model"], "qwen3-4b")


class EinstellungenTest(unittest.TestCase):
    """Endpunkte eintragen: das Dashboard schreibt backends.json, ohne Geheimnisse zurückzugeben."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_DB",
                                                   "ALPHECCA_WHISPER_URL", "ALPHECCA_TTS_URL")}
        for name in ("ALPHECCA_WHISPER_URL", "ALPHECCA_TTS_URL"):
            os.environ.pop(name, None)
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALPHECCA_DB"] = str(self.home / "alphecca.sqlite")
        (self.home / "backends.json").write_text(json.dumps({
            "default": "rig",
            "backends": {"rig": {"base_url": "http://192.0.2.10:1234/v1",
                                 "model": "gemma4-26b", "api_key": "env:MEIN_KEY"}},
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

    def _get(self):
        anfrage = urllib.request.Request(self.basis + "/api/einstellungen")
        anfrage.add_header("X-Alphecca-Token", "t")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return json.loads(antwort.read().decode())

    def _post(self, koerper):
        anfrage = urllib.request.Request(self.basis + "/api/einstellungen",
                                         data=json.dumps(koerper).encode(), method="POST")
        anfrage.add_header("X-Alphecca-Token", "t")
        anfrage.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return json.loads(antwort.read().decode())

    def _datei(self):
        return json.loads((self.home / "backends.json").read_text(encoding="utf-8"))

    def test_lesen_zeigt_werte_ohne_klartext_key(self):
        daten = self._get()
        self.assertEqual(daten["backend"]["base_url"], "http://192.0.2.10:1234/v1")
        self.assertTrue(daten["backend"]["api_key"]["gesetzt"])
        self.assertEqual(daten["backend"]["api_key"]["verweis"], "env:MEIN_KEY")
        self.assertNotIn("sk-", json.dumps(daten))
        self.assertIn("backends.json", daten["datei"])

    def test_klartext_key_wird_nie_zurueckgegeben(self):
        datei = self._datei()
        datei["backends"]["rig"]["api_key"] = "sk-geheim-123"
        (self.home / "backends.json").write_text(json.dumps(datei), encoding="utf-8")
        daten = self._get()
        self.assertNotIn("sk-geheim-123", json.dumps(daten))
        self.assertEqual(daten["backend"]["api_key"]["verweis"], "***")

    def test_sprache_eintragen_laesst_backend_unberuehrt(self):
        self._post({"sprache": {"tts_art": "google", "tts_sprache": "de"}})
        datei = self._datei()
        self.assertEqual(datei["backends"]["rig"]["model"], "gemma4-26b")
        self.assertEqual(datei["sprache"], {"tts_art": "google", "tts_sprache": "de"})

    def test_leerer_key_behaelt_den_alten(self):
        self._post({"backend": {"base_url": "http://127.0.0.1:8080/v1", "api_key": ""}})
        self.assertEqual(self._datei()["backends"]["rig"]["api_key"], "env:MEIN_KEY")

    def test_ohne_http_wird_abgelehnt(self):
        with self.assertRaises(urllib.error.HTTPError) as fehler:
            self._post({"backend": {"base_url": "192.0.2.10:1234"}})
        self.assertEqual(fehler.exception.code, 400)
        self.assertIn("http://", fehler.exception.read().decode())
        self.assertEqual(self._datei()["backends"]["rig"]["base_url"],
                         "http://192.0.2.10:1234/v1")

    def test_tts_openai_ist_vorgabe_und_steht_nicht_in_der_datei(self):
        self._post({"sprache": {"tts_art": "openai", "tts_url": "http://127.0.0.1:8086/v1/audio/speech"}})
        block = self._datei()["sprache"]
        self.assertNotIn("tts_art", block)
        self.assertEqual(block["tts_url"], "http://127.0.0.1:8086/v1/audio/speech")

    def test_status_kennt_den_neuen_endpunkt_sofort(self):
        daten = self._post({"sprache": {"tts_art": "google"}})
        self.assertTrue(daten["status"]["sprache"]["tts"]["gesetzt"])
        self.assertEqual(daten["status"]["sprache"]["tts"]["art"], "google")

    def test_leere_eingabe_wird_abgelehnt(self):
        with self.assertRaises(urllib.error.HTTPError) as fehler:
            self._post({"backend": {"base_url": ""}})
        self.assertEqual(fehler.exception.code, 400)
        self.assertIn("base_url", fehler.exception.read().decode())


class GoogleTtsTest(unittest.TestCase):
    """Google Translate TTS: kein JSON, keine Key-Verwaltung, dafür Stücke aneinandergehängt."""

    def setUp(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_DB",
                                                   "ALPHECCA_TTS_URL", "ALPHECCA_WHISPER_URL")}
        for name in ("ALPHECCA_TTS_URL", "ALPHECCA_WHISPER_URL"):
            os.environ.pop(name, None)
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        os.environ["ALPHECCA_DB"] = str(self.home / "alphecca.sqlite")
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
        anfrage.add_header("X-Alphecca-Token", "t")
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
        self.assertTrue(self.anfragen[0]["ua"].startswith("alphecca/"))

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
        self.alt = {k: os.environ.get(k) for k in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_DB")}
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_DB"] = str(self.home / "alphecca.sqlite")
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        # Eingerichtet, damit der Chat-Pfad läuft und nicht das Onboarding antwortet.
        (self.home / "backends.json").write_text(json.dumps({
            "default": "lokal",
            "backends": {"lokal": {"base_url": "http://192.0.2.10:1234/v1", "model": "test"}},
        }), encoding="utf-8")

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
            anfrage.add_header("X-Alphecca-Token", token or self.token)
        if rumpf:
            anfrage.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(anfrage, timeout=15) as antwort:
                return antwort.status, antwort.read().decode("utf-8")
        except urllib.error.HTTPError as fehler:
            return fehler.code, fehler.read().decode("utf-8")

    # ---- Tests -------------------------------------------------------------------------
    def test_schmales_fenster_hat_eine_eigene_regel(self):
        """Im Vorschau-Pane ist das Fenster schmal — die Seitenleiste muss weichen, nicht die Eingabe."""
        code, roh = self._ruf("/")
        self.assertEqual(code, 200)
        self.assertIn("@media (max-width:820px)", roh)
        self.assertIn("flex-direction:column", roh)      # Seitenleiste nach oben
        self.assertIn("min-width:0", roh)                # Textfeld darf schrumpfen, nicht verschwinden

    def test_startkarte_und_rezept_klappe(self):
        """Startkarte füllt die Eingabe, verschwindet beim Senden; das Rezept steckt in einer Klappe.

        Beides war 0.11.1 nur im Browser geprüft (HANDOVER: „Kein Test deckt die Startkarte/
        `<details>`-Klappe ab"). Wer das Markup umbaut, verliert es sonst still.
        """
        code, roh = self._ruf("/")
        self.assertEqual(code, 200)
        # Startkarte: Titel, Hinweis und genau drei klickbare Vorschläge.
        self.assertIn('id="start"', roh)
        self.assertIn('class="start-titel"', roh)
        self.assertEqual(roh.count('class="vorschlag"'), 3)
        self.assertIn("Was kannst du?", roh)
        # Klick füllt die Eingabe (kein Auto-Senden), Senden entfernt die Karte.
        self.assertIn("EINGABE.value = k.textContent", roh)
        self.assertIn('querySelector("#start")', roh)
        self.assertIn("start.remove()", roh)
        # Rezept: zugeklappte Klappe, kein offener JSON-Kasten in der Seitenleiste.
        self.assertIn('<details class="hinweis-kasten" id="sprache-hinweis"', roh)
        self.assertIn("<summary>Rezept für backends.json</summary>", roh)
        self.assertIn('id="sprache-rezept"', roh)
        self.assertIn('id="sprache-hinweis" style="display:none"', roh)

    def test_seite_enthaelt_token(self):
        code, seite = self._ruf("/", token=False)
        self.assertEqual(code, 200)
        self.assertIn("alphecca", seite.lower())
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
        self.assertTrue(daten["version"].startswith("alphecca "))
        self.assertIn("fakten", daten)
        self.assertIn("eingerichtet", daten)
        # Backend nicht erreichbar: trotzdem Status, nur ohne Verbindung
        self.assertFalse(daten["backend"]["erreichbar"])
        self.assertEqual(daten["backend"]["modell"], "test")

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
        from alphecca import chat as chat_mod

        klasse = chat_mod.Chat

        class Attrappe:
            def __init__(self, *a, **k):
                pass

            def antworten(self, chat_id, text, bild=None):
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

    def test_bild_upload_landet_beim_chat(self):
        import base64
        from alphecca import chat as chat_mod

        klasse = chat_mod.Chat
        gesehen = {}

        class Attrappe:
            def __init__(self, *a, **k):
                pass

            def antworten(self, chat_id, text, bild=None):
                gesehen["bild"] = bild
                return chat_mod.Antwort("ok", 1, 10, 1, 0.0, [])

        chat_mod.Chat = Attrappe                                # type: ignore[assignment]
        self.addCleanup(setattr, chat_mod, "Chat", klasse)
        png = bytes([0x89]) + b"PNG\r\n\x1a\n" + b"0" * 40
        code, roh = self._ruf("/api/chat", "POST", {
            "chat": "t3", "text": "Was ist das?",
            "bild": {"name": "foto.png",
                     "daten": "data:image/png;base64," + base64.b64encode(png).decode()}})
        self.assertEqual(code, 200)
        self.assertTrue(gesehen["bild"])
        ziel = Path(gesehen["bild"])
        self.assertTrue(ziel.is_file())
        self.assertEqual(ziel.parent.name, "bilder")
        self.assertEqual(ziel.read_bytes(), png)

    def test_bild_ohne_bilddaten_wird_abgelehnt(self):
        code, roh = self._ruf("/api/chat", "POST", {
            "chat": "t4", "text": "Was ist das?",
            "bild": {"name": "x.png", "daten": "kein datenurl"}})
        self.assertEqual(code, 400)
        self.assertIn("Bild nicht", json.loads(roh)["fehler"])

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
        from alphecca import chat as chat_mod

        klasse = chat_mod.Chat
        gesehen = {}

        class Attrappe:
            def __init__(self, *a, **k):
                pass

            def antworten(self, chat_id, text, bild=None):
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


class LanTokenTest(unittest.TestCase):
    """`--host 0.0.0.0`: das HTML darf das Token nicht mehr an jeden im Netz ausliefern.

    Vorher lieferte `GET /` die Seite samt `const TOKEN = "…"` an jeden, der die Adresse kannte —
    und mit diesem Token war die ganze API offen. Jetzt kommt ohne Token nur das Anmeldefeld.
    """

    def setUp(self):
        self.token = "geheim-0815"
        self.server = web.bauen("0.0.0.0", 0, token=self.token)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.basis = f"http://127.0.0.1:{self.server.server_port}"

    def _ruf(self, pfad: str, methode: str = "GET", daten: Optional[dict] = None,
             kopf: Optional[dict] = None):
        rumpf = json.dumps(daten).encode() if daten is not None else None
        anfrage = urllib.request.Request(self.basis + pfad, data=rumpf, method=methode)
        if rumpf:
            anfrage.add_header("Content-Type", "application/json")
        for name, wert in (kopf or {}).items():
            anfrage.add_header(name, wert)
        try:
            with urllib.request.urlopen(anfrage, timeout=15) as antwort:
                return antwort.status, antwort.read().decode("utf-8"), antwort.headers.get("Set-Cookie")
        except urllib.error.HTTPError as fehler:
            return fehler.code, fehler.read().decode("utf-8"), fehler.headers.get("Set-Cookie")

    def test_seite_ist_ohne_token_gesperrt(self):
        code, roh, _ = self._ruf("/")
        self.assertEqual(code, 401)
        self.assertNotIn(self.token, roh)               # genau das war der Fehler
        self.assertIn('id="token"', roh)                # stattdessen das Anmeldefeld

    def test_falsches_token_setzt_kein_cookie(self):
        code, _, kopf = self._ruf("/api/anmelden", "POST", {"token": "falsch"})
        self.assertEqual(code, 401)
        self.assertIsNone(kopf)

    def test_anmelden_setzt_httponly_cookie_und_oeffnet_die_seite(self):
        code, _, kopf = self._ruf("/api/anmelden", "POST", {"token": self.token})
        self.assertEqual(code, 200)
        self.assertIn("alphecca_token=", kopf)
        self.assertIn("HttpOnly", kopf)
        self.assertIn("SameSite=Strict", kopf)
        code, roh, _ = self._ruf("/", kopf={"Cookie": f"alphecca_token={self.token}"})
        self.assertEqual(code, 200)
        self.assertIn(self.token, roh)
        self.assertNotIn("__TOKEN__", roh)

    def test_cookie_oeffnet_die_seite_aber_nicht_die_api(self):
        code, _, _ = self._ruf("/api/status", kopf={"Cookie": f"alphecca_token={self.token}"})
        self.assertEqual(code, 401)
        code, _, _ = self._ruf("/api/status", kopf={"X-Alphecca-Token": self.token})
        self.assertEqual(code, 200)

    def test_loopback_liefert_weiter_ohne_anmeldung(self):
        server = web.bauen("127.0.0.1", 0, token="lokal")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=15) as a:
            self.assertEqual(a.status, 200)
            self.assertIn("lokal", a.read().decode("utf-8"))