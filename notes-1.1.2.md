# alphecca 1.1.2

**`doctor` zeigt die Plattform auch dann, wenn noch kein Backend eingerichtet ist (Issue #56).**
Der Befehl ist für den Fall „läuft nicht" gedacht — und in genau dem Zustand, in dem man ihn
aufruft (frisch installiert, `backends.json` kaputt oder leer), kam bisher nur eine Zeile:

```
FEHLER: backends.json fehlt. Einmal einrichten:
  alphecca setup      (oder: python -m alphecca.setup)
```

Keine `[PLATTFORM]`, keine `[DATEN]`-Zeile, kein Datenordner — obwohl `PFLEGE.md` genau diese
Angaben in einer Fehlermeldung verlangt und `README.md` die Ausgabe so dokumentiert.

**Was neu ist**

- **Diagnose vor der Konfigurationsprüfung.** `doctor` druckt System, Python, Konsolen-Kodierung,
  tzdata, Datenordner und den Gedächtnis-Stand auch ohne lesbare `backends.json`; der Registry-Fehler
  steht darunter statt an ihrer Stelle. Ursache war eine Zeile vor dem `try`: `registry.alle()` flog
  am `except` in `doctor.main` vorbei bis `cli.main`, das nur `FEHLER: …` kennt.
- **`--json` bleibt JSON.** Im Fehlerfall kommt derselbe Bericht mit zusätzlichem `fehler`-Feld
  heraus, statt Fließtext auf stdout — ein Verbraucher (Erststart-UI) kann ihn wieder lesen.
- **Rückgabewert unverändert 1** bei fehlender oder kaputter Registry; der konfigurierte Fall
  verhält sich wie bisher (`… geprüft, … nicht erreichbar`, Exit 0).
- **Grenze:** geprüft wird nur die Diagnose-Ausgabe. Ein echter Erststart auf Windows ist weiterhin
  nicht Teil der CI — die Tests laufen dort, aber ohne Backend und ohne Browser.

Neu: 1 Test (`test_doctor_zeigt_das_system_auch_ohne_backend`, vor dem Fix rot). Testzahl und
Paketprüfung stehen im CI-Lauf dieses Tags; die Zahlen im README stammen von diesem Lauf.
