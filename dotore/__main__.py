#!/usr/bin/env python3
"""Ein Turn von der Kommandozeile — der schnellste Weg, ein Backend zu prüfen.

  python -m dotore "Sag nur: ok"
  python -m dotore --backend cloud "Wie spät ist es?"
  python -m dotore --chat test1 --verlauf-loeschen

Ohne backends.json startet erst der Assistent (lokal oder Cloud, Pfad oder API-Key).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotore import konsole                                        # noqa: E402

konsole.utf8()
konsole.verlange_python()          # Windows-Konsole (cp1252) sonst voller Ersatzzeichen

from dotore import registry                                       # noqa: E402
from dotore.chat import Chat                                      # noqa: E402


def _einrichten_wenn_noetig() -> bool:
    """True, wenn danach eine Konfiguration da ist."""
    from dotore import pfade
    if pfade.config_pfad().exists():
        return True
    print("Noch nicht eingerichtet — der Assistent startet.\n")
    from dotore import setup
    try:
        setup.main([])
    except KeyboardInterrupt:
        return False
    return pfade.config_pfad().exists()


def main() -> int:
    werte = sys.argv[1:]
    alias = None
    chat_id = "cli"
    if "--backend" in werte:
        i = werte.index("--backend")
        alias = werte[i + 1]
        del werte[i:i + 2]
    if "--chat" in werte:
        i = werte.index("--chat")
        chat_id = werte[i + 1]
        del werte[i:i + 2]
    if not werte:
        print(__doc__)
        return 2

    if not _einrichten_wenn_noetig():
        print("FEHLER: keine Konfiguration, nichts zu tun.")
        return 2
    try:
        chat = Chat(alias)
    except registry.RegistryFehler as exc:
        print(f"FEHLER: {exc}")
        return 2

    if werte[0] == "--verlauf-loeschen":
        print(f"{chat.verlauf_loeschen(chat_id)} Zeilen aus Chat '{chat_id}' gelöscht")
        return 0

    prompt = " ".join(werte)
    try:
        antwort = chat.antworten(chat_id, prompt)
    except RuntimeError as exc:
        print(f"FEHLER: {exc}")
        return 1
    print(antwort.text)
    if antwort.bild:
        print(f"bild: {antwort.bild}")          # Pfad, damit Skripte ihn weiterreichen können
    print(antwort.zeile(), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
