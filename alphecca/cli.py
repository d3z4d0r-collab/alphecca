"""alphecca cli — alles, was man auf der Maschine tun will, ohne JSON von Hand zu editieren.

Der Anlass: „es muss eine CLI haben, um auf den Maschinen, wo es läuft, Veränderungen bzw.
Verbesserungen zu machen." Also nicht nur chatten, sondern verwalten: Backends hinzufügen und
testen, Gedächtnis ansehen und korrigieren, Chats aufräumen, Konfiguration prüfen, updaten.

Bewusst mit `argparse` aus der Standardbibliothek: keine Abhängigkeit, `--help` inklusive.

    alphecca                       Chat starten (Assistent, wenn nichts eingerichtet ist)
    alphecca "Wie spät ist es?"    ein Turn, direkt
    alphecca chat bob  "Hallo"     in einem bestimmten Chat
    alphecca setup                 Backend einrichten (lokal oder Cloud)
    alphecca serve [--offen]       Dashboard im Browser (Chat, Gedächtnis, Status)
    alphecca doctor [--json]       Diagnose: Plattform, Gedächtnis, Backends
    alphecca backend list          Backends zeigen
    alphecca backend test [name]   Erreichbarkeit und Fenster prüfen
    alphecca backend add …         Backend hinzufügen (wie im Assistenten)
    alphecca backend default NAME  Standard-Backend setzen
    alphecca backend remove NAME   Backend entfernen
    alphecca telegram              Telegram-Bridge starten (Token von @BotFather)
    alphecca einbetten [--gpu]     Embedding-Modell laden und starten (CPU oder GPU)
    alphecca einbetten --stop      Embedding-Server beenden

    alphecca memory list [-c id]   Was es sich gemerkt hat
    alphecca memory search "…"     Was es zu einer Frage findet (Hybrid, mit Werten)
    alphecca memory add "…"        Fakt von Hand hinzufügen (--global)
    alphecca memory forget ID      Fakt löschen (samt Vektor)
    alphecca memory verdichten     Fakten einer Art zu einer Zeile (auf Befehl, ab 50 Fakten,
                                   --trocken zeigt nur, --schwelle N ändert die Grenze)
    alphecca chats list            Chats mit Zeilenzahl
    alphecca chats delete ID|--all Chats löschen
    alphecca config pfad|zeigen    Wo liegt die Konfiguration, was steht drin
    alphecca version               Version und Plattform
    alphecca update                git pull --ff-only + Tests (nur in einer Git-Kopie)

Rückgabewerte: 0 = ok, 1 = Fehler im Betrieb, 2 = Aufruf/ Konfiguration falsch.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional

from alphecca import konsole, registry

BEFEHLE = ("chat", "setup", "doctor", "backend", "memory", "chats", "config", "version",
           "update", "serve", "ui", "einbetten", "telegram", "hilfe")


def _konfig_da() -> bool:
    from alphecca import pfade
    return pfade.config_pfad().exists()


def _chat(alias: Optional[str] = None):
    from alphecca.chat import Chat
    return Chat(alias)


def _modell_namen():
    from alphecca import einbetten
    return list(einbetten.MODELLE)


def _db():
    from alphecca import pfade
    from alphecca.chat import _db as oeffnen
    return oeffnen(pfade.db_pfad())


# --------------------------------------------------------------------------- Befehle

def cmd_chat(args) -> int:
    from alphecca import registry
    if not _konfig_da():
        print("Noch nicht eingerichtet — der Assistent startet.\n")
        from alphecca import setup
        if setup.main([]) != 0:
            return 2
    try:
        chat = _chat(args.backend)
    except registry.RegistryFehler as exc:
        print(f"FEHLER: {exc}")
        return 2
    if args.verlauf_loeschen:
        print(f"{chat.verlauf_loeschen(args.chat)} Zeilen aus Chat '{args.chat}' gelöscht")
        return 0
    prompt = " ".join(args.text).strip()
    bild_pfad = None
    if "@bild:" in prompt:
        from alphecca import vision
        prompt, bild_pfad = vision.marker_heraus(prompt)
        if not prompt:
            prompt = "Was ist auf diesem Bild zu sehen?"
    if not prompt:
        print("FEHLER: kein Text. Beispiel: alphecca chat \"Wie spät ist es?\"")
        return 2
    try:
        antwort = chat.antworten(args.chat, prompt, bild=bild_pfad)
    except RuntimeError as exc:
        print(f"FEHLER: {exc}")
        return 1
    print(antwort.text)
    if antwort.bild:
        print(f"bild: {antwort.bild}")
    print(antwort.zeile(), file=sys.stderr)
    return 0


def cmd_setup(args) -> int:
    from alphecca import setup
    weiter = []
    for name in ("lokal", "cloud", "preset", "url", "model", "name", "key_env", "zeigen"):
        wert = getattr(args, name, None)
        if wert is True:
            weiter.append(f"--{name}")
        elif isinstance(wert, str) and wert:
            weiter += [f"--{name}", wert]
    return setup.main(weiter)


def cmd_serve(args) -> int:
    """Dashboard im Browser — der Windows-Nutzer soll kein Terminal sehen müssen."""
    from alphecca import web
    return web.starten(host=getattr(args, "host", "127.0.0.1"),
                       port=getattr(args, "port", 8765),
                       offen=getattr(args, "offen", False))


def cmd_doctor(args) -> int:
    """doctor.main() liest sys.argv — dort darf NICHT "doctor" stehen.

    Erster Versuch: sys.argv = [prog, "doctor"] gesetzt. Ergebnis: die Ausgabe meldete
    "Backend 'doctor' steht nicht in backends.json", weil doctor.main jedes Argument ohne
    Bindestrich als Backend-Alias nimmt.
    """
    return _doctor_mit(["--json"] if args.json else [])


def _doctor_mit(werte: List[str]) -> int:
    """doctor.main liest sys.argv — hier kontrolliert setzen statt zu duplizieren."""
    alt = sys.argv
    sys.argv = [alt[0]] + list(werte)
    try:
        from alphecca import doctor
        return doctor.main()
    finally:
        sys.argv = alt


def cmd_backend(args) -> int:
    from alphecca import registry
    if args.aktion in (None, "list"):
        try:
            aliase = registry.alle()
            standard = registry.default()
        except registry.RegistryFehler as exc:
            print(f"FEHLER: {exc}")
            return 2
        print(f"{len(aliase)} Backend(s), Standard: {standard}")
        for alias in aliase:
            e = registry.eintrag(alias) or {}
            marke = "*" if alias == standard else " "
            print(f"{marke} {alias:<14} {e.get('base_url', '?'):<34} "
                  f"{e.get('model', '?'):<32} tier={e.get('tier', 'slim')} "
                  f"ctx={e.get('n_ctx') or 'auto'}")
        return 0

    if args.aktion == "test":
        return _doctor_mit([args.name] if args.name else [])

    if args.aktion == "default":
        if not args.name:
            print("FEHLER: welches Backend? alphecca backend default NAME")
            return 2
        return _backend_schreiben(args.name, "default")

    if args.aktion == "remove":
        if not args.name:
            print("FEHLER: welches Backend? alphecca backend remove NAME")
            return 2
        return _backend_entfernen(args.name)

    if args.aktion == "add":
        from alphecca import setup
        weiter = ["--name", args.name] if args.name else []
        if args.url:
            weiter += ["--url", args.url]
        if args.model:
            weiter += ["--model", args.model]
        if args.key_env:
            weiter += ["--key-env", args.key_env]
        if args.lokal:
            weiter.append("--lokal")
        else:
            weiter.append("--cloud")
        return setup.main(weiter)

    print(f"FEHLER: unbekannte Aktion '{args.aktion}' (list, test, add, default, remove)")
    return 2


def _backend_schreiben(alias: str, feld: str) -> int:
    from alphecca import pfade, registry
    pfad = pfade.config_pfad()
    if not pfad.exists():
        print("FEHLER: keine backends.json — erst 'alphecca setup'.")
        return 2
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    if alias not in (daten.get("backends") or {}):
        print(f"FEHLER: '{alias}' gibt es nicht. Vorhanden: {', '.join(sorted(daten.get('backends') or {}))}")
        return 2
    daten[feld] = alias
    pfad.write_text(json.dumps(daten, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Standard-Backend: {alias}")
    return 0


def _backend_entfernen(alias: str) -> int:
    from alphecca import pfade
    pfad = pfade.config_pfad()
    if not pfad.exists():
        print("FEHLER: keine backends.json")
        return 2
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    backend = daten.get("backends") or {}
    if alias not in backend:
        print(f"FEHLER: '{alias}' gibt es nicht")
        return 2
    if len(backend) <= 1:
        print("FEHLER: das letzte Backend bleibt — sonst wäre alphecca unbenutzbar")
        return 2
    del backend[alias]
    if daten.get("default") == alias:
        daten["default"] = sorted(backend)[0]
    pfad.write_text(json.dumps(daten, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] '{alias}' entfernt, Standard: {daten['default']}")
    return 0


def cmd_memory(args) -> int:
    from alphecca import gedaechtnis, registry, vektoren
    if args.aktion in (None, "list"):
        conn = _db()
        try:
            vektoren.stand(conn)             # legt die Tabelle an, bevor sie abgefragt wird
            zeilen = list(conn.execute(
                "select n.id, n.text, n.bereich, n.chat_id, "
                "(select count(*) from vektoren v where v.notiz_id = n.id), "
                "n.status, n.ersetzt_durch "
                "from notizen n order by n.id"))
            stand = vektoren.stand(conn)
        finally:
            conn.close()
        aktiv = sum(1 for z in zeilen if z[5] == "aktiv")
        print(f"{len(zeilen)} Fakt(en), {aktiv} aktiv — {stand['vektoren']} eingebettet "
              f"({stand['dim']} Dimensionen, {stand['modell'] or '-'})")
        for nid, text, bereich, chat_id, vek, status, ersetzt_durch in zeilen:
            herkunft = "global" if bereich == "global" else f"chat:{chat_id}"
            marke = "" if status == "aktiv" else f"  (ersetzt durch #{ersetzt_durch})"
            print(f"  #{nid:<4} [{'V' if vek else ' '}] {herkunft:<14} {text[:90]}{marke}")
        if not zeilen:
            print("  (nichts — Fakten entstehen im Gespräch: 'ich heiße …', 'ich esse gern …')")
        return 0

    if args.aktion == "search":
        frage = " ".join(args.text).strip()
        if not frage:
            print("FEHLER: wonach suchen? alphecca memory search \"was esse ich gern\"")
            return 2
        from alphecca.chat import _einbetter
        einbetter = _einbetter()
        conn = _db()
        try:
            block = gedaechtnis.block(conn, args.chat, frage, 4000, einbetter)
            treffer = vektoren.aehnliche(conn, frage, (einbetter or {}).get("basis", ""),
                                         (einbetter or {}).get("modell", "")) if einbetter else {}
        finally:
            conn.close()
        print(f"Frage: {frage}")
        print(f"Embeddings: {'ja (' + einbetter['modell'] + ')' if einbetter else 'nein — nur Stichwörter'}")
        if treffer:
            print("Vektor-Treffer:")
            for nid, wert in sorted(treffer.items(), key=lambda kv: -kv[1])[:10]:
                print(f"  #{nid:<4} {wert:.3f}")
        print(f"Im Prompt landet:\n{block or '  (nichts)'}")
        return 0

    if args.aktion == "add":
        text = " ".join(args.text).strip()
        if not text:
            print("FEHLER: was merken? alphecca memory add \"ich trinke keinen Kaffee\"")
            return 2
        from alphecca.chat import _einbetter
        conn = _db()
        try:
            neu = gedaechtnis.ablegen(conn, text, args.chat,
                                      "global" if args.global_ else "chat", _einbetter())
            conn.commit()
        finally:
            conn.close()
        print("[OK] gemerkt" if neu else "[INFO] kannte ich schon")
        return 0

    if args.aktion == "forget":
        from alphecca import gedaechtnis
        if not args.id and args.text:
            try:
                args.id = int(args.text[0])
            except (TypeError, ValueError):
                args.id = None
        if not args.id:
            print("FEHLER: welche ID? alphecca memory list zeigt sie")
            return 2
        conn = _db()
        try:
            anzahl = gedaechtnis.loeschen(conn, args.id)     # Notiz + Vektor
            conn.commit()
        finally:
            conn.close()
        print(f"[OK] {anzahl} Fakt(en) gelöscht" if anzahl else "[INFO] ID nicht gefunden")
        return 0 if anzahl else 1

    if args.aktion == "verdichten":
        return _memory_verdichten(args)

    print(f"FEHLER: unbekannte Aktion '{args.aktion}' (list, search, add, forget, verdichten)")
    return 2


def _memory_verdichten(args) -> int:
    """Fakten derselben Art zu einer Zeile zusammenfassen — auf Befehl, mit Modell (Issue #43).

    Der teure Weg läuft **nur hier**: unterhalb der Schwelle und im Trockenlauf wird kein Backend
    angefasst. Ohne Backend bleibt das Gedächtnis, wie es ist, und der Befehl sagt das — statt
    etwas zu erfinden.
    """
    from alphecca import gedaechtnis
    schwelle = args.schwelle or gedaechtnis.VERDICHTEN_AB      # 0 = Standard (50)
    conn = _db()
    try:
        zahl = gedaechtnis.aktive(conn, args.chat)
        gruppen = gedaechtnis.verdichtbare_gruppen(conn, args.chat)
        if args.trocken:
            print(f"{zahl} aktive Fakten, {len(gruppen)} Gruppe(n) mit mehr als einem Fakt "
                  f"(Schwelle {schwelle}) — Trockenlauf, kein Modellaufruf")
            for art, zeilen in gruppen:
                print(f"  {art} ({len(zeilen)}):")
                for notiz_id, text in zeilen:
                    print(f"    #{notiz_id:<4} {text[:90]}")
            if not gruppen:
                print("  (nichts zu verdichten)")
            return 0
        if zahl < schwelle:
            print(f"[INFO] {zahl} aktive Fakten — Verdichten lohnt erst ab {schwelle}. "
                  f"Der Block bleibt, wie er ist; nichts angefasst.")
            return 0
        if not gruppen:
            print(f"[INFO] {zahl} aktive Fakten, aber keine Art hat mehr als einen Fakt — "
                  f"nichts zu verdichten.")
            return 0
        try:
            haben_backend = bool(registry.alle())
        except registry.RegistryFehler:
            haben_backend = False
        if not haben_backend:
            print("FEHLER: Verdichten braucht ein Modell. Einmal einrichten: alphecca setup "
                  "(ohne Backend bleibt das Gedächtnis, wie es ist)")
            return 2
        from alphecca.chat import Chat, _einbetter
        chat = Chat(args.backend or None)

        def verdichter(prompt: str) -> str:
            return chat.einmal(prompt, system="Du verdichtest Notizen zu einer Zeile. "
                                              "Antworte nur mit dieser Zeile.")
        try:
            ergebnis = gedaechtnis.verdichten(conn, args.chat, verdichter, schwelle,
                                              _einbetter())
        except RuntimeError as exc:
            print(f"FEHLER: {exc}")
            return 1
        conn.commit()
    finally:
        conn.close()
    print(f"[OK] {ergebnis['verdichtet']} von {ergebnis['gruppen']} Gruppe(n) verdichtet "
          f"({ergebnis['rufe']} Modellaufruf(e)) — alte Fakten stehen als 'ersetzt' in der "
          f"Datenbank, nichts gelöscht")
    if ergebnis["verdichtet"] < ergebnis["gruppen"]:
        print("     verworfene Antworten (leer, zu lang oder unverändert) ändern nichts")
    return 0


def cmd_chats(args) -> int:
    if args.aktion in (None, "list"):
        conn = _db()
        try:
            zeilen = list(conn.execute(
                "select chat_id, count(*), max(ts) from verlauf group by chat_id "
                "order by max(ts) desc"))
        finally:
            conn.close()
        if not zeilen:
            print("(keine Chats)")
            return 0
        import datetime
        for chat_id, anzahl, ts in zeilen:
            wann = datetime.datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M")
            print(f"  {chat_id:<24} {anzahl:>5} Zeilen   zuletzt {wann}")
        return 0

    if args.aktion == "delete":
        conn = _db()
        try:
            if args.all:
                cur = conn.execute("delete from verlauf")
                conn.execute("delete from chat_backend")
                conn.commit()
                print(f"[OK] alle Chats gelöscht ({cur.rowcount} Zeilen)")
                return 0
            if not args.name:
                print("FEHLER: welcher Chat? alphecca chats delete ID (oder --all)")
                return 2
            cur = conn.execute("delete from verlauf where chat_id=?", (args.name,))
            conn.execute("delete from chat_backend where chat_id=?", (args.name,))
            conn.commit()
            print(f"[OK] {cur.rowcount} Zeilen aus '{args.name}' gelöscht")
            return 0
        finally:
            conn.close()

    print(f"FEHLER: unbekannte Aktion '{args.aktion}' (list, delete)")
    return 2


def cmd_config(args) -> int:
    from alphecca import pfade
    pfad = pfade.config_pfad()
    if args.aktion == "pfad" or args.aktion is None:
        print(f"Konfiguration: {pfad}")
        print(f"Datenordner   : {pfade.daten_ordner(erzeugen=False)}")
        print(f"Datenbank     : {pfade.db_pfad()}")
        print(f"Schlüssel     : {pfade.keys_pfad()}")
        return 0
    if args.aktion == "zeigen":
        if not pfad.exists():
            print("(keine backends.json)")
            return 0
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        # Keys nie anzeigen, auch nicht "nur zur Kontrolle"
        for eintrag in (daten.get("backends") or {}).values():
            if eintrag.get("api_key"):
                eintrag["api_key"] = "***"
        print(json.dumps(daten, indent=2, ensure_ascii=False))
        return 0
    print(f"FEHLER: unbekannte Aktion '{args.aktion}' (pfad, zeigen)")
    return 2


def cmd_telegram(args) -> int:
    """Telegram-Bridge starten. Ein Token = ein Poller: dasselbe Token nie zweimal laufen lassen."""
    from alphecca import telegram

    token = (getattr(args, "token", "") or "").strip() or os.environ.get("ALPHECCA_TG_TOKEN", "").strip()
    if not token:
        print("[FEHLER] Kein Token. Token von @BotFather holen und dann:\n"
              "         alphecca telegram --token <token>      (oder ALPHECCA_TG_TOKEN setzen)")
        print("Wichtig: ein Bot-Token darf nur EIN Poller benutzen — läuft derselbe Bot schon "
              "woanders, antwortet dieser hier nicht, sondern der andere.")
        return 2
    os.environ["ALPHECCA_TG_TOKEN"] = token                       # main() liest die Umgebung
    if getattr(args, "api", ""):
        os.environ["ALPHECCA_TG_API"] = args.api
    try:
        return telegram.main()
    except KeyboardInterrupt:
        print("\n[--] beendet")
        return 0


def cmd_einbetten(args) -> int:
    """Embedding-Modell holen und als lokalen Server starten — CPU oder GPU (Vulkan)."""
    from alphecca import einbetten, pfade, registry

    if getattr(args, "stop", False):
        beendet = einbetten.stoppen()
        print("[OK] Embedding-Server gestoppt" if beendet else "[--] er lief nicht")
        return 0

    stand = einbetten.stand()
    if getattr(args, "status", False) or (stand.get("laeuft") and not getattr(args, "neu", False)):
        print("Embedding-Server:")
        server = stand.get("server") or {}
        if stand.get("laeuft"):
            print(f"  [OK] läuft auf Port {server.get('port')} · {server.get('geraet')} · "
                  f"{server.get('dim')} Dim. · {server.get('start')}")
            print(f"       {server.get('url')}")
        else:
            print("  [--] läuft nicht")
        print("Modelle im Datenordner:")
        if stand["installiert"]:
            for eintrag in stand["installiert"]:
                print(f"  {eintrag['key']:16} {eintrag['mb']:7.1f} MB · {eintrag['dim']} Dim. · "
                      f"{eintrag['sprachen']}")
        else:
            print("  keine — 'alphecca einbetten' lädt eine")
        print(f"\nOrdner: {einbetten.ordner()}")
        if getattr(args, "status", False):
            return 0

    modell = getattr(args, "modell", None) or einbetten.STANDARD_MODELL
    geraet = "gpu" if getattr(args, "gpu", False) else "cpu"
    eintrag = einbetten.MODELLE.get(modell, {})
    if eintrag:
        print(f"[..] {eintrag['titel']}")
        print(f"[..] Gerät: {geraet.upper()}"
              + ("" if geraet == "cpu" else " (Vulkan — braucht einen Grafiktreiber mit Vulkan)"))
    letzte = {"": 0}

    def fortschritt(was: str, geholt: int, gesamt: int) -> None:
        if not gesamt:
            return
        if geholt == gesamt or geholt - letzte.get(was, 0) > 25_000_000:
            letzte[was] = geholt
            print(f"     {was}: {geholt / 1e6:6.1f} / {gesamt / 1e6:.0f} MB", flush=True)

    try:
        info = einbetten.starten(modell, geraet, fortschritt=fortschritt)
    except einbetten.EinbettFehler as exc:
        print(f"[FEHLER] {exc}")
        return 1
    print(f"\n[OK] Embedding-Server läuft: {info['url']} · {info['dim']} Dim. · {info['geraet']}")

    # In backends.json eintragen, damit Gedächtnis und Dashboard ihn benutzen.
    ziel = pfade.config_pfad()
    daten = {}
    if ziel.exists():
        try:
            daten = json.loads(ziel.read_text(encoding="utf-8")) or {}
        except (ValueError, OSError):
            daten = {}
    daten["einbetten"] = {"art": "lokal", "modell": info["modell_key"], "geraet": geraet,
                          "port": info["port"]}
    registry.schreiben(daten)

    proben = ["Die Kündigungsfrist beträgt drei Monate.", "Ich trinke morgens Kaffee."]
    vektoren = None
    t0 = time.time()
    try:
        from alphecca import vektoren as vek
        vektoren = vek.einbetten(proben, info["url"], info["modell_key"])
    except Exception:                                                     # noqa: BLE001
        vektoren = None
    if vektoren:
        print(f"[OK] Probe: {len(vektoren[0])} Dimensionen in {1000 * (time.time() - t0):.0f} ms")
        print(f"     eingetragen in {ziel.name} — Gedächtnis sucht jetzt semantisch.")
    else:
        print("[WARN] Server läuft, aber die Probe kam nicht zurück — 'alphecca doctor' prüfen.")
        return 1
    return 0


def cmd_version(args) -> int:
    import platform
    from alphecca import __version__, pfade
    print(f"alphecca {__version__} | Python {platform.python_version()} | "
          f"{platform.system()} {platform.release()}")
    print(f"Datenordner: {pfade.daten_ordner(erzeugen=False)}")
    return 0


def cmd_update(args, root: Optional[Path] = None) -> int:
    """Verbesserungen einspielen: nur in einer Git-Kopie, nur fast-forward, danach Tests."""
    root = Path(root) if root else Path(__file__).resolve().parent.parent
    if not (root / ".git").exists():
        print("FEHLER: keine Git-Kopie — bitte das neue Zip entpacken oder das Repo klonen.")
        return 2
    print(f"[git] {root}")
    remote = subprocess.run(["git", "remote"], cwd=root, capture_output=True, text=True)
    if not (remote.stdout or "").strip():
        print("FEHLER: kein Git-Remote eingetragen — wahrscheinlich eine Zip-Installation.")
        print("        Update dann per neuem Zip, oder einmalig: "
              "git remote add origin <repo-url> && git fetch")
        return 2
    holen = subprocess.run(["git", "pull", "--ff-only"], cwd=root, capture_output=True, text=True)
    print(holen.stdout.strip() or holen.stderr.strip())
    if holen.returncode != 0:
        print("FEHLER: pull abgebrochen (lokale Änderungen?). Nichts verändert.")
        return 1
    print("[tests] laufen lassen …")
    test = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "alphecca/tests",
                           "-t", "."], cwd=root, capture_output=True, text=True)
    letzte = (test.stderr or "").strip().splitlines()[-1:]
    print("[tests] " + (" ".join(letzte) or "keine Ausgabe"))
    if test.returncode != 0:
        print("FEHLER: Tests rot — die neue Version ist da, aber prüfen lohnt sich.")
        return 1
    print("[OK] aktualisiert")
    return 0


# --------------------------------------------------------------------------- Gerüst

def bauen() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="alphecca",
        description="Schlanker Agent mit eigenem Backend: chatten und verwalten.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Rückgabewerte")[0])
    unter = p.add_subparsers(dest="befehl")

    c = unter.add_parser("chat", help="ein Turn oder ein Chat")
    c.add_argument("chat", nargs="?", default="cli", help="Chat-ID (Standard: cli)")
    c.add_argument("text", nargs="*", help="der Prompt")
    c.add_argument("--backend", "-b", help="Backend-Alias")
    c.add_argument("--verlauf-loeschen", action="store_true")
    c.set_defaults(funktion=cmd_chat)

    s = unter.add_parser("setup", help="Backend einrichten")
    s.add_argument("--lokal", action="store_true")
    s.add_argument("--cloud", action="store_true")
    s.add_argument("--preset")
    s.add_argument("--url")
    s.add_argument("--model")
    s.add_argument("--name")
    s.add_argument("--key-env", dest="key_env")
    s.add_argument("--zeigen", action="store_true")
    s.set_defaults(funktion=cmd_setup)

    d = unter.add_parser("doctor", help="Diagnose")
    d.add_argument("--json", action="store_true")
    d.set_defaults(funktion=cmd_doctor)

    b = unter.add_parser("backend", help="Backends verwalten")
    b.add_argument("aktion", nargs="?", choices=["list", "test", "add", "default", "remove"])
    b.add_argument("name", nargs="?")
    b.add_argument("--url")
    b.add_argument("--model")
    b.add_argument("--key-env", dest="key_env")
    b.add_argument("--lokal", action="store_true")
    b.set_defaults(funktion=cmd_backend)

    m = unter.add_parser("memory", help="Gedächtnis ansehen und korrigieren")
    m.add_argument("aktion", nargs="?",
                   choices=["list", "search", "add", "forget", "verdichten"])
    m.add_argument("text", nargs="*")
    m.add_argument("--chat", "-c", default="cli")
    m.add_argument("--id", type=int)
    m.add_argument("--global", dest="global_", action="store_true",
                   help="Fakt gilt in allen Chats")
    m.add_argument("--schwelle", type=int, default=0,
                   help="Verdichten erst ab so vielen aktiven Fakten (Standard: 50)")
    m.add_argument("--trocken", action="store_true",
                   help="Verdichten nur zeigen, kein Modellaufruf")
    m.add_argument("--backend", help="Backend für das Verdichten (Standard: das eingestellte)")
    m.set_defaults(funktion=cmd_memory)

    ch = unter.add_parser("chats", help="Chats ansehen und löschen")
    ch.add_argument("aktion", nargs="?", choices=["list", "delete"])
    ch.add_argument("name", nargs="?")
    ch.add_argument("--all", action="store_true")
    ch.set_defaults(funktion=cmd_chats)

    cf = unter.add_parser("config", help="Konfiguration")
    cf.add_argument("aktion", nargs="?", choices=["pfad", "zeigen"])
    cf.set_defaults(funktion=cmd_config)

    for name, hilfe in (("serve", "Dashboard im Browser starten"),
                        ("ui", "dasselbe wie serve")):
        w = unter.add_parser(name, help=hilfe)
        w.add_argument("--port", type=int, default=8765)
        w.add_argument("--host", default="127.0.0.1")
        w.add_argument("--offen", action="store_true", help="Browser gleich öffnen")
        w.set_defaults(funktion=cmd_serve)

    tg = unter.add_parser("telegram", help="Telegram-Bridge starten (Long-Poll)")
    tg.add_argument("--token", default="", help="Bot-Token von @BotFather (oder ALPHECCA_TG_TOKEN)")
    tg.add_argument("--api", default="", help="API-Basis (nur für Tests)")
    tg.set_defaults(funktion=cmd_telegram)

    eb = unter.add_parser("einbetten", help="Embedding-Modell laden und starten (CPU oder GPU)")
    eb.add_argument("--modell", choices=sorted(_modell_namen()), help="welches Modell")
    eb.add_argument("--gpu", action="store_true", help="über Vulkan auf die Grafikkarte")
    eb.add_argument("--stop", action="store_true", help="Server beenden")
    eb.add_argument("--status", action="store_true", help="nur zeigen, was da ist")
    eb.add_argument("--neu", action="store_true", help="auch wenn schon einer läuft")
    eb.set_defaults(funktion=cmd_einbetten)

    unter.add_parser("version", help="Version und Plattform").set_defaults(funktion=cmd_version)
    unter.add_parser("update", help="git pull + Tests").set_defaults(funktion=cmd_update)

    h = unter.add_parser("hilfe", help="diese Übersicht")
    h.set_defaults(funktion=lambda a: (print(__doc__), 0)[1])
    return p


def main(argv: Optional[List[str]] = None) -> int:
    konsole.utf8()
    konsole.verlange_python()
    werte = list(sys.argv[1:] if argv is None else argv)
    if not werte:                                   # Doppelklick auf die Exe
        try:
            registry.default()                      # wirft RegistryFehler, wenn nichts da ist
        except registry.RegistryFehler:
            return cmd_chat(argparse.Namespace(chat="cli", text=[], backend=None,
                                               verlauf_loeschen=False))   # Assistent
        print("alphecca — ein Agent, der dein eigenes Modell benutzt.\n")
        print("  alphecca serve --offen     Dashboard im Browser (Chat + Gedaechtnis)")
        print("  alphecca \"Sag nur: ok\"     ein Turn in der Konsole")
        print("  alphecca setup             Backend einrichten")
        print("  alphecca doctor            pruefen, was fehlt")
        print("\nAlle Befehle:  alphecca hilfe")
        return 2
    if werte[0] in ("-h", "--help", "help"):
        bauen().print_help()
        return 0
    if werte[0] not in BEFEHLE:                     # Kurzform: alphecca "Sag nur: ok"
        alias, chat_id, loeschen = None, "cli", False
        while werte and werte[0].startswith("-"):    # Altaufrufe weiter unterstützen
            if werte[0] == "--backend" and len(werte) > 1:
                alias, werte = werte[1], werte[2:]
            elif werte[0] == "--chat" and len(werte) > 1:
                chat_id, werte = werte[1], werte[2:]
            elif werte[0] == "--verlauf-loeschen":
                loeschen, werte = True, werte[1:]
            else:
                break
        return cmd_chat(argparse.Namespace(chat=chat_id, text=werte, backend=alias,
                                           verlauf_loeschen=loeschen))
    parser = bauen()
    # parse_known_args statt parse_args: Python 3.11 schluckt ein Positionsargument, das hinter
    # einem Schalter steht ("memory add --global 'text'"), und bricht mit "unrecognized arguments"
    # ab. Ab 3.12 geht es. Also Reste einsammeln — aber nur, wo sie hingehören.
    args, reste = parser.parse_known_args(werte)
    if any(r.startswith("-") for r in reste):
        print("FEHLER: unbekannte Option: " + " ".join(r for r in reste if r.startswith("-")))
        return 2
    if reste:
        if isinstance(getattr(args, "text", None), list):
            args.text = list(args.text) + reste
        elif getattr(args, "name", None) in (None, ""):
            args.name = " ".join(reste)
        else:
            print("FEHLER: unbekannte Argumente: " + " ".join(reste))
            return 2
    if not getattr(args, "funktion", None):
        parser.print_help()
        return 2
    try:
        return int(args.funktion(args) or 0)
    except registry.RegistryFehler as exc:
        # Erster Start ohne backends.json: eine Anleitung, kein Traceback.
        print(f"FEHLER: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
