# Entwicklung

Eine HTML-Oberfläche (`app.html`) und ein kleiner lokaler Server (`server.py`), nur mit der
Python-Standardbibliothek (ab 3.9).

## Dateien

| Datei | Aufgabe |
|---|---|
| `server.py` | HTTP-Server auf 127.0.0.1, Schnittstelle `/api/...`, Start/Status/Beenden |
| `ablage.py` | Ordneraufbau einer Prüfung, Speichern mit Konflikterkennung, Anwenden, Konfliktkopien, Export |
| `lauf.py` | Import eines Laufordners (siehe `LAUF-FORMAT.md`) und „Ähnliche Standardgerichte“ |
| `xlsx.py` | kleiner Excel-Schreiber |
| `app.html` | die Oberfläche; wird bei jedem Aufruf frisch gelesen |
| `laeufe/beispiel/` | Beispiel-Lauf mit erfundenen Daten |

Nach Änderungen an Python-Dateien den Server neu starten (`python server.py --beenden`, dann
`python server.py`).

## Einstellungen

| Option | `einstellungen.json` | Standard |
|---|---|---|
| `--daten ORDNER` | `daten` | nicht gesetzt: die Startseite fragt; bis dahin `./pruefungen` |
| `--laeufe ORDNER` | `laeufe` | `./laeufe` |
| `--port N` | `port` | `8765`, belegt: die nächsten 9 |
| `--kein-browser` | | Browser nicht öffnen |
| `--status`, `--beenden` | | nur prüfen bzw. laufenden Server beenden |

Relative Pfade gelten ab dem Ordner von `server.py`; die Befehlszeile geht vor. Die Wahl des
Speicherorts auf der Startseite schreibt `daten` in `einstellungen.json` (andere Schlüssel
bleiben). Wählt man einen Ordner mit fremdem Inhalt, wird darin `Standardgerichte-Prüfungen`
angelegt. Der Ordner-Dialog ist tkinter in einem eigenen Prozess; gibt es kein tkinter, fragt
die Seite nach einem Pfad.

## Dateien einer Prüfung

```
pruefungen/<prüfung>/
  pruefung.json            Arbeitsstand der aktuellen Version (nur Abweichungen vom Ausgangsstand)
  version-1/
    import/...             Dateien des Laufs, unverändert
    version.json           Ausgangsstand: alle Standardgerichte mit ihren Mensagerichten
    standardgerichte.csv   lesbare Kopie (Semikolon, öffnet in Excel)
    zuordnungen.csv        Mensagericht -> Standardgericht
    abschluss.json         beim Anwenden: Entscheidungen und Änderungsprotokoll
    aenderungen.csv        beim Anwenden: das Protokoll als Tabelle
  version-2/ ...
  sicherungen/             frühere Fassungen von pruefung.json (die letzten 40), Konfliktkopien
  sitzungen/<gerät>.json   welches Gerät die Prüfung gerade offen hat
```

Dateien eines Versionsordners werden einmal geschrieben und nie geändert; nur
`pruefung.json` ändert sich. Im Ordner stehen Gerätenamen (Rechnername) dessen, der
gespeichert hat.

## Robustheit bei Synchronisierung (OneDrive o. ä.)

- **Atomar schreiben:** erst eine temporäre Datei, dann `os.replace`. Hält ein Virenscanner
  oder OneDrive die Datei kurz fest, wird bis zu 25-mal wiederholt.
- **Revision und `stand_id`:** Speichern und Anwenden schicken die Fassung mit, auf der sie
  aufbauen. Weicht sie ab, antwortet der Server mit 409 (Konflikt). „Trotzdem speichern“
  (`erzwingen`) geht nur innerhalb derselben Version und sichert die überschriebene Fassung.
- **Vor jedem Überschreiben** wird `pruefung.json` nach `sicherungen/` kopiert.
- **Anwenden:** erst den neuen Versionsordner fertig schreiben (temporär, dann umbenennen),
  dann `abschluss.json`, zuletzt `pruefung.json`. Reste eines Absturzes werden beim nächsten
  Anwenden nach `sicherungen/` verschoben.
- **Konfliktkopien** (`pruefung-GERÄT.json`, `pruefung (1).json`) werden erkannt.
- **Sitzungen:** Jedes Gerät schreibt nur seine eigene Datei, minütlich; älter als 150 s
  zählt nicht mehr.
- Die Oberfläche fragt jede Minute und beim Zurückkehren in den Tab den Status ab. Ohne eigene
  Änderungen lädt sie eine neuere Fassung, sonst zeigt sie den Konflikt sofort.

## Schnittstelle

Alle Antworten JSON außer Export (xlsx). Schreibende Anfragen brauchen den Kopf
`X-Pruefung: 1`; nur `Host: 127.0.0.1`/`localhost` wird angenommen. So können fremde
Webseiten im selben Browser nichts auslösen.

| Anfrage | Zweck |
|---|---|
| `GET /api/info` | Gerät, Ordner, erlaubte Dateinamen |
| `GET /api/pruefungen`, `GET /api/laeufe` | Listen für die Startseite |
| `POST /api/pruefungen` | Import: `{"lauf": NAME}` oder `{"dateien": {...}, "quelle": NAME}` |
| `POST /api/zip?datei=NAME` | Import einer ZIP-Datei (Rohdaten); jeder Ordner mit `labels.csv` wird eine Prüfung. Es wird nichts entpackt, nur bekannte Dateinamen werden gelesen. |
| `POST /api/speicherort` | `{"aktion": "dialog" \| "standard" \| "oeffnen"}` oder `{"pfad": ...}` |
| `GET /api/pruefungen/ID` | ganze Prüfung mit allen Versionen |
| `GET /api/pruefungen/ID/status` | Revision, andere Sitzungen, Konfliktkopien |
| `PUT /api/pruefungen/ID/stand` | speichern `{basis, stand, erzwingen}` |
| `POST /api/pruefungen/ID/anwenden` | `{basis, stand, log, gerichte}` → neue Version |
| `POST /api/pruefungen/ID/export` | `{nr, stand, log}` → xlsx |
| `POST /api/pruefungen/ID/konfliktkopie` | `{datei, aktion: uebernehmen|verwerfen}` |
| `POST /api/pruefungen/ID/schliessen`, `.../ordner` | Sitzung abmelden, Ordner im Explorer öffnen |
| `POST /api/beenden` | Server beenden |

Die Logik der Entscheidungen (Zusammenlegen in Ketten, Änderungsprotokoll, Ausgangsstand der
nächsten Version) läuft im Browser; der Server prüft alles, was ankommt, und speichert.

## Ähnliche Standardgerichte

Werden beim Import berechnet und in `version.json` gespeichert. Reihenfolge: Standardgerichte,
die das Modell in seiner Begründung in Anführungszeichen nennt; dann solche, die es ohne
Anführungszeichen nennt; dann nach Ähnlichkeit (Name, gemeinsame Wörter auch in Komposita,
gleiche Gerichtsart wie …suppe oder …eintopf).
