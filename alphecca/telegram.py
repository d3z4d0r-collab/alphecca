"""Telegram-Bridge: Long-Poll mit urllib, kein Framework, keine Abhängigkeit.

Ein Token = ein Poller. Wer alphecca neben einem anderen Bot laufen lässt, braucht einen
zweiten Token von @BotFather — sonst klauen sich die beiden die Updates.

Befehle:
  /start, /hilfe   Kurzanleitung
  /neu             Verlauf dieses Chats löschen (Gedächtnis bleibt)
  /backend [name]  Backend dieses Chats zeigen oder wechseln
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from alphecca import konsole, registry                              # noqa: E402

konsole.utf8()
konsole.verlange_python()
from alphecca.chat import Chat, alias_fuer_chat, alias_setzen       # noqa: E402

HILFE = ("alphecca — Agent mit deinem Backend.\n"
         "/neu — Verlauf löschen\n"
         "/backend — Backend zeigen\n"
         "/backend <name> — wechseln\n"
         "Backends: {namen}")


def _api(basis: str, token: str, methode: str, **felder) -> Dict[str, Any]:
    url = f"{basis.rstrip('/')}/bot{token}/{methode}"
    daten = json.dumps(felder).encode("utf-8")
    req = urllib.request.Request(url, data=daten,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as antwort:       # noqa: S310
        return json.loads(antwort.read().decode("utf-8"))


def text_aus_update(update: Dict[str, Any]) -> Optional[tuple[str, str]]:
    """(chat_id, text) oder None. Nur echte Textnachrichten, keine Kanäle, keine Bots."""
    nachricht = update.get("message") or update.get("edited_message") or {}
    text = nachricht.get("text")
    chat = nachricht.get("chat") or {}
    if not text or chat.get("type") == "channel":
        return None
    if (nachricht.get("from") or {}).get("is_bot"):
        return None
    chat_id = chat.get("id")
    return (str(chat_id), text.strip()) if chat_id is not None else None


def foto_aus_update(update: Dict[str, Any]) -> Optional[tuple[str, str, str]]:
    """(chat_id, Bildunterschrift, file_id) fuer eine Foto-Nachricht — sonst None.

    Telegram schickt mehrere Groessen; genommen wird die groesste (Breite x Hoehe).
    """
    nachricht = update.get("message") or {}
    fotos = nachricht.get("photo") or []
    chat = nachricht.get("chat") or {}
    if not fotos or chat.get("type") == "channel":
        return None
    if (nachricht.get("from") or {}).get("is_bot"):
        return None
    chat_id = chat.get("id")
    if chat_id is None:
        return None
    groesste = max(fotos, key=lambda f: int(f.get("width") or 0) * int(f.get("height") or 0))
    file_id = groesste.get("file_id")
    if not file_id:
        return None
    return str(chat_id), str(nachricht.get("caption") or "").strip(), str(file_id)


def lade_foto(basis: str, token: str, file_id: str, ordner: Path) -> Path:
    """Foto ueber getFile herunterladen und in den Bilder-Ordner legen."""
    angaben = _api(basis, token, "getFile", file_id=file_id)
    pfad_tg = str((angaben.get("result") or {}).get("file_path") or "").strip()
    if not pfad_tg:
        raise RuntimeError("Telegram lieferte keinen file_path")
    url = f"{basis.rstrip('/')}/file/bot{token}/{pfad_tg}"
    with urllib.request.urlopen(url, timeout=60) as antwort:          # noqa: S310
        roh = antwort.read()
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / (Path(pfad_tg).name or "foto.jpg")
    ziel.write_bytes(roh)
    return ziel


def befehl(chat_id: str, text: str, chats: Dict[str, Chat]) -> Optional[str]:
    """Befehle beantworten. None heißt: kein Befehl, das ist ein normaler Turn."""
    teile = text.split(maxsplit=1)
    cmd = teile[0].lower().split("@")[0]
    if cmd in ("/start", "/hilfe", "/help"):
        return HILFE.format(namen=", ".join(registry.alle()))
    if cmd == "/neu":
        n = chats[chat_id].verlauf_loeschen(chat_id)
        return f"{n} Zeilen Verlauf gelöscht. Gedächtnis bleibt."
    if cmd == "/backend":
        if len(teile) == 1:
            jetzt = alias_fuer_chat(chat_id)
            return f"Backend: {jetzt}\nVerfügbar: {', '.join(registry.alle())}"
        return alias_setzen(chat_id, teile[1].strip())
    return None


def chat_fuer(chat_id: str, chats: Dict[str, Chat]) -> Chat:
    """Chat-Objekt je Backend, damit der Doctor nicht pro Nachricht neu fragt."""
    alias = alias_fuer_chat(chat_id)
    if alias not in chats:
        chats[alias] = Chat(alias)
    return chats[alias]


def hole_updates(basis: str, token: str, offset: int, wartezeit: int = 30) -> List[Dict[str, Any]]:
    """Long-Poll. Antwortet der Server sofort leer (kaputter Proxy, Attrappe), kurz warten —
    sonst läuft die Schleife heiß und ein echter Bot fängt sich ein Ratenlimit ein."""
    beginn = time.time()
    antwort = _api(basis, token, "getUpdates", offset=offset, timeout=wartezeit,
                   allowed_updates=["message"])
    updates = antwort.get("result") or []
    if not updates and time.time() - beginn < 1.0:
        time.sleep(0.5)
    return updates


def sende_foto(basis: str, token: str, chat_id: str, pfad: str, untertitel: str = "") -> None:
    """Bild als Foto hochladen. Multipart von Hand — eine Bibliothek nur dafür wäre Unfug."""
    import uuid
    from pathlib import Path

    datei = Path(pfad)
    if not datei.is_file():
        sende(basis, token, chat_id, f"Bild gespeichert: {pfad}")
        return
    grenze = uuid.uuid4().hex
    teile = []
    for name, wert in (("chat_id", chat_id), ("caption", untertitel[:1000])):
        if wert:
            teile.append(f"--{grenze}\r\nContent-Disposition: form-data; name=\"{name}\""
                         f"\r\n\r\n{wert}\r\n".encode("utf-8"))
    teile.append(f"--{grenze}\r\nContent-Disposition: form-data; name=\"photo\"; "
                 f"filename=\"{datei.name}\"\r\nContent-Type: image/png\r\n\r\n"
                 .encode("utf-8") + datei.read_bytes() + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode("utf-8"))
    req = urllib.request.Request(f"{basis}/bot{token}/sendPhoto", data=b"".join(teile),
                                 method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={grenze}"})
    with urllib.request.urlopen(req, timeout=120) as antwort:            # noqa: S310
        antwort.read()


def sende(basis: str, token: str, chat_id: str, text: str) -> None:
    for stueck in [text[i:i + 4000] for i in range(0, len(text), 4000)] or [""]:
        _api(basis, token, "sendMessage", chat_id=chat_id, text=stueck)


def main() -> int:
    from alphecca import pfade
    if not pfade.config_pfad().exists():
        print("Noch nicht eingerichtet — der Assistent startet.\n")
        from alphecca import setup
        setup.main([])
        if not pfade.config_pfad().exists():
            return 2
    token = os.environ.get("ALPHECCA_TG_TOKEN", "").strip()
    if not token:
        print("FEHLER: ALPHECCA_TG_TOKEN fehlt (Token von @BotFather).")
        return 2
    basis = os.environ.get("ALPHECCA_TG_API", "https://api.telegram.org")
    chats: Dict[str, Chat] = {}
    offset = 0
    print(f"[TG] verbunden, Backends: {', '.join(registry.alle())}", flush=True)
    while True:
        try:
            for update in hole_updates(basis, token, offset):
                offset = max(offset, int(update.get("update_id", 0)) + 1)
                paar = text_aus_update(update)
                foto = foto_aus_update(update)
                if not paar and not foto:
                    continue
                if foto:
                    chat_id, text, file_id = foto
                    try:
                        from alphecca import pfade
                        pfad = lade_foto(basis, token, file_id,
                                         pfade.daten_ordner() / "tg-bilder")
                    except Exception as exc:                    # noqa: BLE001
                        sende(basis, token, chat_id,
                              f"Foto nicht geladen: {type(exc).__name__}: {exc}"[:800])
                        continue
                    try:
                        ergebnis = chat_fuer(chat_id, chats).antworten(
                            chat_id, text or "Was ist auf diesem Bild zu sehen?", bild=str(pfad))
                        sende(basis, token, chat_id, ergebnis.text)
                        print(ergebnis.zeile(), flush=True)
                    except Exception as exc:                    # noqa: BLE001
                        sende(basis, token, chat_id, f"Fehler: {type(exc).__name__}: {exc}"[:800])
                        print(f"[TG] Fehler: {type(exc).__name__}: {exc}", flush=True)
                    continue
                chat_id, text = paar
                antwort = befehl(chat_id, text, chats)
                if antwort is not None:
                    sende(basis, token, chat_id, antwort)
                    continue
                try:
                    ergebnis = chat_fuer(chat_id, chats).antworten(chat_id, text)
                    if ergebnis.bild:
                        sende_foto(basis, token, chat_id, ergebnis.bild, ergebnis.text)
                    else:
                        sende(basis, token, chat_id, ergebnis.text)
                    print(ergebnis.zeile(), flush=True)
                except Exception as exc:                        # noqa: BLE001
                    sende(basis, token, chat_id, f"Fehler: {type(exc).__name__}: {exc}"[:800])
                    print(f"[TG] Fehler: {type(exc).__name__}: {exc}", flush=True)
        except Exception as exc:                                # noqa: BLE001
            print(f"[TG] Poll-Fehler: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
