# Ankündigung — was dotore ist, womit es punktet, was es nicht ist

Alles hier ist belegbar. Die Zahlen stammen aus dem Repository (73 Tests, ~2 100 Zeilen Quellcode,
63 KB Zip aus 35 Dateien, 16 Module) und aus echten Läufen gegen ein Gemma-Backend auf zwei RX 6700 XT.

---

## In einem Satz

> **Ein Agent in rund 60 KB, der kein Modell mitbringt — er nimmt dein Backend, rechnet mit
> dessen Kontextfenster und sagt, was er nicht kann.**

## Womit es punktet (und warum das für Leute zählt, die schon ein Modell fahren)

**1. Es passt sich dem Fenster an, statt es zu sprengen.**
Die meisten Agenten gehen von 128k aus und schicken ein Dutzend Werkzeug-Schemas mit. Auf einem
8k-Modell — also dem, was die meisten lokal fahren — endet das im abgerissenen Turn. dotore misst
das Fenster und staffelt: unter 8k keine Werkzeuge, 8k → 3 Werkzeuge und 4 Turns, 65k → 8 Turns
und mehr Gedächtnis. Das ist der Unterschied zwischen „läuft" und „läuft nicht", und es ist die
eine Eigenschaft, die man in 10 Sekunden nachprüfen kann (`python -m dotore.doctor`).

**2. Es sagt Nein, statt zu erfinden.**
Ein Bildwunsch ohne Bildquelle kostet **0 Tokens** und liefert einen Satz, der erklärt, was fehlt.
Zeitfragen werden vor dem Modellaufruf ermittelt (belegt: das Modell antwortete sonst aus dem
Verlauf und lag eine Stunde daneben). Unbekannter Preis wird als „Preis unbekannt" ausgewiesen,
nicht als 0,00 €. Für Leute, die Agenten beruflich einsetzen, ist das mehr wert als ein Feature
mehr.

**3. Jeder Turn hat eine Quittung.**
`[TURN] 1 Aufruf(e) | 285 in / 2 out | 0.00 ct` — Aufrufe, Tokens, Kosten, genutzte Werkzeuge.
Kein Dashboard, keine Schätzung, eine Zeile stderr.

**4. Zwei Fragen, dann läuft es — und der Key bleibt draußen.**
`Lokal oder Cloud?` → Adresse (mit `/v1/models`-Probe und Modellauswahl) oder Anbieter + Key.
Der Key landet in `keys.json` (Rechte 600), nie in der Konfigurationsdatei, nie im Paket.

**5. Umschalten mitten im Chat.**
Dasselbe Gespräch, anderes Backend: lokal für kostenlose Trivialfragen, Cloud für die harte Nuss.
Die Wahl hängt am Chat, nicht am Programm.

## Was es nicht ist

- **Keine Oberfläche.** Wer Klicken will, nimmt Open WebUI.
- **Kein Modelllader.** Wer Modelle verwalten will, nimmt Ollama oder LM Studio.
- **Kein Framework.** Keine Plugins, keine Ketten, keine Multi-Agenten-Orchestrierung.
- **Keine Datei-, Shell- oder SQL-Werkzeuge.** Absicht: ein Agent mit Shell-Rechten, den Fremde
  installieren, ist eine Haftung, kein Feature.
- **Keine Bilder ohne ComfyUI.** Dann erklärt es das — siehe Punkt 2.

## Was noch nicht belegt ist (ehrlich, vor dem Push)

| | Stand |
|---|---|
| ComfyUI-Anbindung | gegen einen nachgebauten Server getestet, **kein echter Render** mit echtem Checkpoint |
| Telegram-Bridge | nie live gegen die Telegram-API gelaufen (eigener BotFather-Token nötig) |
| Windows-Paket | Python muss installiert sein; Embeddable-Zip fehlt noch |
| Mehr als 128k Kontext | Budget rechnet bis 262k, gefahren wurde bis 65k |

Diese Ehrlichkeit ist Teil des Punkts: eine Testversion, die ihre Lücken kennt, kostet weniger
Zeit als eine, die sie versteckt.

---

## GitHub-Beschreibung (eine Zeile, für das Feld „Description")

```
Ein Agent in rund 60 KB, der kein Modell mitbringt: nimmt dein Backend (llama.cpp, Ollama, LM Studio, OpenRouter), rechnet mit dessen Kontextfenster und sagt, was er nicht kann.
```

## GitHub-Topics

```
llm  agent  local-llm  llama-cpp  ollama  lm-studio  openai-compatible  python  cli
no-dependencies  comfyui  self-hosted  german
```

---

## Ankündigungstext, lang (Telegram/Discord/Forum)

> **dotore — ein Agent in rund 60 KB, der kein Modell mitbringt**
>
> Ich habe einen Agenten gebaut, der absichtlich winzig ist: 2 100 Zeilen Python, nur
> Standardbibliothek, kein pip, kein Docker. Er bringt kein Modell mit, sondern nimmt dein
> Backend — llama.cpp, LM Studio, Ollama, vLLM oder eine Cloud-API.
>
> Was ihn von „noch ein Wrapper" unterscheidet:
>
> **Er rechnet mit deinem Kontextfenster.** Ein 8k-Modell bekommt 3 Werkzeuge und 4 Verlaufs-Turns,
> ein 65k-Modell 8 Turns und mehr Gedächtnis, unter 8k gar keine Werkzeuge. Die meisten Agenten
> schicken ein Dutzend Werkzeug-Schemas und zerlegen damit jedes kleine Modell.
>
> **Er sagt Nein, statt zu erfinden.** Frag nach einem Bild ohne ComfyUI: null Tokens, ein Satz,
> der erklärt, was fehlt. Frag nach der Uhrzeit: wird vorab ermittelt statt geraten. Unbekannter
> Preis: steht als „Preis unbekannt" da, nicht als 0,00 €.
>
> **Jeder Turn hat eine Quittung:** `[TURN] 1 Aufruf(e) | 285 in / 2 out | 0.00 ct`.
>
> Erststart: zwei Fragen — lokal oder Cloud, Pfad oder API-Key. Der Key geht in eine eigene Datei
> mit Rechten 600, nie in die Config, nie ins Paket. Umschalten geht mitten im Chat.
>
> Was es nicht ist: keine Oberfläche (dafür Open WebUI), kein Modelllader (dafür Ollama), keine
> Datei- oder Shell-Werkzeuge (Absicht). Bilder nur über eine lokale ComfyUI — die Anbindung ist
> gegen einen nachgebauten Server getestet, einen echten Render habe ich noch nicht gesehen. Die
> Telegram-Bridge ist noch nie live gelaufen. 73 Tests, grün auf Linux und Windows.
>
> Ich suche Leute, die es mit ihrem eigenen Modell testen — besonders mit **kleinen Fenstern
> (4k–16k)**, weil da die Staffelung zählt. Repo: <link>. Fehler bitte als Issue, gern mit der
> `[TURN]`-Zeile dazu.

## Ankündigungstext, kurz (X/Mastodon/Chat)

> dotore: Agent in rund 60 KB, kein Modell im Paket. Nimmt dein llama.cpp/Ollama/LM Studio/OpenRouter,
> staffelt Werkzeuge und Gedächtnis nach dem, was dein Fenster trägt (8k → 3 Tools, 4 Turns), und
> sagt Nein statt zu erfinden (Bildwunsch ohne ComfyUI = 0 Tokens, eine Erklärung). Nur
> Standardbibliothek, 73 Tests, Linux + Windows. Testet es mit euren kleinen Modellen: <link>

---

## Wo es getestet wird — die unangenehme Wahrheit

Ein GitHub-Repo ohne Reichweite wird nicht getestet, egal wie gut es ist. Es gibt genau drei Wege
zu ersten Testern, und keiner davon ist „hochladen und warten":

1. **r/LocalLLaMA** — die Zielgruppe sitzt dort, ist fachlich hart und prüft Behauptungen sofort.
   Der Text oben ist so gebaut, dass er das aushält: jede Zahl ist nachmessbar.
2. **Ollama-/llama.cpp-Discord** — kleinere Reichweite, aber Leute mit 8k-Setups, also genau die,
   bei denen die Fenster-Staffelung zieht.
3. **Direkt an fünf Leute**, die schon ein Modell laufen haben. Langsamste Variante, beste
   Rückmeldung, weil sie Fehler auch melden.

Was nicht funktioniert: „schaut mal" ohne Aufruf, was genau getestet werden soll. Deshalb steht im
Text eine konkrete Bitte — kleine Fenster, Issue mit `[TURN]`-Zeile.
