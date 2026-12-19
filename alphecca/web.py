"""alphecca serve — das Dashboard, ohne eine einzige Abhängigkeit.

Warum: auf Windows ist die Exe ein schwarzes Konsolenfenster. Wer das Produkt ausprobiert, will
kein Terminal, sondern eine Seite: Chat, Gedächtnis, Status — und wenn er Dateien oder Sprache
will, Knöpfe dafür. Also `http.server` aus der Standardbibliothek, das HTML steckt in diesem Modul
(deshalb läuft es auch in der Exe ohne Beidateien).

Dateien und Sprache bringen keine Modelle mit. Beides zeigt einen Platzhalter mit dem genauen
Eintrag, der in backends.json gehört — Whisper und TTS sind Endpunkte des Nutzers, nicht von
alphecca.

Sicherheit: bindet standardmäßig nur an 127.0.0.1 und verlangt ein Zufallstoken. Solange der
Server nur lokal läuft, steht das Token im HTML — der Browser braucht es, um sich selbst zu
authentifizieren. Ist er an eine fremde Adresse gebunden, wird die Seite erst nach Eingabe des
Tokens ausgeliefert (sonst könnte jeder im LAN sie lesen und hätte damit Vollzugriff).
"""
from __future__ import annotations

import hmac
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
from urllib.parse import parse_qs, quote, unquote, urlparse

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
<title>alphecca</title>
<style>
  :root{
    --bg:#0d1117; --panel:#151b23; --rand:#232c38; --text:#e6edf3; --leise:#8b949e;
    --akzent:#7ee787; --nutzer:#1f6feb; --fehler:#f85149; --warn:#d29922;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font:15px/1.55 "Segoe UI",system-ui,sans-serif;height:100vh;display:flex}
  aside{width:clamp(220px,26vw,320px);flex:0 0 clamp(220px,26vw,320px);
        border-right:1px solid var(--rand);padding:16px;overflow-y:auto;background:var(--panel)}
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
  main{flex:1;display:flex;flex-direction:column;min-width:0;min-height:0}
  /* Schmale Fenster (Vorschau-Pane, halbierter Bildschirm): Seitenleiste nach oben,
     Eingabe bleibt unten stehen und wird nicht von der Seitenleiste erdrückt. */
  @media (max-width:820px){
    body{flex-direction:column;overflow:hidden}
    aside{width:auto;flex:0 0 auto;max-height:38vh;border-right:none;
          border-bottom:1px solid var(--rand)}
    main{flex:1 1 auto;min-height:0}
    #verlauf{padding:14px 12px}
  }
  #verlauf{flex:1 1 auto;min-height:0;overflow-y:auto;padding:24px 28px;
           display:flex;flex-direction:column;gap:14px}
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
  form{display:flex;gap:10px;padding:16px 24px 20px;border-top:1px solid var(--rand);
       flex:0 0 auto}
  textarea{flex:1 1 auto;min-width:0;resize:none;height:56px;background:var(--panel);
           color:var(--text);border:1px solid var(--rand);border-radius:10px;padding:14px;
           font:inherit}
  @media (max-width:520px){
    form{gap:6px;padding:10px 12px 12px}
    textarea{padding:10px;height:48px}
    button.mikro{width:44px;font-size:16px}
    button.senden{padding:0 14px}
  }
  textarea:focus{outline:1px solid var(--akzent)}
  button.senden{background:var(--akzent);color:#0b1017;border:0;border-radius:10px;
                padding:0 22px;font-weight:700;cursor:pointer}
  button.senden:disabled{opacity:.45;cursor:default}
  button.mikro{background:var(--panel);color:var(--text);border:1px solid var(--rand);
               border-radius:10px;width:56px;font-size:18px;cursor:pointer}
  button.mikro.aufnahme{border-color:var(--fehler);color:var(--fehler)}
  button.mikro:disabled{opacity:.4;cursor:not-allowed}
  .karte label.feld{display:block;font-size:10.5px;color:var(--leise);margin:7px 0 2px}
  .karte label.feld select{width:100%;margin-top:2px;background:var(--panel);color:var(--text);
    border:1px solid var(--rand);border-radius:6px;padding:5px 7px;font:inherit;font-size:11.5px}
  .vek-knoepfe{display:flex;gap:6px;margin-top:9px}
  .vek-knoepfe button{flex:1;background:none;border:1px solid var(--rand);color:var(--text);
    border-radius:6px;padding:6px 4px;font:inherit;font-size:11px;cursor:pointer}
  .vek-knoepfe button:hover{border-color:var(--leise)}
  .vek-knoepfe button:disabled{opacity:.45;cursor:default}
  #einst-form label{display:block;font-size:10.5px;color:var(--leise);margin:7px 0 2px}
  #einst-form input,#einst-form select{width:100%;box-sizing:border-box;background:var(--panel);
    color:var(--text);border:1px solid var(--rand);border-radius:6px;padding:5px 7px;
    font:inherit;font-size:11.5px}
  #einst-form input::placeholder{color:var(--leise);opacity:.7}
  #e-speichern{margin-top:9px;width:100%;background:none;border:1px solid var(--rand);
    color:var(--text);border-radius:6px;padding:6px;font:inherit;font-size:11.5px;cursor:pointer}
  #e-speichern:hover{border-color:var(--leise)}
  /* Politur: neutraler Punkt, Rezept-Klappen, Startkarte, weichere Blasen */
  aside h1::before{content:"\25C6";color:var(--akzent);margin-right:7px;font-size:12px;vertical-align:1px}
  .sprache-zeile .punkt{background:var(--leise);opacity:.45}
  .sprache-zeile .punkt.an{background:var(--akzent);opacity:1}
  details.hinweis-kasten{margin-top:8px;font-size:11px;color:var(--leise)}
  details.hinweis-kasten summary{cursor:pointer;user-select:none}
  details.hinweis-kasten summary:hover{color:var(--text)}
  details.hinweis-kasten pre.hinweis{margin-top:6px}
  .start{margin:auto;max-width:600px;text-align:center;padding:24px 16px}
  .start .start-titel{font-size:22px;font-weight:700;letter-spacing:.2px;margin-bottom:8px}
  .start .leer{font-size:13.5px;line-height:1.6}
  .vorschlaege{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin-top:20px}
  .vorschlag{background:var(--panel);color:var(--text);border:1px solid var(--rand);
             border-radius:999px;padding:7px 15px;font:inherit;font-size:12.5px;cursor:pointer}
  .vorschlag:hover{border-color:var(--akzent);color:var(--akzent)}
  .msg.nutzer{background:linear-gradient(135deg,#1f6feb,#2f81f7)}
  .msg.bot{box-shadow:0 1px 0 rgba(255,255,255,.04) inset,0 6px 18px rgba(0,0,0,.18)}
  .quittung{display:inline-block;background:#0b1017;border:1px solid var(--rand);border-radius:6px;
            padding:2px 7px;margin-top:8px}
  /* Bild-Eingabe: Vorschau-Chip ueber der Eingabe, Miniatur in der Nutzerblase */
  #bild-chip{display:none;align-items:center;gap:8px;padding:10px 24px 0;font-size:12px;color:var(--leise)}
  #bild-chip img{height:44px;width:44px;object-fit:cover;border-radius:6px;border:1px solid var(--rand)}
  #bild-chip button{background:none;border:1px solid var(--rand);border-radius:6px;color:var(--text);
                    cursor:pointer;padding:1px 7px;font:inherit}
  #bild-chip button:hover{border-color:var(--fehler);color:var(--fehler)}
  .msg.nutzer img{display:block;max-width:min(320px,100%);max-height:240px;border-radius:8px;margin-bottom:6px}
</style>
</head>
<body>
<aside>
  <h1>alphecca</h1>
  <div class="unter" id="version">lade Status …</div>

  <div class="karte"><h2>Backend &amp; Budget</h2>
       <div class="wert" id="backend">—</div>
       <div class="wert" id="budget" style="margin-top:6px"></div></div>

  <div class="karte">
    <h2>Dateien <button id="datei-knopf" title="Textdatei hinzufügen">+</button></h2>
    <input type="file" id="datei-feld" style="display:none" accept=".txt,.md,.csv,.json,.log,.py,.sh,.yaml,.yml,.html,.xml,.ini,.cfg,.rst,.tex">
    <div id="dateien"><div class="leer">keine Datei</div></div>
  </div>

  <div class="karte">
    <h2>Sprache</h2>
    <div class="sprache-zeile"><span class="punkt" id="whisper-punkt"></span>Whisper (Eingabe)</div>
    <div class="sprache-zeile"><span class="punkt" id="tts-punkt"></span>TTS (Ausgabe)</div>
    <div class="wert" id="sprache-text">—</div>
    <details class="hinweis-kasten" id="sprache-hinweis" style="display:none"><summary>Rezept für backends.json</summary><pre class="hinweis" id="sprache-rezept"></pre></details>
  </div>

  <div class="karte">
    <h2>Vektoren</h2>
    <div class="sprache-zeile"><span class="punkt" id="vek-punkt"></span>Embedding</div>
    <div class="wert" id="vek-stand">—</div>
    <label class="feld">Modell<select id="vek-modell"></select></label>
    <label class="feld">Gerät<select id="vek-geraet">
      <option value="cpu">CPU (läuft überall)</option>
      <option value="gpu">GPU über Vulkan</option>
    </select></label>
    <div class="vek-knoepfe">
      <button type="button" id="vek-start">Laden &amp; starten</button>
      <button type="button" id="vek-stop">Stoppen</button>
    </div>
    <div class="wert" id="vek-meldung"></div>
  </div>

  <div class="karte">
    <h2>Einstellungen <button id="einst-knopf" title="Endpunkte und Modell eintragen">✎</button></h2>
    <div id="einst-form" style="display:none">
      <label>Backend-Adresse<input id="e-base" placeholder="http://127.0.0.1:1234/v1"></label>
      <label>Modell<input id="e-modell" placeholder="gemma-4-26b"></label>
      <label>Key (leer = alten behalten)<input id="e-key" placeholder="env:MEIN_KEY oder sk-…"></label>
      <label>Whisper-Adresse<input id="e-whisper" placeholder="https://api.groq.com/openai/v1"></label>
      <label>Whisper-Modell + Key<input id="e-whisper-modell" placeholder="whisper-large-v3-turbo"></label>
      <input id="e-whisper-key" placeholder="env:GROQ_API_KEY">
      <label>TTS<select id="e-tts-art">
        <option value="openai">eigener Server (OpenAI-kompatibel)</option>
        <option value="google">Google Translate (kostenlos, kein Key)</option>
      </select></label>
      <label>TTS-Adresse<input id="e-tts" placeholder="http://127.0.0.1:8086/v1/audio/speech"></label>
      <label>Stimme / Sprache<input id="e-tts-stimme" placeholder="alloy"></label>
      <input id="e-tts-sprache" placeholder="de">
      <button type="button" id="e-speichern">Speichern</button>
      <div class="wert" id="e-meldung"></div>
      <div class="leer" id="e-datei"></div>
    </div>
  </div>

  <div class="karte"><h2>Gedächtnis</h2><div class="wert" id="stand">—</div>
       <div id="fakten" style="max-height:160px;overflow-y:auto;margin-top:6px"></div></div>
</aside>

<main>
  <div id="verlauf">
    <div class="start" id="start">
      <div class="start-titel">Bereit. Was steht an?</div>
      <div class="leer">Frag etwas — oder sag „ich heiße …", dann merkt es sich das dauerhaft.</div>
      <div class="vorschlaege">
        <button type="button" class="vorschlag">Was kannst du?</button>
        <button type="button" class="vorschlag">Wie spät ist es?</button>
        <button type="button" class="vorschlag">Merke dir: ich trinke morgens gern Kaffee</button>
      </div>
    </div>
  </div>
  <div id="bild-chip"></div>
  <form id="form">
    <button type="button" class="mikro" id="bild-knopf" title="Bild anhängen — nur mit multimodalem Modell">🖼</button>
    <input type="file" id="bild-wahl" accept="image/jpeg,image/png,image/webp,image/gif" style="display:none">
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
document.querySelectorAll(".vorschlag").forEach(k => {
  k.onclick = () => { EINGABE.value = k.textContent; EINGABE.focus(); };
});
let SPRACHE = {};

async function api(pfad, optionen) {
  optionen = optionen || {};
  optionen.headers = Object.assign({"X-Alphecca-Token": TOKEN}, optionen.headers || {});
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
    const leer = VERLAUF.querySelector(".leer");
    if (leer && s.eingerichtet === false && s.frage) { leer.textContent = s.frage; }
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
    document.getElementById("sprache-rezept").textContent =
      "Eintrag in backends.json (neben \\"backends\\"):\\n" + s.beispiel;
  }
}

let BILD = null;
const BILDWAHL = document.getElementById("bild-wahl");
function zeichneBildChip() {
  const z = document.getElementById("bild-chip");
  z.innerHTML = "";
  z.style.display = BILD ? "flex" : "none";
  if (!BILD) { return; }
  const vorschau = document.createElement("img");
  vorschau.src = BILD.daten;
  const name = document.createElement("span");
  name.textContent = BILD.name;
  const weg = document.createElement("button");
  weg.type = "button"; weg.textContent = "×"; weg.title = "Bild entfernen";
  weg.onclick = () => { BILD = null; zeichneBildChip(); EINGABE.focus(); };
  z.append(vorschau, name, weg);
}
document.getElementById("bild-knopf").onclick = () => BILDWAHL.click();
BILDWAHL.onchange = () => {
  const datei = BILDWAHL.files[0];
  if (!datei) { return; }
  const leser = new FileReader();
  leser.onload = () => { BILD = {name: datei.name, daten: leser.result}; zeichneBildChip(); };
  leser.readAsDataURL(datei);
  BILDWAHL.value = "";
};

async function senden() {
  const text = EINGABE.value.trim();
  if (!text && !BILD) { return; }
  EINGABE.value = "";
  const start = VERLAUF.querySelector("#start"); if (start) { start.remove(); }
  const leer = VERLAUF.querySelector(".leer"); if (leer) { leer.remove(); }
  const bildJetzt = BILD; BILD = null; zeichneBildChip();
  const meine = blase("nutzer", text || "Bild");
  if (bildJetzt) {
    const mini = document.createElement("img");
    mini.src = bildJetzt.daten; mini.alt = bildJetzt.name;
    meine.prepend(mini);
  }
  SENDEN.disabled = true;
  const wartend = blase("bot", "…");
  try {
    const a = await api("/api/chat", {method: "POST",
                                     body: JSON.stringify({chat: CHAT, text: text, bild: bildJetzt})});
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
    if (bildJetzt) { BILD = bildJetzt; zeichneBildChip(); }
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

const EINST = document.getElementById("einst-form");
const MELDUNG = document.getElementById("e-meldung");

function einstZeigen(d) {
  document.getElementById("e-base").value = d.backend.base_url || "";
  document.getElementById("e-modell").value = d.backend.model || "";
  document.getElementById("e-key").value = "";
  document.getElementById("e-key").placeholder =
    d.backend.api_key.gesetzt ? "gesetzt — leer lassen zum Behalten" : "env:MEIN_KEY oder sk-…";
  document.getElementById("e-whisper").value = d.sprache.whisper_url || "";
  document.getElementById("e-whisper-modell").value = d.sprache.whisper_modell || "";
  document.getElementById("e-whisper-key").value = "";
  document.getElementById("e-whisper-key").placeholder =
    d.sprache.whisper_key.gesetzt ? d.sprache.whisper_key.verweis + " (gesetzt)"
                                  : "env:GROQ_API_KEY";
  document.getElementById("e-tts-art").value = d.sprache.tts_art || "openai";
  document.getElementById("e-tts").value = d.sprache.tts_url || "";
  document.getElementById("e-tts-stimme").value = d.sprache.tts_stimme || "";
  document.getElementById("e-tts-sprache").value = d.sprache.tts_sprache || "de";
  document.getElementById("e-datei").textContent = "Datei: " + d.datei;
}

document.getElementById("einst-knopf").onclick = async () => {
  const offen = EINST.style.display !== "none";
  EINST.style.display = offen ? "none" : "block";
  if (offen) return;
  MELDUNG.textContent = "lade …";
  try {
    einstZeigen(await api("/api/einstellungen"));
    MELDUNG.textContent = "";
  } catch (f) { MELDUNG.textContent = f.message; }
};

document.getElementById("e-speichern").onclick = async () => {
  MELDUNG.textContent = "speichere …";
  const koerper = {
    backend: {
      base_url: document.getElementById("e-base").value.trim(),
      model: document.getElementById("e-modell").value.trim(),
      api_key: document.getElementById("e-key").value.trim(),
    },
    sprache: {
      whisper_url: document.getElementById("e-whisper").value.trim(),
      whisper_modell: document.getElementById("e-whisper-modell").value.trim(),
      whisper_key: document.getElementById("e-whisper-key").value.trim(),
      tts_art: document.getElementById("e-tts-art").value,
      tts_url: document.getElementById("e-tts").value.trim(),
      tts_stimme: document.getElementById("e-tts-stimme").value.trim(),
      tts_sprache: document.getElementById("e-tts-sprache").value.trim(),
    },
  };
  try {
    const d = await api("/api/einstellungen", {method: "POST", body: JSON.stringify(koerper)});
    MELDUNG.textContent = "✓ " + d.meldung;
    zeichnen(d.status);                     // Statuskarten sofort aktualisieren
    einstZeigen(await api("/api/einstellungen"));
  } catch (f) { MELDUNG.textContent = f.message; }
};

// ---- Vektoren -------------------------------------------------------------------------
const VEK = {stand: null, job: {laeuft: false, text: "", fehler: ""}};

function vekZeichnen(d) {
  VEK.stand = d.stand || {}; VEK.job = d.job || {};
  const s = VEK.stand, server = s.server || {};
  const punkt = document.getElementById("vek-punkt");
  if (punkt) { punkt.className = "punkt " + (s.laeuft ? "an" : ""); }
  const modellFeld = document.getElementById("vek-modell");
  if (modellFeld && !modellFeld.options.length) {
    (d.modelle || []).forEach(m => {
      const o = document.createElement("option");
      o.value = m.key; o.textContent = m.titel + " (" + m.mb + " MB)";
      if (m.key === d.standard) { o.selected = true; }
      modellFeld.appendChild(o);
    });
  }
  const teile = [];
  if (s.laeuft) {
    teile.push("läuft: " + server.geraet.toUpperCase() + " · " + server.dim + " Dim. · Port " + server.port);
    teile.push(server.modell_key + " · seit " + server.start);
    document.getElementById("vek-geraet").value = server.geraet;
  } else if (s.installiert && s.installiert.length) {
    teile.push("nicht gestartet — Modell liegt bereit");
    teile.push(s.installiert.map(m => m.key + " " + m.mb + " MB").join(", "));
  } else {
    teile.push("kein Modell geladen");
    teile.push("Laden holt llama.cpp + GGUF in den Datenordner");
  }
  if (VEK.job.laeuft) { teile.push("⏳ " + (VEK.job.text || "läuft …")); }
  else if (VEK.job.fehler) { teile.push("Fehler: " + VEK.job.fehler); }
  document.getElementById("vek-stand").innerHTML = zeilen(teile);
  document.getElementById("vek-meldung").textContent = VEK.job.laeuft ? "" : (VEK.job.text || "");
  document.getElementById("vek-start").disabled = !!VEK.job.laeuft;
  document.getElementById("vek-stop").disabled = !!VEK.job.laeuft || !s.laeuft;
  if (VEK.job.laeuft) { setTimeout(vekLaden, 1500); }
}

async function vekLaden() {
  try { vekZeichnen(await api("/api/vektoren")); }
  catch (e) { document.getElementById("vek-stand").textContent = e.message; }
}

document.getElementById("vek-start").onclick = async () => {
  const koerper = {aktion: "starten", modell: document.getElementById("vek-modell").value,
                   geraet: document.getElementById("vek-geraet").value};
  VEK.job = {laeuft: true, text: "starte …", fehler: ""};
  vekZeichnen({stand: VEK.stand, job: VEK.job, modelle: [], standard: ""});
  try { await api("/api/vektoren", {method: "POST", body: JSON.stringify(koerper)}); }
  catch (e) { VEK.job = {laeuft: false, text: "", fehler: e.message}; }
  setTimeout(vekLaden, 800);
};

document.getElementById("vek-stop").onclick = async () => {
  try { await api("/api/vektoren", {method: "POST", body: JSON.stringify({aktion: "stoppen"})}); }
  catch (e) { document.getElementById("vek-meldung").textContent = e.message; }
  setTimeout(vekLaden, 600);
};

// Zweimal: einmal sofort, einmal wenn die Seite fertig ist. Ein einzelner Aufruf kann
// verschluckt werden, wenn der Browser die Seite noch zusammensetzt — dann steht „lade Status …".
status();
vekLaden();
window.addEventListener("load", () => { status(); vekLaden(); EINGABE.focus(); });
EINGABE.focus();
</script>
</body>
</html>
"""

# Ausgeliefert statt SEITE, wenn der Server im LAN hängt und das Token fehlt. Enthält bewusst
# kein Geheimnis: erst der richtige Token setzt ein Cookie, dann kommt die echte Seite.
ANMELDE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>alphecca — anmelden</title>
<style>
  :root{--bg:#0d1117; --panel:#151b23; --rand:#232c38; --text:#e6edf3; --leise:#8b949e;
        --akzent:#7ee787; --fehler:#f85149}
  *{box-sizing:border-box}
  body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;
       background:var(--bg);color:var(--text);font:15px/1.55 "Segoe UI",system-ui,sans-serif}
  form{width:min(360px,88vw);background:var(--panel);border:1px solid var(--rand);
       border-radius:12px;padding:22px}
  h1{font-size:17px;margin:0 0 4px;letter-spacing:.4px}
  p{color:var(--leise);font-size:12.5px;margin:0 0 14px}
  input{width:100%;background:var(--bg);color:var(--text);border:1px solid var(--rand);
        border-radius:8px;padding:10px 12px;font:inherit}
  input:focus{outline:1px solid var(--akzent)}
  button{margin-top:10px;width:100%;background:var(--akzent);color:#0b1017;border:0;
         border-radius:8px;padding:10px;font:inherit;font-weight:700;cursor:pointer}
  button:disabled{opacity:.45;cursor:default}
  #fehler{color:var(--fehler);font-size:12.5px;margin-top:8px;min-height:1.2em}
  code{font-family:ui-monospace,monospace;font-size:12px}
</style>
</head>
<body>
<form id="form">
  <h1>alphecca</h1>
  <p>Dieses Dashboard hängt im Netz. Das Token steht in der Konsole, in der
     <code>alphecca serve</code> läuft (oder in <code>ALPHECCA_WEB_TOKEN</code>).</p>
  <input id="token" type="password" autocomplete="current-password" placeholder="Token">
  <button id="knopf" type="submit">Anmelden</button>
  <div id="fehler"></div>
</form>
<script>
const FELD = document.getElementById("token");
const KNOPF = document.getElementById("knopf");
const FEHLER = document.getElementById("fehler");
FELD.focus();
document.getElementById("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  KNOPF.disabled = true;
  FEHLER.textContent = "";
  try {
    const antwort = await fetch("/api/anmelden", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({token: FELD.value.trim()}),
    });
    if (antwort.ok) { location.replace("/"); return; }
    FEHLER.textContent = "Token falsch.";
  } catch (f) {
    FEHLER.textContent = "Server nicht erreichbar: " + f.message;
  }
  KNOPF.disabled = false;
  FELD.select();
});
</script>
</body>
</html>
"""


def _gleich(a: str, b: str) -> bool:
    """Zwei Geheimnisse vergleichen, ohne bei der ersten falschen Stelle abzubrechen."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


# ---------------------------------------------------------------------------------------------
# Daten
# ---------------------------------------------------------------------------------------------
def _db():
    from alphecca.chat import _db as oeffnen
    from alphecca import pfade
    return oeffnen(pfade.db_pfad())


def _datenordner() -> Path:
    from alphecca import pfade
    return pfade.daten_ordner()


def _datei_ordner() -> Path:
    ordner = _datenordner() / "dateien"
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


def _bild_ordner() -> Path:
    """Bilder liegen getrennt von Textdateien — sonst wuerde _dateien() sie als Text lesen."""
    ordner = _datenordner() / "bilder"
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
    from alphecca import vektoren
    vektoren.stand(conn)                      # Tabelle anlegen, bevor sie abgefragt wird
    roh = conn.execute(
        "select n.id, n.text, n.bereich, n.chat_id, "
        "(select count(*) from vektoren v where v.notiz_id = n.id), n.status "
        "from notizen n where n.status='aktiv' order by n.id")
    fakten = []
    for nid, text, bereich, chat, vek, _status in roh:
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
    from alphecca import __version__
    return f"alphecca/{__version__}"


def _schluessel(block: Dict[str, Any], feld: str) -> str:
    """'env:NAME', 'config:FELD' oder Klartext — gleiche Regel wie bei den Backends."""
    from alphecca import registry
    return registry.api_key({"api_key": block.get(feld)})


def sprache_stand() -> Dict[str, Any]:
    """Whisper/TTS: nur melden, ob und wo ein Endpunkt eingetragen ist. Keine Modelle mitbringen."""
    from alphecca import registry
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
    from alphecca import doctor
    daten = doctor.bericht(alias, tier)
    _BERICHT.update({"zeit": jetzt, "daten": daten})
    return daten


def _registry_eintrag(alias: str) -> Dict[str, Any]:
    from alphecca import registry
    return registry.eintrag(alias) or {}


def _gedaechtnis_kurz() -> Dict[str, Any]:
    """Nur zählen — für den ersten Aufbau der Seite, ohne den Embedding-Endpunkt anzupingen."""
    from alphecca import vektoren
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
    from alphecca import doctor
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
    from alphecca import doctor, registry

    daten: Dict[str, Any] = {"version": "", "plattform": "", "backend": {}, "budget": {},
                             "gedaechtnis": {}, "fakten": [], "dateien": [],
                             "sprache": {}, "fehler": None}
    from alphecca import __version__
    daten["version"] = f"alphecca {__version__}"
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
    eingerichtet = _eingerichtet()
    daten["eingerichtet"] = eingerichtet
    if not eingerichtet:
        daten["frage"] = ERSTE_FRAGE       # erste Nachricht im Chat ist die Frage
    return daten


# ---------------------------------------------------------------------------------------------
# Vektoren: Embedding-Modell lokal laden (CPU oder GPU) und als Server betreiben
# ---------------------------------------------------------------------------------------------
_EMB_JOE: Dict[str, Any] = {"laeuft": False, "text": "", "fehler": ""}


def vektoren_stand() -> Dict[str, Any]:
    from alphecca import einbetten
    return {
        "stand": einbetten.stand(),
        "job": dict(_EMB_JOE),
        "modelle": [{"key": key, "titel": wert["titel"], "mb": wert["mb"], "dim": wert["dim"],
                     "sprachen": wert["sprachen"]} for key, wert in einbetten.MODELLE.items()],
        "standard": einbetten.STANDARD_MODELL,
        "ordner": str(einbetten.ordner()),
    }


def vektoren_start(modell: str, geraet: str) -> Tuple[bool, str]:
    """Im Hintergrund laden/starten — 639 MB dürfen keinen HTTP-Request blockieren."""
    if _EMB_JOE["laeuft"]:
        return False, "es läuft schon eine Einrichtung"
    _EMB_JOE.update({"laeuft": True, "text": "starte …", "fehler": ""})

    def arbeit() -> None:
        from alphecca import einbetten, pfade, registry
        try:
            def fortschritt(was: str, geholt: int, gesamt: int) -> None:
                _EMB_JOE["text"] = (f"{was}: {geholt / 1e6:.0f} / {gesamt / 1e6:.0f} MB"
                                    if gesamt else was)

            info = einbetten.starten(modell, geraet, fortschritt=fortschritt)
            ziel = pfade.config_pfad()
            daten: Dict[str, Any] = {}
            if ziel.exists():
                try:
                    daten = json.loads(ziel.read_text(encoding="utf-8")) or {}
                except (ValueError, OSError):
                    daten = {}
            daten["einbetten"] = {"art": "lokal", "modell": info["modell_key"],
                                  "geraet": info["geraet"], "port": info["port"]}
            registry.schreiben(daten)
            _EMB_JOE["text"] = f"läuft: {info['url']} · {info['dim']} Dim. · {info['geraet'].upper()}"
        except Exception as exc:                                        # noqa: BLE001
            _EMB_JOE["fehler"] = f"{exc.__class__.__name__}: {exc}"
            _EMB_JOE["text"] = "abgebrochen"
        finally:
            _EMB_JOE["laeuft"] = False

    threading.Thread(target=arbeit, daemon=True).start()
    return True, "läuft im Hintergrund — der Fortschritt steht in der Karte"


def vektoren_stoppen() -> Tuple[bool, str]:
    from alphecca import einbetten, pfade, registry
    beendet = einbetten.stoppen()
    ziel = pfade.config_pfad()
    if ziel.exists():
        try:
            daten = json.loads(ziel.read_text(encoding="utf-8")) or {}
            if (daten.get("einbetten") or {}).get("art") == "lokal":
                daten.pop("einbetten", None)
                registry.schreiben(daten)
        except (ValueError, OSError):
            pass
    return True, "gestoppt" if beendet else "er lief nicht"


# ---------------------------------------------------------------------------------------------
# Erststart: die Frage steht im Chat, die Antwort wird im Chat getippt
# ---------------------------------------------------------------------------------------------
ERSTE_FRAGE = (
    "Bevor ich denken kann, brauche ich ein Backend — ich bringe keins mit.\n"
    "Zwei Wege, beide direkt hier in den Chat:\n"
    "  · lokal — die Adresse deines Servers, z. B. http://192.0.2.10:1234/v1\n"
    "  · Hoster — dein API-Key, z. B. sk-… (OpenAI), gsk_… (Groq), sk-or-… (OpenRouter)\n"
    "Was hast du?")

# Präfix → Hoster. Reihenfolge zählt: spezifische vor generischem sk-.
HOSTER: Tuple[Tuple[str, str, str], ...] = (
    ("gsk_", "Groq", "https://api.groq.com/openai/v1"),
    ("sk-or-", "OpenRouter", "https://openrouter.ai/api/v1"),
    ("sk-ant-", "Anthropic (nicht OpenAI-kompatibel)", ""),
    ("sk-proj-", "OpenAI", "https://api.openai.com/v1"),
    ("sk-", "OpenAI", "https://api.openai.com/v1"),
)

# Je Hoster ein Modell, das fast immer da ist. Reihenfolge = Vorliebe.
LIEBLINGE = {
    "Groq": ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"),
    "OpenAI": ("gpt-4o-mini", "gpt-4o"),
    "OpenRouter": ("openai/gpt-4o-mini",),
    "lokal": (),
}

_ONBOARD: Dict[str, Any] = {}


def _eingerichtet() -> bool:
    from alphecca import registry
    try:
        daten = registry.laden()
    except Exception:                                              # noqa: BLE001
        return False
    backends = daten.get("backends") or {}
    if not isinstance(backends, dict) or not backends:
        return False
    return any(isinstance(e, dict) and e.get("base_url") for e in backends.values())


def _url_normal(text: str) -> str:
    """'192.0.2.10:1234' oder 'http://x:1234' → vollständige Basis mit /v1."""
    roh = text.strip().rstrip("/")
    if not roh.startswith(("http://", "https://")):
        roh = "http://" + roh
    if not roh.endswith("/v1") and "/v1/" not in roh:
        roh = roh + "/v1"
    return roh


def _modelle(base_url: str, schluessel: str = "") -> List[str]:
    """Modellnamen vom Endpunkt holen — llama.cpp, LM Studio und Ollama antworten unterschiedlich."""
    anfrage = urllib.request.Request(base_url.rstrip("/") + "/models", method="GET")
    anfrage.add_header("User-Agent", _kennung())
    if schluessel:
        anfrage.add_header("Authorization", f"Bearer {schluessel}")
    with urllib.request.urlopen(anfrage, timeout=15) as antwort:
        daten = json.loads(antwort.read().decode("utf-8", "replace"))
    roh = daten.get("data") if isinstance(daten, dict) else daten
    if not isinstance(roh, list):
        roh = (daten.get("models") if isinstance(daten, dict) else []) or []
    namen = []
    for eintrag in roh:
        if isinstance(eintrag, dict):
            name = eintrag.get("id") or eintrag.get("name") or eintrag.get("model")
        else:
            name = str(eintrag)
        if name:
            namen.append(str(name))
    return namen


def _waehle_modell(namen: List[str], hoster: str) -> str:
    for wunsch in LIEBLINGE.get(hoster, ()):
        for name in namen:
            if name == wunsch:
                return name
    for name in namen:                      # Whisper/TTS/Embedding sind keine Chat-Modelle
        if not any(k in name.lower() for k in ("whisper", "tts", "orpheus", "embed")):
            return name
    return namen[0] if namen else ""


def _eintragen(base_url: str, modell: str, key_verweis: str = "", tier: str = "") -> None:
    from alphecca import pfade, registry
    ziel = pfade.config_pfad()
    daten: Dict[str, Any] = {"default": "lokal", "backends": {}}
    if ziel.exists():
        try:
            alt = json.loads(ziel.read_text(encoding="utf-8")) or {}
            daten["backends"] = dict(alt.get("backends") or {})
            daten["default"] = alt.get("default") or "lokal"
            for feld in ("sprache", "einbetten"):
                if alt.get(feld):
                    daten[feld] = alt[feld]
        except (ValueError, OSError):
            pass
    alias = "lokal" if "127.0.0.1" in base_url or "localhost" in base_url else daten["default"]
    eintrag = dict(daten["backends"].get(alias) or {})
    eintrag.update({"base_url": base_url, "model": modell})
    if key_verweis:
        eintrag["api_key"] = key_verweis
    if tier:
        eintrag["tier"] = tier
    daten["backends"][alias] = eintrag
    daten["default"] = alias
    registry.schreiben(daten)
    _BERICHT["daten"] = {}


def onboarding(text: str) -> str:
    """Antwort im Chat deuten: Adresse, Key, oder Adresse+Modell. Gibt den Antworttext zurück."""
    text = (text or "").strip()
    if not text:
        return ERSTE_FRAGE
    teile = text.split()
    erster = teile[0]
    rest = " ".join(teile[1:]).strip()

    if _ONBOARD.get("schritt") == "modell":          # Modellname nachgeliefert
        ziel = str(_ONBOARD.get("url") or "")
        verweis = str(_ONBOARD.get("verweis") or "")
        hoster = str(_ONBOARD.get("hoster") or "")
        _ONBOARD.clear()
        return _abschluss(ziel, erster, verweis, hoster=hoster)

    # Adresse — mit oder ohne Modellnamen in derselben Nachricht
    if erster.startswith(("http://", "https://")) or _sieht_wie_adresse_aus(text):
        base_url = _url_normal(erster)
        if rest:                                     # "http://…:1234/v1 qwen3-4b"
            return _abschluss(base_url, rest, "")
        try:
            namen = _modelle(base_url)
        except Exception as exc:                                    # noqa: BLE001
            _ONBOARD.update({"schritt": "modell", "url": base_url})
            return (f"Unter {base_url} konnte ich keine Modellliste lesen ({exc.__class__.__name__}).\n"
                    "Zwei Wege: nenne mir den Modellnamen — oder schreib beides in eine Zeile:\n"
                    f"  {base_url} <modellname>")
        if not namen:
            _ONBOARD.update({"schritt": "modell", "url": base_url})
            return (f"{base_url} antwortet, nennt aber kein Modell. Wie heißt es?\n"
                    f"(Oder in einer Zeile: {base_url} <modellname>)")
        return _abschluss(base_url, _waehle_modell(namen, "lokal"), "")

    if erster.startswith("env:"):
        return ("Das ist ein Verweis, kein Wert. Trag ihn im ✎-Formular als Key ein — "
                "oder gib Adresse bzw. Key direkt hier.")

    hoster = _hoster_erkennen(erster)
    if hoster:
        name, url = hoster
        if not url:
            return (f"{name} spricht nicht OpenAI-kompatibel — nimm einen anderen Hoster "
                    "oder eine lokale Adresse.")
        from alphecca import setup
        verweis = setup._key_ablegen(name.lower().replace(" ", "-"), erster)
        if rest:                                     # Key + Modellname in einer Zeile
            return _abschluss(url, rest, verweis, hoster=name)
        try:
            namen = _modelle(url, erster)
        except Exception as exc:                                    # noqa: BLE001
            _ONBOARD.update({"schritt": "modell", "url": url, "verweis": verweis, "hoster": name})
            return (f"Key sieht nach {name} aus, aber die Modellliste kam nicht durch "
                    f"({exc.__class__.__name__}). Wie heißt das Modell?\n"
                    "Beispiel: gpt-4o-mini — oder alles in einer Zeile: <key> <modell>")
        return _abschluss(url, _waehle_modell(namen, name), verweis, hoster=name)

    # Nur meckern, wenn schon einmal gefragt wurde — beim ersten "hallo" ist die Frage Antwort genug.
    schon_gefragt = bool(_ONBOARD.get("gefragt"))
    _ONBOARD["gefragt"] = True
    if not schon_gefragt:
        return ERSTE_FRAGE
    return ("Damit komme ich nicht weiter — ich brauche eine Adresse (http://…) "
            "oder einen Key (sk-…, gsk_…).\n\n" + ERSTE_FRAGE)


def _sieht_wie_adresse_aus(text: str) -> bool:
    kandidat = text.split()[0] if text.split() else ""
    return bool(re.match(r"^(?:[\w.-]+|\d{1,3}(?:\.\d{1,3}){3}):\d{2,5}(?:/\S*)?$", kandidat))


def _hoster_erkennen(key: str) -> Optional[Tuple[str, str]]:
    kandidat = key.split()[0]
    if " " in key.strip() or len(kandidat) < 20:
        return None
    for praefix, name, url in HOSTER:
        if kandidat.startswith(praefix):
            return name, url
    return None


def _abschluss(base_url: str, modell: str, key_verweis: str, hoster: str = "") -> str:
    if not modell:
        return f"Adresse {base_url} gemerkt, aber ohne Modellname kann ich nicht starten. Wie heißt das Modell?"
    _eintragen(base_url, modell, key_verweis)
    wo = f" bei {hoster}" if hoster else ""
    zeile = f"Eingerichtet: {modell}{wo}\n{base_url}"
    if key_verweis:
        zeile += "\nKey liegt in keys.json (Rechte 600), nicht in backends.json."
    return zeile + "\n\nFrag mich was."


# ---------------------------------------------------------------------------------------------
# Einstellungen: was sonst nur in backends.json steht, hier im Browser
# ---------------------------------------------------------------------------------------------
GEHEIM = ("api_key", "whisper_key", "tts_key")


def _ist_url(wert: str) -> bool:
    return not wert or wert.startswith("http://") or wert.startswith("https://")


def einstellungen_lesen() -> Dict[str, Any]:
    """Aktuelle Werte — Geheimnisse nur als 'gesetzt', niemals im Klartext zurückgeben."""
    from alphecca import pfade, registry
    ziel = pfade.config_pfad()
    roh: Dict[str, Any] = {}
    if ziel.exists():
        try:
            roh = json.loads(ziel.read_text(encoding="utf-8")) or {}
        except (ValueError, OSError):
            roh = {}
    backends = roh.get("backends") or {}
    alias = str(roh.get("default") or (sorted(backends)[0] if backends else "lokal"))
    eintrag = dict(backends.get(alias) or {})
    einbetten = dict(roh.get("einbetten") or {})
    sprache = dict(roh.get("sprache") or {})

    def geheim(wert: Any) -> Dict[str, Any]:
        text = str(wert or "")
        offen = text.startswith("env:") or text.startswith("config:")
        return {"gesetzt": bool(text), "verweis": text if offen else ("***" if text else "")}

    return {
        "datei": str(ziel),
        "vorhanden": ziel.exists(),
        "default": alias,
        "backend": {
            "alias": alias,
            "base_url": str(eintrag.get("base_url") or ""),
            "model": str(eintrag.get("model") or ""),
            "tier": str(eintrag.get("tier") or ""),
            "api_key": geheim(eintrag.get("api_key")),
        },
        "einbetten": {"base_url": str(einbetten.get("base_url") or ""),
                      "model": str(einbetten.get("model") or "")},
        "sprache": {
            "whisper_url": str(sprache.get("whisper_url") or ""),
            "whisper_modell": str(sprache.get("whisper_modell") or ""),
            "whisper_key": geheim(sprache.get("whisper_key")),
            "tts_art": str(sprache.get("tts_art") or "openai"),
            "tts_url": str(sprache.get("tts_url") or ""),
            "tts_modell": str(sprache.get("tts_modell") or ""),
            "tts_stimme": str(sprache.get("tts_stimme") or ""),
            "tts_sprache": str(sprache.get("tts_sprache") or "de"),
        },
    }


def einstellungen_schreiben(daten: Dict[str, Any]) -> Tuple[bool, str]:
    """Werte übernehmen und speichern. Leere Textfelder löschen den Eintrag, leere Geheimnisse
    behalten den alten Wert (sonst löscht jedes Speichern den Key mit)."""
    from alphecca import pfade, registry
    ziel = pfade.config_pfad()
    roh: Dict[str, Any] = {}
    if ziel.exists():
        try:
            roh = json.loads(ziel.read_text(encoding="utf-8")) or {}
        except (ValueError, OSError):
            roh = {}
    if not isinstance(roh.get("backends"), dict):
        roh["backends"] = {}

    backend = daten.get("backend") or {}
    alias = (str(backend.get("alias") or roh.get("default") or "lokal")).strip().lower() or "lokal"
    eintrag = dict(roh["backends"].get(alias) or {})
    for feld in ("base_url", "model", "tier"):
        if feld in backend:
            wert = str(backend.get(feld) or "").strip()
            if feld == "base_url" and not _ist_url(wert):
                return False, "'base_url' muss mit http:// oder https:// beginnen"
            if wert:
                eintrag[feld] = wert
            else:
                eintrag.pop(feld, None)
    if backend.get("api_key") not in (None, ""):
        eintrag["api_key"] = str(backend["api_key"]).strip()
    if not eintrag.get("base_url"):
        return False, "Ohne 'base_url' kann kein Backend eingetragen werden"
    roh["backends"][alias] = eintrag
    roh.setdefault("default", alias)

    einbetten = daten.get("einbetten") or {}
    if einbetten:
        block = dict(roh.get("einbetten") or {})
        for feld in ("base_url", "model"):
            if feld in einbetten:
                wert = str(einbetten.get(feld) or "").strip()
                if feld == "base_url" and not _ist_url(wert):
                    return False, "'einbetten.base_url' muss mit http:// oder https:// beginnen"
                if wert:
                    block[feld] = wert
                else:
                    block.pop(feld, None)
        if block:
            roh["einbetten"] = block
        else:
            roh.pop("einbetten", None)

    sprache = daten.get("sprache") or {}
    if sprache:
        block = dict(roh.get("sprache") or {})
        for feld in ("whisper_url", "whisper_modell", "tts_url", "tts_modell",
                     "tts_stimme", "tts_sprache", "tts_art"):
            if feld in sprache:
                wert = str(sprache.get(feld) or "").strip()
                if feld in ("whisper_url", "tts_url") and not _ist_url(wert):
                    return False, f"'{feld}' muss mit http:// oder https:// beginnen"
                if wert:
                    block[feld] = wert
                else:
                    block.pop(feld, None)
        for feld in ("whisper_key", "tts_key"):
            if sprache.get(feld) not in (None, ""):
                block[feld] = str(sprache[feld]).strip()
        if block.get("tts_art") == "openai":
            block.pop("tts_art", None)          # "openai" ist die Vorgabe, muss nicht in der Datei stehen
        if block:
            roh["sprache"] = block
        else:
            roh.pop("sprache", None)

    try:
        registry.schreiben(roh)
    except OSError as exc:
        return False, f"nicht speicherbar ({exc})"
    _BERICHT["daten"] = {}                   # Backend-Bericht neu ermitteln
    return True, f"gespeichert: {ziel}"


# ---------------------------------------------------------------------------------------------
# Sprache: Whisper und TTS sind Endpunkte des Nutzers, nicht von alphecca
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
    grenze = "----alphecca" + secrets.token_hex(8)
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
    # True, sobald der Server an mehr als Loopback hängt: dann gibt es die Seite nur nach Token.
    oeffentlich = False
    server_version = "alphecca"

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
        return _gleich(self.headers.get("X-Alphecca-Token", ""), self.token)

    def _cookie_ok(self) -> bool:
        for stueck in (self.headers.get("Cookie") or "").split(";"):
            name, _, wert = stueck.strip().partition("=")
            if name == "alphecca_token" and wert:
                return _gleich(unquote(wert), self.token)
        return False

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
            if self.oeffentlich and not (self._token_ok() or self._cookie_ok()):
                self._sende(401, ANMELDE.encode("utf-8"), "text/html; charset=utf-8")
                return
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
        if pfad == "/api/vektoren":
            try:
                self._json(vektoren_stand())
            except Exception as exc:                                 # noqa: BLE001
                self._fehler(f"Vektoren nicht lesbar: {exc}", 500)
            return
        if pfad == "/api/einstellungen":
            try:
                self._json(einstellungen_lesen())
            except Exception as exc:                                 # noqa: BLE001
                self._fehler(f"Einstellungen nicht lesbar: {exc}", 500)
            return
        if pfad.startswith("/api/bild/"):
            self._bild(pfad[len("/api/bild/"):])
            return
        self._fehler("unbekannter Pfad", 404)

    def _bild(self, name: str) -> None:
        from alphecca import pfade
        ziel = (pfade.daten_ordner() / "bilder" / Path(unquote(name)).name).resolve()
        ordner = (pfade.daten_ordner() / "bilder").resolve()
        if ordner not in ziel.parents or not ziel.is_file():
            self._fehler("Bild nicht gefunden", 404)
            return
        art = mimetypes.guess_type(ziel.name)[0] or "application/octet-stream"
        self._sende(200, ziel.read_bytes(), art)

    def _anmelden(self, daten: dict) -> None:
        kennung = str(daten.get("token") or "").strip()
        if not kennung or not _gleich(kennung, self.token):
            self._fehler("Token fehlt oder falsch", 401)
            return
        rumpf = json.dumps({"ok": True}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(rumpf)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Set-Cookie",
                         f"alphecca_token={quote(self.token, safe='')}; Path=/; HttpOnly; "
                         f"SameSite=Strict; Max-Age={7 * 24 * 3600}")
        self.end_headers()
        self.wfile.write(rumpf)

    def do_POST(self) -> None:                                       # noqa: N802
        pfad = urlparse(self.path).path
        if pfad == "/api/anmelden":
            self._anmelden(self._rumpf())
            return
        if not self._token_ok():
            self._fehler("Token fehlt oder falsch", 401)
            return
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
        if pfad == "/api/vektoren":
            daten = self._rumpf()
            aktion = str(daten.get("aktion") or "starten").lower()
            if aktion == "stoppen":
                ok, meldung = vektoren_stoppen()
            else:
                ok, meldung = vektoren_start(str(daten.get("modell") or ""),
                                             str(daten.get("geraet") or "cpu"))
            self._json({"ok": ok, "meldung": meldung, "stand": vektoren_stand()})
            return
        if pfad == "/api/einstellungen":
            daten = self._rumpf()
            if not daten:
                self._fehler("erwartet wird ein JSON-Objekt mit den Feldern", 400)
                return
            try:
                ok, meldung = einstellungen_schreiben(daten)
            except Exception as exc:                                 # noqa: BLE001
                self._fehler(f"nicht gespeichert: {exc.__class__.__name__}: {exc}", 500)
                return
            if not ok:
                self._fehler(meldung, 400)
                return
            self._json({"ok": True, "meldung": meldung, "status": _status(schnell=True)})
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
    def _chat(self, daten: Dict[str, Any]) -> None:
        """Ohne konfiguriertes Backend gibt es keinen Modellaufruf — erst die Frage im Chat."""
        if not _eingerichtet():
            try:
                antwort = onboarding(str(daten.get("text") or ""))
            except Exception as exc:                                 # noqa: BLE001
                self._fehler(f"Einrichtung fehlgeschlagen: {exc.__class__.__name__}: {exc}", 500)
                return
            self._json({"antwort": antwort, "quittung": "", "bild": None,
                        "dateien": [], "werkzeuge": [], "eingerichtet": _eingerichtet()})
            return
        self._chat_laufen(daten)

    def _chat_laufen(self, daten: Dict[str, Any]) -> None:
        text = (daten.get("text") or "").strip()
        chat_id = (daten.get("chat") or "web").strip() or "web"
        bild_pfad = None
        anhang = daten.get("bild")
        if isinstance(anhang, dict) and anhang.get("daten"):
            from alphecca import vision
            try:
                bild_pfad = str(vision.speichern(str(anhang.get("name") or "bild"),
                                                 str(anhang.get("daten") or ""), _bild_ordner()))
            except ValueError as exc:
                self._fehler(f"Bild nicht übernommen: {exc}", 400)
                return
        if "@bild:" in text:
            from alphecca import vision
            text, marke = vision.marker_heraus(text)
            if marke and not bild_pfad:
                kandidat = _bild_ordner() / sauberer_name(marke)
                bild_pfad = str(kandidat) if kandidat.is_file() else str(marke)
        if not text and bild_pfad:
            text = "Was ist auf diesem Bild zu sehen?"
        if not text:
            self._fehler("kein Text")
            return
        try:
            from alphecca.chat import Chat
            prompt, benutzt = datei_kontext(text)
            antwort = Chat().antworten(chat_id, prompt, bild=bild_pfad)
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
            from alphecca import gedaechtnis
            from alphecca.chat import _einbetter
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
                         "alphecca bringt kein Sprachmodell mit.")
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
                         "alphecca bringt keine Stimme mit.")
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
            from alphecca import gedaechtnis
            conn = _db()
            try:
                treffer = gedaechtnis.loeschen(conn, nid)     # Notiz + Vektor
                conn.commit()
            finally:
                conn.close()
            if not treffer:
                self._fehler(f"Fakt #{nid} gibt es nicht", 404)
                return
            self._json({"ok": True})
        except Exception as exc:                                     # noqa: BLE001
            self._fehler(f"{exc.__class__.__name__}: {exc}", 500)


def _nur_lokal(host: str) -> bool:
    """Nur Loopback heißt: kein Netz, kein Fremdzugriff auf das HTML."""
    return host.strip("[]") in ("127.0.0.1", "localhost", "::1")


def bauen(host: str = "127.0.0.1", port: int = STANDARD_PORT,
          token: Optional[str] = None) -> ThreadingHTTPServer:
    """Server bauen, ohne ihn zu starten (Tests und `serve`)."""
    kennung = token or os.environ.get("ALPHECCA_WEB_TOKEN") or secrets.token_urlsafe(18)
    handler = type("AlpheccaHandler", (Handler,), {
        "token": kennung,
        "oeffentlich": not _nur_lokal(host),
    })
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def starten(host: str = "127.0.0.1", port: int = STANDARD_PORT, offen: bool = False,
            token: Optional[str] = None) -> int:
    from alphecca import konsole

    kennung = token or os.environ.get("ALPHECCA_WEB_TOKEN") or secrets.token_urlsafe(18)
    try:
        server = bauen(host, port, kennung)
    except OSError as exc:
        print(f"FEHLER: Port {port} nicht frei ({exc}). Anderer Port: alphecca serve --port 8766")
        return 1
    adresse = f"http://{host if host != '0.0.0.0' else '127.0.0.1'}:{server.server_port}/"
    print(f"[OK] alphecca Dashboard läuft: {adresse}")
    print("     Beenden mit Strg+C. Direktaufrufe brauchen X-Alphecca-Token.")
    if _nur_lokal(host):
        print("     Das Token steht im HTML; der Browser schickt es selbst mit.")
    else:
        print(f"[WARN] gebunden an {host} — der Agent hat Werkzeuge. Nur in vertrauenswürdigen "
              f"Netzen.")
        print(f"     Die Seite fragt beim Öffnen nach dem Token: {kennung}")
        print("     Wer das Token nicht kennt, bekommt statt der Seite nur das Anmeldefeld.")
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
