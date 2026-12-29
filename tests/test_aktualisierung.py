import hashlib
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import aktualisierung as ak  # noqa: E402


def release(tag, name="OpMan-Setup-9.0.0.exe", url=ak.DOWNLOADS + "v9/OpMan-Setup-9.0.0.exe", inhalt=b"setup"):
    return io.BytesIO(json.dumps({"tag_name": tag, "assets": [
        {"name": name, "browser_download_url": url, "digest": "sha256:" + hashlib.sha256(inhalt).hexdigest()}]}).encode())


class Aktualisierung(unittest.TestCase):
    def suche(self, antwort):
        with mock.patch.object(ak, "version", lambda: "1.9.0"), \
                mock.patch("urllib.request.urlopen", **({"side_effect": antwort} if isinstance(antwort, Exception) else {"return_value": antwort})):
            return ak.suche()

    def test_nur_neuere_versionen(self):
        self.assertEqual(self.suche(release("v1.10.0"))["version"], "1.10.0")
        for alt in ("v1.9.0", "v1.8.9", "unsinn"):
            self.assertIsNone(self.suche(release(alt)))

    def test_fremde_adresse_und_fehler(self):
        self.assertIsNone(self.suche(release("v2.0.0", url="https://example.com/OpMan-Setup.exe")))
        self.assertIsNone(self.suche(urllib.error.HTTPError("", 404, "", {}, None)))
        with self.assertRaises(ak.UpdateFehler):
            self.suche(OSError())

    def test_startet_nur_mit_richtiger_pruefsumme(self):
        neu = self.suche(release("v2.0.0"))
        for inhalt, ok in ((b"setup", True), (b"kaputt", False)):
            with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(inhalt)), mock.patch("subprocess.Popen") as start:
                if ok:
                    ak.lade_und_starte(neu)
                else:
                    self.assertRaises(ak.UpdateFehler, ak.lade_und_starte, neu)
                self.assertEqual(start.called, ok)
        with self.assertRaises(ak.UpdateFehler):
            ak.lade_und_starte({**neu, "sha256": ""})


if __name__ == "__main__":
    unittest.main()
