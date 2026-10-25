"""Export der Dashboard-Datensätze aus der Datenbank als JSON, samt Manifest.

    fruehwarn export --out <ordner>

Schreibt ampel, indikatoren, verlauf, ampel_verlauf, sammelreihen, risiko, risiko_verlauf und
bewertung als <name>.json – genau die Datensätze des Claude-Dashboards – und manifest.json.
GitHub Actions liefert den Ordner auf den Branch `daten`; die geplante Claude-Aufgabe prüft das
Manifest und veröffentlicht nur dann (ADR 0001). Sie verbindet sich nie mit der Datenbank.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys

import psycopg

DATENSAETZE = ["ampel", "indikatoren", "verlauf", "ampel_verlauf", "sammelreihen", "risiko", "risiko_verlauf", "bewertung"]
MANIFEST_SCHEMA = 1
FRISTEN = {"täglich": 7, "wöchentlich": 16, "monatlich": 80, "quartalsweise": 270}  # Tage bis „veraltet“

_SQL = {
    "ampel": "select daten from stand_ampel where stichtag = (select max(stichtag) from stand_ampel) order by pos",
    "indikatoren": "select daten from stand_indikator where stichtag = (select max(stichtag) from stand_indikator) order by pos",
    "risiko": "select daten from stand_risiko where stichtag = (select max(stichtag) from stand_risiko) order by pos",
    "bewertung": "select daten from bewertung order by pos",
}


def _d(x):
    return x.strftime("%Y-%m-%d")


def _int(x):
    return None if x is None else int(x)


def datensaetze(conn) -> dict[str, list[dict]]:
    out = {}
    with conn.cursor() as cur:
        for name, sql in _SQL.items():
            cur.execute(sql)
            out[name] = [r[0] for r in cur.fetchall()]
        cur.execute("select id, datum, wert from verlauf order by id, datum")
        out["verlauf"] = [dict(id=i, datum=_d(d), wert=w) for i, d, w in cur.fetchall()]
        cur.execute("""select datum, gesamt, stabilitaet, ueberhitzung, sentiment, sentiment_index, rot_stab, gelb_stab, n_stab
                       from ampel_verlauf order by datum""")
        out["ampel_verlauf"] = [dict(datum=_d(r[0]), gesamt=r[1], stabilitaet=r[2], ueberhitzung=r[3], sentiment=r[4],
                                     sentiment_index=r[5], rot_stab=_int(r[6]), gelb_stab=_int(r[7]), n_stab=_int(r[8]))
                                for r in cur.fetchall()]
        cur.execute("""select datum, zustand, p10, basis10, eintritt10, p20, basis20, eintritt20
                       from risiko_verlauf order by datum""")
        out["risiko_verlauf"] = [dict(datum=_d(r[0]), zustand=int(r[1]), p10=r[2], basis10=r[3], eintritt10=_int(r[4]),
                                      p20=r[5], basis20=r[6], eintritt20=_int(r[7])) for r in cur.fetchall()]
        # Selbst gesammelte Reihen im Format des Dashboards (reihe, datum, wert1..wert3)
        sammel = []
        cur.execute("""select t.datum, t.wert, e.wert, i.wert from beobachtung t
                       left join beobachtung e on e.reihe_id = 'cboe:putcall_equity' and e.datum = t.datum
                       left join beobachtung i on i.reihe_id = 'cboe:putcall_index' and i.datum = t.datum
                       where t.reihe_id = 'cboe:putcall_total' order by t.datum""")
        sammel += [dict(reihe="putcall", datum=_d(d), wert1=a, wert2=b, wert3=c) for d, a, b, c in cur.fetchall()]
        cur.execute("""select b.datum, b.wert, n.wert, s.wert from beobachtung b
                       join beobachtung n on n.reihe_id = 'aaii:neutral' and n.datum = b.datum
                       join beobachtung s on s.reihe_id = 'aaii:bearish' and s.datum = b.datum
                       where b.reihe_id = 'aaii:bullish' order by b.datum""")
        sammel += [dict(reihe="aaii", datum=_d(d), wert1=a, wert2=b, wert3=c) for d, a, b, c in cur.fetchall()]
        cur.execute("""select r.datum, r.wert, s.wert from beobachtung r
                       join beobachtung s on s.reihe_id = 'alphavantage:SPY' and s.datum = r.datum
                       where r.reihe_id = 'alphavantage:RSP' order by r.datum""")
        sammel += [dict(reihe="breite", datum=_d(d), wert1=a, wert2=b, wert3=None) for d, a, b in cur.fetchall()]
        out["sammelreihen"] = sorted(sammel, key=lambda r: (r["reihe"], r["datum"]))
    return out


def _zeit(x):
    return x.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if x else None


def manifest_kopf(conn, heute: dt.date | None = None) -> dict:
    """Lauf, Stichtag und Datenfrische für das Manifest. Der Veröffentlicher entscheidet daran,
    ob er die Datensätze ins Dashboard übernimmt."""
    heute = heute or dt.date.today()
    with conn.cursor() as cur:
        cur.execute("select id, status, ausloeser, gestartet, beendet, quellen from lauf order by id desc limit 1")
        z = cur.fetchone()
        cur.execute("select max(stichtag) from stand_ampel")
        stichtag = cur.fetchone()[0]
        cur.execute("select id, frequenz, letzte_beobachtung from reihe order by id")
        reihen = cur.fetchall()
    lauf = None
    if z:
        quellen = z[5] or {}
        lauf = dict(id=z[0], status=z[1], ausloeser=z[2], gestartet=_zeit(z[3]), beendet=_zeit(z[4]),
                    quellen={k: v.get("status") for k, v in quellen.items()})
    veraltet = [dict(id=i, frequenz=f, letzte=_d(d) if d else None) for i, f, d in reihen
                if d is None or (heute - d).days > FRISTEN.get(f, 60)]
    return dict(lauf=lauf, stichtag=_d(stichtag) if stichtag else None, veraltete_reihen=veraltet)


def exportieren(conn, ordner: str) -> dict[str, int]:
    os.makedirs(ordner, exist_ok=True)
    daten = datensaetze(conn)
    dateien = {}
    for name in DATENSAETZE:
        inhalt = json.dumps(daten[name], ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        with open(os.path.join(ordner, f"{name}.json"), "wb") as fh:
            fh.write(inhalt)
        dateien[name] = dict(datei=f"{name}.json", zeilen=len(daten[name]), sha256=hashlib.sha256(inhalt).hexdigest())
    manifest = dict(schema=MANIFEST_SCHEMA, erstellt=_zeit(dt.datetime.now(dt.timezone.utc)),
                    code=os.environ.get("GITHUB_SHA"), **manifest_kopf(conn), datensaetze=dateien)
    with open(os.path.join(ordner, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
    return {k: len(v) for k, v in daten.items()}


if __name__ == "__main__":
    ziel = sys.argv[1] if len(sys.argv) > 1 else "export"
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, prepare_threshold=None) as c:
        print(json.dumps(exportieren(c, ziel)))
