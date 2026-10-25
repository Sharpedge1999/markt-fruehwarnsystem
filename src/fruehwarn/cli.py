"""Kommandozeile: `fruehwarn <befehl>` bzw. `python -m fruehwarn <befehl>`."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

from . import db, lauf
from .export import exportieren

FRISTEN = {"täglich": 7, "wöchentlich": 16, "monatlich": 80, "quartalsweise": 270}  # Tage bis „veraltet“


def _status(conn, markdown: bool) -> str:
    with conn.cursor() as cur:
        cur.execute("""select id, gestartet, beendet, status, ausloeser, quellen, ergebnis, fehler
                       from lauf order by id desc limit 1""")
        lauf = cur.fetchone()
        cur.execute("select id, quelle, frequenz, letzte_beobachtung from reihe order by quelle, id")
        reihen = cur.fetchall()
    heute = dt.date.today()
    veraltet = [(i, q, f, d) for i, q, f, d in reihen
                if d is None or (heute - d).days > FRISTEN.get(f, 60)]
    z = []
    if lauf is None:
        return "Noch kein Lauf protokolliert."
    lid, start, ende, status, ausl, quellen, erg, fehler = lauf
    z.append(f"{'## ' if markdown else ''}Lauf {lid} ({ausl}): {status}, gestartet {start:%Y-%m-%d %H:%M} UTC")
    if erg:
        r = erg.get("risiko", {})
        z.append(f"Gesamtampel **{erg.get('gesamt')}** · Stimmung {erg.get('sentiment')} · "
                 f"Korrekturrisiko ≥ 10 %: {r.get('p10')} % · ≥ 20 %: {r.get('p20')} %" if markdown else
                 f"Gesamtampel {erg.get('gesamt')}, Stimmung {erg.get('sentiment')}, Risiko p10 {r.get('p10')} %, p20 {r.get('p20')} %")
    if quellen:
        z.append("")
        z.append("| Quelle | Status | Hinweis |" if markdown else "Quellen:")
        if markdown:
            z.append("|---|---|---|")
        for k, v in quellen.items():
            hinweis = (v.get("fehler") or "") if v["status"] != "ok" else ""
            hinweis = str(hinweis).replace("|", "/").replace("\n", " ")[:160]
            z.append(f"| {k} | {v['status']} | {hinweis} |" if markdown else f"  {k:<13} {v['status']:<10} {hinweis}")
    if veraltet:
        z.append("")
        z.append("**Veraltete Reihen**" if markdown else "Veraltete Reihen:")
        for i, q, f, d in veraltet:
            z.append(f"- {i} ({f}): letzter Wert {d or '—'}")
    if fehler:
        z.append("")
        z.append(("```\n" + fehler[-1500:] + "\n```") if markdown else fehler[-1500:])
    return "\n".join(z)


def main(argv: list[str] | None = None) -> int:
    db.lade_env()
    p = argparse.ArgumentParser(prog="fruehwarn", description="Markt-Frühwarnsystem")
    sub = p.add_subparsers(dest="befehl", required=True)
    sub.add_parser("init-db", help="Schema anlegen bzw. aktualisieren und Startdaten laden")
    s = sub.add_parser("lauf", help="Tägliches Update: laden, berechnen, speichern")
    s.add_argument("--ausloeser", default="manuell")
    s.add_argument("--nur", nargs="*", help="nur diese Quellen laden (z. B. fred cboe)")
    s.add_argument("--stichtag", help="Berechnung zu diesem Datum (YYYY-MM-DD), Standard heute")
    s = sub.add_parser("laden", help="Nur Rohdaten laden")
    s.add_argument("--nur", nargs="*")
    s = sub.add_parser("berechnen", help="Nur aus gespeicherten Rohdaten berechnen")
    s.add_argument("--stichtag")
    s = sub.add_parser("export", help="Dashboard-Datensätze als JSON schreiben")
    s.add_argument("--out", default="export")
    s = sub.add_parser("aaii", help="AAII-Umfragewerte einer Woche erfassen")
    s.add_argument("--datum", required=True, help="Wochenstichtag der Umfrage (YYYY-MM-DD)")
    s.add_argument("--bullisch", type=float, required=True)
    s.add_argument("--neutral", type=float, required=True)
    s.add_argument("--baerisch", type=float, required=True)
    s.add_argument("--quelle", default="manuell")
    s = sub.add_parser("bewertung", help="Bewährung der Indikatoren aus research/ übernehmen")
    s.add_argument("datei")
    s = sub.add_parser("status", help="Letzten Lauf und Datenstand anzeigen")
    s.add_argument("--markdown", action="store_true")
    a = p.parse_args(argv)

    with db.verbinden() as conn:
        if a.befehl == "init-db":
            neu = db.migrieren(conn)
            print("Angewendet:", ", ".join(neu) if neu else "nichts (aktuell)")
        elif a.befehl == "lauf":
            r = lauf.taeglich(conn, a.ausloeser, a.nur, a.stichtag)
            print(json.dumps(r["zusammenfassung"], ensure_ascii=False))
            if r["ausfall"]:
                print("Ausgefallene Quellen:", ", ".join(r["ausfall"]), file=sys.stderr)
        elif a.befehl == "laden":
            lauf.laden(conn, a.nur)
        elif a.befehl == "berechnen":
            erg = lauf.berechnen(conn, a.stichtag)
            print(json.dumps(erg["zusammenfassung"], ensure_ascii=False))
        elif a.befehl == "export":
            print(json.dumps(exportieren(conn, a.out)))
        elif a.befehl == "aaii":
            summe = a.bullisch + a.neutral + a.baerisch
            if not 99 <= summe <= 101:
                raise SystemExit(f"Summe {summe:.1f} statt rund 100 – bitte Werte prüfen.")
            dt.date.fromisoformat(a.datum)
            with conn.transaction():
                db.eingabe_speichern(conn, {"aaii:bullish": a.bullisch, "aaii:neutral": a.neutral,
                                            "aaii:bearish": a.baerisch}, a.datum, a.quelle)
            print(f"AAII {a.datum} erfasst; wird beim nächsten Lauf übernommen.")
        elif a.befehl == "bewertung":
            zeilen = json.load(open(a.datei, encoding="utf-8"))
            with conn.transaction():
                db.bewertung_speichern(conn, zeilen, dt.date.today().isoformat())
            print(f"{len(zeilen)} Bewertungszeilen gespeichert.")
        elif a.befehl == "status":
            print(_status(conn, a.markdown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
