"""Import eines Laufs: eines Ordners, in dem ein Sprachmodell Mensagerichte Standardgerichten
zugeordnet und dabei neue Standardgerichte vorgeschlagen hat (Format: siehe LAUF-FORMAT.md).

Aus den Dateien eines Laufordners werden die Standardgerichte mit ihren
zugeordneten Mensagerichten. Gebraucht werden labels.csv (mit Spalte
Herkunft), items.csv und predictions.csv; neue_standardgerichte.csv liefert
die Begründung und das auslösende Gericht eines Vorschlags.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

csv.field_size_limit(2**31 - 1)

PFLICHT = ("labels.csv", "items.csv", "predictions.csv")
OPTIONAL = ("neue_standardgerichte.csv", "provenance.json", "config.yaml", "summary.json", "checks.json", "task.yaml")
DIAET_SPALTE = "Mapping Ernährungsform"
NAMENSSPALTEN = {"Herkunft", "Standardgericht", "label", DIAET_SPALTE}
DIAETEN = ["Vegan", "Vegetarisch", "Pescetarisch", "Omnivor"]
ZUSATZSTOFFE = re.compile(r"\s*\((?:\d{1,2}|[a-z]\d?)(?:\s*,\s*(?:\d{1,2}|[a-z]\d?))*\)")
ZITAT = re.compile(r"„([^“”\"]{2,120})[“”]|\"([^\"]{2,120})\"")
STEUERZEICHEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class ImportFehler(ValueError):
    """Die Dateien passen nicht zum Format eines Laufs."""


def normalisiere(name: str) -> str:
    """Wie im Klassifikator: Groß/klein, Leer- und Satzzeichen machen keinen Unterschied."""
    return re.sub(r"[\W_]+", "", name.casefold())


def lies_csv(name: str, text: str) -> tuple[list[dict[str, str]], list[str]]:
    text = text.lstrip("﻿")
    kopf = text.split("\n", 1)[0]
    leser = csv.DictReader(io.StringIO(text, newline=""), delimiter=";" if kopf.count(";") > kopf.count(",") else ",")
    try:
        zeilen = [{k.strip(): STEUERZEICHEN.sub("", v or "") for k, v in r.items() if k} for r in leser]
    except csv.Error as exc:
        raise ImportFehler(f"{name} ist keine lesbare CSV-Datei: {exc}") from None
    return zeilen, [c.strip() for c in leser.fieldnames or [] if c]


def zeilen_ohne_zusatzstoffe(text: str) -> list[str]:
    out = [ZUSATZSTOFFE.sub("", z).strip() for z in (text or "").splitlines()]
    return [z for z in out if z]


def _woerter(name: str) -> set[str]:
    return {w[:5] for w in re.findall(r"\w+", name.casefold()) if len(w) > 2 and w not in {"mit", "und", "der", "die", "das"}}


def _aehnlichkeit(a: str, b: str) -> float:
    wa, wb = _woerter(a), _woerter(b)
    jaccard = len(wa & wb) / len(wa | wb) if wa | wb else 0.0
    return 0.55 * SequenceMatcher(None, a.casefold(), b.casefold()).ratio() + 0.45 * jaccard


def _woerter_lang(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.casefold()) if len(w) >= 4]


def _teilwort(kandidat: str, text: str) -> float:
    """Anteil der langen Wörter des Kandidaten, die im Text vorkommen, auch in Komposita
    (Frikadelle in Geflügelfrikadelle)."""
    woerter = [w for w in _woerter_lang(kandidat) if len(w) >= 5]
    return sum(w in text for w in woerter) / len(woerter) if woerter else 0.0


def gerichtsarten(namen: list[str]) -> set[str]:
    """Grundwörter, die in der Liste mehrfach als eigenes Wort oder als Ende eines Kompositums
    vorkommen: suppe (Gulaschsuppe, Ramen Suppe), eintopf, frikadelle, burger, lasagne ..."""
    zahl: dict[str, int] = {}
    for n in namen:
        for w in set(_woerter_lang(n)):
            zahl[w] = zahl.get(w, 0) + 1
    return {w for w in zahl if len(w) >= 5 and sum(c for u, c in zahl.items() if u.endswith(w)) >= 3}


def _arten(text: str, arten: set[str]) -> set[str]:
    return {a for w in _woerter_lang(text) for a in arten if w.endswith(a)}


def aehnliche(name: str, texte: list[str], namen: list[str], anzahl: int = 6, kontext: str = "",
              arten: set[str] | None = None) -> list[str]:
    """Kandidaten zum Zusammenlegen. Zuerst Standardgerichte, die GPT in seinen Begründungen
    zitiert („Burger“ ist zu allgemein), dann solche, die es ohne Anführungszeichen nennt,
    danach nach Ähnlichkeit: Name, gemeinsame Wörter und gleiche Gerichtsart (…suppe, …eintopf)."""
    arten = gerichtsarten(namen) if arten is None else arten
    index = {normalisiere(n): n for n in namen}
    genannt: list[str] = []
    for text in texte:
        for m in ZITAT.finditer(text or ""):
            treffer = index.get(normalisiere(m.group(1) or m.group(2)))
            if treffer and treffer != name and treffer not in genannt:
                genannt.append(treffer)
    klein = " ".join(texte).casefold()
    rest_text = klein.replace("-", "")  # Kohl-Lasagne findet Kohllasagne, nicht Lasagne
    for n in sorted(namen, key=len, reverse=True):
        nk = n.casefold().replace("-", "")
        muster = rf"(?<!\w){re.escape(nk)}(?!\w)"
        if n != name and len(n) >= 6 and re.search(muster, rest_text):
            rest_text = re.sub(muster, " ", rest_text)
            if n not in genannt:
                genannt.append(n)
    name_k, kontext_k = name.casefold(), f"{kontext} {klein}".casefold()
    eigene, erwaehnt = _arten(f"{name} {kontext}", arten), _arten(klein, arten)

    def punkte(n: str) -> float:
        a = _arten(n, arten)
        return (_aehnlichkeit(name, n) + 0.35 * _teilwort(n, name_k) + 0.15 * _teilwort(n, kontext_k)
                + 0.3 * bool(a & eigene) + 0.15 * bool(a & erwaehnt))

    rest = sorted((n for n in namen if n != name and n not in genannt), key=lambda n: -punkte(n))
    return (genannt + rest)[:anzahl]


def aus_dateien(dateien: dict[str, str], quelle: str) -> dict[str, Any]:
    """Dateien eines Laufs (Name -> Inhalt) in Standardgerichte umwandeln."""
    fehlend = [n for n in PFLICHT if n not in dateien]
    if fehlend:
        raise ImportFehler(f"Es fehlt: {', '.join(fehlend)}. Gebraucht wird der Ordner eines Laufs "
                           f"mit {', '.join(PFLICHT)}.")
    labels, label_spalten = lies_csv("labels.csv", dateien["labels.csv"])
    items_zeilen, item_spalten = lies_csv("items.csv", dateien["items.csv"])
    preds, pred_spalten = lies_csv("predictions.csv", dateien["predictions.csv"])
    if "Herkunft" not in label_spalten or "label" not in label_spalten:
        raise ImportFehler("In labels.csv fehlt die Spalte Herkunft oder label. Das ist kein Lauf, in dem das Modell "
                           "neue Standardgerichte vorschlagen durfte (siehe LAUF-FORMAT.md).")
    if not {"id", "label"} <= set(pred_spalten):
        raise ImportFehler("predictions.csv braucht die Spalten id und label.")
    id_spalte = "ID" if "ID" in item_spalten else (item_spalten[0] if item_spalten else "")
    if not id_spalte:
        raise ImportFehler("items.csv ist leer.")
    katalog: dict[str, dict[str, str]] = {}
    if "neue_standardgerichte.csv" in dateien:
        katalog = {r.get("Standardgericht", "").strip(): r for r in lies_csv("neue_standardgerichte.csv", dateien["neue_standardgerichte.csv"])[0]}

    fest = [r for r in labels if r["Herkunft"] == "feste Liste"]
    attrs = [c for c in label_spalten if c not in NAMENSSPALTEN
             and fest and all(r.get(c, "") in ("WAHR", "FALSCH", "") for r in fest)]
    diaeten = list(DIAETEN) + sorted({r.get(DIAET_SPALTE, "") for r in labels} - set(DIAETEN) - {""})

    items = {r[id_spalte]: r for r in items_zeilen}
    zugeordnet: dict[str, list[dict[str, Any]]] = {}
    for p in preds:
        r = items.get(p["id"], {})
        try:
            grund = str(json.loads(p.get("raw") or "{}").get("reasoning", ""))
        except (json.JSONDecodeError, AttributeError):
            grund = ""
        zugeordnet.setdefault(p["label"], []).append({
            "id": p["id"], "bez": (r.get("Bezeichnung") or "").strip(),
            "text": zeilen_ohne_zusatzstoffe(r.get("Ausgabetext 1", "")), "grund": STEUERZEICHEN.sub("", grund)})

    namen, gesehen = [], set()
    for r in labels:
        if r["label"] and r["label"] not in gesehen:
            gesehen.add(r["label"])
            namen.append(r["label"])
    ungueltig = sum(1 for p in preds if p["label"] not in gesehen)

    arten = gerichtsarten(namen)
    gerichte = []
    for r in labels:
        name = r["label"]
        if not name or any(g["id"] == name for g in gerichte):
            continue
        neu = r["Herkunft"] != "feste Liste"
        k = katalog.get(name, {})
        texte = [k.get("Begründung", "")] + [i["grund"] for i in zugeordnet.get(name, [])]
        gerichte.append({
            "id": name, "neu": neu, "herkunft": r["Herkunft"],
            "diet": r.get(DIAET_SPALTE, ""),
            "attrs": {a: r.get(a) == "WAHR" for a in attrs},
            "grund": k.get("Begründung", "") or next((i["grund"] for i in zugeordnet.get(name, [])), ""),
            "anlass": k.get("Gericht-ID", ""),
            "items": zugeordnet.get(name, []),
            "aehnlich": aehnliche(name, texte, namen, kontext=" ".join(i["bez"] + " " + " ".join(i["text"][:1]) for i in zugeordnet.get(name, [])),
                                  arten=arten) if neu else [],
            "note": "",
        })

    erstellt = ""
    if "provenance.json" in dateien:
        try:
            erstellt = json.loads(dateien["provenance.json"]).get("created", "")
        except (ValueError, AttributeError):
            pass
    return {"quelle": quelle, "lauf_erstellt": erstellt, "attrs": attrs, "diets": diaeten,
            "n_items": len(preds), "n_ohne_zuordnung": ungueltig, "gerichte": gerichte}


def lies_ordner(ordner: Path) -> dict[str, str]:
    dateien = {}
    for name in PFLICHT + OPTIONAL:
        pfad = ordner / name
        if pfad.is_file():
            dateien[name] = pfad.read_text(encoding="utf-8-sig")
    return dateien


def ist_lauf(ordner: Path) -> bool:
    labels = ordner / "labels.csv"
    if not all((ordner / n).is_file() for n in PFLICHT):
        return False
    with labels.open(encoding="utf-8-sig") as fh:
        return "Herkunft" in fh.readline()


def laeufe(wurzel: Path | None) -> list[dict[str, Any]]:
    """Läufe in einem Ordner, die neuesten zuerst."""
    if not wurzel or not wurzel.is_dir():
        return []
    out = []
    for ordner in wurzel.iterdir():
        if not ordner.is_dir() or not ist_lauf(ordner):
            continue
        info: dict[str, Any] = {"name": ordner.name, "erstellt": "", "n_items": None, "n_neu": None}
        try:
            info["erstellt"] = json.loads((ordner / "provenance.json").read_text(encoding="utf-8")).get("created", "")
        except (OSError, ValueError):
            pass
        try:
            with (ordner / "predictions.csv").open(encoding="utf-8-sig", newline="") as fh:
                info["n_items"] = sum(1 for _ in csv.reader(fh)) - 1
            neue = ordner / "neue_standardgerichte.csv"
            if neue.is_file():
                info["n_neu"] = len(lies_csv(neue.name, neue.read_text(encoding="utf-8-sig"))[0])
        except (OSError, csv.Error):
            pass
        out.append(info)
    return sorted(out, key=lambda x: x["name"], reverse=True)


def kurzname(lauf: str) -> str:
    """'20260101-120000_aufgabe_modell_mensa-test' -> 'mensa-test'"""
    teile = lauf.split("_")
    return teile[-1] if len(teile) >= 4 else lauf


MAX_DATEI = 200 * 1024 * 1024


def aus_zip(inhalt: bytes, dateiname: str = "") -> list[tuple[str, dict[str, bytes]]]:
    """Läufe in einer ZIP-Datei: [(Name des Laufs, {Dateiname: Inhalt}), ...].

    Ein Lauf ist jeder Ordner in der ZIP-Datei, der eine labels.csv enthält (auch die oberste
    Ebene). Es wird nichts entpackt; gelesen werden nur die bekannten Dateinamen.
    """
    erlaubt = set(PFLICHT + OPTIONAL)
    try:
        z = zipfile.ZipFile(io.BytesIO(inhalt))
    except zipfile.BadZipFile:
        raise ImportFehler("Das ist keine gültige ZIP-Datei.") from None
    with z:
        ordner: dict[str, dict[str, zipfile.ZipInfo]] = {}
        for info in z.infolist():
            teile = info.filename.replace("\\", "/").split("/")
            if info.is_dir() or teile[-1] not in erlaubt or any(t.startswith(("__MACOSX", ".")) for t in teile):
                continue
            ordner.setdefault("/".join(teile[:-1]), {})[teile[-1]] = info
        gefunden = sorted(d for d, f in ordner.items() if "labels.csv" in f)
        if not gefunden:
            raise ImportFehler("In der ZIP-Datei liegt kein Lauf: Es fehlt eine labels.csv.")
        out = []
        for d in gefunden:
            if sum(i.file_size for i in ordner[d].values()) > MAX_DATEI:
                raise ImportFehler(f"Der Lauf {d or dateiname} ist zu groß.")
            name = d.split("/")[-1] if d else re.sub(r"\.zip$", "", Path(dateiname).name, flags=re.I) or "import"
            out.append((name, {n: z.read(i) for n, i in ordner[d].items()}))
        return out
