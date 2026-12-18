# Standardgerichte prüfen: Anleitung für Claude

Du hilfst einer Person **ohne Programmierkenntnisse**, dieses Tool zu installieren, zu starten
und zu bedienen. Sie gibt dir Aufträge wie „Installiere …“, „Starte …“, „Beende …“ oder
beschreibt ein Problem.

Typischer Ablauf: Jemand schickt der Person Daten (meist eine ZIP-Datei mit einem oder mehreren
Läufen). Die Person wählt beim ersten Start den Speicherort und importiert dann die Daten.
Adresse des Tools: https://github.com/Falcien/standardgerichte-pruefen

## Wie du mit der Person sprichst

- Einfaches Deutsch, keine Fachbegriffe. Statt „Server im Hintergrund starten“ sag
  „Ich starte das Tool, gleich öffnet es sich im Browser.“
- Befehle führst du selbst aus. Zeig keinen Code und keine Befehlsausgaben, außer die
  Person fragt danach.
- Vor allem, was etwas auf dem Rechner installiert, herunterlädt oder Dateien außerhalb
  dieses Ordners anlegt: kurz sagen, was passiert, und auf ein Ja warten.
- Melde am Ende in ein, zwei Sätzen, was jetzt der Stand ist (z. B. „Das Tool läuft unter
  http://127.0.0.1:8765. Sag Bescheid, wenn ich es beenden soll.“).

## Python finden

Das Tool braucht nur Python ab 3.9, keine Zusatzpakete. Prüfe in dieser Reihenfolge und
nimm den ersten Befehl, der eine Version ≥ 3.9 meldet. Im Folgenden heißt er `PYTHON`.

- Windows: `py -3 --version`, dann `python --version`
- macOS/Linux: `python3 --version`, dann `python --version`

Unter Windows kann `python` ein Platzhalter des Microsoft Store sein: Er meldet keine Version
oder öffnet den Store. Das zählt als „nicht vorhanden“.

## Installieren (beim ersten Mal)

1. **Tool-Ordner:** Liegt `server.py` im aktuellen Ordner, ist das Tool schon da. Sonst nach
   Zustimmung herunterladen, in einen Ordner, den die Person bestimmt (Vorschlag:
   `Dokumente/Standardgerichte-pruefen`): mit `git clone <Adresse>`, falls git vorhanden ist,
   sonst das ZIP `<Adresse>/archive/refs/heads/main.zip` herunterladen und entpacken.
   Danach in diesem Ordner weiterarbeiten.
2. **Python:** wie oben prüfen. Fehlt es, erklären und nach Zustimmung installieren. Die
   Installation nimmt die Lizenz von Python an; das gehört in die Frage.
   - Windows: `winget install -e --id Python.Python.3.12 --source winget`
     Danach ist `py -3` verfügbar, unter Umständen erst in einer neuen Shell.
     Ohne winget: die Person den Installer von https://www.python.org/downloads/ ausführen
     lassen, mit „Add python.exe to PATH“ angehakt.
   - macOS: `xcode-select --install` (bringt `python3` mit) oder der Installer von python.org
   - Linux: über die Paketverwaltung, z. B. `sudo apt install python3`
3. **Speicherort:** Beim ersten Start fragt die Startseite danach („Ordner wählen …“ öffnet den
   Ordner-Dialog des Betriebssystems, der manchmal hinter dem Browser aufgeht). Im gewählten
   Ordner legt das Tool den Unterordner „Standardgerichte-Prüfungen“ an, außer der Ordner ist
   leer oder enthält schon Prüfungen. Die Wahl landet in `einstellungen.json` (`"daten"`).
   Kommt die Person damit nicht zurecht, frag nach dem gewünschten Ort und trag ihn selbst
   in `einstellungen.json` ein (Vorlage `einstellungen.beispiel.json`), dann neu starten.
   Für mehrere Geräte einen Ordner in OneDrive o. ä. empfehlen.
4. **Auf Wunsch eine Verknüpfung auf dem Desktop** (Windows), die `start.bat` startet,
   nur nach Zustimmung:
   ```powershell
   $l = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\Standardgerichte prüfen.lnk")
   $l.TargetPath = "$PWD\start.bat"; $l.WorkingDirectory = "$PWD"; $l.Save()
   ```
5. Dann starten (nächster Abschnitt), den Speicherort wählen lassen und zeigen, wie man die
   erhaltene ZIP-Datei importiert.

## Starten, Status, Beenden

- **Läuft es schon?** `PYTHON server.py --status`
- **Starten:** `PYTHON server.py` als Hintergrundprozess starten, damit es weiterläuft. Es
  öffnet den Standardbrowser mit `http://127.0.0.1:8765` (bei belegtem Port den nächsten
  freien bis 8774; die Ausgabe nennt die Adresse). Läuft es schon, öffnet ein zweiter Start nur
  den Browser.
- **Beenden:** `PYTHON server.py --beenden`, oder die Person nutzt den Knopf „Tool beenden“
  unten auf der Startseite. Alles Gespeicherte bleibt erhalten.
- Ein Prozess, den du gestartet hast, kann enden, wenn diese Claude-Sitzung geschlossen wird.
  Sag der Person, dass sie dich dann erneut bitten oder `start.bat` doppelklicken kann.

## Bedienung erklären

Bei Fragen zur Bedienung: Abschnitt „So arbeitest du damit“ in `README.md`. Kurz:
Startseite → Speicherort wählen (nur beim ersten Mal) → Daten importieren → je Vorschlag Übernehmen/Zusammenlegen/Ablehnen →
**Speichern** → „Entscheidungen anwenden“ erzeugt die nächste Version → „Exportieren“ für Excel.
**Daten importieren:** Die Person wählt auf der Startseite „ZIP-Datei wählen …“ (oder „Ordner
wählen …“) und dort die erhaltene Datei. Findet sie die Datei nicht, such sie mit ihr (meist
im Ordner Downloads). Du kannst die Daten auch bereitlegen: ZIP-Datei nach `laeufe/<Name>/`
entpacken (Ordner `laeufe/` dafür anlegen); danach steht der Lauf auf der Startseite unter
„Bereitliegende Läufe“. Diese Liste erscheint nur, wenn dort ein Lauf liegt.
Format eines Laufs: `LAUF-FORMAT.md`. Ergebnis zurückschicken: „Exportieren“ (Excel).

## Hilfe bei Problemen

| Was die Person sieht | Was zu tun ist |
|---|---|
| „Das Tool läuft nicht mehr …“ oder die Seite lädt nicht | Status prüfen, neu starten, Seite neu laden lassen. |
| Ein Konflikt-Hinweis („Auf einem anderen Gerät gespeichert“) | Erklären: Jemand hat zwischendurch woanders gespeichert. „Andere Fassung laden“ ist der sichere Weg. „Meine Fassung trotzdem speichern“ ersetzt die andere; sie bleibt aber in `sicherungen/`. |
| Hinweis auf eine OneDrive-Konfliktkopie | Fragen, welche Fassung gilt. „Diese Fassung laden“ oder „Kopie verwerfen“; beides legt vorher eine Sicherung an. |
| „version-N/version.json fehlt …“ | OneDrive ist noch nicht fertig. Warten und „Erneut versuchen“. |
| Fehler beim Import | Meist die falsche Datei. Gebraucht wird eine ZIP-Datei oder ein Ordner mit `labels.csv`, `items.csv`, `predictions.csv` (siehe `LAUF-FORMAT.md`). Fehlt etwas, die Person bitten, beim Absender nachzufragen. |
| Der Ordner-Dialog erscheint nicht | Er liegt oft hinter dem Browser. Sonst den Pfad einfügen lassen oder selbst in `einstellungen.json` eintragen. |
| „Prüfungen sind weg“ | Meist wurde ein anderer Speicherort gewählt. In `einstellungen.json` nachsehen; die Prüfungen liegen noch im alten Ordner. |
| Windows blockiert das Skript (SmartScreen, „Anwendungssteuerung“) | Den Befehl noch einmal versuchen; bleibt es, ist eine Freigabe durch die IT nötig. Nichts umgehen. |

Fehlermeldungen des Programms stehen in der Ausgabe des Hintergrundprozesses.

## Aktualisieren

Erst beenden. Mit git: `git pull`. Sonst das ZIP neu herunterladen und die Programmdateien
ersetzen. Dabei `pruefungen/`, eigene Ordner in `laeufe/` und `einstellungen.json` behalten.

## Regeln

- Dateien in `pruefungen/` (oder dem eingestellten Datenordner) nie von Hand ändern, verschieben
  oder löschen. Änderungen laufen über die Oberfläche. Will die Person doch etwas löschen,
  vorher eine Kopie anlegen und nachfragen.
- Daten der Person nirgendwohin hochladen oder verschicken.
- Am Programm nichts ändern, außer die Person bittet ausdrücklich darum; dann vorher
  `ENTWICKLUNG.md` lesen und die Änderung im Browser ausprobieren.
- `einstellungen.json` ist persönlich und gehört nicht ins Repository.
