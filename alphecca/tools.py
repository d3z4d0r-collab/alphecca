"""Werkzeuge: klein, nachvollziehbar, ohne Netz-Abhängigkeit im Standard.

Absicht: der Agent soll belegen können, statt zu behaupten. Drei Werkzeuge reichen dafür und
passen auch in ein 8k-Backend (dort sind drei Schemas das ganze Budget):

  uhrzeit          – was ist jetzt? (verhindert erfundene Daten)
  rechnen          – Arithmetik über ast, kein eval
  notiz_speichern  – merkt sich eine Zeile im Gedächtnis dieses Chats

Was absichtlich fehlt: Datei-, Shell- und SQL-Zugriff. In einem Produkt, das Fremde
installieren, ist ein Agent mit Shell-Rechten eine Haftung, kein Feature.
"""
from __future__ import annotations

import ast
import operator
import time
from datetime import datetime
from typing import Any, Dict, List

MAX_SCHEMAS = 25

SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "uhrzeit",
            "description": "Aktuelles Datum und Uhrzeit in der Zeitzone des Rechners.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rechnen",
            "description": "Rechnet einen arithmetischen Ausdruck exakt aus (nur Zahlen, + - * / ** %).",
            "parameters": {
                "type": "object",
                "properties": {"ausdruck": {"type": "string", "description": "z. B. (1234*0.19)+7"}},
                "required": ["ausdruck"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "notiz_speichern",
            "description": "Merkt sich eine kurze Tatsache über den Nutzer dauerhaft in diesem Chat.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string", "description": "Eine Zeile, keine Romane."}},
                "required": ["text"],
            },
        },
    },
]


def schemas(anzahl: int) -> List[Dict[str, Any]]:
    """Nur so viele Schemas, wie das Budget trägt — Reihenfolge = Priorität."""
    if anzahl <= 0:
        return []
    return SCHEMAS[: min(anzahl, MAX_SCHEMAS, len(SCHEMAS))]


def _jetzt():
    """Ortszeit MIT Zonennamen. Der Rig läuft auf UTC — ohne Zonenangabe antwortet
    der Agent einem deutschen Nutzer eine Stunde falsch, und niemand merkt es."""
    import os
    tz = (os.environ.get("ALPHECCA_TZ") or "").strip()
    if tz:
        try:
            from zoneinfo import ZoneInfo
            return datetime.now(ZoneInfo(tz)), f" ({tz})"
        except Exception:                                     # noqa: BLE001
            pass
    jetzt = datetime.now().astimezone()
    return jetzt, f" ({jetzt.tzname() or 'lokal'}, {jetzt.strftime('%z')})"


_OPERATOREN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
               ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
               ast.USub: operator.neg, ast.UAdd: operator.pos}


def _rechne(knoten: ast.AST) -> float:
    if isinstance(knoten, ast.Expression):
        return _rechne(knoten.body)
    if isinstance(knoten, ast.Constant) and isinstance(knoten.value, (int, float)):
        return knoten.value
    if isinstance(knoten, ast.BinOp) and type(knoten.op) in _OPERATOREN:
        return _OPERATOREN[type(knoten.op)](_rechne(knoten.left), _rechne(knoten.right))
    if isinstance(knoten, ast.UnaryOp) and type(knoten.op) in _OPERATOREN:
        return _OPERATOREN[type(knoten.op)](_rechne(knoten.operand))
    raise ValueError("nur Zahlen und + - * / ** % erlaubt")


def ausfuehren(name: str, argumente: Any, chat_id: str = "", chat: Any = None) -> str:
    """Werkzeug ausführen. Fehler werden als Text zurückgegeben, nicht als Absturz."""
    if isinstance(argumente, str):
        try:
            import json
            argumente = json.loads(argumente or "{}")
        except Exception:                                        # noqa: BLE001
            argumente = {}
    argumente = argumente or {}

    if name == "uhrzeit":
        jetzt, zone = _jetzt()
        return jetzt.strftime("%A, %d.%m.%Y %H:%M:%S") + zone
    if name == "rechnen":
        ausdruck = str(argumente.get("ausdruck") or "").strip()
        if not ausdruck:
            return "Fehler: kein Ausdruck übergeben"
        try:
            wert = _rechne(ast.parse(ausdruck, mode="eval"))
        except Exception as exc:                                 # noqa: BLE001
            return f"Fehler: {type(exc).__name__}: {exc}"
        return f"{wert:.10g}"
    if name == "notiz_speichern":
        text = str(argumente.get("text") or "").strip()
        if not text:
            return "Fehler: kein Text übergeben"
        if chat is None:
            return "Fehler: kein Speicher verfügbar"
        chat.merken(chat_id, text)
        return f"notiert: {text[:120]}"
    return f"Unbekanntes Werkzeug: {name}"
