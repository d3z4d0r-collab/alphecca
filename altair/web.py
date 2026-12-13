"""altair serve — ein Dashboard, das ohne Abhängigkeiten auskommt.

Warum: auf Windows ist die Exe ein schwarzes Konsolenfenster. Wer das Produkt ausprobiert, will
kein Terminal, sondern eine Seite mit Eingabefeld. Also bringt altair seinen eigenen kleinen
Server mit: `http.server` aus der Standardbibliothek, ein HTML-Dokument im Speicher, JSON-Endpunkte
für Chat, Gedächtnis und Status. Kein Flask, kein Node, keine Dateien, die beim Entpacken fehlen
können (das HTML steckt im Modul — auch in der Exe).

Sicherheit: bindet standardmäßig nur an 127.0.0.1 und verlangt ein zufälliges Token, das im
ausgelieferten HTML steht. Wer `--host` auf etwas anderes setzt, muss den Token selbst mitgeben —
ein Agent mit Werkzeugen gehört nicht ungefragt ins LAN.
"""
from __future__ import annotations

import html
import json
import mimetypes
import os
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

STANDARD_PORT = 8765

SEITE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>altair</title>
<style>
  :root{
    --bg:#0d1117; --panel:#151b23; --rand:#232c38; --text:#e6edf3; --leise:#8b949e;
    --akzent:#7ee787; --nutzer:#1f6feb; --fehler:#f85149;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font:15px/1.55 "Segoe UI",system-ui,sans-serif;height:100vh;display:flex}
  aside{width:310px;flex:0 0 310px;border-right:1px solid var(--rand);padding:16px;
        overflow-y:auto;background:var(--panel)}
  aside h1{font-size:17px;margin:0 0 2px;letter-spacing:.4px}
  aside .unter{color:var(--leise);font-size:12px;margin-bottom:16px}
  .karte{border:1px solid var(--rand);border-radius:10px;padding:10px 12px;margin-bottom:12px}
  .karte h2{font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--leise);
            margin:0 0 8px;font-weight:600}
  .wert{font-family:ui-monospace,Consolas,monospace;font-size:12px;line-height:1.5;
        overflow-wrap:anywhere;word-break:normal;hyphens:none}
  .wert .z{display:block;overflow-wrap:anywhere}
  .wert .z + .z{color:var(--leise);font-size:11px}
  .wert .z.warn{color:#d29922}
  .fakt{display:flex;gap:8px;align-items:flex-start;padding:5px 0;border-top:1px solid #1c242e;
        font-size:13px}
  .fakt:first-of-type{border-top:0}
  .fakt .nr{color:var(--leise);font-family:ui-monospace,monospace;font-size:11px;padding-top:2px}
  .fakt .txt{flex:1}
  .fakt button{background:none;border:0;color:var(--leise);cursor:pointer;font-size:15px;
               line-height:1;padding:2px 4px}
  .fakt button:hover{color:var(--fehler)}
  main{flex:1;display:flex;flex-direction:column;min-width:0}
  #verlauf{flex:1;overflow-y:auto;padding:24px 28px;display:flex;flex-direction:column;gap:14px}
  .msg{max-width:min(760px,86%);padding:11px 14px;border-radius:12px;white-space:pre-wrap;
       overflow-wrap:anywhere}
  .msg.nutzer{align-self:flex-end;background:var(--nutzer)}
  .msg.bot{align-self:flex-start;background:var(--panel);border:1px solid var(--rand)}
  .msg.bot img{max-width:340px;border-radius:8px;margin-top:8px;display:block}
  .quittung{font-family:ui-monospace,monospace;font-size:11px;color:var(--leise);margin-top:6px}
  form{display:flex;gap:10px;padding:16px 24px 20px;border-top:1px solid var(--rand)}
  textarea{flex:1;resize:none;height:52px;background:var(--panel);color:var(--text);
           border:1px solid var(--rand);border-radius:10px;padding:14px;font:inherit}
  textarea:focus{outline:1px solid var(--akzent)}
  button.senden{background:var(--akzent);color:#0b1017;border:0;border-radius:10px;
                padding:0 22px;font-weight:700;cursor:pointer}
  button.senden:disabled{opacity:.45;cursor:default}
  .leer{color:var(--leise);font-size:13px}
</style>
</head>
<body>
<aside>
  <h1>altair</h1>
  <div class="unter" id="version">lade Status …</div>
  <div class="karte"><h2>Backend</h2><div class="wert" id="backend">—</div></div>
  <div class="karte"><h2>Fenster &amp; Budget</h2><div class="wert" id="budget">—</div></div>
  <div class="karte"><h2>Gedächtnis</h2><div class="wert" id="stand">—</div>
       <div id="fakten"></div></div>
</aside>
<main>
  <div id="verlauf"><div class="leer">Neu hier. Schreib etwas — oder sag „ich heiße …", dann merkt es sich das.</div></div>
  <form id="form"><textarea id="eingabe" placeholder="Nachricht … (Enter sendet, Shift+Enter neue Zeile)"></textarea>
  <button class="senden" id="senden">Senden</button></form>
</main>
<script>
const TOKEN = "__TOKEN__";
const VERLAUF = document.getElementById("verlauf");
const EINGABE = document.getElementById("eingabe");
const SENDEN = document.getElementById("senden");
let CHAT = "web-" + Math.random().toString(36).slice(2, 8);

async function api(pfad, optionen) {
  optionen = optionen || {};
  optionen.headers = Object.assign({"X-Altair-Token": TOKEN, "Content-Type": "application/json"},
                                   optionen.headers || {});
  const antwort = await fetch(pfad, optionen);
  const daten = await antwort.json().catch(() => ({fehler: "Antwort war kein JSON"}));
  if (!antwort.ok) { throw new Error(daten.fehler || ("HTTP " + antwort.status)); }
  return daten;
}

function zeilen(liste) {
  return liste.filter(x => x !== null && x !== undefined && x !== "")
              .map(x => '<span class="z' + (x === "nicht erreichbar" ? " warn" : "") + '">' +
                        String(x).replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c])) +
                        '</span>').join("");
}

function blase(rolle, text) {
  const div = document.createElement("div");
  div.className = "msg " + rolle;
  div.textContent = text;
  VERLAUF.appendChild(div);
  VERLAUF.scrollTop = VERLAUF.scrollHeight;
  return div;
}

async function status() {
  try {
    const s = await api("/api/status");
    const b = s.backend || {}, bu = s.budget || {}, g = s.gedaechtnis || {};
    document.getElementById("version").textContent = s.version + " · " + s.plattform;
    document.getElementById("backend").innerHTML = b.fehler
      ? zeilen([b.fehler])
      : zeilen([b.modell, b.url, b.erreichbar ? "erreichbar" : "nicht erreichbar"]);
    document.getElementById("budget").innerHTML = bu.tokens
      ? zeilen([bu.tokens.toLocaleString("de-DE") + " Tokens · Tier " + bu.tier,
                (bu.werkzeuge != null ? bu.werkzeuge + " Werkzeuge" : "ohne Werkzeuge") +
                " · " + (bu.gedaechtnis_z != null ? bu.gedaechtnis_z + " Z Gedächtnis" : "?") +
                " · " + (bu.turns != null ? bu.turns + " Turns" : "?"),
                [bu.quantisierung, bu.quelle].filter(Boolean).join(" · ")])
      : zeilen(["kein Backend eingerichtet"]);
    document.getElementById("stand").innerHTML = g.fehler
      ? zeilen([g.fehler])
      : zeilen([g.fakten + " Fakt(en) · " + g.vektoren + " eingebettet",
                g.note + (g.aktiv && g.modell ? " (" + g.modell + ", " + g.dim + " Dim.)" : "")]);
    const liste = document.getElementById("fakten");
    liste.innerHTML = "";
    (s.fakten || []).forEach(f => {
      const zeile = document.createElement("div");
      zeile.className = "fakt";
      const nr = document.createElement("span"); nr.className = "nr"; nr.textContent = "#" + f.id;
      const txt = document.createElement("span"); txt.className = "txt"; txt.textContent = f.text;
      const knopf = document.createElement("button");
      knopf.textContent = "×"; knopf.title = "Fakt vergessen";
      knopf.onclick = async () => {
        if (!confirm("Fakt #" + f.id + " wirklich vergessen?")) { return; }
        await api("/api/memory/" + f.id, {method: "DELETE"});
        status();
      };
      zeile.appendChild(nr); zeile.appendChild(txt); zeile.appendChild(knopf);
      liste.appendChild(zeile);
    });
    if (!(s.fakten || []).length) {
      const leer = document.createElement("div"); leer.className = "leer"; leer.textContent = "noch nichts gemerkt";
      liste.appendChild(leer);
    }
  } catch (fehler) {
    document.getElementById("version").textContent = "Status nicht lesbar: " + fehler.message;
  }
}

async function senden() {
  const text = EINGABE.value.trim();
  if (!text) { return; }
  EINGABE.value = "";
  const leer = VERLAUF.querySelector(".leer"); if (leer) { leer.remove(); }
  blase("nutzer", text);
  SENDEN.disabled = true;
  const wartend = blase("bot", "…");
  try {
    const a = await api("/api/chat", {method: "POST", body: JSON.stringify({chat: CHAT, text: text})});
    wartend.textContent = a.antwort;
    if (a.bild) {
      const bild = document.createElement("img");
      bild.src = "/api/bild/" + encodeURIComponent(a.bild);
      bild.onload = () => { VERLAUF.scrollTop = VERLAUF.scrollHeight; };
      wartend.appendChild(bild);
    }
    const q = document.createElement("div");
    q.className = "quittung"; q.textContent = a.quittung;
    wartend.appendChild(q);
    status();
  } catch (fehler) {
    wartend.textContent = "Fehler: " + fehler.message;
    wartend.style.color = "var(--fehler)";
  } finally {
    SENDEN.disabled = false;
    EINGABE.focus();
    VERLAUF.scrollTop = VERLAUF.scrollHeight;
  }
}

SENDEN.onclick = (e) => { e.preventDefault(); senden(); };
EINGABE.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); senden(); }
});
status();
EINGABE.focus();
</script>
</body>
</html>
"""


def _db():
    from altair.chat import _db as oeffnen
    from altair import pfade
    return oeffnen(pfade.db_pfad())


def _fakten(conn, chat_id: Optional[str] = None) -> list:
    from altair import vektoren
    vektoren.stand(conn)                      # Tabelle anlegen, bevor sie abgefragt wird
    roh = conn.execute(
        "select n.id, n.text, n.bereich, n.chat_id, "
        "(select count(*) from vektoren v where v.notiz_id = n.id) from notizen n order by n.id")
    fakten = []
    for nid, text, bereich, chat, vek in roh:
        if bereich != "global" and chat_id and chat != chat_id:
            continue
        fakten.append({"id": nid, "text": text, "bereich": bereich,
                       "chat": chat, "eingebettet": bool(vek)})
    return fakten


def _status() -> dict:
    from altair import doctor, registry
    from altair.chat import _einbetter

    daten: Dict[str, Any] = {"version": "", "plattform": "", "backend": {}, "budget": {},
                             "gedaechtnis": {}, "fakten": [], "fehler": None}
    from altair import __version__
    daten["version"] = f"altair {__version__}"
    try:
        p = doctor.plattform()          # dict: os, python, konsole, tzdata, datenordner, ...
        daten["plattform"] = f"{p.get('os', '?')} · Python {p.get('python', '?')}"
    except Exception as exc:                                        # noqa: BLE001
        daten["plattform"] = f"unbekannt ({exc.__class__.__name__})"
    try:
        alias = registry.default()
        eintrag = registry.eintrag(alias) or {}
        bericht = doctor.bericht(alias, eintrag.get("tier") or "slim")
        if bericht.get("fehler") and not bericht.get("base_url"):
            daten["backend"] = {"alias": alias, "fehler": str(bericht["fehler"])}
        else:
            b = bericht.get("budget") or {}
            daten["backend"] = {"alias": alias,
                               "modell": bericht.get("modell_registry") or "?",
                               "url": bericht.get("base_url") or "?",
                               "erreichbar": bool(bericht.get("erreichbar"))}
            daten["budget"] = {"tokens": b.get("n_ctx") or bericht.get("n_ctx") or 0,
                              "tier": b.get("tier") or eintrag.get("tier") or "?",
                              "werkzeuge": b.get("werkzeuge"),
                              "gedaechtnis_z": b.get("memory_chars"),
                              "turns": b.get("verlauf_turns"),
                              "quantisierung": bericht.get("quantisierung") or "",
                              "quelle": bericht.get("fenster_quelle") or ""}
    except Exception as exc:                                        # noqa: BLE001
        daten["backend"] = {"fehler": f"nicht eingerichtet ({exc.__class__.__name__})"}
    try:
        g = doctor.gedaechtnis()
        daten["gedaechtnis"] = {
            "fakten": g.get("notizen", 0),
            "vektoren": g.get("vektoren", 0),
            "dim": g.get("dim") or 0,
            "modell": g.get("modell") or "",
            "aktiv": bool(g.get("erreichbar")),
            "note": ("Vektoren aktiv" if g.get("erreichbar")
                     else "ohne Vektor-Endpunkt — Stichwortsuche"),
        }
    except Exception as exc:                                        # noqa: BLE001
        daten["gedaechtnis"] = {"fehler": f"nicht lesbar ({exc.__class__.__name__})"}
    try:
        conn = _db()
        try:
            daten["fakten"] = _fakten(conn)
        finally:
            conn.close()
    except Exception as exc:                                        # noqa: BLE001
        daten["fehler"] = f"Gedächtnis: {exc}"
    _ = _einbetter
    return daten


class Handler(BaseHTTPRequestHandler):
    token = ""
    server_version = "altair"

    # ---- Hilfen ------------------------------------------------------------------------
    def _sende(self, code: int, rumpf: bytes, art: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", art)
        self.send_header("Content-Length", str(len(rumpf)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(rumpf)

    def _json(self, daten: dict, code: int = 200) -> None:
        self._sende(code, json.dumps(daten, ensure_ascii=False).encode("utf-8"))

    def _fehler(self, text: str, code: int = 400) -> None:
        self._json({"fehler": text}, code)

    def _token_ok(self) -> bool:
        return self.headers.get("X-Altair-Token", "") == self.token

    def _rumpf(self) -> dict:
        laenge = int(self.headers.get("Content-Length") or 0)
        if not laenge:
            return {}
        try:
            return json.loads(self.rfile.read(laenge).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    def log_message(self, format: str, *args) -> None:               # noqa: A002,A003
        return                                                       # kein Request-Log auf stderr

    # ---- Wege --------------------------------------------------------------------------
    def do_GET(self) -> None:                                        # noqa: N802
        pfad = urlparse(self.path).path
        if pfad in ("/", "/index.html"):
            seite = SEITE.replace("__TOKEN__", self.token)
            self._sende(200, seite.encode("utf-8"), "text/html; charset=utf-8")
            return
        if not self._token_ok():
            self._fehler("Token fehlt oder falsch", 401)
            return
        if pfad == "/api/status":
            self._json(_status())
            return
        if pfad == "/api/memory":
            frage = parse_qs(urlparse(self.path).query)
            chat = (frage.get("chat") or [None])[0]
            try:
                conn = _db()
                try:
                    self._json({"fakten": _fakten(conn, chat)})
                finally:
                    conn.close()
            except Exception as exc:                                 # noqa: BLE001
                self._fehler(f"Gedächtnis nicht lesbar: {exc}", 500)
            return
        if pfad.startswith("/api/bild/"):
            self._bild(pfad[len("/api/bild/"):])
            return
        self._fehler("unbekannter Pfad", 404)

    def _bild(self, name: str) -> None:
        from urllib.parse import unquote
        from altair import pfade
        ziel = (pfade.daten_ordner() / "bilder" / Path(unquote(name)).name).resolve()
        ordner = (pfade.daten_ordner() / "bilder").resolve()
        if ordner not in ziel.parents or not ziel.is_file():
            self._fehler("Bild nicht gefunden", 404)
            return
        art = mimetypes.guess_type(ziel.name)[0] or "application/octet-stream"
        self._sende(200, ziel.read_bytes(), art)

    def do_POST(self) -> None:                                       # noqa: N802
        if not self._token_ok():
            self._fehler("Token fehlt oder falsch", 401)
            return
        pfad = urlparse(self.path).path
        daten = self._rumpf()
        if pfad == "/api/chat":
            self._chat(daten)
            return
        if pfad == "/api/memory":
            self._merken(daten)
            return
        self._fehler("unbekannter Pfad", 404)

    def do_DELETE(self) -> None:                                     # noqa: N802
        if not self._token_ok():
            self._fehler("Token fehlt oder falsch", 401)
            return
        pfad = urlparse(self.path).path
        if pfad.startswith("/api/memory/"):
            self._vergessen(pfad.rsplit("/", 1)[-1])
            return
        self._fehler("unbekannter Pfad", 404)

    # ---- Aktionen ----------------------------------------------------------------------
    def _chat(self, daten: dict) -> None:
        text = (daten.get("text") or "").strip()
        chat_id = (daten.get("chat") or "web").strip() or "web"
        if not text:
            self._fehler("kein Text")
            return
        try:
            from altair.chat import Chat
            antwort = Chat().antworten(chat_id, text)
            self._json({"antwort": antwort.text, "quittung": antwort.zeile(),
                        "bild": Path(antwort.bild).name if antwort.bild else None,
                        "werkzeuge": antwort.werkzeuge_genutzt})
        except Exception as exc:                                     # noqa: BLE001
            self._fehler(f"{exc.__class__.__name__}: {exc}", 500)

    def _merken(self, daten: dict) -> None:
        text = (daten.get("text") or "").strip()
        if not text:
            self._fehler("kein Text")
            return
        bereich = "global" if daten.get("global") else "chat"
        try:
            from altair import gedaechtnis
            from altair.chat import _einbetter
            conn = _db()
            try:
                neu = gedaechtnis.ablegen(conn, text, daten.get("chat") or "web", bereich, _einbetter())
                conn.commit()
            finally:
                conn.close()
            self._json({"ok": True, "neu": bool(neu)})
        except Exception as exc:                                     # noqa: BLE001
            self._fehler(f"{exc.__class__.__name__}: {exc}", 500)

    def _vergessen(self, roh: str) -> None:
        try:
            nid = int(roh)
        except (TypeError, ValueError):
            self._fehler("keine gültige ID")
            return
        try:
            from altair import vektoren
            conn = _db()
            try:
                vektoren.stand(conn)
                conn.execute("delete from vektoren where notiz_id = ?", (nid,))
                treffer = conn.execute("delete from notizen where id = ?", (nid,)).rowcount
                conn.commit()
            finally:
                conn.close()
            if not treffer:
                self._fehler(f"Fakt #{nid} gibt es nicht", 404)
                return
            self._json({"ok": True})
        except Exception as exc:                                     # noqa: BLE001
            self._fehler(f"{exc.__class__.__name__}: {exc}", 500)


def bauen(host: str = "127.0.0.1", port: int = STANDARD_PORT,
          token: Optional[str] = None) -> ThreadingHTTPServer:
    """Server bauen, ohne ihn zu starten (Tests und `serve`)."""
    kennung = token or os.environ.get("ALTAIR_WEB_TOKEN") or secrets.token_urlsafe(18)
    handler = type("AltairHandler", (Handler,), {"token": kennung})
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def starten(host: str = "127.0.0.1", port: int = STANDARD_PORT, offen: bool = False,
            token: Optional[str] = None) -> int:
    from altair import konsole

    kennung = token or os.environ.get("ALTAIR_WEB_TOKEN") or secrets.token_urlsafe(18)
    try:
        server = bauen(host, port, kennung)
    except OSError as exc:
        print(f"FEHLER: Port {port} nicht frei ({exc}). Anderer Port: altair serve --port 8766")
        return 1
    adresse = f"http://{host if host != '0.0.0.0' else '127.0.0.1'}:{server.server_port}/"
    print(f"[OK] altair Dashboard läuft: {adresse}")
    print("     Beenden mit Strg+C. Token steckt im HTML; Direktaufrufe brauchen X-Altair-Token.")
    if host not in ("127.0.0.1", "localhost"):
        print(f"[WARN] gebunden an {host} — der Agent hat Werkzeuge. Nur in vertrauenswürdigen "
              f"Netzen und nur mit gesetztem ALTAIR_WEB_TOKEN.")
    konsole.utf8()
    if offen:
        threading.Timer(0.4, lambda: webbrowser.open(adresse)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] beendet")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(starten(offen=True))
