"""Vektorgedächtnis: der Beweis, dass es mehr kann als Stichwörter.

Der Testaufbau ist bewusst kontrolliert: ein nachgebauter Embedding-Server ordnet Texte
Bedeutungsgruppen zu (Essen, Namen, Orte). Damit lässt sich zeigen, was zählt:

- „Was esse ich gern?" findet „Vorliebe: ich liebe Ananas auf Pizza" — obwohl **kein einziges
  Stichwort** übereinstimmt. Genau das kann ein Stichwort-Gedächtnis nicht.
- Ohne Embedding-Endpunkt bleibt es bei Stichwörtern, ohne Fehler und ohne Behauptung.

Die Qualität echter Embeddings prüft dieser Test nicht — nur die Mechanik.
"""
from __future__ import annotations

import http.server
import json
import os
import socketserver
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from alphecca import gedaechtnis, vektoren

# Bedeutungsgruppen: [Essen, Person, Ort, Frage]
GRUPPEN = {
    "essen": ["pizza", "ananas", "esse", "gern", "hunger", "vorliebe", "liebe"],
    "person": ["name", "heiße", "vorname", "d3zz", "tom", "wer"],
    "ort": ["wohne", "wo", "stadt", "kassel", "köln", "ort"],
}


def _vektor(text: str):
    t = (text or "").lower()
    basis = [0.0, 0.0, 0.0]
    for i, (_, woerter) in enumerate(GRUPPEN.items()):
        if any(w in t for w in woerter):
            basis[i] = 1.0
    if not any(basis):                       # neutral
        return [0.3, 0.3, 0.3]
    # Frageteile leicht beimischen, damit Fragen und Aussagen nicht identisch sind
    if t.rstrip().endswith("?"):
        basis = [b * 0.9 for b in basis]
    return basis


class EmbedServer(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _j(self, d):
        roh = json.dumps(d).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def do_GET(self):                                        # noqa: N802
        if self.path.endswith("/models"):
            return self._j({"data": [{"id": "fake-embed"}]})
        self._j({})

    def do_POST(self):                                       # noqa: N802
        roh = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        daten = json.loads(roh.decode())
        texte = daten.get("input") or []
        if isinstance(texte, str):
            texte = [texte]
        self._j({"data": [{"embedding": _vektor(t)} for t in texte]})


class VektorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = socketserver.TCPServer(("127.0.0.1", 0), EmbedServer)
        cls.basis = f"http://127.0.0.1:{cls.server.server_address[1]}/v1"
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
        os.environ["ALPHECCA_COMFY_URL"] = "http://127.0.0.1:1"
        os.environ.pop("ALPHECCA_EMBED_URL", None)
        for name in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS", "ALPHECCA_COMFY_URL"):
            self.addCleanup(os.environ.pop, name, None)

    def _konfig(self, mit_embedding: bool):
        daten = {"default": "tot",
                 "backends": {"tot": {"base_url": "http://127.0.0.1:1/v1", "model": "m",
                                      "api_key": "not-needed", "tier": "slim"}}}
        if mit_embedding:
            daten["einbetten"] = {"base_url": self.basis, "model": "fake-embed",
                                  "schwelle": 0.5}
        (self.home / "backends.json").write_text(json.dumps(daten), encoding="utf-8")

    def test_kosinus(self):
        self.assertAlmostEqual(vektoren.kosinus([1, 0], [1, 0]), 1.0, places=6)
        self.assertAlmostEqual(vektoren.kosinus([1, 0], [0, 1]), 0.0, places=6)
        self.assertEqual(vektoren.kosinus([1, 0], [1, 0, 0]), 0.0)   # Dimension passt nicht

    def test_semantik_findet_ohne_stichwort(self):
        """Der Kern: Frage und Fakt teilen kein Wort, trotzdem wird erinnert."""
        self._konfig(mit_embedding=True)
        from alphecca.chat import Chat
        chat = Chat("tot", db_pfad=self.home / "t.sqlite")
        chat.fakten_merken("c1", "Ich liebe Ananas auf Pizza.")
        block = chat.gedaechtnis("c1", 600, "Was esse ich gern?")
        self.assertIn("Ananas", block)
        # Gegenprobe: dieselbe Frage ohne Vektoren findet nichts
        os.environ["ALPHECCA_EMBED_URL"] = ""
        chat2 = Chat("tot", db_pfad=self.home / "t.sqlite")
        chat2._einbetter = None
        self.assertNotIn("Ananas", chat2.gedaechtnis("c1", 600, "Was esse ich gern?"))

    def test_nachruesten_holt_alte_notizen(self):
        self._konfig(mit_embedding=True)
        from alphecca.chat import Chat
        chat = Chat("tot", db_pfad=self.home / "t.sqlite")
        chat._einbetter = None                       # ohne Einbetter ablegen
        chat.merken("c1", "Vorliebe: ich liebe Ananas auf Pizza")
        from alphecca.chat import _db
        conn = _db(self.home / "t.sqlite")
        try:
            self.assertEqual(vektoren.anzahl(conn), 0)
            nachgeruestet = gedaechtnis.nachruesten(conn, {"basis": self.basis,
                                                           "modell": "fake-embed"})
            conn.commit()
            self.assertGreaterEqual(nachgeruestet, 1)
            self.assertGreaterEqual(vektoren.anzahl(conn), 1)
        finally:
            conn.close()          # Windows: offene Verbindung blockiert das Aufräumen

    def test_vektor_anderer_dimension_wird_ignoriert(self):
        """Nach einem Modellwechsel liegen Vektoren anderer Länge da — kosinus() würde sie
        über zip() stillschweigend vergleichen und Unsinn liefern."""
        verbindung = sqlite3.connect(":memory:")
        vektoren._tabelle(verbindung)
        verbindung.execute("create table notizen (id integer primary key, text text)")
        verbindung.execute("insert into notizen(id, text) values(1, 'kurz')")
        # Der Attrappen-Server liefert 3 Dimensionen; hier absichtlich 2.
        vektoren.speichern(verbindung, 1, [0.9, 0.9], "alt")
        treffer = vektoren.aehnliche(verbindung, "irgendwas", self.basis, "fake-embed")
        self.assertEqual(treffer, {}, "Vektor falscher Dimension wurde verglichen")

    def test_nachruesten_erneuert_alte_modell_vektoren(self):
        verbindung = sqlite3.connect(":memory:")
        gedaechtnis._tabelle(verbindung)
        vektoren._tabelle(verbindung)
        cur = verbindung.execute("insert into notizen(text, chat_id, bereich, ts) values(?,?,?,?)",
                                 ("Ich mag Ananas.", "c1", "global", 0.0))
        nid = int(cur.lastrowid)
        vektoren.speichern(verbindung, nid, [0.1, 0.2, 0.3], "altes-modell")
        neu = gedaechtnis.nachruesten(verbindung, {"basis": self.basis, "modell": "fake-embed"})
        self.assertEqual(neu, 1)
        modell = verbindung.execute("select modell from vektoren where notiz_id=?", (nid,)).fetchone()[0]
        self.assertEqual(modell, "fake-embed")

    def test_ohne_endpunkt_kein_fehler(self):
        self._konfig(mit_embedding=False)
        from alphecca.chat import Chat
        chat = Chat("tot", db_pfad=self.home / "t.sqlite")
        self.assertIsNone(chat._einbetter)
        chat.merken("c1", "Name: ich heiße Alex")
        self.assertIn("Alex", chat.gedaechtnis("c1", 600, "Wie heiße ich?"))

    def test_kaputter_endpunkt_faellt_auf_stichwort_zurueck(self):
        self._konfig(mit_embedding=True)
        from alphecca.chat import Chat
        chat = Chat("tot", db_pfad=self.home / "t.sqlite")
        chat._einbetter = {"basis": "http://127.0.0.1:1/v1", "modell": "x", "schwelle": 0.5}
        chat.merken("c1", "Name: ich heiße Alex")
        self.assertIn("Alex", chat.gedaechtnis("c1", 600, "Wie heiße ich?"))

    def test_praefix_nur_fuer_modelle_die_ihn_kennen(self):
        """Die Query-Instruktion ist der Unterschied zwischen 0,34 Rauschen und 0,46 Rauschen."""
        self.assertTrue(vektoren.frage_praefix("qwen3-embed-0.6b").startswith("Instruct:"))
        self.assertTrue(vektoren.frage_praefix("Qwen3-Embedding-8B").startswith("Instruct:"))
        self.assertEqual(vektoren.frage_praefix("text-embedding-3-small"), "")
        self.assertEqual(vektoren.frage_praefix("bge-m3"), "")

    def test_schwelle_haengt_am_modell(self):
        """Mit Instruktion 0.36 (gemessen), ohne 0.55 (konservativ)."""
        from alphecca import vektoren as v
        self.assertEqual(v.SCHWELLE_INSTRUKTION, 0.36)
        self.assertEqual(v.STANDARD_SCHWELLE, 0.55)
        self.assertLess(v.SCHWELLE_INSTRUKTION, v.STANDARD_SCHWELLE)

    def test_lage_meldet_zustand(self):
        erreichbar, meldung = vektoren.lage(self.basis)
        self.assertTrue(erreichbar)
        self.assertIn("fake-embed", meldung)
        erreichbar, _ = vektoren.lage("http://127.0.0.1:1/v1")
        self.assertFalse(erreichbar)


if __name__ == "__main__":
    unittest.main()
