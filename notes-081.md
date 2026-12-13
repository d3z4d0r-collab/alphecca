Kleine Nacharbeit zu 0.8.0: das Dashboard stand beim Öffnen bis zu zwei Sekunden auf „lade Status …", weil der erste Aufbau auch den Embedding-Endpunkt anpingt.

- **Erster Aufbau in 0,10 s statt 2,1 s** (gemessen): schnelle Variante zählt Fakten und Vektoren direkt in der Datenbank, die Endpunkt-Prüfung läuft danach im Hintergrund nach.
- **Status wird zweimal geladen** (sofort und bei `load`), damit ein verschluckter erster Aufruf nicht im Ladezustand hängen bleibt.

Der Rest ist wie 0.8.0: Dateien mit `@datei:name`, Whisper per Mikrofon (Groq als kostenloses Kontingent, live geprüft), TTS-Vorlesen, Gedächtnis mit Löschknopf.

**Getestet:** 132 Tests grün auf Python 3.11 und 3.13, Linux und Windows.
