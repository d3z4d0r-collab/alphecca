"""Bildwünsche: freundlich erklären, was fehlt — statt ein Bild zu erfinden.

alphecca in dieser Version erzeugt keine Bilder. Wenn jemand danach fragt, gibt es drei
Möglichkeiten, und nur eine ist ehrlich: sagen, dass eine Bild-Quelle fehlt, und den Weg dorthin
zeigen. Ein Modell, das hier einfach antwortet, erfindet entweder ein Bild (geht nicht) oder
einen Link (falsch).

Deshalb läuft die Antwort **vor** dem Modellaufruf: kein Tokenverbrauch, keine Halluzination,
und sie funktioniert auch dann, wenn das Text-Backend gerade nicht erreichbar ist.

Erkannt werden zwei Quellen:
- eine ComfyUI-Instanz (Adresse aus der Konfiguration oder ALPHECCA_COMFY_URL, kurz angetestet)
- ein TAMS-Token (TENSORART_TOKEN / TAMS_API_KEY oder `config:`-Verweis in backends.json)

Ist eine Quelle da, sagt alphecca das ehrlich — und dass die Bildwerkzeuge noch fehlen.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional

from alphecca import links, pfade, registry

# Absicht statt Stichwort: "Bild" allein reicht nicht (Vorbild, Bildschirm, Bilderrätsel).
# Verben als STAMM ohne Wortende-Anker: "generier" trifft generiere, generieren, generiert —
# mit \b am Ende hätte "Kannst du ein Foto … generieren?" nicht ausgelöst.
_VERB = (r"(zeichne|zeichn|male|mal|generier|erzeug|erstell|render|draw|generate|paint|create|mach)")
_NOUN = (r"(bild|bilder|foto|fotos|image|images|picture|illustration|grafik|banner|logo|"
         r"avatar|wallpaper)")
BILD_ABSICHT = re.compile(
    rf"\b{_VERB}[a-z]*\b[^.!?]{{0,40}}?\b{_NOUN}\b"
    rf"|\b{_NOUN}\b[^.!?]{{0,40}}?\b(bitte|{_VERB})",
    re.I)

# Zeichenverben sind für sich schon eindeutig: "zeichne einen Drachen im Schnee" nennt weder
# Bild noch Foto. Aber Vorsicht bei "mal" — "Sag mal, wie spät ist es?" ist keine Bildbitte,
# deshalb steht dort nur "male" und nicht der nackte Stamm.
# Aufforderung, nicht Stimmung: "Male mir ein Haus" (Satzanfang) oder "kannst du einen Drachen
# zeichnen?" (Modalverb). Damit fällt "Wie male ich mir die Zukunft aus?" raus — figurativ, keine
# Bildbitte. "Sag mal, …" fällt ohnehin raus, weil "mal" hier nie als Verb gilt.
ZEICHEN_ABSICHT = re.compile(
    r"(?:^|[.!?]\s*)(zeichne|male|skizziere|rendere|draw|paint|sketch)\b"
    r"|\b(kannst|könntest|kann|können|würdest|soll|sollte|möchtest|willst|bitte)\b"
    r"[^.!?]{0,30}?\b(zeichnen|malen|skizzieren|rendern|draw|paint)\b", re.I)

STANDARD_COMFY = "http://127.0.0.1:8188"


@dataclass
class BildLage:
    comfy_url: str = ""
    comfy_erreichbar: bool = False
    tams_token: str = ""
    tams_quelle: str = ""

    @property
    def quelle_gefunden(self) -> bool:
        return bool(self.comfy_erreichbar or self.tams_token)


def _bild_block() -> Dict[str, Any]:
    """Optionaler "bild"-Block in backends.json (fehlt bei den meisten Nutzern)."""
    try:
        daten = json.loads(pfade.config_pfad().read_text(encoding="utf-8"))
    except Exception:                                                 # noqa: BLE001
        return {}
    block = daten.get("bild")
    return block if isinstance(block, dict) else {}


def quell_block() -> Dict[str, Any]:
    """Der optionale "bild"-Block aus backends.json (comfy_url, checkpoint, breite, hoehe …)."""
    return _bild_block()


def _comfy_erreichbar(url: str) -> bool:
    if not url:
        return False
    ziel = url.rstrip("/") + "/system_stats"
    try:
        with urllib.request.urlopen(ziel, timeout=1.5) as antwort:     # noqa: S310
            return 200 <= getattr(antwort, "status", 200) < 400
    except (urllib.error.URLError, OSError, ValueError):
        return False


def lage() -> BildLage:
    """Was ist an Bildquellen vorhanden — und antwortet es wirklich?"""
    block = _bild_block()
    url = (os.environ.get("ALPHECCA_COMFY_URL") or block.get("comfy_url") or STANDARD_COMFY).strip()
    token = (os.environ.get("TENSORART_TOKEN") or os.environ.get("TAMS_API_KEY") or "").strip()
    quelle = "Umgebung" if token else ""
    if not token and block.get("api_key"):
        # Verweis wie "config:mein-key" über die Registry auflösen
        try:
            token = str(registry.api_key({"api_key": str(block["api_key"])}) or "").strip()
            quelle = "backends.json" if token else ""
        except Exception:                                             # noqa: BLE001
            token = ""
    return BildLage(comfy_url=url, comfy_erreichbar=_comfy_erreichbar(url),
                    tams_token=token, tams_quelle=quelle)


def hinweis_text(l: Optional[BildLage] = None) -> str:
    """Die freundliche Antwort. Kein Modell, keine Zahlen, keine Versprechen."""
    l = l or lage()
    ziel = links.bilder_link()
    if l.comfy_erreichbar:
        return (f"Bilder kann ich in dieser Version noch nicht erzeugen — aber ich sehe eine "
                f"ComfyUI-Instanz unter {l.comfy_url}. Die Bildwerkzeuge sind noch nicht "
                f"eingebaut; bis dahin kannst du sie direkt dort nutzen.")
    if l.tams_token:
        return (f"Bilder kann ich in dieser Version noch nicht erzeugen. Ein TAMS-Zugang ist "
                f"gesetzt ({l.tams_quelle}) — die Bildwerkzeuge sind aber noch nicht eingebaut. "
                f"Direkt nutzen: {ziel}")
    return (f"Bilder kann ich nicht selbst erzeugen — mir fehlt eine Bild-Quelle.\n\n"
            f"Zwei Wege:\n"
            f"• ComfyUI auf deinem Rechner: dann reicht die Adresse "
            f"(Standard {STANDARD_COMFY}).\n"
            f"• Ohne lokale Instanz: eine TAMS-API. Token erstellen unter {ziel} "
            f"(Doku: {links.TAMS_DOKU}) und als TENSORART_TOKEN setzen.\n\n"
            f"Die Bildwerkzeuge sind in dieser alphecca-Version noch nicht eingebaut — "
            f"ich sage dir lieber, was fehlt, als ein Bild zu erfinden.")


def bild_absicht(prompt: str) -> bool:
    """Ist das ein Bildwunsch? (Absicht, nicht Stichwort — siehe Muster oben.)"""
    text = prompt or ""
    return bool(BILD_ABSICHT.search(text) or ZEICHEN_ABSICHT.search(text))


# "Mach mir ein Bild von einer Katze" -> "einer Katze". Das Modell soll malen, was gemeint ist,
# nicht die Bestellung mitmalen: "a picture of a cat" im Prompt kostet Qualität.
# Zwei Schritte, weil ein einziger Ausdruck zu gierig wird:
#   "Generiere bitte ein Logo für alphecca" -> "ein Logo für alphecca"  (Logo ist das Motiv!)
#   "Mach mir ein Bild von einer Katze"   -> "einer Katze"
_KOPF = re.compile(
    r"^\s*(?:bitte\s+)?(?:(?:kannst|könntest|würdest|magst)\s+du\s+)?(?:mir\s+)?"
    r"(?:bitte\s+)?(?:(?:zeichne|zeichnen|male|malen|generiere|generieren|erzeuge|erzeugen|"
    r"erstelle|erstellen|render|draw|paint|create|generate|mach|machen)\s+)?"
    r"(?:mir\s+)?(?:bitte\s+)?(?:einmal\s+)?", re.I)
# Gattungswort nur weg, wenn ein Motiv folgt ("Bild von X"), nicht wenn es das Motiv ist.
_GATTUNG = re.compile(
    r"^(?:ein(?:e|en|em|er)?\s+|zwei\s+|drei\s+)?"
    r"(?:bild|bilder|foto|fotos|image|images|picture|illustration|grafik|wallpaper)\s+"
    r"(?:von|über|mit|of)\s+", re.I)


def prompt_bereinigen(prompt: str) -> str:
    """Die Bestellung vom Motiv trennen. Fällt nichts übrig, bleibt der Originaltext."""
    text = (prompt or "").strip()
    sauber = _KOPF.sub("", text, count=1)
    sauber = _GATTUNG.sub("", sauber, count=1).strip(" .!?:,")
    return sauber if len(sauber) >= 3 else text


def bild_antwort(prompt: str) -> Optional[str]:
    """Antworttext, wenn ein Bild gewünscht ist — sonst None (Turn läuft normal weiter)."""
    if not bild_absicht(prompt):
        return None
    return hinweis_text()
