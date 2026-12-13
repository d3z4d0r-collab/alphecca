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
