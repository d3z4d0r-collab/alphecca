"""Backend-Registry: der Nutzer bringt sein Backend, die Datei sagt welches.

Bewusst langweilig: eine JSON-Datei, keine Datenbank, keine Migration. Wer sein Backend
wechselt, ändert eine Zeile — oder schaltet im Chat um, sobald die Auswahl pro Chat da ist.
"""
from __future__ import annotations

import os

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

# Repo-/Entwicklungsort (dort liegt backends.example.json als Vorlage).
STANDARD_PFAD = Path(__file__).resolve().parent.parent / "backends.json"
# Die AUSGELIEFERTE Vorlage — Tests pruefen diese, nie die private Konfiguration des Nutzers.
BEISPIEL_PFAD = Path(__file__).resolve().parent.parent / "backends.example.json"

# Ein Eintrag braucht nur zwei Dinge, um zu funktionieren: wohin und welches Modell.
PFLICHT = ("base_url", "model")


class RegistryFehler(Exception):
    """Klartext für den Nutzer, nicht für den Stacktrace."""


def _pfad(pfad: Optional[Path] = None) -> Path:
    """Reihenfolge: Argument, ALPHECCA_BACKENDS, vorhandene Datei, Datenordner."""
    if pfad:
        return Path(pfad)
    from alphecca import pfade
    return pfade.config_pfad()


def laden(pfad: Optional[Path] = None) -> Dict[str, Any]:
    p = _pfad(pfad)
    if not p.exists():
        raise RegistryFehler(
            f"{p.name} fehlt. Einmal einrichten:\n"
            "  alphecca setup      (oder: python -m alphecca.setup)")
    try:
        daten = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RegistryFehler(f"{p.name} ist kein gültiges JSON: {exc}") from exc
    if not isinstance(daten.get("backends"), dict) or not daten["backends"]:
        # Derselbe Hinweis wie bei fehlender Datei: wer die letzte Backend-Zeile gelöscht hat,
        # soll nicht mit einer nackten Fehlermeldung dastehen.
        raise RegistryFehler(f"{p.name}: 'backends' fehlt oder ist leer —\n"
                             f"  Einmal einrichten: alphecca setup")
    for alias, eintrag in daten["backends"].items():
        for feld in PFLICHT:
            if not (eintrag or {}).get(feld):
                raise RegistryFehler(f"{p.name}: Backend '{alias}' hat kein '{feld}'")
    return daten


def alle(pfad: Optional[Path] = None) -> List[str]:
    return sorted(laden(pfad)["backends"])


def eintrag(alias: str, pfad: Optional[Path] = None) -> Dict[str, Any]:
    alias = (alias or "").strip().lower()
    return (laden(pfad)["backends"].get(alias) or {})


def default(pfad: Optional[Path] = None) -> str:
    daten = laden(pfad)
    wunsch = (daten.get("default") or "").strip().lower()
    return wunsch if wunsch in daten["backends"] else sorted(daten["backends"])[0]


def einbetten_block() -> Dict[str, Any]:
    """Optionaler Block "einbetten" aus backends.json (Embedding-Endpunkt des Nutzers)."""
    try:
        daten = laden()
    except RegistryFehler:
        return {}
    block = daten.get("einbetten")
    block = block if isinstance(block, dict) else {}
    if (block.get("art") or "").lower() == "lokal":
        # Lokal verwalteter Server: die Adresse steht in modelle/server.json, nicht in der Konfiguration.
        from alphecca import einbetten
        stand = einbetten.lokaler_stand()
        if stand.get("basis"):
            # Schlüssel wie überall im Block: base_url/model
            block = dict(block, base_url=stand["basis"], model=stand.get("modell") or "",
                         dim=stand.get("dim") or "")
    return block


def schreiben(daten: Dict[str, Any], pfad: Optional[Path] = None) -> Path:
    """backends.json schreiben — erst in eine Nachbardatei, dann ersetzen.

    Direct-Schreiben kann bei einem Stromausfall eine halbe Datei hinterlassen; dann startet alphecca
    ohne Konfiguration. Deshalb os.replace auf dieselbe Platte.
    """
    ziel = _pfad(pfad)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    vorlaeufig = ziel.with_suffix(ziel.suffix + ".neu")
    vorlaeufig.write_text(json.dumps(daten, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    try:
        os.chmod(vorlaeufig, 0o600)          # Windows: wirkungslos, Linux: Pflicht (Keys drin)
    except Exception:                                                 # noqa: BLE001
        pass
    os.replace(vorlaeufig, ziel)
    return ziel


def sprache_block() -> Dict[str, Any]:
    """Optionaler Block "sprache" (Whisper + TTS). alphecca bringt keine Modelle mit, nur die Adresse.

    Reihenfolge: Umgebungsvariablen überschreiben die Datei — so kann man auf einem fremden
    Rechner einen Endpunkt setzen, ohne backends.json anzufassen.
    """
    import os
    block: Dict[str, Any] = {}
    try:
        daten = laden()
        roh = daten.get("sprache")
        if isinstance(roh, dict):
            block.update({k: v for k, v in roh.items() if v})
    except RegistryFehler:
        pass
    umgebung = {"whisper_url": "ALPHECCA_WHISPER_URL",
                "whisper_modell": "ALPHECCA_WHISPER_MODELL",
                "whisper_key": "ALPHECCA_WHISPER_KEY",
                "tts_url": "ALPHECCA_TTS_URL",
                "tts_modell": "ALPHECCA_TTS_MODELL",
                "tts_stimme": "ALPHECCA_TTS_STIMME",
                "tts_key": "ALPHECCA_TTS_KEY"}
    for feld, name in umgebung.items():
        wert = os.environ.get(name)
        if wert:
            block[feld] = wert
    return block


def api_key(eintrag: Dict[str, Any]) -> str:
    """'config:FELD' oder 'env:NAME' — Klartext nur für lokale Endpunkte."""
    angabe = str((eintrag or {}).get("api_key") or "").strip()
    if angabe.startswith("env:"):
        import os
        return os.environ.get(angabe.split(":", 1)[1], "")
    if angabe.startswith("config:"):
        # Erst keys.json im Datenordner (dort legt der Assistent ab, Rechte 600),
        # dann der "keys"-Block in backends.json (für Fortgeschrittene).
        feld = angabe.split(":", 1)[1]
        from alphecca import pfade
        try:
            schluessel = pfade.daten_ordner(erzeugen=False) / "keys.json"
            if schluessel.exists():
                daten = json.loads(schluessel.read_text(encoding="utf-8")) or {}
                if daten.get(feld):
                    return str(daten[feld])
        except Exception:                                             # noqa: BLE001
            pass
        daten = laden()
        return str((daten.get("keys") or {}).get(feld) or "")
    return angabe
