# OpMan

Leitstelle für Funkübungen im Sanitätsdienst. Die Übungsleitung alarmiert Trupps, die Trupps melden ihren Status am Handy
und arbeiten Patientenkarten an echten Orten ab. OpMan läuft auf einem normalen PC, ein Mietserver ist nicht nötig.

**Nur für Übungen**, nicht für echte Einsätze. Medizinische Inhalte vor jeder Übung fachlich gegenlesen.

- **Übung in wenigen Klicks:** Startpunkt und Umkreis wählen, OpMan schlägt Einsätze an passenden Orten vor
- **Leitstelle:** Karte mit Trupps und Einsätzen, Alarmierung, Funkstatus, Sprechwunsch, Funkprotokoll
- **Handy-Seite für Trupps:** Alarm mit Ton, Statustasten, GPS-Position, ohne App-Store
- **Unterlagen zum Drucken:** Übungsleitung, Teilnehmer und Patientenkarten
- **Auswertung:** Zeiten, PZC und ABCD im Vergleich zur Lösung
- **Für jede Bereitschaft:** eigener Name, eigene Zugangsdaten, eigene Daten auf dem eigenen PC

## Installation unter Windows

1. `OpMan-Setup-<Version>.exe` von der [Releases-Seite](https://github.com/jeckersberger/OpMan_GPT/releases) laden und starten.
2. Windows warnt, weil das Setup nicht signiert ist: „Weitere Informationen“, dann „Trotzdem ausführen“.
3. Dem Assistenten folgen. Python ist enthalten, Admin-Rechte sind nicht nötig.

Die Anleitung öffnet sich am Ende und liegt im Startmenü unter „OpMan“. Neue Versionen meldet OpMan in der Leitstelle.

## Start ohne Setup (Mac, Linux, Entwicklung)

```bash
pip install -r requirements.txt
```

```bash
python app.py
```

Dann `https://localhost:5000` öffnen und die Zertifikatswarnung bestätigen. Handys im selben WLAN öffnen
`http://<IP des PCs>:5080/evt` und werden durch die Einrichtung geführt.

Für Docker, einen eigenen Server oder einen Raspberry Pi siehe [docs/Server.md](docs/Server.md).

## Zugangsdaten

Im Repository stehen keine Zugangsdaten. Beim ersten Start legt OpMan `instance/zugangsdaten.json` an:

| Eintrag | Bedeutung | Umgebungsvariable (hat Vorrang) |
|---|---|---|
| `site_user`, `site_pass` | Login zur App, auch für die Teilnehmer | `SITE_USER`, `SITE_PASS` |
| `admin_pin` | PIN für die Leitstelle (4 Ziffern) | `ADMIN_PIN` |
| `w3w_api_key` | eigener what3words-Key (optional) | `W3W_API_KEY` |
| `ki_api_key` | eigener Schlüssel für KI-Geschichten, Google Gemini oder Anthropic (optional) | `GEMINI_API_KEY` oder `ANTHROPIC_API_KEY` |
| `ki_modell` | anderes KI-Modell als das voreingestellte (optional) | `KI_MODELL` |

Passwort und PIN werden zufällig erzeugt. Nach Änderungen OpMan neu starten. Die PIN aus der Datei gilt nur
für neue Installationen und als Ersatz der alten Standard-PIN; später lässt sie sich über `ADMIN_PIN` ändern.
Ohne what3words-Key bekommen die Trupps Kartenlinks.

Der Schlüssel für Push-Nachrichten wird je Installation in `instance/vapid_keys.json` erzeugt.

**Update von einer älteren Version:** Der frühere Standard-Login und die Standard-PIN gelten nicht mehr. Alle Geräte
müssen sich neu anmelden. Den what3words-Key einmal eintragen und die EVT-App auf den Handys einmal öffnen, damit
Push-Nachrichten wieder ankommen. Wer bisher `python run.py` benutzt hat, startet jetzt mit `python app.py`.

## Funktionen

### Übung erstellen (`/generator`)

Schlägt eine komplette Übung vor, die danach nur noch angepasst werden muss.

1. Startpunkt auf der Karte setzen, Umkreis (200 m bis 5 km) und Anzahl der Einsätze wählen.
2. „Einsätze vorschlagen“: OpMan sucht passende Orte in OpenStreetMap (Spielplatz, Bushaltestelle,
   Supermarkt …) und füllt Schlagwort, Stichwort, Meldebild, Patient, Vitalwerte, ABCDE, SAMPLER und Verlauf aus.
   Die Einsätze sind als Rundweg ab dem Startpunkt nummeriert.
3. Einsätze auf der Karte verschieben, Texte ändern, Ort, Meldebild oder Patient neu vorschlagen lassen.
4. „Übernehmen“ speichert die Fälle. In der Leitstelle lassen sie sich über „Einsätze verschieben“ weiter umsetzen.

Die Ortssuche braucht Internet. Ohne Verbindung liegen die Einsätze an zufälligen Punkten im Umkreis (gelb markiert)
und müssen von Hand an eine zugängliche Stelle gezogen werden. Ist what3words nicht erreichbar, bekommen die Trupps
einen Kartenlink.

Die Vorlagen stehen in `fallgenerator.py`. **Medizinische Inhalte vor der Übung fachlich gegenlesen.**

### Unterlagen drucken (`/unterlagen/leitung`, `/unterlagen/teilnehmer`, `/patientenkarten`)

In der Leitstelle unter „Übung“: Alarmtexte mit Lösungsschlüssel, Teilnehmerblätter je Trupp und Patientenkarten.
Sie enthalten immer die gerade aktiven Fälle. Auf den Patientenkarten steht auch der Verlauf; die Lösungsblätter
werden nur gedruckt, wenn du es dort ankreuzt. Die Unterlagen der ursprünglichen Übung in Feucht
liegen in `docs/uebung-feucht-2026/` und ändern sich nicht mit.

### Internetzugang ohne Mietserver

Damit die Trupps OpMan draußen über Mobilfunk erreichen, öffnet der Laptop selbst einen Tunnel. Eine eigene Website,
ein Mietserver oder ein Konto ist nicht nötig.

1. Einmalig `cloudflared` installieren. Windows: `winget install --id Cloudflare.cloudflared`, Mac:
   `brew install cloudflared`, Linux: Paket von <https://github.com/cloudflare/cloudflared/releases>.
2. In der Leitstelle oben auf die Adresse (📡) klicken und „Internetzugang starten“.
3. Erst danach QR-Codes oder Teilnehmerunterlagen drucken. Die Adresse ist bei jedem Start neu.

Der Laptop braucht während der Übung Strom und Internet. „Internetzugang beenden“ schaltet den Zugang sofort ab.
Cloudflare bietet diese Tunnel kostenlos und ohne Verfügbarkeitszusage an, also vorher testen und die
gedruckten Unterlagen als Ersatz mitnehmen.

**Schutz der GPS-Daten:** Ohne Passwort ist nichts abrufbar. Positionen der Trupps sieht nur, wer zusätzlich die PIN der
Leitstelle hat. Nach 10 falschen Versuchen ist der Absender 10 Minuten gesperrt. Die Daten laufen
verschlüsselt über Cloudflare, der Anbieter kann sie dort technisch einsehen. Nach der Übung „Übung zurücksetzen“ benutzen.

### Einstellungen für die eigene Bereitschaft (`/einstellungen`)

Name der Bereitschaft, Funkrufname der Führungsstelle, Träger für die Datenschutzerklärung und die
RMI-Codes der Vorlagen. Der PZC-Sollwert (Patientenzuweisungscode aus IVENA) ergibt sich aus RMI + Alter + Sichtungskategorie. Bei mehreren Vorlagen
ist der RMI als „noch prüfen“ markiert; bitte mit der IVENA-Liste des eigenen Rettungsdienstbereichs abgleichen.

Bei selbst geschriebenen Fällen schlägt OpMan RMI, SK und PZC aus Schlagwort, Meldebild, Szenario und Befund vor
(feste Stichwortregeln in `fallgenerator.py`). Der Vorschlag muss kontrolliert werden.

### Geschichten von einer KI (optional)

Ohne Schlüssel nutzt OpMan 15 eingebaute Vorlagen. Mit Schlüssel schreibt eine KI zu jedem Einsatz eine
eigene Geschichte mit Patientenkarte und Verlauf. Diagnose, SK und PZC bleiben aus der Vorlage.

Beim Öffnen der Leitstelle fragt OpMan einmal nach dem Schlüssel. „Ohne KI weiter“ überspringt das; später geht es
unter **Einstellungen → KI-Geschichten**.

**So bekommst du einen Schlüssel von Google:**

1. `https://aistudio.google.com/apikey` öffnen und mit einem Google-Konto anmelden.
2. Beim ersten Mal die Nutzungsbedingungen lesen und bestätigen.
3. „API-Schlüssel erstellen“ (Create API key) wählen. Fragt Google nach einem Projekt, ein neues anlegen.
4. Den Schlüssel kopieren und in OpMan einfügen. OpMan prüft ihn und speichert ihn in `instance/zugangsdaten.json`.

Ein neuer Schlüssel braucht manchmal eine Minute. Ohne Abrechnungskonto ist die Nutzung kostenlos, aber begrenzt.
Für Programme, die Nutzern in der EU angeboten werden, verlangt Google laut seinen [Bedingungen](https://ai.google.dev/gemini-api/terms) ein Projekt mit Abrechnungskonto. Ein Schlüssel von
Anthropic (`https://platform.claude.com`) funktioniert auch, OpMan erkennt den Anbieter selbst.

Danach beim Erstellen einer Übung „Geschichten von einer KI schreiben lassen“ ankreuzen.

Übertragen werden Vorlage, Alter, Geschlecht und Ortsname des erfundenen Falls, keine Daten der Teilnehmer.
Die Texte vor der Übung fachlich gegenlesen.

### Seiten

| Seite | Wofür |
|---|---|
| `/` | Leitstelle, mit PIN |
| `/generator` | Übung erstellen |
| `/protokoll` | Funkprotokoll und Falldokumentation, Export als CSV und PDF |
| `/auswertung` | Nachbesprechung |
| `/beobachter` | Karte nur zum Ansehen, Einsätze erscheinen erst nach der Alarmierung |
| `/evt` | Handy-Seite der Trupps |

Beim ersten Start sind sechs Beispielfälle (P1–P6) aus dem Raum Feucht angelegt.

## Technik

Python mit Flask, SQLite, Leaflet und einfaches JavaScript ohne Build-Schritt. Alle Daten liegen in `instance/` auf dem
eigenen Rechner. Externe Dienste: OpenStreetMap und weitere Kartenanbieter, die Push-Dienste der Handy-Browser und, nur wenn eingerichtet,
what3words, Cloudflare und die KI.

Tests, jeweils einzeln im Ordner `tests`:

```bash
python -m unittest test_generator
```

**Neue Version veröffentlichen:** Nummer in `VERSION` erhöhen, `windows/Neu.md` anpassen und auf `main` bringen. Dann auf GitHub
**Actions → Windows-Setup → Run workflow** starten. GitHub baut das Setup, prüft es unter Windows und stellt es online.

Offene Punkte stehen in [docs/Offen.md](docs/Offen.md).
