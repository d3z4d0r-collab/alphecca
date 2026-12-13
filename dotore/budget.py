"""Budget und Dialekt: was der Agent sich bei DIESEM Fenster erlauben darf.

Zwei Größen, die nicht verwechselt werden dürfen:

  Kapazität = n_ctx des Backends. Wie viel Text passt überhaupt hinein?
  Kosten    = was pro Turn wirklich mitgeht (Systemprompt + Gedächtnis + Verlauf + Werkzeuge).
              Das zahlt der Nutzer bei jedem einzelnen Aufruf, lokal in Sekunden, in der Cloud
              in Cent.

Ein 65k-Backend kann 1600 Zeichen Gedächtnis tragen — ob es das soll, entscheidet der Tier.
Ein 8k-Backend kann es nicht, egal was der Nutzer will: dort muss der Agent sich verkleinern,
sonst reißt der Turn ab.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

# Gemessen am slim-Agenten: Systemprompt + drei Werkzeug-Schemas ≈ 1400 Tokens.
SYSTEM_TOKENS = 1400
# Antwort-Deckel: lieber knapp als das Fenster sprengen.
ANTWORT_TOKENS = 800
# Zeichen pro Token für deutschen Text (konservativ; 3,2 wäre optimistisch).
ZEICHEN_JE_TOKEN = 3.0


@dataclass
class Budget:
    n_ctx: int
    tier: str
    memory_chars: int
    digest_chars: int
    verlauf_turns: int
    werkzeuge: int
    hinweis: str

    def zeile(self) -> str:
        return (f"{self.n_ctx} Tokens | Tier {self.tier} | Gedächtnis {self.memory_chars} Z | "
                f"Digest {self.digest_chars} Z | {self.verlauf_turns} Verlaufs-Turns | "
                f"{self.werkzeuge} Werkzeuge — {self.hinweis}")


def budget_fuer(n_ctx: Optional[int], tier: str = "slim") -> Budget:
    """Fenster -> Budget. Unbekanntes Fenster wird wie 8k behandelt, nicht wie 128k."""
    fenster = int(n_ctx or 8192)
    # Tier ist eine KOSTENENTSCHEDUNG: slim bleibt knapp, auch wenn das Fenster riesig ist.
    # Der Deckel gilt in jedem Zweig — sonst bekaeme ein 65k-Backend weniger Gedaechtnis
    # als ein 16k-Backend, und das sieht nach Fehler aus (weil es einer war).
    deckel = 1600 if tier == "full" else 600

    if fenster < 8000:
        return Budget(fenster, tier, 200, 800, 2, 0,
                      "zu klein: kein Werkzeugbetrieb, nur Chat")
    if fenster < 16000:
        return Budget(fenster, tier, min(deckel, 400), 1600, 4, 3,
                      "knapp: drei Werkzeuge, kurzes Gedächtnis")
    if fenster < 32000:
        return Budget(fenster, tier, min(deckel, 800), 3000, 6, 8,
                      "brauchbar: acht Werkzeuge")

    frei = fenster - SYSTEM_TOKENS - ANTWORT_TOKENS
    turns = 8 if fenster >= 32768 else 6
    verlauf = turns * 320                      # grobe Schätzung pro Turn (Prompt + Antwort)
    platz_fuer_gedaechtnis = max(0, frei - verlauf)
    memory = max(200, min(deckel, int(platz_fuer_gedaechtnis * 0.5 * ZEICHEN_JE_TOKEN)))
    digest = max(1200, min(8000, int(platz_fuer_gedaechtnis * 0.4 * ZEICHEN_JE_TOKEN)))
    werkzeuge = 25 if tier == "full" else 8
    return Budget(fenster, tier, memory, digest, turns, werkzeuge,
                  "reichlich Platz" + ("" if tier == "slim" else ", volles Schema"))


def dialekt_fuer(caps: Dict[str, Any], lokal: bool) -> Dict[str, Any]:
    """Aus chat_template_caps ableiten, wie dieses Backend angesprochen werden will.

    Das ist der Teil, der Fremdbackends rettet: llama.cpp verrät in /props, ob das Template
    Reasoning, eine System-Rolle und Werkzeugaufrufe überhaupt kennt. Rät man stattdessen,
    meldet der Nutzer "der Bot ignoriert Werkzeuge" — und man debuggt sein Modell.
    """
    caps = caps or {}
    dialekt: Dict[str, Any] = {"extra_body": {}, "warnungen": []}

    tools_ok = caps.get("supports_tools")
    if tools_ok is False:
        dialekt["werkzeuge_aus"] = True
        dialekt["warnungen"].append("Template meldet keine Werkzeug-Unterstützung")

    if caps.get("supports_system_role") is False:
        dialekt["system_falten"] = True
        dialekt["warnungen"].append("keine System-Rolle: Prompt wird in die erste User-Nachricht gefaltet")

    if caps.get("supports_parallel_tool_calls") is False:
        dialekt["parallel_aus"] = True

    if lokal:
        # Denkblock kostet 500-720 Tokens pro Turn und verbessert die Werkzeugwahl bei Gemma
        # nicht (gemessen). Nur einschalten, wenn das Template es überhaupt kennt.
        dialekt["extra_body"]["chat_template_kwargs"] = {"enable_thinking": False}
        if caps.get("supports_reasoning_effort"):
            stufen = caps.get("reasoning_effort_levels") or []
            gewaehlt = next((s for s in ("none", "low") if s in stufen), None)
            if gewaehlt:
                dialekt["extra_body"]["reasoning_effort"] = gewaehlt
    else:
        # Cloud: Reasoning explizit setzen. Refuseless lehnt "medium" mit HTTP 400 ab.
        stufen = caps.get("reasoning_effort_levels") or []
        gewaehlt = next((s for s in ("low", "none") if s in stufen), "low")
        dialekt["extra_body"]["reasoning_effort"] = gewaehlt
    return dialekt
