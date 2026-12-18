# Format eines Laufs

Ein **Lauf** ist ein Ordner, in dem ein Sprachmodell Mensagerichte Standardgerichten zugeordnet
hat und dabei neue Standardgerichte vorschlagen durfte. Ein vollständiges Beispiel mit
erfundenen Daten liegt in [`laeufe/beispiel/`](laeufe/beispiel).

Weitergegeben wird ein Lauf am einfachsten als ZIP-Datei. Eine ZIP-Datei darf mehrere Läufe
enthalten: Jeder Ordner darin, der eine `labels.csv` hat, wird beim Import eine eigene Prüfung.

CSV-Dateien dürfen Komma oder Semikolon als Trennzeichen haben und müssen in UTF-8
gespeichert sein (mit oder ohne BOM). Dateien, die hier nicht genannt sind, werden ignoriert.

## Pflichtdateien

### `labels.csv`: alle Standardgerichte

| Spalte | Inhalt |
|---|---|
| `label` | Name des Standardgerichts (eindeutig) |
| `Herkunft` | `feste Liste` für bestehende Standardgerichte; alles andere (z. B. `dieser Lauf`, `früherer Lauf`) gilt als neuer Vorschlag |
| `Mapping Ernährungsform` | `Vegan`, `Vegetarisch`, `Pescetarisch` oder `Omnivor` (bei Vorschlägen leer) |
| Eigenschaftsspalten | z. B. `Rotes Fleisch`, `Gemüse`: `WAHR` oder `FALSCH`. Als Eigenschaft gilt jede Spalte, die in allen Zeilen der festen Liste nur `WAHR`, `FALSCH` oder leer enthält. |

Weitere Spalten (z. B. `Standardgericht`) werden ignoriert.

### `items.csv`: die Mensagerichte

| Spalte | Inhalt |
|---|---|
| `ID` | Kennung des Gerichts (sonst wird die erste Spalte genommen) |
| `Bezeichnung` | kurzer Name |
| `Ausgabetext 1` | Beschreibung, eine Komponente pro Zeile. Zusatzstoff-Kennungen wie `(1,2)` oder `(a)` werden in der Anzeige entfernt. |

### `predictions.csv`: die Zuordnung

| Spalte | Inhalt |
|---|---|
| `id` | Kennung aus `items.csv` |
| `label` | zugeordnetes Standardgericht aus `labels.csv` |
| `raw` | optional: JSON mit dem Feld `reasoning` (Begründung des Modells) |

## Optionale Dateien

- `neue_standardgerichte.csv`: je Vorschlag `Standardgericht`, `Gericht-ID` (das Gericht, das
  den Vorschlag ausgelöst hat) und `Begründung`.
- `provenance.json`: Feld `created` (Zeitpunkt des Laufs, ISO 8601) für die Anzeige.
- `config.yaml`, `summary.json`, `checks.json`, `task.yaml`: werden nur mit abgelegt.

Beim Import werden alle genannten Dateien unverändert nach `version-1/import/` der Prüfung
kopiert.
