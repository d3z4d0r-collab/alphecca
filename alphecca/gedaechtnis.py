"""Gedächtnis: Fakten behalten, wenn der Verlauf längst gekürzt ist — lokal, ohne Cloud.

Der Unterschied zu dem, was alphecca vorher hatte: Es wurden einfach die letzten 40 Notizen
genommen. Das ist *kein* Gedächtnis, das ist ein Verlaufsrest. Zwei Dinge waren falsch:

1. **Kein Auslöser.** Wer nichts explizit speichern ließ, hatte nichts gespeichert.
2. **Keine Relevanz.** Bei 40 Notizen im Budget kamen die neuesten mit, obwohl die Frage sich
   auf etwas von vor zehn Turns bezog.

Jetzt gilt:

- **Fakten werden erkannt**, wenn sie fallen („ich heiße …", „ich wohne in …", „ich mag …").
  Rein musterhaft, **kein Modellaufruf, keine Kosten** — das ist der Punkt an „ohne Cloud".
- **Fakten gelten global**, nicht pro Chat: der eigene Name ist im neuen Chat genauso wahr.
- **Ausgewählt wird nach Relevanz** (Stichwort-Überlappung mit der aktuellen Frage) und
  Aktualität, nicht nach Einfüge-Reihenfolge. Was nicht passt, kostet keine Tokens.
- **Ein Deckel bleibt**: das Gedächtnis frisst nie das Fenster, das ist die andere Hälfte des
  Arguments („nach 4 Turns ist Schluss").

Grenze, ehrlich benannt: keine Embeddings, keine semantische Suche. Stichwörter und Muster.
Für „wie heiße ich" und „was mag ich" reicht das; für „erinnere dich an das, was ich vor drei
Wochen andeutete" nicht.
"""
from __future__ import annotations

import re
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple

from alphecca import vektoren

# Was ein Fakt ist: Aussagen über den Nutzer, die auch morgen noch stimmen.
# Bewusst eng — „ich habe Hunger" ist kein Gedächtnis, „ich heiße Alex" schon.
FAKT_MUSTER: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\bich hei(ß|ss)e\s+([A-ZÄÖÜ][\wäöüß\- ]{1,30})", re.I), "Name"),
    (re.compile(r"\bmein name ist\s+([A-ZÄÖÜ][\wäöüß\- ]{1,30})", re.I), "Name"),
    (re.compile(r"\bich bin\s+(\d{1,3})\s*(jahre|j\.?|jahr)\b", re.I), "Alter"),
    (re.compile(r"\bich (wohne|lebe)\s+(in|bei)\s+([\wäöüß\- ]{2,30})", re.I), "Wohnort"),
    (re.compile(r"\bich (arbeite|bin tätig)\s+(als|bei)\s+([\wäöüß\- ]{2,40})", re.I), "Beruf"),
    (re.compile(r"\bich (mag|liebe|bevorzuge)\s+([\wäöüß\-, ]{2,50})", re.I), "Vorliebe"),
    # „ich esse für mein Leben gern Ananas auf Pizza" — der häufigste Fall, und mein Muster
    # kannte ihn nicht. Essen/Trinken/Hobby sind die Fakten, nach denen wirklich gefragt wird.
    # Ein Umstandswort dazwischen ist der Normalfall: „ich trinke MORGENS gern Kaffee" fiel durch,
    # weil das Muster das „gern" direkt hinter dem Verb erwartete.
    (re.compile(r"\bich (esse|trinke)\s+(?:[\wäöüß]{3,12}\s+)?(für mein leben gern\s+|am liebsten\s+|"
                r"sehr gern\s+|gern\s+|gerne\s+)([\wäöüß\-, ]{2,50})", re.I), "Essen/Trinken"),
    (re.compile(r"\bmein lieblings\w+ ist\s+([\wäöüß\-, ]{2,50})", re.I), "Liebling"),
    (re.compile(r"\bich (spiele|höre|lese|schaue|fahre)\s+(gern|gerne|am liebsten)\s+"
                r"([\wäöüß\-, ]{2,50})", re.I), "Hobby"),
    (re.compile(r"\bich (hasse|verabscheue)\s+([\wäöüß\-, ]{2,50})", re.I), "Abneigung"),
    (re.compile(r"\bich (spreche|nutze|lern(e)?)\s+(deutsch|englisch|python|javascript|"
                r"rust|go|c\+\+|java|typescript)\b", re.I), "Sprache/Werkzeug"),
    (re.compile(r"\b(meine|mein)\s+(frau|mann|freundin|freund|hund|katze|kind|kinder|auto|"
                r"projekt|firma|chef)\s+(heißt|ist)\s+([\wäöüß\- ]{2,40})", re.I), "Bezug"),
    # „ich trinke keinen Kaffee mehr" muss den Gegenstand mitnehmen: ohne „Kaffee" ist der Fakt
    # wertlos — und ein Präferenz-Widerspruch wäre gar nicht erkennbar (Issue #43). Der Zusatz
    # ist optional, damit „ich rauche nicht" weiter erkannt wird.
    (re.compile(r"\bich (esse|isst|rauche|trinke)\s+(nicht|keinen|keine|kein)"
                r"(?:\s+([\wäöüß\- ]{2,50}))?", re.I), "Gewohnheit"),
]

# Kategorien aus FAKT_MUSTER — für Texte, die mit „Essen/Trinken: …" beginnen.
ALLE_ARTEN: frozenset = frozenset(art for _, art in FAKT_MUSTER)

# Wörter, die bei der Relevanz nichts aussagen.
STOPP = {
    "der", "die", "das", "und", "oder", "aber", "ich", "du", "er", "sie", "es", "wir", "ihr",
    "ist", "sind", "war", "hat", "habe", "haben", "ein", "eine", "einen", "nicht", "mit", "von",
    "für", "auf", "aus", "bei", "was", "wie", "wer", "wo", "wann", "warum", "bitte", "mal",
    "mir", "mich", "dir", "dich", "auch", "noch", "schon", "nur", "dass", "wenn", "dann",
    "the", "and", "you", "for", "with", "this", "that", "what", "how",
}


def _woerter(text: str) -> set:
    return {w for w in re.findall(r"[\wäöüß]{3,}", (text or "").lower()) if w not in STOPP}


# Nach einem Komma schreibt niemand das "ich" noch einmal: "ich heiße Tom, wohne in Köln,
# esse gern Pizza". Ohne das ergänzte Subjekt wäre nur der erste Fakt erkannt worden.
VERB_OHNE_ICH = re.compile(
    r"^(wohne|lebe|bin|hei(ß|ss)e|esse|trinke|spiele|h(ö|oe)re|lese|arbeite|mag|liebe|hasse|"
    r"rauche|bevorzuge)\b", re.I)


def fakten_aus(text: str) -> List[str]:
    """Nutzerfakten aus einer Nachricht ziehen. Mehrere möglich, Duplikate raus."""
    gefunden: List[str] = []
    for satz in re.split(r"(?<=[.!?;])\s+|\n+|,\s+", text or ""):
        satz = satz.strip()
        if not satz or len(satz) > 300:
            continue
        if VERB_OHNE_ICH.match(satz):                 # "wohne in Bremen" -> "ich wohne in Bremen"
            satz = "ich " + satz
        for muster, art in FAKT_MUSTER:
            for treffer in muster.finditer(satz):
                fakt = f"{art}: {treffer.group(0).strip(' .,;:')}"
                if fakt not in gefunden:
                    gefunden.append(fakt)
    return gefunden


# Kategorien, von denen es genau einen Wert gibt: „wohne in Bremen" gilt nicht mehr, sobald
# „wohne in Hamburg" fällt. Sammlungen (Vorliebe, Essen/Trinken, Hobby …) stehen hier absichtlich
# nicht: „gern Pizza" und „gern Pasta" sind kein Widerspruch.
FUNKTIONALE_SLOTS: Tuple[str, ...] = ("Name", "Alter", "Wohnort", "Beruf")


def slot_von(text: str) -> Optional[str]:
    """Slot eines Fakts — oder None, wenn mehrere Werte nebeneinander gelten dürfen.

    `fakten_aus` schreibt die Kategorie vorn dran („Wohnort: ich wohne in Bremen"). Ein freier
    Text — etwa der Werkzeugaufruf `notiz_speichern` mit „ich wohne in Bremen" — wird gegen die
    Muster geprüft, damit derselbe Fakt denselben Slot trifft.
    """
    t = (text or "").strip()
    kopf, trenner, rest = t.partition(":")
    if trenner and rest.strip() and kopf.strip() in FUNKTIONALE_SLOTS:
        return kopf.strip()
    for muster, art in FAKT_MUSTER:
        if art in FUNKTIONALE_SLOTS and muster.search(t):
            return art
    return None


def _wert_tokens(text: str) -> frozenset:
    """Wörter, die den Wert tragen — ohne Kategorie-Präfix und ohne Füllwörter.

    Damit unterscheidet `ablegen` ein Duplikat („Name: ich heiße Alex" / „ich heiße Alex")
    von einem neuen Wert im selben Slot („… Alex" / „… Tom"); Zahlen zählen mit, sonst wäre
    „ich bin 41 Jahre" gleich „ich bin 42 Jahre".
    """
    t = (text or "").strip()
    kopf, trenner, rest = t.partition(":")
    if trenner and kopf.strip() in FUNKTIONALE_SLOTS:
        t = rest
    fuelle = STOPP | {"in", "im", "am", "als", "bei", "bin", "ist", "mein", "meine"}
    return frozenset(w for w in re.findall(r"[\wäöüß]+", t.lower()) if w not in fuelle)


# Präferenzen sind kein funktionaler Slot wie der Wohnort: „gern Pizza" und „gern Pasta" gelten
# nebeneinander. Aber derselbe Gegenstand mit umgekehrter Aussage („gern Kaffee" / „keinen Kaffee
# mehr") ist ein Widerspruch — der alte Fakt wird `ersetzt`, statt beide Zeilen in den Block zu
# legen (Issue #43).
PRAEFERENZ_MARKER = re.compile(r"\b(gern|gerne|liebsten|mag|liebe|hasse|verabscheue|bevorzuge)\b",
                               re.I)
VERNEINUNG = re.compile(r"\b(nicht|kein|keine|keinen|keiner|keines|nie|niemals|hasse|"
                        r"verabscheue)\b", re.I)
PRAEFERENZ_VERB = re.compile(
    r"\b(trinke|trinkt|esse|isst|rauche|raucht|mag|liebe|hasse|verabscheue|bevorzuge|spiele|"
    r"spielt|h(ö|oe)re|h(ö|oe)rt|lese|schaue|fahre)\b", re.I)
# Wörter, die den Gegenstand nicht tragen: Aussage, Verb, Umstandswort, Verneinung.
PRAEFERENZ_FUELL = frozenset({
    "gern", "gerne", "liebsten", "sehr", "total", "echt", "eigentlich", "immer", "oft",
    "manchmal", "meistens", "morgens", "abends", "mittags", "nachts", "täglich", "taeglich",
    "regelmäßig", "regelmaessig", "früher", "frueher", "mehr", "nicht", "kein", "keine",
    "keinen", "keiner", "keines", "nie", "niemals", "trinke", "trinkt", "esse", "isst",
    "rauche", "raucht", "mag", "liebe", "hasse", "verabscheue", "bevorzuge", "spiele", "spielt",
    "höre", "hoere", "hört", "hoert", "lese", "schaue", "fahre", "mein", "meine", "meinen",
    "meinem", "meiner", "am", "für", "fuer", "leben", "mit",
})


def _ohne_kategorie(text: str) -> str:
    """Kategorie-Präfix abstreifen („Essen/Trinken: ich trinke gern Kaffee" → „ich trinke …")."""
    t = (text or "").strip()
    kopf, trenner, rest = t.partition(":")
    if trenner and rest.strip() and kopf.strip() in ALLE_ARTEN:
        return rest.strip()
    return t


def praeferenz(text: str) -> Optional[Tuple[frozenset, bool]]:
    """Gegenstand und Aussage einer Vorliebe/Abneigung — oder None, wenn keine Präferenz.

    „ich trinke gern Kaffee" → ({kaffee}, False), „ich trinke keinen Kaffee mehr" → ({kaffee}, True),
    „ich trinke gern Tee" → ({tee}, False). Ohne Gegenstand („ich rauche nicht") → None.
    """
    t = _ohne_kategorie(text)
    if not (PRAEFERENZ_MARKER.search(t) or (VERNEINUNG.search(t) and PRAEFERENZ_VERB.search(t))):
        return None
    gegenstand = frozenset(w for w in re.findall(r"[\wäöüß]{3,}", t.lower())
                           if w not in STOPP and w not in PRAEFERENZ_FUELL)
    if not gegenstand:
        return None
    return gegenstand, bool(VERNEINUNG.search(t))


def _gleicher_gegenstand(a: frozenset, b: frozenset) -> bool:
    """Derselbe Gegenstand? „Kaffee mit Milch" trifft „Kaffee" (Teilmenge), „Kaffee" nicht „Tee"."""
    return bool(a & b) and (a <= b or b <= a)


def relevanz(note: str, prompt: str) -> float:
    """Wie gut passt eine Notiz zur Frage? Stichwort-Überlappung, plus kleiner Frische-Bonus."""
    w_frage = _woerter(prompt)
    w_note = _woerter(note)
    if not w_frage or not w_note:
        return 0.0
    treffer = len(w_frage & w_note)
    return treffer / (len(w_frage) ** 0.5)


def _tabelle(conn: sqlite3.Connection) -> None:
    conn.execute("""
        create table if not exists notizen (
            id integer primary key autoincrement,
            chat_id text not null, text text not null, ts real not null)""")
    spalten = {r[1] for r in conn.execute("pragma table_info(notizen)")}
    if "bereich" not in spalten:                     # Migration alter Installationen
        conn.execute("alter table notizen add column bereich text default 'chat'")
    if "slot" not in spalten:
        conn.execute("alter table notizen add column slot text")
    if "status" not in spalten:
        conn.execute("alter table notizen add column status text not null default 'aktiv'")
    if "ersetzt_durch" not in spalten:
        conn.execute("alter table notizen add column ersetzt_durch integer")
    conn.execute("create index if not exists idx_notizen_chat on notizen(chat_id, id)")


def _enthaelt_aehnliches(text: str, andere: str) -> bool:
    """Steckt eine der beiden Aussagen in der anderen?

    Nötig, weil derselbe Fakt auf zwei Wegen hereinkommt: als Werkzeugaufruf des Modells
    („Trinkt morgens gern Kaffee mit Milch.") und als Mustertreffer („Essen/Trinken: ich trinke
    morgens gern Kaffee mit Milch"). Wortgleich sind die nie — der Inhalt ist derselbe.
    Gemessen am kleineren Wortvorrat, damit die längere Formulierung nicht alles schluckt.
    """
    wa, wb = _woerter(text), _woerter(andere)
    if not wa or not wb:
        return False
    gemeinsam = len(wa & wb) / min(len(wa), len(wb))
    return gemeinsam >= 0.75


def ablegen(conn: sqlite3.Connection, text: str, chat_id: str, bereich: str = "chat",
            einbetter: Optional[Dict[str, Any]] = None) -> bool:
    """Notiz speichern (nicht doppelt) — und gleich einbetten, wenn ein Endpunkt da ist."""
    text = (text or "").strip()
    if not text:
        return False
    bereits = conn.execute(
        "select 1 from notizen where text=? and bereich=? and status='aktiv' "
        "and (chat_id=? or bereich='global') limit 1", (text[:500], bereich, chat_id)).fetchone()
    if bereits:
        return False
    # Sinngemäße Doppel: derselbe Fakt in anderer Formulierung kostet bei jedem Turn Tokens.
    # Nur aktive: ein ersetzter Fakt („wohne in Bremen", ersetzt durch Hamburg) darf wieder
    # aufgenommen werden, wenn er erneut fällt.
    slot = slot_von(text)
    praef = praeferenz(text)
    zu_ersetzen: List[int] = []
    for (anderer_id, anderer) in conn.execute(
            "select id, text from notizen where status='aktiv' and (chat_id=? or bereich='global') "
            "order by id desc limit 200", (chat_id,)):
        andere_praef = praeferenz(anderer)
        if praef and andere_praef and _gleicher_gegenstand(praef[0], andere_praef[0]):
            # Derselbe Gegenstand: gleiche Aussage = Duplikat (nichts tun), umgekehrte Aussage
            # = Widerspruch (der alte Fakt wird unten als ersetzt markiert).
            if praef[1] == andere_praef[1]:
                return False
            zu_ersetzen.append(int(anderer_id))
            continue
        if not _enthaelt_aehnliches(text, anderer):
            continue
        # Gleicher Slot, anderer Wert („… als Bäcker" / „… als Koch"): das ist kein Duplikat,
        # sondern eine Ablösung — der alte Fakt wird unten als ersetzt markiert.
        if slot and slot_von(anderer) == slot and _wert_tokens(text) != _wert_tokens(anderer):
            continue
        return False
    jetzt = time.time()
    cur = conn.execute(
        "insert into notizen (chat_id, text, ts, bereich, slot, status) values (?,?,?,?,?,'aktiv')",
        (chat_id, text[:500], jetzt, bereich, slot))
    neu_id = int(cur.lastrowid or 0)
    if slot:
        # Ein Slot trägt genau einen Wert: Der alte Fakt wird nicht gelöscht, sondern als
        # ersetzt markiert (Audit bleibt), und zählt nicht mehr zum Gedächtnisblock.
        conn.execute(
            "update notizen set status='ersetzt', ersetzt_durch=? "
            "where slot=? and status='aktiv' and id<>? and (chat_id=? or bereich='global')",
            (neu_id, slot, neu_id, chat_id))
    if zu_ersetzen:
        conn.executemany(
            "update notizen set status='ersetzt', ersetzt_durch=? where id=? and status='aktiv'",
            [(neu_id, i) for i in zu_ersetzen])
    if einbetter:
        vektor = vektoren.einbetten([text], einbetter.get("basis", ""),
                                    einbetter.get("modell", ""))
        if vektor:
            vektoren.speichern(conn, int(cur.lastrowid), vektor[0],
                               einbetter.get("modell", ""), jetzt)
    return True


def nachruesten(conn: sqlite3.Connection, einbetter: Dict[str, Any], max_n: int = 60) -> int:
    """Alte Notizen ohne Vektor nachträglich einbetten. Begrenzt, damit der Start schnell bleibt."""
    if not einbetter:
        return 0
    vektoren._tabelle(conn)                    # Tabelle erst anlegen, dann joinen
    modell = str(einbetter.get("modell") or "")
    # Fehlende UND veraltete: nach einem Modellwechsel stehen alte Vektoren noch da, passen aber
    # nicht mehr zur Frage. Ohne Modellnamen (fremder Endpunkt ohne Angabe) bleibt es beim Fehlen.
    bedingung = "v.notiz_id is null" + (" or v.modell != ?" if modell else "")
    parameter = ((modell, max_n) if modell else (max_n,))
    fehlend = list(conn.execute(
        "select n.id, n.text from notizen n left join vektoren v on v.notiz_id = n.id "
        f"where n.status='aktiv' and ({bedingung}) order by n.id desc limit ?", parameter))
    if not fehlend:
        return 0
    vektoren_liste = vektoren.einbetten([t for _, t in fehlend], einbetter.get("basis", ""),
                                        einbetter.get("modell", ""))
    if not vektoren_liste:
        return 0
    for (notiz_id, _), vek in zip(fehlend, vektoren_liste):
        vektoren.speichern(conn, int(notiz_id), vek, einbetter.get("modell", ""))
    return len(vektoren_liste)


def loeschen(conn: sqlite3.Connection, notiz_id: int) -> int:
    """Notiz **und** ihren Vektor entfernen.

    Ein „vergiss das" darf den Fingerabdruck nicht liegen lassen: der Vektor im Speicher ist die
    Aussage in Zahlenform. Rückgabe: wie viele Notizen getroffen wurden.
    """
    vektoren._tabelle(conn)                    # Tabelle sicherstellen, bevor gelöscht wird
    conn.execute("delete from vektoren where notiz_id = ?", (int(notiz_id),))
    return conn.execute("delete from notizen where id = ?", (int(notiz_id),)).rowcount


# --------------------------------------------------------------------- Verdichten (Stufe 2)
# Issue #43, Teil 2: mehrere Fakten derselben Art zu *einer* Zeile zusammenfassen, statt sie zu
# stapeln. Das ist der einzige Weg im ganzen Modul, der ein Modell braucht — deshalb läuft er
# **nur auf Befehl** und erst ab einer Größe, ab der es sich lohnt (Vorgabe des Eigentümers,
# 19.12.2026). Im Routinebetrieb fällt kein Aufruf an, und unterhalb der Schwelle wird der
# Verdichter nicht einmal gerufen.
VERDICHTEN_AB = 50

# Was ein Aufruf zurückgeben darf. Länger ist keine Zeile mehr, sondern eine Antwort.
VERDICHTET_MAX = 500


def art_von(text: str) -> Optional[str]:
    """Kategorie eines Fakts („Essen/Trinken: ich esse gern Pizza" → „Essen/Trinken"), sonst None.

    Ein Text ohne erkannte Kategorie bleibt außen vor: ohne Art gibt es keine Gruppe, und was
    nicht zusammengehört, wird auch nicht zusammengefasst.
    """
    kopf, trenner, rest = (text or "").strip().partition(":")
    if trenner and rest.strip() and kopf.strip() in ALLE_ARTEN:
        return kopf.strip()
    return None


def aktive(conn: sqlite3.Connection, chat_id: str) -> int:
    """Wie viele Fakten gelten in diesem Chat? Globale plus die eigenen, ersetzte nicht."""
    return int(conn.execute(
        "select count(*) from notizen where status='aktiv' and (bereich='global' or chat_id=?)",
        (chat_id,)).fetchone()[0])


def verdichtbare_gruppen(conn: sqlite3.Connection,
                         chat_id: str) -> List[Tuple[str, List[Tuple[int, str]]]]:
    """Aktive Fakten nach Art gruppiert — nur Arten mit mindestens zwei Fakten.

    Ein einzelner Fakt hat nichts zu verdichten. Die Reihenfolge ist stabil (nach Art), damit
    ein Trockenlauf und der echte Lauf dasselbe zeigen.
    """
    gruppen: Dict[str, List[Tuple[int, str]]] = {}
    for notiz_id, text in conn.execute(
            "select id, text from notizen where status='aktiv' and (bereich='global' or chat_id=?) "
            "order by id", (chat_id,)):
        art = art_von(text)
        if art:
            gruppen.setdefault(art, []).append((int(notiz_id), text))
    return sorted(((art, zeilen) for art, zeilen in gruppen.items() if len(zeilen) > 1),
                  key=lambda paar: paar[0])


def verdichtungs_prompt(art: str, texte: List[str]) -> str:
    """Der Auftrag an das Modell: eine Zeile, kein Verlust, kein Vorwort."""
    zeilen = "\n".join(f"- {t}" for t in texte)
    return (
        f"Fasse die folgenden Notizen der Art \u201e{art}\u201c zu genau einer Zeile zusammen.\n"
        f"Behalte jede Information: mehrere Vorlieben, Abneigungen und Gewohnheiten gehören in "
        f"dieselbe Zeile, getrennt durch Komma. Nichts weglassen, nichts dazuerfinden.\n"
        f"Antworte nur mit dieser Zeile — ohne Vorwort, ohne Aufzählungszeichen, ohne Einleitung.\n\n"
        f"{zeilen}")


def verdichten(conn: sqlite3.Connection, chat_id: str, verdichter: Any,
               schwellwert: int = VERDICHTEN_AB, einbetter: Optional[Dict[str, Any]] = None,
               max_gruppen: int = 12) -> Dict[str, Any]:
    """Gruppen mit mehr als einem Fakt vom Modell zu einer Zeile zusammenfassen.

    `verdichter` ist ein Aufruf `(prompt) -> str` — im Betrieb das Backend, im Test eine
    Attrappe. Rückgabe (auch für den Trockenlauf lesbar):

        {"aktiv": n, "schwelle": s, "gruppen": m, "verdichtet": k, "rufe": r,
         "grund": None | "zu_wenig" | "keine_gruppen"}

    Regeln, die hier gelten:
    - Unter `schwellwert` aktiven Fakten passiert **nichts** und `verdichter` wird nicht gerufen.
    - Der alte Fakt verschwindet nicht: `status='ersetzt'`, `ersetzt_durch=<neue id>` (Audit).
    - Eine leere, zu lange oder unveränderte Antwort wird verworfen (nichts halb Erfundenes
      ersetzt echte Fakten) — der Aufruf zählt trotzdem, damit die Quittung ehrlich bleibt.
    """
    zahl = aktive(conn, chat_id)
    ergebnis: Dict[str, Any] = {"aktiv": zahl, "schwelle": schwellwert, "gruppen": 0,
                               "verdichtet": 0, "rufe": 0, "grund": None}
    if zahl < schwellwert:
        ergebnis["grund"] = "zu_wenig"
        return ergebnis
    gruppen = verdichtbare_gruppen(conn, chat_id)
    ergebnis["gruppen"] = len(gruppen)
    if not gruppen:
        ergebnis["grund"] = "keine_gruppen"
        return ergebnis
    for art, zeilen in gruppen[:max_gruppen]:
        roh = verdichter(verdichtungs_prompt(art, [t for _, t in zeilen]))
        ergebnis["rufe"] += 1
        neu = ""
        for kandidat in str(roh or "").splitlines():
            kandidat = kandidat.strip().lstrip("-•*").strip()
            if kandidat:
                neu = kandidat
                break
        if not neu or len(neu) > VERDICHTET_MAX:
            continue
        rumpf = _ohne_kategorie(neu)
        unveraendert = any(rumpf.lower() == _ohne_kategorie(t).lower() for _, t in zeilen)
        if unveraendert:
            continue                      # nichts gewonnen — dann auch nichts ersetzen
        if art_von(neu) is None:
            neu = f"{art}: {neu}"
        bereich = "global" if all(r[0] == "global" for r in conn.execute(
            "select bereich from notizen where id in (%s)" % ",".join("?" * len(zeilen)),
            tuple(nid for nid, _ in zeilen))) else "chat"
        jetzt = time.time()
        cur = conn.execute(
            "insert into notizen (chat_id, text, ts, bereich, slot, status) "
            "values (?,?,?,?,NULL,'aktiv')", (chat_id, neu[:VERDICHTET_MAX], jetzt, bereich))
        neu_id = int(cur.lastrowid or 0)
        conn.executemany(
            "update notizen set status='ersetzt', ersetzt_durch=? where id=? and status='aktiv'",
            [(neu_id, nid) for nid, _ in zeilen])
        if einbetter:
            vektor = vektoren.einbetten([neu], einbetter.get("basis", ""),
                                        einbetter.get("modell", ""))
            if vektor:
                vektoren.speichern(conn, neu_id, vektor[0], einbetter.get("modell", ""), jetzt)
        ergebnis["verdichtet"] += 1
    return ergebnis


def _zeilen(conn: sqlite3.Connection, chat_id: str) -> List[str]:
    """Alle Notizen, die diesen Chat betreffen: globale plus die eigenen."""
    return [r[0] for r in conn.execute(
        "select text from notizen where status='aktiv' and (bereich='global' or chat_id=?) "
        "order by id desc", (chat_id,))]


def block(conn: sqlite3.Connection, chat_id: str, prompt: str, max_zeichen: int,
          einbetter: Optional[Dict[str, Any]] = None) -> str:
    """Der Gedächtnisblock für diesen Turn.

    Hybrid, wie er sich in der Praxis bewährt hat: **Stichwörter zuerst** (billig, exakt, kein
    Modell nötig), dann **Vektoren** für das, was anders formuliert ist („was esse ich gern" →
    „ich liebe Ananas auf Pizza"). Ohne Bezug wird nichts mitgeschickt; der Deckel ist hart.
    """
    if max_zeichen <= 0:
        return ""
    zeilen = list(conn.execute(
        "select id, text from notizen where status='aktiv' and (bereich='global' or chat_id=?) "
        "order by id desc", (chat_id,)))
    if not zeilen:
        return ""

    # 1) Stichwort-Treffer, nach Überlappung sortiert
    treffer: List[Tuple[float, int, str]] = []
    for notiz_id, text in zeilen:
        r = relevanz(text, prompt)
        if r > 0:
            treffer.append((r, -int(notiz_id), text))
    treffer.sort(reverse=True)
    gewaehlt: List[str] = [t for _, _, t in treffer]

    # 2) Semantische Treffer ergänzen, die über Stichwörter nicht gefunden wurden
    if einbetter and prompt.strip():
        try:
            aehnlich = vektoren.aehnliche(conn, prompt, einbetter.get("basis", ""),
                                          einbetter.get("modell", ""),
                                          einbetter.get("schwelle"))
        except Exception:                                          # noqa: BLE001
            aehnlich = {}
        if aehnlich:
            texte = {int(nid): text for nid, text in zeilen}
            for notiz_id, _wert in sorted(aehnlich.items(), key=lambda kv: -kv[1]):
                text = texte.get(int(notiz_id))
                if text and text not in gewaehlt:
                    gewaehlt.append(text)

    # 3) Deckel: was nicht passt, kostet nichts
    block_zeilen: List[str] = []
    laenge = 0
    for text in gewaehlt:
        if laenge + len(text) + 2 > max_zeichen:
            continue
        block_zeilen.append(text)
        laenge += len(text) + 2
    return "\n".join(block_zeilen)


def gedaechtnis_zeile(conn: sqlite3.Connection, chat_id: str) -> Dict[str, int]:
    """Für Diagnose: wie viele Fakten gibt es, wie viele gelten global?"""
    gesamt = conn.execute("select count(*) from notizen").fetchone()[0]
    global_ = conn.execute("select count(*) from notizen where bereich='global'").fetchone()[0]
    eigen = conn.execute("select count(*) from notizen where chat_id=? and bereich='chat'",
                         (chat_id,)).fetchone()[0]
    return {"gesamt": gesamt, "global": global_, "chat": eigen}
