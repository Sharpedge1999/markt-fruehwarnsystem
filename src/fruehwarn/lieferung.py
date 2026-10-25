#!/usr/bin/env python3
"""Prüfen und Vergleichen der Dashboard-Lieferung. Nur Standardbibliothek.

Die Datei wird von GitHub Actions auf den Branch `daten` kopiert (werkzeuge/lieferung.py), damit die
geplante Claude-Aufgabe sie ohne Installation ausführen kann:

    python3 lieferung.py pruefen <ordner>              # Manifest prüfen; Exit 0 = veröffentlichen erlaubt
    python3 lieferung.py vergleichen <alt> <neu>       # Markdown-Bericht: Dashboard (alt) vs. Lieferung (neu)

`pruefen` entscheidet deterministisch, ob veröffentlicht wird; die Aufgabe übernimmt das Ergebnis nur.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import sys

MANIFEST_SCHEMA = 1
MAX_ALTER_STUNDEN = 30          # älter = gestern nicht gelaufen; dann nicht veröffentlichen
ERLAUBTE_STATUS = {"ok", "teilweise"}

# Datensätze, die die geplante Aufgabe täglich veröffentlicht, und ihr Schlüssel je Zeile.
# bewertung ändert sich nur nach einem neuen Rücktest und wird nicht täglich veröffentlicht.
SCHLUESSEL = {
    "ampel": ("id",),
    "indikatoren": ("id",),
    "risiko": ("id",),
    "verlauf": ("id", "datum"),
    "ampel_verlauf": ("datum",),
    "risiko_verlauf": ("datum",),
    "sammelreihen": ("reihe", "datum"),
}
BEISPIELE = 8  # Abweichungen, die je Datensatz im Bericht ausgeschrieben werden


# ---------------------------------------------------------------------------
# Manifest prüfen
# ---------------------------------------------------------------------------
def pruefen(ordner: str, jetzt: dt.datetime | None = None) -> list[str]:
    """Liefert die Liste der Gründe gegen eine Veröffentlichung; leer heißt: veröffentlichen erlaubt."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    pfad = os.path.join(ordner, "manifest.json")
    try:
        m = json.load(open(pfad, encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"manifest.json nicht lesbar: {e}"]
    gruende = []
    if m.get("schema") != MANIFEST_SCHEMA:
        gruende.append(f"Manifest-Schema {m.get('schema')} statt {MANIFEST_SCHEMA}")
    lauf = m.get("lauf") or {}
    if lauf.get("status") not in ERLAUBTE_STATUS:
        gruende.append(f"letzter Lauf hat Status „{lauf.get('status')}“")
    try:
        erstellt = dt.datetime.strptime(m["erstellt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        alter = (jetzt - erstellt).total_seconds() / 3600
        if alter > MAX_ALTER_STUNDEN:
            gruende.append(f"Lieferung ist {alter:.0f} Stunden alt (Grenze {MAX_ALTER_STUNDEN})")
        elif alter < -1:
            gruende.append("Lieferung trägt einen Zeitstempel in der Zukunft")
    except (KeyError, TypeError, ValueError):
        gruende.append("Zeitstempel „erstellt“ fehlt oder ist ungültig")
    datensaetze = m.get("datensaetze") or {}
    for name in SCHLUESSEL:
        eintrag = datensaetze.get(name)
        if not eintrag:
            gruende.append(f"{name}: fehlt im Manifest")
            continue
        try:
            inhalt = open(os.path.join(ordner, eintrag["datei"]), "rb").read()
        except OSError:
            gruende.append(f"{name}: Datei {eintrag.get('datei')} fehlt")
            continue
        if hashlib.sha256(inhalt).hexdigest() != eintrag.get("sha256"):
            gruende.append(f"{name}: Prüfsumme stimmt nicht")
        elif not eintrag.get("zeilen"):
            gruende.append(f"{name}: leer")
    return gruende


# ---------------------------------------------------------------------------
# Vergleichen
# ---------------------------------------------------------------------------
def _zeilen(pfad: str) -> list[dict]:
    daten = json.load(open(pfad, encoding="utf-8"))
    return daten.get("rows", []) if isinstance(daten, dict) else daten


def _gleich(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(a, b, rel_tol=0, abs_tol=1e-9)
    return a == b


def vergleiche_datensatz(alt: list[dict], neu: list[dict], schluessel: tuple[str, ...]) -> dict:
    a = {tuple(z.get(k) for k in schluessel): z for z in alt}
    n = {tuple(z.get(k) for k in schluessel): z for z in neu}
    nur_alt = sorted(set(a) - set(n), key=str)
    nur_neu = sorted(set(n) - set(a), key=str)
    felder = []
    for k in sorted(set(a) & set(n), key=str):
        for f in sorted(set(a[k]) | set(n[k])):
            if not _gleich(a[k].get(f), n[k].get(f)):
                felder.append((k, f, a[k].get(f), n[k].get(f)))
    return dict(zeilen_alt=len(a), zeilen_neu=len(n), nur_alt=nur_alt, nur_neu=nur_neu, felder=felder)


def _kurz(x, n=60) -> str:
    s = json.dumps(x, ensure_ascii=False) if not isinstance(x, str) else x
    return s if len(s) <= n else s[: n - 1] + "…"


def _schl(k: tuple) -> str:
    return " / ".join(str(x) for x in k)


def vergleichen(alt_ordner: str, neu_ordner: str) -> tuple[bool, str]:
    """Vergleicht die Dashboard-Datensätze (alt) mit der Lieferung (neu). Liefert (identisch, Markdown)."""
    ergebnisse, fehlend = {}, []
    for name, schluessel in SCHLUESSEL.items():
        pa, pn = os.path.join(alt_ordner, f"{name}.json"), os.path.join(neu_ordner, f"{name}.json")
        if not (os.path.exists(pa) and os.path.exists(pn)):
            fehlend.append(name)
            continue
        ergebnisse[name] = vergleiche_datensatz(_zeilen(pa), _zeilen(pn), schluessel)
    abweichend = [k for k, r in ergebnisse.items() if r["nur_alt"] or r["nur_neu"] or r["felder"]]
    identisch = not abweichend and not fehlend

    z = []
    if identisch:
        z.append("**Ergebnis: identisch** – alle 7 Datensätze stimmen Zeile für Zeile überein.")
    else:
        teile = []
        if abweichend:
            teile.append(f"abweichend in {len(abweichend)} von {len(SCHLUESSEL)} Datensätzen ({', '.join(abweichend)})")
        if fehlend:
            teile.append(f"nicht verglichen: {', '.join(fehlend)}")
        z.append("**Ergebnis: " + "; ".join(teile) + "**")
    z.append("")

    # Kernwerte nebeneinander
    def wert(ordner, datei, zid, feld):
        try:
            for r in _zeilen(os.path.join(ordner, datei)):
                if r.get("id") == zid:
                    return r.get(feld)
        except (OSError, ValueError):
            pass
        return None

    z += ["| Kernwert | Dashboard | Lieferung |", "|---|---|---|"]
    for label, datei, zid, feld in [("Stand", "ampel.json", "gesamt", "stand"),
                                    ("Gesamtampel", "ampel.json", "gesamt", "status"),
                                    ("Stabilität", "ampel.json", "stabilitaet", "status"),
                                    ("Überhitzung", "ampel.json", "ueberhitzung", "status"),
                                    ("Stimmung", "ampel.json", "sentiment", "score"),
                                    ("Risiko ≥ 10 %", "risiko.json", "p10", "wert"),
                                    ("Risiko ≥ 20 %", "risiko.json", "p20", "wert")]:
        z.append(f"| {label} | {wert(alt_ordner, datei, zid, feld)} | {wert(neu_ordner, datei, zid, feld)} |")
    z.append("")

    z += ["| Datensatz | Zeilen Dashboard | Zeilen Lieferung | nur Dashboard | nur Lieferung | abweichende Felder |",
          "|---|---|---|---|---|---|"]
    for name, r in ergebnisse.items():
        z.append(f"| {name} | {r['zeilen_alt']} | {r['zeilen_neu']} | {len(r['nur_alt'])} | {len(r['nur_neu'])} | {len(r['felder'])} |")
    for name in fehlend:
        z.append(f"| {name} | – | – | – | – | Datei fehlt |")

    for name in abweichend:
        r = ergebnisse[name]
        z += ["", f"### {name}"]
        if r["nur_alt"]:
            z.append("- Nur im Dashboard: " + ", ".join(_schl(k) for k in r["nur_alt"][:BEISPIELE])
                     + (f" … (+{len(r['nur_alt']) - BEISPIELE})" if len(r["nur_alt"]) > BEISPIELE else ""))
        if r["nur_neu"]:
            z.append("- Nur in der Lieferung: " + ", ".join(_schl(k) for k in r["nur_neu"][:BEISPIELE])
                     + (f" … (+{len(r['nur_neu']) - BEISPIELE})" if len(r["nur_neu"]) > BEISPIELE else ""))
        for k, f, va, vn in r["felder"][:BEISPIELE]:
            z.append(f"- {_schl(k)} · {f}: Dashboard {_kurz(va)} → Lieferung {_kurz(vn)}")
        if len(r["felder"]) > BEISPIELE:
            z.append(f"- … und {len(r['felder']) - BEISPIELE} weitere abweichende Felder")
    return identisch, "\n".join(z) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "pruefen":
        gruende = pruefen(argv[1])
        if gruende:
            print("MANIFEST FEHLER: " + "; ".join(gruende))
            return 1
        m = json.load(open(os.path.join(argv[1], "manifest.json"), encoding="utf-8"))
        print(f"MANIFEST OK: Stichtag {m.get('stichtag')}, Lauf {m['lauf'].get('id')} ({m['lauf'].get('status')}), "
              f"erstellt {m.get('erstellt')}")
        return 0
    if len(argv) == 3 and argv[0] == "vergleichen":
        _, bericht = vergleichen(argv[1], argv[2])
        print(bericht, end="")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
