"""Konsole: Ausgabe auf Windows und Linux gleich behandeln.

Gemessen auf Windows 11 mit deutscher Konsole (cp1252): „Modalitäten" wird zu „Modalit�ten",
der Em-Dash zu „�", und die Modell-Antwort „Grüße" kommt als „Gr��e" an. Kein Absturz, nur
Murks — die Sorte Fehler, die ein Nutzer als „läuft nicht" meldet.

Deshalb: jeder Einstiegspunkt schaltet stdout/stderr auf UTF-8, bevor er etwas druckt.
Auf Linux ist das ein No-op, auf Windows der Unterschied zwischen lesbar und kaputt.
"""
from __future__ import annotations

import sys


def utf8() -> str:
    """Ausgabe auf UTF-8 stellen. Rückgabe: wie es jetzt steht (für die Diagnose)."""
    for strom in (sys.stdout, sys.stderr):
        try:
            strom.reconfigure(encoding="utf-8", errors="replace")   # type: ignore[attr-defined]
        except Exception:                                            # noqa: BLE001
            pass
    return f"{getattr(sys.stdout, 'encoding', '?')}"


MIN_PYTHON = (3, 11)


def python_ok(version=None) -> tuple[bool, str]:
    """Läuft alphecca auf diesem Interpreter? Klare Meldung statt Traceback.

    `version` ist ein Parameter, damit der Test auch 3.8 prüfen kann, ohne 3.8 zu installieren.
    """
    v = version or sys.version_info
    ok = (int(v[0]), int(v[1])) >= MIN_PYTHON
    meldung = (f"alphecca braucht Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} oder neuer — "
               f"hier läuft {v[0]}.{v[1]}. Installieren: https://www.python.org/downloads/")
    return ok, meldung


def verlange_python() -> None:
    """Bricht mit klarer Meldung ab, wenn der Interpreter zu alt ist."""
    ok, meldung = python_ok()
    if not ok:
        print(meldung)
        raise SystemExit(3)


def stand() -> dict:
    """Was die Diagnose über die Konsole sagen soll."""
    return {
        "stdout_encoding": getattr(sys.stdout, "encoding", "?"),
        "utf8_modus": bool(getattr(sys.flags, "utf8_mode", False)),
        "plattform": sys.platform,
    }
