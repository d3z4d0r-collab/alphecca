**Zwei Klicks statt Tippen.**

Im Zip liegt jetzt `Dashboard.cmd` (Windows) bzw. `dashboard.sh` (Linux): Doppelklick → Browser geht auf, Dashboard läuft. Dazu ein neues `altair`-Verhalten ohne Argumente: nach dem Einrichten zeigt es die vier sinnvollen nächsten Schritte statt der Optionsliste — vorher kam `FEHLER: kein Text`, was ein Doppelklick auf die Exe als Erstes zu sehen bekam.

```
altair                    # Assistent beim ersten Mal, danach die Kurzanleitung
altair serve --offen      # Dashboard im Browser (Chat, Gedächtnis, Status)
```

---

**Drei Wege rein:**

1. **`altair.exe`** (9,3 MB, Python eingebacken) — Doppelklick, dann `altair serve --offen`. Unsigniert: SmartScreen → *Weitere Informationen* → *Trotzdem ausführen*.
2. **`pip install git+https://github.com/d3z4d0r-collab/altair`** — dann `altair setup`.
3. **Zip** — entpacken, `Dashboard.cmd` (Windows) oder `./dashboard.sh` (Linux).

**Getestet:** 120 Tests grün auf Python 3.11 und 3.13, Linux und Windows. Die Exe ohne Argumente wurde gestartet, die Ausgabe ist die Kurzanleitung.

**Bitte testen — gesucht sind 12B-Modelle auf 12 GB VRAM.** Fehler als Issue mit der `[TURN]`-Zeile.

**Bekannte Grenzen, ehrlich:** die Telegram-Bridge ist noch nie live gelaufen, ComfyUI nur gegen einen nachgebauten Server getestet, Fakten werden auf Deutsch erkannt, das Dashboard zeigt die aktuelle Unterhaltung und das Gedächtnis — keinen Archivbrowser (alte Chats: `altair chats list`).
