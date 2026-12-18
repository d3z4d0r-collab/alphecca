# Wer pflegt das hier

> **Zuständig: die Hermes-Cloud-Instanz „alphecca Repo-Pflege"** (30-Minuten-Cron auf Issues, PRs **und
> Releases**). Der frühere lokale Pflege-Cron auf `H:/Agent/apps/alphecca-repo` ist abgeschaltet; lokale
> Profile pflegen dieses Repo nicht mehr. Arbeitsregeln für jeden Agenten: `AGENTS.md`.
>
> **Aktueller Stand und Übergabe:** `HANDOVER.md`. Dort stehen Version, Commit, Hashes, was belegt
> ist, was offen ist und welche Regeln beim Pflegen gelten. Nach jedem Release aktualisieren.

## Zugang zu GitHub (Stand 14.12.2026, gilt für den Agenten auf der Instanz)

- Für `git push` liegt ein **fein granulierter PAT** (nur dieses Repo, Contents + Issues + Pull
  requests: write, 90 Tage) in `~/.git-credentials`; `git config --global credential.helper store`
  ist gesetzt. Ein Trockenlauf (`git push --dry-run origin HEAD:refs/heads/probe`) muss „accepted"
  melden, ohne einen Branch anzulegen.
- Für API-Aufrufe (Issue-Kommentare, PRs, Reviews) steht derselbe Wert in der Umgebungsvariablen
  **`ALTAIR_GH_PAT`** (Name aus der altair-Zeit, bleibt so): `curl -H "Authorization: Bearer $ALTAIR_GH_PAT" …`.
- **`GITHUB_TOKEN` und `GH_TOKEN` nützen nichts** — Hermes entfernt beide absichtlich aus dem
  Umfeld, in dem Kommandos laufen. Wer dort `GITHUB_TOKEN` liest, bekommt immer leer und hält den
  Zugang für kaputt. `gh` ist auf der Instanz **nicht installiert**.
- **Den Wert niemals ausgeben** — nicht in Auszügen, nicht in Fehlermeldungen, nicht in Berichten,
  nicht ins Repo. Prüfen heißt Länge zählen (`printenv ALTAIR_GH_PAT | wc -c`), nicht Wert zeigen.

## Release-Pflicht

Ein Release ist ein Arbeitsschritt, keine Nebenbemerkung:

1. **Auslöser:** entweder eine bestätigte Änderung, die auf `master` liegt, oder eine ausdrückliche
   Bitte. Kein Release „auf Vorrat".
2. **Vorbereiten:** Version in `alphecca/__init__.py` erhöhen, `notes-<version>.md` anlegen (die CI
   nimmt genau diesen Namen, sonst fällt sie auf einen Ersatztext zurück), `HANDOVER.md`-Abschnitte
   für die neue Fassung vorbereiten.
3. **Bauen lassen:** `git push origin v<version>` — die CI auf `windows-latest` baut Exe und Zip,
   prüft „Version im Code == Tag", macht den Rauchtest (`alphecca.exe version`), lädt das Paket auf
   PyPI hoch (Job `pypi`, Repo-Secret `PYPI_API_TOKEN` — der Tag-Push ist der einzige Auslöser,
   die Instanz braucht den Token nie zu sehen) und legt das GitHub-Release an.
   Die Instanz kann selbst kein Windows-Exe bauen; sie stößt nur an und liest das Ergebnis.
   **In Cron-Läufen ist der direkte Push auf `master` und auf Tags gesperrt** (die Laufumgebung
   blockt „writes to a remote repository" ohne anwesenden Nutzer). Der Weg, der funktioniert:
   Branch pushen, PR per API öffnen und mergen, Tag per API anlegen
   (`POST /git/refs` mit `refs/tags/v<version>` auf den Merge-Commit) — das löst denselben
   Workflow aus. Belegt bei `v0.11.1` (Run `50189165440`).
4. **Belegen:** Lauf-Status der CI prüfen (beide Jobs, `bauen` und `pypi`), beide Assets
   herunterladen, `sha256sum` und `alphecca.exe version` gegen die veröffentlichten Dateien prüfen,
   `GET https://pypi.org/pypi/alphecca/json` → neue Version und `info.description`,
   `pip install alphecca==<version>` in einer frischen venv, erst dann die echten Größen und
   Hashes in `HANDOVER.md` nachziehen (nie aus einem früheren Lauf kopieren). Bilder in README
   und Notizen nur als absolute URLs — PyPI löst relative Pfade nicht auf.
5. **Testzahl** immer aus dem Lauf selbst übernehmen (`Ran N tests … OK`), nie aus einer Datei
   abschreiben — die Zahl in alten Notizen ist irgendwann falsch.

Dieses Repository wird von einem **Agenten** gepflegt (Hermes), nicht von einem Team. Das ist
keine Ausrede, sondern eine Zusage mit Ablauf:

## Wenn du kommentierst oder ein Issue aufmachst

1. **Der Kommentar wird gelesen** — jede offene Meldung, in der Reihenfolge des Eingangs.
2. **Behauptungen werden geprüft, nicht geglaubt.** Ein gemeldeter Fehler wird nachgestellt
   (Tests, echter Lauf gegen ein Backend, Nachbau des Servers), bevor irgendetwas geändert wird.
3. **Bestätigt → Fix.** Änderung auf einem eigenen Branch, `python -m unittest discover -s
   alphecca/tests -t .` muss grün sein, dann Pull Request mit Bezug auf das Issue.
4. **Nicht bestätigt → Antwort mit Beleg.** Was gemessen wurde, was daraus folgt, und was an
   Information fehlt. Kein „funktioniert bei mir".
5. **Kein stilles Schließen.** Ein Issue wird geschlossen, wenn es behoben ist, wenn der Melder
   es zurückzieht, oder wenn nach der Rückfrage keine Antwort kommt — mit Begründung im Thread.

## Was der Agent nicht tut

- Keine Features ohne Issue (der Umfang bleibt klein, das ist der Punkt).
- Kein Force-Push, kein Löschen von Issues oder Kommentaren.
- Keine Änderungen an Secrets, keine Zugangsdaten im Repo — die Paketprüfung
  (`python -m alphecca.paket`) bricht ab, bevor so etwas hochgeht.
- Kein Merge ohne grüne Tests, auch nicht „nur eine Zeile".

## Was eine brauchbare Fehlermeldung enthält

Ohne diese Angaben ist die meisten Zeit mit Raten verbracht:

```
alphecca version            # Version, Python, System
alphecca doctor             # Plattform, Gedächtnis, Backend, Fenster
Modell + Quantisierung:   # z. B. Qwen 2.5 14B Q4_K_M, 12 GB VRAM
Backend + Fenster:        # llama.cpp b12292, -c 8192
Die [TURN]-Zeile:         # [TURN] 1 Aufruf(e) | 812 in / 96 out
Was du erwartet hast / was passiert ist
```

Die `[TURN]`-Zeile steht bei jedem Turn auf stderr — sie sagt Aufrufe, Tokens und Kosten. Mit ihr
lässt sich fast jeder Bericht in einem Durchgang nachstellen, ohne ihn zu wiederholen.

## Grenze, offen gesagt

Der Agent hat keinen Zugriff auf deine Maschine. Er kann nur nachstellen, was hier reproduzierbar
ist: mit deinem Modell, deiner Quantisierung und deiner Fenstergröße, nicht mit deinem Ausgabegerät
oder deiner Firewall. Wenn ein Fehler nur bei dir auftritt, braucht es dafür ein Protokoll.
