"""Optional: Einsatzgeschichten von Claude schreiben lassen.

Diagnose, SK, PZC, Alter und Geschlecht gibt die Vorlage vor, damit der Lösungsschlüssel stimmt.
Die KI schreibt nur Meldebild, Patientenkarte und Verlauf. Der Patientenname wird nicht übertragen.
"""
import json
import os

MODELL = "claude-haiku-5-5"
_VITALS = ("RR", "HF", "AF", "SpO2", "Temp", "GCS", "BZ")


def _objekt(felder: dict) -> dict:
    return {"type": "object", "properties": felder, "required": list(felder), "additionalProperties": False}


_TEXT = {"type": "string"}
_SCHEMA = _objekt({
    "szenario": _TEXT,
    "meldebild": _TEXT,
    "vitals": _objekt({k: _TEXT for k in _VITALS}),
    "befund": {"type": "array", "items": _TEXT},
    "abcde": _objekt({k: _TEXT for k in "ABCDE"}),
    "sampler": _objekt({k: _TEXT for k in "SAMPLER"}),
    "verlauf": {"type": "array", "items": _objekt({"minute": {"type": "integer"}, "anweisung": _TEXT})},
    "besonderheit": _TEXT,
})

_AUFTRAG = """Du schreibst Fallbeispiele für Funkübungen einer Rotkreuz-Bereitschaft in Bayern. Geübt wird das Funken: \
Trupps bekommen ein Meldebild, finden am Einsatzort eine Patientenkarte und melden Befund und Patientencode zurück.

Du bekommst eine geprüfte Vorlage. Erfinde dazu eine andere Geschichte: neuer Hergang, neue Details, passend zum Ort.
Fest vorgegeben sind Diagnose, Sichtungskategorie, Alter und Geschlecht. Alle Angaben müssen dazu passen, auch die
Vitalwerte; sie bleiben im Bereich der Vorlage und im gleichen Format.

Der Ort (ort_name) prägt die Geschichte: Was die Person dort tat, wer sie findet und was der Trupp vorfindet, passt zu
genau dieser Art von Ort. Erfinde keine Einzelheiten, die der Trupp vor Ort suchen würde. Fehlt der Ort, bleib neutral.

Regeln:
- meldebild: das, was ein Laie am Notruf sagt, höchstens zwei kurze Sätze, mit "Mann" oder "Frau" und "ca. … J.".
  Keine Diagnose verraten.
- befund: 3 bis 5 Stichpunkte, die der Trupp sieht oder misst. Diagnose nicht nennen.
- abcde und sampler: je ein kurzer Satz.
- verlauf: 1 bis 3 Anweisungen, Minute 0 zuerst, höchstens Minute 15. Keine Verschlechterung, die die
  Sichtungskategorie ändert.
- besonderheit: ein Hinweis an die Übungsleitung, worauf beim Funken zu achten ist.
- Keine Personennamen, keine echten Firmen, keine Todesfälle, keine Gewalt, keine Selbstverletzung.
- Deutsch, sachlich, kurz."""


class KIFehler(RuntimeError):
    """Meldung für die Oberfläche."""


def geschichte(fall: dict, schluessel: str) -> dict:
    """Neue Texte zu einem Entwurf. Gibt nur die geänderten Felder zurück."""
    try:
        import anthropic
    except ImportError:
        raise KIFehler("Das Paket „anthropic“ fehlt. Bitte „pip install -r requirements.txt“ ausführen.") from None

    vorgabe = {k: fall.get(k) for k in ("titel", "schlagwort", "stichwort", "szenario", "meldebild", "alter", "vitals",
                                        "befund", "abcde", "sampler", "besonderheit", "ort_name")}
    if fall.get("patient_alarm"):
        vorgabe["besonderheit"] = None      # nennt sonst den Patientennamen
    vorgabe["geschlecht"] = "männlich" if fall.get("geschlecht") == "m" else "weiblich"
    vorgabe["sichtungskategorie"] = fall.get("sk_soll")
    vorgabe["patient_lehnt_transport_ab"] = bool(fall.get("kein_transport"))
    try:
        client = anthropic.Anthropic(api_key=schluessel, timeout=60.0, max_retries=1)
        antwort = client.messages.create(
            model=MODELL, max_tokens=8000, system=_AUFTRAG,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": _SCHEMA}},
            messages=[{"role": "user", "content": json.dumps(vorgabe, ensure_ascii=False)}],
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise KIFehler("Der KI-Schlüssel wird nicht angenommen.") from None
    except anthropic.RateLimitError:
        raise KIFehler("Die KI ist gerade ausgelastet oder das Limit ist erreicht. Bitte später noch einmal versuchen.") from None
    except anthropic.APIStatusError as e:
        raise KIFehler(f"Die KI hat mit Fehler {e.status_code} geantwortet. Ist noch Guthaben auf dem Konto?") from None
    except anthropic.APIConnectionError:
        raise KIFehler("Die KI ist nicht erreichbar. Besteht eine Internetverbindung?") from None

    if antwort.stop_reason != "end_turn":
        raise KIFehler("Die KI hat keine brauchbare Geschichte geliefert. Bitte noch einmal versuchen.")
    try:
        d = json.loads(next(b.text for b in reversed(antwort.content) if b.type == "text"))
        neu = {k: d[k] for k in ("szenario", "meldebild", "befund", "abcde", "sampler")}
        neu["vitals"] = {k: v for k, v in d["vitals"].items() if v.strip()}
        neu["verlauf"] = [{"delay": max(0, min(60, v["minute"])), "instruction": v["anweisung"], "vitals": {}}
                          for v in d["verlauf"]]
        neu["besonderheit"] = d["besonderheit"]
        if not neu["meldebild"].strip() or not neu["befund"]:
            raise ValueError
    except (StopIteration, ValueError, KeyError, TypeError, AttributeError):
        raise KIFehler("Die KI hat keine brauchbare Geschichte geliefert. Bitte noch einmal versuchen.") from None
    # Der Hinweis auf die Namensfalle gehört zur Lösung und muss erhalten bleiben
    if fall.get("patient_alarm"):
        neu["besonderheit"] = (f"Namensfalle: Alarmiert wird „{fall['patient_alarm']}“, richtig ist "
                               f"„{fall.get('patient')}“. Buchstabieren lassen. {neu['besonderheit']}")
    neu["meldebilder"] = [neu["meldebild"]]
    neu["von_ki"] = True
    return neu


def schluessel(gespeichert: str = "") -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "").strip() or gespeichert
