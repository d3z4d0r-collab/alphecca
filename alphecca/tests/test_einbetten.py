"""Tests für einbetten.py: Paketwahl, Download, Entpacken, Befehl, Serverstand.

Es wird nichts Echtes geladen: der HTTP-Server hier liefert ein Zip mit einem Attrappen-Server
und eine Datei mit GGUF-Kopfzeile. Der echte Download ist live geprüft (siehe Release-Notes).
"""
from __future__ import annotations

import io
import json
import os
import platform
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from alphecca import einbetten

GGUF = b"GGUF" + b"\x00" * 2000
SKRIPT = b"#!/bin/sh\necho attrappe\n"


def zip_mit_server() -> bytes:
    """Ein Zip wie das llama.cpp-Paket: llama-server liegt in einem Unterordner."""
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w") as archiv:
        archiv.writestr("llama-b1/llama-server.exe", SKRIPT)
        archiv.writestr("llama-b1/ggml.dll", b"MZ")
    return puffer.getvalue()


class ErstesSchiff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.alt = {k: os.environ.get(k) for k in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS")}
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")

        aeussere = self
        self.anfragen = []
        paket = zip_mit_server()

        class Server(BaseHTTPRequestHandler):
            def log_message(self, format, *args):                     # noqa: A002,A003
                return

            def do_GET(self):                                          # noqa: N802
                aeussere.anfragen.append(self.path)
                if self.path.startswith("/paket"):
                    rumpf = paket
                elif self.path.startswith("/kein"):
                    rumpf = b"das ist kein Modell" * 100
                else:
                    rumpf = GGUF
                self.send_response(200)
                self.send_header("Content-Length", str(len(rumpf)))
                self.end_headers()
                self.wfile.write(rumpf)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        self.server.daemon_threads = True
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

    # ---- Download ----------------------------------------------------------------------
    def test_download_schreibt_die_datei_und_meldet_fortschritt(self):
        ziel = self.home / "modell.gguf"
        schritte = []
        einbetten.herunterladen(self.basis + "/modell.gguf", ziel,
                                fortschritt=lambda g, t: schritte.append((g, t)),
                                pruefung="gguf")
        self.assertEqual(ziel.read_bytes(), GGUF)
        self.assertTrue(schritte)
        self.assertEqual(schritte[-1][0], len(GGUF))
        self.assertFalse((self.home / "modell.gguf.teil").exists())

    def test_keine_gguf_datei_wird_abgelehnt(self):
        ziel = self.home / "kein.gguf"
        with self.assertRaises(einbetten.EinbettFehler):
            einbetten.herunterladen(self.basis + "/kein-gguf", ziel, pruefung="gguf")
        self.assertFalse(ziel.exists())
        self.assertFalse((self.home / "kein.gguf.teil").exists())

    def test_halb_gelieferte_datei_wird_verworfen(self):
        """Der Server kündigt mehr an, als er schickt — genau der Fall, der live aufgefallen ist."""
        ziel = self.home / "kurz.bin"

        class Kurz(BaseHTTPRequestHandler):
            def log_message(self, format, *args):                     # noqa: A002,A003
                return

            def do_GET(self):                                          # noqa: N802
                self.send_response(200)
                self.send_header("Content-Length", "5000")
                self.end_headers()
                self.wfile.write(b"x" * 100)

        kurz = ThreadingHTTPServer(("127.0.0.1", 0), Kurz)
        kurz.daemon_threads = True
        threading.Thread(target=kurz.serve_forever, daemon=True).start()
        self.addCleanup(kurz.server_close)
        self.addCleanup(kurz.shutdown)
        with self.assertRaises(einbetten.EinbettFehler) as fehler:
            einbetten.herunterladen(f"http://127.0.0.1:{kurz.server_port}/x", ziel)
        self.assertIn("unvollständig", str(fehler.exception))
        self.assertFalse(ziel.exists())

    # ---- Paket und Entpacken ------------------------------------------------------------
    def test_entpacken_findet_den_server_im_unterordner(self):
        paket = self.home / "llama.zip"
        paket.write_bytes(zip_mit_server())
        ziel = self.home / "llama"
        server = einbetten.entpacken(paket, ziel)
        self.assertTrue(server.is_file())
        self.assertEqual(server.name, "llama-server.exe")

    def test_entpacken_ignoriert_pfadausbrueche(self):
        paket = self.home / "boese.zip"
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w") as archiv:
            archiv.writestr("../../ausserhalb.txt", b"nein")
            archiv.writestr("ok/llama-server.exe", SKRIPT)
        paket.write_bytes(puffer.getvalue())
        ziel = self.home / "llama"
        server = einbetten.entpacken(paket, ziel)
        self.assertTrue(server.is_file())
        self.assertFalse((self.home.parent / "ausserhalb.txt").exists())

    def test_paketwahl_nimmt_das_neueste_mit_passendem_asset(self):
        """Welches Asset passt, hängt von der Plattform ab — der Test fragt dieselbe Quelle."""
        muster = einbetten.PAKETE["cpu"][platform.system()]
        name = "llama-b13171-bin-" + muster
        alt = einbetten._hole_json
        einbetten._hole_json = lambda url, timeout=0.0: [
            {"tag_name": "v1.1.1", "assets": [{"name": "nightly-tag.txt"}]},
            {"tag_name": "b13171", "assets": [
                {"name": name, "browser_download_url": "http://x/cpu", "size": 25_700_000},
                {"name": name.replace("cpu", "vulkan"), "browser_download_url": "http://x/gpu",
                 "size": 39_000_000}]},
        ]
        self.addCleanup(setattr, einbetten, "_hole_json", alt)
        paket = einbetten.passendes_paket("cpu")
        self.assertEqual(paket["tag"], "b13171")
        self.assertEqual(paket["name"], name)

    # ---- Befehl, Port, Stand ------------------------------------------------------------
    def test_befehl_setzt_gpu_oder_cpu(self):
        cpu = einbetten.befehl("llama-server", "m.gguf", 8085, "cpu")
        gpu = einbetten.befehl("llama-server", "m.gguf", 8085, "gpu")
        self.assertEqual(cpu[cpu.index("-ngl") + 1], "0")
        self.assertEqual(gpu[gpu.index("-ngl") + 1], "99")
        self.assertIn("--embeddings", cpu)

    def test_freier_port_weicht_belegten_aus(self):
        import socket
        blockiert = socket.socket()
        blockiert.bind(("127.0.0.1", 0))
        blockiert.listen(1)
        port = blockiert.getsockname()[1]
        self.addCleanup(blockiert.close)
        self.assertNotEqual(einbetten.freier_port(port), port)

    def test_stand_ohne_alles_ist_leer(self):
        stand = einbetten.stand()
        self.assertEqual(stand["installiert"], [])
        self.assertFalse(stand["laeuft"])

    def test_geraetwechsel_startet_neu_statt_den_alten_zu_benutzen(self):
        """Regression: 'einbetten --gpu' bei laufendem CPU-Server meldete 'gpu', ohne neu zu starten."""
        gerufen = []
        alt = {n: getattr(einbetten, n) for n in
               ("stand", "stoppen", "laden", "_spawnen", "warten")}

        class Prozess:
            pid = 4242

        einbetten.stand = lambda: {"laeuft": True,
                                   "server": {"modell_key": "qwen3-0.6b", "geraet": "cpu"}}
        einbetten.stoppen = lambda: (gerufen.append("gestoppt"), True)[1]
        einbetten.laden = lambda m, g, fortschritt=None: (gerufen.append(f"geladen:{g}"),
            {"server": "x", "modell": "y", "modell_key": "qwen3-0.6b",
             "dim": 1024, "geraet": g})[1]
        einbetten._spawnen = lambda befehl_, cwd: (
            gerufen.append("ngl:" + befehl_[befehl_.index("-ngl") + 1]), Prozess())[1]
        einbetten.warten = lambda port, sekunden=0: True
        try:
            info = einbetten.starten("qwen3-0.6b", "gpu", port=8099)
        finally:
            for name, wert in alt.items():
                setattr(einbetten, name, wert)
        self.assertIn("gestoppt", gerufen)
        self.assertIn("ngl:99", gerufen)
        self.assertEqual(info["geraet"], "gpu")

    def test_gleiches_geraet_und_modell_bleibt_stehen(self):
        """Läuft derselbe Server schon, wird nichts neu gestartet."""
        gerufen = []
        alt = {n: getattr(einbetten, n) for n in ("stand", "stoppen", "laden", "_spawnen")}
        einbetten.stand = lambda: {"laeuft": True,
                                   "server": {"modell_key": "qwen3-0.6b", "geraet": "cpu",
                                              "port": 8085}}
        einbetten.stoppen = lambda: (gerufen.append("gestoppt"), True)[1]
        einbetten.laden = lambda *a, **k: gerufen.append("geladen") or {}
        einbetten._spawnen = lambda *a, **k: gerufen.append("gestartet")
        try:
            info = einbetten.starten("qwen3-0.6b", "cpu")
        finally:
            for name, wert in alt.items():
                setattr(einbetten, name, wert)
        self.assertEqual(gerufen, [])
        self.assertEqual(info["port"], 8085)

    def test_lokaler_stand_ohne_serverdatei_ist_leer(self):
        self.assertEqual(einbetten.lokaler_stand(), {})

    def test_lokaler_stand_liefert_basis_wenn_server_antwortet(self):
        # Ein Attrappen-Server, der wie llama-server /health mit 200 antwortet.
        port = self.server.server_port
        (einbetten.ordner() / "server.json").write_text(json.dumps({
            "pid": 1, "port": port, "geraet": "cpu", "dim": 384,
            "modell": "C:/x/bge-small-en-v1.5-q8_0.gguf"}), encoding="utf-8")
        self.addCleanup(lambda: (einbetten.ordner() / "server.json").unlink(missing_ok=True))
        stand = einbetten.lokaler_stand()
        self.assertEqual(stand["basis"], f"http://127.0.0.1:{port}/v1")
        self.assertEqual(stand["modell"], "bge-small-en-v1.5-q8_0")

    def test_registry_setzt_bei_art_lokal_die_adresse_ein(self):
        from alphecca import registry
        port = self.server.server_port
        (self.home / "backends.json").write_text(json.dumps({
            "default": "lokal",
            "backends": {"lokal": {"base_url": "http://127.0.0.1:1/v1", "model": "m"}},
            "einbetten": {"art": "lokal", "modell": "bge-small", "geraet": "cpu", "port": port},
        }), encoding="utf-8")
        (einbetten.ordner() / "server.json").write_text(json.dumps({
            "pid": 1, "port": port, "geraet": "cpu", "dim": 384,
            "modell": "C:/x/bge-small-en-v1.5-q8_0.gguf"}), encoding="utf-8")
        self.addCleanup(lambda: (einbetten.ordner() / "server.json").unlink(missing_ok=True))
        block = registry.einbetten_block()
        self.assertEqual(block["base_url"], f"http://127.0.0.1:{port}/v1")
        self.assertEqual(block["model"], "bge-small-en-v1.5-q8_0")


if __name__ == "__main__":
    unittest.main()
