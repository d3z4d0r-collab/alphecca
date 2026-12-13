## Vektoren ohne Vorarbeit: Modell auf Knopfdruck

Bisher brauchte das semantische Gedächtnis einen Embedding-Endpunkt, den man selbst betreiben musste. Jetzt holt altair das Modell selbst — und entscheidet mit dir, wo es rechnet.

```
altair einbetten                    # Qwen3-Embedding, CPU
altair einbetten --gpu              # über Vulkan auf die Grafikkarte
altair einbetten --modell bge-small # 37 MB statt 639 MB
altair einbetten --status / --stop
```

Im Dashboard gibt es dieselbe Wahl als Karte **Vektoren**: Modell, Gerät, „Laden & starten", Fortschritt in MB, Status mit Port und Dimensionen.

**Was geladen wird** (nichts davon ist im Paket):

| Teil | Größe | Quelle |
|---|---|---|
| `llama-server` CPU | 25,7 MB | llama.cpp-Release (neuestes mit passendem Asset — die „latest"-Release ist nur ein Zeiger) |
| `llama-server` Vulkan | 39,0 MB | dito |
| `qwen3-0.6b` GGUF (Standard) | 639 MB | HuggingFace, mehrsprachig, 1024 Dim. |
| `bge-small` GGUF | 36,8 MB | HuggingFace, englisch, 384 Dim. |

Alles landet in `<Datenordner>/modelle/`. Der Server wird abgekoppelt gestartet und überlebt das Ende von `altair einbetten`.

**Gemessen, nicht geschätzt** (CPU, dieser Rechner):

| | Dimensionen | 4 Texte | Trefferquote |
|---|---|---|---|
| `qwen3-0.6b` | 1024 | 254 ms | „Wann kann ich den Mietvertrag kündigen?" → richtiger Fakt **0,729**, Kaffee-Satz 0,13 |
| `bge-small` | 384 | 27 ms | deutscher Vertrag vs. Kaffee: 0,596 gegen 0,525 — trennt kaum |

Deshalb ist mehrsprachig der Standard und `bge-small` das Angebot für „klein und englisch".

**Nebenbei behoben:** die Größenprüfung beim Download verglich gegen eine geschätzte Megabyte-Zahl und verwarf deshalb einen vollständigen Download (36.806.944 Bytes gegen „36,8 MB" — 5 % daneben). Geprüft wird jetzt gegen die Content-Length des Servers, GGUF-Dateien zusätzlich an ihrer Kopfzeile.

**Getestet:** 164 Tests grün auf Python 3.11 und 3.13 (Windows) und auf Linux. Die Download-Tests laufen gegen einen lokalen Server mit einem Attrappen-Zip und einer Datei mit GGUF-Kopfzeile — kein Test geht ins Netz. Zusätzlich live geprüft: der fertige `altair.exe` lädt Paket und Modell, startet den Server, prüft 384 Dimensionen in 24 ms und trägt sich in `backends.json` ein.

**Ehrlich:** die Vulkan-Variante (`--gpu`) ist gebaut, aber auf diesem Rechner nicht live gemessen — nur der CPU-Weg ist belegt. Und PyInstaller meldet beim Exe-Aufruf gelegentlich `Failed to remove temporary directory`; das Verzeichnis ist Sekunden später löschbar, es ist ein Rennen beim Beenden und kein Datenverlust.
