"""Wo alphecca seine Daten ablegt — und ob dort geschrieben werden darf.

Auf Linux `~/.local/share/alphecca`, auf Windows `%LOCALAPPDATA%\\alphecca`. Grund: ein Produkt
wird irgendwann in einen Programmordner entpackt (oder nach `C:\\Program Files`), und dort darf
niemand schreiben. Die Datenbank gehört in den Benutzerordner, nicht neben das Programm.

Rückwärtskompatibel: liegt schon eine `alphecca.sqlite` neben dem Programm (Entwicklung,
ALPHECCA_HOME gesetzt), gewinnt die — sonst wandert der Verlauf beim Update unerwartet.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PROGRAMM = Path(__file__).resolve().parent.parent


def _uebernehmen(alt: Path, neu: Path) -> None:
    """Datei/Ordner aus der altair-Zeit einmalig umziehen (nur wenn der neue Name noch fehlt)."""
    try:
        if alt.exists() and not neu.exists():
            alt.rename(neu)
    except Exception:                                                # noqa: BLE001
        pass


def daten_ordner(erzeugen: bool = True) -> Path:
    """Datenordner: ALPHECCA_HOME > Projektordner (wenn dort schon Daten liegen) > Standard."""
    gesetzt = (os.environ.get("ALPHECCA_HOME") or "").strip()
    if gesetzt:
        ziel = Path(gesetzt)
    elif (PROGRAMM / "alphecca.sqlite").exists() or (PROGRAMM / "altair.sqlite").exists():
        ziel = PROGRAMM
    elif sys.platform.startswith("win"):
        ziel = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "alphecca"
    else:
        ziel = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "alphecca"
    _uebernehmen(ziel.parent / "altair", ziel)                       # Datenordner der altair-Zeit
    if erzeugen:
        try:
            ziel.mkdir(parents=True, exist_ok=True)
        except Exception:                                            # noqa: BLE001
            pass
    return ziel


def db_pfad() -> Path:
    ordner = daten_ordner()
    _uebernehmen(ordner / "altair.sqlite", ordner / "alphecca.sqlite")
    return ordner / "alphecca.sqlite"


def config_pfad() -> Path:
    """Wo die backends.json liegt: ALPHECCA_BACKENDS > vorhandene Datei > Datenordner.

    Im Paket darf der Programmordner schreibgeschützt sein — die Konfiguration gehört
    deshalb in den Benutzerordner, genau wie der Verlauf.
    """
    gesetzt = (os.environ.get("ALPHECCA_BACKENDS") or "").strip()
    if gesetzt:
        return Path(gesetzt)
    # ALPHECCA_HOME ist eine ausdrueckliche Ansage: dann liegt auch die Konfiguration dort.
    if (os.environ.get("ALPHECCA_HOME") or "").strip():
        return daten_ordner() / "backends.json"
    if (PROGRAMM / "backends.json").exists():
        return PROGRAMM / "backends.json"
    return daten_ordner() / "backends.json"


def keys_pfad() -> Path:
    return daten_ordner() / "keys.json"


def beschreibbar(pfad: Path | None = None) -> bool:
    """Kann dort wirklich geschrieben werden? (OneDrive, Program Files, Netzfreigaben nicht.)"""
    ziel = Path(pfad or daten_ordner())
    probe = ziel / ".schreibprobe"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:                                                # noqa: BLE001
        return False
