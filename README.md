# alphecca

**An agent that fits the context window your model actually has.** alphecca plugs into the LLM you
already run — llama.cpp, LM Studio, Ollama, vLLM, any OpenAI-compatible API — and installs nothing
on top: `pip install alphecca`, standard library only, no bundled model, no cloud account, no
telemetry.

Most agent frameworks spend more context on themselves than on your work. alphecca spends about
35 tokens per turn on memory, scales tool schemas and history to the window the backend reports,
and says *I can't check that* instead of making the answer up. After every turn it prints the bill:
`[TURN] 1 call | 322 in / 6 out | 0.00 ct`

That loop comes with a chat CLI, a localhost dashboard, tool calls, local vector memory on your
own embeddings endpoint, image input and a Telegram bridge — about 6,000 lines of Python, zero
dependencies. If it breaks, open an issue and paste the `[TURN]` line.

*Full docs below are in German. Up to 0.13.0 this project was called altair.*

---

**Ein kontext-sparsamer, erweiterbarer Agent, der kein Modell mitbringt.**

> **Bitte testen — gesucht sind Erfahrungen mit 12B-Modellen auf 12 GB VRAM.** Genau dort
> zählt die Staffelung: ein 12B in Q4 belegt die Karte, das Fenster bleibt klein, und ein
> Agent mit 25 Werkzeug-Schemas reißt den Turn ab. Wenn es bei dir bricht: Issue mit der
> `[TURN]`-Zeile aus der Ausgabe.

Du hast ein Modell laufen — llama.cpp, LM Studio, Ollama, vLLM oder eine Cloud-API mit Key.
alphecca ist der Agent drumherum: zwei Fragen beim Erststart, dann läuft es.
Kein `pip`, kein Docker, kein Node, keine Datenbank zum Aufsetzen.

```
llama.cpp · LM Studio · Ollama · vLLM · OpenRouter · alles mit /v1/chat/completions
```

## So sieht es aus

![alphecca Dashboard](https://raw.githubusercontent.com/d3z4d0r-collab/alphecca/master/docs/dashboard.png)

*Echter Lauf gegen ein lokales Gemma-4-26B: Fakt per Werkzeug gespeichert, Uhrzeit per Werkzeug
geholt, jeder Turn mit Quittung. Links, was alphecca beim Backend selbst abgefragt hat.*

Drei Dinge, die es anders macht als „noch ein Agent-Wrapper":

- **Gedächtnis mit Vektoren — gerechnet auf deiner Maschine.** Fakten werden beim Reden erkannt
  („ich heiße …", „ich esse gern …") und als Embedding abgelegt; die Einbettung rechnet dein
  eigener Endpunkt (`/v1/embeddings`: llama.cpp, LM Studio, Ollama, OpenRouter). Abgerufen wird
  hybrid — Stichwörter zuerst, dann semantisch, damit „Was esse ich gern?" auch „Ananas auf
  Pizza" findet, wenn kein Wort übereinstimmt. Kein Cloud-Dienst, kein Abo, kein Honcho-Konto.
- **Sparsam genug, dass es nicht nach vier Turns endet.** Der Gedächtnisblock kostet rund
  **35 Tokens pro Turn**, nicht 2 000; Werkzeuge und Verlauf wachsen mit dem Fenster
  (8k → 3 Werkzeuge/4 Turns, 65k → 8 Turns, unter 8k gar keine Werkzeuge). Gemessen: nach
  30 Turns ist der Verlauf gekürzt, die Fakten sind noch da.
- **Es sagt Nein, statt zu erfinden.** „Mach mir ein Bild" ohne ComfyUI → ein Satz, der erklärt,
  was fehlt — 0 Tokens verbraucht. Zeitfragen werden vorab ermittelt, nicht aus dem Verlauf
  geraten. Unbekannter Preis → „Preis unbekannt" statt 0,00 €.

Jeder Turn hat eine Quittung: `[TURN] 1 Aufruf(e) | 322 in / 6 out | 0.00 ct`

Ein eingebautes Dashboard (`alphecca serve`, ohne Abhängigkeiten), kein Modelllader (dafür
Ollama), kein Framework.
Klebstoff zwischen deinem Modell und einem Chat: rund 6 000 Zeilen Python, nur Standardbibliothek.

## Warum es das gibt

Ein Agent, der nur mit einem bestimmten Modell funktioniert, ist eine Demo. Der teure Teil ist
nicht das Modell, sondern das Drumherum: Werkzeugwahl, Gedächtnis, Verlauf, Profil — und die
Frage, ob das Backend das trägt. alphecca fragt das Backend, statt es zu raten.

Zwei Abfragen genügen:

| Abfrage | Antwort | Was alphecca daraus macht |
|---|---|---|
| `GET /v1/models` | Modellname, Modalitäten, Server | läuft das Modell, das in der Registry steht? Vision ja/nein |
| `GET /props` (llama.cpp) | `n_ctx`, Quantisierung, `chat_template_caps` | Budget, Denkblock, Werkzeug-Unterstützung |

`chat_template_caps` ist der Schatz: `supports_tools`, `supports_parallel_tool_calls`,
`supports_system_role`, `supports_reasoning_effort`. Damit weiß der Agent vor dem ersten Turn,
was geht — und meldet es, statt still zu scheitern.

## Zwei Größen, die man nicht verwechseln darf

- **Kapazität** = `n_ctx`. Wie viel Text passt hinein?
- **Kosten** = was pro Turn wirklich mitgeht (Systemprompt + Gedächtnis + Verlauf + Schemas).

Ein 65k-Backend *kann* 1600 Zeichen Gedächtnis tragen. Ob es das soll, entscheidet der Tier:
`slim` will kleine Prefills, `full` will Reichweite. Ein 8k-Backend kann es nicht, egal was
der Nutzer will — dort verkleinert sich der Agent selbst:

| Fenster | Werkzeuge | Gedächtnis | Verlaufs-Turns |
|---|---:|---:|---:|
| < 8k | 0 (nur Chat) | 200 Z | 2 |
| 8k–16k | 3 | 400 Z | 4 |
| 16k–32k | 8 | 800 Z | 6 |
| ≥ 32k | 8 (`slim`) / 25 (`full`) | 600 / 1600 Z | 8 |

## Installieren — drei Wege

**1. Windows ohne Python: `alphecca.exe`** (aus dem neuesten Release, ~9 MB)

Doppelklick, Python ist eingebacken. Beim ersten Start zwei Fragen (lokal oder Cloud, Pfad oder
API-Key), danach läuft es. Windows zeigt bei nicht signierten Dateien „Windows hat den Start
verhindert" → *Weitere Informationen* → *Trotzdem ausführen*. Wem das zu unheimlich ist: Weg 3.

```
alphecca.exe                # Chat
alphecca.exe doctor         # Backend, Fenster, Gedächtnis prüfen
alphecca.exe memory list    # was es sich gemerkt hat
```

**2. Mit Python 3.11+ (Linux, macOS, Windows): aus PyPI**

```bash
pip install alphecca
alphecca setup              # zwei Fragen: lokal oder Cloud, Pfad oder API-Key
alphecca                    # chatten
```

Es gibt keine Abhängigkeiten außer der Standardbibliothek — `pip` lädt genau dieses eine Paket.
Ohne Installation im System: `pipx run alphecca alphecca setup`.
Aus dem Repo (neuester Stand, auch zwischen zwei Releases):
`pip install git+https://github.com/d3z4d0r-collab/alphecca`.

PyPI-Seite: <https://pypi.org/project/alphecca/>

**3. Zip (nichts wird installiert, alles im Ordner)**

Zip aus dem Release entpacken, dann `Start.cmd` (Windows) oder `./start.sh` (Linux) — braucht
Python 3.11+. Gut für USB-Stick oder wenn nichts ins System geschrieben werden soll; Daten,
Verlauf und Bilder landen im Unterordner `.daten`.

Dieselbe Konfiguration für alle drei Wege: `alphecca setup` schreibt `backends.json`, `alphecca config
zeigen` zeigt sie mit maskierten Keys, `alphecca doctor` sagt, ob das Backend wirklich antwortet.

## Dashboard statt Konsole

```
alphecca serve            # http://127.0.0.1:8765
alphecca serve --offen    # öffnet den Browser gleich mit
```

Ohne Tippen: im Zip liegt `Dashboard.cmd` (Windows) bzw. `dashboard.sh` (Linux) — Doppelklick,
Browser geht auf, fertig.

### Vektoren: Embedding-Modell auf Knopfdruck

Für semantisches Gedächtnis braucht alphecca ein Embedding-Modell. Es wird **nicht mitgeliefert** —
es kommt auf Wunsch in den Datenordner, und läuft wahlweise auf der CPU oder über Vulkan auf der
Grafikkarte:

```
alphecca einbetten                 # lädt und startet (Standard: Qwen3-Embedding, CPU)
alphecca einbetten --gpu           # über Vulkan auf die GPU
alphecca einbetten --modell bge-small   # klein: 37 MB statt 639 MB
alphecca einbetten --status
alphecca einbetten --stop
```

Im Dashboard steht dieselbe Wahl als Karte **Vektoren** (Modell, Gerät, Laden & starten) mit
Fortschritt in MB.

| Modell | Größe | Dimensionen | Sprachen | CPU | GPU (Vulkan) |
|---|---|---|---|---|---|
| `qwen3-0.6b` (Standard) | 639 MB | 1024 | mehrsprachig, auch deutsch | 223 ms / 4 Texte | **46 ms / 4 Texte** |
| `bge-small` | 37 MB | 384 | englisch | ~27 ms / 4 Texte | nicht gemessen |

Was dabei geladen wird: `llama-server` von llama.cpp (25,7 MB CPU / 39 MB Vulkan, neueste Release
mit passendem Asset — die „latest"-Release ist nur ein Zeiger und hat keine Binaries) und die
GGUF-Datei von HuggingFace. Beides landet in `<Datenordner>/modelle/`, nichts im Programmordner.
Der Server wird **abgekoppelt** gestartet, damit er weiterläuft, wenn `alphecca einbetten` fertig ist.

Gemessen mit `qwen3-0.6b` auf CPU: „Wann kann ich den Mietvertrag kündigen?" → Treffer auf den
Satz „Der Mietvertrag hat eine Kündigungsfrist von drei Monaten." mit **0,729** (Trefferquote
gegen „Ich trinke morgens Kaffee" lag bei 0,13). Mit `bge-small` (englisch) trennt das bei
deutschen Texten kaum — 0,596 gegen 0,525. Deshalb ist mehrsprachig der Standard.

### Erststart: die Frage steht im Chat

Ohne Backend ist die erste Nachricht im Dashboard die Frage — und die Antwort wird **direkt im Chat
getippt**, ohne Datei, ohne Formular, ohne Terminal:

```
Du:  hallo
alt: Bevor ich denken kann, brauche ich ein Backend — ich bringe keins mit.
     Zwei Wege, beide direkt hier in den Chat:
       · lokal — die Adresse deines Servers, z. B. http://192.0.2.10:1234/v1
       · Hoster — dein API-Key, z. B. sk-… (OpenAI), gsk_… (Groq), sk-or-… (OpenRouter)
     Was hast du?

Du:  192.0.2.10:1234
alt: Eingerichtet: gemma4-26b-a4b-abliterated
     http://192.0.2.10:1234/v1
```

Was erkennt wird: `http://…` auch ohne Schema (`192.0.2.10:1234`), und Keys an ihrem Präfix
(`gsk_` → Groq, `sk-or-` → OpenRouter, `sk-` → OpenAI). Danach wird `/models` gelesen und ein
Chat-Modell gewählt (Whisper/TTS/Embedding fliegen raus).

**Wenn das Auslesen nichts bringt**, gibt es drei Wege: Modellname auf Nachfrage, alles in einer
Zeile (`<adresse> <modell>` bzw. `<key> <modell>`), oder das ✎-Formular. Ein Key landet in
`keys.json` (Rechte 600) und nur als Verweis in `backends.json`.

### Einstellungen im Dashboard

Der ✎-Knopf in der Seitenleiste öffnet ein Formular: **Backend-Adresse, Modell, Key, Whisper-Adresse
und -Modell, TTS-Adresse oder Google Translate, Stimme**. Speichern schreibt `backends.json` —
atomar über eine Nachbardatei, damit ein Absturz keine halbe Konfiguration hinterlässt — und der
Pfad steht unter dem Knopf, damit jeder weiß, wo die Datei liegt. Der Status aktualisiert sich
sofort, ohne Neustart.

Keys werden **nie im Klartext zurückgegeben**: steht einer drin, zeigt das Feld „gesetzt — leer
lassen zum Behalten". Wer `env:GROQ_API_KEY` einträgt, hält den Schlüssel aus der Datei raus.
Verweise (`env:…`, `config:…`) werden angezeigt, echte Werte nur als `***`.

Chat mit Quittung pro Turn, Gedächtnis mit Löschknopf, Backend-Status mit Fenster und Budget —
alles im Browser, ohne Node, ohne Flask, ohne Build. Der Server ist `http.server` aus der
Standardbibliothek, das HTML steckt im Modul (deshalb funktioniert es auch in der Exe ohne
Beidateien).

### Dateien

Textdateien per `+` in die Seitenleiste legen und mit `@datei:name` in den Chat ziehen:

```
Was steht in @datei:vertrag.md zur Kündigungsfrist?
```

Der Inhalt geht als Block in den Prompt — begrenzt auf 6.000 Zeichen pro Datei und 12.000 pro
Turn, mit Hinweis im Text, wenn gekürzt wurde. Obergrenze 2 MB, nur Text (kein PDF: dafür gäbe
es ohne Abhängigkeiten keine saubere Lösung — Bilder laufen über `@bild:`, siehe unten).
Dateien liegen in `dateien/` im Datenordner, nicht im Modellkontext — der Agent sieht sie nur
in dem Turn, in dem du sie nennst.

### Bilder als Eingabe (Vision)

Ein Bild anhängen — im Dashboard über den 🖼-Knopf (Dateiwahl, Vorschau-Chip über der Eingabe,
Miniatur in der eigenen Blase), in der CLI mit `@bild:` vor dem Pfad:

```
alphecca chat cli "@bild:urlaub.jpg Was ist auf dem Bild zu sehen?"
```

Das Bild geht als OpenAI-kompatibler Content-Array ans Backend (`image_url` mit `data:`-URL,
JPEG/PNG/WebP/GIF bis 6 MB; das Format wird an den ersten Bytes erkannt, nicht an der Endung).
Im Verlauf bleibt nur der Dateiname (`[Bild angehängt: urlaub.jpg]`) — kein Base64, das jeden
Folgeturn aufblähen würde; das Bild gilt für diesen Turn.

Meldet das Backend keine Bildmodalität (`/v1/models` → `capabilities`, `/props` → `modalities`),
wird **nicht** gepostet: alphecca sagt in einem Satz, dass das Modell kein Bild annimmt, und
spart die Tokens.

### Whisper und TTS — Platzhalter, keine Modelle

alphecca bringt kein Sprachmodell mit, also auch keine Stimme. Das Dashboard zeigt beide Knöpfe und
sagt dir, **was** fehlt und **wohin** es gehört:

```json
{
  "sprache": {
    "whisper_url": "http://127.0.0.1:8084/v1",
    "whisper_modell": "whisper-1",
    "tts_url": "http://127.0.0.1:8086/v1/audio/speech",
    "tts_modell": "qwen3-tts",
    "tts_stimme": "alloy"
  }
}
```

**Geheimtipp für Whisper: Groq, im kostenlosen Kontingent.** OpenAI-kompatibel, kein eigener
Server nötig, und das Modell ist gut:

```json
"sprache": {
  "whisper_url": "https://api.groq.com/openai/v1",
  "whisper_modell": "whisper-large-v3-turbo",
  "whisper_key": "env:GROQ_API_KEY"
}
```

Key in die Umgebung (`set GROQ_API_KEY=…` / `export GROQ_API_KEY=…`), nicht in die Datei. Live
getestet: derselbe Aufruf, den das Dashboard macht, kommt als Transkript zurück. Ehrlich dazu:
**das Audio geht dabei in die Cloud**, und Groqs Ratenlimits ändern sich — die aktuellen Zahlen
stehen in der Groq-Konsole, nicht hier.

**Nutzer-Tipp für TTS, kostenlos: Google Translate.** Kein Key, keine Anmeldung, und die Antwort
kommt in Sekundenbruchteilen (gemessen: 19 KB MP3 in 0,30 s):

```json
"sprache": { "tts_art": "google", "tts_sprache": "de" }
```

Das ist nicht das OpenAI-Schema, sondern der `translate_tts`-Endpunkt von Google Translate: MP3 in
Stücken zu ~170 Zeichen, längere Texte werden an Wortgrenzen geteilt und aneinandergehängt. Er ist
inoffiziell und kann jederzeit dichtmachen — deshalb ist er nur eine von zwei Arten.

**Oder dein eigener Sprachserver.** `tts_art` weglassen und `tts_url` auf einen
OpenAI-kompatiblen Endpunkt setzen: `{"model", "input", "voice"}` rein, Audiodaten raus — lokal
(Qwen3-TTS, XTTS, Piper) oder gehostet. Groq hat mit Orpheus (`/audio/speech`) ebenfalls eine
Stimme: Englisch/Arabisch, max. 200 Zeichen, WAV, Modell muss in der Konsole freigeschaltet
werden. `"tts_max_zeichen"` kappt lange Texte, statt einen 400er zu kassieren.

Beides gilt auch lokal: faster-whisper-server, LocalAI oder llama.cpp mit Whisper-GGUF für
Whisper, Qwen3-TTS / XTTS / Piper für TTS — was ins Haus passt.

Der Block steht in `backends.json` neben `"backends"`, oder per Umgebungsvariable
`ALPHECCA_WHISPER_URL` / `ALPHECCA_WHISPER_KEY` / `ALPHECCA_TTS_URL` / `ALPHECCA_TTS_KEY`. Beide Endpunkte
müssen OpenAI-kompatibel sein: Whisper nimmt `multipart` an `<url>/audio/transcriptions`, TTS
bekommt `{"model", "input", "voice"}` und antwortet mit Audiodaten. Fehlerantworten zeigt das
Dashboard im Klartext (`HTTP 400: The model … requires terms acceptance …`), nicht als „HTTPError". Ist nichts eingetragen,
bleiben Mikrofon und Vorlesen sichtbar, aber grau — mit dem Rezept daneben, statt einer leeren
Seite.

Zwei Entscheidungen, die du kennen solltest:

- **Er lauscht nur auf `127.0.0.1`** und verlangt ein Zufallstoken, das im ausgelieferten HTML steht.
  Ein Agent mit Werkzeugen gehört nicht ungefragt ins Netz. `--host 0.0.0.0` geht, warnt aber und
  verlangt `ALPHECCA_WEB_TOKEN`.
- **Kein Verlaufs-Browser für alles**: das Dashboard zeigt die aktuelle Unterhaltung
  (`web-xxxxxx`), das Gedächtnis und den Status. Alte Chats liegen weiter in der Datenbank
  (`alphecca chats list`) — Absicht, sonst wächst die Oberfläche mit ihren Listen.

## Loslegen

```bash
python -m alphecca.doctor            # prüft jedes Backend aus backends.json
python -m alphecca.doctor ollama     # nur eines
python -m alphecca.doctor --json     # maschinenlesbar (für die Erststart-UI)
python -m unittest discover -s alphecca/tests -t .   # Tests, ohne Netz
```

`backends.json` ist die einzige Konfiguration:

```json
{"default": "llamacpp",
 "backends": {"llamacpp": {"base_url": "http://localhost:1234/v1",
                           "model": "gemma4-26b-a4b-abliterated",
                           "api_key": "not-needed", "tier": "slim"}}}
```

Keys stehen nie in der Datei: `"api_key": "env:OPENROUTER_API_KEY"` oder `"config:feld"`.

**Keine Abhängigkeiten.** Nur Standardbibliothek — läuft auf jedem Python 3.11+ ohne `pip`.

## Was hier absichtlich nicht drin ist

- **kein Modell, kein Download** — dein Backend, deine Wahl
- **keine GPU-Erkennung** — die ist Sache des Backends
- **keine Bildgenerierung im Standard** — wenn, dann lokal (ComfyUI) oder eigenes Konto
- **kein Auto-Update, keine Telemetrie**

## Erststart: zwei Fragen

```
python -m alphecca.setup
```

```
alphecca einrichten — zwei Fragen, dann läuft es.

Läuft dein Modell auf DIESEM Rechner oder über eine Cloud-API?
  1) lokal   (llama.cpp, LM Studio, Ollama, vLLM auf diesem Rechner oder im LAN)
  2) cloud   (OpenRouter, OpenAI oder eine eigene API mit Key)
```

- **lokal** → Adresse (Vorgabe `http://localhost:1234/v1`), alphecca fragt `/v1/models` und
  bietet die gefundenen Modelle an, prüft sofort (`65536 Tokens · Vision`).
- **cloud** → Anbieter wählen oder eigene URL, Modell, dann der Key — **Eingabe ohne Echo**.

Der Key landet in `keys.json` (Rechte 600) im Datenordner, **nie** in `backends.json`; dort steht
nur der Verweis `config:<name>-key`. Alternativ `--key-env MEIN_KEY`, dann kommt er aus der
Umgebung und es wird nichts geschrieben.

## Was nicht ins Paket geht

```
python -m alphecca.paket      # baut alphecca-<version>.zip
```

Whitelist statt Blacklist: ins Zip kommen nur `README.md`, `backends.example.json`, die vier
Starter und `alphecca/`. **Nicht** hinein: `backends.json` (deine Adressen), `keys.json`,
`alphecca.sqlite` (dein Verlauf), `__pycache__`.

Zusätzlich prüft der Bau **jede** Datei gegen Muster — private IP-Bereiche, absolute
Benutzerpfade, Key-Formen — und **bricht ab**, wenn etwas gefunden wird:

```
[ABBRUCH] Das Paket würde Privates enthalten:
  - README.md: absoluter Windows-Pfad gefunden → <dein Benutzerpfad>
```

Ein Paket, das nur so aussieht, als wäre es sauber, ist keins.

**Zweite Prüfung mit trufflehog** (wenn installiert): die Paketdateien werden in ein temporäres
Verzeichnis kopiert — damit trufflehog nicht die privaten Dateien des Entwicklers sieht — und
gescannt. Befund ⇒ Abbruch:

```
[TRUFFLEHOG] 51 Dateien gescannt, kein Geheimnis gefunden
[OK] alphecca-1.1.3.zip — 51 Dateien, 159 KB
```

Grenze ehrlich benannt: trufflehog erkennt **Credential-Formate** (AWS-Schlüssel, Tokens,
Passwort-in-URL), aber keine beliebigen `user`/`password`-Paare in fremdem Code. Dafür sind die
Muster im Modul zuständig; zusammen decken sie beides ab.

## Der Agent selbst

```bash
python -m alphecca "Sag nur: ok"                 # ein Turn, Standard-Backend
python -m alphecca --backend ollama "Wie spät?"  # anderes Backend
python -m alphecca --chat test1 "..."            # eigener Verlauf
ALPHECCA_TG_TOKEN=… python -m alphecca.telegram    # Telegram-Bridge
```

Gemessen gegen ein llama.cpp mit 65k und Gemma-4-26B (lokal, 0 €):

| Turn | Aufrufe | Tokens in/out | Werkzeug |
|---|---:|---|---|
| „Sag nur: ok" | 1 | 285 / 2 | — |
| „Was ist 1234*0.19+7?" | 2 | 706 / 32 | `rechnen` → 241,46 |
| „Wie spät ist es?" | 1 | 335 / 28 | vorab ermittelt, nicht geraten |

Das dritte ist der interessante Fall: Zeitfragen werden **vor** dem Modellaufruf ermittelt und
als verbindlicher Fakt in den Prompt gelegt. Belegt ist, warum: mit einer Vorantwort im Verlauf
(„Es ist 10:03 Uhr") antwortete das Modell beim nächsten Mal aus dem Gedächtnis statt das
Werkzeug zu rufen — eine Stunde falsch, ohne Fehlermeldung. Der Rig läuft auf UTC, ein deutscher
Nutzer sitzt in CET. Mit `ALPHECCA_TZ=Europe/Berlin` kommt 11:04 statt 10:04.

Werkzeuge sind absichtlich harmlos: `uhrzeit`, `rechnen` (ast, kein `eval`), `notiz_speichern`.
Kein Datei-, Shell- oder SQL-Zugriff — in einem Produkt, das Fremde installieren, ist das eine
Haftung, kein Feature.

## Windows 11 und Linux

Derselbe Code, kein Sonderweg, keine Abhängigkeiten. Start:

| | Befehl |
|---|---|
| Windows | `Start.cmd` (Doppelklick) · `Start.cmd "Sag nur: ok"` für einen Turn · `run_tests.cmd` |
| Linux | `./start.sh` · `./start.sh "Sag nur: ok"` · `./run_tests.sh` |

Beide Starter setzen `PYTHONUTF8=1` und `chcp 65001`. Das ist kein Kosmetik-Detail:

**Gemessen auf Windows 11 mit deutscher Konsole (cp1252)** — vorher/nachher:

```
vorher:   === rig-lan � http://...        Modalit?ten   Ged?chtnis   Gr??e
nachher:  === rig-lan — http://...        Modalitäten   Gedächtnis   Grüße
```

Ohne UTF-8 kommt jede Antwort mit Umlauten als Ersatzzeichen an. Kein Absturz, nur Murks —
die Sorte Fehler, die als "läuft nicht" gemeldet wird. `alphecca/konsole.py` stellt jeden
Einstiegspunkt vor dem ersten `print` auf UTF-8.

**Daten liegen im Benutzerordner**, nicht neben dem Programm: `%LOCALAPPDATA%\alphecca` bzw.
`~/.local/share/alphecca` (überschreibbar mit `ALPHECCA_HOME`). Ein entpacktes Programm darf
nicht davon ausgehen, dass sein eigener Ordner beschreibbar ist — nach `C:\Program Files`
ist er es nicht.

`python -m alphecca.doctor` zeigt die Plattform zuerst:

```
[PLATTFORM] Windows 11 | Python 3.13.15 | Konsole utf-8 | tzdata 2025.3
[DATEN]     %LOCALAPPDATA%\alphecca (beschreibbar)
```

Belegt auf beiden Systemen: alle Tests grün (Linux 3.14, Windows 3.13; 227 Tests, zuletzt am
29.12.2026) und derselbe Turn gegen dasselbe Backend liefert auf beiden 285 Tokens für "Sag nur:
ok" — Windows spricht über die LAN-Adresse des Rig-Backends (`http://<rig-ip>:1234/v1`), Linux über
`localhost`.

## Bilder

**Bilder laufen über ComfyUI vor Ort** — GPU des Nutzers, kein Key, keine Credits, kein Abo.
Kein Modellaufruf: der Prompt wird direkt an ComfyUI geschickt, also 0 Tokens und 0 ct.

```
du: Mach mir ein Bild von einer Katze auf einem Sofa
[TURN] 0 Aufruf(e) | 0 in / 0 out | 0.00 ct
Bild fertig in 42.3 s — /home/du/.local/share/alphecca/bilder/20261213-105502-918273.png
(lokal erzeugt, 0 ct)
```

Eingerichtet wird es in `backends.json` (optionaler Block, alles hat Vorgaben):

```json
"bild": {
  "comfy_url": "http://127.0.0.1:8188",
  "checkpoint": "juggernautXL_v9.safetensors",
  "breite": 768, "hoehe": 768, "schritte": 20, "timeout": 240
}
```

Ohne `checkpoint` nimmt alphecca den ersten, den ComfyUI anbietet. Der Weg ist der offizielle
HTTP-Weg (`/prompt` → `/history` → `/view`), der Workflow ist der Standard-Text2Bild-Graph.
Kein Fremd-Workflow, keine eigenen Nodes: was im ComfyUI installiert ist, bleibt Sache des Nutzers.

**Ist keine ComfyUI da, sagt alphecca ehrlich, was fehlt** — vor dem Modellaufruf, ohne Token und
ohne erfundene Links. Geprüft werden ComfyUI (`ALPHECCA_COMFY_URL`, angetestet über
`/system_stats`) und ein TAMS-Token (`TENSORART_TOKEN`/`TAMS_API_KEY`, nur als Hinweis — TAMS
wird nicht aufgerufen). Ist beides nicht da:

```
Bilder kann ich nicht selbst erzeugen — mir fehlt eine Bild-Quelle.

Zwei Wege:
• ComfyUI auf deinem Rechner: dann reicht die Adresse (Standard http://127.0.0.1:8188).
• Ohne lokale Instanz: eine TAMS-API. Token erstellen unter https://tams.tensor.art/ … und als TENSORART_TOKEN setzen.

Ich sage dir lieber, was fehlt, als ein Bild zu erfinden.
```

Kosten: `[TURN] 0 Aufruf(e) | 0 in / 0 out | 0.00 ct`. Erkannt wird die Absicht, nicht das
Stichwort — „Vorbild", „Bildschirm", „Sag mal" und „Wie male ich mir die Zukunft aus?" lösen
nichts aus.

alphecca erzeugt keine Bilder — Text, Werkzeuge, Verlauf. Wer Bilderzeugung braucht, landet bei
**TAMS** (Tensor.Art Model Service): API-Keys und Modellliste unter
<https://tams.tensor.art/> (Doku: <https://tams-docs.tensor.art/>). Bewusst nicht die Hauptseite
`tensorart.art` — dort gibt es keine API.

Der Link steht an **einer** Stelle im Code: `alphecca/links.py`. Dort ist auch der Platzhalter
`AFFILIATE`. TAMS hat derzeit kein Partnerprogramm; sobald es eines gibt (oder eine andere
Empfehlung dazukommt), wird nur diese Zeile gefüllt — Assistent und README zeigen dann
automatisch den neuen Link.

## Befehle (CLI)

Alles, was man auf der laufenden Maschine ändern will, geht über einen Befehl — kein JSON von Hand,
kein Neustart:

```
alphecca                        Chat (beim ersten Start fragt der Assistent)
alphecca "Wie spät ist es?"     ein Turn, direkt
alphecca chat bob "Hallo"       in einem bestimmten Chat
alphecca setup                  Backend einrichten (lokal oder Cloud, Pfad oder Key)
alphecca doctor                 Diagnose: Plattform, Gedächtnis, Backends, Fenster
alphecca backend list           Backends zeigen
alphecca backend test cloud     Erreichbarkeit und Kontextfenster prüfen
alphecca backend default local  Standard-Backend setzen
alphecca backend remove cloud   Backend entfernen (das letzte bleibt)
alphecca memory list            was es sich gemerkt hat — mit Vektor-Kennzeichnung
alphecca memory search "wo wohne ich"   was es zu einer Frage findet, mit Ähnlichkeitswerten
alphecca memory add --global "ich trinke keinen Kaffee"
alphecca memory forget 12       einen Fakt löschen (samt Vektor)
alphecca memory verdichten      Fakten einer Art zu einer Zeile (auf Befehl, ab 50 Fakten)
alphecca chats list             Chats mit Zeilenzahl und Datum
alphecca chats delete --all     Verlauf aufräumen (Gedächtnis bleibt)
alphecca config zeigen          Konfiguration ohne Schlüssel
alphecca version                Version, Python, Datenordner
alphecca update                 git pull --ff-only + Tests (nur in einer Git-Kopie)
```

`alphecca memory search` ist der Befehl, der beim Einrichten am meisten hilft: er zeigt, welche
Fakten gefunden werden, mit welchem Ähnlichkeitswert und über welchen Weg (Stichwort oder Vektor).

## Voraussetzungen

- **Python 3.11+** (getestet: 3.14 auf Linux, 3.13 auf Windows), sonst nichts. Kein `pip`, keine
  virtuellen Umgebungen, keine GPU-Erkennung — alphecca bringt kein Modell mit.
- Ein **OpenAI-kompatibles Backend** für Text: llama.cpp, LM Studio, Ollama, vLLM oder eine
  Cloud-API mit Key.
- Optional **ComfyUI** für Bilder. Ohne ComfyUI erklärt alphecca den Bildwunsch freundlich,
  statt etwas zu erfinden.

Drei Wege, es zu starten:

```bash
# 1) Zip entpacken, dann
./start.sh                 # Linux          bzw.   Start.cmd   (Windows, Doppelklick)
# 2) aus dem Repository
pipx install .             # gibt den Befehl "alphecca"
# 3) ohne Installation, direkt aus dem Ordner
python -m alphecca "Sag nur: ok"
```

## Gedächtnis einrichten

Vektoren brauchen einen Embedding-Endpunkt. Ohne ihn läuft alphecca weiter, erinnert sich dann aber
nur über Stichwörter — der Doctor sagt es dir:

```
[GEDÄCHTNIS] Vektoren: 12/12 Fakten eingebettet (1024 Dimensionen, qwen3-embed-0.6b)
[GEDÄCHTNIS] Vektoren: keine — Gedächtnis arbeitet mit Stichwörtern (kein Endpunkt eingetragen)
```

```json
"einbetten": {
  "base_url": "http://127.0.0.1:8085/v1",
  "model": "qwen3-embed-0.6b",
  "schwelle": 0.36
}
```

Die Schwelle ist **gemessen**, nicht geraten: mit der Qwen3-Query-Instruktion liegen Treffer ab
0,38 und Rauschen bis 0,34 — deshalb 0,36. Andere Modelle kennen die Instruktion nicht; dort gilt
der konservative Standard 0,55, und `schwelle` ist der Regler.

Gemessenes Verhalten (qwen3-embed-0.6b + Gemma-4-26B, lokal):

| Frage | gefunden | Weg |
|---|---|---|
| „Was esse ich gern?" | Ananas auf Pizza | Stichwort + Vektor |
| „In welcher Stadt lebe ich?" | Bremen | Vektor (kein gemeinsames Wort) |
| „Womit beschäftige ich mich gern?" | Kochen am Wochenende | Vektor |
| „Erklär mir Bitcoins" | nichts | — |

### Viele Fakten zu einer Zeile — auf Befehl

Bei Dutzenden Fakten derselben Art stapelt der Block irgendwann Vorliebe an Vorliebe. `alphecca
memory verdichten` fasst sie zusammen: **eine Zeile je Art, ein Modellaufruf je Gruppe** — und
nur, wenn man es sagt:

```
alphecca memory verdichten --trocken          # zeigen, was zusammengefasst würde (kein Aufruf)
alphecca memory verdichten                    # ab 50 aktiven Fakten
alphecca memory verdichten --schwelle 20      # Grenze selbst setzen
```

Unterhalb der Schwelle wird nicht einmal ein Aufruf versucht; ohne eingerichtetes Backend endet der
Befehl mit Code 2 und sagt, was fehlt — das Gedächtnis bleibt dann, wie es ist. Ein Fakt, der nichts
dazugewinnt (leere, zu lange oder wortgleiche Antwort), wird verworfen statt geschrieben. Alte
Einzelzeilen werden nicht gelöscht, sondern auf `ersetzt` gesetzt (wie beim Widerspruch).

Grenze, ehrlich: der Weg ist **gegen einen nachgebauten Server** belegt, nicht gegen ein echtes
Modell. Ob ein 12B-Modell gute Zeilen liefert, ist damit nicht gemessen — nur, dass die Kette
läuft und nichts verliert, was nicht ersetzt wurde.

## Erweitern

Alles, was alphecca kann, ist ein kleines Modul — Erweitern heißt: eine Datei anfassen, Tests laufen
lassen, fertig. Keine Plugins, keine Registrierung, keine Reihenfolge zum Einhalten.

**Ein Werkzeug hinzufügen** (drei Stellen in `alphecca/tools.py`):

1. Funktion `def wetter(ort: str) -> str:` — sie gibt Text zurück, den das Modell liest.
2. Ein Eintrag in `SCHEMAS` (Name, Beschreibung, JSON-Parameter) — was das Modell sieht.
3. Ein Zweig in `ausfuehren(name, argumente)` — was tatsächlich läuft (Rückgabe: Text,
   den das Modell liest; Fehler als Text, nicht als Traceback).

Danach `python -m unittest discover -s alphecca/tests -t .`. Das Budget nimmt neue Werkzeuge
automatisch auf; bei kleinen Fenstern werden sie weggelassen, statt den Turn zu sprengen.

**Ein Backend hinzufügen** braucht keinen Code: `alphecca backend add --cloud --name groq
--url https://api.groq.com/openai/v1 --model … --key-env GROQ_API_KEY`.

**Gedächtnis erweitern**: neue Faktenmuster in `alphecca/gedaechtnis.py` (`FAKT_MUSTER`), neue
Embedding-Modelle in `backends.json` unter `einbetten`. Die Schwelle gehört gemessen, nicht
geraten — der Weg steht im Kopf von `alphecca/vektoren.py`.

**Bilder**: `alphecca/comfy.py` spricht den Standard-Graph; andere Workflows brauchen eine eigene
`_workflow()`-Funktion, der Rest bleibt.

Was absichtlich fehlt: ein Plugin-System mit Ladereihenfolge, Hooks und Abhängigkeiten. Das ist
die Stelle, an der kleine Agenten groß und langsam werden.

## Was es (noch) nicht kann — ehrlich

Diese Liste steht offen da — nichts davon wird versteckt:

| Grenze | Stand |
|---|---|
| **Telegram-Bridge** | nie live gegen die Telegram-API gelaufen (braucht einen eigenen BotFather-Token — ein Token = ein Poller) |
| **ComfyUI** | gegen einen nachgebauten Server belegt, **kein echter Render** mit echtem Checkpoint |
| **Verdichten per Modell** | Kette gegen einen nachgebauten Server belegt, **nie mit einem echten Modell** gelaufen — ob die zusammengefassten Zeilen gut sind, ist damit nicht gemessen |
| **Windows-Paket** | Python muss installiert sein; Embeddable-Python-Zip ist noch nicht gebaut |
| **Ein Backend pro Chat** | kein Multi-Agenten-Betrieb, keine parallelen Werkzeugketten |
| **Keine Datei-/Shell-/SQL-Werkzeuge** | Absicht: ein Agent mit Shell-Rechten, den Fremde installieren, ist eine Haftung |
| **Fakten nur auf Deutsch** | die Muster sind deutsche Aussagen; englische Sätze werden nicht erkannt |
| **Keine Zusammenfassung alter Turns** | der Verlauf wird gekürzt, nicht verdichtet |

## Datenschutz

- **Keine Telemetrie, kein Server dazwischen.** Netzverkehr geht ausschließlich an die Endpunkte,
  die du selbst einträgst (dein Backend, optional ComfyUI, optional Telegram).
- Verlauf, Gedächtnis, Schlüssel und Bilder liegen im **Benutzerordner**
  (`%LOCALAPPDATA%\alphecca` bzw. `~/.local/share/alphecca`, umschaltbar mit `ALPHECCA_HOME`).
  Löschen heißt: diesen Ordner löschen.
- `backends.json`, `keys.json`, `*.sqlite` und `bilder/` stehen in `.gitignore` und kommen nicht
  ins Paket — geprüft von `python -m alphecca.paket`.

## Stand

`1.1.3` (29.12.2026) — `alphecca memory verdichten` fasst Fakten derselben Art zu einer Zeile
zusammen: nur auf Befehl, ab 50 aktiven Fakten, ein Modellaufruf je Gruppe, ersetzte Einzelzeilen
bleiben im Audit (`status='ersetzt'`); ohne Backend verweigert der Befehl den Aufruf. Davor 1.1.2
(26.12.2026, `doctor` zeigt System, Datenordner und Gedächtnis auch dann, wenn noch keine
`backends.json` da ist oder sie kaputt ist; `--json` bleibt JSON mit `fehler`-Feld), 1.1.1
(Vorlieben lösen Widersprüche auf: „ich trinke keinen Kaffee mehr"
ersetzt „ich trinke gern Kaffee"), 1.1.0 (Name, Alter, Wohnort, Beruf ersetzen einander), 1.0.2
(Beispieldaten neutralisiert), 1.0.1 (neue Beschreibung) und 1.0.0 (18.12.2026, Umbenennung von
`altair`; davor 0.13.0 unter dem alten Namen). Enthalten:
Backend-Erkennung mit Budget und Dialekt, Doctor (mit Plattformbericht), Chat-Schleife mit
Verlauf, Gedächtnis samt Vektoren auf eigenem Embedding-Endpunkt, Werkzeugrunde, Erststart-Assistent
(bring your own Backend), Dashboard (`alphecca serve`), Bildupload/Vision, ComfyUI-Anbindung,
Telegram-Bridge, Paketprüfung (Muster + trufflehog) und **227 Tests ohne Netz** — grün auf
Windows 3.13 (CI-Lauf) und Linux 3.14.

Offen ist, was in der Tabelle oben steht: ein Live-Lauf der Telegram-Bridge mit eigenem Bot-Token,
ein echter ComfyUI-Render, ein Lauf des Verdichtens gegen ein echtes Modell und ein
Embeddable-Python-Zip für Windows. **Ein Token = ein Poller** —
ein Test der Bridge läuft in einem eigenen Chat, nie im privaten Bot.
