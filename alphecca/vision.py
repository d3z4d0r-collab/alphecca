"""Bilder als Eingabe — das, was „Vision" verspricht, wirklich einlösen.

Was hier passiert, ist absichtlich klein und nur Standardbibliothek: ein Bild wird eingelesen,
geprüft (Format per Magic Bytes, nicht per Dateiendung; Größe gedeckelt), und als `data:`-URL
in eine OpenAI-kompatible Chat-Nachricht gelegt. Das Senden selbst macht `chat.py`.

Drei Regeln:

1. **Nur was das Backend kann.** Meldet es keine Bildmodalität (`kann_bild`), wird das Bild gar
   nicht erst geschickt, sondern der Grund genannt — ein HTTP 400 oder ein Modell, das das Bild
   ignoriert und trotzdem antwortet, wäre schlimmer als ein ehrliches Nein.
2. **Das Bild gilt für den Turn.** Im Verlauf bleibt nur der Dateiname (`[Bild angehängt: …]`);
   eine Base64-Kopie in der Datenbank würde sie bei jedem weiteren Turn aufblähen.
3. **Kein Fremdpaket.** base64 und Pfad-Handling reichen; MIME wird an den ersten Bytes erkannt.
"""
from __future__ import annotations

import base64
import re
from pathlib import Path
from typing import Optional, Tuple

BILD_ENDUNGEN = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                 ".webp": "image/webp", ".gif": "image/gif"}
BILD_MIMES = set(BILD_ENDUNGEN.values())
MAX_BILD_BYTES = 6 * 1024 * 1024        # ein Foto, kein Rohscan
BILD_TOKENS = 320                        # grober Schätzer für die Quittung ohne usage-Angabe

_MARKER = re.compile(r"""@bild:(?:"([^"]+)"|'([^']+)'|(\S+))""")


def mime_aus_bytes(roh: bytes, name: str = "") -> str:
    """Bildtyp an den ersten Bytes erkennen; nur wenn das nicht geht, die Endung fragen."""
    if roh.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if roh.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if roh[:4] == b"RIFF" and roh[8:12] == b"WEBP":
        return "image/webp"
    if roh[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return BILD_ENDUNGEN.get(Path(str(name or "")).suffix.lower(), "")


def als_data_url(pfad: str) -> Tuple[str, str]:
    """(data-URL, Dateiname) — oder ValueError mit einem Satz, der erklärt, was fehlt."""
    if not pfad or not str(pfad).strip():
        raise ValueError("kein Bildpfad angegeben")
    p = Path(str(pfad)).expanduser()
    if not p.is_file():
        raise ValueError(f"Datei nicht gefunden: {p}")
    groesse = p.stat().st_size
    if groesse == 0:
        raise ValueError(f"Bild ist leer: {p.name}")
    if groesse > MAX_BILD_BYTES:
        raise ValueError(f"Bild zu groß ({groesse // 1024} KB, erlaubt {MAX_BILD_BYTES // 1024} KB)")
    roh = p.read_bytes()
    mime = mime_aus_bytes(roh, p.name)
    if not mime:
        erlaubt = ", ".join(sorted(BILD_ENDUNGEN))
        raise ValueError(f"kein unterstütztes Bildformat ({p.suffix or 'ohne Endung'}) — erlaubt: {erlaubt}")
    return f"data:{mime};base64,{base64.b64encode(roh).decode('ascii')}", p.name


def marker_heraus(text: str) -> Tuple[str, Optional[str]]:
    """`@bild:Pfad` aus dem Text ziehen → (Rest-Text, Pfad oder None).

    Pfade mit Leerzeichen in Anführungszeichen: @bild:"C:/Bilder/mein foto.jpg".
    """
    roh = text or ""
    treffer = _MARKER.search(roh)
    if not treffer:
        return roh, None
    pfad = next(g for g in treffer.groups() if g)
    rest = _MARKER.sub("", roh, count=1).strip()
    return rest, pfad


def speichern(name: str, daten: str, ordner: Path) -> Path:
    """Dashboard-Upload: `data:`-URL → Datei im Bilder-Ordner. Gibt den neuen Pfad zurück."""
    roh_text = str(daten or "").strip()
    if not roh_text.lower().startswith("data:") or "," not in roh_text:
        raise ValueError("keine Bilddaten (data-URL erwartet)")
    kopf, b64 = roh_text.split(",", 1)
    if kopf[5:].split(";")[0].lower() not in BILD_MIMES:
        raise ValueError(f"kein unterstütztes Bildformat ({kopf[5:].split(';')[0] or 'ohne Typ'})")
    try:
        roh = base64.b64decode(b64, validate=False)
    except Exception as exc:                                          # noqa: BLE001
        raise ValueError(f"Bilddaten nicht lesbar (Base64): {exc}") from exc
    if not roh:
        raise ValueError("Bild ist leer")
    if len(roh) > MAX_BILD_BYTES:
        raise ValueError(f"Bild zu groß ({len(roh) // 1024} KB, erlaubt {MAX_BILD_BYTES // 1024} KB)")
    mime = mime_aus_bytes(roh, name)
    if not mime:
        raise ValueError("Datei ist kein Bild (JPEG, PNG, WebP oder GIF)")
    endung = next(e for e, m in BILD_ENDUNGEN.items() if m == mime and len(e) <= 5)
    basis = re.sub(r"[^0-9A-Za-zÄÖÜäöüß._ -]", "_", Path(str(name or "bild")).stem).strip(" .")
    basis = basis[:48] or "bild"
    ziel_ordner = Path(ordner)
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    ziel = ziel_ordner / f"{basis}{endung}"
    ziel.write_bytes(roh)
    return ziel
