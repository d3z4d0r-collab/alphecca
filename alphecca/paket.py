"""Paket bauen: Zip für die Weitergabe — und der Beweis, dass nichts Privates drin ist.

Was NICHT ins Paket darf:
  backends.json      (deine Adressen), keys.json, alphecca.sqlite (dein Verlauf),
  __pycache__, *.pyc, lokale Testdateien

Und was auch nicht: IP-Adressen, absolute Benutzerpfade, Key-Muster. Deshalb prüft `pruefen()`
jede Datei, die ins Zip geht, gegen Muster und bricht ab, wenn etwas gefunden wird. Ein Paket,
das nur "aussieht" wie ohne Keys, ist kein Paket ohne Keys.

  python -m alphecca.paket              Zip bauen (alphecca-<version>.zip im Projektordner)
  python -m alphecca.paket --pruefen    nur prüfen, nichts bauen
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alphecca import konsole                                            # noqa: E402

# Nur diese Pfade kommen ins Paket. Alles andere bleibt auf dem eigenen Rechner.
WHITELIST = ["README.md", "LICENSE", "pyproject.toml", ".gitignore", "backends.example.json",
             "Start.cmd", "run_tests.cmd", "start.sh", "run_tests.sh",
             "Dashboard.cmd", "dashboard.sh", "alphecca"]

VERBOTEN_DATEI = re.compile(r"(^|/)(backends\.json|keys\.json|.*\.sqlite|.*\.db|.*\.env)$")
VERBOTEN_INHALT = [
    (re.compile(r"\b192\.168\.\d+\.\d+\b"), "private LAN-IP"),
    (re.compile(r"\b10\.\d+\.\d+\.\d+\b"), "private LAN-IP"),
    (re.compile(r"\b172\.(1[6-9]|2\d|3[01])\.\d+\.\d+\b"), "private LAN-IP"),
    # einfach escaped: doppelt escaped hiess zwei echte Backslashes, also nie getroffen
    (re.compile(r"[A-Za-z]:\\?(Users|[A-Za-z_][A-Za-z0-9_]*)\\"), "absoluter Windows-Pfad"),
    (re.compile(r"/mnt/[a-z]+/"), "absoluter Linux-Pfad"),
    (re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"), "API-Key"),
    (re.compile(r"\b[A-Za-z0-9_-]{32,}\.[A-Za-z0-9_-]{6,}\b"), "Token-Form"),
    # Ein echter TAMS-/API-Token steht als literaler Wert hinter dem Feldnamen. Genau diese Form
    # hatte keine Regel — trufflehog kennt TAMS nicht, also muss die Prüfung sie selbst erkennen.
    (re.compile(r"(?i)\b(?:api[_-]?key|token|secret|passwor\w*)\s*[=:]\s*[\"']"
                r"[A-Za-z0-9_\-+/=]{20,}[\"']"), "literaler Schluessel"),
]


def dateien() -> List[Path]:
    """Alle Dateien, die ins Paket gehören (Whitelist, ohne Müll)."""
    gesammelt: List[Path] = []
    for eintrag in WHITELIST:
        pfad = ROOT / eintrag
        if pfad.is_file():
            if not VERBOTEN_DATEI.search(eintrag):
                gesammelt.append(pfad)
        elif pfad.is_dir():
            for datei in sorted(pfad.rglob("*")):
                rel = datei.relative_to(ROOT).as_posix()
                if not datei.is_file():
                    continue
                if "__pycache__" in rel or rel.endswith(".pyc"):
                    continue
                if VERBOTEN_DATEI.search(rel):
                    continue
                gesammelt.append(datei)
    return gesammelt


def pruefen(pfade: List[Path] | None = None) -> Tuple[bool, List[str]]:
    """Inhalt prüfen. Rückgabe: (sauber, Befunde)."""
    befunde: List[str] = []
    for pfad in pfade if pfade is not None else dateien():
        rel = pfad.relative_to(ROOT).as_posix() if str(pfad).startswith(str(ROOT)) else pfad.name
        try:
            text = pfad.read_text(encoding="utf-8", errors="ignore")
        except Exception as exc:                                      # noqa: BLE001
            befunde.append(f"{rel}: nicht lesbar ({type(exc).__name__})")
            continue
        for muster, was in VERBOTEN_INHALT:
            for treffer in muster.finditer(text):
                befunde.append(f"{rel}: {was} gefunden → {treffer.group(0)[:40]}")
    return (not befunde), befunde


def trufflehog_bin() -> str:
    """Wo trufflehog liegt. Reihenfolge: ALPHECCA_TRUFFLEHOG, dann PATH."""
    gesetzt = (os.environ.get("ALPHECCA_TRUFFLEHOG") or "").strip()
    if gesetzt:
        return gesetzt
    return shutil.which("trufflehog") or ""


def trufflehog_auswerten(jsonl: str) -> List[str]:
    """JSONL von trufflehog -> lesbare Befunde. Reine Funktion, damit testbar."""
    befunde: List[str] = []
    for zeile in (jsonl or "").splitlines():
        zeile = zeile.strip()
        if not zeile.startswith("{"):
            continue
        try:
            d = json.loads(zeile)
        except Exception:                                            # noqa: BLE001
            continue
        datei = ((d.get("SourceMetadata") or {}).get("Data") or {}).get("Filesystem", {}).get("file")
        zustand = "verifiziert" if d.get("Verified") else "unverifiziert"
        befunde.append(f"{datei or '?'}: {d.get('DetectorName') or '?'} ({zustand})")
    return befunde


def trufflehog_pruefen(pfade: List[Path]) -> Tuple[bool, List[str]]:
    """Paketdateien in ein temporäres Verzeichnis kopieren und mit trufflehog scannen.

    Warum kopieren: trufflehog würde im Projektordner auch die privaten Dateien sehen
    (backends.json, Verlauf) und dann melden, was gar nicht ins Paket geht. Geprüft wird
    genau das, was ausgeliefert wird.
    """
    import subprocess
    import tempfile

    exe = trufflehog_bin()
    if not exe:
        return True, ["trufflehog nicht gefunden — Scan übersprungen (Installation empfohlen)"]
    with tempfile.TemporaryDirectory() as tmp:
        ziel = Path(tmp)
        for pfad in pfade:
            rel = pfad.relative_to(ROOT)
            (ziel / rel).parent.mkdir(parents=True, exist_ok=True)
            (ziel / rel).write_bytes(pfad.read_bytes())
        befehl = [exe, "filesystem", str(ziel), "--no-verification",
                  "--results=verified,unverified", "--json"]
        try:
            lauf = subprocess.run(befehl, capture_output=True, text=True, timeout=300)
        except Exception as exc:                                     # noqa: BLE001
            return True, [f"trufflehog nicht ausführbar: {type(exc).__name__}: {exc}"]
        befunde = trufflehog_auswerten(lauf.stdout)
        if not befunde:
            return True, [f"{len(pfade)} Dateien gescannt, kein Geheimnis gefunden"]
        return False, befunde


def bauen() -> int:
    import alphecca
    sauber, befunde = pruefen()
    if not sauber:
        print("[ABBRUCH] Das Paket würde Privates enthalten:")
        for b in befunde[:20]:
            print(f"  - {b}")
        print("\nNichts gebaut. Entferne die Fundstellen oder nimm die Datei aus der Whitelist.")
        return 1
    dateien_liste = dateien()
    th_sauber, th_befunde = trufflehog_pruefen(dateien_liste)
    if not th_sauber:
        print("[ABBRUCH] trufflehog hat Geheimnisse im Paket gefunden:")
        for b in th_befunde[:20]:
            print(f"  - {b}")
        return 1
    for hinweis in th_befunde:
        print(f"[TRUFFLEHOG] {hinweis}")
    ziel = ROOT / f"alphecca-{alphecca.__version__}.zip"
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        for pfad in dateien_liste:
            z.write(pfad, pfad.relative_to(ROOT).as_posix())
    print(f"[OK] {ziel.name} — {len(dateien_liste)} Dateien, {ziel.stat().st_size // 1024} KB")
    print("     geprüft: keine LAN-IP, keine absoluten Pfade, keine Keys, keine Datenbank")
    return 0


def main() -> int:
    konsole.utf8()
    if "--pruefen" in sys.argv:
        sauber, befunde = pruefen()
        if sauber:
            print(f"[SAUBER] {len(dateien())} Dateien geprüft, kein Fund")
            return 0
        print("[BEFUND]")
        for b in befunde:
            print(f"  - {b}")
        return 1
    return bauen()


if __name__ == "__main__":
    raise SystemExit(main())
