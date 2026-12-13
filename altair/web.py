"""altair serve — das Dashboard, ohne eine einzige Abhängigkeit.

Warum: auf Windows ist die Exe ein schwarzes Konsolenfenster. Wer das Produkt ausprobiert, will
kein Terminal, sondern eine Seite: Chat, Gedächtnis, Status — und wenn er Dateien oder Sprache
will, Knöpfe dafür. Also `http.server` aus der Standardbibliothek, das HTML steckt in diesem Modul
(deshalb läuft es auch in der Exe ohne Beidateien).

Dateien und Sprache bringen keine Modelle mit. Beides zeigt einen Platzhalter mit dem genauen
Eintrag, der in backends.json gehört — Whisper und TTS sind Endpunkte des Nutzers, nicht von
altair.

Sicherheit: bindet standardmäßig nur an 127.0.0.1 und verlangt ein Zufallstoken, das im
ausgelieferten HTML steht. Ein Agent mit Werkzeugen gehört nicht ungefragt ins LAN.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import threading
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

STANDARD_PORT = 8765
MAX_DATEI_BYTES = 2 * 1024 * 1024          # ein Textdokument, kein Datenberg
MAX_DATEI_ZEICHEN = 6000                   # pro Datei im Prompt
MAX_DATEIEN_ZEICHEN = 12000                # alle Dateien eines Turns zusammen

# Zwei Empfehlungen, die ohne Kosten funktionieren: Groq für Whisper, Google Translate für TTS.
# Wer will, trägt stattdessen eine eigene Adresse ein — beides ist gleichwertig vorgesehen.
SPRACHE_BEISPIEL = """{
  "sprache": {
    "whisper_url": "https://api.groq.com/openai/v1",
    "whisper_modell": "whisper-large-v3-turbo",
    "whisper_key": "env:GROQ_API_KEY",
    "tts_art": "google",
    "tts_sprache": "de"
  }
}

TTS auch anders: "tts_art" weglassen und "tts_url" auf einen
OpenAI-kompatiblen Sprachserver setzen ({"model","input","voice"}).
Audio geht bei Groq/Google ins Internet; lokal: faster-whisper-server,
LocalAI, Qwen3-TTS, Piper."""

SEITE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>altair</title>
<style>
  :root{
    --bg:#0d1117; --panel:#151b23; --rand:#232c38; --text:#e6edf3; --leise:#8b949e;
    --akzent:#7ee787; --nutzer:#1f6feb; --fehler:#f85149; --warn:#d29922;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font:15px/1.55 "Segoe UI",system-ui,sans-serif;height:100vh;display:flex}
  aside{width:320px;flex:0 0 320px;border-right:1px solid var(--rand);padding:16px;
        overflow-y:auto;background:var(--panel)}
  aside h1{font-size:17px;margin:0 0 2px;letter-spacing:.4px}
  aside .unter{color:var(--leise);font-size:12px;margin-bottom:14px}
  .karte{border:1px solid var(--rand);border-radius:10px;padding:10px 12px;margin-bottom:12px}
  .karte h2{font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--leise);
            margin:0 0 8px;font-weight:600;display:flex;justify-content:space-between;gap:6px}
  .karte h2 button{background:none;border:1px solid var(--rand);color:var(--leise);
                   border-radius:6px;font-size:11px;padding:1px 7px;cursor:pointer}
  .karte h2 button:hover{color:var(--text);border-color:var(--leise)}
  .wert{font-family:ui-monospace,Consolas,monospace;font-size:12px;line-height:1.5}
  .wert .z{display:block;overflow-wrap:anywhere}
  .wert .z + .z{color:var(--leise);font-size:11px}
  .wert .z.warn{color:var(--warn)}
  .wert .z.fehler{color:var(--fehler)}
  .fakt,.datei{display:flex;gap:8px;align-items:flex-start;padding:5px 0;
               border-top:1px solid #1c242e;font-size:13px}
  .fakt:first-of-type,.datei:first-of-type{border-top:0}
  .fakt .nr{color:var(--leise);font-family:ui-monospace,monospace;font-size:11px;padding-top:2px}
  .datei .name{flex:1;cursor:pointer;overflow-wrap:anywhere}
  .datei .name:hover{color:var(--akzent)}
  .datei .groesse{color:var(--leise);font-size:11px;font-family:ui-monospace,monospace}
  .fakt button,.datei button{background:none;border:0;color:var(--leise);cursor:pointer;
                             font-size:15px;line-height:1;padding:2px 4px}
  .fakt button:hover,.datei button:hover{color:var(--fehler)}
  .leer{color:var(--leise);font-size:12px}
  aside{padding-bottom:24px}
  pre.hinweis{background:#0b1017;border:1px solid var(--rand);border-radius:8px;padding:8px;
              font-size:10.5px;line-height:1.45;overflow-x:auto;color:var(--leise);margin:6px 0 0}
  .sprache-zeile{display:flex;align-items:center;gap:6px;font-size:12px;margin-bottom:6px}
  .sprache-zeile .punkt{width:7px;height:7px;border-radius:50%;background:var(--fehler)}
  .sprache-zeile .punkt.an{background:var(--akzent)}
  main{flex:1;display:flex;flex-direction:column;min-width:0}
  #verlauf{flex:1;overflow-y:auto;padding:24px 28px;display:flex;flex-direction:column;gap:14px}
  .msg{max-width:min(760px,86%);padding:11px 14px;border-radius:12px;white-space:pre-wrap;
       overflow-wrap:anywhere;position:relative}
  .msg.nutzer{align-self:flex-end;background:var(--nutzer)}
  .msg.bot{align-self:flex-start;background:var(--panel);border:1px solid var(--rand)}
  .msg.bot img{max-width:340px;border-radius:8px;margin-top:8px;display:block}
  .msg .vorlesen{position:absolute;right:6px;bottom:4px;background:none;border:0;
                 color:var(--leise);cursor:pointer;font-size:13px;padding:2px 4px;opacity:.6}
  .msg .vorlesen:hover{opacity:1;color:var(--akzent)}
  .quittung{font-family:ui-monospace,monospace;font-size:11px;color:var(--leise);margin-top:6px;
            padding-right:22px}
  form{display:flex;gap:10px;padding:16px 24px 20px;border-top:1px solid var(--rand)}
  textarea{flex:1;resize:none;height:56px;background:var(--panel);color:var(--text);
           border:1px solid var(--rand);border-radius:10px;padding:14px;font:inherit}
  textarea:focus{outline:1px solid var(--akzent)}
  button.senden{background:var(--akzent);color:#0b1017;border:0;border-radius:10px;
                padding:0 22px;font-weight:700;cursor:pointer}
  button.senden:disabled{opacity:.45;cursor:default}
  button.mikro{background:var(--panel);color:var(--text);border:1px solid var(--rand);
               border-radius:10px;width:56px;font-size:18px;cursor:pointer}
  button.mikro.aufnahme{border-color:var(--fehler);color:var(--fehler)}
  button.mikro:disabled{opacity:.4;cursor:not-allowed}
</style>
</head>
<body>
<aside>
  <h1>altair</h1>
  <div class="unter" id="version">lade Status …</div>

  <div class="karte"><h2>Backend &amp; Budget</h2>
       <div class="wert" id="backend">—</div>
       <div class="wert" id="budget" style="margin-top:6px"></div></div>

  <div class="karte">
    <h2>Dateien <button id="datei-knopf" title="Textdatei hinzufügen">+</button></h2>
    <input type="file" id="datei-feld" style="display:none" accept=".txt,.md,.csv,.json,.log,.py,.sh,.yaml,.yml,.html,.xml,.ini,.cfg,.rst,.tex">
    <div id="dateien"><div class="leer">keine Datei</div></div>
    <pre class="hinweis" id="datei-rezept" style="display:none"></pre>
  </div>

  <div class="karte">
    <h2>Sprache</h2>
    <div class="sprache-zeile"><span class="punkt" id="whisper-punkt"></span>Whisper (Eingabe)</div>
    <div class="sprache-zeile"><span class="punkt" id="tts-punkt"></span>TTS (Ausgabe)</div>
    <div class="wert" id="sprache-text">—</div>
    <pre class="hinweis" id="sprache-hinweis" style="display:none"></pre>
  </div>

  <div class="karte"><h2>Gedächtnis</h2><div class="wert" id="stand">—</div>
       <div id="fakten" style="max-height:160px;overflow-y:auto;margin-top:6px"></div></div>
</aside>

<main>
  <div id="verlauf"><div class="leer">Neu hier. Schreib etwas — oder sag „ich heiße …", dann merkt es sich das.</div></div>
  <form id="form">
    <button type="button" class="mikro" id="mikro" title="Aufnehmen und mit Whisper umwandeln">🎤</button>
    <textarea id="eingabe" placeholder="Nachricht … (Enter sendet, Shift+Enter neue Zeile)"></textarea>
    <button class="senden" id="senden">Senden</button>
  </form>
</main>

<script>
const TOKEN = "__TOKEN__";
window.__fehler = [];
window.addEventListener("error", (e) => {
  window.__fehler.push((e.message || "Fehler") + " (Zeile " + e.lineno + ")");
  const v = document.getElementById("version");
  if (v) { v.textContent = "Skriptfehler: " + (e.message || "unbekannt"); }
});
const VERLAUF = document.getElementById("verlauf");
const EINGABE = document.getElementById("eingabe");
const SENDEN = document.getElementById("senden");
const MIKRO = document.getElementById("mikro");
let CHAT = "web-" + Math.random().toString(36).slice(2, 8);
let SPRACHE = {};

async function api(pfad, optionen) {
  optionen = optionen || {};
  optionen.headers = Object.assign({"X-Altair-Token": TOKEN}, optionen.headers || {});
  if (optionen.body && typeof optionen.body === "string") {
    optionen.headers["Content-Type"] = "application/json";
  }
  const antwort = await fetch(pfad, optionen);
  if ((antwort.headers.get("Content-Type") || "").indexOf("json") < 0) {
    if (!antwort.ok) { throw new Error("HTTP " + antwort.status); }
    return antwort;
  }
  const daten = await antwort.json().catch(() => ({fehler: "Antwort war kein JSON"}));
  if (!antwort.ok) { throw new Error(daten.fehler || ("HTTP " + antwort.status)); }
  return daten;
}

function esc(text) {
  return String(text).replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));
}

function zeilen(liste) {
  return liste.filter(x => x !== null && x !== undefined && x !== "")
      .map((x, i) => '<span class="z' + (i > 0 ? ' leise' : '') + '">' + esc(x) + '</span>')
      .join("");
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
    const schnell = await api("/api/status?schnell=1");
    zeichnen(schnell);
    const s = await api("/api/status");
    zeichnen(s);
  } catch (fehler) {
    document.getElementById("version").textContent = "Status nicht lesbar: " + fehler.message;
  }
}

function zeichnen(s) {
    const b = s.backend || {}, bu = s.budget || {}, g = s.gedaechtnis || {};
    SPRACHE = s.sprache || {};
    document.getElementById("version").textContent = s.version + " · " + s.plattform;
    document.getElementById("backend").innerHTML = b.fehler
      ? zeilen([b.fehler])
      : zeilen([b.modell, b.url,
                b.erreichbar === null || b.erreichbar === undefined
                  ? "wird geprüft …" : (b.erreichbar ? "erreichbar" : "nicht erreichbar")]);
    document.getElementById("budget").innerHTML = bu.tokens
      ? zeilen([bu.tokens.toLocaleString("de-DE") + " Tokens · Tier " + bu.tier,
                (bu.werkzeuge != null ? bu.werkzeuge + " Werkzeuge" : "ohne Werkzeuge") +
                " · " + (bu.gedaechtnis_z != null ? bu.gedaechtnis_z + " Z Gedächtnis" : "?"),
                [bu.quantisierung, bu.quelle].filter(Boolean).join(" · ")])
      : zeilen(["kein Backend eingerichtet"]);
    document.getElementById("stand").innerHTML = g.fehler
      ? zeilen([g.fehler])
      : zeilen([g.fakten + " Fakt(en) · " + g.vektoren + " eingebettet",
                g.note + (g.aktiv && g.modell ? " (" + g.modell + ", " + g.dim + " Dim.)" : "")]);
    // Jeder Block einzeln: ein Fehler in einer Karte darf die anderen nicht mit ausblenden.
    try { faktenZeichnen(s.fakten || []); } catch (e) { console.error("Fakten:", e); }
    try { dateienZeichnen(s.dateien || []); } catch (e) { console.error("Dateien:", e); }
    try { spracheZeichnen(SPRACHE); } catch (e) { console.error("Sprache:", e); }
}

function faktenZeichnen(liste) {
  const ziel = document.getElementById("fakten");
  ziel.innerHTML = "";
  liste.forEach(f => {
    const zeile = document.createElement("div");
    zeile.className = "fakt";
    const nr = document.createElement("span"); nr.className = "nr"; nr.textContent = "#" + f.id;
    const txt = document.createElement("span"); txt.className = "name"; txt.textContent = f.text;
    const knopf = document.createElement("button");
    knopf.textContent = "×"; knopf.title = "Fakt vergessen";
    knopf.onclick = async () => {
      if (!confirm("Fakt #" + f.id + " wirklich vergessen?")) { return; }
      await api("/api/memory/" + f.id, {method: "DELETE"});
      status();
    };
    zeile.append(nr, txt, knopf);
    ziel.appendChild(zeile);
  });
  if (!liste.length) {
    const leer = document.createElement("div"); leer.className = "leer";
    leer.textContent = "noch nichts gemerkt"; ziel.appendChild(leer);
  }
}

function dateienZeichnen(liste) {
  const ziel = document.getElementById("dateien");
  ziel.innerHTML = "";
  liste.forEach(d => {
    const zeile = document.createElement("div");
    zeile.className = "datei";
    const name = document.createElement("span");
    name.className = "name"; name.textContent = d.name;
    name.title = "in den Chat einfügen";
    name.onclick = () => {
      EINGABE.value = (EINGABE.value ? EINGABE.value + " " : "") + "@datei:" + d.name + " ";
      EINGABE.focus();
    };
    const groesse = document.createElement("span");
    groesse.className = "groesse";
    groesse.textContent = d.zeichen >= 1024 ? (Math.round(d.zeichen / 1024) + " kZ")
                                            : (d.zeichen + " Z");
    const knopf = document.createElement("button");
    knopf.textContent = "×"; knopf.title = "Datei löschen";
    knopf.onclick = async () => {
      if (!confirm("Datei " + d.name + " löschen?")) { return; }
      await api("/api/dateien/" + encodeURIComponent(d.name), {method: "DELETE"});
      status();
    };
    zeile.append(name, groesse, knopf);
    ziel.appendChild(zeile);
  });
  if (!liste.length) {
    const leer = document.createElement("div"); leer.className = "leer";
    leer.textContent = "keine Datei"; ziel.appendChild(leer);
  }
}

function spracheZeichnen(s) {
  const w = s.whisper || {}, t = s.tts || {};
  document.getElementById("whisper-punkt").className = "punkt" + (w.gesetzt ? " an" : "");
  document.getElementById("tts-punkt").className = "punkt" + (t.gesetzt ? " an" : "");
  document.getElementById("sprache-text").innerHTML = zeilen([
    w.gesetzt ? "Whisper: " + w.url : "Whisper: nicht gesetzt",
    t.gesetzt ? "TTS: " + (t.url || (t.art === "google" ? "Google Translate"
                                                       : "Endpunkt gesetzt"))
              : "TTS: nicht gesetzt"]);
  const mikro = document.getElementById("mikro");
  mikro.disabled = !w.gesetzt;
  mikro.title = w.gesetzt ? "Aufnehmen und mit Whisper umwandeln"
                          : "Whisper-Endpunkt fehlt — siehe Kasten rechts unten";
  const kasten = document.getElementById("sprache-hinweis");
  if (w.gesetzt && t.gesetzt) {
    kasten.style.display = "none";
  } else {
    kasten.style.display = "block";
    kasten.textContent = "Eintrag in backends.json (neben \\"backends\\"):\\n" + s.beispiel;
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
    const a = await api("/api/chat", {method: "POST",
                                     body: JSON.stringify({chat: CHAT, text: text})});
    wartend.textContent = a.antwort;
    if (a.bild) {
      const bild = document.createElement("img");
      bild.src = "/api/bild/" + encodeURIComponent(a.bild);
      wartend.appendChild(bild);
    }
    const q = document.createElement("div");
    q.className = "quittung"; q.textContent = a.quittung;
    wartend.appendChild(q);
    vorlesenKnopf(wartend, a.antwort);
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

function vorlesenKnopf(blase, text) {
  if (!SPRACHE || !SPRACHE.tts || !SPRACHE.tts.gesetzt) { return; }
  const knopf = document.createElement("button");
  knopf.className = "vorlesen"; knopf.textContent = "🔊"; knopf.title = "vorlesen";
  knopf.onclick = async () => {
    knopf.disabled = true; knopf.textContent = "…";
    try {
      const antwort = await api("/api/tts", {method: "POST",
                                             body: JSON.stringify({text: text})});
      const blob = await antwort.blob();
      const audio = new Audio(URL.createObjectURL(blob));
      audio.play();
    } catch (fehler) {
      alert("TTS: " + fehler.message);
    } finally {
      knopf.disabled = false; knopf.textContent = "🔊";
    }
  };
  blase.appendChild(knopf);
}

document.getElementById("datei-knopf").onclick = () => document.getElementById("datei-feld").click();
document.getElementById("datei-feld").onchange = async (ereignis) => {
  const datei = ereignis.target.files[0];
  if (!datei) { return; }
  const knopf = document.getElementById("datei-knopf");
  knopf.textContent = "…";
  try {
    const inhalt = await datei.text();
    await api("/api/dateien", {method: "POST",
                              body: JSON.stringify({name: datei.name, inhalt: inhalt})});
    status();
  } catch (fehler) {
    alert("Datei: " + fehler.message);
  } finally {
    knopf.textContent = "+";
    ereignis.target.value = "";
  }
};

SENDEN.onclick = (e) => { e.preventDefault(); senden(); };
EINGABE.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); senden(); }
});

MIKRO.onclick = async () => {
  if (MIKRO.classList.contains("aufnahme")) { return; }
  let strom;
  try {
    strom = await navigator.mediaDevices.getUserMedia({audio: true});
  } catch (fehler) {
    alert("Mikrofon nicht erlaubt: " + fehler.message);
    return;
  }
  const aufnahme = new MediaRecorder(strom);
  const teile = [];
  aufnahme.ondataavailable = (e) => { if (e.data.size) { teile.push(e.data); } };
  aufnahme.onstop = async () => {
    strom.getTracks().forEach(t => t.stop());
    MIKRO.classList.remove("aufnahme");
    const blob = new Blob(teile, {type: aufnahme.mimeType || "audio/webm"});
    MIKRO.textContent = "…";
    try {
      const d = await api("/api/whisper", {method: "POST", body: blob,
                                          headers: {"X-Dateiname": "aufnahme.webm"}});
      if (d.text) {
        EINGABE.value = (EINGABE.value ? EINGABE.value + " " : "") + d.text;
        EINGABE.focus();
      } else {
        alert("Whisper hat nichts erkannt.");
      }
    } catch (fehler) {
      alert("Whisper: " + fehler.message);
    } finally {
      MIKRO.textContent = "🎤";
    }
  };
  aufnahme.start();
  MIKRO.classList.add("aufnahme");
  MIKRO.textContent = "■";
  setTimeout(() => { if (aufnahme.state === "recording") { aufnahme.stop(); } }, 30000);
  MIKRO.onclick = () => { if (aufnahme.state === "recording") { aufnahme.stop(); } };
};

// Zweimal: einmal sofort, einmal wenn die Seite fertig ist. Ein einzelner Aufruf kann
// verschluckt werden, wenn der Browser die Seite noch zusammensetzt — dann steht „lade Status …".
status();
window.addEventListener("load", () => { status(); EINGABE.focus(); });
EINGABE.focus();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------------------------
# Daten
# ---------------------------------------------------------------------------------------------
def _db():
    from altair.chat import _db as oeffnen
    from altair import pfade
    return oeffnen(pfade.db_pfad())


def _datenordner() -> Path:
    from altair import pfade
    return pfade.daten_ordner()


def _datei_ordner() -> Path:
    ordner = _datenordner() / "dateien"
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


def sauberer_name(name: str) -> str:
    """Nur ein Dateiname, kein Pfad — und keine Zeichen, die Windows nicht mag."""
    basis = Path(str(name or "")).name.strip()
    basis = re.sub(r"[^0-9A-Za-zÄÖÜäöüß._ -]", "_", basis).strip(" .")
    return basis[:80] or "datei.txt"


def _dateien() -> List[Dict[str, Any]]:
    liste = []
    for pfad in sorted(_datei_ordner().iterdir()):
        if not pfad.is_file():
            continue
        try:
            text = pfad.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        liste.append({"name": pfad.name, "zeichen": len(text),
                      "bytes": pfad.stat().st_size})
    return liste


def _datei_text(name: str) -> str:
    ziel = _datei_ordner() / sauberer_name(name)
    if not ziel.is_file():
        return ""
    return ziel.read_text(encoding="utf-8", errors="replace")


def datei_kontext(text: str) -> Tuple[str, List[str]]:
    """@datei:name im Text durch den Inhalt ersetzen — begrenzt, damit das Fenster reicht."""
    namen = re.findall(r"@datei:([^\s]+)", text)
    if not namen:
        return text, []
    bloecke, benutzt, rest = [], [], MAX_DATEIEN_ZEICHEN
    for name in dict.fromkeys(namen):
        inhalt = _datei_text(name)
        if not inhalt:
            bloecke.append(f"[Datei {name}: nicht gefunden]")
            continue
        if rest <= 0:
            bloecke.append(f"[Datei {name}: weggelassen, Kontext voll]")
            continue
        erlaubt = min(MAX_DATEI_ZEICHEN, rest)
        stueck = inhalt[:erlaubt]
        rest -= len(stueck)
        if len(inhalt) > len(stueck):
            stueck += f"\n[… {len(inhalt) - len(stueck)} Zeichen abgeschnitten]"
        bloecke.append(f"[Datei {name}]\n{stueck}\n[Ende {name}]")
        benutzt.append(name)
    return "\n\n".join(bloecke) + "\n\n" + text, benutzt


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


def _http_fehler(exc: Exception) -> str:
    """Antworttext mitnehmen — 'HTTPError: Forbidden' sagt niemandem, was falsch ist."""
    rumpf = ""
    lesen = getattr(exc, "read", None)
    if callable(lesen):
        try:
            rumpf = lesen().decode("utf-8", "replace")[:240]
        except Exception:                                         # noqa: BLE001
            rumpf = ""
    code = getattr(exc, "code", "?")
    return f"HTTP {code}: {rumpf}" if rumpf else f"HTTP {code}: {exc}"


GOOGLE_TTS = "https://translate.google.com/translate_tts"
GOOGLE_STUECK = 170          # mehr nimmt der Endpunkt nicht in einem Aufruf


def _text_stuecke(text: str, groesse: int = GOOGLE_STUECK) -> List[str]:
    """An Wortgrenzen teilen — Google Translate TTS schluckt nur kurze Texte pro Aufruf."""
    stuecke, rest = [], " ".join(text.split())
    while rest:
        if len(rest) <= groesse:
            stuecke.append(rest)
            break
        schnitt = rest.rfind(" ", 0, groesse)
        if schnitt <= 0:
            schnitt = groesse
        stuecke.append(rest[:schnitt].strip())
        rest = rest[schnitt:].strip()
    return stuecke


def _google_tts(text: str, sprache: str = "de", basis: str = "") -> Tuple[bytes, str]:
    """Google Translate TTS: kein Key, kein JSON, dafür MP3 in Stücken (inoffizieller Endpunkt)."""
    from urllib.parse import quote
    ziel = (basis or GOOGLE_TTS).split("?")[0]
    teile = []
    for stueck in _text_stuecke(text):
        adresse = (f"{ziel}?ie=UTF-8&client=tw-ob&tl={quote(sprache)}&q={quote(stueck)}")
        anfrage = urllib.request.Request(adresse, method="GET")
        anfrage.add_header("User-Agent", _kennung())          # ohne UA gibt es 403
        anfrage.add_header("Referer", "https://translate.google.com/")
        with urllib.request.urlopen(anfrage, timeout=60) as antwort:
            teile.append(antwort.read())
    return b"".join(teile), "audio/mpeg"


def _kennung() -> str:
    from altair import __version__
    return f"altair/{__version__}"


def _schluessel(block: Dict[str, Any], feld: str) -> str:
    """'env:NAME', 'config:FELD' oder Klartext — gleiche Regel wie bei den Backends."""
    from altair import registry
    return registry.api_key({"api_key": block.get(feld)})


def sprache_stand() -> Dict[str, Any]:
    """Whisper/TTS: nur melden, ob und wo ein Endpunkt eingetragen ist. Keine Modelle mitbringen."""
    from altair import registry
    block = registry.sprache_block()
    whisper = {"url": str(block.get("whisper_url") or "").strip(),
               "modell": str(block.get("whisper_modell") or "whisper-1"),
               "key": _schluessel(block, "whisper_key")}
    tts = {"url": str(block.get("tts_url") or "").strip(),
           "modell": str(block.get("tts_modell") or "tts-1"),
           "stimme": str(block.get("tts_stimme") or "alloy"),
           "key": _schluessel(block, "tts_key"),
           "art": str(block.get("tts_art") or "openai").strip().lower(),
           "sprache": str(block.get("tts_sprache") or "de"),
           "max_zeichen": block.get("tts_max_zeichen")}
    whisper["gesetzt"] = bool(whisper["url"])
    # Google-Art braucht keine Adresse: der Endpunkt ist bekannt (tts_url darf ihn überschreiben).
    tts["gesetzt"] = bool(tts["url"]) or tts["art"] == "google"
    return {"whisper": whisper, "tts": tts, "beispiel": SPRACHE_BEISPIEL}


_BERICHT: Dict[str, Any] = {"zeit": 0.0, "daten": {}}
BERICHT_SEKUNDEN = 30.0


def _bericht(alias: str, tier: str, schnell: bool = False) -> Dict[str, Any]:
    """doctor.bericht fragt den Backend-Endpunkt — im Dashboard reicht das alle 30 Sekunden.

    Beim ersten Aufbau der Seite (`schnell`) wird gar nicht geprüft: die Karten sollen sofort
    stehen, das „erreichbar" darf nachkommen.
    """
    import time as _zeit
    if schnell:
        return {"modell_registry": (_registry_eintrag(alias) or {}).get("model") or "?",
                "base_url": (_registry_eintrag(alias) or {}).get("base_url") or "?",
                "erreichbar": None, "budget": {}, "n_ctx": None}
    jetzt = _zeit.time()
    if _BERICHT["daten"] and jetzt - _BERICHT["zeit"] < BERICHT_SEKUNDEN:
        return _BERICHT["daten"]
    from altair import doctor
    daten = doctor.bericht(alias, tier)
    _BERICHT.update({"zeit": jetzt, "daten": daten})
    return daten


def _registry_eintrag(alias: str) -> Dict[str, Any]:
    from altair import registry
    return registry.eintrag(alias) or {}


def _gedaechtnis_kurz() -> Dict[str, Any]:
    """Nur zählen — für den ersten Aufbau der Seite, ohne den Embedding-Endpunkt anzupingen."""
    from altair import vektoren
    try:
        conn = _db()
        try:
            vektoren.stand(conn)
            notizen = conn.execute("select count(*) from notizen").fetchone()[0]
            vek = conn.execute("select count(*) from vektoren").fetchone()[0]
        finally:
            conn.close()
    except Exception as exc:                                        # noqa: BLE001
        return {"fehler": f"nicht lesbar ({exc.__class__.__name__})"}
    return {"fakten": notizen, "vektoren": vek, "dim": 0, "modell": "", "aktiv": None,
            "note": "Vektor-Endpunkt wird geprüft …"}


def _gedaechtnis_lang() -> Dict[str, Any]:
    from altair import doctor
    try:
        g = doctor.gedaechtnis()
    except Exception as exc:                                        # noqa: BLE001
        return {"fehler": f"nicht lesbar ({exc.__class__.__name__})"}
    return {"fakten": g.get("notizen", 0),
            "vektoren": g.get("vektoren", 0),
            "dim": g.get("dim") or 0,
            "modell": g.get("modell") or "",
            "aktiv": bool(g.get("erreichbar")),
            "note": ("Vektoren aktiv" if g.get("erreichbar")
                     else "ohne Vektor-Endpunkt — Stichwortsuche")}


def _status(schnell: bool = False) -> dict:
    from altair import doctor, registry

    daten: Dict[str, Any] = {"version": "", "plattform": "", "backend": {}, "budget": {},
                             "gedaechtnis": {}, "fakten": [], "dateien": [],
                             "sprache": {}, "fehler": None}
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
        bericht = _bericht(alias, eintrag.get("tier") or "slim", schnell=schnell)
        if bericht.get("fehler") and not bericht.get("base_url"):
            daten["backend"] = {"alias": alias, "fehler": str(bericht["fehler"])}
        else:
            b = bericht.get("budget") or {}
            daten["backend"] = {"alias": alias,
                               "modell": bericht.get("modell_registry") or "?",
                               "url": bericht.get("base_url") or "?",
                               "erreichbar": (None if bericht.get("erreichbar") is None
                                              else bool(bericht.get("erreichbar")))}
            daten["budget"] = {"tokens": b.get("n_ctx") or bericht.get("n_ctx") or 0,
                              "tier": b.get("tier") or eintrag.get("tier") or "?",
                              "werkzeuge": b.get("werkzeuge"),
                              "gedaechtnis_z": b.get("memory_chars"),
                              "turns": b.get("verlauf_turns"),
                              "quantisierung": bericht.get("quantisierung") or "",
                              "quelle": bericht.get("fenster_quelle") or ""}
    except Exception as exc:                                        # noqa: BLE001
        daten["backend"] = {"fehler": f"nicht eingerichtet ({exc.__class__.__name__})"}
    daten["gedaechtnis"] = _gedaechtnis_kurz() if schnell else _gedaechtnis_lang()
    try:
        conn = _db()
        try:
            daten["fakten"] = _fakten(conn)
        finally:
            conn.close()
    except Exception as exc:                                        # noqa: BLE001
        daten["fehler"] = f"Gedächtnis: {exc}"
    try:
        daten["dateien"] = _dateien()
    except Exception:                                               # noqa: BLE001
        daten["dateien"] = []
    daten["sprache"] = sprache_stand()
    return daten


# ---------------------------------------------------------------------------------------------
# Sprache: Whisper und TTS sind Endpunkte des Nutzers, nicht von altair
# ---------------------------------------------------------------------------------------------
def _post_json(url: str, nutzlast: dict, zeit: int = 120, schluessel: str = "") -> Tuple[bytes, str]:
    rumpf = json.dumps(nutzlast).encode("utf-8")
    anfrage = urllib.request.Request(url, data=rumpf, method="POST")
    anfrage.add_header("Content-Type", "application/json")
    anfrage.add_header("User-Agent", _kennung())
    if schluessel:
        anfrage.add_header("Authorization", f"Bearer {schluessel}")
    with urllib.request.urlopen(anfrage, timeout=zeit) as antwort:
        return antwort.read(), antwort.headers.get("Content-Type") or "audio/wav"


def _transkription(roh: bytes, dateiname: str, url: str, modell: str,
                   schluessel: str = "") -> str:
    """OpenAI-kompatibel: multipart an <url>/audio/transcriptions. Von Hand gebaut, weil cgi weg ist."""
    ziel = url.rstrip("/")
    if not ziel.endswith("/audio/transcriptions"):
        ziel += "/audio/transcriptions"
    grenze = "----altair" + secrets.token_hex(8)
    art = mimetypes.guess_type(dateiname)[0] or "application/octet-stream"
    teile = [
        f"--{grenze}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n{modell}\r\n".encode(),
        (f"--{grenze}\r\nContent-Disposition: form-data; name=\"file\"; "
         f"filename=\"{dateiname}\"\r\nContent-Type: {art}\r\n\r\n").encode(),
        roh,
        f"\r\n--{grenze}--\r\n".encode(),
    ]
    anfrage = urllib.request.Request(ziel, data=b"".join(teile), method="POST")
    anfrage.add_header("Content-Type", f"multipart/form-data; boundary={grenze}")
    # Ohne eigenen User-Agent antwortet Groq mit 403 "Access denied" (Python-urllib wird geblockt).
    anfrage.add_header("User-Agent", _kennung())
    if schluessel:
        anfrage.add_header("Authorization", f"Bearer {schluessel}")
    with urllib.request.urlopen(anfrage, timeout=300) as antwort:
        daten = json.loads(antwort.read().decode("utf-8", "replace") or "{}")
    return str(daten.get("text") or daten.get("transcript") or "").strip()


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

    def _fehler(self, text: str, code: int = 400, hinweis: str = "") -> None:
        daten = {"fehler": text}
        if hinweis:
            daten["hinweis"] = hinweis
        self._json(daten, code)

    def _token_ok(self) -> bool:
        return self.headers.get("X-Altair-Token", "") == self.token

    def _rumpf(self) -> dict:
        laenge = int(self.headers.get("Content-Length") or 0)
        if not laenge:
            return {}
        roh = self.rfile.read(laenge)
        try:
            daten = json.loads(roh.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}
        return daten if isinstance(daten, dict) else {}

    def _roh(self) -> bytes:
        laenge = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(laenge) if laenge else b""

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
            frage = parse_qs(urlparse(self.path).query)
            schnell = (frage.get("schnell") or [""])[0] in ("1", "true", "ja")
            try:
                self._json(_status(schnell=schnell))
            except Exception as exc:                                 # noqa: BLE001
                self._fehler(f"Status nicht lesbar: {exc}", 500)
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
        if pfad == "/api/dateien":
            self._json({"dateien": _dateien()})
            return
        if pfad.startswith("/api/bild/"):
            self._bild(pfad[len("/api/bild/"):])
            return
        self._fehler("unbekannter Pfad", 404)

    def _bild(self, name: str) -> None:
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
        if pfad == "/api/chat":
            self._chat(self._rumpf())
            return
        if pfad == "/api/memory":
            self._merken(self._rumpf())
            return
        if pfad == "/api/dateien":
            self._datei_hochladen(self._rumpf())
            return
        if pfad == "/api/whisper":
            self._whisper()
            return
        if pfad == "/api/tts":
            self._tts(self._rumpf())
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
        if pfad.startswith("/api/dateien/"):
            self._datei_loeschen(unquote(pfad.rsplit("/", 1)[-1]))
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
            prompt, benutzt = datei_kontext(text)
            antwort = Chat().antworten(chat_id, prompt)
            self._json({"antwort": antwort.text, "quittung": antwort.zeile(),
                        "bild": Path(antwort.bild).name if antwort.bild else None,
                        "dateien": benutzt,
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

    def _datei_hochladen(self, daten: dict) -> None:
        name = sauberer_name(daten.get("name") or "")
        inhalt = daten.get("inhalt")
        if not isinstance(inhalt, str) or not inhalt.strip():
            self._fehler("Datei ist leer oder kein Text")
            return
        roh = inhalt.encode("utf-8")
        if len(roh) > MAX_DATEI_BYTES:
            self._fehler(f"Datei zu groß ({len(roh) // 1024} KB, erlaubt "
                         f"{MAX_DATEI_BYTES // 1024} KB)")
            return
        try:
            ziel = _datei_ordner() / name
            ziel.write_text(inhalt, encoding="utf-8")
            self._json({"ok": True, "name": name, "zeichen": len(inhalt)})
        except OSError as exc:
            self._fehler(f"nicht speicherbar: {exc}", 500)

    def _datei_loeschen(self, name: str) -> None:
        ziel = _datei_ordner() / sauberer_name(name)
        if not ziel.is_file():
            self._fehler("Datei nicht gefunden", 404)
            return
        try:
            ziel.unlink()
            self._json({"ok": True})
        except OSError as exc:
            self._fehler(f"nicht löschbar: {exc}", 500)

    def _whisper(self) -> None:
        stand = sprache_stand()["whisper"]
        if not stand["gesetzt"]:
            self._fehler("Whisper ist nicht eingerichtet", 501,
                         "Eintrag 'sprache.whisper_url' in backends.json — "
                         "altair bringt kein Sprachmodell mit.")
            return
        roh = self._roh()
        if not roh:
            self._fehler("keine Audiodaten")
            return
        name = sauberer_name(self.headers.get("X-Dateiname") or "aufnahme.webm")
        try:
            text = _transkription(roh, name, stand["url"], stand["modell"],
                                  stand.get("key") or "")
            self._json({"text": text})
        except urllib.error.HTTPError as exc:
            self._fehler(f"Whisper: {_http_fehler(exc)}", 502)
        except urllib.error.URLError as exc:
            self._fehler(f"Whisper nicht erreichbar: {getattr(exc, 'reason', exc)}", 502)
        except Exception as exc:                                     # noqa: BLE001
            self._fehler(f"{exc.__class__.__name__}: {exc}", 500)

    def _tts(self, daten: dict) -> None:
        stand = sprache_stand()["tts"]
        text = (daten.get("text") or "").strip()
        if not text:
            self._fehler("kein Text")
            return
        if not stand["gesetzt"]:
            self._fehler("TTS ist nicht eingerichtet", 501,
                         "Eintrag 'sprache.tts_url' in backends.json — "
                         "altair bringt keine Stimme mit.")
            return
        grenze = int(stand.get("max_zeichen") or 1500)
        if stand.get("art") == "google":
            try:
                audio, art = _google_tts(text[:grenze], stand.get("sprache") or "de",
                                        stand.get("url") or "")
                self._sende(200, audio, art)
            except urllib.error.HTTPError as exc:
                self._fehler(f"TTS (Google): {_http_fehler(exc)}", 502)
            except urllib.error.URLError as exc:
                self._fehler(f"TTS (Google) nicht erreichbar: {getattr(exc, 'reason', exc)}", 502)
            except Exception as exc:                                 # noqa: BLE001
                self._fehler(f"{exc.__class__.__name__}: {exc}", 500)
            return
        try:
            audio, art = _post_json(stand["url"],
                                    {"model": stand["modell"], "input": text[:grenze],
                                     "voice": stand["stimme"]},
                                    schluessel=stand.get("key") or "")
            self._sende(200, audio, art.split(";")[0] or "audio/wav")
        except urllib.error.HTTPError as exc:
            self._fehler(f"TTS: {_http_fehler(exc)}", 502)
        except urllib.error.URLError as exc:
            self._fehler(f"TTS nicht erreichbar: {getattr(exc, 'reason', exc)}", 502)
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
