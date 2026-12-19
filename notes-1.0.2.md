# alphecca 1.0.2

**Beispieldaten neutralisiert.** README, `ANKUENDIGUNG.md`, ein Code-Kommentar und die
Test-Fixtures zeigten persönliche Platzhalter (Name, Stadt, Familienangabe). Ersetzt durch
neutrale Beispiele: `Alex`, `Bremen`, „Kochen am Wochenende".

- `alphecca/gedaechtnis.py`: Kommentarbeispiele „ich heiße Alex" / „wohne in Bremen".
- Tests (`test_gedaechtnis`, `test_vektoren`, `test_cli`): Fixtures auf Alex/Bremen umgestellt,
  Assertions unverändert.
- README-Tabelle „Gemessenes Verhalten" und `ANKUENDIGUNG.md`: Bremen statt der Stadt, „Kochen am
  Wochenende" statt der Familienangabe.
- `pyproject`-`authors` bleibt `D3ZZ` — das ist die Autorenzeile, keine Nutzerdaten.

**Kein Verhaltensänderung** außer der Versionsnummer. 200 Tests grün.
