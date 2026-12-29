"""Updates für die Windows-Installation: neueste Version aus den GitHub-Releases.

Andere Installationen (git, Docker) aktualisieren sich über git, siehe /api/update in app.py.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

ORDNER = os.path.dirname(os.path.abspath(__file__))
QUELLE = "https://api.github.com/repos/jeckersberger/OpMan_GPT/releases/latest"
DOWNLOADS = "https://github.com/jeckersberger/OpMan_GPT/releases/download/"


class UpdateFehler(Exception):
    pass


def version() -> str:
    try:
        with open(os.path.join(ORDNER, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0"


def ist_windows_installation() -> bool:
    return sys.platform == "win32" and not os.path.exists(os.path.join(ORDNER, ".git"))


def _zahl(v: str) -> tuple:
    return tuple(int(t) for t in re.findall(r"\d+", v)[:3])


def suche() -> dict | None:
    """{"version", "url", "sha256"} der neueren Version, sonst None. UpdateFehler ohne Internet."""
    try:
        anfrage = urllib.request.Request(QUELLE, headers={"User-Agent": "OpMan", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(anfrage, timeout=8) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:       # noch keine Version veröffentlicht
            return None
        raise UpdateFehler(f"GitHub antwortet mit Fehler {e.code}.") from None
    except (OSError, ValueError):
        raise UpdateFehler("Keine Verbindung zu GitHub.") from None
    neu = str(d.get("tag_name", "")).lstrip("v")
    if _zahl(neu) <= _zahl(version()):
        return None
    for a in d.get("assets", []):
        if re.fullmatch(r"OpMan-Setup.*\.exe", a.get("name", "")) and a.get("browser_download_url", "").startswith(DOWNLOADS):
            return {"version": neu, "url": a["browser_download_url"],
                    "sha256": str(a.get("digest") or "").removeprefix("sha256:")}
    return None


def lade_und_starte(neu: dict) -> None:
    """Lädt das Setup, prüft die Prüfsumme und startet den Assistenten. Danach muss OpMan sich beenden."""
    if not neu["sha256"]:
        raise UpdateFehler("Zu dieser Version fehlt die Prüfsumme. Bitte das Setup von Hand herunterladen.")
    ziel = os.path.join(tempfile.mkdtemp(prefix="opman-"), "OpMan-Setup.exe")
    summe = hashlib.sha256()
    try:
        with urllib.request.urlopen(neu["url"], timeout=30) as r, open(ziel, "wb") as f:
            while block := r.read(1 << 18):
                summe.update(block)
                f.write(block)
    except OSError:
        raise UpdateFehler("Der Download ist abgebrochen. Bitte noch einmal versuchen.") from None
    if summe.hexdigest() != neu["sha256"]:
        os.remove(ziel)
        raise UpdateFehler("Die heruntergeladene Datei ist beschädigt und wurde gelöscht.")
    subprocess.Popen([ziel], close_fds=True)
