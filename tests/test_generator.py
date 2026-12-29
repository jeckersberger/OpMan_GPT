"""Start: python -m unittest discover tests  (kein Internet nötig, eigene Datenbank)"""
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.update(SITE_USER="test", SITE_PASS="test", ADMIN_PIN="4711", SECRET_KEY="test")

import app as app_modul  # noqa: E402
import fallgenerator as fg  # noqa: E402

START = (49.3783, 11.2043)


def osm(*punkte):
    return {"elements": [{"type": "node", "lat": la, "lon": ln, "tags": tags} for la, ln, tags in punkte]}


class Logik(unittest.TestCase):
    def test_pzc_mit_alter(self):
        # Die Sollwerte stammen aus den ursprünglichen Übungsunterlagen (P1, P3, P6)
        self.assertEqual(fg.pzc_soll("211", 27, "1"), "211271")
        self.assertEqual(fg.pzc_soll("312", 62, "1-3"), "312621,312622,312623")
        self.assertEqual(fg.pzc_soll("331", 56, "2/3"), "331562,331563")
        self.assertIsNone(fg.pzc_soll(None, 40, "2"))
        self.assertIsNone(fg.pzc_soll("331", 40, None))

    def test_alle_vorlagen_sind_vollstaendig(self):
        arten = {a for a, _ in fg._ORTSARTEN.values()}
        for key, v in fg.VORLAGEN.items():
            for seed in range(20):
                e = fg.entwurf(key, random.Random(seed))
                texte = " ".join(e["meldebilder"] + [s["instruction"] for s in e["verlauf"]])
                self.assertNotIn("{", texte, key)
                self.assertGreaterEqual(len(set(e["meldebilder"])), 3, key)
                self.assertTrue(v["alter"][0] <= e["alter"] <= v["alter"][1], key)
                self.assertIn("Mann" if e["geschlecht"] == "m" else "Frau", texte, key)
            self.assertEqual(set(v["abcde"]), set("ABCDE"), key)
            self.assertEqual(set(v["sampler"]), set("SAMPLER"), key)
            self.assertLessEqual(set(v["orte"]), arten, key)
            if v.get("sk") == "1":
                self.assertEqual(set(v["abcd_soll"]), set("ABCD"), key)

    def test_pzc_aus_geschichte(self):
        for text, rmi, sk in (
            ("Mann, 62 Jahre, Druck auf der Brust, blass, ansprechbar", "331", "2"),
            ("Mann, spricht plötzlich verwaschen, Gesicht hängt einseitig", "421", "1"),
            ("Vom Fahrrad gestürzt, Unterarm geschwollen, keine Atemnot", "272", "3"),
            ("Radfahrer von PKW erfasst, schwer verletzt, Kopf blutet", "211", "1"),
            ("Fußgänger angefahren, schwer verletzt, starke Schmerzen im Bauch", "212", "1"),
            ("Frau nach Wespenstich, Atemnot und Quaddeln", "321", "1"),
            ("COPD bekannt, starke Atemnot, SpO2 84%", "312", "1"),
            ("Kein Brustschmerz, keine Atemnot, kurz bewusstlos, jetzt wieder wach", "322", "3"),
            ("Verwirrt und zittrig, schwitzt stark. Diabetes bekannt.", "393", "2"),
            ("Panikattacke, atmet hektisch, Hände verkrampft", "", "3"),
        ):
            v = fg.diagnose_vorschlag(text, 40)
            self.assertEqual((v["rmi"], v["sk"]), (rmi, sk), (text, v))
        self.assertIsNone(fg.diagnose_vorschlag("Katze auf dem Baum"))
        self.assertEqual(fg.diagnose_vorschlag("Frau, ca. 55 J., Brustschmerz")["pzc"], "331552")

    def test_vorlagen_werden_erkannt(self):
        """Schlagwort, Szenario und Befund jeder Vorlage führen zum RMI der Vorlage."""
        for key, v in fg.VORLAGEN.items():
            if v.get("kein_transport"):
                continue
            text = ". ".join([v["schlagwort"], v["szenario"], *v["befund"]])
            self.assertEqual((fg.diagnose_vorschlag(text) or {}).get("rmi"), fg._rmi(key), key)

    def test_pois_filtern(self):
        la, ln = START
        pois = fg.pois_aus_overpass(osm(
            (la + .001, ln, {"leisure": "playground", "name": "Spielplatz Mitte"}),
            (la + .001, ln, {"leisure": "playground", "access": "private"}),
            (la + .05, ln, {"amenity": "bench"}),
            (la, ln + .001, {"highway": "bus_stop", "name": "Bahnhof"}),
        ), la, ln, 500)
        self.assertEqual([p["name"] for p in pois], ["Spielplatz Mitte", "Bushaltestelle Bahnhof"])

    def test_verteilung_ohne_und_mit_pois(self):
        la, ln = START
        ohne = fg.erzeuge_entwuerfe(8, [], [], la, ln, 800, rng=random.Random(1))
        self.assertEqual(len({f["vorlage"] for f in ohne}), 8)
        for f in ohne:
            self.assertEqual(f["ort_quelle"], "zufall")
            self.assertLessEqual(fg.distanz_m(START, (f["lat"], f["lng"])), 805)
        pois = [{"lat": la + .002, "lng": ln, "art": "sport", "name": "Sportplatz"},
                {"lat": la - .002, "lng": ln, "art": "laden", "name": "Supermarkt"}]
        f = fg.erzeuge_entwuerfe(1, ["hitze"], pois, la, ln, 800, rng=random.Random(1))[0]
        self.assertEqual(f["ort_name"], "Sportplatz")


class Routen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Eigener App-Ordner, damit die echte Datenbank unberührt bleibt
        cls.tmp = tempfile.mkdtemp()
        for name in ("templates", "static"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(cls.tmp, name))
        cls.patches = [mock.patch.object(app_modul, "__file__", os.path.join(cls.tmp, "app.py")),
                       mock.patch.object(app_modul, "W3W_CACHE_FILE", os.path.join(cls.tmp, "instance", "w3w.json")),
                       mock.patch.object(app_modul, "Flask", lambda *a, **k: _flask(cls.tmp, *a, **k)),
                       mock.patch.object(app_modul, "reverse_w3w", lambda la, ln: None),
                       mock.patch.object(app_modul, "resolve_w3w", lambda w: (None, None)),
                       mock.patch.object(fg, "lade_pois", side_effect=RuntimeError("offline"))]
        for p in cls.patches:
            p.start()
        cls.app = app_modul.create_app()
        cls.c = cls.app.test_client()
        cls.c.post("/api/site-login", json={"user": "test", "pass": "test"})
        cls.c.post("/api/auth/verify-pin", json={"pin": "4711"})

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def gebiet(self, **k):
        return {"lat": 48.1, "lng": 11.5, "radius": 600, **k}

    def test_rmi_bleibt_ungeprueft_bis_abgehakt(self):
        form = {"org_name": "Test", "leitstelle": "Test", "rmi_synkope": "322", "rmi_hitze": "327"}
        offen = lambda: {v["key"] for v in self.c.get("/api/generator/vorlagen").json if v["ungeprueft"]}  # noqa: E731
        self.c.post("/einstellungen", data=form)
        self.assertTrue({"synkope", "hitze"} <= offen())
        self.c.post("/einstellungen", data={**form, "geprueft_synkope": "on"})
        self.assertNotIn("synkope", offen())
        self.c.post("/einstellungen", data=form)      # bleibt geprüft
        self.assertNotIn("synkope", offen())
        self.assertIn("hitze", offen())
        self.c.post("/einstellungen", data={"org_name": "BRK Bereitschaft Feucht", "leitstelle": "Test"})

    def test_transportverweigerung_steht_nicht_offen_auf_der_karte(self):
        f = fg.entwurf("transportverweigerung", random.Random(3))
        r = self.c.post("/api/generator/uebernehmen", json=self.gebiet(faelle=[{**f, "lat": 48.1, "lng": 11.5}]))
        html = self.c.get(f"/patientenkarten/{r.json['ids'][0]}").text
        karte, loesung = html.split('class="page el-page"')
        for wort in ("Transport:", "Kein Transport", "lehnt", "erweiger", "mitfahren"):
            self.assertNotIn(wort, karte.split("<body>")[1])
        self.assertIn("Krankenhaus?", karte)
        self.assertIn("Kein Transport", loesung)

    def test_ki_schluessel(self):
        import ki
        datei = os.path.join(self.tmp, "instance", "zugangsdaten.json")
        key = "AQ.test-schluessel-1234567890"
        ohne = {k: "" for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY")}
        with mock.patch.dict(os.environ, ohne), mock.patch.object(ki, "pruefe") as pruefe:
            vorher = json.load(open(datei))
            self.assertIn("zeigeKiDialog();\n})", self.c.get("/").text.replace("  ", ""))
            fremd = self.app.test_client()
            fremd.post("/api/site-login", json={"user": "test", "pass": "test"})
            self.assertIn(fremd.post("/api/ki-schluessel", json={"schluessel": key}).status_code, (401, 403))
            self.assertIn(fremd.delete("/api/ki-schluessel").status_code, (401, 403))
            self.assertEqual(self.c.post("/api/ki-schluessel", json={"schluessel": "kurz"}).status_code, 400)
            pruefe.side_effect = ki.KIFehler("nein")
            self.assertEqual(self.c.post("/api/ki-schluessel", json={"schluessel": key}).status_code, 400)
            self.assertEqual(json.load(open(datei)), vorher)
            self.c.post("/api/ki-schluessel", json={"spaeter": True})
            self.assertNotIn("zeigeKiDialog();\n})", self.c.get("/").text.replace("  ", ""))
            pruefe.side_effect = None
            self.assertEqual(self.c.post("/api/ki-schluessel", json={"schluessel": key}).status_code, 200)
            self.assertEqual(json.load(open(datei)), {**vorher, "ki_abfrage": "aus", "ki_api_key": key})
            for seite in ("/", "/generator", "/einstellungen"):
                self.assertNotIn(key, self.c.get(seite).text)
            self.assertNotIn("disabled/>Geschichten", self.c.get("/generator").text)
            self.c.delete("/api/ki-schluessel")
            self.assertEqual(json.load(open(datei))["ki_api_key"], "")

    def test_trupps_sehen_keine_positionen_und_loesungen(self):
        t = self.c.post("/api/teams", json={"name": "EVT 9", "lat": 48.1, "lng": 11.5}).json
        fremd = self.app.test_client()
        for url in ("/api/teams", f"/api/evt-status/{t['name']}", "/api/beobachter"):
            self.assertEqual(fremd.get(url).status_code, 401, url)
        fremd.post("/api/site-login", json={"user": "test", "pass": "test"})          # Teilnehmer, ohne PIN
        for url in ("/api/teams", "/api/teams/available", "/api/beobachter", "/api/exercise/geodata", "/api/cases/all",
                    "/api/missions", "/api/assignments", "/api/cases/export", "/api/tunnel"):
            self.assertEqual(fremd.get(url).status_code, 401, url)
        self.assertEqual(fremd.post("/api/tunnel/start").status_code, 401)
        team = fremd.get(f"/api/evt-status/{t['name']}").json["team"]
        self.assertNotIn("lat", team)
        self.assertEqual(fremd.patch(f"/api/teams/{t['id']}", json={"lat": 48.2, "lng": 11.6, "gps": True}).status_code, 200)
        self.assertNotIn("lng", fremd.patch(f"/api/teams/{t['id']}", json={"radio_status": 5}).json)
        self.assertEqual([x["lat"] for x in self.c.get("/api/teams").json if x["id"] == t["id"]], [48.2])
        self.assertNotIn("pzc_soll", fremd.get("/evt").get_data(as_text=True))

    def test_sperre_nach_fehlversuchen(self):
        c = self.app.test_client()
        von = {"headers": {"Cf-Connecting-Ip": "203.0.113.7"}}
        codes = [c.post("/api/site-login", json={"user": "test", "pass": "x"}, **von).status_code for _ in range(11)]
        self.assertEqual(codes, [403] * 10 + [429])
        self.assertEqual(c.post("/api/site-login", json={"user": "test", "pass": "test"}, **von).status_code, 429)
        self.assertEqual(c.post("/api/site-login", json={"user": "test", "pass": "test"}).status_code, 200)   # andere Adresse

    def test_unsicheres_passwort_kommt_nicht_ins_internet(self):
        with mock.patch.object(app_modul.tunnel, "start") as start:
            self.assertEqual(self.c.post("/api/tunnel/start").status_code, 400)       # Passwort „test“
            start.assert_not_called()

    def test_keine_festen_zugangsdaten(self):
        with mock.patch.dict(os.environ, {"SITE_USER": "", "SITE_PASS": "", "ADMIN_PIN": ""}):
            with self.app.app_context():       # Bestand mit der alten, öffentlich bekannten PIN
                cfg = app_modul.db.session.get(app_modul.ExerciseConfig, 1)
                cfg.admin_pin = "1234"
                app_modul.db.session.commit()
            try:
                c = app_modul.create_app().test_client()
                z = app_modul._zugangsdaten()
                self.assertEqual(c.post("/api/site-login", json={"user": "brk", "pass": "falsch"}).status_code, 403)
                self.assertEqual(c.post("/api/site-login", json={"user": z["site_user"], "pass": z["site_pass"]}).status_code, 200)
                for pin, code in (("1234", 403), ("", 403), (z["admin_pin"], 200)):
                    self.assertEqual(c.post("/api/auth/verify-pin", json={"pin": pin}).status_code, code, pin)
                self.assertEqual(app_modul._w3w_key(), "")
                key = c.get("/api/push/vapid-key").json["publicKey"]
                self.assertEqual(len(key), 87)
            finally:
                with self.app.app_context():
                    app_modul.db.session.get(app_modul.ExerciseConfig, 1).admin_pin = "4711"
                    app_modul.db.session.commit()

    def test_push_schluessel_ist_fuer_pywebpush_lesbar(self):
        from py_vapid import Vapid
        v = Vapid.from_string(app_modul._vapid()["private_key"])
        self.assertIn("Authorization", v.sign({"sub": "mailto:a@b.de", "aud": "https://push.example"}))

    def test_datenbank_ist_isoliert(self):
        with self.app.app_context():
            self.assertIn(self.cls_tmp(), str(app_modul.db.engine.url))

    def cls_tmp(self):
        return type(self).tmp

    def test_ablauf_vorschlag_bis_alarm(self):
        r = self.c.post("/api/generator/vorschlag", json=self.gebiet(anzahl=3, namensfalle=True))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["hinweis"], "offline")
        faelle = r.json["faelle"]
        self.assertEqual(sum(bool(f["patient_alarm"]) for f in faelle), 1)
        faelle[0]["meldebild"] = "Eigenes Meldebild"
        r = self.c.post("/api/generator/uebernehmen", json=self.gebiet(faelle=faelle))
        self.assertEqual(r.status_code, 201)
        ids = r.json["ids"]

        geo = self.c.get("/api/exercise/geodata").json
        self.assertEqual(set(geo["cases"]), set(ids))       # alte Fälle sind ausgeblendet
        self.assertEqual(geo["startpunkt"]["lat"], 48.1)
        self.assertEqual(geo["cases"][ids[0]]["meldebild"], "Eigenes Meldebild")
        self.assertIn(ids[0], self.c.get("/api/simulation/status").json)
        self.assertTrue(self.c.get(f"/api/cases/{ids[0]}/progress").json)

        # Position verschieben, danach im Formular speichern: Position bleibt
        r = self.c.patch(f"/api/cases/{ids[0]}/position", json={"lat": 48.105, "lng": 11.51})
        self.assertEqual(r.status_code, 200)
        self.assertIn(b'name="lat" value="48.105"', self.c.get(f"/cases/{ids[0]}/edit").data)
        self.assertEqual(self.c.patch(f"/api/cases/{ids[0]}/position", json={"lat": "nan", "lng": 1}).status_code, 400)

        # Alarmieren: Meldebild kommt beim Trupp an
        t = self.c.post("/api/teams", json={"name": "EVT 1"}).json
        m = self.c.post("/api/missions", json={"title": f"{ids[0]}: {faelle[0]['schlagwort']}"}).json
        self.assertIn(self.c.post("/api/assignments", json={"team_id": t["id"], "mission_id": m["id"]}).status_code, (200, 201))
        self.assertEqual(self.c.get(f"/api/evt-status/{t['name']}").json["case_meta"]["meldebild"], "Eigenes Meldebild")

    def test_unterlagen_passen_zur_uebung(self):
        r = self.c.post("/api/generator/vorschlag", json=self.gebiet(anzahl=2, namensfalle=True))
        faelle = r.json["faelle"]
        ids = self.c.post("/api/generator/uebernehmen", json=self.gebiet(faelle=faelle)).json["ids"]
        leitung = self.c.get("/unterlagen/leitung").get_data(as_text=True)
        teilnehmer = self.c.get("/unterlagen/teilnehmer").get_data(as_text=True)
        karten = self.c.get("/patientenkarten").get_data(as_text=True)
        for cid in ids:
            for seite in (leitung, teilnehmer, karten):
                self.assertIn(cid, seite)
        self.assertIn(faelle[0]["verlauf"][0]["instruction"], karten)
        self.assertNotIn("Lennart Voigt", leitung + karten)       # ausgeblendeter Fall
        falle = next(f for f in faelle if f["patient_alarm"])
        self.assertIn(f"Patient: {falle['patient_alarm']}", leitung)
        self.assertNotIn(falle["patient"], teilnehmer)            # keine Lösungen für Teilnehmer
        self.assertNotIn(falle["patient_alarm"], teilnehmer)

    def test_spontanfall_aus_vorlage(self):
        r = self.c.post("/api/cases/spontan", json={"vorlage": "brustschmerz", "alter": 60, "geschlecht": "w",
                                                    "meldebild": "Frau, ca. 60 J.", "lat": 48.1, "lng": 11.5})
        self.assertEqual(r.status_code, 201)
        meta = self.c.get("/api/cases/all").json[r.json["id"]]
        self.assertEqual((meta["pzc_soll"], meta["geschlecht"], meta["meldebild"]), ("331602", "w", "Frau, ca. 60 J."))

    def test_freier_einsatz_bekommt_pzc(self):
        r = self.c.post("/api/cases/spontan", json={"schlagwort": "Brustschmerz", "meldebild": "Mann, ca. 55 J., blass", "lat": 48.1, "lng": 11.5})
        self.assertEqual(r.json["pzc_vorschlag"]["pzc"], "331552")
        self.assertEqual(self.c.get("/api/cases/all").json[r.json["id"]]["pzc_soll"], "331552")

    def test_ungueltige_eingaben(self):
        for body in (self.gebiet(anzahl=0), self.gebiet(radius=99999), {"lat": "x", "lng": 1}, self.gebiet(anzahl="abc")):
            self.assertEqual(self.c.post("/api/generator/vorschlag", json=body).status_code, 400, body)
        self.assertEqual(self.c.post("/api/generator/uebernehmen", json=self.gebiet(faelle=[])).status_code, 400)

    def test_einstellungen_und_seiten(self):
        form = {"org_name": "Bereitschaft <Test>", "leitstelle": "Florian Test", "verantwortlich": "KV Test", "rmi_krampfanfall": "999"}
        self.assertEqual(self.c.post("/einstellungen", data=form).status_code, 302)
        v = {x["key"]: x for x in self.c.get("/api/generator/vorlagen").json}
        self.assertEqual((v["krampfanfall"]["rmi"], v["brustschmerz"]["rmi"]), ("999", "331"))
        for url in ("/", "/generator", "/cases", "/cases/new", "/einstellungen", "/protokoll", "/auswertung", "/evt",
                    "/beobachter", "/patientenkarten", "/datenschutz", "/api/meldezettel", "/api/meldezettel/P1",
                    "/api/radiolog/export/pdf", "/api/cases/export", "/api/exercise/template/export"):
            r = self.c.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertNotIn(b"Bereitschaft Feucht", r.data, url)


def _flask(tmp, *a, **k):
    from flask import Flask
    k.update(root_path=tmp, instance_path=os.path.join(tmp, "instance"))
    return Flask(*a, **k)


if __name__ == "__main__":
    unittest.main()
