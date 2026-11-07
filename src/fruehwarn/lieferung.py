#!/usr/bin/env python3
"""Prüfen und Vergleichen der Dashboard-Lieferung. Nur Standardbibliothek.

GitHub Actions liefert die Datensätze auf den Branch `daten` (dashboard/). Die geplante Claude-Aufgabe
holt dieses Skript aus `main` – nicht aus `daten`, damit die Lieferung nicht ihr eigenes Prüfwerkzeug
mitbringt – und führt es ohne Installation aus:

    python3 lieferung.py pruefen <lieferung> [--herkunft <repo>]  # Exit 0 = veröffentlichen erlaubt
    python3 lieferung.py vergleichen <dashboard> <lieferung>      # Markdown-Bericht auf stdout
    python3 lieferung.py bericht <dashboard> <lieferung> <ordner> # Prüfung + Vergleich als <ordner>/<Datum>.md;
                                                                  # gibt nur eine Zusammenfassungszeile aus

`pruefen` entscheidet deterministisch, ob veröffentlicht wird; die Aufgabe übernimmt das Ergebnis nur.
`bericht` schreibt den vollständigen Bericht direkt in die Datei, damit Inhalte aus dem Dashboard nicht
in den Kontext des Sprachmodells gelangen.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import sys

MANIFEST_SCHEMA = 1
# Das Dashboard wird wöchentlich (samstags) veröffentlicht, gerechnet wird täglich (ADR 0002).
# Ein ausgefallener Lauf am Samstag soll die Woche nicht blockieren: Der Stichtag darf bis zu
# MAX_ALTER_TAGE zurückliegen, der Zeitstempel entsprechend einen Tag mehr.
MAX_ALTER_TAGE = 3
MAX_ALTER_STUNDEN = (MAX_ALTER_TAGE + 1) * 24
ERLAUBTE_STATUS = {"ok", "teilweise"}
ZEITZONE = "Europe/Berlin"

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


def heute_berlin(jetzt: dt.datetime | None = None) -> dt.date:
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
        return jetzt.astimezone(ZoneInfo(ZEITZONE)).date()
    except Exception:  # ohne Zeitzonendaten: UTC-Datum (morgens identisch mit dem Berliner Datum)
        return jetzt.astimezone(dt.timezone.utc).date()


# ---------------------------------------------------------------------------
# Manifest prüfen
# ---------------------------------------------------------------------------
def _sicher(x, n: int = 40) -> str:
    """Wert aus dem Manifest für Meldungen: nur harmlose Zeichen, gekürzt. Die Meldungen landen im Kontext
    der Veröffentlichungs-Aufgabe; Text aus der Lieferung soll dort nichts anstoßen können."""
    s = "".join(c if c.isascii() and (c.isalnum() or c in " ._-+") else "_" for c in str(x))
    return s[:n]


def pruefen(ordner: str, jetzt: dt.datetime | None = None) -> list[str]:
    """Liefert die Liste der Gründe gegen eine Veröffentlichung; leer heißt: veröffentlichen erlaubt.
    Veröffentlicht wird nur eine Lieferung aus einem erfolgreichen Lauf, deren Stichtag höchstens
    MAX_ALTER_TAGE vor heute (Europe/Berlin) liegt."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    pfad = os.path.join(ordner, "manifest.json")
    try:
        m = json.load(open(pfad, encoding="utf-8"))
        if not isinstance(m, dict):
            raise ValueError("kein JSON-Objekt")
    except (OSError, ValueError) as e:
        return [f"manifest.json nicht lesbar ({type(e).__name__})"]
    gruende = []
    if m.get("schema") != MANIFEST_SCHEMA:
        gruende.append(f"Manifest-Schema {_sicher(m.get('schema'))} statt {MANIFEST_SCHEMA}")
    lauf = m.get("lauf") if isinstance(m.get("lauf"), dict) else {}
    if lauf.get("status") not in ERLAUBTE_STATUS:
        gruende.append(f"letzter Lauf hat Status „{_sicher(lauf.get('status'))}“")
    heute = heute_berlin(jetzt)
    try:
        stichtag = dt.date.fromisoformat(str(m.get("stichtag")))
        if stichtag > heute:
            gruende.append(f"Stichtag {stichtag} liegt nach heute {heute}")
        elif (heute - stichtag).days > MAX_ALTER_TAGE:
            gruende.append(f"Stichtag {stichtag} ist {(heute - stichtag).days} Tage alt "
                           f"(Grenze {MAX_ALTER_TAGE}, heute {heute})")
    except ValueError:
        gruende.append(f"Stichtag „{_sicher(m.get('stichtag'))}“ fehlt oder ist ungültig")
    try:
        erstellt = dt.datetime.strptime(m["erstellt"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        alter = (jetzt - erstellt).total_seconds() / 3600
        if alter > MAX_ALTER_STUNDEN:
            gruende.append(f"Lieferung ist {alter:.0f} Stunden alt (Grenze {MAX_ALTER_STUNDEN})")
        elif alter < -1:
            gruende.append("Lieferung trägt einen Zeitstempel in der Zukunft")
    except (KeyError, TypeError, ValueError):
        gruende.append("Zeitstempel „erstellt“ fehlt oder ist ungültig")
    datensaetze = m.get("datensaetze") if isinstance(m.get("datensaetze"), dict) else {}
    for name in SCHLUESSEL:
        eintrag = datensaetze.get(name)
        if not isinstance(eintrag, dict):
            gruende.append(f"{name}: fehlt im Manifest")
            continue
        # Geprüft wird genau die Datei, die die Aufgabe hochlädt (<name>.json), nie ein anderer Pfad
        if eintrag.get("datei") != f"{name}.json":
            gruende.append(f"{name}: Manifest nennt Datei „{_sicher(eintrag.get('datei'))}“ statt {name}.json")
            continue
        try:
            inhalt = open(os.path.join(ordner, f"{name}.json"), "rb").read()
        except OSError:
            gruende.append(f"{name}: Datei {name}.json fehlt")
            continue
        if hashlib.sha256(inhalt).hexdigest() != eintrag.get("sha256"):
            gruende.append(f"{name}: Prüfsumme stimmt nicht")
        elif not eintrag.get("zeilen"):
            gruende.append(f"{name}: leer")
    return gruende


HERKUNFT_AUTOR = "github-actions[bot]"
HERKUNFT_BETREFF = "Daten: Stichtag "


def herkunft_pruefen(repo: str) -> list[str]:
    """Prüft, dass der letzte Commit, der dashboard/ geändert hat, von GitHub Actions stammt (Autor und
    Betreff des Lieferschritts). Das fängt Fehlgriffe anderer Aufgaben ab; gefälscht werden kann es von
    jedem mit Schreibrecht auf den Branch (Restrisiko, ADR 0003)."""
    import subprocess

    def git(*args):
        return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=30)

    r = git("log", "-1", "--format=%H%x1f%an%x1f%s", "--", "dashboard")
    if r.returncode != 0 or not r.stdout.strip():
        return ["Herkunft nicht prüfbar: kein Commit für dashboard/ gefunden"]
    sha, autor, betreff = (r.stdout.strip().split("\x1f") + ["", ""])[:3]
    s = git("rev-parse", "--git-path", "shallow")
    if s.returncode == 0:
        pfad = s.stdout.strip()
        pfad = pfad if os.path.isabs(pfad) else os.path.join(repo, pfad)
        if os.path.exists(pfad) and sha in open(pfad, encoding="utf-8").read().split():
            return ["Herkunft nicht prüfbar: Historie des Klons zu kurz (tiefer klonen)"]
    if autor != HERKUNFT_AUTOR or not betreff.startswith(HERKUNFT_BETREFF):
        return [f"letzte Änderung an dashboard/ stammt nicht vom Tageslauf (Autor „{_sicher(autor)}“)"]
    return []


# ---------------------------------------------------------------------------
# Vergleichen
# ---------------------------------------------------------------------------
def _zeilen(pfad: str) -> list[dict]:
    daten = json.load(open(pfad, encoding="utf-8"))
    if isinstance(daten, dict) and isinstance(daten.get("rows"), list):
        return daten["rows"]
    if isinstance(daten, list):
        return daten
    raise ValueError(f"unbekanntes Format in {os.path.basename(pfad)}")


def _gleich(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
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
    return dict(zeilen_alt=len(alt), zeilen_neu=len(neu), doppelt_alt=len(alt) - len(a), doppelt_neu=len(neu) - len(n),
                nur_alt=nur_alt, nur_neu=nur_neu, felder=felder)


def _abweichend(r: dict) -> bool:
    return bool(r["nur_alt"] or r["nur_neu"] or r["felder"] or r["doppelt_alt"] or r["doppelt_neu"])


def _kurz(x, n=60) -> str:
    s = json.dumps(x, ensure_ascii=False) if not isinstance(x, str) else x
    return s if len(s) <= n else s[: n - 1] + "…"


def _schl(k: tuple) -> str:
    return " / ".join(str(x) for x in k)


def vergleichen(alt_ordner: str, neu_ordner: str) -> tuple[bool, str]:
    """Vergleicht die Dashboard-Datensätze (alt) mit der Lieferung (neu). Liefert (identisch, Markdown).
    Die erste Zeile des Markdown ist das Ergebnis und enthält keine Inhalte aus den Datensätzen."""
    ergebnisse, fehlend = {}, {}
    for name, schluessel in SCHLUESSEL.items():
        pa, pn = os.path.join(alt_ordner, f"{name}.json"), os.path.join(neu_ordner, f"{name}.json")
        if not (os.path.exists(pa) and os.path.exists(pn)):
            fehlend[name] = "Datei fehlt"
            continue
        try:
            ergebnisse[name] = vergleiche_datensatz(_zeilen(pa), _zeilen(pn), schluessel)
        except (OSError, ValueError) as e:
            fehlend[name] = f"nicht lesbar ({type(e).__name__})"
    abweichend = [k for k, r in ergebnisse.items() if _abweichend(r)]
    identisch = not abweichend and not fehlend

    z = []
    if identisch:
        z.append(f"**Ergebnis: identisch** – alle {len(SCHLUESSEL)} Datensätze stimmen Zeile für Zeile überein.")
    else:
        teile = []
        if abweichend:
            teile.append(f"abweichend in {len(abweichend)} von {len(SCHLUESSEL)} Datensätzen ({', '.join(abweichend)})")
        if fehlend:
            teile.append(f"nicht verglichen: {', '.join(fehlend)}")
        z.append("**Ergebnis: " + "; ".join(teile) + "**")
    z.append("")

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
        z.append(f"| {label} | {_kurz(wert(alt_ordner, datei, zid, feld))} | {_kurz(wert(neu_ordner, datei, zid, feld))} |")
    z.append("")

    z += ["| Datensatz | Zeilen Dashboard | Zeilen Lieferung | doppelt | nur Dashboard | nur Lieferung | abweichende Felder |",
          "|---|---|---|---|---|---|---|"]
    for name, r in ergebnisse.items():
        z.append(f"| {name} | {r['zeilen_alt']} | {r['zeilen_neu']} | {r['doppelt_alt']} / {r['doppelt_neu']} | "
                 f"{len(r['nur_alt'])} | {len(r['nur_neu'])} | {len(r['felder'])} |")
    for name, grund in fehlend.items():
        z.append(f"| {name} | – | – | – | – | – | {grund} |")

    for name in abweichend:
        r = ergebnisse[name]
        z += ["", f"### {name}"]
        if r["doppelt_alt"] or r["doppelt_neu"]:
            z.append(f"- Doppelte Schlüssel: Dashboard {r['doppelt_alt']}, Lieferung {r['doppelt_neu']}")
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


def bericht(alt_ordner: str, neu_ordner: str, ziel_ordner: str, jetzt: dt.datetime | None = None) -> tuple[str, str]:
    """Schreibt Prüfung und Vergleich als <ziel_ordner>/<Datum>.md. Liefert (Pfad, Zusammenfassungszeile)."""
    datum = heute_berlin(jetzt).isoformat()
    gruende = pruefen(neu_ordner, jetzt)
    manifest = "MANIFEST OK" if not gruende else "MANIFEST FEHLER: " + "; ".join(gruende)
    _, md = vergleichen(alt_ordner, neu_ordner)
    os.makedirs(ziel_ordner, exist_ok=True)
    pfad = os.path.join(ziel_ordner, f"{datum}.md")
    with open(pfad, "w", encoding="utf-8") as fh:
        fh.write(f"# Vergleich {datum}\n\nManifest: {manifest}\n\n{md}")
    ergebnis = md.splitlines()[0].replace("**", "")
    return pfad, f"Probelauf {datum}: {ergebnis}; {manifest}"


def main(argv: list[str]) -> int:
    if argv[:1] == ["pruefen"] and (len(argv) == 2 or (len(argv) == 4 and argv[2] == "--herkunft")):
        gruende = pruefen(argv[1])
        if len(argv) == 4:
            gruende += herkunft_pruefen(argv[3])
        if gruende:
            print("MANIFEST FEHLER: " + "; ".join(gruende))
            return 1
        m = json.load(open(os.path.join(argv[1], "manifest.json"), encoding="utf-8"))
        lauf_id = m["lauf"].get("id")
        lauf_id = lauf_id if isinstance(lauf_id, int) and not isinstance(lauf_id, bool) else "?"
        # Nur geprüfte Felder ausgeben: Stichtag und Zeitstempel sind validiert, Status ist ok/teilweise
        print(f"MANIFEST OK: Stichtag {m['stichtag']}, Lauf {lauf_id} ({m['lauf']['status']}), "
              f"erstellt {m['erstellt']}")
        return 0
    if len(argv) == 3 and argv[0] == "vergleichen":
        _, md = vergleichen(argv[1], argv[2])
        print(md, end="")
        return 0
    if len(argv) == 4 and argv[0] == "bericht":
        _, zeile = bericht(argv[1], argv[2], argv[3])
        print(zeile)
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
