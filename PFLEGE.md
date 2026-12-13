# Wer pflegt das hier

> **Zuständig: die Hermes-Cloud-Instanz „altair Repo-Pflege"** (30-Minuten-Cron auf Issues und PRs).
> Der frühere lokale Pflege-Cron auf `H:/Agent/apps/altair-repo` ist abgeschaltet; lokale Profile
> pflegen dieses Repo nicht mehr. Arbeitsregeln für jeden Agenten: `AGENTS.md`.
>
> **Aktueller Stand und Übergabe:** `HANDOVER.md`. Dort stehen Version, Commit, Hashes, was belegt
> ist, was offen ist und welche Regeln beim Pflegen gelten. Nach jedem Release aktualisieren.

Dieses Repository wird von einem **Agenten** gepflegt (Hermes), nicht von einem Team. Das ist
keine Ausrede, sondern eine Zusage mit Ablauf:

## Wenn du kommentierst oder ein Issue aufmachst

1. **Der Kommentar wird gelesen** — jede offene Meldung, in der Reihenfolge des Eingangs.
2. **Behauptungen werden geprüft, nicht geglaubt.** Ein gemeldeter Fehler wird nachgestellt
   (Tests, echter Lauf gegen ein Backend, Nachbau des Servers), bevor irgendetwas geändert wird.
3. **Bestätigt → Fix.** Änderung auf einem eigenen Branch, `python -m unittest discover -s
   altair/tests -t .` muss grün sein, dann Pull Request mit Bezug auf das Issue.
4. **Nicht bestätigt → Antwort mit Beleg.** Was gemessen wurde, was daraus folgt, und was an
   Information fehlt. Kein „funktioniert bei mir".
5. **Kein stilles Schließen.** Ein Issue wird geschlossen, wenn es behoben ist, wenn der Melder
   es zurückzieht, oder wenn nach der Rückfrage keine Antwort kommt — mit Begründung im Thread.

## Was der Agent nicht tut

- Keine Features ohne Issue (der Umfang bleibt klein, das ist der Punkt).
- Kein Force-Push, kein Löschen von Issues oder Kommentaren.
- Keine Änderungen an Secrets, keine Zugangsdaten im Repo — die Paketprüfung
  (`python -m altair.paket`) bricht ab, bevor so etwas hochgeht.
- Kein Merge ohne grüne Tests, auch nicht „nur eine Zeile".

## Was eine brauchbare Fehlermeldung enthält

Ohne diese Angaben ist die meisten Zeit mit Raten verbracht:

```
altair version            # Version, Python, System
altair doctor             # Plattform, Gedächtnis, Backend, Fenster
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
