"""Backend-Erkennung gegen einen echten HTTP-Server — kein Mock, keine Netzabhängigkeit.

Der Testserver spielt drei Sorten Backend: llama.cpp mit /props, ein Backend ohne /props
(wie LM Studio), und einen toten Port. Damit ist bewiesen, dass die Erkennung nicht nur auf
dem Rig funktioniert, wo ich sie von Hand ausprobiert habe.
"""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from alphecca import backend, registry

PROPS = {
    "default_generation_settings": {"n_ctx": 8192},
    "model_ftype": "Q4_K_M",
    "chat_template_caps": {
        "supports_tools": True,
        "supports_parallel_tool_calls": False,
        "supports_system_role": True,
        "supports_reasoning_effort": False,
    },
}
MODELLE = {
    "data": [{
        "id": "fake-8b",
        "owned_by": "llama.cpp",
        "architecture": {"input_modalities": ["text"]},
    }]
}


def _handler(mit_props: bool):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):                                       # noqa: N802
            if self.path.rstrip("/") in ("/v1/models", "/models"):
                self._json(MODELLE)
            elif self.path.rstrip("/") == "/props" and mit_props:
                self._json(PROPS)
            else:
                self.send_error(404)

        def _json(self, daten):
            roh = json.dumps(daten).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)

        def log_message(self, *a):                              # ruhig bleiben
            pass

    return H


def _starte(mit_props: bool):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _handler(mit_props))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/v1"


class BackendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv_props, cls.url_props = _starte(mit_props=True)
        cls.srv_ohne, cls.url_ohne = _starte(mit_props=False)

    @classmethod
    def tearDownClass(cls):
        for s in (cls.srv_props, cls.srv_ohne):
            s.shutdown()
            s.server_close()

    def test_llamacpp_mit_props(self):
        info = backend.probe(self.url_props)
        self.assertTrue(info.erreichbar, info.fehler)
        self.assertEqual(info.n_ctx, 8192)
        self.assertEqual(info.quantisierung, "Q4_K_M")
        self.assertEqual(info.modelle, ["fake-8b"])
        self.assertTrue(info.kann_tools)
        self.assertFalse(info.kann_parallel)
        self.assertFalse(info.kann_bild)
        self.assertTrue(info.props_quelle)

    def test_props_wird_an_der_wurzel_gesucht(self):
        # base_url endet auf /v1 — /props liegt eine Ebene höher. Genau daran ist der erste
        # Doctor-Lauf auf dem Rig mit HTTP 404 gescheitert.
        info = backend.probe(self.url_props)
        self.assertEqual(info.n_ctx, 8192)

    def test_backend_ohne_props(self):
        info = backend.probe(self.url_ohne)
        self.assertTrue(info.erreichbar)
        self.assertFalse(info.props_quelle)
        self.assertIsNone(info.n_ctx)
        self.assertIsNone(info.kann_tools)      # unbekannt, nicht "nein"

    def test_toter_port(self):
        info = backend.probe("http://127.0.0.1:1/v1", timeout=1.0)
        self.assertFalse(info.erreichbar)
        self.assertTrue(info.fehler)

    def test_leere_url(self):
        info = backend.probe("")
        self.assertFalse(info.erreichbar)
        self.assertEqual(info.fehler, "keine base_url")


class LeereDateiHinweisTest(unittest.TestCase):
    def test_fehlendes_backends_nennt_den_weg_zurueck(self):
        """Wer die letzte Backend-Zeile löscht, braucht einen Hinweis, keinen nackten Fehler."""
        with tempfile.TemporaryDirectory() as ordner:
            p = Path(ordner) / "backends.json"
            p.write_text('{"sprache": {"tts_sprache": "de"}}', encoding="utf-8")
            with self.assertRaises(registry.RegistryFehler) as ctx:
                registry.laden(p)
            self.assertIn("alphecca setup", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
