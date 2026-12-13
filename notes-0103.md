Derselbe Fakt kam auf zwei Wegen herein und wurde **dreimal** gespeichert: einmal als Werkzeugaufruf des Modells („Trinkt morgens gern Kaffee mit Milch."), einmal als Mustertreffer („Essen/Trinken: ich trinke morgens gern Kaffee mit Milch") — und wortgleich sind die nie. Jeder Doppeleintrag kostet bei jedem Turn Tokens und macht den Gedächtnisblock unscharf.

Jetzt: vor dem Speichern wird geprüft, ob eine Aussage in einer vorhandenen steckt (Wortvorrat des kürzeren Textes muss zu mindestens 75 % im anderen aufgehen). „Trinke morgens Kaffee" gegen „Trinke abends Tee" bleibt dabei getrennt — nur ein gemeinsames Wort von drei, also kein Doppel.

**Live geprüft** an deiner Instanz: vorher drei Einträge für eine Aussage, jetzt ein einziger. „Merke dir: ich esse abends gern Nudeln mit Pesto." → **3 → 4 Fakten**, ein Eintrag, eingebettet.

Dazu ein Aufräumen: Löschen gab es nur zweimal inline (CLI und Dashboard), beide taten das Richtige — aber der nächste Aufrufer hätte den Vektor vergessen. Jetzt `gedaechtnis.loeschen()` an einer Stelle, löscht Notiz **und** Vektor (der Vektor ist die Aussage in Zahlenform; ein „vergiss das" darf ihn nicht liegen lassen).

174 Tests grün auf Python 3.11 und 3.13 (Windows) und auf Linux.
