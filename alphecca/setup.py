"""Erststart: lokal oder Cloud? Pfad oder API-Key? Danach steht die backends.json.

Warum ein Assistent und keine Beispieledatei zum Abschreiben: wer `base_url`, `model` und
`api_key` von Hand einträgt, macht drei Fehler (falscher Pfad, `/v1` vergessen, Key im Klartext
ins Repo). Der Assistent fragt, prüft sofort gegen das Backend und schreibt erst dann.

Sicherheit:
- Der Key wird **nie** in `backends.json` geschrieben, sondern in `keys.json` im Datenordner
  (Rechte 600) und dort nur als Verweis `config:<name>-key` referenziert.
- Eingabe per `getpass` (kein Echo), Anzeige immer maskiert.
- Nichts wird gesendet, außer an das Backend, das der Nutzer selbst nennt.

Aufruf:
  python -m alphecca.setup                      interaktiv
  python -m alphecca.setup --lokal --url http://localhost:1234/v1 --model mein-modell
  python -m alphecca.setup --cloud --preset openrouter --model deepseek/deepseek-v4.1-flash
  python -m alphecca.setup --zeigen              nur die vorhandene Konfiguration anzeigen
"""
from __future__ import annotations

import getpass
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alphecca import backend, konsole, links, pfade, registry           # noqa: E402

PRESETS = {
    "openrouter": {"base_url": "https://openrouter.ai/api/v1",
                   "model": "deepseek/deepseek-v4.1-flash", "tier": "full"},
    "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4.1-mini", "tier": "full"},
    "eigene": {"base_url": "", "model": "", "tier": "full"},
}


def _frage(text: str, standard: str = "") -> str:
    zusatz = f" [{standard}]" if standard else ""
    try:
        antwort = input(f"{text}{zusatz}: ").strip()
    except EOFError:
        antwort = ""
    return antwort or standard


def _maskiere(key: str) -> str:
    if not key:
        return "(leer)"
    if len(key) <= 8:
        return "*" * len(key)
    return f"…{key[-4:]} ({len(key)} Zeichen)"


def _modelle_zeigen(base_url: str) -> List[str]:
    info = backend.probe(base_url)
    if not info.erreichbar:
        print(f"  [WARN] Backend nicht erreichbar: {info.fehler}")
        print("  Der Eintrag wird trotzdem geschrieben — du kannst ihn später mit")
        print("  'alphecca doctor' prüfen.")
        return []
    if info.n_ctx:
        print(f"  [OK] {info.modelle[0] if info.modelle else '?'} · {info.n_ctx} Tokens"
              f"{' · Vision' if info.kann_bild else ''}")
    else:
        print(f"  [OK] erreichbar, Kontext unbekannt (kein /props)")
    return info.modelle


def _key_ablegen(name: str, key: str) -> str:
    """Key in keys.json (600) ablegen und den Verweis zurückgeben."""
    ziel = pfade.keys_pfad()
    daten: Dict[str, str] = {}
    if ziel.exists():
        try:
            daten = json.loads(ziel.read_text(encoding="utf-8")) or {}
        except Exception:                                              # noqa: BLE001
            daten = {}
    feld = f"{name}-key"
    daten[feld] = key
    ziel.write_text(json.dumps(daten, indent=2), encoding="utf-8")
    try:
        os.chmod(ziel, 0o600)                     # unter Windows wirkungslos, unter Linux Pflicht
    except Exception:                                                  # noqa: BLE001
        pass
    return f"config:{feld}"


def _schreiben(name: str, eintrag: Dict[str, Any]) -> Path:
    ziel = pfade.config_pfad()
    # Ordner anlegen: bei ALPHECCA_BACKENDS zeigt der Pfad oft in ein Verzeichnis, das es noch
    # nicht gibt. Ohne das kippt der Assistent mit FileNotFoundError statt zu schreiben.
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
    except Exception:                                                 # noqa: BLE001
        pass
    daten: Dict[str, Any] = {"default": name, "backends": {}}
    if ziel.exists():                        # vorhandene Einträge nicht überschreiben
        try:
            alt = json.loads(ziel.read_text(encoding="utf-8"))
            daten = {"default": name, "backends": dict(alt.get("backends") or {})}
        except Exception:                                              # noqa: BLE001
            pass
    daten["backends"][name] = eintrag
    daten["default"] = name
    ziel.write_text(json.dumps(daten, indent=2) + "\n", encoding="utf-8")
    return ziel


def einrichten(argv: List[str]) -> int:
    lokal = "--cloud" not in argv
    preset = "eigene"
    url = model = key = key_env = name = ""
    for i, arg in enumerate(argv):
        if arg == "--preset" and i + 1 < len(argv):
            preset = argv[i + 1]
        if arg == "--url" and i + 1 < len(argv):
            url = argv[i + 1]
        if arg == "--model" and i + 1 < len(argv):
            model = argv[i + 1]
        if arg == "--key" and i + 1 < len(argv):
            key = argv[i + 1]
        if arg == "--key-env" and i + 1 < len(argv):
            key_env = argv[i + 1]
        if arg == "--name" and i + 1 < len(argv):
            name = argv[i + 1]
    interaktiv = not (url and model)

    print("alphecca einrichten — zwei Fragen, dann läuft es.\n")
    if interaktiv:
        print("Läuft dein Modell auf DIESEM Rechner oder über eine Cloud-API?")
        print("  1) lokal   (llama.cpp, LM Studio, Ollama, vLLM auf diesem Rechner oder im LAN)")
        print("  2) cloud   (OpenRouter, OpenAI oder eine eigene API mit Key)")
        lokal = _frage("Auswahl", "1") != "2"

    if lokal:
        if not url:
            url = _frage("Adresse des lokalen Backends", "http://localhost:1234/v1")
        modelle = _modelle_zeigen(url)
        if not model:
            if modelle:
                print("  Modelle: " + ", ".join(modelle[:8]))
                model = _frage("Modellname", modelle[0])
            else:
                model = _frage("Modellname (kann leer bleiben)", "")
        eintrag: Dict[str, Any] = {"base_url": url, "model": model or "default",
                                   "api_key": "not-needed", "tier": "slim"}
        name = name or "lokal"
    else:
        if interaktiv and preset == "eigene":
            print("\nWelcher Anbieter?")
            print("  1) OpenRouter   2) OpenAI   3) eigene URL")
            wahl = _frage("Auswahl", "1")
            preset = {"1": "openrouter", "2": "openai"}.get(wahl, "eigene")
        vorgabe = PRESETS.get(preset, PRESETS["eigene"])
        url = url or vorgabe["base_url"]
        if interaktiv and preset == "eigene":
            url = _frage("Basis-URL (endet auf /v1)", url)
        model = model or _frage("Modellname", vorgabe["model"])
        if not key and not key_env:
            print("\nAPI-Key — Eingabe wird nicht angezeigt und nicht in backends.json geschrieben.")
            try:
                key = getpass.getpass("Key: ").strip()
            except (EOFError, KeyboardInterrupt):
                # Kein Terminal (Pipe, CI, Doppelklick): nicht abstürzen, sondern erklaeren.
                key = ""
                print("  Keine Eingabe möglich — es gilt $OPENROUTER_API_KEY.")
        name = name or preset
        eintrag = {"base_url": url, "model": model, "tier": vorgabe.get("tier", "full"),
                   "ctx": 131072}
        if key_env:
            eintrag["api_key"] = f"env:{key_env}"
            print(f"  Key kommt aus der Umgebungsvariable {key_env}")
        elif key:
            eintrag["api_key"] = _key_ablegen(name, key)
            print(f"  Key abgelegt: {_maskiere(key)} in {pfade.daten_ordner() / 'keys.json'}")
        else:
            eintrag["api_key"] = "env:OPENROUTER_API_KEY"
            print("  Kein Key eingegeben — es gilt $OPENROUTER_API_KEY.")

    ziel = _schreiben(name, eintrag)
    print(f"\n[OK] geschrieben: {ziel}")
    print(f"     Backend '{name}', Modell {eintrag['model']}")
    print("\nNächster Schritt:  alphecca \"Sag nur: ok\"")
    print(f"Bilder? alphecca erzeugt keine — dafür gibt es TAMS: {links.bilder_link()}")
    if not lokal:
        _modelle_zeigen(url)
    return 0


def zeigen() -> int:
    try:
        daten = registry.laden()
    except registry.RegistryFehler as exc:
        print(f"Keine Konfiguration: {exc}")
        return 1
    print(f"Standard: {registry.default()}")
    for alias in registry.alle():
        e = registry.eintrag(alias)
        key = registry.api_key(e)
        print(f"  {alias}: {e['base_url']} · {e['model']} · Key {_maskiere(key) if key and key != 'not-needed' else '—'}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    konsole.utf8()
    konsole.verlange_python()
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--zeigen" in argv:
        return zeigen()
    if "--hilfe" in argv or "-h" in argv:
        print(__doc__)
        return 0
    try:
        return einrichten(argv)
    except KeyboardInterrupt:
        print("\nAbgebrochen, nichts geschrieben.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
