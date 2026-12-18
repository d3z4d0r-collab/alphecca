# altair 0.12.0

**Vision einlösen.** `doctor` und `setup` haben „· Vision" angedroht, seit es die Backend-Erkennung
gibt — aber kein Pfad in altair hat je ein Bild ans Backend geschickt. Wer ein Foto anhängte oder
fragte „was ist auf dem Bild?", bekam eine Textantwort auf eine Textfrage. Das ist jetzt gelöst.

**Bild als Eingabe, auf drei Wegen.**

- CLI: `altair chat cli "@bild:urlaub.jpg Was ist auf dem Bild zu sehen?"` (Pfade mit Leerzeichen in
  Anführungszeichen: `@bild:"mein foto.jpg"`). Ohne Fragetext wird „Was ist auf diesem Bild zu sehen?".
- Dashboard: der 🖼-Knopf neben der Eingabe öffnet die Dateiwahl; das Bild erscheint als
  Vorschau-Chip über dem Feld (mit × zum Wegnehmen) und beim Senden als Miniatur in der eigenen
  Blase. Der Upload landet in `bilder/` im Datenordner — getrennt von `dateien/`, damit die
  Dateiliste darin nicht nach Text sucht.
- Telegram: eine Foto-Nachricht wird über `getFile` in der größten angebotenen Größe geladen; die
  Bildunterschrift wird der Text (fehlt sie, gilt die Standardfrage).

**Was das Bild technisch ist.** `altair/vision.py` (neu, nur Standardbibliothek) erkennt der Typ an
den ersten Bytes — JPEG, PNG, WebP, GIF — statt an der Endung, deckelt bei 6 MB und baut eine
`data:`-URL. `Chat.antworten(..., bild=pfad)` schickt den OpenAI-kompatiblen Content-Array
(`{"type":"text"}` + `{"type":"image_url","image_url":{"url":"data:…"}}`).

**Ehrlich, wenn das Modell es nicht kann.** Meldet das Backend keine Bildmodalität, wird **nicht**
gepostet: ein Satz als Antwort („Dieses Backend meldet keine Bildmodalität…") und `[TURN] 0 Aufruf(e)
| 0 in / 0 out`. Die Erkennung liest jetzt auch `modalities.vision` aus `/props` — llama.cpp meldet
es dort, nicht immer zusätzlich in `/v1/models`.

**Der Verlauf bleibt klein.** In der Datenbank steht nur `[Bild angehängt: urlaub.jpg]`, kein
Base64; das Bild gilt für den Turn, in dem du es schickst. Mit angehängtem Bild gilt die
Bildwunsch-Erkennung nicht — „was ist auf dem Bild" ist keine Bildbestellung.

**PyPI.** `pip install altair-agent` — der Release-Job baut sdist + Wheel, prüft mit `twine check`
und lädt über `pypa/gh-action-pypi-publish` hoch; das Token liegt als Repo-Secret `PYPI_API_TOKEN`,
nicht im Repo. `pyproject.toml` nennt jetzt Homepage/Repository/Issues, das README den
PyPI-Installationsweg (Repo-Install bleibt als Alternative), und das Dashboard-Bild ist auf eine
absolute URL umgestellt, damit es auch auf der PyPI-Seite rendert.

**Geprüft, nicht behauptet.** 194 Tests grün (`python -m unittest discover -s altair/tests -t .`),
`python -m altair.paket --pruefen` sauber. Live gegen ein lokales Gemma-4-26B (llama.cpp, multimodal):
CLI mit Screenshot → „Das Bild zeigt die Benutzeroberfläche eines KI-Chat-Tools namens altair…"
(793 in / 33 out); Dashboard-Upload rotes 64×64-PNG → „Rot"; Dashboard-UI mit Dateiwahl → Chip →
Senden → Miniatur → „Blau". Ohne Bildmodalität: kein POST. Der Telegram-Foto-Weg ist unit-getestet
(Foto-Erkennung, größte Größe), aber nicht gegen einen echten Bot gelaufen — hier ist kein
Bot-Token konfiguriert.
