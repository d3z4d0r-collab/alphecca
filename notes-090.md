**Erststart direkt im Chat.**

Ohne Backend ist die erste Nachricht im Dashboard die Frage — und die Antwort wird in den Chat getippt. Keine Datei, kein Formular, kein Terminal:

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

Live geprüft: Adresse ohne `http://` wird ergänzt, `/models` gelesen, ein Chat-Modell gewählt (Whisper/TTS/Embedding fliegen raus), nächster Turn läuft. Keys werden am Präfix erkannt (`gsk_` → Groq, `sk-or-` → OpenRouter, `sk-` → OpenAI) und landen in `keys.json` (Rechte 600), in `backends.json` steht nur ein Verweis.

**Wenn das automatische Auslesen nichts bringt**, gibt es drei Wege: er fragt nach dem Modellnamen, du schreibst alles in eine Zeile (`<adresse> <modell>` oder `<key> <modell>`), oder du nimmst das ✎-Formular.

**✎ Einstellungen in der Seitenleiste:** Backend-Adresse, Modell, Key, Whisper-Adresse, TTS (eigener Server oder Google Translate), Stimme. Speichern schreibt `backends.json` atomar, der Status aktualisiert sich sofort. Keys kommen **nie im Klartext zurück** — steht einer drin, heißt das Feld „gesetzt — leer lassen zum Behalten".

---

**Getestet:** 151 Tests grün auf Python 3.11 und 3.13, Linux und Windows. Die Erststart-Wege laufen in den Tests gegen einen echten HTTP-Server (Adresse, Adresse ohne Schema, Key, unbrauchbare Eingabe, Nachfrage nach dem Modell) — und live gegen das 26B auf dem Rig.

**Nebenbei gefunden:** der Paket-Test schlug an, weil in den neuen Testdaten und Beispielen eine echte LAN-IP stand. Jetzt Dokumentationsadressen (`192.0.2.x`).
