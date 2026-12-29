"""Fallgenerator: erzeugt Übungseinsätze aus Vorlagen und verteilt sie auf POIs.

Bewusst ohne Flask/DB – die Routen in app.py rufen nur `erzeuge_entwuerfe()` und
`lade_pois()` auf. Die Entwürfe werden erst gespeichert, wenn die Übungsleitung
sie bestätigt.

Die medizinischen Inhalte sind Übungsmaterial und vor dem Einsatz fachlich
gegenzulesen.

PZC = RMI (3 Stellen) + Alter (2 Stellen) + Dringlichkeit/SK (1 Stelle).
Bei Vorlagen ohne `rmi` ist der Code nicht belegt; er lässt sich unter
/einstellungen für die eigene Region nachtragen.
"""
from __future__ import annotations

import json
import math
import random
import re
import time
import urllib.parse
import urllib.request

# ---------------------------------------------------------------- Patienten
VORNAMEN = {
    "m": ["Thomas", "Michael", "Stefan", "Emre", "Lukas", "Peter", "Andreas", "Milan", "Jonas",
          "Karim", "Werner", "Florian", "Dimitri", "Matthias", "Paul", "Tobias", "Ali", "Georg"],
    "w": ["Sabine", "Anna", "Claudia", "Aylin", "Lena", "Petra", "Monika", "Ivana", "Julia",
          "Samira", "Renate", "Katharina", "Olga", "Martina", "Laura", "Birgit", "Nadine", "Helga"],
}
NACHNAMEN = ["Wagner", "Hofmann", "Schuster", "Demir", "Bauer", "Lindner", "Kowalczyk", "Vogel",
             "Brandl", "Petrovic", "Zimmermann", "Nguyen", "Seitz", "Rösch", "Albrecht", "Kaya",
             "Pfeiffer", "Maier", "Meyer", "Szymanski", "Haas", "Winkler", "Engelhardt", "Yildiz"]

# ---------------------------------------------------------------- Vorlagen
# Platzhalter in Texten: {person} Mann/Frau · {pat} Patient/Patientin
#                        {er} er/sie · {ca} "ca. 60 J."
# vitals: (min, max) wird gewürfelt, Text wird übernommen; RR = ((sys), (dia))
VORLAGEN: dict[str, dict] = {
    "brustschmerz": {
        "titel": "Brustschmerz (V.a. ACS)", "kategorie": "Internistisch",
        "schlagwort": "Herz/Kreislauf – akuter Brustschmerz", "stichwort": "RD 2",
        "szenario": "V.a. akutes Koronarsyndrom", "alter": (48, 78), "rmi": "331", "sk": "2",
        "orte": ["parkplatz", "sport", "bank", "gastro"],
        "meldebilder": [
            "{person}, {ca}, starke Schmerzen in der Brust, strahlen in den linken Arm aus. Ansprechbar, blass und kaltschweißig.",
            "{person}, {ca}, seit etwa 20 Minuten Druck auf der Brust und Übelkeit. Sitzt, ist ansprechbar.",
            "Anrufer meldet {person}, {ca}, fasst sich an die Brust und bekommt schlecht Luft. Wach.",
        ],
        "vitals": {"RR": ((145, 170), (85, 100)), "HF": (92, 112), "AF": (18, 22), "SpO2": (93, 96), "Temp": "36,6", "GCS": "15", "BZ": (105, 140)},
        "befund": ["Retrosternaler Druckschmerz, NRS 8/10", "Ausstrahlung in den linken Arm", "Blass, kaltschweißig, ängstlich", "Übelkeit, kein Erbrechen"],
        "abcde": {"A": "Atemwege frei", "B": "Leicht beschleunigte Atmung, beidseits belüftet", "C": "Puls kräftig und regelmäßig, Haut kaltschweißig", "D": "Wach, orientiert", "E": "Keine Verletzungen"},
        "sampler": {"S": "Druck auf der Brust, Übelkeit", "A": "Keine bekannt", "M": "Blutdruckmittel (Ramipril)", "P": "Bluthochdruck", "L": "Vor 2 Stunden gegessen", "E": "Beschwerden begannen in Ruhe", "R": "Raucht, familiäre Belastung"},
        "besonderheit": "Fokus: PZC und Klinikwahl (Herzkatheter).",
        "verlauf": [(0, "{pat} sitzt, hält sich die Brust, wirkt ängstlich", {}), (5, "Schmerz nimmt zu, {er} wird unruhig und klagt über Übelkeit", {"HF": "118"})],
    },
    "schlaganfall": {
        "titel": "Schlaganfall", "kategorie": "Neurologisch",
        "schlagwort": "Neurologie – Lähmung / Sprachstörung", "stichwort": "RD 2",
        "szenario": "Akuter Schlaganfall, Beginn unter 24 Stunden", "alter": (60, 88), "rmi": "421", "sk": "1",
        "abcd_soll": {"A": 1, "B": 1, "C": 1, "D": 2},
        "orte": ["bank", "park", "laden", "gastro", "haltestelle"],
        "meldebilder": [
            "{person}, {ca}, spricht plötzlich verwaschen, Mundwinkel hängt. Bei Bewusstsein.",
            "{person}, {ca}, kann rechten Arm nicht mehr heben, wirkt verwirrt. Vor 30 Minuten noch unauffällig.",
            "Passant meldet {person}, {ca}, kommt nicht mehr von der Bank hoch und redet unverständlich.",
        ],
        "vitals": {"RR": ((170, 195), (90, 105)), "HF": (78, 96), "AF": (14, 18), "SpO2": (95, 98), "Temp": "36,7", "GCS": "14 (E4 V4 M6)", "BZ": (100, 135)},
        "befund": ["Hängender Mundwinkel rechts", "Armschwäche rechts, Arm sinkt ab", "Verwaschene Sprache", "Symptombeginn vor ca. 30 Minuten"],
        "abcde": {"A": "Atemwege frei", "B": "Atmung unauffällig", "C": "Blutdruck erhöht, Puls regelmäßig", "D": "FAST positiv, Pupillen gleich weit, BZ normal", "E": "Keine Verletzungen"},
        "sampler": {"S": "Schwäche rechts, Sprachstörung", "A": "Keine bekannt", "M": "Gerinnungshemmer (auf Nachfrage)", "P": "Vorhofflimmern, Bluthochdruck", "L": "Frühstück", "E": "Plötzlicher Beginn in Ruhe", "R": "Alter, Vorhofflimmern"},
        "besonderheit": "Fokus: Symptombeginn erfragen, Gerinnungshemmer melden, Stroke Unit wählen.",
        "verlauf": [(0, "Spricht verwaschen, rechter Arm hängt", {}), (6, "Sprache wird schlechter, {er} antwortet nur noch mit einzelnen Wörtern", {"GCS": "13"})],
    },
    "atemnot": {
        "titel": "Atemnot (COPD)", "kategorie": "Internistisch",
        "schlagwort": "Atmung – akute Atemnot", "stichwort": "RD 2",
        "szenario": "Exazerbierte COPD", "alter": (55, 82), "rmi": "312", "sk": "2",
        "orte": ["bank", "haltestelle", "parkplatz", "park"],
        "meldebilder": [
            "{person}, {ca}, bekommt sehr schlecht Luft, spricht nur einzelne Wörter. Lungenkrankheit bekannt.",
            "{person}, {ca}, starke Atemnot nach Spaziergang, pfeifende Atmung. Wach.",
            "Anrufer meldet {person}, {ca}, sitzt vornübergebeugt und ringt nach Luft.",
        ],
        "vitals": {"RR": ((140, 160), (80, 95)), "HF": (104, 122), "AF": (26, 32), "SpO2": (83, 88), "Temp": "37,2", "GCS": "15", "BZ": (100, 130)},
        "befund": ["Sprechdyspnoe", "Exspiratorisches Giemen beidseits", "Einsatz der Atemhilfsmuskulatur", "Lippen leicht bläulich"],
        "abcde": {"A": "Atemwege frei", "B": "Tachypnoe, verlängertes Exspirium, Giemen", "C": "Tachykard, normoton", "D": "Wach, ängstlich", "E": "Keine Verletzungen"},
        "sampler": {"S": "Atemnot, Husten mit Auswurf", "A": "Keine bekannt", "M": "Zwei Inhalatoren", "P": "COPD", "L": "Mittagessen", "E": "Zunehmend seit dem Morgen", "R": "Langjähriges Rauchen"},
        "besonderheit": "Fokus: kurze, klare Rückmeldung mit B-Problem.",
        "verlauf": [(0, "Sitzt im Kutschersitz, spricht nur kurze Sätze", {}), (5, "{pat} wird erschöpft und spricht kaum noch", {"SpO2": "82%", "AF": "34"})],
    },
    "krampfanfall": {
        "titel": "Krampfanfall", "kategorie": "Neurologisch",
        "schlagwort": "Neurologie – Krampfanfall", "stichwort": "RD 2",
        "szenario": "Generalisierter Krampfanfall, Nachschlafphase", "alter": (19, 55), "sk": "2",
        "orte": ["sport", "haltestelle", "laden", "park"],
        "meldebilder": [
            "{person}, {ca}, krampft am ganzen Körper. Dauer etwa 2 Minuten.",
            "{person}, {ca}, nach Krampfanfall, reagiert nur langsam. Atmet.",
            "Passanten melden {person}, {ca}, plötzlich zusammengebrochen und gezuckt. Jetzt schläfrig.",
        ],
        "vitals": {"RR": ((135, 155), (80, 92)), "HF": (100, 118), "AF": (18, 22), "SpO2": (93, 96), "Temp": "37,1", "GCS": "13 (E3 V4 M6)", "BZ": (95, 130)},
        "befund": ["Schläfrig, verlangsamt, erweckbar", "Seitlicher Zungenbiss", "Kein erneutes Krampfen", "Schürfwunde am Ellenbogen"],
        "abcde": {"A": "Frei, etwas Blut am Mundwinkel", "B": "Atmung ausreichend", "C": "Tachykard, rosig", "D": "Verlangsamt, Pupillen gleich, BZ normal", "E": "Schürfwunde Ellenbogen"},
        "sampler": {"S": "Müdigkeit, Kopfschmerz", "A": "Keine bekannt", "M": "Antiepileptikum, gestern vergessen", "P": "Epilepsie bekannt", "L": "Frühstück", "E": "Zusammenbruch ohne Vorwarnung", "R": "Schlafmangel"},
        "besonderheit": "Fokus: Fremdanamnese und BZ-Messung melden.",
        "verlauf": [(0, "Liegt am Boden, öffnet die Augen nur auf Ansprache", {}), (6, "{pat} wird wacher und fragt, was passiert ist", {"GCS": "15"})],
    },
    "unterzucker": {
        "titel": "Unterzuckerung", "kategorie": "Internistisch",
        "schlagwort": "Bewusstsein – Person verwirrt", "stichwort": "RD 2",
        "szenario": "Hypoglykämie bei Diabetes", "alter": (24, 72), "sk": "2",
        "orte": ["laden", "sport", "haltestelle", "gastro"],
        "meldebilder": [
            "{person}, {ca}, verwirrt und zittrig, schwitzt stark. Diabetes bekannt.",
            "{person}, {ca}, verhält sich auffällig, gereizt, antwortet nicht sinnvoll. Ursache unklar.",
            "Anrufer meldet {person}, {ca}, wirkt wie betrunken, zittert und schwitzt.",
        ],
        "vitals": {"RR": ((130, 150), (75, 90)), "HF": (98, 116), "AF": (16, 20), "SpO2": (96, 99), "Temp": "36,4", "GCS": "14 (E4 V4 M6)", "BZ": (36, 48)},
        "befund": ["Zittrig, kaltschweißig", "Verwirrt und gereizt", "Heißhunger", "Schluckt sicher"],
        "abcde": {"A": "Atemwege frei", "B": "Atmung unauffällig", "C": "Tachykard, Haut kalt und feucht", "D": "Verwirrt, BZ erniedrigt", "E": "Diabetikerausweis in der Jacke"},
        "sampler": {"S": "Zittern, Schwitzen, Verwirrtheit", "A": "Keine bekannt", "M": "Insulin", "P": "Diabetes mellitus", "L": "Frühstück ausgelassen", "E": "Nach körperlicher Anstrengung", "R": "Unregelmäßiges Essen"},
        "besonderheit": "BZ erst nennen, wenn gemessen wird. Ausweis nur auf Suche finden lassen.",
        "verlauf": [(0, "Gibt unpassende Antworten, zittert", {}), (6, "Nach Zuckergabe klarer; ohne Zuckergabe zunehmend schläfrig", {})],
    },
    "allergie": {
        "titel": "Allergische Reaktion", "kategorie": "Internistisch",
        "schlagwort": "Atmung – allergische Reaktion", "stichwort": "RD 2",
        "szenario": "Anaphylaxie nach Insektenstich", "alter": (18, 60), "sk": "1",
        "abcd_soll": {"A": 2, "B": 3, "C": 3, "D": 1},
        "orte": ["park", "spielplatz", "gastro", "sport"],
        "meldebilder": [
            "{person}, {ca}, nach Wespenstich Ausschlag am ganzen Körper und Atemnot.",
            "{person}, {ca}, Gesicht schwillt an, bekommt schlecht Luft. Allergie bekannt.",
            "{person}, {ca}, nach Insektenstich schwindelig, Hautausschlag, Engegefühl im Hals.",
        ],
        "vitals": {"RR": ((84, 96), (48, 58)), "HF": (118, 134), "AF": (24, 30), "SpO2": (89, 92), "Temp": "36,8", "GCS": "15", "BZ": (95, 125)},
        "befund": ["Quaddeln an Armen und Oberkörper", "Schwellung an Lippen und Augen", "Pfeifende Atmung", "Schwindel, blass"],
        "abcde": {"A": "Engegefühl, Lippen geschwollen, noch frei", "B": "Tachypnoe, Giemen", "C": "Hypoton, tachykard", "D": "Wach, ängstlich", "E": "Quaddeln, Einstichstelle am Unterarm"},
        "sampler": {"S": "Atemnot, Juckreiz, Schwindel", "A": "Insektengift", "M": "Notfallset, nicht dabei", "P": "Frühere allergische Reaktion", "L": "Vor 1 Stunde", "E": "Insektenstich vor 10 Minuten", "R": "Bekannte Allergie"},
        "besonderheit": "SK1: ABCD-Schema melden lassen.",
        "verlauf": [(0, "Kratzt sich, atmet hörbar schwer", {}), (4, "Schwindel nimmt zu, {pat} muss sich hinlegen", {"RR": "78/45", "HF": "138"})],
    },
    "hitze": {
        "titel": "Hitzeerschöpfung", "kategorie": "Internistisch",
        "schlagwort": "Kreislauf – Schwäche / Schwindel", "stichwort": "RD 1",
        "szenario": "Hitzeerschöpfung nach Sport", "alter": (18, 65), "sk": "3",
        "orte": ["sport", "park", "spielplatz"],
        "meldebilder": [
            "{person}, {ca}, nach dem Laufen schwindelig und schwach. Ansprechbar.",
            "{person}, {ca}, Kreislaufprobleme, Kopfschmerzen und Übelkeit nach Anstrengung.",
            "{person}, {ca}, sitzt am Boden, blass, möchte nicht aufstehen. Wach und orientiert.",
        ],
        "vitals": {"RR": ((98, 110), (60, 70)), "HF": (100, 114), "AF": (18, 22), "SpO2": (97, 99), "Temp": "37,9", "GCS": "15", "BZ": (85, 110)},
        "befund": ["Blass, schwitzt stark", "Kopfschmerz, Übelkeit", "Schwindel beim Aufstehen"],
        "abcde": {"A": "Atemwege frei", "B": "Leicht beschleunigt", "C": "Tachykard, eher niedriger Blutdruck", "D": "Wach, orientiert", "E": "Haut feucht und warm"},
        "sampler": {"S": "Schwäche, Schwindel", "A": "Keine bekannt", "M": "Keine", "P": "Keine", "L": "Kaum getrunken", "E": "Längere Anstrengung", "R": "Flüssigkeitsmangel"},
        "besonderheit": "Einfacher Fall für den Einstieg in den Funkablauf.",
        "verlauf": [(0, "Sitzt am Boden, wirkt erschöpft", {}), (6, "Nach Trinken und Schatten geht es {pat} besser", {"HF": "92"})],
    },
    "synkope": {
        "titel": "Kollaps (Synkope)", "kategorie": "Internistisch",
        "schlagwort": "Bewusstsein – kurz bewusstlos, wieder wach", "stichwort": "RD 1",
        "szenario": "Synkope, wieder ansprechbar", "alter": (20, 84), "sk": "3",
        "orte": ["haltestelle", "laden", "kirche", "gastro", "bank"],
        "meldebilder": [
            "{person}, {ca}, umgekippt, war kurz weggetreten. Jetzt wieder ansprechbar.",
            "{person}, {ca}, Schwarzwerden vor Augen und zusammengesackt. Keine Verletzung erkennbar.",
            "Anrufer meldet Kollaps, {person}, {ca}, atmet normal, noch benommen.",
        ],
        "vitals": {"RR": ((100, 116), (62, 74)), "HF": (58, 76), "AF": (14, 18), "SpO2": (96, 99), "Temp": "36,5", "GCS": "15", "BZ": (90, 120)},
        "befund": ["Kurze Bewusstlosigkeit unter 1 Minute", "Blass, sonst beschwerdearm", "Keine Sturzverletzung"],
        "abcde": {"A": "Atemwege frei", "B": "Atmung unauffällig", "C": "Puls regelmäßig, Blutdruck eher niedrig", "D": "Wach, orientiert", "E": "Keine Verletzungen"},
        "sampler": {"S": "Schwindel vor dem Kollaps", "A": "Pflaster", "M": "Blutdruckmittel", "P": "Früher bereits kollabiert", "L": "Heute wenig gegessen", "E": "Nach langem Stehen", "R": "Wenig getrunken"},
        "besonderheit": "Fokus: Lagemeldung und Rückfragen beantworten.",
        "verlauf": [(0, "Liegt am Boden, ist wach", {}), (5, "{pat} möchte aufstehen, wird dabei wieder schwindelig", {"RR": "95/60"})],
    },
    "hyperventilation": {
        "titel": "Hyperventilation / Panik", "kategorie": "Psychisch",
        "schlagwort": "Atmung – schnelle Atmung, Angst", "stichwort": "RD 1",
        "szenario": "Hyperventilation bei Panikattacke", "alter": (16, 40), "sk": "3",
        "orte": ["haltestelle", "sport", "laden", "park"],
        "meldebilder": [
            "{person}, {ca}, atmet sehr schnell, kribbelnde Hände, große Angst. Ansprechbar.",
            "{person}, {ca}, bekommt nach eigener Aussage keine Luft, zittert, sehr aufgeregt.",
            "{person}, {ca}, nach Streit aufgelöst, atmet hektisch, Hände verkrampft.",
        ],
        "vitals": {"RR": ((130, 145), (80, 90)), "HF": (104, 120), "AF": (28, 36), "SpO2": (98, 100), "Temp": "36,6", "GCS": "15", "BZ": (90, 115)},
        "befund": ["Schnelle Atmung", "Kribbeln in Händen und um den Mund", "Pfötchenstellung", "Weint, starke Angst"],
        "abcde": {"A": "Atemwege frei", "B": "Tachypnoe, freie Atemgeräusche, SpO2 normal", "C": "Tachykard, rosig", "D": "Wach, sehr ängstlich", "E": "Keine Verletzungen"},
        "sampler": {"S": "Luftnot, Kribbeln", "A": "Keine bekannt", "M": "Keine", "P": "Frühere Panikattacken", "L": "Mittagessen", "E": "Nach Streit", "R": "Stress"},
        "besonderheit": "Fokus: ruhige Kommunikation. Beruhigt sich bei guter Betreuung.",
        "verlauf": [(0, "Atmet hektisch, weint", {}), (5, "Bei ruhiger Ansprache langsamer, sonst unverändert", {})],
    },
    "alkohol": {
        "titel": "Alkoholvergiftung", "kategorie": "Vergiftung",
        "schlagwort": "Bewusstsein – Person schläfrig, V.a. Alkohol", "stichwort": "RD 1",
        "szenario": "Alkoholintoxikation", "alter": (18, 58), "sk": "2",
        "orte": ["haltestelle", "park", "bank", "gastro"],
        "meldebilder": [
            "Hilflose Person, {person}, {ca}, liegt am Boden, lallt. Vermutlich betrunken.",
            "{person}, {ca}, nach viel Alkohol kaum wach zu halten, hat erbrochen. Atmet.",
            "Passant meldet liegende Person, {person}, {ca}, reagiert nur auf lautes Ansprechen.",
        ],
        "vitals": {"RR": ((104, 120), (62, 76)), "HF": (90, 108), "AF": (12, 16), "SpO2": (94, 97), "Temp": "35,6", "GCS": "12 (E3 V4 M5)", "BZ": (70, 95)},
        "befund": ["Alkoholgeruch", "Lallende Sprache", "Hat erbrochen", "Unterkühlt, feuchte Kleidung"],
        "abcde": {"A": "Frei, Aspirationsgefahr", "B": "Atmung ausreichend", "C": "Leicht tachykard", "D": "Schläfrig, erweckbar, BZ im unteren Normbereich", "E": "Kühle Haut, keine Kopfverletzung"},
        "sampler": {"S": "Übelkeit", "A": "Unbekannt", "M": "Unbekannt", "P": "Unbekannt", "L": "Alkohol in den letzten Stunden", "E": "Allein aufgefunden", "R": "Unterkühlung"},
        "besonderheit": "Kaum Eigenanamnese. Name nur undeutlich nennen: Buchstabieren üben.",
        "verlauf": [(0, "Murmelt, öffnet die Augen auf Ansprache", {}), (6, "{pat} muss erneut würgen", {})],
    },
    "handgelenk": {
        "titel": "Sturz, Handgelenk", "kategorie": "Trauma",
        "schlagwort": "Trauma – Sturz, Verletzung Arm", "stichwort": "RD 1",
        "szenario": "Geschlossene Fraktur am Handgelenk", "alter": (14, 62), "rmi": "272", "sk": "3",
        "orte": ["sport", "spielplatz", "park", "parkplatz"],
        "meldebilder": [
            "{person}, {ca}, beim Skaten gestürzt, starke Schmerzen im Handgelenk.",
            "{person}, {ca}, nach Sturz Handgelenk geschwollen und verformt. Wach, keine Kopfverletzung.",
            "{person}, {ca}, ausgerutscht und auf die Hand gefallen. Kann die Hand nicht bewegen.",
        ],
        "vitals": {"RR": ((124, 140), (76, 86)), "HF": (86, 102), "AF": (16, 20), "SpO2": (97, 99), "Temp": "36,6", "GCS": "15", "BZ": (90, 120)},
        "befund": ["Fehlstellung am rechten Handgelenk", "Schwellung, NRS 6/10", "Finger beweglich, Gefühl vorhanden", "Kein Kopfanprall"],
        "abcde": {"A": "Atemwege frei", "B": "Unauffällig", "C": "Stabil, Fingerkuppen gut durchblutet", "D": "Wach, orientiert", "E": "Schwellung und Fehlstellung Handgelenk rechts"},
        "sampler": {"S": "Schmerz im Handgelenk", "A": "Keine bekannt", "M": "Keine", "P": "Keine", "L": "Vor 3 Stunden", "E": "Sturz auf die ausgestreckte Hand", "R": "Keine"},
        "besonderheit": "Gut für vollständige, geordnete Rückmeldung.",
        "verlauf": [(0, "Hält sich das Handgelenk", {}), (5, "Schmerzen nehmen bei Bewegung zu", {})],
    },
    "huefte": {
        "titel": "Sturz, Hüfte", "kategorie": "Trauma",
        "schlagwort": "Trauma – Sturz, kann nicht aufstehen", "stichwort": "RD 1",
        "szenario": "V.a. Schenkelhalsfraktur", "alter": (70, 92), "rmi": "273", "sk": "2",
        "orte": ["laden", "kirche", "haltestelle", "bank"],
        "meldebilder": [
            "{person}, {ca}, gestürzt, Schmerzen in der Hüfte, kann nicht aufstehen. Ansprechbar.",
            "{person}, {ca}, über Bordstein gestolpert, Bein schmerzt stark und liegt verdreht.",
            "Passantin meldet gestürzte Person, {person}, {ca}, liegt am Boden, Schmerzen im Bein.",
        ],
        "vitals": {"RR": ((138, 156), (78, 90)), "HF": (84, 100), "AF": (16, 20), "SpO2": (94, 97), "Temp": "36,1", "GCS": "15", "BZ": (100, 140)},
        "befund": ["Bein rechts verkürzt und nach außen gedreht", "Starker Schmerz in der Leiste", "Kein Kopfanprall", "Friert"],
        "abcde": {"A": "Atemwege frei", "B": "Unauffällig", "C": "Kreislauf stabil", "D": "Wach, orientiert", "E": "Beinverkürzung rechts, Wärmeerhalt nötig"},
        "sampler": {"S": "Schmerz in der Hüfte", "A": "Penicillin", "M": "Blutverdünner (auf Nachfrage)", "P": "Osteoporose", "L": "Frühstück", "E": "Gestolpert", "R": "Alter, Sturzneigung"},
        "besonderheit": "Fokus: Blutverdünner und Tragehilfe melden.",
        "verlauf": [(0, "Liegt am Boden, bewegt das Bein nicht", {}), (6, "{pat} friert und klagt über stärkere Schmerzen", {"HF": "106"})],
    },
    "kopfverletzung": {
        "titel": "Fahrradsturz, Kopfverletzung", "kategorie": "Trauma",
        "schlagwort": "Trauma – Fahrradsturz, Kopfverletzung", "stichwort": "RD 2",
        "szenario": "Geschlossenes Schädel-Hirn-Trauma", "alter": (16, 70), "rmi": "222", "sk": "2",
        "orte": ["parkplatz", "park", "haltestelle"],
        "meldebilder": [
            "Fahrradsturz, {person}, {ca}, Platzwunde am Kopf, war kurz bewusstlos. Jetzt wach.",
            "{person}, {ca}, mit dem Rad gestürzt, blutet am Kopf und wirkt benommen. Kein Helm.",
            "Sturz mit E-Bike, {person}, {ca}, kann sich an den Unfall nicht erinnern.",
        ],
        "vitals": {"RR": ((130, 148), (78, 90)), "HF": (84, 100), "AF": (16, 20), "SpO2": (95, 98), "Temp": "36,5", "GCS": "14 (E4 V4 M6)", "BZ": (95, 125)},
        "befund": ["Platzwunde an der Stirn", "Erinnerungslücke", "Übelkeit, Kopfschmerz", "Schürfwunden an den Händen"],
        "abcde": {"A": "Atemwege frei, HWS beachten", "B": "Unauffällig", "C": "Kreislauf stabil, Blutung gering", "D": "Benommen, Pupillen gleich weit", "E": "Platzwunde Stirn, Schürfwunden"},
        "sampler": {"S": "Kopfschmerz, Übelkeit", "A": "Keine bekannt", "M": "Keine", "P": "Keine", "L": "Vor 2 Stunden", "E": "Sturz mit dem Fahrrad, kein Helm", "R": "Kein Helm"},
        "besonderheit": "Fokus: Bewusstseinsverlauf in der Rückmeldung.",
        "verlauf": [(0, "Sitzt neben dem Rad, hält sich den Kopf", {}), (5, "{pat} stellt mehrmals dieselbe Frage, muss erbrechen", {"GCS": "13"})],
    },
    "schwerer_unfall": {
        "titel": "Schwerer Verkehrsunfall", "kategorie": "Trauma",
        "schlagwort": "VU – Person angefahren, schwer verletzt", "stichwort": "RD 2",
        "szenario": "Polytrauma mit Schädel-Hirn-Trauma", "alter": (18, 65), "rmi": "211", "sk": "1",
        "abcd_soll": {"A": 1, "B": 2, "C": 4, "D": 2},
        "orte": ["parkplatz", "haltestelle"],
        "meldebilder": [
            "Fußgänger von PKW erfasst, {person}, {ca}, schwer verletzt, kaum ansprechbar. Polizei auf Anfahrt.",
            "VU Rad gegen PKW, {person}, {ca}, starke Schmerzen in Bauch und Bein, blass.",
            "{person}, {ca}, nach Verkehrsunfall am Boden, blutet am Kopf, reagiert verzögert.",
        ],
        "vitals": {"RR": ((78, 88), (45, 55)), "HF": (124, 138), "AF": (26, 32), "SpO2": (87, 91), "Temp": "35,8", "GCS": "12 (E3 V4 M5)", "BZ": (110, 140)},
        "befund": ["Prellmarke am linken Brustkorb", "Druckschmerz im Bauch", "Fehlstellung am linken Oberschenkel", "Platzwunde am Kopf"],
        "abcde": {"A": "Atemwege frei, HWS sichern", "B": "Tachypnoe, links abgeschwächt", "C": "Schockzeichen, Puls schwach und schnell", "D": "Schläfrig, Pupillen gleich weit", "E": "Verletzungen an Kopf, Brustkorb, Bauch, Oberschenkel"},
        "sampler": {"S": "Starke Schmerzen", "A": "Unbekannt", "M": "Unbekannt", "P": "Unbekannt", "L": "Unbekannt", "E": "Von PKW erfasst", "R": "Blutverlust"},
        "besonderheit": "SK1: ABCD-Schema melden lassen. Eigensicherung und Nachforderung beachten.",
        "verlauf": [(0, "Stöhnt, reagiert verzögert", {}), (4, "{pat} wird schläfriger und blasser", {"RR": "72/40", "HF": "142"})],
    },
    "transportverweigerung": {
        "titel": "Leichter Unfall, lehnt Transport ab", "kategorie": "Trauma",
        "schlagwort": "VU – Auffahrunfall, leicht verletzt", "stichwort": "RD 1",
        "szenario": "Auffahrunfall, Transportverweigerung", "alter": (22, 60), "kein_transport": True,
        "orte": ["parkplatz", "laden"],
        "meldebilder": [
            "Auffahrunfall, {person}, {ca}, leichte Nackenschmerzen. Fahrzeug steht noch auf der Fahrbahn.",
            "VU mit zwei PKW, vermutlich eine leicht verletzte Person, {person}, {ca}.",
            "{person}, {ca}, nach Auffahrunfall ausgestiegen, klagt über Schmerzen im Nacken.",
        ],
        "vitals": {"RR": ((124, 138), (76, 86)), "HF": (80, 96), "AF": (14, 18), "SpO2": (97, 99), "Temp": "36,6", "GCS": "15", "BZ": (90, 120)},
        "befund": ["Leichter Nackenschmerz", "Keine neurologischen Ausfälle", "Voll orientiert"],
        "abcde": {"A": "Atemwege frei", "B": "Unauffällig", "C": "Stabil", "D": "Wach, orientiert", "E": "Keine äußeren Verletzungen"},
        "sampler": {"S": "Nackenschmerz", "A": "Keine bekannt", "M": "Keine", "P": "Keine", "L": "Vor 1 Stunde", "E": "Auffahrunfall mit niedriger Geschwindigkeit", "R": "Keine"},
        "besonderheit": "Fokus: Gefahrenlage erkennen, Polizei nachfordern, Verweigerung melden.",
        "verlauf": [(0, "Steht neben dem Auto, wirkt genervt", {}), (5, "{pat} wird ungeduldig und schaut ständig auf die Uhr", {})],
    },
}


# RMI aus der bundesweiten Liste (Wikipedia „Rückmeldezahl“; 361 und 393 auch in der PZC-Liste
# Berlin/Brandenburg/Sachsen-Anhalt). Für Bayern nicht bestätigt, deshalb in den Einstellungen markiert.
# Hyperventilation: kein Code gefunden, bleibt leer.
RMI_UNGEPRUEFT = {"krampfanfall": "411", "unterzucker": "393", "allergie": "321",
                  "hitze": "327", "synkope": "322", "alkohol": "361"}


def _rmi(key: str, overrides: dict | None = None) -> str:
    return (overrides or {}).get(key) or VORLAGEN[key].get("rmi") or RMI_UNGEPRUEFT.get(key, "")


def vorlagen_uebersicht(rmi_overrides: dict | None = None) -> list[dict]:
    """Kurzliste für die Oberfläche."""
    rmi_overrides = rmi_overrides or {}
    return [{
        "key": k, "titel": v["titel"], "kategorie": v["kategorie"],
        "schlagwort": v["schlagwort"], "stichwort": v["stichwort"],
        "rmi": _rmi(k, rmi_overrides), "sk": v.get("sk", ""),
        "ungeprueft": k in RMI_UNGEPRUEFT and not rmi_overrides.get(k),
        "kein_transport": bool(v.get("kein_transport")),
    } for k, v in VORLAGEN.items()]


def pzc_soll(rmi: str | None, alter: int | None, sk: str | None) -> str | None:
    """PZC aus RMI + Alter + SK. Mehrere SK ("1-3", "2/3") ergeben mehrere Codes."""
    rmi, sk = (rmi or "").strip(), (sk or "").strip()
    if len(rmi) != 3 or not rmi.isdigit() or alter is None or not 0 <= alter <= 99:
        return None
    if "-" in sk and all(p.strip().isdigit() for p in sk.split("-", 1)):
        a, b = (int(p) for p in sk.split("-", 1))
        stufen = [str(i) for i in range(a, b + 1)]
    else:
        stufen = [s.strip() for s in sk.replace("/", ",").split(",") if s.strip().isdigit()]
    return ",".join(f"{rmi}{alter:02d}{s}" for s in stufen) or None


# Diagnose aus freiem Text: (Bezeichnung, Vorlage oder fester RMI, Standard-SK, Suchmuster).
# Spezielles steht vor Allgemeinem, bei gleicher Trefferzahl gewinnt der frühere Eintrag.
_DIAGNOSEN = [
    ("Schwer verletzt mit Kopfverletzung", "schwerer_unfall", "1",
     r"(?=.*(?:schwer verletzt|polytrauma|überrollt|eingeklemmt))(?=.*(?:kopf|sht|helm|bewusstlos|kaum ansprechbar|reagiert verzögert))"),
    ("Schwer verletzt ohne Kopfverletzung", "212", "1", r"schwer verletzt|polytrauma|überrollt|eingeklemmt"),
    ("Schenkelhals / Hüfte", "huefte", "2", r"hüfte|schenkelhals|bein[^.]{0,30}(?:verdreht|verkürzt)"),
    ("Kopfverletzung, offen", "221", "2", r"offene[sr]? (?:sht|schädel)|schädelbruch"),
    ("Kopfverletzung, geschlossen", "kopfverletzung", "2", r"kopfverletzung|platzwunde[^.]{0,20}kopf|auf den kopf|gehirnerschütterung|\bsht\b"),
    ("Fraktur Arm/Bein, offen", "271", "2", r"offene[rn]? (?:bruch|fraktur|unterschenkel|unterarm)|knochen (?:sichtbar|ragt)"),
    ("Fraktur Arm/Bein, geschlossen", "handgelenk", "3",
     r"handgelenk|unterarm|(?:arm|bein|sprunggelenk|knöchel|hand)[^.]{0,30}(?:gebrochen|bruch|fraktur|schwellung|geschwollen|nicht bewegen)|fraktur|knochenbruch"),
    ("Schlaganfall", "schlaganfall", "1", r"schlaganfall|gesicht hängt|mundwinkel|halbseit|lähmung|(?:spricht|sprache|redet)[^.]{0,25}(?:verwaschen|undeutlich|unverständlich)|sprachstörung"),
    ("Krampfanfall", "krampfanfall", "2", r"krampfanfall|krampft|epilep|zuckt am ganzen"),
    ("Unterzuckerung", "unterzucker", "2", r"unterzucker|hypoglyk|diabet[^.]*(?:verwirrt|zittrig|schwitz)|(?:verwirrt|zittrig|schwitz)[^.]*\.?[^.]*diabet"),
    ("Allergische Reaktion", "allergie", "1", r"allergische reaktion|anaphyla|(?:wespen|bienen|insekten)stich|quaddeln|engegefühl im hals"),
    ("Hitzeerschöpfung", "hitze", "3", r"hitzschlag|hitzeersch|sonnenstich|(?:hitze|sonne)[^.]*(?:schwindel|schwach|übel|kreislauf)"),
    ("Alkohol", "alkohol", "2", r"alkohol|betrunken|volltrunken|(?:wodka|schnaps|bier)[^.]*(?:schläfrig|bewusstlos|erbroch)"),
    ("Hyperventilation", "hyperventilation", "3", r"hyperventil|panikattacke|hände (?:ver)?krampf|atmet (?:sehr )?(?:schnell|hektisch)"),
    ("Brustschmerz", "brustschmerz", "2", r"brustschmerz|thoraxschmerz|herzinfarkt|\bacs\b|(?:druck|schmerz\w*|enge)[^.]{0,20}brust|fasst sich an die brust"),
    ("Atemnot (Asthma/COPD)", "atemnot", "2", r"atemnot|asthma|copd|bekommt (?:schlecht|keine) luft|pfeifende atmung|lungenkrankheit"),
    ("Kollaps (Synkope)", "synkope", "3", r"kollaps|kollabiert|synkope|ohnmacht|ohnmächtig|umgekippt|kurz (?:bewusstlos|weggetreten)|zusammengesackt"),
]
_VERNEINT = re.compile(r"\b(?:kein\w*|ohne|nie)\s+(?:\w+\s+(?:oder|und)\s+)?\w+|\bnicht (?:bewusstlos|verletzt|gestürzt)\w*", re.I)
_SK1 = re.compile(r"schwer verletzt|nicht ansprechbar|kaum ansprechbar|reagiert nicht|bewusstlos(?!,? (?:gewesen|jetzt|wieder))|reanim|"
                  r"starke blutung|blutet stark|schockig|lebensgefahr|spo2[^0-9]{0,4}[5-8]\d", re.I)
_SK3 = re.compile(r"leicht verletzt|leichte (?:schmerzen|beschwerden)|geht (?:ihm|ihr) (?:wieder )?gut", re.I)


def alter_aus_text(text: str) -> int | None:
    m = re.search(r"(?<!\d)(\d{1,2})\s*(?:J\b|Jahre|jährig|-jährig)", text)
    return int(m[1]) if m else None


def diagnose_vorschlag(text: str, alter: int | None = None, rmi_overrides: dict | None = None) -> dict | None:
    """RMI, SK und PZC passend zur Geschichte. Feste Stichwortregeln, kein medizinisches Urteil."""
    klar = re.sub(r"\s+", " ", _VERNEINT.sub(" ", text or "")).lower()
    treffer = []
    for name, ziel, sk, muster in _DIAGNOSEN:
        funde = {m[0].strip() for m in re.finditer(muster, klar)}
        if funde:
            # Schwere Verletzungen gehen einzelnen Teilbefunden vor
            punkte = len(funde) + {"schwerer_unfall": 200, "212": 100}.get(ziel, 0)
            treffer.append((punkte, name, ziel, sk, sorted(f for f in funde if f)))
    if not treffer:
        return None
    treffer.sort(key=lambda t: -t[0])       # stabil: Reihenfolge der Liste bleibt bei Gleichstand

    def rmi(ziel):
        return _rmi(ziel, rmi_overrides) if ziel in VORLAGEN else ziel

    _, name, ziel, sk, funde = treffer[0]
    if _SK1.search(klar) and not re.search(r"kurz bewusstlos", klar):
        sk = "1"
    elif _SK3.search(klar):
        sk = "3"
    alter = alter if alter is not None else alter_aus_text(text)
    return {"diagnose": name, "rmi": rmi(ziel), "sk": sk, "alter": alter,
            "pzc": pzc_soll(rmi(ziel), alter, sk) or "", "erkannt": funde,
            "ungeprueft": ziel in RMI_UNGEPRUEFT and not (rmi_overrides or {}).get(ziel),
            "auch_moeglich": [{"diagnose": n, "rmi": rmi(z)} for _, n, z, _, _ in treffer[1:3]]}


def _wuerfle_vitals(vorgabe: dict, rng: random.Random) -> dict:
    out = {}
    for key, wert in vorgabe.items():
        if key == "RR":
            out[key] = f"{rng.randint(*wert[0])}/{rng.randint(*wert[1])}"
        elif isinstance(wert, tuple):
            out[key] = str(rng.randint(*wert)) + ("%" if key == "SpO2" else "")
        else:
            out[key] = wert
    return out


def entwurf(key: str, rng: random.Random, rmi_overrides: dict | None = None,
            vergeben: set[str] | None = None) -> dict:
    """Erzeugt einen vollständigen Fall (ohne ID und Position) aus einer Vorlage."""
    v = VORLAGEN[key]
    geschlecht = rng.choice("mw")
    alter = rng.randint(*v["alter"])
    vergeben = vergeben if vergeben is not None else set()
    for _ in range(50):
        name = f"{rng.choice(VORNAMEN[geschlecht])} {rng.choice(NACHNAMEN)}"
        if name not in vergeben:
            break
    vergeben.add(name)
    worte = {
        "person": "Mann" if geschlecht == "m" else "Frau",
        "pat": "Patient" if geschlecht == "m" else "Patientin",
        "er": "er" if geschlecht == "m" else "sie",
        "ca": f"ca. {max(5, 5 * round(alter / 5))} J.",
    }
    meldebilder = [t.format(**worte) for t in v["meldebilder"]]
    rng.shuffle(meldebilder)
    rmi = "" if v.get("kein_transport") else _rmi(key, rmi_overrides)
    return {
        "vorlage": key, "titel": v["titel"], "schlagwort": v["schlagwort"], "stichwort": v["stichwort"],
        "meldebild": meldebilder[0], "meldebilder": meldebilder, "szenario": v["szenario"],
        "patient": name, "patient_alarm": None, "alter": alter, "geschlecht": geschlecht,
        "rmi_soll": rmi, "sk_soll": v.get("sk"), "pzc_soll": pzc_soll(rmi, alter, v.get("sk")),
        "abcd_soll": v.get("abcd_soll", {}), "kein_transport": bool(v.get("kein_transport")),
        "vitals": _wuerfle_vitals(v["vitals"], rng), "befund": list(v["befund"]),
        "abcde": dict(v["abcde"]), "sampler": dict(v["sampler"]),
        "besonderheit": v.get("besonderheit"),
        "verlauf": [{"delay": d, "instruction": t.format(**worte), "vitals": vit}
                    for d, t, vit in v.get("verlauf", [])],
        "orte": list(v["orte"]),
    }


# ---------------------------------------------------------------- Orte (OpenStreetMap)
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
# (OSM-Schlüssel, Wert) → (interne Art, Bezeichnung). Schulen, Kitas und Kliniken fehlen absichtlich.
_ORTSARTEN = {
    ("amenity", "bench"): ("bank", "Sitzbank"),
    ("amenity", "shelter"): ("bank", "Unterstand"),
    ("amenity", "parking"): ("parkplatz", "Parkplatz"),
    ("amenity", "place_of_worship"): ("kirche", "Kirche"),
    ("amenity", "restaurant"): ("gastro", "Restaurant"),
    ("amenity", "cafe"): ("gastro", "Café"),
    ("amenity", "biergarten"): ("gastro", "Biergarten"),
    ("amenity", "fast_food"): ("gastro", "Imbiss"),
    ("amenity", "marketplace"): ("laden", "Marktplatz"),
    ("leisure", "playground"): ("spielplatz", "Spielplatz"),
    ("leisure", "pitch"): ("sport", "Sportplatz"),
    ("leisure", "sports_centre"): ("sport", "Sportanlage"),
    ("leisure", "park"): ("park", "Park"),
    ("highway", "bus_stop"): ("haltestelle", "Bushaltestelle"),
    ("shop", "supermarket"): ("laden", "Supermarkt"),
    ("shop", "bakery"): ("laden", "Bäckerei"),
    ("tourism", "picnic_site"): ("park", "Picknickplatz"),
    ("tourism", "information"): ("park", "Infotafel"),
}
_poi_cache: dict[tuple, tuple[float, list[dict]]] = {}
_POI_TTL = 6 * 3600


def distanz_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371000 * 2 * math.asin(min(1.0, math.sqrt(h)))


def _overpass_query(lat: float, lng: float, radius: int) -> str:
    nach_key: dict[str, list[str]] = {}
    for k, val in _ORTSARTEN:
        nach_key.setdefault(k, []).append(val)
    teile = "".join(f'nwr(around:{radius},{lat:.6f},{lng:.6f})["{k}"~"^({"|".join(w)})$"];'
                    for k, w in nach_key.items())
    return f"[out:json][timeout:20];({teile});out center 800;"


def pois_aus_overpass(daten: dict, lat: float, lng: float, radius: int) -> list[dict]:
    pois = []
    for el in daten.get("elements", []):
        tags = el.get("tags") or {}
        if tags.get("access") in ("private", "no"):
            continue
        mitte = el if "lat" in el else el.get("center") or {}
        if "lat" not in mitte or "lon" not in mitte:
            continue
        art = next((a for (k, w), a in _ORTSARTEN.items() if tags.get(k) == w), None)
        # Bei Flächen kann der Mittelpunkt außerhalb des Umkreises liegen
        if not art or distanz_m((lat, lng), (mitte["lat"], mitte["lon"])) > radius:
            continue
        name = (tags.get("name") or "").strip()
        pois.append({"lat": round(mitte["lat"], 6), "lng": round(mitte["lon"], 6), "art": art[0],
                     "name": f"{art[1]} {name}" if name and art[1].lower() not in name.lower() else name or art[1]})
    return pois


def lade_pois(lat: float, lng: float, radius: int) -> list[dict]:
    """POIs im Umkreis. Wirft RuntimeError, wenn kein Overpass-Server antwortet."""
    key = (round(lat, 4), round(lng, 4), radius)
    treffer = _poi_cache.get(key)
    if treffer and time.time() - treffer[0] < _POI_TTL:
        return treffer[1]
    body = urllib.parse.urlencode({"data": _overpass_query(lat, lng, radius)}).encode()
    # Die freien Server sind oft kurz überlastet, deshalb eine zweite Runde
    ende = time.time() + 40
    for i, url in enumerate(OVERPASS_URLS * 2):
        if time.time() > ende:
            break
        if i == len(OVERPASS_URLS):
            time.sleep(2)
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": "Uebungsplaner/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 – feste URLs
                pois = pois_aus_overpass(json.loads(resp.read().decode()), lat, lng, radius)
        except (OSError, ValueError) as e:
            print(f"[fallgenerator] {url}: {e}", flush=True)
            continue
        if len(_poi_cache) > 50:
            _poi_cache.clear()
        _poi_cache[key] = (time.time(), pois)
        return pois
    raise RuntimeError("Ortsdaten von OpenStreetMap sind gerade nicht erreichbar.")


def _zufallspunkt(lat: float, lng: float, radius: int, rng: random.Random) -> tuple[float, float]:
    r = radius * math.sqrt(rng.uniform(0.05, 0.95))
    w = rng.uniform(0, 2 * math.pi)
    return (round(lat + r * math.cos(w) / 111320, 6),
            round(lng + r * math.sin(w) / (111320 * math.cos(math.radians(lat))), 6))


def verteile(entwuerfe: list[dict], pois: list[dict], lat: float, lng: float, radius: int,
             rng: random.Random, belegt: list[tuple[float, float]] | None = None) -> None:
    """Setzt Positionen: passender POI, sonst anderer POI, sonst Zufallspunkt im Umkreis."""
    belegt = list(belegt or [])
    abstand = max(40.0, min(200.0, radius / 5))

    def frei(p):
        return all(distanz_m((p["lat"], p["lng"]), b) >= abstand for b in belegt)

    for e in entwuerfe:
        kandidaten = [p for p in pois if frei(p)]
        passend = [p for p in kandidaten if p["art"] in e["orte"]]
        # Erst die Art würfeln, sonst gewinnen häufige Dinge wie Sitzbänke immer
        if passend:
            art = rng.choice(sorted({p["art"] for p in passend}))
            ziel = rng.choice([p for p in passend if p["art"] == art])
        else:
            ziel = rng.choice(kandidaten) if kandidaten else None
        if ziel:
            e.update(lat=ziel["lat"], lng=ziel["lng"], ort_name=ziel["name"], ort_quelle="poi")
        else:
            for _ in range(40):
                la, ln = _zufallspunkt(lat, lng, radius, rng)
                if frei({"lat": la, "lng": ln}):
                    break
            e.update(lat=la, lng=ln, ort_name="", ort_quelle="zufall")
        belegt.append((e["lat"], e["lng"]))


def als_route(entwuerfe: list[dict], lat: float, lng: float) -> list[dict]:
    """Sortiert nach dem jeweils nächsten Ort, beginnend am Startpunkt."""
    rest, route, pos = list(entwuerfe), [], (lat, lng)
    while rest:
        naechster = min(rest, key=lambda e: distanz_m(pos, (e["lat"], e["lng"])))
        rest.remove(naechster)
        route.append(naechster)
        pos = (naechster["lat"], naechster["lng"])
    return route


def erzeuge_entwuerfe(anzahl: int, keys: list[str], pois: list[dict], lat: float, lng: float,
                      radius: int, namensfalle: bool = False, rmi_overrides: dict | None = None,
                      belegt: list[tuple[float, float]] | None = None,
                      rng: random.Random | None = None) -> list[dict]:
    rng = rng or random.Random()
    auswahl = [k for k in keys if k in VORLAGEN] or list(VORLAGEN)
    # Jede Vorlage erst einmal verwenden, bevor sich eine wiederholt
    gezogen: list[str] = []
    while len(gezogen) < anzahl:
        runde = auswahl[:]
        rng.shuffle(runde)
        gezogen += runde
    vergeben: set[str] = set()
    faelle = [entwurf(k, rng, rmi_overrides, vergeben) for k in gezogen[:anzahl]]
    if namensfalle and faelle:
        e = rng.choice(faelle)
        vor, _nach = e["patient"].split(" ", 1)
        e["patient_alarm"] = f"{vor} {rng.choice([n for n in NACHNAMEN if n not in e['patient']])}"
        e["besonderheit"] = (f"Namensfalle: Alarmiert wird „{e['patient_alarm']}“, richtig ist "
                             f"„{e['patient']}“. Buchstabieren lassen. {e['besonderheit'] or ''}").strip()
    verteile(faelle, pois, lat, lng, radius, rng, belegt)
    return als_route(faelle, lat, lng)
