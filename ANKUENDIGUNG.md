# Ankündigung — was alphecca ist, womit es punktet, was es nicht ist

Alles hier ist belegbar. Die Zahlen stammen aus dem Repository (73 Tests, ~2 100 Zeilen Quellcode,
77 KB Zip aus 35 Dateien, 16 Module) und aus echten Läufen gegen ein Gemma-Backend auf zwei RX 6700 XT.

---

## In einem Satz

> **Ein Agent in rund 85 KB, der kein Modell mitbringt: er nimmt dein Backend, merkt sich
> Fakten über dich mit Vektoren auf deiner eigenen Maschine, geht sparsam mit Tokens um — und
> sagt, was er nicht kann.**

## Womit es punktet (und warum das für Leute zählt, die schon ein Modell fahren)

**1. Es erinnert sich — mit Vektoren, ohne Cloud.**
Fakten werden im Gespräch erkannt („ich heiße …", „ich esse gern …") und als Embedding abgelegt.
Gerechnet wird auf **deiner** Maschine: llama.cpp, LM Studio, Ollama und OpenRouter bieten alle
`/v1/embeddings`. Kein Honcho-Konto, kein Cloud-Abo, keine Datenübertragung an Dritte. Abgerufen
wird hybrid: Stichwörter zuerst (billig und exakt), dann semantisch für alles, was anders
formuliert ist.

Gemessen an qwen3-embed-0.6b und einem Gemma-4-26B, beide lokal:

| Frage | gefunden | Weg |
|---|---|---|
| „Was esse ich gern?" | Ananas auf Pizza | Stichwort + Vektor |
| „In welcher Stadt lebe ich?" | Kassel | **nur Vektor** (kein gemeinsames Wort) |
| „Womit beschäftige ich mich gern?" | Schach mit meinem Sohn | **nur Vektor** |
| „Erklär mir Bitcoins" | nichts | — |

Die Schwelle ist gemessen, nicht geraten: ohne Query-Instruktion überlappen Treffer (ab 0,367) und
Rauschen (bis 0,463) — jede feste Zahl wäre Willkür. Mit der Qwen3-Instruktion trennt es sauber
(Rauschen ≤ 0,342, Treffer ab 0,378), deshalb steht sie bei 0,36 im Code.

**2. Es geht sparsam mit Tokens um — damit es nicht nach vier Turns endet.**
Der Gedächtnisblock kostet rund **35 Tokens pro Turn** statt eines Profil-Prompts mit 2 000.
Werkzeuge, Verlauf und Gedächtnis wachsen mit dem Fenster: unter 8k keine Werkzeuge, 8k → 3
Werkzeuge und 4 Turns, 65k → 8 Turns und mehr Platz. Gemessen nach 30 Turns Rauschen: Verlauf auf
8 Zeilen gekürzt, die Fakten weiterhin abrufbar. Ein echter Turn gegen ein 26B-Modell:
`[TURN] 1 Aufruf | 322 in / 6 out`.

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
| Fakten nur auf Deutsch | Muster für deutsche Aussagen; englische Sätze werden nicht erkannt |
| Embedding-Qualität | mit qwen3-embed-0.6b gemessen; andere Modelle brauchen eine andere `schwelle` |

Diese Ehrlichkeit ist Teil des Punkts: eine Testversion, die ihre Lücken kennt, kostet weniger
Zeit als eine, die sie versteckt.

---

## GitHub-Beschreibung (eine Zeile, für das Feld „Description")

```
Ein Agent in rund 85 KB, der kein Modell mitbringt: nimmt dein Backend (llama.cpp, Ollama, LM Studio, OpenRouter), rechnet mit dessen Kontextfenster und sagt, was er nicht kann.
```

## GitHub-Topics

```
llm  agent  local-llm  llama-cpp  ollama  lm-studio  openai-compatible  python  cli
no-dependencies  comfyui  self-hosted  german
```

---

## Ankündigungstext, lang (Telegram/Discord/Forum)

> **alphecca — ein Agent in rund 85 KB, der kein Modell mitbringt**
>
> Ich habe einen Agenten gebaut, der absichtlich winzig ist: 2 100 Zeilen Python, nur
> Standardbibliothek, kein pip, kein Docker. Er bringt kein Modell mit, sondern nimmt dein
> Backend — llama.cpp, LM Studio, Ollama, vLLM oder eine Cloud-API.
>
> Was ihn von „noch ein Wrapper" unterscheidet:
>
> **Er erinnert sich — mit Vektoren, auf deiner Maschine.** „Ich heiße D3ZZ, wohne in Kassel, esse
> gern Ananas auf Pizza" → drei Fakten, eingebettet über `/v1/embeddings` deines eigenen Backends.
> Danach findet „In welcher Stadt lebe ich?" die Antwort, obwohl kein Wort übereinstimmt. Kein
> Cloud-Dienst, kein Abo. Ohne Embedding-Endpunkt arbeitet es mit Stichwörtern und sagt das auch.
>
> **Er ist sparsam genug, dass es nicht nach vier Turns endet.** Der Gedächtnisblock kostet rund
> 35 Tokens pro Turn statt 2 000; Werkzeuge und Verlauf wachsen mit dem Fenster (8k → 3 Werkzeuge,
> 4 Turns; 65k → 8 Turns; unter 8k gar keine Werkzeuge). Nach 30 Turns ist der Verlauf gekürzt,
> die Fakten sind noch da.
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

> alphecca: Agent in rund 85 KB, kein Modell im Paket. Nimmt dein llama.cpp/Ollama/LM Studio/
> OpenRouter, merkt sich Fakten mit Vektoren auf deiner eigenen Maschine (≈35 Tokens pro Turn statt
> 2 000), staffelt Werkzeuge und Verlauf nach dem Fenster (8k → 3 Tools, 4 Turns) und sagt Nein
> statt zu erfinden (Bildwunsch ohne ComfyUI = 0 Tokens, eine Erklärung). Nur Standardbibliothek,
> Linux + Windows. Testet es mit euren kleinen Modellen: <link>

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
