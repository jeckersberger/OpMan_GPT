"""KI-Geschichten gegen einen nachgebauten API-Server, ohne Kosten und ohne Internet."""
import json
import os
import random
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fallgenerator as fg  # noqa: E402
import ki  # noqa: E402

try:
    import anthropic  # noqa: F401
except ImportError:
    anthropic = None

GESCHICHTE = {
    "szenario": "S", "meldebild": "Frau, ca. 60 J., sackt an der Kasse zusammen.",
    "vitals": {k: "1" for k in ki._VITALS}, "befund": ["Blass"], "abcde": {k: "x" for k in "ABCDE"},
    "sampler": {k: "x" for k in "SAMPLER"}, "besonderheit": "Klar funken.",
    "verlauf": [{"minute": 0, "anweisung": "Sitzt am Boden"}],
}


class Server(BaseHTTPRequestHandler):
    status, grund, text, anfragen = 200, "end_turn", "", []

    def do_POST(self):
        Server.anfragen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        inhalt = {"id": "m", "type": "message", "role": "assistant", "model": ki.MODELL, "stop_reason": Server.grund,
                  "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
                  "content": [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": Server.text}]}
        if Server.status != 200:
            inhalt = {"type": "error", "error": {"type": "x", "message": "x"}}
        roh = json.dumps(inhalt).encode()
        self.send_response(Server.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)

    def log_message(self, *a):
        pass


@unittest.skipIf(anthropic is None, "Paket anthropic nicht installiert")
class KI(unittest.TestCase):
    def setUp(self):
        self.srv = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        p = mock.patch.dict(os.environ, {"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{self.srv.server_port}",
                                         "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})
        p.start()
        self.addCleanup(p.stop)
        Server.status, Server.grund, Server.text, Server.anfragen = 200, "end_turn", json.dumps(GESCHICHTE), []
        self.fall = fg.entwurf("brustschmerz", random.Random(1))

    def test_geschichte(self):
        self.fall["patient_alarm"] = "Falscher Name"
        self.fall["besonderheit"] = f"Namensfalle: {self.fall['patient']}"
        neu = ki.geschichte(self.fall, "k")
        self.assertEqual(neu["meldebild"], GESCHICHTE["meldebild"])
        self.assertEqual(neu["verlauf"][0]["instruction"], "Sitzt am Boden")
        self.assertIn("Falscher Name", neu["besonderheit"])
        self.assertFalse({"rmi_soll", "sk_soll", "pzc_soll", "alter"} & neu.keys())
        self.assertNotIn(self.fall["patient"], json.dumps(Server.anfragen, ensure_ascii=False))

    def test_fehler(self):
        for status, grund, text in ((401, "", ""), (400, "", ""), (200, "max_tokens", "{"), (200, "refusal", ""),
                                    (200, "end_turn", "kein json"), (200, "end_turn", "{}")):
            Server.status, Server.grund, Server.text = status, grund, text
            with self.assertRaises(ki.KIFehler):
                ki.geschichte(self.fall, "k")


if __name__ == "__main__":
    unittest.main()
