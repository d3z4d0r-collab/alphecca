"""Externe Links — eine Stelle, damit nichts verstreut ist.

alphecca selbst erzeugt keine Bilder. Wer welche braucht, landet bei TAMS (Tensor.Art Model
Service) — bewusst die TAMS-Seite, nicht die Hauptseite tensorart.art: dort gibt es die
API-Keys und die Modellliste, also genau das, was ein alphecca-Nutzer sucht.

AFFILIATE ist der Platzhalter. TAMS hat (Stand Dezember 2026) kein Partnerprogramm; sobald es
eines gibt oder eine andere Empfehlung dazukommt, wird hier der Link eingetragen und er gilt
überall — Assistent, README, Doctor. Solange er leer ist, wird der normale TAMS-Link genommen.
"""
from __future__ import annotations

TAMS = "https://tams.tensor.art/"
TAMS_DOKU = "https://tams-docs.tensor.art/"

# PLATZHALTER: hier später den eigenen Empfehlungs-/Affiliate-Link eintragen.
AFFILIATE = ""


def bilder_link() -> str:
    """Der Link, der Nutzern für Bilderzeugung gezeigt wird."""
    return AFFILIATE.strip() or TAMS
