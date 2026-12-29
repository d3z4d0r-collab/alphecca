"""Chat-Schleife: ein Turn gegen ein fremdes Backend, mit Verlauf, Gedächtnis und Werkzeugen.

Was hier passiert, ist bewusst klein: keine Agenten-Frameworks, keine Abhängigkeiten. Der
Nutzer bringt ein OpenAI-kompatibles Backend mit, alphecca hält den Turn zusammen und passt
sich dem Fenster an, das der Doctor gemessen hat.

Drei Regeln, die den Unterschied zu einer Demo machen:

1. **Das Budget wird eingehalten, nicht überschritten.** Gedächtnis und Verlauf werden auf
   das gekürzt, was `budget_fuer(n_ctx, tier)` erlaubt. Ein 8k-Backend bekommt keine 25
   Werkzeug-Schemas.
2. **Werkzeuge laufen in einer Schleife mit Deckel** (max. 3 Runden). Ein Modell, das nicht
   aufhört zu rufen, beendet den Turn nicht in einer Endlosschleife.
3. **Jeder Turn wird beziffert**: Aufrufe, Tokens, Kosten. Ohne Preis in der Registry wird
   „unbekannt" gemeldet statt einer erfundenen Zahl.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from alphecca import backend as backend_mod
from alphecca import budget as budget_mod
from alphecca import bilder, comfy, gedaechtnis as gedaechtnis_mod, pfade, registry, tools, vektoren, vision

# %LOCALAPPDATA%\alphecca auf Windows, ~/.local/share/alphecca auf Linux — nicht neben das Programm,
# denn dort darf nach dem Entpacken oft nicht geschrieben werden.
# Der Pfad wird bei JEDEM Zugriff bestimmt: beim Import eingefroren würde er einen später
# gesetzten ALPHECCA_HOME ignorieren (und in Tests auf einen längst gelöschten Ordner zeigen).
def datenbank_pfad() -> Path:
    return Path(os.environ.get("ALPHECCA_DB") or pfade.db_pfad())
MAX_WERKZEUG_RUNDEN = 3

BASIS_PROMPT = """Du bist ein knapper, hilfsbereiter Assistent im Chat.
Antworte in der Sprache des Nutzers, kurz und konkret. Keine Floskeln, keine Wiederholung der Frage.
Wenn du etwas nicht weißt und kein Werkzeug es klären kann, sage das.
Nutze Werkzeuge, wenn sie die Antwort belegen — nicht als Selbstzweck."""


@dataclass
class Antwort:
    text: str
    aufrufe: int
    tokens_in: int
    tokens_out: int
    kosten_ct: Optional[float]
    werkzeuge_genutzt: List[str]
    bild: Optional[str] = None          # Pfad zum erzeugten Bild, wenn eins entstanden ist

    def zeile(self) -> str:
        kosten = "Preis unbekannt" if self.kosten_ct is None else f"{self.kosten_ct:.2f} ct"
        return (f"[TURN] {self.aufrufe} Aufruf(e) | {self.tokens_in} in / {self.tokens_out} out | "
                f"{kosten}" + (f" | Tools: {', '.join(self.werkzeuge_genutzt)}"
                               if self.werkzeuge_genutzt else ""))


def _db(pfad: Optional[Path] = None) -> sqlite3.Connection:
    """Argument, dann ALPHECCA_DB, dann alphecca.sqlite im Projektordner."""
    ziel = Path(pfad or datenbank_pfad())
    conn = sqlite3.connect(ziel, timeout=10)
    conn.execute("pragma journal_mode=wal")
    conn.executescript("""
        create table if not exists verlauf (
            id integer primary key autoincrement,
            chat_id text not null, rolle text not null, text text not null, ts real not null);
        create index if not exists idx_verlauf_chat on verlauf(chat_id, id);
        create table if not exists chat_backend (
            chat_id text primary key, alias text not null);
    """)
    gedaechtnis_mod._tabelle(conn)          # notizen + Migration (Spalte "bereich")
    return conn


def alias_fuer_chat(chat_id: str, pfad: Optional[Path] = None) -> str:
    """Backend-Wahl dieses Chats, sonst die Vorgabe aus backends.json."""
    try:
        conn = _db(pfad)
        row = conn.execute("select alias from chat_backend where chat_id=?",
                           (chat_id,)).fetchone()
        conn.close()
        if row and registry.eintrag(row[0]):
            return row[0]
    except Exception:                                             # noqa: BLE001
        pass
    return registry.default()


def alias_setzen(chat_id: str, alias: str, pfad: Optional[Path] = None) -> str:
    alias = (alias or "").strip().lower()
    if not registry.eintrag(alias):
        bekannt = ", ".join(registry.alle())      # ausserhalb des f-strings: Python 3.11 kennt
        return f"Unbekanntes Backend '{alias}'. Verfügbar: {bekannt}"   # keine gleichen Quotes
    conn = _db(pfad)
    conn.execute("insert into chat_backend (chat_id, alias) values (?,?) "
                 "on conflict(chat_id) do update set alias=excluded.alias", (chat_id, alias))
    conn.commit()
    conn.close()
    return f"Backend für diesen Chat: {alias}"


ZEIT_FRAGE = re.compile(
    r"\b(wie sp(ä|ae)t|wie ?viel uhr|wieviel uhr|uhrzeit|aktuelle zeit|"
    r"welcher tag|welches datum|welches jahr|datum|heute)\b", re.I)


def _vorab_fakten(prompt: str, chat_id: str, chat: "Chat") -> str:
    """Fakten, die das Modell nicht erfinden und nicht aus dem Verlauf ziehen darf.

    Belegt: mit einer Vorantwort im Verlauf ("Es ist 10:03 Uhr") antwortete das Modell
    beim naechsten Mal aus dem Gedaechtnis statt das Werkzeug zu rufen — eine Stunde
    falsch, ohne Fehlermeldung. Zeitfragen werden deshalb vorab ermittelt.
    """
    if not ZEIT_FRAGE.search(prompt or ""):
        return ""
    wert = tools.ausfuehren("uhrzeit", {}, chat_id=chat_id, chat=chat)
    return f"Bereits ermittelte Fakten (verbindlich, nicht neu raten): {wert}"


def _einbetter() -> Optional[Dict[str, Any]]:
    """Embedding-Endpunkt aus der Konfiguration — oder None (dann nur Stichwörter).

    Bewusst optional: alphecca läuft auch ohne, aber mit Endpunkt wird das Gedächtnis semantisch.
    Die Rechnung passiert beim Nutzer (llama.cpp, LM Studio, Ollama, OpenRouter) — nie bei mir.
    """
    basis = (os.environ.get("ALPHECCA_EMBED_URL") or "").strip()
    modell = (os.environ.get("ALPHECCA_EMBED_MODELL") or "").strip()
    roh = None
    if not basis:
        try:
            block = getattr(registry, "einbetten_block", lambda: {})()
        except Exception:                                             # noqa: BLE001
            block = {}
        basis = str((block or {}).get("base_url") or "").strip()
        modell = modell or str((block or {}).get("model") or "").strip()
        roh = (block or {}).get("schwelle")
    else:
        roh = os.environ.get("ALPHECCA_EMBED_SCHWELLE")
    if not basis:
        return None
    schwelle = float(roh) if roh not in (None, "") else None   # None = gemessener Standard
    return {"basis": basis, "modell": modell or "embedding", "schwelle": schwelle}


def _schaetzen(text: str) -> int:
    """Tokens schätzen, wenn das Backend keine usage liefert. Deutsch ≈ 3 Zeichen/Token."""
    return max(1, int(len(text) / 3))


def _text_aus(inhalt: Any) -> str:
    """Text einer Nachricht — auch wenn sie als Content-Array (Text + Bild) kommt."""
    if isinstance(inhalt, str):
        return inhalt
    if isinstance(inhalt, list):
        return " ".join(str(t.get("text") or "") for t in inhalt if isinstance(t, dict))
    return str(inhalt or "")


@dataclass
class TurnKontext:
    alias: str
    base_url: str
    modell: str
    api_key: str
    info: backend_mod.BackendInfo
    budget: budget_mod.Budget
    dialekt: Dict[str, Any]
    preis_in: Optional[float]
    preis_out: Optional[float]
    lokal: bool


class Chat:
    def __init__(self, alias: Optional[str] = None, db_pfad: Optional[Path] = None):
        self.alias = (alias or registry.default()).strip().lower()
        self.db_pfad = Path(db_pfad) if db_pfad else datenbank_pfad()
        self._info: Optional[backend_mod.BackendInfo] = None
        self._einbetter = _einbetter()
        self._nachgeruestet = False

    # -- Backend und Budget ---------------------------------------------------------
    def eintrag(self) -> Dict[str, Any]:
        e = registry.eintrag(self.alias)
        if not e:
            raise registry.RegistryFehler(f"Backend '{self.alias}' steht nicht in backends.json")
        return e

    def info(self) -> backend_mod.BackendInfo:
        if self._info is None:
            self._info = backend_mod.probe(self.eintrag()["base_url"])
        return self._info

    def kontext(self) -> TurnKontext:
        e = self.eintrag()
        info = self.info()
        fenster = info.n_ctx or int(e.get("ctx") or 0) or None
        tier = e.get("tier", "slim")
        dialekt = budget_mod.dialekt_fuer(info.caps, lokal=(tier == "slim"))
        return TurnKontext(
            alias=self.alias, base_url=e["base_url"].rstrip("/"), modell=e["model"],
            api_key=registry.api_key(e), info=info,
            budget=budget_mod.budget_fuer(fenster, tier), dialekt=dialekt,
            preis_in=e.get("preis_in"), preis_out=e.get("preis_out"),
            lokal=(tier == "slim"),
        )

    # -- Speicher -------------------------------------------------------------------
    def gedaechtnis(self, chat_id: str, max_zeichen: int, prompt: str = "") -> str:
        """Relevante Fakten im Deckel — nicht "die letzten 40 Zeilen".

        Ohne prompt (Altaufrufe) wird nach Aktualität ausgewählt; mit prompt nach Relevanz
        zur Frage. Globale Fakten (Name, Wohnort) gelten in jedem Chat.
        """
        conn = _db(self.db_pfad)
        if self._einbetter and not self._nachgeruestet:
            # Alte Notizen nachträglich einbetten — begrenzt, damit der Turn nicht wartet.
            gedaechtnis_mod.nachruesten(conn, self._einbetter)
            self._nachgeruestet = True
        block = gedaechtnis_mod.block(conn, chat_id, prompt, max_zeichen, self._einbetter)
        conn.close()
        return block

    def merken(self, chat_id: str, text: str, bereich: str = "chat") -> None:
        conn = _db(self.db_pfad)
        gedaechtnis_mod.ablegen(conn, text, chat_id, bereich, self._einbetter)
        conn.commit()
        conn.close()

    def fakten_merken(self, chat_id: str, prompt: str) -> int:
        """Nutzerfakten aus der Nachricht ziehen — musterhaft, ohne Modellaufruf.

        Das ist der Unterschied zwischen "Gedächtnis wie in der Cloud" und "Gedächtnis, das
        auch ohne Cloud funktioniert": Erkennung kostet nichts, also darf sie bei jedem Turn
        laufen.
        """
        fakten = gedaechtnis_mod.fakten_aus(prompt)
        if not fakten:
            return 0
        conn = _db(self.db_pfad)
        neu = sum(1 for f in fakten
                  if gedaechtnis_mod.ablegen(conn, f, chat_id, "global", self._einbetter))
        conn.commit()
        conn.close()
        return neu

    def verlauf(self, chat_id: str, turns: int) -> List[Dict[str, str]]:
        conn = _db(self.db_pfad)
        roh = list(conn.execute(
            "select rolle, text from verlauf where chat_id=? order by id desc limit ?",
            (chat_id, turns * 2)))
        conn.close()
        return [{"role": r, "content": t} for r, t in reversed(roh)]

    def _speichern(self, chat_id: str, rolle: str, text: str) -> None:
        conn = _db(self.db_pfad)
        conn.execute("insert into verlauf (chat_id, rolle, text, ts) values (?,?,?,?)",
                     (chat_id, rolle, text[:4000], time.time()))
        conn.commit()
        conn.close()

    def verlauf_loeschen(self, chat_id: str) -> int:
        conn = _db(self.db_pfad)
        n = conn.execute("delete from verlauf where chat_id=?", (chat_id,)).rowcount
        conn.commit()
        conn.close()
        return n

    # -- Einzelner Aufruf -----------------------------------------------------------
    def einmal(self, prompt: str, system: str = "") -> str:
        """Ein einzelner Aufruf ohne Verlauf und ohne Werkzeuge — für das Verdichten.

        Bewusst nicht Teil der Chat-Schleife: im Routinebetrieb fällt kein Modellaufruf an
        (Issue #43, Stufe 2). Fehler kommen als `RuntimeError` zurück und werden vom Aufrufer
        in eine Meldung übersetzt — ein Verdichten, das still nichts tut, wäre schlimmer als eins,
        das sich beschwert.
        """
        k = self.kontext()
        nachrichten: List[Dict[str, str]] = []
        if system:
            nachrichten.append({"role": "system", "content": system})
        nachrichten.append({"role": "user", "content": prompt})
        antwort = self._post(k, {"model": k.modell, "messages": nachrichten,
                                 "stream": False, "temperature": 0})
        wahl = (antwort.get("choices") or [{}])[0]
        return _text_aus((wahl.get("message") or {}).get("content"))

    # -- HTTP -----------------------------------------------------------------------
    def _post(self, k: TurnKontext, payload: Dict[str, Any]) -> Dict[str, Any]:
        daten = json.dumps(payload).encode("utf-8")
        kopf = {"Content-Type": "application/json"}
        if k.api_key and k.api_key not in ("not-needed", "none"):
            kopf["Authorization"] = f"Bearer {k.api_key}"
        req = urllib.request.Request(f"{k.base_url}/chat/completions", data=daten,
                                     headers=kopf, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=180) as antwort:      # noqa: S310
                return json.loads(antwort.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise RuntimeError(f"Backend antwortet HTTP {exc.code}: {detail}") from exc
        except Exception as exc:                                          # noqa: BLE001
            raise RuntimeError(f"Backend nicht erreichbar: {type(exc).__name__}: {exc}") from exc

    # -- Bilder ---------------------------------------------------------------------
    def _bild_turn(self, chat_id: str, prompt: str) -> Optional[Antwort]:
        """Bildwunsch ohne Modellaufruf beantworten: erzeugen, wenn eine Quelle da ist, sonst
        erklären, was fehlt. Kein Token, keine erfundenen Links, funktioniert auch bei totem
        Text-Backend."""
        lage = bilder.lage()
        if lage.comfy_erreichbar:
            block = bilder.quell_block()
            bild = comfy.erzeugen(
                bilder.prompt_bereinigen(prompt), lage.comfy_url,
                checkpoint=str(block.get("checkpoint") or ""),
                breite=int(block.get("breite") or 768), hoehe=int(block.get("hoehe") or 768),
                schritte=int(block.get("schritte") or 20),
                deckel_sekunden=float(block.get("timeout") or 240.0))
            if bild.ok:
                text = (f"Bild fertig in {bild.sekunden:.1f} s — {bild.pfad}\n"
                        f"(lokal erzeugt, 0 ct)")
            else:
                text = (f"Das Bild ist nicht entstanden: {bild.fehler}\n\n"
                        f"Die Quelle: ComfyUI unter {lage.comfy_url}.")
            self._speichern(chat_id, "user", prompt)
            self._speichern(chat_id, "assistant", text)
            return Antwort(text, 0, 0, 0, 0.0, [], str(bild.pfad) if bild.ok else None)
        hinweis = bilder.hinweis_text(lage)
        self._speichern(chat_id, "user", prompt)
        self._speichern(chat_id, "assistant", hinweis)
        return Antwort(hinweis, 0, 0, 0, 0.0, [])

    # -- Der Turn -------------------------------------------------------------------
    def antworten(self, chat_id: str, prompt: str,
                  bild: Optional[str] = None) -> Antwort:
        # Fakten aus der Nachricht sichern, BEVOR der Turn läuft: dann gilt schon in diesem
        # Turn, was der Nutzer gerade über sich gesagt hat.
        self.fakten_merken(chat_id, prompt)
        # Bildwunsch (erzeugen): ehrlich erklären, was fehlt — kein Modellaufruf, keine Kosten,
        # und es funktioniert auch dann, wenn das Text-Backend gerade nicht antwortet.
        # Mit angehängtem Bild ist es aber eine Bildfrage, keine Bildbestellung.
        if not bild and bilder.bild_absicht(prompt):
            antwort = self._bild_turn(chat_id, prompt)
            if antwort is not None:
                return antwort
        k = self.kontext()
        bild_url = bild_name = ""
        if bild:
            try:
                bild_url, bild_name = vision.als_data_url(bild)
            except ValueError as exc:
                text = f"Bild nicht gelesen: {exc}"
                self._speichern(chat_id, "user", prompt)
                self._speichern(chat_id, "assistant", text)
                return Antwort(text, 0, 0, 0, 0.0, [])
            if not k.info.kann_bild:
                # Ehrlich nein sagen statt ein Bild zu schicken, das das Backend ablehnt
                # oder still wegwirft: keine Tokens, kein HTTP 400, kein falsches Selbstlob.
                text = ("Dieses Backend meldet keine Bildmodalität — ich schicke das Bild nicht. "
                        "Was hilft: ein multimodales Modell laden (z. B. Gemma 3/4 mit mmproj, "
                        "Qwen-VL, LLaVA) oder in backends.json ein anderes Modell/Backend wählen.")
                self._speichern(chat_id, "user", prompt + f"\n[Bild angehängt: {bild_name}]")
                self._speichern(chat_id, "assistant", text)
                return Antwort(text, 0, 0, 0, 0.0, [])
        system = BASIS_PROMPT
        fakten = _vorab_fakten(prompt, chat_id, self)
        if fakten:
            system += f"\n\n{fakten}"
        gedaechtnis = self.gedaechtnis(chat_id, k.budget.memory_chars, prompt)
        if gedaechtnis:
            system += f"\n\nBekanntes über diesen Nutzer:\n{gedaechtnis}"
        if k.dialekt.get("system_falten"):
            # Template ohne System-Rolle: Prompt gehört in die erste Nutzer-Nachricht.
            history: List[Dict[str, str]] = []
            prompt_fuer_modell = f"{system}\n\n{prompt}"
        else:
            history = [{"role": "system", "content": system}]
            prompt_fuer_modell = prompt
        history += self.verlauf(chat_id, k.budget.verlauf_turns)
        if bild_url:
            # OpenAI-kompatibler Content-Array: Text zuerst, dann das Bild als data-URL.
            inhalt: Any = [{"type": "text", "text": prompt_fuer_modell},
                           {"type": "image_url", "image_url": {"url": bild_url}}]
        else:
            inhalt = prompt_fuer_modell
        history.append({"role": "user", "content": inhalt})
        # Im Verlauf bleibt nur der Dateiname — kein Base64, das jeden Folgeturn aufblaeht.
        prompt_gespeichert = prompt + (f"\n[Bild angehängt: {bild_name}]" if bild_url else "")

        schema = [] if k.dialekt.get("werkzeuge_aus") else tools.schemas(k.budget.werkzeuge)
        payload: Dict[str, Any] = {"model": k.modell, "messages": history, "temperature": 0.3}
        if k.dialekt.get("extra_body"):
            payload.update(k.dialekt["extra_body"])
        if schema:
            payload["tools"] = schema
            if k.dialekt.get("parallel_aus"):
                payload["parallel_tool_calls"] = False

        aufrufe = tokens_in = tokens_out = 0
        genutzt: List[str] = []
        for runde in range(MAX_WERKZEUG_RUNDEN):
            antwort = self._post(k, payload)
            aufrufe += 1
            usage = antwort.get("usage") or {}
            tokens_in += int(usage.get("prompt_tokens") or 0)
            tokens_out += int(usage.get("completion_tokens") or 0)
            nachricht = ((antwort.get("choices") or [{}])[0].get("message") or {})
            tool_calls = nachricht.get("tool_calls") or []
            if not tool_calls:
                text = (nachricht.get("content") or "").strip()
                if not usage:
                    tokens_in += sum(_schaetzen(_text_aus(m.get("content"))) for m in history)
                    if bild_url:
                        tokens_in += vision.BILD_TOKENS
                    tokens_out += _schaetzen(text)
                self._speichern(chat_id, "user", prompt_gespeichert)
                self._speichern(chat_id, "assistant", text)
                return Antwort(text, aufrufe, tokens_in, tokens_out,
                               self._kosten(k, tokens_in, tokens_out), genutzt)
            history.append({"role": "assistant", "content": nachricht.get("content") or "",
                            "tool_calls": tool_calls})
            for call in tool_calls:
                fn = (call.get("function") or {})
                name = fn.get("name") or "?"
                genutzt.append(name)
                ergebnis = tools.ausfuehren(name, fn.get("arguments"), chat_id=chat_id, chat=self)
                history.append({"role": "tool", "tool_call_id": call.get("id") or name,
                                "content": str(ergebnis)[:600]})
            payload["messages"] = history
        # Deckel erreicht: ohne Werkzeuge zu Ende antworten, statt ewig zu rufen.
        payload.pop("tools", None)
        payload["messages"] = history + [
            {"role": "user", "content": "Antworte jetzt ohne weitere Werkzeuge."}]
        antwort = self._post(k, payload)
        aufrufe += 1
        usage = antwort.get("usage") or {}
        tokens_in += int(usage.get("prompt_tokens") or 0)
        tokens_out += int(usage.get("completion_tokens") or 0)
        text = (((antwort.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        self._speichern(chat_id, "user", prompt_gespeichert)
        self._speichern(chat_id, "assistant", text)
        return Antwort(text, aufrufe, tokens_in, tokens_out,
                       self._kosten(k, tokens_in, tokens_out), genutzt)

    @staticmethod
    def _kosten(k: TurnKontext, tokens_in: int, tokens_out: int) -> Optional[float]:
        if k.preis_in is None or k.preis_out is None:
            return 0.0 if k.lokal else None
        return ((tokens_in / 1_000_000) * float(k.preis_in)
                + (tokens_out / 1_000_000) * float(k.preis_out)) * 100
