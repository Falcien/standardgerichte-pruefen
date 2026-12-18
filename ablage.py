"""Ablage der Prüfungen in einem Ordner, der z. B. über OneDrive synchronisiert wird.

Aufbau einer Prüfung:

    <daten>/<prüfung>/
        pruefung.json            Arbeitsstand der aktuellen Version (wird beim Speichern ersetzt)
        version-1/
            import/...           die importierten Dateien des Laufs, unverändert
            version.json         Ausgangsstand dieser Version (alle Standardgerichte mit Mensagerichten)
            standardgerichte.csv lesbare Kopie des Ausgangsstands
            zuordnungen.csv      Mensagericht -> Standardgericht
            abschluss.json       erst beim Anwenden: Entscheidungen und Änderungsprotokoll
            aenderungen.csv      erst beim Anwenden: das Protokoll als Tabelle
        version-2/ ...
        sicherungen/             frühere Fassungen von pruefung.json, unvollständige Versionen
        sitzungen/<gerät>.json   wer die Prüfung gerade geöffnet hat (je Gerät eine Datei)

Damit die Synchronisierung über OneDrive robust ist:

- Jede Datei wird erst vollständig als temporäre Datei geschrieben und dann in
  einem Schritt ausgetauscht. Halb geschriebene Dateien gibt es nicht.
- Dateien eines Versionsordners werden nur einmal geschrieben und nie geändert.
  Nur pruefung.json ändert sich.
- pruefung.json trägt eine Revision und eine zufällige Kennung (stand_id). Wer
  auf einer anderen Fassung aufbaut als der, die gerade auf der Platte liegt,
  bekommt einen Konflikt statt eines stillen Überschreibens.
- Vor jedem Überschreiben wird die alte Fassung nach sicherungen/ kopiert.
- Konfliktkopien, die OneDrive selbst anlegt (pruefung-GERÄT.json), werden erkannt.
- Jedes Gerät schreibt nur seine eigene Sitzungsdatei, so entstehen dort keine Konflikte.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import socket
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import lauf
import xlsx

FORMAT = "standardgerichte-pruefung"
FORMAT_VERSION = 1
GERAET = re.sub(r"[^\w.-]", "_", socket.gethostname() or "unbekannt")[:60]
SITZUNG_AKTIV_S = 150
SICHERUNGEN_BEHALTEN = 40
ENTSCHEIDUNGEN = {"offen", "uebernehmen", "zusammenlegen", "ablehnen", "behalten", "entfernen"}
PID = re.compile(r"^[A-Za-z0-9][\w.-]{0,80}$")
DATEINAME = re.compile(r"^[\w.-]{1,120}$")


class AblageFehler(ValueError):
    """Eine Anfrage passt nicht zum Stand der Ablage."""


class Konflikt(Exception):
    """pruefung.json wurde inzwischen von jemand anderem gespeichert."""

    def __init__(self, info: dict[str, Any]) -> None:
        super().__init__("Konflikt")
        self.info = info


def jetzt() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def schreibe_atomar(pfad: Path, inhalt: bytes) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(f".{pfad.name}.{uuid.uuid4().hex[:8]}.tmp")
    with open(tmp, "wb") as fh:
        fh.write(inhalt)
        fh.flush()
        os.fsync(fh.fileno())
    for versuch in range(25):
        try:
            os.replace(tmp, pfad)
            return
        except PermissionError:  # OneDrive oder ein Virenscanner hält die Datei kurz fest
            time.sleep(0.1 * (versuch + 1))
    tmp.unlink(missing_ok=True)
    raise AblageFehler(f"{pfad} lässt sich nicht schreiben. Ist die Datei in einem anderen Programm geöffnet?")


def schreibe_json(pfad: Path, daten: Any, eingerueckt: bool = True) -> None:
    text = json.dumps(daten, ensure_ascii=False, indent=1 if eingerueckt else None)
    schreibe_atomar(pfad, text.encode("utf-8"))


def lies_json(pfad: Path) -> Any:
    for versuch in range(5):
        try:
            return json.loads(pfad.read_text(encoding="utf-8"))
        except PermissionError:
            time.sleep(0.1 * (versuch + 1))
    return json.loads(pfad.read_text(encoding="utf-8"))


def csv_inhalt(kopf: list[str], zeilen: list[list[Any]]) -> bytes:
    """Semikolon und UTF-8 mit BOM: öffnet per Doppelklick richtig in deutschem Excel."""
    puffer = io.StringIO()
    w = csv.writer(puffer, delimiter=";", lineterminator="\r\n")
    w.writerow(kopf)
    w.writerows(["WAHR" if x is True else "FALSCH" if x is False else x for x in z] for z in zeilen)
    return puffer.getvalue().encode("utf-8-sig")


def slug(name: str) -> str:
    ersetzt = name.strip().lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    return re.sub(r"[^a-z0-9]+", "-", ersetzt).strip("-")[:60]


# --- Prüfen der Daten, die der Browser schickt ------------------------------------------------

def bereinige_stand(stand: Any, ids: set[str]) -> dict[str, Any]:
    if stand is None:
        return {}
    if not isinstance(stand, dict):
        raise AblageFehler("Der Arbeitsstand hat ein ungültiges Format.")
    out = {}
    for gid, s in stand.items():
        if gid not in ids or not isinstance(s, dict):
            raise AblageFehler(f"Der Arbeitsstand nennt ein unbekanntes Standardgericht: {gid!r}.")
        entscheidung = s.get("decision", "offen")
        if entscheidung not in ENTSCHEIDUNGEN:
            raise AblageFehler(f"Unbekannte Entscheidung {entscheidung!r} bei {gid!r}.")
        name = str(s.get("name") or gid).strip()[:300]
        ziel = str(s.get("target") or "")
        if ziel and ziel not in ids:
            raise AblageFehler(f"{gid!r} soll mit einem unbekannten Standardgericht zusammengelegt werden.")
        out[gid] = {
            "decision": entscheidung, "target": ziel, "name": name,
            "diet": str(s.get("diet") or "")[:100],
            "attrs": {str(k)[:100]: bool(v) for k, v in (s.get("attrs") or {}).items()},
            "note": str(s.get("note") or "")[:5000],
            "t": {str(k)[:20]: v for k, v in (s.get("t") or {}).items() if isinstance(v, (int, float))},
        }
    return out


def bereinige_log(log: Any) -> list[dict[str, Any]]:
    if not isinstance(log, list):
        raise AblageFehler("Das Änderungsprotokoll hat ein ungültiges Format.")
    return [{"t": e.get("t") if isinstance(e.get("t"), (int, float)) else 0, "art": str(e.get("art", ""))[:40],
             "text": str(e.get("text", ""))[:2000], "id": str(e.get("id", ""))[:300]} for e in log if isinstance(e, dict)]


def pruefe_gerichte(gerichte: Any) -> list[dict[str, Any]]:
    if not isinstance(gerichte, list) or not gerichte:
        raise AblageFehler("Die neue Version enthält keine Standardgerichte.")
    gesehen = set()
    for g in gerichte:
        if not isinstance(g, dict) or not isinstance(g.get("id"), str) or not g["id"].strip():
            raise AblageFehler("Die neue Version enthält ein Standardgericht ohne Namen.")
        if lauf.normalisiere(g["id"]) in gesehen:
            raise AblageFehler(f"Der Name {g['id']!r} kommt in der neuen Version doppelt vor.")
        gesehen.add(lauf.normalisiere(g["id"]))
        if not isinstance(g.get("items", []), list) or not isinstance(g.get("attrs", {}), dict):
            raise AblageFehler(f"{g['id']!r} hat ein ungültiges Format.")
    return gerichte


# --- Ablage ---------------------------------------------------------------------------

class Ablage:
    def __init__(self, wurzel: Path) -> None:
        self.wurzel = Path(wurzel)
        self.wurzel.mkdir(parents=True, exist_ok=True)
        self._sperre = threading.RLock()

    # Übersicht und Anlegen ------------------------------------------------------------

    def liste(self) -> list[dict[str, Any]]:
        out = []
        for ordner in self.wurzel.iterdir():
            datei = ordner / "pruefung.json"
            if ordner.name.startswith(".") or not datei.is_file():
                continue
            try:
                k = lies_json(datei)
            except (OSError, ValueError):
                out.append({"id": ordner.name, "name": ordner.name, "fehler": "pruefung.json ist nicht lesbar"})
                continue
            out.append({"id": ordner.name, "name": k.get("name", ordner.name), "quelle": k.get("quelle", ""),
                        "erstellt": k.get("erstellt"), "aktuelle_version": k.get("aktuelle_version"),
                        "gespeichert_am": k.get("gespeichert_am"), "gespeichert_von": k.get("gespeichert_von"),
                        "konfliktkopien": len(self._kopien(ordner))})
        return sorted(out, key=lambda x: x.get("gespeichert_am") or "", reverse=True)

    def anlegen(self, name: str, daten: dict[str, Any], dateien: dict[str, bytes]) -> str:
        name = (name or "").strip()[:120] or daten["quelle"]
        for dateiname in dateien:
            if not DATEINAME.match(dateiname):
                raise AblageFehler(f"Ungültiger Dateiname {dateiname!r}.")
        with self._sperre:
            basis = slug(name) or "pruefung"
            pid, n = basis, 2
            while (self.wurzel / pid).exists():
                pid, n = f"{basis}-{n}", n + 1
            if n > 2:
                name = f"{name} ({n - 1})"
            tmp = self.wurzel / f".{pid}.{uuid.uuid4().hex[:8]}.tmp"
            try:
                v1 = tmp / "version-1"
                for dateiname, inhalt in dateien.items():
                    schreibe_atomar(v1 / "import" / dateiname, inhalt)
                zeit = jetzt()
                meta = {"nr": 1, "titel": "Import", "datum": zeit, "quelle": daten["quelle"],
                        "lauf_erstellt": daten.get("lauf_erstellt", ""), "attrs": daten["attrs"],
                        "diets": daten["diets"], "n_items": daten["n_items"]}
                self._schreibe_version(v1, meta, daten["gerichte"])
                schreibe_json(tmp / "pruefung.json", {
                    "format": FORMAT, "format_version": FORMAT_VERSION, "name": name, "quelle": daten["quelle"],
                    "erstellt": zeit, "aktuelle_version": 1, "revision": 1, "stand_id": uuid.uuid4().hex,
                    "stand": {}, "gespeichert_am": zeit, "gespeichert_von": GERAET})
                os.rename(tmp, self.wurzel / pid)
            finally:
                if tmp.exists():
                    shutil.rmtree(tmp, ignore_errors=True)
        return pid

    # Lesen -----------------------------------------------------------------------------

    def _ordner(self, pid: str) -> Path:
        if not PID.match(pid or ""):
            raise AblageFehler("Ungültige Prüfung.")
        ordner = self.wurzel / pid
        if not (ordner / "pruefung.json").is_file():
            raise AblageFehler(f"Die Prüfung {pid!r} gibt es nicht (mehr).")
        return ordner

    def _kopf(self, ordner: Path) -> dict[str, Any]:
        k = lies_json(ordner / "pruefung.json")
        if k.get("format") != FORMAT:
            raise AblageFehler(f"{ordner / 'pruefung.json'} ist keine Prüfung dieses Tools.")
        if k.get("format_version", 1) > FORMAT_VERSION:
            raise AblageFehler("Diese Prüfung wurde mit einer neueren Version des Tools gespeichert. Bitte das Tool aktualisieren.")
        return k

    def _version(self, ordner: Path, nr: int) -> dict[str, Any]:
        datei = ordner / f"version-{nr}" / "version.json"
        if not datei.is_file():
            raise AblageFehler(f"version-{nr}/version.json fehlt. Ist OneDrive noch nicht fertig synchronisiert?")
        return lies_json(datei)

    def laden(self, pid: str) -> dict[str, Any]:
        ordner = self._ordner(pid)
        k = self._kopf(ordner)
        n = k["aktuelle_version"]
        versionen, warnungen = [], []
        for nr in range(1, n + 1):
            vo = ordner / f"version-{nr}"
            v = self._version(ordner, nr)
            abschluss = vo / "abschluss.json"
            if nr < n:
                if abschluss.is_file():
                    v["abschluss"] = lies_json(abschluss)
                else:
                    v["abschluss"] = {"stand": {}, "log": [], "angewendet_am": None}
                    warnungen.append(f"version-{nr}/abschluss.json fehlt; die Entscheidungen von Version {nr} sind nicht mehr sichtbar.")
            else:
                v["abschluss"] = None
            v["dateien"] = [{"pfad": p.relative_to(vo).as_posix(), "bytes": p.stat().st_size}
                            for p in sorted(vo.rglob("*")) if p.is_file() and not p.name.startswith(".")
                            and not (nr == n and p.name in ("abschluss.json", "aenderungen.csv"))]
            versionen.append(v)
        return {"id": pid, "name": k.get("name"), "quelle": k.get("quelle"), "erstellt": k.get("erstellt"),
                "ordner": str(ordner.resolve()), "stand": k.get("stand") or {}, "versionen": versionen,
                "warnungen": warnungen, "sicherungen": len(list((ordner / "sicherungen").glob("*.json"))) if (ordner / "sicherungen").is_dir() else 0,
                **self._status(ordner, k, heartbeat=True)}

    def status(self, pid: str) -> dict[str, Any]:
        ordner = self._ordner(pid)
        return self._status(ordner, self._kopf(ordner), heartbeat=True)

    def _status(self, ordner: Path, k: dict[str, Any], heartbeat: bool) -> dict[str, Any]:
        sitzungen = ordner / "sitzungen"
        if heartbeat:
            schreibe_json(sitzungen / f"{GERAET}.json", {"geraet": GERAET, "zeit": jetzt(), "ts": time.time()})
        andere = []
        if sitzungen.is_dir():
            for datei in sitzungen.glob("*.json"):
                if datei.stem == GERAET or datei.name.startswith("."):
                    continue
                try:
                    s = lies_json(datei)
                    alter = time.time() - float(s.get("ts", 0))
                except (OSError, ValueError, TypeError):
                    continue
                if alter < SITZUNG_AKTIV_S:
                    andere.append({"geraet": s.get("geraet", datei.stem), "zeit": s.get("zeit")})
        return {"revision": k["revision"], "stand_id": k["stand_id"], "aktuelle_version": k["aktuelle_version"],
                "gespeichert_am": k.get("gespeichert_am"), "gespeichert_von": k.get("gespeichert_von"),
                "andere_sitzungen": andere, "konfliktkopien": self._kopien(ordner), "geraet": GERAET}

    def _kopien(self, ordner: Path) -> list[dict[str, Any]]:
        """Konfliktkopien von OneDrive, z. B. pruefung-LAPTOP-2.json oder 'pruefung (1).json'."""
        out = []
        for datei in ordner.iterdir():
            if datei.is_file() and datei.name != "pruefung.json" and re.match(r"^pruefung.+\.json$", datei.name, re.I):
                st = datei.stat()
                out.append({"datei": datei.name, "bytes": st.st_size,
                            "geaendert": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")})
        return sorted(out, key=lambda x: x["datei"])

    def sitzung_beenden(self, pid: str) -> None:
        try:
            (self._ordner(pid) / "sitzungen" / f"{GERAET}.json").unlink(missing_ok=True)
        except (AblageFehler, OSError):
            pass

    # Schreiben -------------------------------------------------------------------------

    def _pruefe_basis(self, k: dict[str, Any], basis: Any) -> None:
        if not isinstance(basis, dict) or (k["revision"], k["stand_id"]) != (basis.get("revision"), basis.get("stand_id")):
            raise Konflikt({"revision": k["revision"], "stand_id": k["stand_id"], "aktuelle_version": k["aktuelle_version"],
                            "gespeichert_am": k.get("gespeichert_am"), "gespeichert_von": k.get("gespeichert_von")})

    def _sichern(self, ordner: Path, grund: str) -> None:
        ziel = ordner / "sicherungen"
        ziel.mkdir(exist_ok=True)
        stempel = datetime.now().strftime("%Y%m%d-%H%M%S")
        k = lies_json(ordner / "pruefung.json")
        shutil.copy2(ordner / "pruefung.json", ziel / f"pruefung_r{k['revision']:05d}_{stempel}_{grund}.json")
        alte = sorted(ziel.glob("pruefung_r*.json"))
        for datei in alte[:-SICHERUNGEN_BEHALTEN]:
            datei.unlink(missing_ok=True)

    def _neuer_kopf(self, ordner: Path, k: dict[str, Any], **felder: Any) -> dict[str, Any]:
        k = {**k, **felder, "revision": k["revision"] + 1, "stand_id": uuid.uuid4().hex,
             "gespeichert_am": jetzt(), "gespeichert_von": GERAET}
        schreibe_json(ordner / "pruefung.json", k)
        return {"revision": k["revision"], "stand_id": k["stand_id"], "aktuelle_version": k["aktuelle_version"],
                "gespeichert_am": k["gespeichert_am"], "gespeichert_von": k["gespeichert_von"]}

    def speichern(self, pid: str, basis: Any, stand: Any, erzwingen: bool = False) -> dict[str, Any]:
        with self._sperre:
            ordner = self._ordner(pid)
            k = self._kopf(ordner)
            if not erzwingen:
                self._pruefe_basis(k, basis)
            elif isinstance(basis, dict) and basis.get("aktuelle_version") not in (None, k["aktuelle_version"]):
                raise AblageFehler("Inzwischen wurde eine neuere Version angewendet. Bitte die andere Fassung laden.")
            v = self._version(ordner, k["aktuelle_version"])
            stand = bereinige_stand(stand, {g["id"] for g in v["gerichte"]})
            self._sichern(ordner, "ueberschrieben" if erzwingen else "vor-speichern")
            return self._neuer_kopf(ordner, k, stand=stand)

    def anwenden(self, pid: str, basis: Any, stand: Any, log: Any, gerichte: Any, titel: str = "") -> dict[str, Any]:
        with self._sperre:
            ordner = self._ordner(pid)
            k = self._kopf(ordner)
            self._pruefe_basis(k, basis)
            n = k["aktuelle_version"]
            alt = self._version(ordner, n)
            stand = bereinige_stand(stand, {g["id"] for g in alt["gerichte"]})
            log = bereinige_log(log)
            gerichte = pruefe_gerichte(gerichte)
            if not log:
                raise AblageFehler("Es gibt keine Änderungen, die angewendet werden könnten.")
            zeit = jetzt()

            ziel = ordner / f"version-{n + 1}"
            if ziel.exists():  # Rest eines abgebrochenen Versuchs; pruefung.json zeigt noch auf Version n
                (ordner / "sicherungen").mkdir(exist_ok=True)
                shutil.move(str(ziel), str(ordner / "sicherungen" / f"version-{n + 1}_unvollstaendig_{datetime.now():%Y%m%d-%H%M%S}"))
            tmp = ordner / f".version-{n + 1}.{uuid.uuid4().hex[:8]}.tmp"
            meta = {"nr": n + 1, "titel": (titel or "Entscheidungen angewendet")[:200], "datum": zeit,
                    "quelle": alt.get("quelle"), "lauf_erstellt": alt.get("lauf_erstellt", ""), "attrs": alt["attrs"],
                    "diets": alt["diets"], "n_items": alt["n_items"]}
            try:
                self._schreibe_version(tmp, meta, gerichte)
                os.rename(tmp, ziel)
            finally:
                if tmp.exists():
                    shutil.rmtree(tmp, ignore_errors=True)
            vo = ordner / f"version-{n}"
            schreibe_json(vo / "abschluss.json", {"stand": stand, "log": log, "angewendet_am": zeit,
                                                  "angewendet_von": GERAET, "neue_version": n + 1})
            schreibe_atomar(vo / "aenderungen.csv", csv_inhalt(
                ["Zeit", "Art", "Änderung", "Standardgericht"],
                [[datetime.fromtimestamp(e["t"] / 1000).strftime("%d.%m.%Y %H:%M") if e["t"] else "", e["art"], e["text"], e["id"]] for e in log]))
            self._sichern(ordner, f"vor-version-{n + 1}")
            return self._neuer_kopf(ordner, k, aktuelle_version=n + 1, stand={})

    def _schreibe_version(self, vo: Path, meta: dict[str, Any], gerichte: list[dict[str, Any]]) -> None:
        schreibe_json(vo / "version.json", {**meta, "gerichte": gerichte}, eingerueckt=False)
        attrs = meta["attrs"]
        schreibe_atomar(vo / "standardgerichte.csv", csv_inhalt(
            ["Standardgericht", "Status", "Herkunft", "Ernährungsform", *attrs, "Mensagerichte", "Notiz"],
            [[g["id"], "Vorschlag" if g.get("neu") else "Liste", g.get("herkunft", ""), g.get("diet", ""),
              *[bool(g.get("attrs", {}).get(a)) for a in attrs], len(g.get("items", [])), g.get("note", "")] for g in gerichte]))
        schreibe_atomar(vo / "zuordnungen.csv", csv_inhalt(
            ["Mensagericht-ID", "Bezeichnung", "Standardgericht", "Zusammengelegt aus", "Begründung GPT"],
            [[i.get("id", ""), i.get("bez", ""), g["id"], i.get("from", ""), i.get("grund", "")]
             for g in gerichte for i in g.get("items", [])]))

    # Konfliktkopien von OneDrive -----------------------------------------------------------

    def konfliktkopie(self, pid: str, datei: str, aktion: str) -> dict[str, Any] | None:
        with self._sperre:
            ordner = self._ordner(pid)
            if datei not in {x["datei"] for x in self._kopien(ordner)}:
                raise AblageFehler(f"Die Konfliktkopie {datei!r} gibt es nicht mehr.")
            pfad = ordner / datei
            (ordner / "sicherungen").mkdir(exist_ok=True)
            ablage_ziel = ordner / "sicherungen" / f"konfliktkopie_{datetime.now():%Y%m%d-%H%M%S}_{datei}"
            if aktion == "verwerfen":
                shutil.move(str(pfad), str(ablage_ziel))
                return None
            if aktion != "uebernehmen":
                raise AblageFehler("Unbekannte Aktion.")
            try:
                kopie = lies_json(pfad)
            except (OSError, ValueError):
                raise AblageFehler(f"{datei} ist nicht lesbar.") from None
            if kopie.get("format") != FORMAT or not (ordner / f"version-{kopie.get('aktuelle_version')}" / "version.json").is_file():
                raise AblageFehler(f"{datei} passt nicht zu dieser Prüfung.")
            k = self._kopf(ordner)
            self._sichern(ordner, "vor-konfliktkopie")
            ergebnis = self._neuer_kopf(ordner, {**kopie, "revision": max(k["revision"], kopie.get("revision", 0))})
            shutil.move(str(pfad), str(ablage_ziel))
            return ergebnis

    # Excel-Export ---------------------------------------------------------------------------

    def export(self, pid: str, nr: int, stand: Any, log: Any) -> tuple[str, bytes]:
        ordner = self._ordner(pid)
        k = self._kopf(ordner)
        if not isinstance(nr, int) or not 1 <= nr <= k["aktuelle_version"]:
            raise AblageFehler("Unbekannte Version.")
        v = self._version(ordner, nr)
        stand = bereinige_stand(stand, {g["id"] for g in v["gerichte"]})
        log = bereinige_log(log)
        attrs = v["attrs"]
        bez = {"offen": "offen", "uebernehmen": "übernehmen", "zusammenlegen": "zusammenlegen", "ablehnen": "ablehnen",
               "behalten": "behalten", "entfernen": "entfernen"}
        zeilen = []
        for g in v["gerichte"]:
            s = stand.get(g["id"], {})
            ziel = s.get("target", "")
            zeilen.append([s.get("name") or g["id"], g["id"], "Vorschlag" if g.get("neu") else "Liste",
                           bez.get(s.get("decision", "offen" if g.get("neu") else "behalten"), ""),
                           stand.get(ziel, {}).get("name", ziel) if ziel else "",
                           s.get("diet", g.get("diet", "")),
                           *[bool((s.get("attrs") or g.get("attrs", {})).get(a)) for a in attrs],
                           len(g.get("items", [])), s.get("note", g.get("note", "")), g.get("grund", "") if g.get("neu") else ""])
        blatt1 = ("Standardgerichte", ["Standardgericht", "Name in der Version", "Status", "Entscheidung", "Zusammenlegen mit",
                                       "Ernährungsform", *attrs, "Mensagerichte", "Notiz", "Begründung GPT"], zeilen)
        blatt2 = ("Zuordnungen", ["Mensagericht-ID", "Bezeichnung", "Ausgabetext", "Standardgericht", "Zusammengelegt aus", "Begründung GPT"],
                  [[i.get("id", ""), i.get("bez", ""), " · ".join(i.get("text", [])), (stand.get(g["id"], {}).get("name") or g["id"]),
                    i.get("from", ""), i.get("grund", "")] for g in v["gerichte"] for i in g.get("items", [])])
        protokoll = []
        for vnr in range(1, k["aktuelle_version"] + 1):
            if vnr == nr:
                eintraege, status = log, "angewendet" if nr < k["aktuelle_version"] else "noch nicht angewendet"
            elif vnr < k["aktuelle_version"] and (ordner / f"version-{vnr}" / "abschluss.json").is_file():
                eintraege, status = lies_json(ordner / f"version-{vnr}" / "abschluss.json").get("log", []), "angewendet"
            else:
                continue
            protokoll += [[vnr, status, datetime.fromtimestamp(e["t"] / 1000).strftime("%d.%m.%Y %H:%M") if e.get("t") else "",
                           e.get("art", ""), e.get("text", "")] for e in eintraege]
        blatt3 = ("Änderungen", ["Version", "Status", "Zeit", "Art", "Änderung"], protokoll)
        name = f"{slug(k.get('name') or pid)}_version-{nr}_{datetime.now():%Y-%m-%d}.xlsx"
        return name, xlsx.schreibe([blatt1, blatt2, blatt3])
