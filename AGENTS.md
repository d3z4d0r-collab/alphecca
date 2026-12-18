# AGENTS.md — wer hier arbeitet und wie

Dieses Repository wird von einer **Hermes-Cloud-Instanz** gepflegt („alphecca Repo-Pflege",
30-Minuten-Cron auf Issues und Pull Requests). Lokale Hermes-Profile pflegen es **nicht** mehr —
der frühere lokale Pflege-Cron ist abgeschaltet. Wer hier Änderungen macht, hält sich an das, was
unten steht; sonst arbeiten zwei Stellen gegeneinander.

## Zuerst lesen

- **`HANDOVER.md`** — Ist-Stand: Version, Commit, Asset-Hashes, was belegt ist, was offen ist.
  Nach jedem Release aktualisieren. Ein veralteter Stand hier ist schlimmer als keiner, weil der
  nächste Leser ihn für wahr hält.
- **`PFLEGE.md`** — wie das Projekt gebaut, getestet und veröffentlicht wird.
- **`README.md`** — was das Produkt verspricht (und was ausdrücklich nicht).

## Regeln (aus Fehlern gelernt, nicht aus Vorsicht)

1. **Prüfen statt glauben.** Jede Fehlerbehauptung aus einem Issue wird reproduziert, bevor etwas
   geändert wird: Test schreiben, gegen einen echten Server laufen lassen (Testserver nachbauen wie
   in `alphecca/tests/test_comfy.py`) oder die Attrappe aus `test_einbetten.py` benutzen.
   Kein Fix ohne Reproduktion. Keine Antwort „konnte ich nicht nachvollziehen" ohne Messung.
2. **Tests grün, sonst kein Merge.** `python -m unittest discover -s alphecca/tests -t .` muss
   vollständig durchlaufen — auf Windows **und** Linux, weil Plattformunterschiede echte Fehler sind
   (z. B. fest verdrahtete Asset-Namen). Zusätzlich `python -m alphecca.paket --pruefen`.
3. **Ausführung mit sauberer Umgebung.** Ein exportiertes `ALPHECCA_HOME`/`ALPHECCA_BACKENDS`/`ALPHECCA_DB`
   lässt Tests scheitern, die mit dem Code nichts zu tun haben:
   `env -u ALPHECCA_HOME -u ALPHECCA_BACKENDS -u ALPHECCA_DB python -m unittest …`.
4. **Ein Pull Request pro Lauf**, Branch `fix/<issue>-<kurz>`, `Closes #<nummer>` im Text.
   Kein Force-Push, keine Tags verschieben, keine Issues oder Kommentare löschen.
5. **Release-Disziplin.** Notizen nur per `--notes-file` (Backticks in `--notes "…"` führen
   Shell-Kommandos aus). Assets nach dem Upload herunterladen und `sha256sum` gegen den lokalen
   Build prüfen. Kaputte Releases mit `gh release delete <tag> --yes --cleanup-tag` entfernen.
   Größen im Marketing nicht hartkodieren, wenn sie vom Build abhängen.
6. **Nichts Privates ins Paket.** Keine LAN-IP, keine absoluten Benutzerpfade, keine Keys, keine
   Datenbank. `python -m alphecca.paket` prüft das und bricht bei Fund ab.
7. **Kein Modell mitliefern.** Nutzer bringen ihr Backend mit; Embedding-Modelle werden erst auf
   Wunsch geladen. Das ist das Produktversprechen, nicht eine Einstellung.
8. **Keine Features ohne Issue.** Ein bestätigter Nutzerbericht ist mehr wert als ein neues Feature.
9. **Nichts behaupten, was nicht gemessen ist.** ComfyUI ist nur gegen einen nachgebauten Server
   getestet, Telegram nie mit einem echten Bot-Token gelaufen. Solche Sätze gehören in Release-Notizen
   und Issues — nicht ins Werbeversprechen.

## Bericht am Ende eines Laufs

Was gefunden, was bestätigt, was geändert (PR-Nummer), was offen blieb. War nichts Neues dabei:
eine Zeile „nichts zu tun" plus Anzahl offener Issues und Pull Requests.
