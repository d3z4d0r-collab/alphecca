"""Backend-Erkennung: was kann der Server, den der Nutzer mitbringt?

Der Agent läuft auf fremden Backends (llama.cpp, LM Studio, Ollama, vLLM, OpenRouter).
Zwei Abfragen genügen, um das meiste zu wissen:

  GET {base}/v1/models  -> Modellname, Modalitäten, Server
  GET {wurzel}/props    -> n_ctx, Quantisierung, chat_template_caps (Werkzeuge, Reasoning)

Nur lesen, nie schreiben. Was der Server nicht verrät, wird als "unbekannt" markiert — der
Agent rät dann bewusst konservativ, statt in einen Overflow zu laufen.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class BackendInfo:
    base_url: str
    erreichbar: bool = False
    fehler: str = ""
    server: str = ""
    modelle: List[str] = field(default_factory=list)
    modalitaeten: List[str] = field(default_factory=list)
    n_ctx: Optional[int] = None
    quantisierung: str = ""
    caps: Dict[str, Any] = field(default_factory=dict)
    props_quelle: bool = False        # True, wenn /props geantwortet hat

    # -- abgeleitete Eigenschaften -------------------------------------------------
    @property
    def kann_tools(self) -> Optional[bool]:
        """None = Template sagt nichts (Cloud meist), dann gilt: probieren."""
        if not self.props_quelle:
            return None
        return self.caps.get("supports_tools")

    @property
    def kann_parallel(self) -> Optional[bool]:
        if not self.props_quelle:
            return None
        return self.caps.get("supports_parallel_tool_calls")

    @property
    def kann_system_role(self) -> bool:
        if not self.props_quelle:
            return True
        return bool(self.caps.get("supports_system_role", True))

    @property
    def kann_bild(self) -> bool:
        return any(m in self.modalitaeten for m in ("image", "vision", "multimodal"))

    def zusammenfassung(self) -> str:
        if not self.erreichbar:
            return f"{self.base_url}: nicht erreichbar ({self.fehler})"
        teile = [f"{self.modelle[0] if self.modelle else '?'}"]
        teile.append(f"{self.n_ctx} Tokens" if self.n_ctx else "Kontext unbekannt")
        if self.quantisierung:
            teile.append(self.quantisierung)
        if self.kann_bild:
            teile.append("Vision")
        if self.kann_tools is False:
            teile.append("KEINE Werkzeuge")
        return " | ".join(teile)


def _hole(url: str, timeout: float = 6.0) -> tuple[Optional[Any], str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as antwort:      # noqa: S310
            return json.loads(antwort.read().decode("utf-8")), ""
    except urllib.error.HTTPError as exc:
        exc.close()                                                 # sonst ResourceWarning
        return None, f"HTTP {exc.code}"
    except Exception as exc:                                              # noqa: BLE001
        return None, f"{type(exc).__name__}: {exc}"


def _wurzel(base_url: str) -> str:
    """/props und /health sitzen an der Wurzel, nicht unter /v1 (llama.cpp gibt sonst 404)."""
    base = (base_url or "").rstrip("/")
    return base[:-3].rstrip("/") if base.endswith("/v1") else base


def probe(base_url: str, timeout: float = 6.0) -> BackendInfo:
    info = BackendInfo(base_url=(base_url or "").rstrip("/"))
    if not info.base_url:
        info.fehler = "keine base_url"
        return info

    daten, fehler = _hole(f"{info.base_url}/models", timeout)
    if daten is None:
        info.fehler = f"/v1/models: {fehler}"
        return info
    info.erreichbar = True

    gesehen: List[str] = []
    for m in (daten.get("data") or []) + (daten.get("models") or []):
        name = m.get("id") or m.get("name")
        if name and name not in gesehen:
            gesehen.append(name)
        info.server = (m.get("owned_by") or m.get("details", {}).get("format")
                       or info.server or "")
        for mod in (m.get("architecture") or {}).get("input_modalities") or []:
            if mod not in info.modalitaeten:
                info.modalitaeten.append(mod)
        for cap in m.get("capabilities") or []:
            if cap not in info.modalitaeten:
                info.modalitaeten.append(cap)
    info.modelle = gesehen

    props, _ = _hole(f"{_wurzel(info.base_url)}/props", timeout)
    if isinstance(props, dict):
        info.props_quelle = True
        info.n_ctx = int((props.get("default_generation_settings") or {}).get("n_ctx") or 0) or None
        info.quantisierung = props.get("model_ftype") or ""
        info.caps = props.get("chat_template_caps") or {}
        # llama.cpp meldet Bildmodalität hier — nicht immer zusaetzlich in /v1/models.
        modal = props.get("modalities")
        if isinstance(modal, dict):
            for name, aktiv in modal.items():
                if aktiv and name not in info.modalitaeten:
                    info.modalitaeten.append(name)
        elif isinstance(modal, list):
            for name in modal:
                if name not in info.modalitaeten:
                    info.modalitaeten.append(name)
        info.server = props.get("build_info") or info.server
    return info
