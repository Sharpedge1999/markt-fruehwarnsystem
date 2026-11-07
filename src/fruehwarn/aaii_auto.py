#!/usr/bin/env python3
"""Prüfung für die automatische AAII-Erfassung. Nur Standardbibliothek.

Die geplante Claude-Aufgabe „AAII erfassen (automatisch)“ liest die Wochenwerte per WebFetch von
aaii.com, schreibt sie als JSON und lässt dieses Skript entscheiden. Bei neuen Werten legt das Skript
eine Eingangsdatei an; die Aufgabe pusht sie auf den Branch `daten`, und der nächste Tageslauf von
GitHub Actions übernimmt sie in die Datenbank (ADR 0003). Die Aufgabe holt das Skript aus `main`.

    python3 aaii_auto.py pruefen <eingabe.json> <sammelreihen.json> <eingang-ordner> <protokoll.txt>

eingabe.json:  {"datum": "JJJJ-MM-TT", "bullisch": 37.8, "neutral": 20.7, "baerisch": 41.4,
                "vorwoche": {"datum": "JJJJ-MM-TT", "bullisch": ..., "neutral": ..., "baerisch": ...}}
sammelreihen.json: Datensatz aus der Lieferung (Branch daten, dashboard/sammelreihen.json)
eingang-ordner:    bei NEU oder KORREKTUR wird dort <Woche>.json geschrieben
protokoll.txt:     jede Entscheidung wird mit Zeitstempel angehängt, auch VORHANDEN und UNGÜLTIG

Gibt genau eine Zeile aus. Exit-Codes:
    0  NEU oder KORREKTUR – Eingangsdatei ist geschrieben
    10 VORHANDEN – die Woche ist mit denselben Werten gespeichert, nichts zu tun
    3  NICHT AKTUELL – die Seite zeigt noch keine Werte dieser Woche
    1  UNGÜLTIG – Eingabe unplausibel oder Vorwoche weicht ab; nichts eintragen
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

MAX_ALTER_TAGE = 6       # Donnerstag/Freitag nach dem Wochenstichtag (Mittwoch): 1–2 Tage
TOLERANZ = 0.05          # Prozentpunkte beim Abgleich mit gespeicherten Werten
FELDER = ("bullisch", "neutral", "baerisch")


class Ungueltig(ValueError):
    pass


def heute_berlin() -> dt.date:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Europe/Berlin")).date()
    except Exception:
        return dt.datetime.now(dt.timezone.utc).date()


def _zahl(x, name: str) -> float:
    try:
        v = float(str(x).replace("%", "").replace(",", ".").strip())
    except ValueError:
        raise Ungueltig(f"{name}: keine Zahl ({x!r})")
    if not 0 <= v <= 100:
        raise Ungueltig(f"{name}: {v} liegt nicht zwischen 0 und 100")
    return round(v, 1)


def _woche(d: dict, wo: str) -> tuple[dt.date, dict]:
    if not isinstance(d, dict):
        raise Ungueltig(f"{wo}: keine Angaben als JSON-Objekt")
    try:
        tag = dt.date.fromisoformat(str(d["datum"]).strip())
    except (KeyError, ValueError):
        raise Ungueltig(f"{wo}: Datum fehlt oder hat nicht das Format JJJJ-MM-TT")
    if tag.weekday() != 2:
        raise Ungueltig(f"{wo}: {tag} ist kein Mittwoch")
    werte = {f: _zahl(d.get(f), f"{wo} {f}") for f in FELDER}
    summe = sum(werte.values())
    if not 99 <= summe <= 101:
        raise Ungueltig(f"{wo}: Summe {summe:.1f} statt rund 100")
    return tag, werte


def gespeichert(sammelreihen: list[dict]) -> dict[str, dict]:
    """AAII-Wochen aus dem Dashboard-Datensatz: wert1 = bullisch, wert2 = neutral, wert3 = bärisch."""
    return {r["datum"]: {"bullisch": r.get("wert1"), "neutral": r.get("wert2"), "baerisch": r.get("wert3")}
            for r in sammelreihen if isinstance(r, dict) and r.get("reihe") == "aaii" and "datum" in r}


def _gleich(a: dict, b: dict) -> bool:
    return all(b.get(f) is not None and abs(float(a[f]) - float(b[f])) <= TOLERANZ for f in FELDER)


def pruefen(eingabe: dict, sammelreihen: list[dict], heute: dt.date) -> tuple[int, str, dict | None]:
    """Liefert (Exit-Code, Zeile, Inhalt der Eingangsdatei oder None)."""
    try:
        tag, werte = _woche(eingabe, "Woche")
    except Ungueltig as e:
        return 1, f"UNGÜLTIG: {e}", None
    if tag > heute:
        return 1, f"UNGÜLTIG: Woche {tag} liegt in der Zukunft", None
    if (heute - tag).days > MAX_ALTER_TAGE:
        return 3, f"NICHT AKTUELL: Seite zeigt Woche {tag} ({(heute - tag).days} Tage alt)", None
    bekannt = gespeichert(sammelreihen)
    hinweis = ""
    vw = eingabe.get("vorwoche")
    if vw:
        try:
            vtag, vwerte = _woche(vw, "Vorwoche")
        except Ungueltig as e:
            return 1, f"UNGÜLTIG: {e}", None
        if vtag != tag - dt.timedelta(days=7):
            return 1, f"UNGÜLTIG: Vorwoche {vtag} liegt nicht 7 Tage vor {tag}", None
        if vtag.isoformat() in bekannt:
            if not _gleich(vwerte, bekannt[vtag.isoformat()]):
                return 1, (f"UNGÜLTIG: Vorwoche {vtag} laut Seite {vwerte}, gespeichert "
                           f"{bekannt[vtag.isoformat()]} – Lesefehler möglich, nichts eingetragen"), None
            hinweis = "; Vorwoche bestätigt"
        else:
            hinweis = f"; Vorwoche {vtag} nicht gespeichert"
    else:
        hinweis = "; ohne Vorwochen-Abgleich"
    text = f"{tag} {werte['bullisch']}/{werte['neutral']}/{werte['baerisch']}"
    alt = bekannt.get(tag.isoformat())
    if alt and _gleich(werte, alt):
        return 10, f"VORHANDEN: {text}{hinweis}", None
    status = "KORREKTUR" if alt else "NEU"
    eingang = {"datum": tag.isoformat(), **{f: werte[f] for f in FELDER}}
    return 0, f"{status}: {text}{hinweis}", eingang


def _protokollieren(pfad: str, code: int, zeile: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(pfad)), exist_ok=True)
    zeit = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(pfad, "a", encoding="utf-8") as fh:
        fh.write(f"{zeit} Exit {code} {zeile}\n")


def main(argv: list[str]) -> int:
    if len(argv) != 5 or argv[0] != "pruefen":
        print(__doc__, file=sys.stderr)
        return 2
    _, pfad_eingabe, pfad_sammel, ordner, protokoll = argv
    try:
        eingabe = json.load(open(pfad_eingabe, encoding="utf-8"))
        sammel = json.load(open(pfad_sammel, encoding="utf-8"))
        sammel = sammel.get("rows", sammel) if isinstance(sammel, dict) else sammel
    except (OSError, ValueError) as e:
        code, zeile, eingang = 1, f"UNGÜLTIG: Datei nicht lesbar ({type(e).__name__})", None
    else:
        try:
            code, zeile, eingang = pruefen(eingabe if isinstance(eingabe, dict) else {},
                                           sammel if isinstance(sammel, list) else [], heute_berlin())
        except Exception as e:  # nie ohne Protokoll enden (ADR 0003)
            code, zeile, eingang = 1, f"UNGÜLTIG: interner Fehler ({type(e).__name__})", None
    if eingang is not None:
        os.makedirs(ordner, exist_ok=True)
        with open(os.path.join(ordner, f"{eingang['datum']}.json"), "w", encoding="utf-8") as fh:
            json.dump(eingang, fh, ensure_ascii=False)
    _protokollieren(protokoll, code, zeile)
    print(zeile)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
