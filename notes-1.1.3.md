# alphecca 1.1.3 — Fakten verdichten, auf Befehl

**Für Nutzer, deren Gedächtnis gewachsen ist.** Viele Fakten derselben Art standen bisher
nebeneinander im Gedächtnisblock — „Vorliebe: ich mag …" zehnmal untereinander. Neu:

```
alphecca memory verdichten --trocken     # zeigen, was zusammengefasst würde (kein Modellaufruf)
alphecca memory verdichten               # ab 50 aktiven Fakten
alphecca memory verdichten --schwelle 20 # Grenze selbst setzen
alphecca memory verdichten --backend x   # anderes Backend als das eingestellte
```

- **Nur auf Befehl.** Im Routinebetrieb fällt kein Modellaufruf an; unterhalb der Schwelle wird
  nicht einmal ein Aufruf versucht. Ohne eingerichtetes Backend endet der Befehl mit Code 2 und
  sagt, was fehlt — das Gedächtnis bleibt dann unverändert.
- **Eine Zeile je Art, ein Aufruf je Gruppe.** Gruppen mit nur einem Fakt bleiben in Ruhe.
- **Nichts wird gelöscht.** Die Einzelzeilen bekommen `status='ersetzt'` samt `ersetzt_durch`, wie
  beim Widerspruch (1.1.1). Eine leere, zu lange oder wortgleiche Antwort wird verworfen, statt
  echte Fakten zu ersetzen.
- **Nachvollziehbar:** der Trockenlauf zeigt Gruppen und IDs, der echte Lauf quittiert, wie viele
  Gruppen verdichtet wurden und wie viele Aufrufe das gekostet hat.

**Grenze, offen gesagt:** der Weg ist gegen einen **nachgebauten** Server belegt (CLI → HTTP →
Datenbank → Block), nicht gegen ein echtes Sprachmodell. Dass die Kette läuft und nichts verliert,
ist gemessen; wie gut die zusammengefassten Zeilen eines 12B-Modells sind, ist es nicht.

Das schließt Issue #43 ab: Teil 1 (Vorlieben lösen Widersprüche auf) kam mit 1.1.1, Teil 2
(Verdichten) ist diese Fassung.
