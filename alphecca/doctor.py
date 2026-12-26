#!/usr/bin/env python3
"""doctor — was ist das für ein Backend, und passt der Agent dazu?

Gedacht für den Fall, der sonst Support kostet: der Nutzer sagt "geht nicht". Statt zu
beschreiben, kopiert er diesen Block.

Aufruf:
  python scripts/doctor.py              alle Backends aus backends.json
  python scripts/doctor.py ollama       nur eines
  python scripts/doctor.py --json       maschinenlesbar (für die Erststart-UI)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from alphecca import backend, budget, konsole, pfade, registry      # noqa: E402

konsole.utf8()
konsole.verlange_python()


def bericht(alias: str, tier: str) -> dict:
    eintrag = registry.eintrag(alias)
    if not eintrag:
        return {"alias": alias, "fehler": f"Backend '{alias}' steht nicht in backends.json"}
    info = backend.probe(eintrag["base_url"])
    d = {
        "alias": alias,
        "base_url": eintrag["base_url"],
        "modell_registry": eintrag["model"],
        "erreichbar": info.erreichbar,
        "fehler": info.fehler,
        "server": info.server,
        "modelle": info.modelle,
        "modalitaeten": info.modalitaeten,
        "n_ctx": info.n_ctx,
        "quantisierung": info.quantisierung,
        "kann_tools": info.kann_tools,
        "kann_parallel": info.kann_parallel,
        "kann_bild": info.kann_bild,
    }
    if info.erreichbar:
        # Was das Backend nicht verrät, darf die Registry deklarieren ("ctx").
        # Ohne beides: konservativ 8k, nicht 128k.
        fenster = info.n_ctx or int(eintrag.get("ctx") or 0) or None
        d["fenster_quelle"] = ("backend" if info.n_ctx else
                               "registry" if eintrag.get("ctx") else "annahme 8k")
        b = budget.budget_fuer(fenster, tier)
        dialekt = budget.dialekt_fuer(info.caps, lokal=(eintrag.get("tier") == "slim"))
        d["budget"] = b.__dict__
        d["dialekt"] = dialekt
        if info.n_ctx and int(eintrag.get("ctx") or 0) and info.n_ctx != int(eintrag["ctx"]):
            d.setdefault("warnungen", []).append(
                f"Registry-ctx {eintrag['ctx']} weicht vom echten Fenster {info.n_ctx} ab")
        if info.kann_tools is False:
            d.setdefault("warnungen", []).append(
                "Backend meldet keine Werkzeug-Unterstützung — der Agent kann nur chatten")
    return d


def drucken(d: dict) -> None:
    print(f"\n=== {d['alias']} — {d.get('base_url', '?')}")
    if d.get("fehler") and "steht nicht in" in str(d["fehler"]):
        print(f"  {d['fehler']}")
        return
    if not d.get("erreichbar"):
        print(f"  nicht erreichbar: {d.get('fehler')}")
        print("  -> lokal: läuft der Server? Cloud: URL und Key gesetzt?")
        return
    print(f"  Modelle      : {', '.join(d['modelle'])[:100] or '—'}")
    print(f"  Registry will: {d['modell_registry']}")
    if d.get("modell_registry") not in (d["modelle"] or []):
        print("  WARNUNG      : Registry-Modell steht nicht in der Modellliste des Backends")
    print(f"  Server       : {d['server'] or '—'}")
    print(f"  Modalitäten  : {', '.join(d['modalitaeten']) or '— (nicht angegeben)'}")
    if d.get("n_ctx"):
        print(f"  Kontext      : {d['n_ctx']} Tokens ({d['quantisierung'] or 'Quantisierung unbekannt'})")
    elif d.get("fenster_quelle") == "registry":
        print(f"  Kontext      : keins vom Backend, Registry deklariert "
              f"{d['budget']['n_ctx']} Tokens")
    else:
        print("  Kontext      : unbekannt (kein /props, keine Registry-Angabe) — "
              "der Agent rechnet konservativ mit 8k")
    print(f"  Werkzeuge    : {d['kann_tools']} | parallel: {d['kann_parallel']}")
    if d.get("budget"):
        print(f"  Budget       : {budget.Budget(**d['budget']).zeile()}")
    for w in d.get("warnungen") or []:
        print(f"  WARNUNG      : {w}")


def gedaechtnis() -> dict:
    """Hat das Gedächtnis Vektoren? Diese Zeile entscheidet, ob "erinnert sich" stimmt."""
    from alphecca import registry, vektoren
    block = registry.einbetten_block() or {}
    basis = str(block.get("base_url") or "")
    modell = str(block.get("model") or "")
    erreichbar, meldung = vektoren.lage(basis) if basis else (False, "kein Endpunkt eingetragen")
    daten = {"endpunkt": basis, "modell": modell, "erreichbar": erreichbar,
             "meldung": meldung, "notizen": 0, "vektoren": 0, "dim": 0}
    try:
        from alphecca.chat import _db
        conn = _db(pfade.db_pfad())
        daten.update(vektoren.stand(conn))
        conn.close()
    except Exception as exc:                                       # noqa: BLE001
        daten["meldung"] = f"{meldung} (Bestand nicht lesbar: {exc})"
    return daten


def plattform() -> dict:
    """Was ein Nutzer wissen muss, wenn "läuft nicht" kommt: System, Konsole, Ordner."""
    import platform
    try:
        import tzdata
        tz = getattr(tzdata, "__version__", "da")
    except Exception:                                         # noqa: BLE001
        tz = ""
    return {
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "konsole": konsole.stand(),
        "tzdata": tz or "fehlt (ALPHECCA_TZ faellt auf Ortszeit zurueck)",
        "datenordner": str(pfade.daten_ordner()),
        "beschreibbar": pfade.beschreibbar(),
    }


def main() -> int:
    werte = sys.argv[1:]
    als_json = "--json" in werte
    genannt = [w for w in werte if not w.startswith("-")]
    fehler = ""
    try:
        aliase = genannt or registry.alle()
    except registry.RegistryFehler as exc:
        # Ohne lesbare backends.json gibt es kein Backend zu prüfen — Plattform, Datenordner
        # und Gedächtnis aber schon, und genau die braucht eine Fehlermeldung (Issue #56).
        # Vorher flog der Fehler an dieser Funktion vorbei bis cli.main, und die Diagnose,
        # wegen der man "doctor" aufruft, kam nie auf den Schirm.
        fehler = str(exc)
        aliase = genannt
    ergebnisse = []
    for alias in aliase:
        try:
            tier = (registry.eintrag(alias) or {}).get("tier", "slim")
            ergebnisse.append(bericht(alias, tier))
        except registry.RegistryFehler as exc:
            print(f"FEHLER: {exc}")
            return 2
    if als_json:
        daten = {"plattform": plattform(), "gedaechtnis": gedaechtnis(),
                 "backends": ergebnisse}
        if fehler:
            daten["fehler"] = fehler          # JSON bleibt JSON, auch im Fehlerfall
        print(json.dumps(daten, indent=2, ensure_ascii=False))
        return 1 if fehler else 0
    p = plattform()
    print(f"[PLATTFORM] {p['os']} | Python {p['python']} | Konsole "
          f"{p['konsole']['stdout_encoding']} | tzdata {p['tzdata']}")
    print(f"[DATEN]     {p['datenordner']} "
          f"({'beschreibbar' if p['beschreibbar'] else 'NICHT BESCHREIBBAR'})")
    g = gedaechtnis()
    zustand = (f"Vektoren: {g['vektoren']}/{g['notizen']} Fakten eingebettet "
               f"({g['dim']} Dimensionen, {g['modell'] or '-'})"
               if g["erreichbar"] else
               f"Vektoren: keine — Gedächtnis arbeitet mit Stichwörtern ({g['meldung']})")
    print(f"[GEDÄCHTNIS] {zustand}")
    for d in ergebnisse:
        drucken(d)
    if fehler:
        print(f"\nFEHLER: {fehler}")
        return 1
    tot = [d["alias"] for d in ergebnisse if not d.get("erreichbar")]
    print(f"\n{len(ergebnisse)} geprüft, {len(tot)} nicht erreichbar"
          + (f": {', '.join(tot)}" if tot else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
