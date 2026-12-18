"""Vektoren: semantisches Gedächtnis mit den Embeddings des Nutzers — nicht mit meinem Konto.

Das ist die Schicht, die „ich erinnere mich" von „ich habe die letzten Zeilen noch im Verlauf"
unterscheidet. Sie funktioniert ohne Cloud, weil die Einbettung da gerechnet wird, wo auch das
Modell läuft: llama.cpp, LM Studio, Ollama und OpenRouter bieten alle `/v1/embeddings`.

Warum nicht gleich als Abhängigkeit (numpy, faiss, chroma)? Weil alphecca dann nicht mehr
`python -m alphecca` wäre, sondern ein Paket mit Installation. Kosinus über 384 oder 768 Zahlen
rechnet Python in Millisekunden; für ein paar tausend Notizen braucht es keine Vektordatenbank.

Kosten: eine Einbettung pro gespeichertem Fakt (ein paar Token auf `/v1/embeddings`, nicht im
Chat-Fenster) und eine pro Frage. Der Chatverbrauch bleibt dadurch unverändert — das ist der
Punkt, an dem Vektorgedächtnis sonst teuer wird.

Fällt der Endpunkt aus, arbeitet das Gedächtnis weiter: Stichwörter zuerst, dann Vektoren, und
wenn beides fehlt, sagt alphecca es, statt zu behaupten, es erinnere sich.
"""
from __future__ import annotations

import json
import math
import sqlite3
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Gemessen, nicht geschätzt (qwen3-embed-0.6b, 5 Fakten, 15 Fragen, siehe Skill):
#   ohne Query-Instruktion: relevant ab 0.367, Rauschen bis 0.463  -> keine feste Schwelle möglich
#   mit Query-Instruktion:  relevant ab 0.378, Rauschen bis 0.342  -> saubere Trennung bei 0.36
# Deshalb: Instruktion für Modelle, die sie kennen, plus die gemessene Schwelle. Andere
# Embedding-Modelle (OpenAI, BGE, Nomic) kennen die Instruktion nicht und bleiben konservativ.
QWEN_INSTRUKTION = ("Instruct: Finde Fakten über den Nutzer, die diese Frage beantworten\n"
                    "Query: ")
STANDARD_SCHWELLE = 0.55        # ohne Query-Instruktion (konservativ: nur klare Treffer)
SCHWELLE_INSTRUKTION = 0.36     # mit Instruktion (gemessene Trennung: Rauschen <= 0.342)
MAX_FAKTEN = 4000


def frage_praefix(modell: str) -> str:
    """Query-Instruktion, die das Embedding-Modell kennt — sonst leer.

    Nur Muster, keine Modellabfrage: die Instruktion ist eine Eigenschaft des Modellnamens.
    """
    m = (modell or "").lower()
    if "qwen3" in m or "qwen3-embed" in m:
        return QWEN_INSTRUKTION
    return ""


def kosinus(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    punkt = sum(x * y for x, y in zip(a, b))
    la = math.sqrt(sum(x * x for x in a))
    lb = math.sqrt(sum(y * y for y in b))
    if la == 0 or lb == 0:
        return 0.0
    return punkt / (la * lb)


def _tabelle(conn: sqlite3.Connection) -> None:
    conn.execute("""
        create table if not exists vektoren (
            notiz_id integer primary key,
            vektor text not null,
            dim integer not null,
            modell text not null,
            ts real not null)""")


def lage(basis: str, timeout: float = 3.0) -> Tuple[bool, str]:
    """(erreichbar, Meldung) — für Doctor und Ehrlichkeit im Betrieb."""
    if not basis:
        return False, "kein Embedding-Endpunkt eingetragen"
    try:
        with urllib.request.urlopen(basis.rstrip("/") + "/models", timeout=timeout) as a:  # noqa: S310
            daten = json.loads(a.read().decode("utf-8"))
        namen = [m.get("id") for m in (daten.get("data") or []) if m.get("id")]
        return True, ", ".join(namen[:3]) or "erreichbar"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except Exception as exc:                                          # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"


def einbetten(texts: List[str], basis: str, modell: str,
              timeout: float = 20.0) -> Optional[List[List[float]]]:
    """Mehrere Texte in Vektoren umrechnen. None heißt: ging nicht (Aufrufer fällt zurück)."""
    texts = [t for t in texts if (t or "").strip()]
    if not texts or not basis:
        return None
    koerper = json.dumps({"model": modell, "input": texts}).encode("utf-8")
    req = urllib.request.Request(basis.rstrip("/") + "/embeddings", data=koerper, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as antwort:                     # noqa: S310
            daten = json.loads(antwort.read().decode("utf-8"))
    except Exception:                                                 # noqa: BLE001
        return None
    eintraege = daten.get("data") or []
    vektoren = [e.get("embedding") for e in eintraege if e.get("embedding")]
    if len(vektoren) != len(texts):
        return None
    return [[float(x) for x in v] for v in vektoren]


def speichern(conn: sqlite3.Connection, notiz_id: int, vektor: List[float], modell: str,
              ts: float = 0.0) -> None:
    _tabelle(conn)
    conn.execute("insert into vektoren (notiz_id, vektor, dim, modell, ts) values (?,?,?,?,?) "
                 "on conflict(notiz_id) do update set vektor=excluded.vektor, "
                 "modell=excluded.modell", (notiz_id, json.dumps(vektor), len(vektor), modell, ts))


def anzahl(conn: sqlite3.Connection) -> int:
    try:
        _tabelle(conn)
        return conn.execute("select count(*) from vektoren").fetchone()[0]
    except Exception:                                                 # noqa: BLE001
        return 0


def aehnliche(conn: sqlite3.Connection, prompt: str, basis: str, modell: str,
              schwelle: Optional[float] = None, grenze: int = MAX_FAKTEN,
              timeout: float = 20.0) -> Dict[int, float]:
    """Notiz-IDs mit Ähnlichkeit über der Schwelle. Leer, wenn es nicht geht — nie geraten."""
    if not prompt.strip():
        return {}
    _tabelle(conn)
    zeilen = list(conn.execute(
        "select v.notiz_id, v.vektor from vektoren v order by v.ts desc limit ?", (grenze,)))
    if not zeilen:
        return {}
    praefix = frage_praefix(modell)
    if schwelle is None:
        schwelle = SCHWELLE_INSTRUKTION if praefix else STANDARD_SCHWELLE
    frage = einbetten([praefix + prompt], basis, modell, timeout)
    if not frage:
        return {}
    frage_vektor = frage[0]
    treffer: Dict[int, float] = {}
    for notiz_id, roh in zeilen:
        try:
            vektor = json.loads(roh)
        except Exception:                                             # noqa: BLE001
            continue
        # Vektor aus einem anderen Modell (z. B. 384 Dim. bge-small gegen 1024 Dim. qwen3):
        # kosinus() würde über zip() stillschweigend den kürzeren nehmen und Unsinn liefern.
        if len(vektor) != len(frage_vektor):
            continue
        wert = kosinus(frage_vektor, vektor)
        if wert >= schwelle:
            treffer[int(notiz_id)] = wert
    return treffer


def stand(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Diagnose: wie viele Notizen haben einen Vektor?"""
    _tabelle(conn)
    gesamt = conn.execute("select count(*) from notizen").fetchone()[0]
    vektoren = conn.execute("select count(*) from vektoren").fetchone()[0]
    dim = conn.execute("select max(dim) from vektoren").fetchone()[0]
    modell = conn.execute("select modell from vektoren order by ts desc limit 1").fetchone()
    return {"notizen": gesamt, "vektoren": vektoren, "dim": dim or 0,
            "modell": (modell[0] if modell else "")}
