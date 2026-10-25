"""Erzeugt die Testdaten für den Regressionstest aus einer befüllten Datenbank.

    DATABASE_URL=... python tests/fixtures/erzeugen.py 2026-10-25

Schreibt rohdaten.csv.gz (alle Beobachtungen) und erwartet.json (Berechnungsergebnis zum Stichtag).
Nur nach bewusst geänderten Regeln neu erzeugen und die Änderung im Commit begründen.
"""
import csv
import gzip
import hashlib
import json
import os
import sys

from fruehwarn import db
from fruehwarn.berechnung import berechne

HIER = os.path.dirname(os.path.abspath(__file__))


def fingerabdruck(zeilen):
    return hashlib.sha256(json.dumps(zeilen, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def main(stichtag: str) -> None:
    db.lade_env()
    with db.verbinden() as conn:
        S = db.reihen_laden(conn)
    with gzip.open(os.path.join(HIER, "rohdaten.csv.gz"), "wt", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["reihe_id", "datum", "wert"])
        for rid in sorted(S):
            for d, v in S[rid].items():
                w.writerow([rid, d.strftime("%Y-%m-%d"), repr(float(v))])
    erg = berechne(S, stichtag)
    erwartet = dict(stichtag=stichtag, ampel=erg["ampel"], indikatoren=erg["indikatoren"], risiko=erg["risiko"],
                    zusammenfassung=erg["zusammenfassung"],
                    fingerabdruck={k: fingerabdruck(erg[k]) for k in ("verlauf", "ampel_verlauf", "risiko_verlauf")})
    json.dump(erwartet, open(os.path.join(HIER, "erwartet.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("geschrieben:", sum(len(s) for s in S.values()), "Beobachtungen")


if __name__ == "__main__":
    main(sys.argv[1])
