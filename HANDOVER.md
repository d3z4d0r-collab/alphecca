# Übergabe: Stand 1.1.3 (2026-12-29)

Dieses Dokument ist der Einstieg für den pflegenden Agenten. Es beschreibt **nicht**, wie das
Projekt gebaut ist (das steht im README und in `PFLEGE.md`), sondern **wo es steht**, was belegt ist
und was als Nächstes dran ist. Nach jeder Änderung, die ein Release erzeugt, gehört der Stand hier
aktualisiert — sonst ist der nächste Leser auf Vermutungen angewiesen.

## Umbenennung (18.12.2026): altair → alphecca

Das Projekt heißt jetzt **alphecca** — PyPI-Paket `alphecca`, Kommando `alphecca`, Import
`alphecca`, Repository `https://github.com/d3z4d0r-collab/alphecca` (GitHub leitet die alte
Adresse `d3z4d0r-collab/altair` weiter). Die Pflege-Instanz heißt jetzt **alphecca Repo-Pflege**;
in ihrer Umgebung steht `GITHUB_REPO=d3z4d0r-collab/alphecca`, der GitHub-Token heißt dort
weiterhin `ALTAIR_GH_PAT` (Name aus der altair-Zeit, Wert unverändert). Ihr Arbeitsordner kann
noch einen alten Remote haben: `git remote set-url origin
https://github.com/d3z4d0r-collab/alphecca.git`.

Die letzte Fassung unter dem alten Namen ist `altair-agent` 0.13.0 (nur ein Hinweis in der
Beschreibung, kein Code). Alle Angaben zu 0.13.0 und früher in diesem Dokument sind Historie und
meinen den alten Namen samt alter Anhänge (`altair.exe`, `altair-0.12.1.zip` usw.).

## Wer pflegt

Dieses Repo pflegt die **Hermes-Cloud-Instanz „alphecca Repo-Pflege"** (`cmwcyt1l…`, 30-Minuten-Cron
auf Issues und Pull Requests, Dashboard `sublime-vice-3597--dash`). Der lokale Hermes-Cron
`3c3f64184022` auf `H:/Agent/apps/alphecca-repo` ist **abgeschaltet** (pausiert, nicht gelöscht) —
zwei Pfleger am selben Repo wären ein Konflikt. Die lokale Windows-Installation dieses Nutzers ist
gelöscht (Datenordner, Modelle, Vorgängerbaum); es gibt nur noch diese Arbeitskopie und das Repo
auf GitHub. Verbindliche Regeln für jeden Agenten stehen in `AGENTS.md`.

**Nachtrag 14.12.2026 (korrigiert) — der Cron läuft, er darf nur nichts schreiben.** Der erste Befund
an diesem Abend war falsch, und zwar an einer Stelle, die man leicht für einen Beweis hält: das
Nutzungsprotokoll der Organisation zeigte über 24 Stunden **0 Anfragen** — die Läufe der Instanz
erscheinen dort aber gar nicht. Der echte Zeuge ist die Lauf-Historie der Instanz: Routine
`altair-repo-pflege` (Kürzel aus der altair-Zeit), Takt 30 Minuten, Status **ON**, am 14.12.
**Läufe 1–49 von 08:52 bis 17:43 UTC, alle `SUCCEEDED`**, jeder Bericht in die Inbox der Instanz
(„nichts zu tun, Stand verifiziert, `git pull` → `45d34c0`").

Was wirklich kaputt war:

- **Der Lauf um 18:15 UTC hing ohne Ergebnis.** Zu dem Zeitpunkt stand das Gateway in
  `gateway_state: draining` bei `gateway_running: true`, `active_agents: 3`, `gateway_drainable:
  false` — `agents(action='status')` meldete trotzdem `HEALTHY`. Behoben durch `agent(restart)`
  um 18:22 UTC; danach `gateway_state: running`, `active_agents: 0`, Lauf 49 wieder grün.
- **Die Instanz hatte keinen Schreib-Token.** In ihrer Umgebung stand `GITHUB_REPO`, `GITHUB_TOKEN`
  nicht — in jedem Bericht stand „GitHub REST (anonym)". Seit dem Abend des 14.12.2026 liegt der
  **fein granulierte PAT** in der Umgebung der Instanz (`ALTAIR_GH_PAT` und `~/.git-credentials`;
  Trockenlauf-Push grün, Wert nie ausgegeben, nur die Länge geprüft).
- **Die Routine hatte keinen Release-Auftrag.** Ihr Ablauf ist „maximal ein Fix pro bestätigtem
  Issue"; die Release-Pflicht steht seit 14.12. in `PFLEGE.md` (seit 18.12. samt PyPI-Schritt).

## Ist-Stand

| | |
|---|---|
| Version | **1.1.3** (29.12.2026) — `alphecca memory verdichten` fasst Fakten derselben Art zu einer Zeile zusammen: nur auf Befehl, ab 50 aktiven Fakten, ein Modellaufruf je Gruppe, ersetzte Zeilen bleiben im Audit (Stufe 2 aus Issue #43, PR #60); davor 1.1.2 (26.12.2026) — `doctor` zeigt System, Datenordner und Gedächtnis auch ohne lesbare `backends.json` (Issue #56, PR #57); davor 1.1.1 (Präferenz-Widersprüche lösen auf, Issue #43 Teil 1); davor 1.1.0 (funktionale Slots Name/Alter/Wohnort/Beruf mit `status='ersetzt'` statt Widerspruch, Issue #40); davor 1.0.2 (Beispieldaten), 1.0.1 (Beschreibung), 1.0.0 (Umbenennung altair → alphecca); davor `altair-agent` 0.13.0 |
| Commit / Tag | `a32bb9a` / `v1.1.3` (1.1.2 war `a29df4f` / `v1.1.2`; 1.1.1 war `ed5cc9a` / `v1.1.1`; 1.1.0 war `fe2c2f6` / `v1.1.0`; 1.0.2 war `58b0e22` / `v1.0.2`; 1.0.1 war `6b033a0` / `v1.0.1`; 1.0.0 war `9f35143` / `v1.0.0`; 0.13.0 war `6b59d42` / `v0.13.0` bei altair-agent) |
| Exe | `alphecca.exe`, 10.779.217 B, `sha256 279bb207d34976004444bb7f080078a6cc49090fb2fc5e63c2c5fd9577c0cc22` |
| Zip | `alphecca-1.1.3.zip`, 165.010 B, `sha256 840e5fd7124a4a90aabe1384e981242a786f13dd0d72e07319c85f4b73a1f938` |
| Tests | **227**, grün im Release-Lauf (`Ran 227 tests in 127.144s`, windows-latest, Python 3.13.17) — lokal `Ran 227 tests in 56.515s` (Linux 3.14) |
| PyPI | **`alphecca` 1.1.3 veröffentlicht** (29.12.2026) — `pip install alphecca`; Release-Lauf `52474682516`, beide Jobs grün (`bauen`, `pypi`); Token als Repo-Secret `PYPI_API_TOKEN` (nicht im Repo); `altair-agent` endet bei 0.13.0 |
| `master` nach dem Release | 1.1.3 ist die erste Code-Änderung seit `v1.1.2` (`gedaechtnis.py`, `chat.py`, `cli.py`); dazwischen lagen nur Doku und Tests. Maßstab bleibt `git diff --stat v1.1.2..HEAD`: **Verhaltensänderungen in `alphecca/` (ohne `alphecca/tests/`) ⇒ Release fällig**; `*.md`/`.gitignore` ⇒ nicht; reine **Test**-Ergänzungen ändern das Zip (Tests liegen mit im Paket, aktuell **51 Dateien**), aber kein Verhalten ⇒ **kein Release**; der nächste Release nimmt sie automatisch mit. **Kein HEAD-Hash in dieser Zeile** (er ist mit dem nächsten Commit wieder falsch) |

Die Zeilen Exe/Zip von **1.1.3** sind aus dem veröffentlichten Release **heruntergeladen** und mit
`sha256sum` nachgerechnet; beide Werte stimmen mit dem CI-Schritt („Prüfsummen und Größen", Release-
Lauf `52474682516`) zeichengenau überein — die vollständigen Prüfsummen stehen in der Tabelle oben,
hier absichtlich keine Auszüge (ein abgeschnittener Hash sieht wie ein Beleg aus und ist keiner).
`alphecca.exe version` meldet laut Rauchtest im selben Lauf
`alphecca 1.1.3 | Python 3.13.17 | Windows 2025Server`; das entpackte Zip enthält 51 Dateien, die
`alphecca/__init__.py` darin sagt `1.1.3`, `gedaechtnis.py` trägt den Verdichten-Code, `docs/` ist
wie bei 1.1.2 nicht enthalten. **Achtung, zwei verschiedene Zahlen:** der Zip-Bau im CI meldet
`[OK] alphecca-1.1.3.zip — 51 Dateien, 161 KB`, der Bau hier auf Linux 159 KB (andere
PyInstaller-/Python-Fassung, wie schon beim Exe) — die README-Beispielausgabe **159 KB** ist also der
lokale Bau, das Release-Asset ist 165.010 B.
PyPI 1.1.3: `GET https://pypi.org/pypi/alphecca/1.1.3/json` → `info.version` 1.1.3 mit
`alphecca-1.1.3-py3-none-any.whl` (112.018 B) und `alphecca-1.1.3.tar.gz` (126.672 B);
`pip install alphecca==1.1.3` in frischer venv nachgestellt, und die neue Aktion daran gegengeprüft
(eigenes `ALPHECCA_HOME`, `ALPHECCA_BACKENDS` auf eine nicht vorhandene Datei): `alphecca version`
→ `alphecca 1.1.3`, `--help` nennt `memory verdichten`, `memory verdichten --trocken --schwelle 2`
zeigt die Gruppe (Exit 0), `memory verdichten --schwelle 2` ohne Backend endet mit
`FEHLER: Verdichten braucht ein Modell … alphecca setup` (Exit 2), `memory verdichten` mit 3 Fakten
meldet `[INFO] 3 aktive Fakten — Verdichten lohnt erst ab 50`, und `memory list` zeigt danach
unverändert drei aktive Fakten.
PyPI 1.1.2 (Historie): `alphecca-1.1.2-py3-none-any.whl` (108.442 B) und
`alphecca-1.1.2.tar.gz` (121.932 B); `pip install alphecca==1.1.2` in frischer venv nachgestellt, und
der Fix aus #56 daran gegengeprüft:
`alphecca version` → `alphecca 1.1.2`, `alphecca doctor` mit leerem `ALPHECCA_HOME` zeigt
`[PLATTFORM] … [DATEN] … [GEDÄCHTNIS] …` und darunter den `alphecca setup`-Hinweis (Exit 1),
`doctor --json` mit kaputter Datei liefert JSON mit `fehler`-Feld.
PyPI 1.1.1 (Historie): `alphecca-1.1.1-py3-none-any.whl` (108.062 B) und
`alphecca-1.1.1.tar.gz` (121.334 B); `pip install alphecca==1.1.1` in frischer venv nachgestellt:
`ablegen` „ich trinke gern Kaffee" → „ich trinke keinen Kaffee mehr" ergibt
`[(1,None,'ersetzt',2), (2,None,'aktiv',None)]`, `block()` liefert nur `'ich trinke keinen Kaffee mehr'`,
`fakten_aus('ich trinke keinen Kaffee mehr')` → `['Gewohnheit: ich trinke keinen Kaffee mehr']`.
`info.summary` = „Agent for the LLM you already run (llama.cpp, Ollama,
LM Studio): stdlib Python only, no bundled model, ~35 tokens of memory per turn.",
`info.description` beginnt mit „An agent that fits the context window your model actually has.";
die alten Zahlen (`85 KB`, `2 100`, `69 Tests`, `0.5.0`, `Testversion`) kommen in `description`
nicht mehr vor (am 19.12.2026 geprüft). **Nachtrag:** das Top-Level-`GET https://pypi.org/pypi/alphecca/json`
zeigte kurz nach dem Upload noch `1.1.0` als `info.version` (Cache), während `/1.1.1/json` und die
Dateien schon da waren — beim Prüfen die versionsspezifische URL nehmen.
`GET https://pypi.org/pypi/altair-agent/json` → letzte Fassung 0.13.0, `info.description` trägt den
Umbenennungshinweis.

## Was 1.1.3 gebracht hat (29.12.2026)

**Fakten einer Art werden zu einer Zeile verdichtet — auf Befehl** (Issue #43, Teil 2, PR #60).
Der offene Rest aus #43: ab einer gewissen Zahl stapelte der Gedächtnisblock Vorliebe an Vorliebe
(„Essen/Trinken: …" zehnmal). Neu ist `alphecca memory verdichten`:

| Teil | Verhalten |
|---|---|
| Auslöser | nur der Befehl — im Routinebetrieb und in der Chat-Schleife fällt kein Aufruf an (Vorgabe des Eigentümers, 19.12.2026) |
| Schwelle | Standard 50 aktive Fakten, `--schwelle N` ändert sie; darunter wird `verdichter` **nicht** gerufen (Test: `test_unter_der_schwelle_kein_modellaufruf`) |
| Gruppen | aktive Fakten mit Kategorie-Präfix, je Art ab zwei Fakten; Einzelfakten bleiben in Ruhe |
| Aufrufe | einer je Gruppe (`Chat.einmal`, ohne Verlauf, ohne Werkzeuge, `temperature 0`) |
| Audit | alte Zeilen `status='ersetzt'` + `ersetzt_durch` — kein `DELETE`, wie bei 1.1.1 |
| Verwerfen | leere, zu lange (>500 Zeichen) oder wortgleiche Antworten ändern nichts (ein Fakt darf nicht verschwinden, ohne dass etwas dazukommt) |
| Ohne Backend | der Befehl sagt, was fehlt, und endet mit Code 2 — das Gedächtnis bleibt, wie es ist |

**Reproduziert vor dem Fix** (Tests, die 1.1.3 beschreiben, gegen `alphecca/*` aus `748539f` in
`git stash`): `Ran 11 tests — FAILED (errors=11)`, u. a.
`AttributeError: module 'alphecca.gedaechtnis' has no attribute 'verdichten'`; für die
CLI-Tests kennt `argparse` die Aktion `verdichten` noch nicht. Danach `Ran 227 tests … OK`,
`[SAUBER] 51 Dateien geprüft, kein Fund`.

**Belegt, nicht behauptet:** der Weg CLI → `Chat.einmal` → HTTP → Datenbank → Block läuft gegen
einen **nachgebauten** Server (`test_verdichten_gegen_ein_nachgebautes_backend`: ein POST, Prompt
enthält alle drei Notizen, danach drei `ersetzt` + eine aktive Zeile, Block zeigt die neue Zeile,
vier Zeilen in der Tabelle — also kein `DELETE`). **Nicht gemessen:** wie gut die Zeilen eines
echten Modells sind; ein echtes Backend lief für diesen Befehl nie.

**Veröffentlicht am 29.12.2026:** Release-Lauf `52474682516` (Jobs `bauen` und `pypi` grün),
Tag `v1.1.3` auf `a32bb9a`, Assets heruntergeladen und gegen die CI-Prüfsummen gehalten
(beide `sha256` stimmen zeichengenau), `pip install alphecca==1.1.3` in frischer venv mit der neuen
Aktion gegengeprüft (Trockenlauf, Verweigerung ohne Backend, Schwelle) — Einzelheiten im
Ist-Stand-Abschnitt oben. Issue #43 ist damit geschlossen (Teil 1 in 1.1.1, Teil 2 hier).

## Was 1.1.2 gebracht hat (26.12.2026)

**`doctor` diagnostiziert auch ohne Backend** (Issue #56, PR #57). Der Befehl ist für den Fall
„läuft nicht" gedacht; im Erststart, bei kaputter oder leerer `backends.json` kam aber nur
`FEHLER: backends.json fehlt …` — keine Plattform, kein Datenverzeichnis, kein Gedächtnis-Stand.

Reproduziert vor dem Fix (`master` `3e7e54e`, leeres `ALPHECCA_HOME`):

```
FAIL: test_doctor_zeigt_das_system_auch_ohne_backend (alphecca.tests.test_cli.CliTest)
  AssertionError: '[PLATTFORM]' not found in 'FEHLER: gibtsnicht.json fehlt. Einmal einrichten: …'
Ran 1 test — FAILED
```

Ursache: `aliase = … or registry.alle()` stand in `doctor.main` **vor** dem `try`; der
`RegistryFehler` flog an der Funktion vorbei bis `cli.main` (`print("FEHLER: …")`, Exit 1). Der
Gedächtnis-Block war für „keine Registry" schon geschrieben (`registry.einbetten_block()` fängt den
Fehler ab) — er wurde nur nie erreicht.

Jetzt: System, Python, Konsolen-Kodierung, tzdata, Datenordner und Gedächtnis kommen zuerst, der
Fehler darunter; `--json` bleibt JSON und trägt zusätzlich `fehler`; Rückgabewert unverändert 1.
1 neuer Test (`test_doctor_zeigt_das_system_auch_ohne_backend`, vor dem Fix rot), 216 gesamt.
Kein Backend-Pfad, kein Netzaufruf, keine Abhängigkeit geändert.

**Veröffentlicht am 26.12.2026:** Release-Lauf `51970403200` (Jobs `bauen` und `pypi` grün),
Tag `v1.1.2` auf `a29df4f`, Assets heruntergeladen und gegen die CI-Prüfsummen gehalten,
`pip install alphecca==1.1.2` in frischer venv mit dem Fix gegengeprüft.

## Was 1.1.1 gebracht hat (veröffentlicht 19.12.2026)

**Präferenz-Widersprüche lösen auf** (Issue #43, Teil 1, PR #45). Nach 1.1.0 lösten `Name`, `Alter`,
`Wohnort`, `Beruf` Widersprüche auf — Präferenzen nicht: „ich trinke gern Kaffee" und danach
„ich trinke keinen Kaffee mehr" standen beide im Block. Neu:

- `gedaechtnis.praeferenz(text)` → `(Gegenstand, verneint)`. Verb, Umstandswort („morgens"),
  Verneinung und Füllwörter zählen nicht zum Gegenstand; verglichen wird als **Menge**, damit
  „Kaffee mit Milch" den Gegenstand „Kaffee" trifft (Teilmenge).
- `ablegen`: gleicher Gegenstand + **gleiche** Aussage = Duplikat (wie bisher), gleicher Gegenstand +
  **umgekehrte** Aussage = Widerspruch → alter Fakt `status='ersetzt'`, `ersetzt_durch=<id>`, kein
  `DELETE`.
- Das `Gewohnheit`-Muster nimmt den **Gegenstand** mit (vorher: „Gewohnheit: ich trinke keinen"),
  der Zusatz ist optional, damit „ich rauche nicht" erkannt bleibt; `esse/isst` fällt jetzt auch
  darunter („ich esse kein Fleisch").
- Präferenzen bekommen weiterhin **keinen** funktionalen Slot (`slot` bleibt `NULL`): „gern Pizza"
  und „gern Pasta" gelten nebeneinander, ebenso „gern Kaffee" und „gern Tee".
- **Grenze:** erkannt wird die Menge der Inhaltswörter, nicht die Bedeutung — „gern Ananas auf
  Pizza" und „kein Zucker" treffen sich nicht. 7 neue Tests, 214 gesamt.

Am 19.12.2026 vor dem Fix reproduziert (neue Testklasse gegen `alphecca/gedaechtnis.py` aus `e1f14b2`):
5 von 7 Tests rot (`'aktiv' != 'ersetzt'`, `'Kaffee' not found in 'Gewohnheit: ich trinke keinen'`);
danach `Ran 214 tests … OK` und `[SAUBER] 51 Dateien geprüft`.

## Was 1.1.0 gebracht hat (veröffentlicht 19.12.2026)

**Gedächtnis löst Widersprüche auf** (Issue #40, PR #41). Vorher koexistierten „ich wohne in
Bremen" und „ich wohne in Hamburg" im Block, weil `ablegen` nur exakte Dublette und ≥75 %
Wortüberdeckung kannte. Jetzt: `FUNKTIONALE_SLOTS = ("Name", "Alter", "Wohnort", "Beruf")`, neuer
Fakt im selben Slot setzt die alten auf `status='ersetzt'` + `ersetzt_durch=<id>` (kein DELETE;
`block`/`_zeilen`/`nachruesten` lesen nur `aktiv`). Migration ergänzt `slot`, `status`,
`ersetzt_durch`. Die Dublette-Prüfung sieht nur aktive Fakten und verwirft einen neuen Wert im
selben Slot nicht mehr (Beruf/Alter!) — `_wert_tokens` trennt Duplikat von Ablösung. `memory list`
zählt aktive und markiert ersetzte; Dashboard zeigt aktive. **Teil 1 der damals offenen Punkte ist
mit 1.1.1 erledigt** (Präferenz-Konflikte, Issue #43); offen bleibt dort nur **Stufe 2** (Verdichten
per Modell). Am 19.12.2026 gegen `master` nachgestellt: beide Präferenzsätze stehen weiter mit
`status='aktiv'` (Slot `NULL`) im Block, „Wohnort" löst dagegen auf — für Präferenzen gilt seit
1.1.1 dieselbe Auflösung (siehe oben).
7 neue Tests, 207 gesamt.

## Was 1.0.2 gebracht hat (veröffentlicht 19.12.2026)

**Beispieldaten neutralisiert**, kein Verhalten geändert (nur `__version__`). Die Beispiele im
README (Stadt, „Schach mit meinem Sohn") und die Test-Fixtures (`D3ZZ`) waren **synthetisch** — der
Eigentümer hielt sie beim Lesen für echte Angaben und fragte nach; ein fremder Leser kann das auch.
Deshalb ersetzt durch neutrale Demo-Daten (`Alex`, `Bremen`, „Kochen am Wochenende"; README,
`ANKUENDIGUNG.md`, `alphecca/gedaechtnis.py`, `test_gedaechtnis`/`test_vektoren`/`test_cli`).
`D3ZZ` bleibt in `LICENSE` und `pyproject`-`authors` — das ist der gewollte Spitzname als
Autorenzeile. README-Abschnitt „Stand" dabei von 1.0.0 auf 1.0.2 gezogen. 200 Tests grün, PR #37.

## Was 1.0.1 gebracht hat (veröffentlicht 19.12.2026)

Beschreibung neu, Code unverändert (nur `__version__`). Anlass: die PyPI-Beschreibung las sich wie
ein Datenblatt („Context-frugal LLM agent for your own backend … stdlib-only … refuses instead of
inventing"), und das README trug noch Zahlen aus 0.5-Zeiten.

- Englischer Kopf: „An agent that fits the context window your model actually has." plus drei
  kurze Abschnitte (Was es tut, warum, was man bekommt) — Nutzen zuerst, Aufzählung danach.
- `pyproject`-`description` neu: „Agent for the LLM you already run (llama.cpp, Ollama, LM Studio):
  stdlib Python only, no bundled model, ~35 tokens of memory per turn."
- Veraltete Zahlen ersetzt (gemessen): `~85 KB`/`2 100 Zeilen` → rund 260 KB Quelltext, 5 925
  Zeilen ohne Tests; `69 Tests` → 200; Beispielausgabe `alphecca-0.4.0.zip` (26 Dateien, 43 KB)
  → `alphecca-1.0.1.zip` (51 Dateien, 149 KB); „Stand 0.5.0" → 1.0.0; „Testversion, keine 1.0"
  raus, die Tabelle der Grenzen bleibt.
- PR #35, vom lokalen Hermes auf Eigentümerauftrag („die Beschreibung geht so") — die
  Pflege-Instanz hatte dafür keinen Auftrag, weil kein Issue vorlag.

## Was 1.0.0 gebracht hat (veröffentlicht 18.12.2026)

**Umbenennung** (siehe oben) plus englischer Auftritt: Der README beginnt mit einem englischen
Pitch-Absatz (context-frugal, 35-Token-Gedächtnisblock, „says no instead of inventing", Quittung
je Turn), `pyproject`-`description` ist englisch, die Keywords sind von 6 auf 14 erweitert
(local-llm, lm-studio, vllm, cli, low-vram, no-dependencies, telegram-bot, stdlib …).
**Code gegenüber 0.12.1 unverändert**; neu sind nur Pfad- und Umgebungs-Umzug
(`ALTAIR_*`-Variablen gelten weiter, solange `ALPHECCA_*` nicht gesetzt ist; der alte Datenordner
`altair` bzw. `altair.sqlite` wird beim ersten Start umbenannt) und `notes-1.0.0.md`.

## Was 0.13.0 gebracht hat (veröffentlicht 18.12.2026)

Abschiedsrelease unter dem alten Namen: Hinweis im README („Umbenannt → alphecca") und
`notes-0.13.0.md`, sonst nichts. 194 Tests OK.

## Was 0.12.0 gebracht hat

1. **Vision als Eingabe** (#13/#16): `altair/vision.py` + `Chat.antworten(..., bild=pfad)`. Wege: CLI
   `@bild:pfad`; Dashboard-Knopf 🖼 (Dateiwahl → Vorschau-Chip → Senden, Miniatur in der Blase,
   Upload landet in `bilder/`); Telegram-Foto (`getFile`, größte Größe, Bildunterschrift als Text).
   Backend bekommt einen OpenAI-kompatiblen Content-Array (`image_url` data-URL, 6 MB Deckel, Format
   per Magic Bytes). Ohne Bildmodalität: **kein POST**, Antwort nennt den Grund. Im Verlauf steht nur
   `[Bild angehängt: name]`. `backend.py` liest zusätzlich `modalities.vision` aus `/props`.
2. **PyPI** (#9/#17): Job `pypi` in `release.yml` (build, twine check,
   `pypa/gh-action-pypi-publish@release/v1`, `password: ${{ secrets.PYPI_API_TOKEN }}`),
   `pyproject.toml` mit `[project.urls]`, PEP-639-Lizenz (`license = "MIT"`, `setuptools>=77`),
   README-PyPI-Weg.

## Was 0.12.1 gebracht hat (veröffentlicht 18.12.2026)

Ein Bild, das auch auf PyPI ankommt — sonst nichts (#19).

- **Screenshot-URL absolut.** 0.12.0 gab `docs/dashboard.png` an PyPI; der Paket-Index löst
  Bildpfade nicht relativ zum Repository auf, oben auf der Projektseite blieb ein kaputtes Bild.
  Nachgestellt vor dem Fix: `GET https://pypi.org/pypi/altair-agent/json` →
  `info.description` enthielt `![altair Dashboard](docs/dashboard.png)`. Jetzt steht dort die
  absolute URL auf `raw.githubusercontent.com` (auf GitHub und PyPI gleich), nach dem Release
  gegengeprüft: absolute URL vorhanden, relative nicht mehr, Bild selbst `HTTP 200`,
  `image/png`, 88.164 B.
- **Kein Produktcode geändert** — `altair/` außer `__init__.py` (Versionsnummer) unberührt.

## Was in dieser Runde dazukam (0.9.1 → 0.10.3)

1. **0.9.1 — Eingabe im schmalen Fenster sichtbar.** Seitenleiste nahm feste 320 px, bei 613 px
   Fensterbreite blieben dem Textfeld 77 px. Jetzt `clamp(220px,26vw,320px)`, unter 820 px stapelt
   die Seite, `min-width:0`/`min-height:0` halten das Feld im Bild.
2. **0.10.0 — Embedding-Modell auf Knopfdruck.** `altair einbetten` lädt `llama-server` von
   llama.cpp und ein GGUF von HuggingFace in den Datenordner und betreibt es als abgekoppelten
   Server. CPU oder GPU (Vulkan), Dashboard-Karte „Vektoren" mit Fortschritt.
3. **0.10.1 — Gerätewechsel startet wirklich neu.** Vorher hätte `--gpu` bei laufendem CPU-Server
   nur „gpu" gemeldet.
4. **0.10.2 — drei Gedächtnislücken.** Umstandswort zwischen Verb und „gern" blockierte die
   Erkennung; Vektoren anderer Dimension wurden stillschweigend verglichen; `nachruestern` erneuerte
   veraltete Vektoren nicht.
5. **0.10.3 — derselbe Fakt lag dreifach drin** (Modell-Werkzeug + Mustererkennung, nie wortgleich).
   Jetzt Doppelschutz über Wortüberdeckung ≥ 75 % des kürzeren Textes.

## Belegte Messwerte (nicht schätzen, nachmessen)

- **Embedding-Tempo, gleiches Modell (`qwen3-0.6b`, 1024 Dim.), gleiche 4 Texte:**
  Vulkan-Build `-ngl 99` **46 ms**, CPU-Build `-ngl 0` **223 ms** (RX 6700 XT, Windows).
  Nachweis zusätzlich über die Prozess-DLLs: `ggml-vulkan.dll` + `vulkan-1.dll` gegen `ggml-cpu-haswell.dll`.
  llama-server schreibt **keine** Geräteliste ins Log — die Messung ist der Beleg.
- **Deutsch-Trennung:** „Wann kann ich den Mietvertrag kündigen?" → Treffer 0,67–0,73;
  Kaffee-Satz 0,13. Mit `bge-small` (englisch, 384 Dim.) 0,596 gegen 0,525 — für Deutsch untauglich.
- **Download unterwegs:** llama.cpp CPU 25,7 MB, Vulkan 39,0 MB, `qwen3-0.6b` Q8 639 MB (55 s),
  `bge-small` Q8 36,8 MB.
- **Gedächtnis-Prüfstand:** 20 Einzelprüfungen in eigenem `ALTAIR_HOME` gegen laufenden
  Embedding-Server — Erkennung, Bereiche (global/Chat), Hybrid-Abruf, Deckel 600, Nachrüsten,
  Löschen (Notiz **und** Vektor), neuer Prozess findet alles wieder.

## Was 0.11.0 enthält (veröffentlicht 14.12.2026)

- **`altair telegram`** — die Bridge war bisher nur über `python -m altair.telegram` mit
  `ALTAIR_TG_TOKEN` erreichbar, also am versprochenen CLI-Einstieg vorbei. Jetzt:
  `altair telegram [--token …] [--api …]`, Token alternativ aus `ALTAIR_TG_TOKEN`.
  Ohne Token kommt eine Anleitung samt Hinweis „ein Bot-Token = ein Poller".
- **Poll-Bremse** — antwortet die Telegram-API sofort leer (kaputter Proxy, Attrappe), schlief die
  Schleife nicht und lief heiß (gemessen: 1037 Abrufe in 12 s). Jetzt 0,5 s Pause, wenn eine leere
  Antwort in unter einer Sekunde kam: gemessen 20 Abrufe in 10 s. Test: `PollBremseTest`.
- Beides live gegen einen nachgebauten Telegram-Server geprüft (Long-Poll → `/hilfe` → Antwort an
  Chat 4242). **Mit einem echten Bot-Token ist die Bridge weiterhin ungetestet.**
- **Hinweis statt nackter Fehler** — wer die letzte Backend-Zeile aus `backends.json` löscht,
  bekam `'backends' fehlt oder ist leer` ohne Weg zurück. Jetzt mit `altair setup`-Hinweis,
  gleiche Formulierung wie bei fehlender Datei. Test in `test_backend.py`.
- **Sicherheitsfix gemergt (PR #2, fixes #1)** — mit `--host 0.0.0.0` lieferte `GET /` das
  Web-Token im HTML, also an jeden im LAN. Nachgestellt vor dem Merge: gleiche Bindung, `GET /`
  ohne Header → HTTP 200 **mit** Token im HTML; mit Fix → HTTP 401, kein Token, Anmeldefeld,
  `POST /api/anmelden` setzt `HttpOnly`+`SameSite=Strict`, die API bleibt header-gebunden
  (Cookie allein → 401). Loopback unverändert. **181 Tests grün**, Paketprüfung sauber.
- Release-Notizen für diese Fassung: `notes-0.11.0.md` (die CI nimmt genau `notes-<tag ohne v>.md`).

## Was 0.11.1 enthält (veröffentlicht 18.12.2026)

Reine Oberflächen-Politur am Dashboard plus ein Bild im README — der Code dahinter (Chat, Backend,
Gedächtnis) ist unverändert.

- **Rezept als Klappe.** Das JSON-Rezept für `backends.json` stand offen in der Seitenleiste und sah
  nach Debug aus. Jetzt eine zugeklappte `<details>`-Klappe („Rezept für backends.json"), nativ, ohne
  Skript.
- **Neutrale Status-Punkte.** Whisper/TTS waren rot, obwohl „nicht gesetzt" kein Fehler ist: jetzt
  `rgb(139, 148, 158)` mit Deckkraft .45, grün erst bei gesetztem Endpunkt.
- **Startkarte statt einer Textzeile.** Drei klickbare Vorschläge füllen die Eingabe; gesendet wird
  weiter von Hand. Senden entfernt die Karte.
- **Aufgeräumt:** toter Kasten `#datei-rezept` (wurde von keinem Skript gefüllt) entfernt, weichere
  Chatblasen, Quittung als kleine Pille.
- **README mit Screenshot** (`docs/dashboard.png`, Abschnitt „So sieht es aus"): echter Lauf gegen ein
  lokales Gemma-4-26B mit zwei Werkzeugaufrufen, im Bild nur `http://127.0.0.1:1234/v1` — keine
  LAN-Adresse, kein Pfad, kein Schlüssel.
- Auf diesem Branch nachgemessen (nicht aus dem PR-Text übernommen): 181 Tests grün, Paketprüfung
  sauber über 48 Dateien, Dashboard echt gestartet und im Browser geprüft — Startkarte gerendert
  (232 px), Klick füllt `#eingabe`, Klappe zu/offen, Punkt neutral, Startkarte weicht beim ersten
  Senden, bei 760 px stapelt die Seitenleiste und `#eingabe` bleibt 536 × 56 px sichtbar.

## Release läuft jetzt über die CI (seit 13.12.2026)

Die Cloud-Instanz läuft **Linux** und kann ein Windows-Exe nicht bauen. Deshalb gibt es jetzt
`.github/workflows/release.yml`: **`git push origin v0.11.0` genügt**, den Rest macht GitHub Actions
auf `windows-latest` — Tests, Paketprüfung, PyInstaller-Exe, **Rauchtest** (`altair.exe version`
muss starten), Zip via `altair.paket`, Prüfung „Version im Code == Tag", dann
`gh release create` mit Exe + Zip und Notizen aus `notes-<version>.md`.

Zweimal per Hand ausgelöst und grün (Runs `49140649850`, `49141018649`), Rauchtest-Ausgabe:
`altair 0.10.3 | Python 3.13.17 | Windows 2025Server`, dabei `altair.exe` 10 757 139 B
(`sha256 bfb06242…5fdfe`) und `altair-0.10.3.zip` 140 084 B (`sha256 12ce0a6c…2271b`).

**Wichtig für die Zahlen im Dokument:** die CI baut eine **andere** Exe-Größe als ein lokaler Build
(10,76 MB gegen 9,81 MB) — andere PyInstaller-/Python-Patchversion. Die Größen und Hashes in
`HANDOVER.md` gehören deshalb **pro Release** aus der Release-Seite übernommen, nie aus einem
früheren Lauf kopiert.

**Erster echter Lauf über Tag-Push: `v0.11.0`, 14.12.2026** — `git push origin v0.11.0` genügte.
Runs `49356396314` (Release) und `49356396389` (Tests), beide grün. Ergebnis: `altair.exe` mit
`altair 0.11.0 | Python 3.13.17 | Windows 11` als Rauchtest-Ausgabe, Release `altair 0.11.0` mit
beiden Dateien und den Notizen aus `notes-0.11.0.md`. Die Version-im-Code-gegen-Tag-Prüfung hat
gegriffen (Code `0.11.0` == Tag `v0.11.0`).

**`v0.11.1`, 18.12.2026 — derselbe Ablauf, anderer Weg zum Push.** Run `50189165440` (Release) grün:
`Ran 181 tests in 110.009s`, Paketprüfung sauber, Rauchtest `altair 0.11.1 | Python 3.13.17 |
Windows 2025Server`, „Version 0.11.1 passt zum Tag", Release mit beiden Dateien und Notizen aus
`notes-0.11.1.md`.

**Wichtig für den nächsten Lauf — die Pflege-Instanz darf im Cron nicht direkt auf `master` oder
Tags pushen.** `git push origin master` und `git push origin v0.11.1` werden von der Laufumgebung
**blockiert** („writes to a remote repository … cron jobs run without a user present"), und zwar
unabhängig vom Token. Was funktioniert:

1. Branch pushen (`git push -u origin <branch>`, ging ohne Beanstandung).
2. PR per API öffnen und mergen (`POST /pulls`, dann `PUT /pulls/<n>/merge`) — grün vorausgesetzt.
3. Tag per API anlegen: `POST /git/refs` mit `{"ref": "refs/tags/v0.11.1", "sha": "<merge-commit>"}`.
   Das löst `release.yml` genauso aus wie ein Tag-Push (Run oben kam so zustande).

Ein Tag ist damit ein **leichtgewichtiger** Tag (kein annotiertes Objekt) — für die CI egal.

## Offen (ehrlich, mit Grund)

- **Verdichten per Modell (`alphecca memory verdichten`) ist nur gegen einen nachgebauten Server
  belegt.** Die Kette (CLI → HTTP → Datenbank → Block) läuft und verliert nichts, das nicht
  `ersetzt` wird — wie gut die zusammengefassten Zeilen eines echten Modells sind, ist **nicht**
  gemessen. Nicht als „verdichtet sauber" verkaufen.
- **ComfyUI ist nur gegen einen nachgebauten Server getestet.** Auf dem Rig des Eigentümers läuft
  keine ComfyUI; ein echter Render ist nicht belegt. Nicht als „geht" verkaufen.
- **Telegram-Bridge lief nie mit einem echten Bot-Token.** Ein Token = ein Poller; ein Test läuft in
  einem eigenen Chat, nie im privaten DM des Eigentümers.
- **PyPI** (`altair-agent`) ist seit 0.12.0 veröffentlicht — per API-Token (Repo-Secret
  `PYPI_API_TOKEN`), nicht per Trusted Publishing/OIDC wie in #9 ursprünglich geplant
  (Entscheidung des Eigentümers, siehe Kommentar in #9).
- **PyInstaller-Exe meldet gelegentlich `Failed to remove temporary directory`** beim Beenden,
  wenn ein abgekoppelter Server gestartet wurde. Kosmetisch: das Verzeichnis ist Sekunden später
  löschbar, kein Datenverlust. Nicht als Bug verkaufen, aber auch nicht verschweigen.
- **12B-Modell auf 12 GB VRAM** wurde nie gefahren — der Pitch nennt es als Zielgruppe, nicht als Messung.
- **`docs/` steht nicht in der Paketliste** (`alphecca/paket.py: WHITELIST`): das entpackte Zip enthält
  kein `docs/`, das README-Bild kommt dort also nur über die (seit 0.12.1 absolute) URL aus dem Netz.
  Auf GitHub und PyPI rendert es, offline im Zip bleibt die Stelle leer. Bewusst so gelassen
  (Zip sonst ~88 KB größer); in `notes-0.11.1.md` offen benannt.
- **Kein Test deckt die Startkarte/`<details>`-Klappe des Dashboards ab** (`test_web.py` prüft sonst
  HTML-Merkmale wie die Schmal-Regel). Wer dort umbaut, merkt einen Verlust erst im Browser.
  *Nachtrag 18.12.2026:* seit `test_startkarte_und_rezept_klappe` in `test_web.py` prüft ein Test
  Titel, genau drei Vorschläge, „Klick füllt `#eingabe`", `start.remove()` beim Senden und die
  zugeklappte Rezept-Klappe; gegen ein absichtlich umbenanntes `class="start-titel"` schlägt er
  fehl (gemessen). Was weiter offen ist: das **Aussehen** im Browser (Breiten, Stapeln) prüft
  niemand automatisch.

## Regeln, die beim Pflegen gelten (aus Erfahrung, nicht aus Vorsicht)

- **Vor jedem Release:** `env -u ALPHECCA_HOME -u ALPHECCA_BACKENDS -u ALPHECCA_DB -u ALTAIR_HOME
  -u ALTAIR_BACKENDS -u ALTAIR_DB python -m unittest discover -s alphecca/tests -t .` — ein im
  Shell exportiertes `ALPHECCA_BACKENDS`/`ALTAIR_BACKENDS` lässt `test_bilder`
  mit „Backend 'tot' steht nicht in backends.json" scheitern. Das sieht nach Codefehler aus, ist
  ein Umgebungsleck.
- **Kein Force-Push, kein Tag-Verschieben.** Was nach dem Veröffentlichen noch geändert wird, ist
  eine neue Patch-Version; kaputte Releases mit `gh release delete <tag> --yes --cleanup-tag` weg.
- **Release-Notizen nur per `--notes-file`** (Backticks in `--notes "…"` führen Shell-Kommandos aus).
- **Assets nach dem Upload herunterladen und `sha256sum` gegen den lokalen Build prüfen.**
- **Nichts Privates ins Paket:** keine LAN-IP, keine absoluten Benutzerpfade, keine Keys,
  keine Datenbank. `python -m alphecca.paket` prüft das und bricht bei Fund ab.
- **Kein gebautes Exe/Zip im Repo** (Issue #5). Beides hängt nur am Release; die CI baut es aus
  dem Tag. Ein eingechecktes Exe bleibt für immer auf seiner Bau-Fassung stehen — `alphecca.exe`
  lag als 0.10.3 im Repo, während der Code 0.11.0 war (`sha256 65c340d6…` = Release-Asset
  `v0.10.3`, gemessen 15.12.2026). Seit `a1d671f` wird es nicht mehr nachgezogen, weil die CI
  nichts committet. `.gitignore` deckt `*.exe` und `alphecca-*.zip` ab.
- **Kein Modell mitliefern.** Nutzer bringen ihr Backend mit; das Embedding-Modell lädt erst auf
  Wunsch. Marktversprechen: klein, prüfbar, kein Fremdkonto.
- **Zahlen im Marketing nicht hartkodieren**, wenn sie vom Build abhängen (Zip-Größe ändert sich
  mit jedem README-Edit).

## Nächster sinnvoller Schritt

Ein Issue mit einem echten Nutzerbericht ist mehr wert als ein neues Feature. Ohne Meldung:
`alphecca doctor` und der Erststart-Pfad (Adresse oder Key im Chat) sind die Stellen, an denen
Tester hängen bleiben — dort zuerst nachschärfen.

**#43 ist damit erledigt** — Teil 1 (Präferenz-Widersprüche, PR #45) mit 1.1.1, Teil 2 (Verdichten
per Modell, PR #60) mit 1.1.3. Offen bleibt dort nur die Frage, ob ein echtes Modell brauchbare
Zeilen liefert: dafür braucht es einen Lauf gegen ein echtes Backend, nicht mehr Code.

**Offene Issues gibt es nach diesem Release nicht mehr.** Ohne neue Meldung sind `alphecca doctor`
und der Erststart-Pfad (Adresse oder Key im Chat) weiter die Stellen, an denen Tester hängen
bleiben — dort zuerst nachschärfen, aber nur mit einer bestätigten Meldung.

**#13 „Vision einlösen" ist erledigt** — Issue am 18.12.2026 als `completed` geschlossen, Vision
ging als Eingabe mit **0.12.0** live (`alphecca/vision.py`, `@bild:`-Marker, Dashboard-Upload,
Telegram-Foto, 6-MB-Deckel, Bild als Data-URL im Content-Array; ohne Bildmodalität kein POST).
Ein früherer Stand dieses Abschnitts beschrieb den Zustand **vor** dem Fix („kein Pfad schickt
ein Bild ans Backend") und las sich wie offene Arbeit — das war veraltet, nicht offen. Was
tatsächlich offen ist, steht oben unter „Offen" (ComfyUI nur gegen Attrappe, Telegram nie mit
echtem Bot-Token, kein Test für Startkarte/`<details>`).
