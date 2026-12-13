**Dateien und Sprache im Dashboard.**

**Dateien:** Textdatei per `+` in die Seitenleiste legen, mit `@datei:name` in den Chat ziehen — der Inhalt geht als Block in den Prompt (6.000 Zeichen pro Datei, 12.000 pro Turn, mit Hinweis wenn gekürzt). Nur Text, max. 2 MB, Dateien liegen im Datenordner. Live getestet: „Was steht in @datei:vertrag.md?" → „Die Kündigungsfrist beträgt 3 Monate zum Monatsende." (350 in / 15 out).

**Whisper:** Mikrofon-Knopf, nimmt auf und schickt an einen OpenAI-kompatiblen Endpunkt. Ohne Eintrag bleibt der Knopf grau und daneben steht das Rezept — kein leerer Platzhalter.

**Geheimtipp, kostenlos: Groq.** `https://api.groq.com/openai/v1` + `whisper-large-v3-turbo` + `"whisper_key": "env:GROQ_API_KEY"`. Live getestet mit demselben Code, den das Dashboard benutzt — Transkript kam zurück. Zwei Dinge, die dabei aufgefallen sind und jetzt im Code stehen: **Groq blockt Python-urllib ohne eigenen User-Agent** (403 „Access denied") und **Fehlerantworten werden im Klartext angezeigt** statt als `HTTPError`.

**TTS:** Vorlese-Knopf an jeder Antwort, sobald `tts_url` gesetzt ist. Bei Groq gibt es Orpheus — aber nur Englisch/Arabisch, max. 200 Zeichen, Modell muss erst in der Konsole freigeschaltet werden. Für deutsche Antworten also lokal.

```json
"sprache": {
  "whisper_url": "https://api.groq.com/openai/v1",
  "whisper_modell": "whisper-large-v3-turbo",
  "whisper_key": "env:GROQ_API_KEY",
  "tts_url": "http://127.0.0.1:8086/v1/audio/speech"
}
```

---

**Drei Wege rein:** `altair.exe` (9,3 MB, unsigniert → SmartScreen) · `pip install git+https://github.com/d3z4d0r-collab/altair` · Zip mit `Dashboard.cmd` / `dashboard.sh`.

**Getestet:** 132 Tests grün auf Python 3.11 und 3.13, Linux und Windows. Datei-Upload, `@datei`-Ersetzung, Whisper-Weiterleitung (Multipart + Bearer + User-Agent) und TTS-Audio laufen in den Tests gegen echte HTTP-Server, nicht gegen Mocks.

**Bekannte Grenzen:** kein PDF (keine Abhängigkeiten), Audio geht bei Groq in die Cloud, Telegram-Bridge nie live gelaufen, ComfyUI nur gegen Nachbau.
