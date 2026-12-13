**Dein Google-Translate-Tipp ist eingebaut.** `tts_url` verlangt das OpenAI-Schema, Google Translate spricht es nicht — also gibt es jetzt zwei Arten:

```json
"sprache": { "tts_art": "google", "tts_sprache": "de" }
```

Kein Key, keine Anmeldung. Gemessen auf diesem Rechner: **19 KB MP3 in 0,30 s** für einen Satz. Lange Texte werden an Wortgrenzen in Stücke zu ~170 Zeichen geteilt (mehr nimmt der Endpunkt pro Aufruf nicht) und als ein MP3 zurückgegeben. Der Endpunkt ist inoffiziell — wenn Google ihn dichtmacht, bleibt die OpenAI-Art.

**Whisper bleibt dein Groq-Tipp** (kostenloses Kontingent, live geprüft). **TTS: freie Wahl** — Google Translate, ein lokaler Server (Qwen3-TTS, XTTS, Piper) oder Groq-Orpheus (Englisch/Arabisch, 200 Zeichen, Freischaltung nötig). Die technischen Eckdaten stehen im README, die Entscheidung nicht.

---

**Dateien** wie in 0.8.0: `@datei:name` zieht eine Textdatei in den Turn. **Status** wird sofort gezeichnet (0,10 s), die Endpunkt-Prüfung läuft nach.

**Getestet:** 135 Tests grün auf Python 3.11 und 3.13, Linux und Windows. Die Google-Art läuft in den Tests gegen einen Server, der die Stückelung mitschreibt (1 Aufruf für kurzen Text, mehrere für 1.000 Zeichen, alle an Wortgrenzen) — und live gegen Google selbst.
