"""ComfyUI vor Ort: Bilder auf der GPU des Nutzers — kein Key, kein Abo, keine Credits.

Warum ComfyUI und nicht eine Cloud-API: ein Produkt, das fremde Schlüssel braucht, ist für die
meisten Nutzer tot (erst Account, dann Guthaben). ComfyUI läuft beim Nutzer, kostet Strom statt
Credits, und alphecca muss nichts weitergeben als den Prompt.

Der Ablauf ist der offizielle HTTP-Weg von ComfyUI, nur ohne jede Bibliothek:

  1. GET  /system_stats                       lebt die Instanz?
  2. GET  /object_info/CheckpointLoaderSimple welche Checkpoints sind da?
  3. POST /prompt        {workflow}           Auftrag einreihen -> prompt_id
  4. GET  /history/<id>                       warten, bis outputs stehen
  5. GET  /view?filename=…                    PNG herunterladen

Der Workflow ist der Standard-Text2Bild-Graph (Checkpoint → zwei CLIP-Text → Latent → KSampler →
VAEDecode → SaveImage). Kein Fremd-Workflow, keine eigenen Nodes: was der Nutzer in ComfyUI
installiert hat, bleibt seine Sache.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from alphecca import pfade

STANDARD_NEGATIV = ("text, watermark, signature, extra limbs, deformed hands, bad anatomy, "
                    "blurry, low quality")


@dataclass
class Bild:
    pfad: Optional[Path] = None
    fehler: str = ""
    sekunden: float = 0.0
    prompt_id: str = ""

    @property
    def ok(self) -> bool:
        return self.pfad is not None


def _url(basis: str, pfad: str, **parameter: Any) -> str:
    ziel = basis.rstrip("/") + pfad
    if parameter:
        ziel += "?" + urllib.parse.urlencode(parameter)
    return ziel


def _hol(basis: str, pfad: str, timeout: float = 5.0, **parameter: Any) -> bytes:
    with urllib.request.urlopen(_url(basis, pfad, **parameter), timeout=timeout) as antwort:  # noqa: S310
        return antwort.read()


def _json(basis: str, pfad: str, timeout: float = 5.0) -> Dict[str, Any]:
    return json.loads(_hol(basis, pfad, timeout).decode("utf-8"))


def checkpoints(basis: str) -> List[str]:
    """Welche Checkpoints hat die Instanz? Leer heißt: keiner installiert."""
    try:
        daten = _json(basis, "/object_info/CheckpointLoaderSimple", timeout=10.0)
        eintrag = daten.get("CheckpointLoaderSimple") or {}
        namen = (((eintrag.get("input") or {}).get("required") or {}).get("ckpt_name") or [[]])
        return [str(n) for n in (namen[0] or [])]
    except Exception:                                          # noqa: BLE001
        return []


def workflow(prompt: str, checkpoint: str, breite: int = 768, hoehe: int = 768,
             schritte: int = 20, seed: int = 0, negativ: str = STANDARD_NEGATIV,
             vorschau_name: str = "alphecca") -> Dict[str, Any]:
    """Standard-Text2Bild-Graph im API-Format von ComfyUI."""
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negativ, "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": int(breite), "height": int(hoehe), "batch_size": 1}},
        "3": {"class_type": "KSampler",
              "inputs": {"seed": int(seed), "steps": int(schritte), "cfg": 7.0,
                         "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0,
                         "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
                         "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": vorschau_name, "images": ["8", 0]}},
    }


def _einreihen(basis: str, graph: Dict[str, Any]) -> str:
    daten = json.dumps({"prompt": graph, "client_id": uuid.uuid4().hex}).encode("utf-8")
    req = urllib.request.Request(_url(basis, "/prompt"), data=daten, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as antwort:                            # noqa: S310
        ergebnis = json.loads(antwort.read().decode("utf-8"))
    if ergebnis.get("error"):
        raise RuntimeError(str(ergebnis.get("error"))[:300])
    return str(ergebnis.get("prompt_id") or "")


def _warten(basis: str, prompt_id: str, deckel_sekunden: float) -> Optional[Dict[str, Any]]:
    """Auf outputs warten. None heißt: Deckel erreicht."""
    ende = time.time() + deckel_sekunden
    while time.time() < ende:
        try:
            verlauf = _json(basis, f"/history/{prompt_id}", timeout=15.0)
        except Exception:                                          # noqa: BLE001
            verlauf = {}
        eintrag = verlauf.get(prompt_id) or {}
        if eintrag.get("outputs"):
            return eintrag
        if (eintrag.get("status") or {}).get("status_str") == "error":
            meldung = str((eintrag.get("status") or {}).get("messages"))[:300]
            raise RuntimeError(f"ComfyUI meldet Fehler: {meldung}")
        time.sleep(1.0)
    return None


def _bild_aus_verlauf(eintrag: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for knoten in (eintrag.get("outputs") or {}).values():
        for bild in knoten.get("images") or []:
            if bild.get("filename"):
                return bild
    return None


def erzeugen(prompt: str, basis: str, checkpoint: str = "", breite: int = 768,
             hoehe: int = 768, schritte: int = 20, seed: int = 0,
             deckel_sekunden: float = 240.0) -> Bild:
    """Ein Bild erzeugen und als PNG im Datenordner ablegen. Fehler kommen als Text zurück."""
    start = time.time()
    prompt = (prompt or "").strip()
    if not prompt:
        return Bild(fehler="Kein Prompt — beschreib kurz, was auf dem Bild sein soll.")
    if not checkpoint:
        vorhanden = checkpoints(basis)
        if not vorhanden:
            return Bild(fehler="ComfyUI ist erreichbar, aber es ist kein Checkpoint installiert "
                              "(Modelle in ComfyUI unter models/checkpoints legen).")
        checkpoint = vorhanden[0]
    if seed == 0:
        seed = int(time.time()) % 2_147_483_647
    try:
        prompt_id = _einreihen(basis, workflow(prompt, checkpoint, breite, hoehe, schritte, seed))
        if not prompt_id:
            return Bild(fehler="ComfyUI hat keinen Auftrag angenommen (keine prompt_id).",
                        sekunden=time.time() - start)
        eintrag = _warten(basis, prompt_id, deckel_sekunden)
        if eintrag is None:
            return Bild(fehler=f"Nach {int(deckel_sekunden)} s noch kein Ergebnis — läuft der "
                              f"Auftrag noch? (Prompt-ID {prompt_id})",
                        sekunden=time.time() - start, prompt_id=prompt_id)
        bild = _bild_aus_verlauf(eintrag)
        if not bild:
            return Bild(fehler="Fertig, aber ohne Bild in der Antwort.", sekunden=time.time() - start,
                        prompt_id=prompt_id)
        roh = _hol(basis, "/view", timeout=60.0, filename=bild["filename"],
                   subfolder=bild.get("subfolder", ""), type=bild.get("type", "output"))
        ordner = pfade.daten_ordner() / "bilder"
        ordner.mkdir(parents=True, exist_ok=True)
        ziel = ordner / f"{time.strftime('%Y%m%d-%H%M%S')}-{seed}.png"
        ziel.write_bytes(roh)
        return Bild(pfad=ziel, sekunden=time.time() - start, prompt_id=prompt_id)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:                                          # noqa: BLE001
            pass
        return Bild(fehler=f"ComfyUI antwortet HTTP {exc.code}: {detail}",
                    sekunden=time.time() - start)
    except Exception as exc:                                       # noqa: BLE001
        return Bild(fehler=f"{type(exc).__name__}: {exc}", sekunden=time.time() - start)


def lage(basis: str) -> Tuple[bool, List[str]]:
    """(erreichbar, checkpoints) — für Diagnose und Hinweise."""
    try:
        _json(basis, "/system_stats", timeout=2.0)
    except Exception:                                              # noqa: BLE001
        return False, []
    return True, checkpoints(basis)
