# alphecca 1.1.0

**Gedächtnis: Widersprüche lösen sich auf (Issue #40).** Bisher koexistierten zwei Fakten zum
selben Thema — „ich wohne in Bremen" und danach „ich wohne in Hamburg" standen beide im Block,
und bei 35 Tokens ist das genau der Fehler, den das Budget nicht verkraftet.

**Was neu ist**

- **Slots für Fakten mit genau einem Wert**: `Name`, `Alter`, `Wohnort`, `Beruf`. Fällt ein neuer
  Fakt in denselben Slot, wird der alte `status='ersetzt'`, `ersetzt_durch=<neue id>` — er bleibt
  fürs Audit in der Datenbank, zählt aber nicht mehr zum Gedächtnisblock.
- **Migration automatisch** (`alter table`, wie bei `bereich`): alte Datenbanken bekommen `slot`,
  `status` und `ersetzt_durch`; alles Bestehende gilt als `aktiv`.
- **Ein ersetzter Fakt kann zurückkommen**: sagst du wieder „ich wohne in Bremen", wird er erneut
  aktiv und löst Hamburg ab (die Dublette-Prüfung sieht nur aktive Fakten).
- **Sammlungen bleiben mehrfach**: „gern Pizza" und „gern Pasta" sind kein Widerspruch — die
  Kategorien `Vorliebe`, `Essen/Trinken`, `Hobby` … haben keinen Slot.
- **`alphecca memory list`** zählt aktive Fakten und markiert ersetzte (`(ersetzt durch #12)`);
  das Dashboard zeigt nur aktive.
- **Verdichten per Entscheidungsmodell** (Stufe 2) ist bewusst nicht drin — nur auf Befehl, eigenes
  Issue. „Vergiss das" bleibt hartes Löschen von Notiz **und** Vektor.

**Nicht abgedeckt** (eigenes Issue): Präferenz-Konflikte wie „ich trinke gern Kaffee" →
„ich trinke keinen Kaffee mehr" — andere Kategorie, braucht eine Verneinungs-Regel.

7 neue Tests (Slot-Ersetzung, Kategorie-Präfix vs. freier Text, Rückkehr, Duplikat, Migration);
**207 Tests grün**, Paketprüfung sauber.
