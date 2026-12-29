"""Internetzugang ohne Mietserver: startet cloudflared als „Quick Tunnel“.

Der Laptop baut die Verbindung nach außen selbst auf, ein Konto oder eine Domain ist nicht nötig.
Die Adresse (https://….trycloudflare.com) wird bei jedem Start neu vergeben.

Unter gunicorn laufen mehrere Prozesse. Der Prozess, der den Tunnel gestartet hat, schreibt den Zustand
alle paar Sekunden in instance/tunnel.json; die anderen lesen ihn dort.
"""
import atexit
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import threading
import time

ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instance")
TAKT = 2.0          # Sekunden zwischen zwei Lebenszeichen
VERALTET = 20.0     # ohne Lebenszeichen gilt der Tunnel als beendet
_URL = re.compile(r"https://[a-z0-9]+(?:-[a-z0-9]+)+\.trycloudflare\.com")
_lock = threading.Lock()


def _pfad(name: str) -> str:
    return os.path.join(ORDNER, name)


def programm() -> str | None:
    """Pfad zu cloudflared: Suchpfad, instance/ oder Standardordner des Windows-Installers."""
    kandidaten = [shutil.which("cloudflared"), _pfad("cloudflared"), _pfad("cloudflared.exe")]
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(var):
            kandidaten.append(os.path.join(os.environ[var], "cloudflared", "cloudflared.exe"))
    return next((k for k in kandidaten if k and os.path.isfile(k)), None)


def _schreibe(**zustand) -> None:
    os.makedirs(ORDNER, exist_ok=True)
    tmp = _pfad(f"tunnel.json.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({**zustand, "zeit": time.time()}, f)
    os.replace(tmp, _pfad("tunnel.json"))


def _entferne(name: str) -> None:
    try:
        os.remove(_pfad(name))
    except FileNotFoundError:
        pass


def status() -> dict:
    """{"status": "aus" | "startet" | "bereit" | "fehler", "url": str, "text": str}"""
    aus = {"status": "aus", "url": "", "text": ""}
    try:
        with open(_pfad("tunnel.json"), encoding="utf-8") as f:
            z = json.load(f)
    except (OSError, ValueError):
        return aus
    if z["status"] != "fehler" and time.time() - z["zeit"] > VERALTET:
        return aus
    return {k: z.get(k, "") for k in aus}


def url() -> str:
    z = status()
    return z["url"] if z["status"] == "bereit" else ""


def _lokale_adresse(port: int) -> str:
    """OpMan läuft je nach Start mit oder ohne HTTPS; ausprobieren ist verlässlicher als Header."""
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE   # eigenes, selbstsigniertes Zertifikat
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as s, ctx.wrap_socket(s):
            return f"https://127.0.0.1:{port}"
    except OSError:
        return f"http://127.0.0.1:{port}"


def start(port: int) -> dict:
    with _lock:
        if status()["status"] in ("startet", "bereit"):
            return status()
        prog = programm()
        if not prog:
            return {"status": "fehlt", "url": "", "text": "cloudflared ist auf diesem Rechner nicht installiert."}
        ziel = _lokale_adresse(port)
        cmd = [prog, "tunnel", "--no-autoupdate", "--url", ziel]
        if ziel.startswith("https"):
            cmd.append("--no-tls-verify")        # betrifft nur die Strecke innerhalb des Laptops
        _entferne("tunnel.stop")
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace",
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            return {"status": "fehler", "url": "", "text": f"cloudflared startet nicht: {e}"}
        atexit.register(proc.terminate)
        _schreibe(status="startet", url="", text="")
        threading.Thread(target=_ueberwache, args=(proc,), daemon=True).start()
        return status()


def _ueberwache(proc: subprocess.Popen) -> None:
    gefunden = {"url": "", "verbunden": False, "letzte": ""}

    def lese():
        for zeile in proc.stdout:
            treffer = _URL.search(zeile)
            if treffer and not gefunden["url"]:
                gefunden["url"] = treffer[0]
            if "Registered tunnel connection" in zeile:
                gefunden["verbunden"] = True
            if re.search(r"\berr|fail", zeile, re.I):
                gefunden["letzte"] = zeile.strip()[-200:]

    leser = threading.Thread(target=lese, daemon=True)
    leser.start()
    while proc.poll() is None:
        if os.path.exists(_pfad("tunnel.stop")):
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
            _entferne("tunnel.json")
            _entferne("tunnel.stop")
            atexit.unregister(proc.terminate)
            return
        bereit = bool(gefunden["url"] and gefunden["verbunden"])
        _schreibe(status="bereit" if bereit else "startet", url=gefunden["url"], text=gefunden["letzte"] if not bereit else "")
        time.sleep(TAKT)
    leser.join(2)
    atexit.unregister(proc.terminate)
    _schreibe(status="fehler", url="", text=gefunden["letzte"] or "cloudflared hat sich beendet.")


def stop() -> None:
    if status()["status"] in ("startet", "bereit"):
        with open(_pfad("tunnel.stop"), "w"):
            pass
        ende = time.time() + 10
        while os.path.exists(_pfad("tunnel.json")) and time.time() < ende:
            time.sleep(0.2)
    _entferne("tunnel.json")
