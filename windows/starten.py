"""Start der Windows-Installation: Server starten, Browser öffnen, Zugangsdaten beim ersten Mal zeigen."""
import ctypes
import json
import logging
import os
import runpy
import socket
import sys
import threading
import time
import webbrowser

HIER = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HIER, "app")
ZUGANG = os.path.join(APP, "instance", "zugangsdaten.json")


def laeuft() -> bool:
    try:
        socket.create_connection(("127.0.0.1", 5000), timeout=0.5).close()
        return True
    except OSError:
        return False


def oeffne() -> None:
    cert = os.path.exists(os.path.join(APP, "instance", "cert.pem"))
    webbrowser.open(("https" if cert else "http") + "://localhost:5000")


def warte_und_oeffne(erster_start: bool) -> None:
    ende = time.time() + 90
    while not laeuft():
        if time.time() > ende:
            return
        time.sleep(0.5)
    print("\n  OpMan läuft. Dieses Fenster offen lassen, Schließen beendet OpMan.")
    if erster_start:
        with open(ZUGANG, encoding="utf-8") as f:
            z = json.load(f)
        print("\n  Eure Zugangsdaten, bitte notieren:")
        print(f"    Benutzer:        {z['site_user']}\n    Passwort:        {z['site_pass']}\n    PIN Leitstelle:  {z['admin_pin']}")
        print("  Später im Startmenü unter „OpMan“ → „Zugangsdaten“.\n", flush=True)
    oeffne()


def main() -> None:
    for strom in (sys.stdout, sys.stderr):
        strom.reconfigure(encoding="utf-8", errors="replace")
    if laeuft():
        print("OpMan läuft schon, der Browser wird geöffnet.")
        oeffne()
        return
    ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    ctypes.windll.kernel32.SetConsoleTitleW("OpMan – Fenster offen lassen")
    sys.path.insert(0, APP)
    os.chdir(APP)

    import tunnel
    logging.getLogger("werkzeug").setLevel(logging.ERROR)   # sonst scrollen die Zugangsdaten sofort weg

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def beim_schliessen(_art):
        tunnel.stop()       # sonst bliebe der Internetzugang nach dem Schließen offen
        os._exit(0)

    ctypes.windll.kernel32.SetConsoleCtrlHandler(beim_schliessen, True)
    threading.Thread(target=warte_und_oeffne, args=(not os.path.exists(ZUGANG),), daemon=True).start()
    runpy.run_path(os.path.join(APP, "app.py"), run_name="__main__")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        input("\nOpMan konnte nicht starten. Eingabetaste schließt das Fenster.")
