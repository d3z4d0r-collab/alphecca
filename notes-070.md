**Neu: ein Dashboard im Browser.** `altair serve` — Chat mit Quittung pro Turn, Gedächtnis mit Löschknopf, Backend-Status mit Fenster und Budget. Kein Node, kein Flask, kein Build: `http.server` aus der Standardbibliothek, das HTML steckt im Modul und funktioniert deshalb auch in der Exe ohne Beidateien.

```
altair serve              # http://127.0.0.1:8765
altair serve --offen      # Browser geht gleich mit auf
```

Der Server lauscht nur auf `127.0.0.1` und verlangt ein Zufallstoken, das im ausgelieferten HTML steht — ein Agent mit Werkzeugen gehört nicht ungefragt ins Netz. `--host 0.0.0.0` geht, warnt aber.

---

**Drei Wege rein:**

1. **`altair.exe`** (9,3 MB, Python eingebacken) — Doppelklick, dann `altair serve --offen`. Unsigniert: SmartScreen → *Weitere Informationen* → *Trotzdem ausführen*.
2. **`pip install git+https://github.com/d3z4d0r-collab/altair`** — dann `altair setup`, `altair serve`.
3. **Zip** — entpacken, `Start.cmd` / `./start.sh`, dann ebenfalls `serve`.

**Getestet:** 119 Tests grün auf Python 3.11 und 3.13, Linux und Windows, alle vier Kombinationen in der CI. Die Dashboard-Tests laufen gegen einen echten HTTP-Server auf einem freien Port, nicht gegen einen Mock.

**Bitte testen — gesucht sind 12B-Modelle auf 12 GB VRAM.** Fehler als Issue mit der `[TURN]`-Zeile.

**Bekannte Grenzen, ehrlich:** die Telegram-Bridge ist noch nie live gelaufen, ComfyUI nur gegen einen nachgebauten Server getestet, Fakten werden auf Deutsch erkannt, das Dashboard zeigt die aktuelle Unterhaltung und das Gedächtnis — keinen Archivbrowser (alte Chats: `altair chats list`).
