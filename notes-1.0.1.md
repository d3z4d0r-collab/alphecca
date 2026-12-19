# alphecca 1.0.1

**Neue Beschreibung, gleicher Code.** Der englische Kopf im README und die Paketbeschreibung bei
PyPI sind neu geschrieben; veraltete Zahlen darin sind ersetzt.

- Kopf: „An agent that fits the context window your model actually has." — Nutzen zuerst, dann die
  Aufzählung (Chat-CLI, Dashboard, Werkzeuge, Gedächtnis, Bilder, Telegram). Der Aufruf zum Testen
  steht deutsch darunter, nicht mehr davor.
- `pyproject`-Beschreibung: „Agent for the LLM you already run (llama.cpp, Ollama, LM Studio):
  stdlib Python only, no bundled model, ~35 tokens of memory per turn."
- Falsche Zahlen raus: `~85 KB` und `2 100 Zeilen Python` (gemessen: rund 260 KB Quelltext,
  5 925 Zeilen ohne Tests), `69 Tests` → **200 Tests**, Beispielausgabe `alphecca-0.4.0.zip`
  (26 Dateien, 43 KB) → `alphecca-1.0.1.zip` (51 Dateien, 149 KB).
- Abschnitt „Stand" zeigte noch `0.5.0`; jetzt `1.0.0`. Die Formulierung „Testversion, keine 1.0"
  ist raus — die Liste der Grenzen bleibt.

**Kein Produktcode geändert** (außer der Versionsnummer). 200 Tests grün.
