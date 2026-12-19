# alphecca 1.1.1

**Gedächtnis: Präferenz-Widersprüche lösen sich auf (Issue #43).** Nach 1.1.0 lösten `Name`,
`Alter`, `Wohnort` und `Beruf` Widersprüche auf — Präferenzen nicht: „ich trinke gern Kaffee" und
danach „ich trinke keinen Kaffee mehr" standen beide im Block. Bei 35 Tokens Budget ist das genau
der Fehler, den das Budget nicht verkraftet.

**Was neu ist**

- **Präferenz-Gegenstand statt Stichwort.** `gedaechtnis.praeferenz()` zieht Gegenstand und Aussage
  aus „ich trinke gern Kaffee", „ich trinke keinen Kaffee mehr" oder „ich mag Kaffee nicht" —
  Verb, Umstandswort („morgens"), Verneinung und Füllwörter zählen nicht zum Gegenstand. Verglichen
  wird als Menge, damit „Kaffee mit Milch" den Gegenstand „Kaffee" trifft (Teilmenge).
- **Umgekehrte Aussage zum selben Gegenstand** ⇒ der alte Fakt wird `status='ersetzt'`,
  `ersetzt_durch=<neue id>` (kein `DELETE`, das Audit bleibt) und steht nicht mehr im Block.
- **Gleiche Aussage bleibt Duplikat** — „ich mag Kaffee" nach „ich trinke gern Kaffee" legt keine
  zweite Zeile an.
- **Sammlungen bleiben Sammlungen**: „gern Kaffee" und „gern Tee" stehen weiter beide im Block.
  Präferenzen bekommen keinen funktionalen Slot — das `slot`-Feld bleibt `NULL`.
- **Das `Gewohnheit`-Muster nimmt den Gegenstand mit.** „ich trinke keinen Kaffee mehr" hieß vorher
  „ich trinke keinen" (der Gegenstand fiel weg, damit war der Fakt wertlos); „ich rauche nicht"
  wird weiter erkannt, „ich esse kein Fleisch" fällt jetzt auch darunter.
- **`alphecca memory list`** zeigt den ersetzten Fakt weiterhin mit `(ersetzt durch #N)`.

**Grenze, ehrlich benannt.** Erkannt wird die Menge der Inhaltswörter, nicht die Bedeutung: „gern
Kaffee" und „keinen Kaffee mehr mit Milch" treffen sich (Teilmenge), „gern Ananas auf Pizza" und
„kein Zucker" nicht. Und das Verdichten mehrerer Fakten zu einem Slot per Modell (Stufe 2 in #43)
ist **nicht** dabei — das kostet Tokens pro Turn, braucht ein Backend und läuft nur auf Befehl.

7 neue Tests (Widerspruch, Gegenstand über Formulierungen, Kategorie-Präfix, Sammlung, Duplikat,
Gegenstand im `Gewohnheit`-Fakt, Wohnort-Slot unverändert); **214 Tests grün**, Paketprüfung sauber.
