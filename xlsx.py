"""Kleiner Excel-Schreiber (.xlsx) ohne Zusatzpakete.

Schreibt Tabellenblätter mit fetter, fixierter Kopfzeile und Autofilter.
Zahlen bleiben Zahlen, alles andere wird als Text geschrieben.
"""

from __future__ import annotations

import io
import re
import zipfile
from typing import Any
from xml.sax.saxutils import escape

_UNGUELTIG = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")


def _spalte(n: int) -> str:
    name = ""
    n += 1
    while n:
        n, rest = divmod(n - 1, 26)
        name = chr(65 + rest) + name
    return name


def _zelle(ref: str, wert: Any, stil: int) -> str:
    s = f' s="{stil}"' if stil else ""
    if isinstance(wert, bool):
        wert = "WAHR" if wert else "FALSCH"
    if isinstance(wert, (int, float)):
        return f'<c r="{ref}"{s}><v>{wert}</v></c>'
    text = _UNGUELTIG.sub("", "" if wert is None else str(wert))[:32000]
    return f'<c r="{ref}" t="inlineStr"{s}><is><t xml:space="preserve">{escape(text)}</t></is></c>'


def _blatt(kopf: list[str], zeilen: list[list[Any]]) -> str:
    breiten = [min(60, max([len(str(k))] + [len(str(z[i])) if i < len(z) and z[i] is not None else 0 for z in zeilen[:500]]) + 2)
               for i, k in enumerate(kopf)]
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{b}" customWidth="1"/>' for i, b in enumerate(breiten))
    reihen = ['<row r="1">' + "".join(_zelle(f"{_spalte(i)}1", k, 1) for i, k in enumerate(kopf)) + "</row>"]
    for r, zeile in enumerate(zeilen, start=2):
        reihen.append(f'<row r="{r}">' + "".join(_zelle(f"{_spalte(i)}{r}", w, 0) for i, w in enumerate(zeile)) + "</row>")
    ende = f"{_spalte(max(len(kopf), 1) - 1)}{max(len(zeilen) + 1, 1)}"
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{cols}</cols><sheetData>{"".join(reihen)}</sheetData><autoFilter ref="A1:{ende}"/></worksheet>')


def schreibe(blaetter: list[tuple[str, list[str], list[list[Any]]]]) -> bytes:
    """blaetter: [(Name, Kopfzeile, Zeilen), ...] -> Inhalt einer .xlsx-Datei."""
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        n = len(blaetter)
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(n))
                   + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   "</Relationships>")
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(name[:31])}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, (name, _, _) in enumerate(blaetter))
                   + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(n))
                   + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                   "</Relationships>")
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Standard" xfId="0" builtinId="0"/></cellStyles>'
                   "</styleSheet>")
        for i, (_, kopf, zeilen) in enumerate(blaetter):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", _blatt(kopf, zeilen))
    return puffer.getvalue()
