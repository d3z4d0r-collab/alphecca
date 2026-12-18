# alphecca 1.0.0

**Neuer Name.** Das Projekt hieß bis 0.13.0 `altair` (PyPI: `altair-agent`). Der alte Name ist
doppelt belastet: 463 PyPI-Pakete tragen „altair" (Vega-Altair dominiert jede Suche), und ein
fremdes Repo mit fast gleichem Namen und Thema steht bei Google direkt daneben. **alphecca**
(α Coronae Borealis) ist ein Sternname wie altair — PyPI-frei, auf GitHub 18 Treffer, kein
Software-Produkt im Web.

**Was sich ändert**

- Paket, Kommando, Modul, Repository: `alphecca` (`pip install alphecca`).
- Daten ziehen automatisch um: alter Datenordner `altair` → `alphecca`, `altair.sqlite` →
  `alphecca.sqlite` (einmalig, beim ersten Start; nichts wird gelöscht).
- Alte Umgebungsvariablen (`ALTAIR_HOME`, `ALTAIR_BACKENDS`, `ALTAIR_TG_TOKEN`, …) gelten weiter,
  solange die neue Form (`ALPHECCA_HOME`, …) nicht gesetzt ist.
- Englischer Kopf im README und englische Paketbeschreibung: PyPI-Suche matcht summary und
  keywords, nicht den deutschen Text; die Keywords sind auf 14 erweitert.

**Code unverändert** gegenüber 0.12.1 (abgesehen von Version und Pfaden). 194 Tests grün,
`paket --pruefen` sauber.
