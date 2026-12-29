"""Ablauf des Internetzugangs mit einem nachgebauten cloudflared, ohne Netz."""
import os
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tunnel  # noqa: E402

GUT = '''import sys, time
print("INF Requesting new quick Tunnel on trycloudflare.com...", file=sys.stderr, flush=True)
print("INF |  https://blauer-hund-lauf-weit.trycloudflare.com  |", file=sys.stderr, flush=True)
print("INF Registered tunnel connection connIndex=0", file=sys.stderr, flush=True)
time.sleep(60)
'''
KAPUTT = '''import sys
print('ERR failed to request quick Tunnel: Post "https://api.trycloudflare.com/tunnel": no route', file=sys.stderr)
sys.exit(1)
'''


@unittest.skipIf(os.name == "nt", "nachgebautes Programm ist ein Unix-Skript")
class Tunnel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (mock.patch.object(tunnel, "ORDNER", tmp.name), mock.patch.object(tunnel, "TAKT", 0.1),
                  mock.patch.object(tunnel, "programm", lambda: self.prog)):
            p.start()
            self.addCleanup(p.stop)
        self.prog = os.path.join(tmp.name, "cloudflared")

    def lege_an(self, code):
        with open(self.prog, "w") as f:
            f.write(f"#!{sys.executable}\n{code}")
        os.chmod(self.prog, stat.S_IRWXU)

    def warte(self, soll):
        for _ in range(100):
            if tunnel.status()["status"] == soll:
                return tunnel.status()
            time.sleep(0.05)
        self.fail(f"{soll} nicht erreicht: {tunnel.status()}")

    def test_start_und_stop(self):
        self.lege_an(GUT)
        self.assertEqual(tunnel.start(9)["status"], "startet")
        self.warte("bereit")
        self.assertEqual(tunnel.url(), "https://blauer-hund-lauf-weit.trycloudflare.com")
        tunnel.stop()
        self.assertEqual((tunnel.status()["status"], tunnel.url()), ("aus", ""))

    def test_fehler_wird_gemeldet(self):
        self.lege_an(KAPUTT)
        tunnel.start(9)
        self.assertIn("no route", self.warte("fehler")["text"])
        self.assertEqual(tunnel.url(), "")

    def test_ohne_programm(self):
        self.prog = None
        self.assertEqual(tunnel.start(9)["status"], "fehlt")


if __name__ == "__main__":
    unittest.main()
