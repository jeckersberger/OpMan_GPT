# OpMan GPT – Übungs- und Einsatzleitstand

Webbasiertes Einsatzleit- und Übungssystem für den Sanitätsdienst.
Läuft lokal im LAN – kein Cloud-Dienst, keine externen Abhängigkeiten im Betrieb.

---

## Installation unter Windows

`OpMan-Setup-<Version>.exe` von der [Releases-Seite](https://github.com/jeckersberger/OpMan_GPT/releases) laden und dem
Assistenten folgen. Python ist enthalten, Admin-Rechte sind nicht nötig. Die Anleitung öffnet sich am Ende und liegt im
Startmenü unter „OpMan“. Updates meldet OpMan in der Leitstelle.

Neue Version veröffentlichen: Nummer in `VERSION` erhöhen, `windows/Neu.md` anpassen und auf `main` bringen. Dann auf GitHub
unter **Actions → Windows-Setup → Run workflow** starten. GitHub baut das Setup, prüft es unter Windows und stellt es online.

## Schnellstart ohne Setup

```bash
pip install -r requirements.txt
python app.py
```

Aufruf im Browser: `http://<Server-IP>:5000`
Für iOS/Android (HTTPS erforderlich): Zertifikat unter `http://<IP>:5000/cert` installieren, dann `https://...` aufrufen.

---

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

Ein neuer Schlüssel braucht manchmal eine Minute. Ohne Abrechnungskonto ist die Nutzung kostenlos, aber begrenzt. Für Programme, die Nutzern in der EU angeboten werden, verlangt Google
laut seinen [Bedingungen](https://ai.google.dev/gemini-api/terms) ein Projekt mit Abrechnungskonto. Ein Schlüssel von
Anthropic (`https://platform.claude.com`) funktioniert auch, OpMan erkennt den Anbieter selbst.

Danach beim Erstellen einer Übung „Geschichten von einer KI schreiben lassen“ ankreuzen.

Übertragen werden Vorlage, Alter, Geschlecht und Ortsname des erfundenen Falls, keine Daten der Teilnehmer.
Die Texte vor der Übung fachlich gegenlesen.

**Update von einer älteren Version:** Der frühere Standard-Login und die Standard-PIN gelten nicht mehr. Alle Geräte
müssen sich neu anmelden. Den what3words-Key einmal eintragen und die EVT-App auf den Handys einmal öffnen, damit
Push-Nachrichten wieder ankommen.

---

## Funktionsübersicht

### Leitstellenansicht (`/`)

Die Hauptoberfläche für den Übungsleiter / Einsatzleiter.

#### Trupps (links)
- Trupps anlegen mit Name, Rufname, Farbe, Funkstatus (FMS 0–9), Verfügbarkeit, Funkgruppe
- Funkstatus direkt ändern (Dropdown)
- Position per Karteklick übernehmen oder manuell eingeben
- „auf Karte" springt zur Trupp-Position (behält aktuellen Zoomlevel)
- Trupp löschen

#### Einsätze (rechts)
- Einsätze anlegen mit Titel, Beschreibung, Priorität 1–5, Position
- Statusfarbe: Rot = kein Trupp, Gelb = zugewiesen, Grün = vor Ort/Transport
- Einsatzstatus ändern (offen → zugewiesen → in Arbeit → abgeschlossen)
- „auf Karte" springt zur Einsatzposition
- Einsatz löschen

#### Schnellkoordination (Mitte)
- Trupp (links) + Einsatz (rechts) auswählen → zuweisen
- Zuweisung aufheben
- Nur verfügbare Trupps (S1/S2, Verfügbarkeit = verfügbar) sind disponierbar

#### Karte
- OpenStreetMap mit Leaflet.js
- Trupp-Marker (farbige Kreise) und Einsatz-Marker (farbige Pins)
- Übungslayer mit P1–P6 Positionen + Verbindungslinien + Laufzeitschätzung
- Klick auf Karte → Koordinaten für Formularfelder übernehmen

#### Sprechwunsch-Panel
- Erscheint automatisch (fly-in, unten rechts) wenn ein Trupp S0 oder S5 meldet
- Zeigt: Rufname, Name, **Funkgruppe (📻 Regelfunk / 🏥 Bettenkanal)**, Uhrzeit, S0/S5-Badge
- Quittieren-Button setzt den Trupp zurück auf den vorherigen Funkstatus
- Akustische Warnung: S0 = 3 aufsteigende Töne, S5 = 2 kurze Töne

---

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
werden nur gedruckt, wenn du es dort ankreuzt. Die Dateien `FINAL_*.pdf` gehören zur ursprünglichen Übung in
Feucht (P1–P6, Stand Februar 2026) und ändern sich nicht mit.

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

---

### Mobile EVT-App (`/evt`)

Optimiert für Smartphones im Hochformat.

- **Trupp-Auswahl**: Welcher EVT verwendet dieses Gerät
- **FMS-Buttons**: 3×3 Grid + S0-Vollzeile, farbkodiert
  - Grün: S1/S2 (frei), Gelb: S3 (auf Anfahrt), Blau: S4 (vor Ort)
  - Orange: S7/S8 (Transport/Ziel), Rot: S0/S5 (Sprechwunsch)
- **Alarm-Overlay**: Bei neuem Einsatz erscheint Overlay mit Falldetails, Ton und Vibration
- **Alarmton (WAV)**: Pre-rendered WAV-Blobs (kein Web Audio API) – funktioniert zuverlässig auf iOS/Android
- **Aktivierungs-Overlay**: Beim Seitenreload mit gespeichertem EVT erscheint „Tippe zum Starten" – sichert Audio-Freischaltung vor dem ersten Alarm
- **Alarm-Persistenz**: Quittierte Alarme werden in localStorage gespeichert, kein erneutes Overlay nach Seitenreload
- **Web Push Notifications**: Alarm-Benachrichtigungen auch bei geschlossenem Browser (PWA + Service Worker)
- **GPS-Tracking**: Position wird automatisch an den Server gesendet (alle ~10 Sek. oder ab 5m Bewegung)
- **Funkgruppen-Wechsel**: Umschalten zwischen Regelfunk und Bettenkanal
- **Fallkarte**: Zeigt den zugewiesenen Fall mit Schlagwort, Patient, w3w-Adresse, Zeitstempel
- **PWA-installierbar**: Kann auf dem Homescreen installiert werden (manifest.json)

---

### Funkprotokoll (`/protokoll`)

- Chronologisches Protokoll aller Funksprüche und Statusmeldungen
- Auto-Logging bei jedem Funkstatuswechsel
- Filter nach Fall (P1–P6)
- Manuelle Einträge möglich
- Einträge löschen

---

### Übungssystem

#### Vordefinierte Fälle P1–P6

| Fall | Schlagwort | Patient | Besonderheit |
|------|------------|---------|--------------|
| P1 | VU (schwer) – Radfahrer vs. PKW | Lennart Voigt, 27m | ABCD, RD + Polizei |
| P2 | Sturz Skateboard – Handgelenk | Elzbieta Szczepaniak, 19w | Namensfalle im Meldezettel |
| P3 | Atemnot – COPD-Exazerbation | Hakan Yilmaz, 62m | Adressfalle (falsche Einsatzadresse) |
| P4 | VU (leicht) – Auffahrunfall | Kevin Schäfer, 31m | Patient verweigert Transport |
| P5 | Schlaganfall – neurol. Ausfall | Jürgen Krämer, 72m | Stroke-Unit, Antikoagulation |
| P6 | Brustschmerz – V.a. ACS | Sabine Lutz, 56w | ASS-Allergie, Klinikwahl |

Alle Fälle haben eingebettete GPS-Koordinaten (Raum Feucht, Bayern) – keine Internet-Verbindung für die Kartendarstellung nötig.

#### Falldokumentation
- Zeitstempel: Alarmzeit, S3, S4, S7, S8
- Gemeldete Werte: PZC (6-stellig, kommagetrennte Soll-Werte)
- ABCD-Schema: Bewertung A/B/C/D mit 1–4 Skala (nur bei SK1, d.h. PZC 6. Stelle = 1)
- Zielklinik, Freitextnotizen
- Abschluss-Tracking pro EVT
- Abgeschlossene Fälle sind nicht mehr alarmierbar

#### Nachbesprechung & Auswertung
- PZC-Vergleich (Soll vs. Ist, kommagetrennt)
- ABCD-Schema-Bewertung (grün = genau richtig, gelb = knapp daneben, rot = falsch)
- Bewertung pro EVT-Team

#### Mehrfach-EVT-Betrieb
- Konfigurierbar: 1–6 EVT-Teams
- Derselbe Fall wird für jedes EVT separat abgearbeitet
- Globaler Abschluss wenn alle konfigurierten EVTs den Fall beendet haben

#### Import
- „Übungsfälle als Einsätze importieren" legt P1–P6 direkt als Einsätze mit Koordinaten an

---

## Technik

| Komponente | Technologie |
|------------|-------------|
| Backend | Python 3 / Flask 3 |
| Datenbank | SQLite via SQLAlchemy |
| Frontend | Vanilla JS (ES6+), CSS3 |
| Karte | Leaflet.js 1.9.4 + OpenStreetMap |
| Audio | Pre-rendered WAV-Blobs via `<audio>` Element |
| Push | Web Push API + Service Worker (pywebpush/VAPID) |
| GPS | Geolocation API (Browser) |
| HTTPS | Selbstsigniertes Zertifikat (optional, für Push/GPS Pflicht) |

Alle Daten bleiben lokal. Keine externen Dienste außer OpenStreetMap-Kartenkacheln.

---

## Datenbankmodelle

- **Team** – Name, Rufname, Farbe, Funkstatus, Verfügbarkeit, Funkgruppe, Position
- **Mission** – Titel, Beschreibung, Priorität, Status, Position
- **Assignment** – Trupp ↔ Einsatz Zuweisung
- **CaseDoc** – Falldokumentation (Zeitstempel, PZC, ABCD, Notizen, Abschluss)
- **RadioLogEntry** – Funkprotokolleinträge
- **ExerciseConfig** – EVT-Anzahl Konfiguration
- **PushSubscription** – Web-Push-Abonnements pro EVT-Gerät

---

## Offene Aufgaben

Siehe [TODO.md](TODO.md).

