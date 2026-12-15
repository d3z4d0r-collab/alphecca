# Übergabe: Stand 0.11.0 (2026-12-14)

Dieses Dokument ist der Einstieg für den pflegenden Agenten. Es beschreibt **nicht**, wie das
Projekt gebaut ist (das steht im README und in `PFLEGE.md`), sondern **wo es steht**, was belegt ist
und was als Nächstes dran ist. Nach jeder Änderung, die ein Release erzeugt, gehört der Stand hier
aktualisiert — sonst ist der nächste Leser auf Vermutungen angewiesen.

## Wer pflegt

Dieses Repo pflegt die **Hermes-Cloud-Instanz „altair Repo-Pflege"** (`cmwcyt1l…`, 30-Minuten-Cron
auf Issues und Pull Requests, Dashboard `sublime-vice-3597--dash`). Der lokale Hermes-Cron
`3c3f64184022` auf `H:/Agent/apps/altair-repo` ist **abgeschaltet** (pausiert, nicht gelöscht) — zwei
Pfleger am selben Repo wären ein Konflikt. Die lokale Windows-Instanz dieses Nutzers ist gelöscht
(Datenordner, Modelle, Vorgängerbaum); es gibt nur noch diese Arbeitskopie und das Repo auf GitHub.
Verbindliche Regeln für jeden Agenten stehen in `AGENTS.md`.

**Nachtrag 14.12.2026 (korrigiert) — der Cron läuft, er darf nur nichts schreiben.** Der erste Befund
an diesem Abend war falsch, und zwar an einer Stelle, die man leicht für einen Beweis hält: das
Nutzungsprotokoll der Organisation zeigte über 24 Stunden **0 Anfragen** — die Läufe der Instanz
erscheinen dort aber gar nicht. Der echte Zeuge ist die Lauf-Historie der Instanz: Routine
`altair-repo-pflege`, Takt 30 Minuten, Status **ON**, heute **Läufe 1–49 von 08:52 bis 17:43 UTC,
alle `SUCCEEDED`**, jeder Bericht in die Inbox der Instanz („nichts zu tun, Stand verifiziert,
`git pull` → `45d34c0`").

Was wirklich kaputt war:

- **Der Lauf um 18:15 UTC hing ohne Ergebnis.** Zu dem Zeitpunkt stand das Gateway in
  `gateway_state: draining` bei `gateway_running: true`, `active_agents: 3`, `gateway_drainable:
  false` — `agents(action='status')` meldete trotzdem `HEALTHY`. Behoben durch `agent(restart)`
  um 18:22 UTC; danach `gateway_state: running`, `active_agents: 0`, Lauf 49 wieder grün.
- **Die Instanz hat keinen Schreib-Token.** In ihrer Umgebung ist `GITHUB_REPO` gesetzt,
  `GITHUB_TOKEN` nicht — in jedem Bericht steht „GitHub REST (anonym)“. Folge: sie kann lesen
  (Issues, PRs, Releases), aber **nicht pushen, nicht kommentieren, keinen PR öffnen**. Genau
  deshalb ist Issue #3 trotz 49 Läufen ohne Antwort geblieben.
- **Die Routine hat keinen Release-Auftrag.** Ihr Ablauf ist „maximal ein Fix pro bestätigtem
  Issue“; „Release 0.11.0“ stand nur in dieser Übergabe. Release 0.11.0 ist deshalb von der lokalen
  Arbeitskopie aus gemacht worden (siehe Ist-Stand).

Beides ist seit dem Abend des 14.12.2026 abgehakt: der **fein granulierte PAT** liegt in der
Umgebung der Instanz (`ALTAIR_GH_PAT` und `~/.git-credentials`; Trockenlauf-Push grün, Wert wurde
nie ausgegeben, nur die Länge geprüft) und die Release-Pflicht steht in `PFLEGE.md`. Issue #3 ist
daraufhin geschlossen worden (Begründung im Issue-Thread). Die Instanz ist damit Pfleger, nicht
mehr nur Prüfer; der lokale Cron bleibt pausiert.

## Ist-Stand

| | |
|---|---|
| Version | **0.11.0** (`Latest`, 14.12.2026) — 0.10.3 bleibt als Vorversion stehen |
| Commit / Tag | `b8b67a8` / `v0.11.0` (0.10.3 war `a1d671f` / `v0.10.3`) |
| Exe | `altair.exe`, 10.757.773 B, `sha256 f9cd9317e1732b7bbe0dfd5bb46d62e21cdfcf71c1343d60b5c0d77f89e0aa53` |
| Zip | `altair-0.11.0.zip`, 140.084 B, `sha256 eda670def9894fa014cc4627528432cc4e0cbe18f7b2ead9f7b672332659c010` |
| Tests | **181**, grün auf Python 3.13 (CI, Windows) und 3.14 (lokal, Windows) |
| PyPI | `altair-agent` — Veröffentlichung nicht gemacht, nur Name reserviert geprüft |
| `master` nach dem Release | seit `v0.11.0` **nur Doku und Hygiene**: PR #4/#7 (Übergabe-Dokument), `PFLEGE.md` (Zugang + Release-Pflicht), PR #6 (#5: `altair.exe` aus dem Repo entfernt). Kein Produktcode → **kein Release**; letzter Tag bleibt `v0.11.0` (`b8b67a8`). **Kein HEAD-Hash in dieser Zeile**: er ist mit dem nächsten Commit wieder falsch (PR #7 hat genau das einmal geschrieben, und es war beim Merge schon überholt). Maßstab ist `git diff --stat v0.11.0..HEAD` — Änderungen an `altair/` ⇒ Release fällig, nur `*.md`/`.gitignore` ⇒ nicht |

Die Werte der Zeilen Exe/Zip sind am 14.12.2026 aus dem veröffentlichten Release **heruntergeladen
und lokal mit `sha256sum` nachgerechnet**, und `altair.exe version` aus dem Asset meldet
`altair 0.11.0 | Python 3.13.17 | Windows 11` (Exit 0).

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

## Offen (ehrlich, mit Grund)

- **ComfyUI ist nur gegen einen nachgebauten Server getestet.** Auf dem Rig des Eigentümers läuft
  keine ComfyUI; ein echter Render ist nicht belegt. Nicht als „geht" verkaufen.
- **Telegram-Bridge lief nie mit einem echten Bot-Token.** Ein Token = ein Poller; ein Test läuft in
  einem eigenen Chat, nie im privaten DM des Eigentümers.
- **PyPI-Veröffentlichung** (`altair-agent`) ist nicht gemacht.
- **PyInstaller-Exe meldet gelegentlich `Failed to remove temporary directory`** beim Beenden,
  wenn ein abgekoppelter Server gestartet wurde. Kosmetisch: das Verzeichnis ist Sekunden später
  löschbar, kein Datenverlust. Nicht als Bug verkaufen, aber auch nicht verschweigen.
- **12B-Modell auf 12 GB VRAM** wurde nie gefahren — der Pitch nennt es als Zielgruppe, nicht als Messung.

## Regeln, die beim Pflegen gelten (aus Erfahrung, nicht aus Vorsicht)

- **Vor jedem Release:** `env -u ALTAIR_HOME -u ALTAIR_BACKENDS -u ALTAIR_DB python -m unittest
  discover -s altair/tests -t .` — ein im Shell exportiertes `ALTAIR_BACKENDS` lässt `test_bilder`
  mit „Backend 'tot' steht nicht in backends.json" scheitern. Das sieht nach Codefehler aus, ist
  ein Umgebungsleck.
- **Kein Force-Push, kein Tag-Verschieben.** Was nach dem Veröffentlichen noch geändert wird, ist
  eine neue Patch-Version; kaputte Releases mit `gh release delete <tag> --yes --cleanup-tag` weg.
- **Release-Notizen nur per `--notes-file`** (Backticks in `--notes "…"` führen Shell-Kommandos aus).
- **Assets nach dem Upload herunterladen und `sha256sum` gegen den lokalen Build prüfen.**
- **Nichts Privates ins Paket:** keine LAN-IP, keine absoluten Benutzerpfade, keine Keys,
  keine Datenbank. `python -m altair.paket` prüft das und bricht bei Fund ab.
- **Kein gebautes Exe/Zip im Repo** (Issue #5). Beides hängt nur am Release; die CI baut es aus
  dem Tag. Ein eingechecktes Exe bleibt für immer auf seiner Bau-Fassung stehen — `altair.exe`
  lag als 0.10.3 im Repo, während der Code 0.11.0 war (`sha256 65c340d6…` = Release-Asset
  `v0.10.3`, gemessen 15.12.2026). Seit `a1d671f` wird es nicht mehr nachgezogen, weil die CI
  nichts committet. `.gitignore` deckt `*.exe` und `altair-*.zip` ab.
- **Kein Modell mitliefern.** Nutzer bringen ihr Backend mit; das Embedding-Modell lädt erst auf
  Wunsch. Marktversprechen: klein, prüfbar, kein Fremdkonto.
- **Zahlen im Marketing nicht hartkodieren**, wenn sie vom Build abhängen (Zip-Größe ändert sich
  mit jedem README-Edit).

## Nächster sinnvoller Schritt

Ein Issue mit einem echten Nutzerbericht ist mehr wert als ein neues Feature. Ohne Meldung:
`altair doctor` und der Erststart-Pfad (Adresse oder Key im Chat) sind die Stellen, an denen
Tester hängen bleiben — dort zuerst nachschärfen.
