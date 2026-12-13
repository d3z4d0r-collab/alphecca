Drei Lücken im Gedächtnis, alle beim Durchprüfen gefunden — nicht beim Lesen des Codes.

**1. Fakten mit Umstandswort fielen durch.** „ich trinke morgens gern Kaffee" wurde nicht erkannt: das Muster wollte das „gern" direkt hinter dem Verb. Genau so redet man aber. Jetzt ist ein Wort dazwischen erlaubt (`morgens`, `abends`, `eigentlich`, `immer`) — und „ich esse abends gern Nudeln mit Pesto" wird auch erkannt.

**2. Vektoren verschiedener Modelle wurden verglichen.** `kosinus()` nimmt über `zip()` stillschweigend die kürzere Liste. Nach einem Wechsel von `bge-small` (384 Dim.) auf `qwen3` (1024 Dim.) hätte altair also 384 Zahlen gegen die ersten 384 von 1024 gelegt — ohne Fehler, mit Unsinn als Ergebnis. Jetzt werden Vektoren anderer Länge ignoriert.

**3. Ein Modellwechsel heilte sich nicht.** `nachruestern` bettete nur Notizen **ohne** Vektor ein; veraltete Vektoren blieben für immer falsch. Jetzt werden auch die mit fremdem Modellnamen neu eingebettet (begrenzt auf 60 pro Aufruf, damit der Start schnell bleibt).

**Dazu aufgeräumt:** Löschen gab es nur zweimal inline (CLI und Dashboard). Beide taten das Richtige, aber der nächste Aufrufer hätte den Vektor vergessen. Jetzt `gedaechtnis.loeschen()` an einer Stelle — löscht Notiz **und** Vektor.

**Geprüft** in einem eigenen Datenordner gegen den laufenden Embedding-Server, 20 Prüfungen, alle grün:

| Prüfung | Ergebnis |
|---|---|
| 8 Sätze: 5 Fakten erkannt, 3 Gerede nicht | ✓ |
| global gilt in jedem Chat, Chat-Notiz nur dort | ✓ |
| Stichwort-Treffer landet im Block | ✓ |
| semantischer Treffer ohne gemeinsames Wort („Wie heiße ich?" → D3ZZ) | ✓ |
| „Wie spät ist es in Tokio?" → kein Gedächtnisblock | ✓ |
| fehlende Notiz wird nachträglich eingebettet | ✓ |
| Deckel 600 Zeichen hält (555 Zeichen), Deckel 0 liefert nichts | ✓ |
| Löschen nimmt den Vektor mit (34 → 33) | ✓ |
| neuer Prozess findet die Fakten wieder (33 Notizen, 33 Vektoren) | ✓ |

171 Tests grün auf Python 3.11 und 3.13 (Windows) und auf Linux.
