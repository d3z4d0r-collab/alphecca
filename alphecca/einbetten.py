"""Embedding-Modell auf Knopfdruck: llama.cpp holen, Modell holen, Server starten.

Warum ein eigener Server und keine Python-Bibliothek: alphecca hat keine Abhängigkeiten — die
Vektorsuche darf nicht an onnxruntime/sentence-transformers hängen, sonst ist der Exe-Weg kaputt.
llama.cpp ist eine einzelne Binärdatei pro Plattform (CPU oder Vulkan/GPU) und liegt als GGUF daneben.

Es wird nichts mitgeliefert: das Modell kommt erst, wenn jemand Vektoren will, und liegt im
Datenordner — nicht im Paket.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from alphecca import pfade

# Was angeboten wird. Größen sind gemessen, nicht geschätzt (HF-Blob-Größen).
MODELLE: Dict[str, Dict[str, Any]] = {
    "bge-small": {
        "titel": "bge-small-en-v1.5 — 37 MB, 384 Dim., englisch, schnell auf CPU",
        "repo": "CompendiumLabs/bge-small-en-v1.5-gguf",
        "datei": "bge-small-en-v1.5-q8_0.gguf",
        "mb": 36.8,
        "dim": 384,
        "sprachen": "englisch",
    },
    "qwen3-0.6b": {
        "titel": "Qwen3-Embedding-0.6B — 639 MB, 1024 Dim., mehrsprachig",
        "repo": "Qwen/Qwen3-Embedding-0.6B-GGUF",
        "datei": "Qwen3-Embedding-0.6B-Q8_0.gguf",
        "mb": 639.2,
        "dim": 1024,
        "sprachen": "mehrsprachig (auch deutsch)",
    },
}
STANDARD_MODELL = "qwen3-0.6b"

# llama.cpp-Builds: CPU läuft überall, Vulkan nimmt die GPU (AMD/NVIDIA/Intel).
PAKETE = {
    "cpu": {
        "Windows": "win-cpu-x64.zip",
        "Linux": "ubuntu-x64.tar.gz",
        "Darwin": "macos-arm64.zip",
    },
    "gpu": {
        "Windows": "win-vulkan-x64.zip",
        "Linux": "ubuntu-vulkan-x64.tar.gz",
        "Darwin": "macos-arm64.zip",
    },
}

STANDARD_PORT = 8085
GITHUB_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=15"


class EinbettFehler(RuntimeError):
    """Alles, was beim Laden/Starten schiefgeht — mit Satz, den ein Nutzer lesen kann."""


def ordner() -> Path:
    ziel = pfade.daten_ordner() / "modelle"
    ziel.mkdir(parents=True, exist_ok=True)
    return ziel


def modell_datei(schluessel: str) -> Path:
    return ordner() / MODELLE[_modell_key(schluessel)]["datei"]


def _modell_key(schluessel: str) -> str:
    wahl = (schluessel or STANDARD_MODELL).strip().lower()
    if wahl in MODELLE:
        return wahl
    for key, eintrag in MODELLE.items():
        if wahl == eintrag["datei"].lower() or wahl == eintrag["repo"].lower():
            return key
    raise EinbettFehler(f"unbekanntes Modell '{schluessel}' — bekannt: {', '.join(MODELLE)}")


# ---------------------------------------------------------------------------------------------
# Herunterladen
# ---------------------------------------------------------------------------------------------
def _hole_json(url: str, timeout: float = 30.0) -> Any:
    anfrage = urllib.request.Request(url, headers={"User-Agent": _kennung()})
    with urllib.request.urlopen(anfrage, timeout=timeout) as antwort:            # noqa: S310
        return json.loads(antwort.read().decode("utf-8"))


def _kennung() -> str:
    from alphecca import __version__
    return f"alphecca/{__version__}"


def passendes_paket(geraet: str = "cpu") -> Dict[str, Any]:
    """Neueste llama.cpp-Release mit passendem Asset finden (die 'latest'-Release hat keine Binaries)."""
    muster = PAKETE.get((geraet or "cpu").lower(), PAKETE["cpu"]).get(platform.system())
    if not muster:
        raise EinbettFehler(f"für {platform.system()} gibt es kein fertiges llama.cpp-Paket")
    merker = ordner() / "llama.json"
    if merker.exists():
        try:
            alt = json.loads(merker.read_text(encoding="utf-8"))
            if alt.get("muster") == muster and alt.get("url"):
                return alt
        except (ValueError, OSError):
            pass
    try:
        releases = _hole_json(GITHUB_API, timeout=45)
    except Exception as exc:                                            # noqa: BLE001
        raise EinbettFehler(f"GitHub nicht erreichbar ({exc.__class__.__name__}) — "
                            "ohne Netz geht nur ein eigener Endpunkt") from exc
    for rel in releases:
        for asset in rel.get("assets") or []:
            if asset.get("name", "").endswith(muster):
                daten = {"muster": muster, "tag": rel.get("tag_name"),
                         "url": asset.get("browser_download_url"),
                         "name": asset.get("name"), "groesse": asset.get("size") or 0}
                merker.write_text(json.dumps(daten, indent=2), encoding="utf-8")
                return daten
    raise EinbettFehler(f"kein llama.cpp-Paket '{muster}' in den letzten Releases gefunden")


def herunterladen(url: str, ziel: Path, groesse: int = 0,
                  fortschritt: Optional[Callable[[int, int], None]] = None,
                  pruefung: str = "") -> Path:
    """Mit Fortschritt in eine .teil-Datei, danach umbenennen — halbe Downloads bleiben nicht liegen.

    Geprüft wird gegen die Content-Length des Servers, nicht gegen eine geschätzte Megabyte-Zahl:
    die Schätzung wich um 5 % ab und hat einen vollständigen Download verworfen.
    """
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil = ziel.with_suffix(ziel.suffix + ".teil")
    anfrage = urllib.request.Request(url, headers={"User-Agent": _kennung()})
    with urllib.request.urlopen(anfrage, timeout=120) as antwort:             # noqa: S310
        aus_kopf = int(antwort.headers.get("Content-Length") or 0)
        gesamt = aus_kopf or groesse
        with teil.open("wb") as datei:
            geholt = 0
            while True:
                block = antwort.read(1 << 16)
                if not block:
                    break
                datei.write(block)
                geholt += len(block)
                if fortschritt:
                    fortschritt(geholt, gesamt)
    geholt = teil.stat().st_size
    if aus_kopf and geholt < aus_kopf * 0.99:
        teil.unlink(missing_ok=True)
        raise EinbettFehler(f"Download unvollständig: {geholt} von {aus_kopf} Bytes")
    if not aus_kopf and geholt < 1024:
        teil.unlink(missing_ok=True)
        raise EinbettFehler(f"Download kam leer zurück ({geholt} Bytes) von {url}")
    if pruefung == "gguf" and teil.read_bytes()[:4] != b"GGUF":
        teil.unlink(missing_ok=True)
        raise EinbettFehler("die Datei ist kein GGUF-Modell (Kopfzeile passt nicht)")
    os.replace(teil, ziel)
    return ziel


def entpacken(paket: Path, ziel: Path) -> Path:
    """Zip oder tar.gz nach ziel entpacken und llama-server darin finden."""
    ziel.mkdir(parents=True, exist_ok=True)
    if paket.name.endswith(".zip"):
        with zipfile.ZipFile(paket) as archiv:
            for eintrag in archiv.infolist():
                name = eintrag.filename
                if name.startswith("/") or ".." in Path(name).parts:
                    continue                                   # kein Ausbruch aus dem Zielordner
                archiv.extract(eintrag, ziel)
    else:
        with tarfile.open(paket) as archiv:
            for eintrag in archiv.getmembers():
                if not eintrag.isfile():
                    continue
                if eintrag.name.startswith("/") or ".." in Path(eintrag.name).parts:
                    continue
                archiv.extract(eintrag, ziel, filter="data")
    treffer = loese_server(ziel)
    if not treffer:
        raise EinbettFehler("im Paket war kein llama-server enthalten")
    return treffer


def loese_server(ordner_: Path) -> Optional[Path]:
    namen = ("llama-server.exe", "llama-server")
    for name in namen:
        for pfad in ordner_.rglob(name):
            if pfad.is_file():
                return pfad
    return None


def paket_ordner(geraet: str) -> Path:
    return ordner() / f"llama-{geraet.lower()}"


# ---------------------------------------------------------------------------------------------
# Laden / Starten / Stoppen
# ---------------------------------------------------------------------------------------------
def _melder(fortschritt: Optional[Callable[[str, int, int], None]],
            was: str) -> Optional[Callable[[int, int], None]]:
    """Fortschritt mit Namen — als Funktion, damit kein Lambda einen Rückgabewert mitbringt."""
    if not fortschritt:
        return None

    def innen(geholt: int, gesamt: int) -> None:
        fortschritt(was, geholt, gesamt)

    return innen


def laden(modell: str = STANDARD_MODELL, geraet: str = "cpu",
          fortschritt: Optional[Callable[[str, int, int], None]] = None) -> Dict[str, Any]:
    """Binärpaket und GGUF holen, falls sie fehlen. Gibt die Pfade zurück."""
    schluessel = _modell_key(modell)
    eintrag = MODELLE[schluessel]
    geraet = (geraet or "cpu").lower()

    server = loese_server(paket_ordner(geraet))
    if not server:
        paket = passendes_paket(geraet)
        ziel = paket_ordner(geraet) / (paket.get("name") or "llama.zip")
        if not ziel.exists():
            if fortschritt:
                fortschritt(f"llama.cpp ({geraet})", 0, paket.get("groesse") or 0)
            herunterladen(paket["url"], ziel, int(paket.get("groesse") or 0),
                          _melder(fortschritt, f"llama.cpp ({geraet})"))
        server = entpacken(ziel, paket_ordner(geraet))

    gguf = modell_datei(schluessel)
    if not gguf.exists():
        url = f"https://huggingface.co/{eintrag['repo']}/resolve/main/{eintrag['datei']}"
        if fortschritt:
            fortschritt(eintrag["datei"], 0, int(eintrag["mb"] * 1024 * 1024))
        herunterladen(url, gguf, int(eintrag["mb"] * 1024 * 1024),
                      _melder(fortschritt, eintrag["datei"]), pruefung="gguf")

    return {"server": str(server), "modell": str(gguf), "modell_key": schluessel,
            "dim": eintrag["dim"], "geraet": geraet}


def _spawnen(befehl_: List[str], cwd: str):
    """Server vom Aufrufer lösen: sonst beendet Windows (oder ein Job/Container) den Prozess,
    sobald 'alphecca einbetten' fertig ist — der Server soll aber weiterlaufen."""
    # close_fds: sonst erbt der Server ein Handle auf das PyInstaller-Temp-Verzeichnis (_MEI…)
    # und der Exe-Aufruf lässt es beim Beenden liegen.
    # PyInstaller-Onefile setzt _PYI_*/_MEIPASS-Variablen; ein Kind mit diesen Variablen hält
    # beim Beenden das Temp-Verzeichnis des Aufrufers offen ("Failed to remove temporary directory").
    umgebung = {k: v for k, v in os.environ.items()
                if not k.startswith("_PYI") and k != "_MEIPASS"}
    optionen: Dict[str, Any] = {"env": umgebung, "cwd": cwd, "stdout": subprocess.DEVNULL,
                                "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL,
                                "close_fds": True}
    if os.name == "nt":
        grund = (getattr(subprocess, "DETACHED_PROCESS", 0)
                 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                 | getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            return subprocess.Popen(befehl_, creationflags=grund
                                    | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000),
                                    **optionen)                       # noqa: S603
        except OSError:
            return subprocess.Popen(befehl_, creationflags=grund, **optionen)  # noqa: S603
    return subprocess.Popen(befehl_, start_new_session=True, **optionen)        # noqa: S603


def freier_port(start: int = STANDARD_PORT) -> int:
    for port in range(start, start + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as test:
            try:
                test.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    return start


def befehl(server: str, modell: str, port: int, geraet: str = "cpu") -> List[str]:
    """llama-server im Embedding-Modus. -ngl 99 legt alles auf die GPU, 0 bleibt auf der CPU."""
    return [server, "-m", modell, "--embeddings", "--host", "127.0.0.1",
            "--port", str(port), "-ngl", "99" if geraet == "gpu" else "0",
            "-c", "2048", "-b", "2048", "-ub", "2048", "--no-webui"]


def laeuft(port: int) -> bool:
    """/health von llama-server fragen — 200 heißt geladen, alles andere nicht."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as antwort:  # noqa: S310
            return antwort.status == 200
    except Exception:                                                     # noqa: BLE001
        return False


def warten(port: int, sekunden: float = 120.0) -> bool:
    ende = time.time() + sekunden
    while time.time() < ende:
        if laeuft(port):
            return True
        time.sleep(0.5)
    return False


def serverdatei() -> Path:
    return ordner() / "server.json"


def stand() -> Dict[str, Any]:
    """Was liegt da, läuft es, wo läuft es."""
    daten: Dict[str, Any] = {"installiert": [], "server": None, "laeuft": False}
    for schluessel, eintrag in MODELLE.items():
        datei = modell_datei(schluessel)
        if datei.exists():
            daten["installiert"].append({"key": schluessel, "datei": datei.name,
                                         "mb": round(datei.stat().st_size / 1e6, 1),
                                         "dim": eintrag["dim"], "sprachen": eintrag["sprachen"]})
    merker = serverdatei()
    if merker.exists():
        try:
            info = json.loads(merker.read_text(encoding="utf-8"))
            info["laeuft"] = laeuft(int(info.get("port") or 0))
            daten["server"] = info
            daten["laeuft"] = bool(info["laeuft"])
        except (ValueError, OSError):
            pass
    return daten


def starten(modell: str = STANDARD_MODELL, geraet: str = "cpu", port: Optional[int] = None,
            fortschritt: Optional[Callable[[str, int, int], None]] = None) -> Dict[str, Any]:
    """Laden (falls nötig), starten (falls nicht schon), Status in server.json schreiben."""
    vorhanden = stand()
    if vorhanden.get("laeuft") and vorhanden.get("server"):
        alt = vorhanden["server"]
        # Modell UND Gerät müssen passen — sonst hätte "einbetten --gpu" den laufenden
        # CPU-Server weiterbenutzt und gemeldet, es liefe auf der GPU.
        if alt.get("modell_key") == _modell_key(modell) and alt.get("geraet") == geraet:
            return alt                                            # läuft schon, nichts tun
        stoppen()

    pfade_ = laden(modell, geraet, fortschritt)
    port = port or freier_port()
    befehl_ = befehl(pfade_["server"], pfade_["modell"], port, geraet)
    prozess = _spawnen(befehl_, str(Path(pfade_["server"]).parent))
    if not warten(port):
        try:
            prozess.terminate()
        except Exception:                                                 # noqa: BLE001
            pass
        raise EinbettFehler("der Embedding-Server wurde nicht fertig (Zeitüberschreitung)")
    info = {"pid": prozess.pid, "port": port, "geraet": geraet, "modell": pfade_["modell"],
            "modell_key": pfade_["modell_key"], "dim": pfade_["dim"],
            "url": f"http://127.0.0.1:{port}/v1", "start": time.strftime("%Y-%m-%d %H:%M:%S")}
    serverdatei().write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def stoppen() -> bool:
    merker = serverdatei()
    if not merker.exists():
        return False
    try:
        info = json.loads(merker.read_text(encoding="utf-8"))
        pid = int(info.get("pid") or 0)
    except (ValueError, OSError):
        pid = 0
    ende = False
    if pid:
        try:
            os.kill(pid, 15)
            ende = True
        except Exception:                                                 # noqa: BLE001
            pass
    merker.unlink(missing_ok=True)
    return ende


def lokaler_stand() -> Dict[str, str]:
    """Nur aus server.json: läuft der lokale Server, und wo? Kein Zugriff auf backends.json —
    sonst ruft registry.einbetten_block() hier hinein und wieder zurück (Endlosschleife)."""
    merk = serverdatei()
    if not merk.exists():
        return {}
    try:
        info = json.loads(merk.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}
    port = int(info.get("port") or 0)
    if not port or not laeuft(port):
        return {}
    return {"basis": f"http://127.0.0.1:{port}/v1",
            "modell": Path(str(info.get("modell") or "")).stem,
            "dim": str(info.get("dim") or ""),
            "geraet": str(info.get("geraet") or "")}


def einbetter() -> Dict[str, str]:
    """Was die Vektorsuche braucht: Basis-URL und Modellname — oder leer."""
    block = _block()
    if (block.get("art") or "").lower() == "lokal":
        return lokaler_stand()
    basis = str(block.get("basis") or block.get("base_url") or "").strip()
    if not basis:
        return {}
    return {"basis": basis, "modell": str(block.get("modell") or "").strip()}
