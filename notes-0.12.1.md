# altair 0.12.1

**Ein Bild, das auch auf PyPI ankommt.** Die README zeigt als erstes den Dashboard-Screenshot —
0.12.0 hatte dort noch einen relativen Pfad (`docs/dashboard.png`). Auf GitHub rendert der, auf
PyPI nicht: der Paket-Index löst Bildpfade nicht relativ zum Repository auf, dort blieb ein
kaputtes Bild an der Spitze der Projektseite. Der Verweis ist jetzt die absolute URL auf
`raw.githubusercontent.com` (Branch `master`), die auf beiden Seiten funktioniert.

**Sonst nichts.** Kein Produktcode geändert; die Bild-Eingabe aus 0.12.0 bleibt wie sie ist.
194 Tests grün, `paket --pruefen` sauber.

**Belegt:** `GET https://pypi.org/pypi/altair-agent/json` → `info.description` enthält nach
diesem Release die absolute Bild-URL; `pip install altair-agent` in einer frischen venv meldet
`altair 0.12.1`.
