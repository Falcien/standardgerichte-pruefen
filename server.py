"""Standardgerichte prüfen: lokaler Server für die Oberfläche app.html.

Start:  python server.py            (oder start.bat / start.sh per Doppelklick)
        python server.py --daten "D:/OneDrive/Pruefungen" --laeufe "D:/Projekt/laeufe"
        python server.py --beenden     (beendet einen laufenden Server)

Der Server lauscht nur auf diesem Rechner (127.0.0.1) und öffnet die Oberfläche im Browser.
Er braucht nur Python ab 3.9, keine Zusatzpakete. Einstellungen können auch in
einstellungen.json neben dieser Datei stehen (Schlüssel daten, laeufe, port). Den Speicherort
(daten) wählt man auch in der Oberfläche; er wird dann in einstellungen.json eingetragen.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlsplit

if sys.version_info < (3, 9):
    sys.exit("Standardgerichte prüfen braucht Python 3.9 oder neuer.")

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))

import ablage  # noqa: E402
import lauf  # noqa: E402

TOOL = "standardgerichte-pruefung"
VERSION = "1.0"
MAX_ANFRAGE = 64 * 1024 * 1024
LAUFNAME = re.compile(r"^[\w.-]{1,200}$")
EINSTELLUNGEN = HIER / "einstellungen.json"
UNTERORDNER = "Standardgerichte-Prüfungen"

# Läuft in einem eigenen Prozess, damit das Fenster nicht am Server-Thread hängt
ORDNER_DIALOG = r"""
import sys, tkinter as tk
from tkinter import filedialog
r = tk.Tk(); r.withdraw()
try:
    r.attributes("-topmost", True)
except Exception:
    pass
r.update()
p = filedialog.askdirectory(parent=r, initialdir=sys.argv[1], mustexist=False,
                            title="Ordner wählen, in dem die Prüfungen gespeichert werden")
sys.stdout.write(p or "")
"""


def lies_einstellungen() -> dict[str, Any]:
    if not EINSTELLUNGEN.is_file():
        return {}
    try:
        cfg = json.loads(EINSTELLUNGEN.read_text(encoding="utf-8-sig"))
    except ValueError as exc:
        sys.exit(f"{EINSTELLUNGEN} ist kein gültiges JSON: {exc}")
    return cfg if isinstance(cfg, dict) else {}


def einstellungen(argv: list[str] | None = None) -> argparse.Namespace:
    cfg = lies_einstellungen()
    p = argparse.ArgumentParser(description="Standardgerichte prüfen: lokaler Server")
    p.add_argument("--daten", default=cfg.get("daten"), help="Ordner für die Prüfungen (Standard: ./pruefungen). Liegt er in OneDrive, wird er synchronisiert.")
    p.add_argument("--laeufe", default=cfg.get("laeufe"), help="Ordner mit Laufordnern, die die Startseite zum Import anbietet (Standard: ./laeufe)")
    p.add_argument("--port", type=int, default=cfg.get("port", 8765))
    p.add_argument("--kein-browser", action="store_true", help="Browser nicht automatisch öffnen")
    p.add_argument("--beenden", action="store_true", help="einen laufenden Server beenden")
    p.add_argument("--status", action="store_true", help="nur anzeigen, ob der Server läuft")
    a = p.parse_args(argv)

    def pfad(wert: str | None) -> Path | None:
        if not wert:
            return None
        x = Path(os.path.expandvars(wert)).expanduser()
        return (x if x.is_absolute() else HIER / x).resolve()

    a.eingerichtet = bool(a.daten)  # sonst fragt die Startseite nach dem Speicherort
    a.daten = pfad(a.daten) or HIER / "pruefungen"
    a.laeufe = pfad(a.laeufe) or HIER / "laeufe"
    return a


class Fehler(Exception):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status


def vorschlag_ordner() -> Path:
    """Wo der Ordner-Dialog anfängt: OneDrive, sonst Dokumente, sonst der Benutzerordner."""
    for kandidat in (os.environ.get("OneDrive"), os.environ.get("OneDriveConsumer"), Path.home() / "Documents", Path.home() / "Dokumente"):
        if kandidat and Path(kandidat).is_dir():
            return Path(kandidat)
    return Path.home()


def ordner_dialog() -> str | None:
    """Ordner-Dialog des Betriebssystems. None, wenn es keinen gibt; "" bei Abbruch."""
    try:
        r = subprocess.run([sys.executable, "-c", ORDNER_DIALOG, str(vorschlag_ordner())], capture_output=True,
                           timeout=900, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", "replace").strip()


def zielordner(gewaehlt: Path) -> Path:
    """Im gewählten Ordner einen eigenen Unterordner anlegen, außer er ist leer, enthält schon
    Prüfungen oder ist offensichtlich dafür gedacht."""
    if not gewaehlt.exists() or "standardgericht" in gewaehlt.name.casefold():
        return gewaehlt
    inhalt = [x for x in gewaehlt.iterdir() if not x.name.startswith(".")]
    if not inhalt or any((x / "pruefung.json").is_file() for x in inhalt if x.is_dir()):
        return gewaehlt
    return gewaehlt / UNTERORDNER


def oeffne_ordner(ordner: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(ordner)  # noqa: S606 - nur Ordner des Tools
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(ordner)])


class Zustand:
    """Was sich zur Laufzeit ändern kann: der Speicherort."""

    def __init__(self, daten: Path, laeufe: Path | None, eingerichtet: bool) -> None:
        self.ablage = ablage.Ablage(daten)
        self.laeufe = laeufe
        self.eingerichtet = eingerichtet
        self.sperre = threading.Lock()

    def speicherort(self, ordner: Path) -> None:
        if not ordner.is_absolute():
            raise Fehler(400, "Bitte einen vollständigen Pfad angeben, z. B. C:\\Users\\Name\\OneDrive\\Standardgerichte.")
        try:
            neu = ablage.Ablage(ordner)
            probe = ordner / f".probe-{os.getpid()}.tmp"
            probe.write_bytes(b"ok")
            probe.unlink()
        except OSError as exc:
            raise Fehler(400, f"In diesen Ordner lässt sich nicht schreiben: {exc}") from None
        with self.sperre:
            cfg = lies_einstellungen()
            cfg["daten"] = str(ordner)
            ablage.schreibe_json(EINSTELLUNGEN, cfg)
            self.ablage, self.eingerichtet = neu, True


def handler_fuer(z: Zustand, port: int) -> type[BaseHTTPRequestHandler]:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = f"Standardgerichte-Pruefung/{VERSION}"
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - Name von BaseHTTPRequestHandler
            pass

        def do_GET(self) -> None:
            self._bearbeite("GET")

        def do_POST(self) -> None:
            self._bearbeite("POST")

        def do_PUT(self) -> None:
            self._bearbeite("PUT")

        # Antworten -----------------------------------------------------------------

        def _sende(self, status: int, inhalt: bytes, typ: str, kopf: dict[str, str] | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(inhalt)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (kopf or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(inhalt)

        def _json(self, status: int, daten: Any) -> None:
            self._sende(status, json.dumps(daten, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _roh(self) -> bytes:
            laenge = int(self.headers.get("Content-Length") or 0)
            if laenge > MAX_ANFRAGE:
                raise Fehler(413, "Die Datei ist zu groß (höchstens 64 MB).")
            return self.rfile.read(laenge) if laenge else b""

        def _koerper(self) -> Any:
            roh = self._roh()
            if not roh:
                return {}
            try:
                return json.loads(roh.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise Fehler(400, "Die Anfrage ist kein gültiges JSON.") from None

        # Weiterleiten ------------------------------------------------------------------

        def _bearbeite(self, methode: str) -> None:
            try:
                # Schutz vor fremden Webseiten: nur Aufrufe an diesen Rechner, Schreibzugriffe nur mit eigenem Kopf
                if (self.headers.get("Host") or "").lower() not in hosts:
                    raise Fehler(403, "Nur über 127.0.0.1 erreichbar.")
                if methode != "GET" and self.headers.get("X-Pruefung") != "1":
                    raise Fehler(403, "Anfrage abgelehnt.")
                teile = [unquote(t) for t in urlsplit(self.path).path.split("/") if t]
                if methode == "GET" and not teile:
                    seite = (HIER / "app.html").read_bytes()
                    return self._sende(200, seite, "text/html; charset=utf-8", {
                        "Content-Security-Policy": "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"})
                if teile == ["favicon.ico"]:
                    return self._sende(204, b"", "image/x-icon")
                if not teile or teile[0] != "api":
                    raise Fehler(404, "Nicht gefunden.")
                self._api(methode, teile[1:])
            except Fehler as f:
                self._json(f.status, {"fehler": str(f)})
            except ablage.Konflikt as k:
                self._json(409, {"fehler": "Inzwischen wurde eine andere Fassung gespeichert.", "konflikt": k.info})
            except (ablage.AblageFehler, lauf.ImportFehler) as f:
                self._json(400, {"fehler": str(f)})
            except (ConnectionError, TimeoutError):
                pass
            except Exception as exc:  # noqa: BLE001 - jede Ausnahme soll als Meldung im Browser ankommen
                traceback.print_exc()
                try:
                    self._json(500, {"fehler": f"Interner Fehler: {type(exc).__name__}: {exc}"})
                except OSError:
                    pass

        def _api(self, methode: str, teile: list[str]) -> None:
            ab, laeufe = z.ablage, z.laeufe
            ziel = (methode, *teile[:1], *(["*"] if len(teile) > 1 else []), *teile[2:])
            if ziel == ("GET", "info"):
                return self._json(200, {"tool": TOOL, "version": VERSION, "geraet": ablage.GERAET, "daten": str(ab.wurzel),
                                        "eingerichtet": z.eingerichtet, "laeufe": str(laeufe) if laeufe else None,
                                        "dateien": list(lauf.PFLICHT + lauf.OPTIONAL), "onedrive": "onedrive" in str(ab.wurzel).lower()})
            if ziel == ("POST", "speicherort"):
                k = self._koerper()
                if k.get("aktion") == "oeffnen":
                    oeffne_ordner(ab.wurzel)
                    return self._json(200, {})
                if k.get("aktion") == "standard":
                    gewaehlt = HIER / "pruefungen"
                elif k.get("aktion") == "dialog":
                    pfad = ordner_dialog()
                    if pfad is None:
                        return self._json(200, {"kein_dialog": True})
                    if not pfad:
                        return self._json(200, {"abgebrochen": True})
                    gewaehlt = zielordner(Path(pfad))
                else:
                    gewaehlt = zielordner(Path(os.path.expandvars(str(k.get("pfad") or "").strip().strip('"'))).expanduser())
                alt = ab.wurzel
                z.speicherort(gewaehlt.resolve())
                return self._json(200, {"daten": str(z.ablage.wurzel), "vorher": str(alt), "anzahl": len(z.ablage.liste())})
            if ziel == ("POST", "zip"):
                dateiname = unquote(urlsplit(self.path).query.partition("datei=")[2])[:200]
                ids = [self._anlegen(roh, quelle) for quelle, roh in lauf.aus_zip(self._roh(), dateiname)]
                return self._json(200, {"ids": ids})
            if ziel == ("POST", "beenden"):
                self._json(200, {"beendet": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return None
            if ziel == ("GET", "pruefungen"):
                return self._json(200, ab.liste())
            if ziel == ("GET", "laeufe"):
                return self._json(200, lauf.laeufe(laeufe))
            if ziel == ("POST", "pruefungen"):
                return self._json(200, {"id": self._importieren(self._koerper(), laeufe)})
            if len(teile) < 2 or teile[0] != "pruefungen":
                raise Fehler(404, "Unbekannte Anfrage.")
            pid, rest = teile[1], tuple(teile[2:])
            if methode == "GET" and rest == ():
                return self._json(200, ab.laden(pid))
            if methode == "GET" and rest == ("status",):
                return self._json(200, ab.status(pid))
            k = self._koerper() if methode != "GET" else {}
            if methode == "PUT" and rest == ("stand",):
                return self._json(200, ab.speichern(pid, k.get("basis"), k.get("stand"), bool(k.get("erzwingen"))))
            if methode == "POST" and rest == ("anwenden",):
                return self._json(200, ab.anwenden(pid, k.get("basis"), k.get("stand"), k.get("log"), k.get("gerichte"), str(k.get("titel") or "")))
            if methode == "POST" and rest == ("export",):
                name, inhalt = ab.export(pid, k.get("nr"), k.get("stand"), k.get("log") or [])
                return self._sende(200, inhalt, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   {"Content-Disposition": f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}"})
            if methode == "POST" and rest == ("konfliktkopie",):
                return self._json(200, {"ergebnis": ab.konfliktkopie(pid, str(k.get("datei", "")), str(k.get("aktion", "")))})
            if methode == "POST" and rest == ("schliessen",):
                ab.sitzung_beenden(pid)
                return self._json(200, {})
            if methode == "POST" and rest == ("ordner",):
                oeffne_ordner(ab._ordner(pid).resolve())
                return self._json(200, {})
            raise Fehler(404, "Unbekannte Anfrage.")

        def _importieren(self, k: dict[str, Any], laeufe: Path | None) -> str:
            erlaubt = set(lauf.PFLICHT + lauf.OPTIONAL)
            if k.get("lauf"):
                name = str(k["lauf"])
                if not laeufe or not LAUFNAME.match(name) or not lauf.ist_lauf(laeufe / name):
                    raise Fehler(400, f"Den Lauf {name!r} gibt es im Ordner der Läufe nicht.")
                roh = {n: (laeufe / name / n).read_bytes() for n in erlaubt if (laeufe / name / n).is_file()}
                quelle = name
            elif isinstance(k.get("dateien"), dict):
                roh = {str(n): str(t).encode("utf-8") for n, t in k["dateien"].items() if n in erlaubt}
                quelle = re.sub(r"[^\w.-]", "_", str(k.get("quelle") or "hochgeladen"))[:200]
            else:
                raise Fehler(400, "Kein Lauf angegeben.")
            return self._anlegen(roh, quelle, str(k.get("name") or ""))

        def _anlegen(self, roh: dict[str, bytes], quelle: str, name: str = "") -> str:
            quelle = re.sub(r"[^\w.-]", "_", quelle)[:200] or "import"
            try:
                texte = {n: b.decode("utf-8-sig") for n, b in roh.items()}
            except UnicodeDecodeError as exc:
                raise Fehler(400, f"Eine Datei ist nicht in UTF-8 gespeichert: {exc}") from None
            daten = lauf.aus_dateien(texte, quelle)
            return z.ablage.anlegen(name or lauf.kurzname(quelle), daten, roh)

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Unter Windows erlaubt SO_REUSEADDR, einen belegten Port ein zweites Mal zu öffnen
    allow_reuse_address = not sys.platform.startswith("win")


def laeuft_schon(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=1.5) as r:
            return json.loads(r.read()).get("tool") == TOOL
    except (OSError, ValueError):
        return False


def laufender_port(start: int) -> int | None:
    return next((port for port in range(start, start + 10) if laeuft_schon(port)), None)


def beenden(port: int) -> bool:
    anfrage = urllib.request.Request(f"http://127.0.0.1:{port}/api/beenden", method="POST", data=b"{}",
                                     headers={"X-Pruefung": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=5) as r:
            return r.status == 200
    except OSError:
        return False


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)  # Ausgabe sofort sichtbar, auch im Hintergrund
    a = einstellungen(argv)
    if a.status or a.beenden:
        port = laufender_port(a.port)
        if port is None:
            print("Standardgerichte prüfen läuft nicht.")
        elif a.status:
            print(f"Standardgerichte prüfen läuft: http://127.0.0.1:{port}/")
        else:
            print("Standardgerichte prüfen ist beendet." if beenden(port) else f"Beenden hat nicht geklappt (Port {port}).")
        return
    z = Zustand(a.daten, a.laeufe, a.eingerichtet)
    for port in range(a.port, a.port + 10):
        if laeuft_schon(port):
            print(f"Standardgerichte prüfen läuft schon: http://127.0.0.1:{port}")
            if not a.kein_browser:
                webbrowser.open(f"http://127.0.0.1:{port}/")
            return
        try:
            server = Server(("127.0.0.1", port), handler_fuer(z, port))
            break
        except OSError:
            continue
    else:
        sys.exit(f"Kein freier Port zwischen {a.port} und {a.port + 9}.")
    url = f"http://127.0.0.1:{port}/"
    print(f"Standardgerichte prüfen läuft: {url}")
    print(f"  Prüfungen: {a.daten}" + ("" if a.eingerichtet else "  (noch nicht gewählt, die Startseite fragt danach)"))
    print(f"  Läufe:     {a.laeufe or '(kein Ordner; Läufe lassen sich im Browser hochladen)'}")
    print("  Beenden:   dieses Fenster schließen, Strg+C, „Tool beenden“ auf der Startseite oder python server.py --beenden")
    if not a.kein_browser:
        threading.Timer(0.4, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        print("Standardgerichte prüfen ist beendet.")


if __name__ == "__main__":
    main()
