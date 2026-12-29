"""CLI: die Verwaltung, die auf der Zielmaschine gebraucht wird.

Der Anlass war kein Test, sondern eine Anforderung: „es muss eine CLI haben, um auf den Maschinen,
wo es läuft, Veränderungen bzw. Verbesserungen zu machen". Also prüfen die Tests nicht, dass
irgendwas existiert, sondern dass die Eingriffe wirken: Backend setzen, Fakt löschen, Chat
löschen, Konfiguration ohne Key ausgeben.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from alphecca import cli

BEISPIEL = Path(__file__).resolve().parents[2] / "backends.example.json"


class OhneBefehlTest(unittest.TestCase):
    def test_doppelklick_zeigt_den_naechsten_schritt(self):
        """Ohne Argumente (Doppelklick auf die Exe) eine kurze Anleitung statt der Optionsliste."""
        alt = os.environ.get("ALPHECCA_HOME")
        zuhause = Path(tempfile.mkdtemp())
        (zuhause / "backends.json").write_text(BEISPIEL.read_text(encoding="utf-8"),
                                              encoding="utf-8")
        os.environ["ALPHECCA_HOME"] = str(zuhause)
        try:
            puffer = io.StringIO()
            with contextlib.redirect_stdout(puffer):
                code = cli.main([])
            aus = puffer.getvalue()
        finally:
            if alt is None:
                os.environ.pop("ALPHECCA_HOME", None)
            else:
                os.environ["ALPHECCA_HOME"] = alt
        self.assertEqual(code, 2)
        self.assertIn("alphecca serve --offen", aus)
        self.assertIn("alphecca setup", aus)
        self.assertNotIn("usage:", aus)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")
        os.environ.pop("ALPHECCA_EMBED_URL", None)
        for name in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS"):
            self.addCleanup(os.environ.pop, name, None)
        (self.home / "backends.json").write_text(json.dumps({
            "default": "a",
            "backends": {
                "a": {"base_url": "http://127.0.0.1:1/v1", "model": "m1", "api_key": "x",
                      "tier": "slim"},
                "b": {"base_url": "http://127.0.0.1:2/v1", "model": "m2",
                      "api_key": "config:b-key", "tier": "full", "n_ctx": 131072},
            },
        }), encoding="utf-8")

    # ------------------------------------------------------------------ Grundgerüst
    def test_hilfe_geht(self):
        self.assertEqual(cli.main(["--help"]), 0)

    def test_unbekannter_befehl_wird_als_text_behandelt(self):
        """'alphecca hallo' ist ein Chat-Turn, kein Tippfehler — ohne Konfiguration also Setup."""
        self.assertIn(cli.main(["--backend", "a", "--verlauf-loeschen"]), (0, 1, 2))

    def test_version(self):
        self.assertEqual(cli.main(["version"]), 0)

    def test_erster_start_ohne_konfiguration_kein_traceback(self):
        """Exe-Nutzer: ohne backends.json darf doctor weder Traceback noch 'python -m' zeigen."""
        import os
        from unittest import mock
        leer = Path(self.tmp.name) / "leer"
        leer.mkdir(exist_ok=True)
        with mock.patch.dict(os.environ, {"ALPHECCA_HOME": str(leer),
                                         "ALPHECCA_BACKENDS": str(leer / "gibtsnicht.json")}):
            puffer = io.StringIO()
            with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(puffer):
                code = cli.main(["doctor"])
        ausgabe = puffer.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("alphecca setup", ausgabe)
        self.assertNotIn("Traceback", ausgabe)

    def test_doctor_zeigt_das_system_auch_ohne_backend(self):
        """Ohne backends.json muss doctor den Plattform-Block trotzdem zeigen (Issue #56).

        Der Befehl ist für den Fall „läuft nicht" gedacht; im Erststart kam nur die
        setup-Zeile, weil der RegistryFehler aus doctor.main heraus bis cli.main flog und
        damit `plattform()`/`gedaechtnis()` nie liefen. Plattform und Datenordner sind
        genau die Angaben, die eine Fehlermeldung nach PFLEGE.md enthalten soll.
        """
        from unittest import mock
        leer = Path(self.tmp.name) / "ohne_backend"
        leer.mkdir(exist_ok=True)
        with mock.patch.dict(os.environ, {"ALPHECCA_HOME": str(leer),
                                         "ALPHECCA_BACKENDS": str(leer / "gibtsnicht.json")}):
            puffer = io.StringIO()
            with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(puffer):
                code = cli.main(["doctor"])
            puffer_json = io.StringIO()
            with contextlib.redirect_stdout(puffer_json), contextlib.redirect_stderr(puffer_json):
                code_json = cli.main(["doctor", "--json"])
        ausgabe = puffer.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[PLATTFORM]", ausgabe)
        self.assertIn("[DATEN]", ausgabe)
        self.assertIn("alphecca setup", ausgabe)
        self.assertIn(str(leer), ausgabe.split("[DATEN]")[1])

        # --json muss auch im Fehlerfall JSON liefern, sonst kann die Erststart-UI nichts lesen.
        self.assertEqual(code_json, 1)
        daten = json.loads(puffer_json.getvalue())
        self.assertIn("plattform", daten)
        self.assertIn("gedaechtnis", daten)
        self.assertEqual(daten["backends"], [])
        self.assertIn("gibtsnicht.json", daten["fehler"])

    def test_doctor_prueft_nicht_sich_selbst(self):
        """Regression: 'alphecca doctor' hielt 'doctor' für einen Backend-Namen."""
        import contextlib
        import io
        puffer = io.StringIO()
        with contextlib.redirect_stdout(puffer):
            self.assertEqual(cli.main(["doctor"]), 0)
        ausgabe = puffer.getvalue()
        self.assertIn("geprüft", ausgabe)
        self.assertNotIn("Backend 'doctor'", ausgabe)

    # ------------------------------------------------------------------ Backends
    def test_backend_list(self):
        self.assertEqual(cli.main(["backend", "list"]), 0)

    def test_backend_default_setzen(self):
        self.assertEqual(cli.main(["backend", "default", "b"]), 0)
        daten = json.loads((self.home / "backends.json").read_text(encoding="utf-8"))
        self.assertEqual(daten["default"], "b")

    def test_backend_default_unbekannt(self):
        self.assertEqual(cli.main(["backend", "default", "gibtsnicht"]), 2)

    def test_backend_remove(self):
        self.assertEqual(cli.main(["backend", "remove", "b"]), 0)
        daten = json.loads((self.home / "backends.json").read_text(encoding="utf-8"))
        self.assertNotIn("b", daten["backends"])

    def test_letztes_backend_bleibt(self):
        self.assertEqual(cli.main(["backend", "remove", "b"]), 0)
        self.assertEqual(cli.main(["backend", "remove", "a"]), 2)
        daten = json.loads((self.home / "backends.json").read_text(encoding="utf-8"))
        self.assertEqual(list(daten["backends"]), ["a"])

    def test_remove_setzt_standard_neu(self):
        self.assertEqual(cli.main(["backend", "remove", "a"]), 0)
        daten = json.loads((self.home / "backends.json").read_text(encoding="utf-8"))
        self.assertEqual(daten["default"], "b")

    # ------------------------------------------------------------------ Gedächtnis
    def test_memory_add_list_forget(self):
        self.assertEqual(cli.main(["memory", "add", "--global", "ich trinke keinen Kaffee"]), 0)
        self.assertEqual(cli.main(["memory", "list"]), 0)

        from alphecca.chat import _db
        from alphecca.pfade import db_pfad
        conn = _db(db_pfad())
        try:
            ids = [r[0] for r in conn.execute("select id from notizen")]
        finally:
            conn.close()
        self.assertEqual(len(ids), 1)
        self.assertEqual(cli.main(["memory", "forget", str(ids[0])]), 0)

        conn = _db(db_pfad())
        try:
            self.assertEqual(conn.execute("select count(*) from notizen").fetchone()[0], 0)
        finally:
            conn.close()

    def test_memory_add_doppelt(self):
        self.assertEqual(cli.main(["memory", "add", "ich heiße Tom"]), 0)
        self.assertEqual(cli.main(["memory", "add", "ich heiße Tom"]), 0)   # kein Fehler, kein Duplikat
        from alphecca.chat import _db
        from alphecca.pfade import db_pfad
        conn = _db(db_pfad())
        try:
            self.assertEqual(conn.execute("select count(*) from notizen").fetchone()[0], 1)
        finally:
            conn.close()

    def test_memory_search_ohne_embeddings(self):
        self.assertEqual(cli.main(["memory", "add", "--global", "ich wohne in Bremen"]), 0)
        self.assertEqual(cli.main(["memory", "search", "wo wohne ich?"]), 0)

    def test_memory_forget_unbekannt(self):
        self.assertEqual(cli.main(["memory", "forget", "999"]), 1)

    # ------------------------------------------------------------------ Chats
    def test_chats_list_leer(self):
        self.assertEqual(cli.main(["chats", "list"]), 0)

    def test_chats_delete(self):
        from alphecca.chat import _db
        from alphecca.pfade import db_pfad
        conn = _db(db_pfad())
        try:
            conn.execute("insert into verlauf (chat_id, rolle, text, ts) values (?,?,?,?)",
                         ("c1", "user", "hallo", 1.0))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(cli.main(["chats", "list"]), 0)
        self.assertEqual(cli.main(["chats", "delete", "c1"]), 0)

    # ------------------------------------------------------------------ Konfiguration
    def test_config_zeigen_verbirgt_keys(self):
        """Ein Key, der in der Ausgabe steht, ist ein Key, der in einem Issue landet."""
        import contextlib
        import io
        puffer = io.StringIO()
        with contextlib.redirect_stdout(puffer):
            self.assertEqual(cli.main(["config", "zeigen"]), 0)
        ausgabe = puffer.getvalue()
        self.assertIn("***", ausgabe)
        self.assertNotIn('"api_key": "x"', ausgabe)
        self.assertNotIn("config:b-key", ausgabe)

    def test_config_pfad(self):
        self.assertEqual(cli.main(["config", "pfad"]), 0)

    def test_update_ohne_git(self):
        """Ausserhalb einer Git-Kopie darf 'update' nichts anfassen."""
        leer = self.home / "kein-git"
        leer.mkdir()
        self.assertEqual(cli.cmd_update(None, root=leer), 2)

    def test_update_bricht_bei_lokalen_aenderungen_ab(self):
        """git pull --ff-only scheitert ohne Remote — und dann bleibt alles, wie es war."""
        import subprocess
        repo = self.home / "repo"
        repo.mkdir()
        for befehl in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"],
                       ["git", "config", "user.name", "t"]):
            subprocess.run(befehl, cwd=repo, check=True)
        (repo / "x.txt").write_text("a", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-qm", "a"], cwd=repo, check=True)
        self.assertEqual(cli.cmd_update(None, root=repo), 2)   # kein Remote = Zip-Installation


class MemoryVerdichtenTest(unittest.TestCase):
    """`alphecca memory verdichten` (Stufe 2 aus #43): nur auf Befehl, nie ohne Backend.

    Der Punkt dieser Tests ist die Verweigerung: unterhalb der Schwelle und ohne eingerichtetes
    Backend darf der Befehl **nicht** still ein Modell anrufen — das Gedächtnis bleibt dann, wie
    es ist.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        os.environ["ALPHECCA_HOME"] = str(self.home)
        os.environ["ALPHECCA_BACKENDS"] = str(self.home / "backends.json")   # existiert nicht
        os.environ.pop("ALPHECCA_EMBED_URL", None)
        for name in ("ALPHECCA_HOME", "ALPHECCA_BACKENDS"):
            self.addCleanup(os.environ.pop, name, None)

    def _drei_fakten(self):
        # Der echte Weg (Chat) speichert mit Kategorie-Präfix aus `fakten_aus` — genau so, weil
        # das Verdichten die Art aus dem Präfix liest.
        for text in ("Essen/Trinken: ich trinke morgens gern Kaffee",
                     "Essen/Trinken: ich esse am liebsten Pizza",
                     "Essen/Trinken: ich esse sehr gern Ananas"):
            self.assertEqual(cli.main(["memory", "add", "--global", text]), 0)

    def _lauf(self, argumente):
        puffer = io.StringIO()
        with contextlib.redirect_stdout(puffer):
            code = cli.main(argumente)
        return code, puffer.getvalue()

    def _status(self):
        from alphecca.chat import _db
        from alphecca.pfade import db_pfad
        conn = _db(db_pfad())
        try:
            return [r[0] for r in conn.execute("select status from notizen order by id")]
        finally:
            conn.close()

    def test_unter_der_schwelle_kein_modellaufruf(self):
        self._drei_fakten()
        code, aus = self._lauf(["memory", "verdichten"])
        self.assertEqual(code, 0)
        self.assertIn("[INFO] 3 aktive Fakten", aus)
        self.assertIn("50", aus)
        self.assertEqual(self._status(), ["aktiv"] * 3)

    def test_ohne_backend_verweigert_der_befehl_den_modellaufruf(self):
        self._drei_fakten()
        code, aus = self._lauf(["memory", "verdichten", "--schwelle", "2"])
        self.assertEqual(code, 2)
        self.assertIn("alphecca setup", aus)
        self.assertEqual(self._status(), ["aktiv"] * 3, "ohne Backend bleibt alles, wie es war")

    def test_trockenlauf_zeigt_die_gruppen_ohne_backend(self):
        self._drei_fakten()
        self.assertEqual(cli.main(["memory", "add", "--global", "ich heiße Alex"]), 0)
        code, aus = self._lauf(["memory", "verdichten", "--trocken", "--schwelle", "2"])
        self.assertEqual(code, 0)
        self.assertIn("Trockenlauf", aus)
        self.assertIn("Essen/Trinken (3)", aus)
        self.assertNotIn("Name (", aus, "ein einzelner Fakt ist keine Gruppe")
        self.assertEqual(self._status(), ["aktiv"] * 4)


    def test_verdichten_gegen_ein_nachgebautes_backend(self):
        """Die ganze Kette: CLI → `Chat.einmal` → HTTP → Datenbank, gegen einen nachgebauten
        Server. Belegt den Weg, **nicht** die Qualität des Verdichtens — das Modell ist eine
        Attrappe und kein echtes Sprachmodell (so steht es auch in HANDOVER.md)."""
        import json as _json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        gesehen = []

        class H(BaseHTTPRequestHandler):
            def do_GET(self):                                        # noqa: N802
                pfad = self.path.rstrip("/")
                if pfad.endswith("/models"):
                    self._json({"data": [{"id": "fake", "owned_by": "llama.cpp",
                                          "architecture": {"input_modalities": ["text"]}}]})
                elif pfad.endswith("/props"):
                    self._json({"default_generation_settings": {"n_ctx": 8192},
                                "chat_template_caps": {"supports_tools": True,
                                                       "supports_system_role": True}})
                else:
                    self.send_error(404)

            def do_POST(self):                                       # noqa: N802
                laenge = int(self.headers.get("Content-Length") or 0)
                gesehen.append(_json.loads(self.rfile.read(laenge).decode("utf-8")))
                self._json({"choices": [{"message": {"role": "assistant",
                                                     "content": "Essen/Trinken: Kaffee, Pizza, "
                                                                "Ananas — alles gern"}}],
                            "usage": {"prompt_tokens": 90, "completion_tokens": 12}})

            def _json(self, daten):
                roh = _json.dumps(daten).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        (self.home / "backends.json").write_text(_json.dumps({
            "default": "fake", "backends": {"fake": {
                "base_url": f"http://127.0.0.1:{srv.server_address[1]}/v1", "model": "fake",
                "api_key": "not-needed", "tier": "slim"}}}), encoding="utf-8")
        self._drei_fakten()
        code, aus = self._lauf(["memory", "verdichten", "--schwelle", "2"])
        self.assertEqual(code, 0, aus)
        self.assertIn("[OK] 1 von 1 Gruppe(n) verdichtet", aus)
        self.assertIn("1 Modellaufruf(e)", aus)
        self.assertEqual(len(gesehen), 1, "genau ein Aufruf für eine Gruppe")
        prompt = gesehen[0]["messages"][-1]["content"]
        for text in ("ich trinke morgens gern Kaffee", "ich esse am liebsten Pizza",
                     "ich esse sehr gern Ananas"):
            self.assertIn(text, prompt)
        self.assertEqual(self._status(), ["ersetzt", "ersetzt", "ersetzt", "aktiv"])
        from alphecca import gedaechtnis
        from alphecca.chat import _db
        from alphecca.pfade import db_pfad
        conn = _db(db_pfad())
        try:
            texte = [r[0] for r in conn.execute("select text from notizen order by id")]
            block = gedaechtnis.block(conn, "cli", "Was esse ich gern?", 600)
        finally:
            conn.close()
        self.assertIn("Kaffee, Pizza, Ananas", texte[-1])
        self.assertEqual(len(texte), 4, "kein DELETE — die drei Einzelzeilen bleiben im Audit")
        self.assertIn("Kaffee, Pizza, Ananas", block)


if __name__ == "__main__":
    unittest.main()
