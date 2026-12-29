"""Optional: Einsatzgeschichten von einer KI (Google Gemini oder Claude) schreiben lassen.

Welcher Anbieter gefragt wird, ergibt sich aus dem Schlüssel: Anthropic-Schlüssel beginnen mit „sk-ant-“.

Diagnose, SK, PZC, Alter und Geschlecht gibt die Vorlage vor, damit der Lösungsschlüssel stimmt.
Die KI schreibt nur Meldebild, Patientenkarte und Verlauf. Der Patientenname wird nicht übertragen.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

MODELL_CLAUDE = "claude-haiku-5-5"
MODELL_GEMINI = "gemini-3.5-flash-lite"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/"
WARTEN = (6, 20)          # Sekunden vor dem nächsten Versuch, wenn Google überlastet ist oder das Minutenlimit greift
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
- Lehnt der Patient den Transport ab, schreib das nur in besonderheit. Im Verlauf höchstens Ungeduld andeuten.
- besonderheit: ein Hinweis an die Übungsleitung, worauf beim Funken zu achten ist.
- Keine Personennamen, keine echten Firmen, keine Todesfälle, keine Gewalt, keine Selbstverletzung.
- Deutsch, sachlich, kurz."""


class KIFehler(RuntimeError):
    """Meldung für die Oberfläche."""


_UNBRAUCHBAR = "Die KI hat keine brauchbare Geschichte geliefert. Bitte noch einmal versuchen."
_KEIN_NETZ = "Die KI ist nicht erreichbar. Besteht eine Internetverbindung?"
_FALSCHER_SCHLUESSEL = "Der KI-Schlüssel wird nicht angenommen."
_LIMIT = "Die KI ist gerade ausgelastet oder das Limit ist erreicht. Bitte später noch einmal versuchen."


def _claude(frage: str, schluessel: str, modell: str) -> str:
    try:
        import anthropic
    except ImportError:
        raise KIFehler("Das Paket „anthropic“ fehlt. Bitte „pip install -r requirements.txt“ ausführen.") from None
    try:
        client = anthropic.Anthropic(api_key=schluessel, timeout=60.0, max_retries=1)
        antwort = client.messages.create(
            model=modell or MODELL_CLAUDE, max_tokens=8000, system=_AUFTRAG,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": _SCHEMA}},
            messages=[{"role": "user", "content": frage}],
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise KIFehler(_FALSCHER_SCHLUESSEL) from None
    except anthropic.RateLimitError:
        raise KIFehler(_LIMIT) from None
    except anthropic.APIStatusError as e:
        raise KIFehler(f"Die KI hat mit Fehler {e.status_code} geantwortet. Ist noch Guthaben auf dem Konto?") from None
    except anthropic.APIConnectionError:
        raise KIFehler(_KEIN_NETZ) from None
    if antwort.stop_reason != "end_turn":
        raise KIFehler(_UNBRAUCHBAR)
    return "".join(b.text for b in antwort.content if b.type == "text")


def _gemini(frage: str, schluessel: str, modell: str) -> str:
    modell = modell or MODELL_GEMINI
    if not re.fullmatch(r"[\w.-]+", modell):
        raise KIFehler("Der Name des KI-Modells ist ungültig.")
    req = urllib.request.Request(
        f"{GEMINI_URL}{modell}:generateContent",
        data=json.dumps({
            "systemInstruction": {"parts": [{"text": _AUFTRAG}]},
            "contents": [{"role": "user", "parts": [{"text": frage}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": _SCHEMA,
                                 "maxOutputTokens": 8000},
        }).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": schluessel})
    for pause in (*WARTEN, None):
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                antwort = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and pause is not None:
                time.sleep(pause)
                continue
            if e.code in (429, 503):
                raise KIFehler(_LIMIT) from None
            if e.code in (401, 403) or b"API_KEY_INVALID" in e.read():
                raise KIFehler(_FALSCHER_SCHLUESSEL) from None
            if e.code == 404:
                raise KIFehler(f"Google bietet das Modell „{modell}“ nicht an. In den Zugangsdaten unter „ki_modell“ "
                               "ein anderes eintragen.") from None
            raise KIFehler(f"Die KI hat mit Fehler {e.code} geantwortet.") from None
        except ValueError:
            raise KIFehler(_UNBRAUCHBAR) from None
        except OSError:                     # auch URLError und Zeitüberschreitung
            raise KIFehler(_KEIN_NETZ) from None
    try:
        kandidat = antwort["candidates"][0]
        if kandidat.get("finishReason") != "STOP":
            raise KIFehler(_UNBRAUCHBAR)
        return "".join(t.get("text", "") for t in kandidat["content"]["parts"] if not t.get("thought"))
    except (KeyError, IndexError, TypeError):   # z. B. Anfrage blockiert, keine Kandidaten
        raise KIFehler(_UNBRAUCHBAR) from None


def pruefe(schluessel: str) -> None:
    """Fragt nur die Modellliste ab, das kostet nichts. KIFehler, wenn der Schlüssel nicht funktioniert."""
    claude = schluessel.startswith("sk-ant-")
    if claude:
        url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/models?limit=1"
        kopf = {"x-api-key": schluessel, "anthropic-version": "2023-06-01"}
    else:
        url, kopf = GEMINI_URL.rstrip("/") + "?pageSize=1", {"x-goog-api-key": schluessel}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=kopf), timeout=20):
            pass
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403):
            raise KIFehler(_FALSCHER_SCHLUESSEL + " Bitte noch einmal kopieren. Ist er ganz neu, in einer Minute erneut versuchen.") from None
        if e.code == 429:
            raise KIFehler(_LIMIT) from None
        raise KIFehler(f"Die Prüfung ist mit Fehler {e.code} gescheitert. Bitte später noch einmal versuchen.") from None
    except OSError:
        raise KIFehler(_KEIN_NETZ) from None


def geschichte(fall: dict, schluessel: str, modell: str = "") -> dict:
    """Neue Texte zu einem Entwurf. Gibt nur die geänderten Felder zurück."""
    vorgabe = {k: fall.get(k) for k in ("titel", "schlagwort", "stichwort", "szenario", "meldebild", "alter", "vitals",
                                        "befund", "abcde", "sampler", "besonderheit", "ort_name")}
    if fall.get("patient_alarm"):
        vorgabe["besonderheit"] = None      # nennt sonst den Patientennamen
    vorgabe["geschlecht"] = "männlich" if fall.get("geschlecht") == "m" else "weiblich"
    vorgabe["sichtungskategorie"] = fall.get("sk_soll")
    vorgabe["patient_lehnt_transport_ab"] = bool(fall.get("kein_transport"))
    frage = json.dumps(vorgabe, ensure_ascii=False)
    text = (_claude if schluessel.startswith("sk-ant-") else _gemini)(frage, schluessel, modell)
    try:
        d = json.loads(text)
        neu = {k: d[k] for k in ("szenario", "meldebild", "befund", "abcde", "sampler")}
        neu["vitals"] = {k: v for k, v in d["vitals"].items() if v.strip()}
        neu["verlauf"] = [{"delay": max(0, min(60, v["minute"])), "instruction": v["anweisung"], "vitals": {}}
                          for v in d["verlauf"]]
        neu["besonderheit"] = d["besonderheit"]
        if not neu["meldebild"].strip() or not neu["befund"]:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise KIFehler(_UNBRAUCHBAR) from None
    # Der Hinweis auf die Namensfalle gehört zur Lösung und muss erhalten bleiben
    if fall.get("patient_alarm"):
        neu["besonderheit"] = (f"Namensfalle: Alarmiert wird „{fall['patient_alarm']}“, richtig ist "
                               f"„{fall.get('patient')}“. Buchstabieren lassen. {neu['besonderheit']}")
    neu["meldebilder"] = [neu["meldebild"]]
    neu["von_ki"] = True
    return neu


def schluessel(gespeichert: str = "") -> str:
    return (os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("ANTHROPIC_API_KEY", "").strip()
            or str(gespeichert or "").strip())
