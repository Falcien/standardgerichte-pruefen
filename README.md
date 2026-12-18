# Standardgerichte prüfen

Ein kleines Werkzeug, um Vorschläge für neue **Standardgerichte** zu prüfen. Ein Sprachmodell
hat Mensagerichte bekannten Standardgerichten zugeordnet und dort, wo keines passte, neue
vorgeschlagen. Hier entscheidest du für jeden Vorschlag:

- **Übernehmen**, **Zusammenlegen** mit einem bestehenden Standardgericht oder **Ablehnen**
- Namen ändern, Ernährungsform und Zutaten festlegen, Notizen schreiben
- „Entscheidungen anwenden“ erzeugt daraus eine neue **Version**. Ältere Versionen bleiben
  erhalten, und jede Änderung ist nachvollziehbar.
- Das Ergebnis lässt sich als **Excel-Datei** exportieren.

Das Tool läuft im Browser, aber **nur auf deinem Rechner**: Es braucht kein Internet und
schickt keine Daten weg. Deine Prüfungen sind normale Dateien in einem Ordner, den du selbst
wählst. Liegt er in OneDrive oder einem ähnlichen Dienst, hast du sie auf allen Geräten.

## Schnellstart mit Claude (ohne Programmierkenntnisse)

1. Die Claude-App installieren (<https://claude.ai/download>), anmelden und den Bereich **Code**
   öffnen.
2. Einen Ordner wählen, in den das Tool soll (zum Beispiel „Dokumente“), und Claude schreiben:

   > Installiere das Tool „Standardgerichte prüfen“ von https://github.com/Falcien/standardgerichte-pruefen und starte es.

   Claude lädt das Tool herunter, prüft, ob Python vorhanden ist, und fragt dich, bevor es
   etwas installiert. Danach öffnet sich das Tool im Browser.
3. **Beim ersten Start** fragt das Tool, wo deine Prüfungen gespeichert werden sollen.
   Klicke auf „Ordner wählen …“ und such dir einen Ordner aus.
4. **Daten importieren:** Klicke auf „ZIP-Datei wählen …“ und wähle die Datei, die du
   bekommen hast (z. B. aus deinen Downloads). Die Prüfung öffnet sich sofort.
5. **Beim nächsten Mal** Claude im Ordner des Tools öffnen und schreiben:
   „Starte Standardgerichte prüfen“. Zum Schluss: „Beende Standardgerichte prüfen“.

Claude liest dafür die Datei `CLAUDE.md` in diesem Ordner. Dort steht, wie es das Tool
installiert, startet, beendet und bei Problemen hilft.

## Ohne Claude

1. Python 3.9 oder neuer installieren: <https://www.python.org/downloads/>
   (unter Windows im Installer „Add python.exe to PATH“ anhaken).
2. Diesen Ordner herunterladen (auf GitHub: „Code“ → „Download ZIP“) und entpacken.
3. **Windows:** `start.bat` doppelklicken. **macOS/Linux:** im Terminal `sh start.sh`.
   Das schwarze Fenster offen lassen, solange du arbeitest; schließen beendet das Tool.

Der Browser öffnet sich mit `http://127.0.0.1:8765`.

## So arbeitest du damit

1. **Startseite:** zeigt deine Prüfungen. Unter „Daten importieren“ holst du neue Daten
   herein (ZIP-Datei oder Ordner). Eine ZIP-Datei darf auch mehrere Läufe enthalten; dann
   entsteht für jeden eine Prüfung. Zum Ausprobieren gibt es unter „Bereitliegende Läufe“
   einen **Beispiel-Lauf** mit erfundenen Gerichten.
2. **Standardgerichte:** Für jeden Vorschlag eine Entscheidung wählen. Mit dem Pfeil links
   klappst du eine Zeile auf und siehst die zugeordneten Mensagerichte, die Begründung des
   Modells, ähnliche Standardgerichte (ein Klick legt zusammen) und die Eigenschaften.
   In den Namen klicken benennt um. Ein Stiftsymbol zeigt, was du geändert hast.
3. **Speichern** (Strg+S) nicht vergessen. Oben steht immer, ob alles gespeichert ist.
4. **Entscheidungen anwenden:** erstellt die nächste Version mit dem Ergebnis.
5. **Änderungen:** alle Änderungen untereinander, nach Versionen gruppiert.
6. **Versionen:** die Ordner und Dateien der Prüfung; ältere Versionen lassen sich ansehen.
7. **Exportieren:** Excel-Datei der geöffneten Version, zum Beispiel zum Zurückschicken.
8. **Speicherort** ändern oder im Explorer anzeigen: unten auf der Startseite.
9. **Tool beenden:** Knopf ganz unten auf der Startseite.

## Daten verschicken (für die Person, die auswertet)

Jede Auswertung liegt in einem eigenen Ordner (ein **Lauf**) mit mindestens `labels.csv`,
`items.csv` und `predictions.csv`. So gibst du ihn weiter:

1. Den Ordner des Laufs als ZIP packen (Windows: Rechtsklick → „Senden an“ →
   „ZIP-komprimierter Ordner“; macOS: Rechtsklick → „Komprimieren“). Mehrere Läufe dürfen in
   eine ZIP-Datei.
2. Die ZIP-Datei verschicken (Mail, OneDrive-Link …).
3. Die Empfängerin importiert sie auf der Startseite mit „ZIP-Datei wählen …“.

Zurück kommt das Ergebnis am einfachsten als Excel-Datei („Exportieren“). Wer den ganzen Stand
braucht, bekommt den Ordner der Prüfung aus dem Speicherort. Welche Dateien ein Lauf genau
enthält, steht in [LAUF-FORMAT.md](LAUF-FORMAT.md).

## Mehrere Geräte

Gedacht ist, dass immer nur an einem Gerät gearbeitet wird. Passiert es doch einmal
gleichzeitig, geht nichts verloren: Das Tool meldet einen Konflikt, statt etwas zu
überschreiben, zeigt an, wenn die Prüfung auf einem anderen Gerät offen ist, und erkennt
Konfliktkopien von OneDrive. Ältere Fassungen liegen immer im Unterordner `sicherungen/`.
Auf jedem Gerät beim ersten Start denselben (synchronisierten) Ordner wählen.

## Weitere Unterlagen

- [LAUF-FORMAT.md](LAUF-FORMAT.md): welche Dateien ein Lauf enthalten muss
- [ENTWICKLUNG.md](ENTWICKLUNG.md): Aufbau des Programms, Speicherformat
- [CLAUDE.md](CLAUDE.md): Anleitung für Claude

## Lizenz

MIT-Lizenz, siehe [LICENSE](LICENSE). Das Tool darf frei genutzt, verändert und weitergegeben
werden; es gibt keine Gewährleistung.
