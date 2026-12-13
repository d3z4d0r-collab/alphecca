**Die Eingabe war da — nur nicht sichtbar.** Im schmalen Fenster (Vorschau-Pane, halbierter Bildschirm) nahm die Seitenleiste feste 320 px, dann blieben dem Textfeld bei 613 px Fensterbreite **77 px**, und darunter noch weniger. Bei 430 px war es praktisch weg.

Jetzt:

- Seitenleiste `clamp(220px, 26vw, 320px)` statt fix 320 px.
- Unter 820 px Breite rutscht sie **nach oben** (max. 38 % Höhe, scrollbar) und der Chat bekommt die volle Breite.
- Unter 520 px schrumpfen Mikrofon- und Senden-Knopf, das Textfeld behält `min-width:0` und den Rest der Zeile.
- `main` und `#verlauf` haben `min-height:0` — das Eingabefeld wird nicht mehr aus dem Fenster geschoben.

Gemessen nach dem Umbau: 613 px → Feld 306 px breit (vorher 77), 430 px → 164 px, 840 px → 456 px, in allen drei Größen vollständig sichtbar.

**Getestet:** 152 Tests grün auf Python 3.11 und 3.13. Der neue Test prüft, dass die Regel für schmale Fenster im ausgelieferten HTML steht — damit das nicht wieder verschwindet.
