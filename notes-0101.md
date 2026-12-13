**Ein Fehler im Kern des Features:** ein Wechsel von CPU auf GPU hätte den laufenden CPU-Server einfach weiterbenutzt — `altair einbetten --gpu` hätte „gpu" gemeldet, während weiter die CPU rechnet. Ursache: die Prüfung „läuft schon" verglich nur das Modell, nicht das Gerät. Jetzt müssen **Modell und Gerät** passen, sonst wird gestoppt und neu gestartet. Zwei Tests halten das fest (Gerätewechsel startet neu, gleiches Gerät bleibt stehen).

**Der GPU-Weg ist damit nicht mehr unbelegt.** Gleiches Modell, gleiche Texte, gleiche Maschine:

| | 4 Texte | pro Text |
|---|---|---|
| Vulkan-Build, `-ngl 99` | **46 ms** | ~11 ms |
| CPU-Build, `-ngl 0` | 223 ms | ~56 ms |

Faktor 4,8. Gegenprobe über die geladenen Bibliotheken: der GPU-Server hat `ggml-vulkan.dll` **und** `vulkan-1.dll` im Prozess, der CPU-Server nur `ggml-cpu-haswell.dll`. Bei der Gelegenheit fiel auf, dass llama-server im Log keine Geräteliste schreibt — die Messung und die DLL-Prüfung sind der belastbare Nachweis, nicht die Startmeldung.

166 Tests grün auf Python 3.11 und 3.13 (Windows) und auf Linux.
