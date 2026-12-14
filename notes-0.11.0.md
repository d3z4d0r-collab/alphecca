Das Dashboard hat bei `altair serve --host 0.0.0.0` sein eigenes Zugangstoken in die Seite geschrieben, die jeder im WLAN ohne Anmeldung abrufen konnte: `GET /` lieferte `200` und im HTML stand `const TOKEN = "…"`. Wer das Token hatte, kam an `/api/status`, an die Chats und an den Lösch-Endpunkt. Nachgemessen auf 0.10.3 gegen `bind 0.0.0.0`, Abruf aus dem LAN: 27 349 B HTML, Token im Klartext, damit `/api/status` → `200`.

Jetzt gilt: bei Bindung nach außen liefert `GET /` nur noch eine Anmeldeseite mit Eingabefeld. Der Token wird per `POST /api/anmelden` geprüft und setzt ein `HttpOnly`-Cookie; erst damit kommt die echte Seite. Programmaufrufe schicken `X-Altair-Token`, das Cookie allein öffnet keine API. Bei `bind 127.0.0.1` bleibt alles wie vorher — auf dem eigenen Rechner ist eine Anmeldung nur lästig.

**Live geprüft:** mit `--host` → `GET /` `401` mit Anmeldefeld, kein Geheimnis im HTML; richtiges Token `200` plus `HttpOnly`-Cookie, falsches Token `401`; Seite mit Cookie `200`, `/api/status` ohne Header weiter `401`; lokal unverändert `200`. Dazu fünf neue Tests — **181 grün** auf Windows (Python 3.13 und 3.14).

**Neu: `altair telegram`.** Die Bridge hatte `telegram.main()` schon, aber keinen Aufruf von außen — jetzt gibt es den Befehl (Token per `--token` oder `ALTAIR_TG_TOKEN`) mit dem Hinweis, dass ein Bot-Token nur einen Poller verträgt: läuft derselbe Bot schon woanders, antwortet der andere.

**Poll-Bremse.** Antwortet Telegram sofort leer statt nach dreißig Sekunden (kaputter Proxy, Attrappe), lief die Schleife heiß und ein echter Bot holte sich ein Ratenlimit. Bei leerer Sofortantwort wird jetzt eine halbe Sekunde gewartet.

**Kleinigkeit, die Zeit kostet:** wer die letzte Zeile aus `backends.json` löscht, bekam nur `'backends' fehlt oder ist leer`. Jetzt steht dort der Weg raus: `Einmal einrichten: altair setup`.

Das Exe und das Zip baut ab jetzt die CI auf `windows-latest` — die Pflege-Instanz läuft Linux und kann kein Windows-Exe bauen. `git push origin v0.11.0` genügt: Tests, Paketprüfung, PyInstaller, Rauchtest (`altair.exe version` muss starten), Prüfung „Version im Code == Tag", dann Release mit beiden Dateien.
