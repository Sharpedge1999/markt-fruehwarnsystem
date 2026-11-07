"""Kommandozeile: `fruehwarn <befehl>` bzw. `python -m fruehwarn <befehl>`."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys

from . import db, lauf
from .export import FRISTEN, exportieren
from .quellen import QUELLEN


LOESCH_HINWEIS_AB = 3  # Einzelne Ersetzungen (z. B. laufender Monat bei multpl) sind normal
# Für die strenge Prüfung gelten die Fristen mit Zuschlag: Monatsreihen erscheinen mit 3–7 Wochen Verzug
# und reichen kurz vor der nächsten Veröffentlichung nahe an die Grenze von 80 Tagen. FRISTEN selbst
# bleibt unverändert, weil es auch das Manifest speist.
STRENG_ZUSCHLAG = 1.25
# Optionale Quellen (Marktbreite über Alpha Vantage, AAII von Hand) machen den Lauf nicht rot;
# veraltete Werte stehen trotzdem im Bericht.
PFLICHTQUELLEN = {q.name for q in QUELLEN if q.pflicht}


def streng_veraltet(reihen, heute: dt.date) -> list[str]:
    """Reihen aus Pflichtquellen, die auch mit Zuschlag zu alt sind (oder nie Daten hatten)."""
    return [i for i, q, f, d in reihen if q in PFLICHTQUELLEN
            and (d is None or (heute - d).days > FRISTEN.get(f, 60) * STRENG_ZUSCHLAG)]


def _status(conn, markdown: bool) -> tuple[str, list[str]]:
    """Bericht über den letzten Lauf und Liste der Probleme, die den Betrieb rot machen sollen:
    Lauf nicht „ok“, deutlich veraltete Reihen aus Pflichtquellen, auffällig kurze Abrufe."""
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
        return "Noch kein Lauf protokolliert.", ["kein Lauf protokolliert"]
    lid, start, ende, status, ausl, quellen, erg, fehler = lauf
    warnungen, loeschungen = [], []
    for v in (quellen or {}).values():
        for rid, info in (v.get("reihen") or {}).items():
            if info.get("warnung"):
                warnungen.append(f"{rid}: {info['warnung']}")
            if (info.get("geloescht") or 0) >= LOESCH_HINWEIS_AB:
                loeschungen.append(f"{rid}: {info['geloescht']} gespeicherte Werte fehlten im Abruf und wurden entfernt")
    probleme = []
    if status != "ok":
        probleme.append(f"letzter Lauf {lid} hat Status „{status}“")
    zu_alt = streng_veraltet(reihen, heute)
    if zu_alt:
        probleme.append(f"{len(zu_alt)} deutlich veraltete Reihe(n) aus Pflichtquellen: {', '.join(zu_alt)}")
    if warnungen:
        probleme.append(f"{len(warnungen)} auffällig kurze(r) Abruf(e)")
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
    for titel, zeilen in (("Auffällig kurze Abrufe (Historie behalten)", warnungen),
                          ("Entfernte Werte", loeschungen)):
        if zeilen:
            z.append("")
            z.append(f"**{titel}**" if markdown else f"{titel}:")
            z += [f"- {x}" for x in zeilen]
    if fehler:
        z.append("")
        z.append(("```\n" + fehler[-1500:] + "\n```") if markdown else fehler[-1500:])
    name, ddl = db.rolle(conn)
    z.append("")
    z.append(f"Datenbankrolle: {name}, Schemarechte: {'ja' if ddl else 'nein'}"
             + (" (Tageslauf mit eigener Rolle ohne Schemarechte: docs/einrichtung.md, Abschnitt 4)" if ddl else ""))
    z.append("")
    z.append(("**Prüfung:** " if markdown else "Prüfung: ") + ("ok" if not probleme else "; ".join(probleme)))
    return "\n".join(z), probleme


AAII_MAX_ALTER_TAGE = 120  # ältere Wochen sind fast sicher ein Tippfehler im Jahr


def _prozent(text: str, name: str) -> float:
    """Liest einen Prozentwert; akzeptiert Komma oder Punkt und ein angehängtes %."""
    roh = str(text).strip().rstrip("%").strip().replace(",", ".")
    try:
        wert = float(roh)
    except ValueError:
        raise ValueError(f"{name}: „{text}“ ist keine Zahl") from None
    if not 0 <= wert <= 100:
        raise ValueError(f"{name}: {wert} liegt nicht zwischen 0 und 100")
    return wert


def aaii_pruefen(datum: str, bullisch: str, neutral: str, baerisch: str,
                 heute: dt.date | None = None) -> tuple[str, dict[str, float]]:
    """Prüft eine AAII-Wocheneingabe, bevor sie gespeichert wird. Wirft ValueError mit Klartext.

    Das Datum ist der Wochenstichtag der Umfrage, ein Mittwoch (so stehen alle bisherigen Werte in
    der Datenbank). Es darf nicht in der Zukunft und nicht länger als AAII_MAX_ALTER_TAGE zurück liegen."""
    heute = heute or dt.date.today()
    try:
        tag = dt.date.fromisoformat(str(datum).strip())
    except ValueError:
        raise ValueError(f"Datum „{datum}“ hat nicht das Format JJJJ-MM-TT") from None
    if tag.weekday() != 2:
        raise ValueError(f"{tag} ist kein Mittwoch; AAII nennt als Wochenstichtag den Mittwoch")
    if tag > heute:
        raise ValueError(f"{tag} liegt in der Zukunft")
    if (heute - tag).days > AAII_MAX_ALTER_TAGE:
        raise ValueError(f"{tag} liegt mehr als {AAII_MAX_ALTER_TAGE} Tage zurück – Jahr prüfen")
    werte = {"aaii:bullish": _prozent(bullisch, "Bullisch"), "aaii:neutral": _prozent(neutral, "Neutral"),
             "aaii:bearish": _prozent(baerisch, "Bärisch")}
    summe = sum(werte.values())
    if not 99 <= summe <= 101:
        raise ValueError(f"Summe {summe:.1f} statt rund 100 – bitte Werte prüfen")
    return tag.isoformat(), werte


AAII_EINGANG_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")
AAII_EINGANG_MAX_BYTES = 2000


def aaii_eingaenge(ordner: str, heute: dt.date | None = None) -> list[dict]:
    """Liest die AAII-Eingangsdateien, die die geplante Aufgabe auf den Branch `daten` legt (ADR 0003),
    und prüft sie wie das Formular. Liefert je Datei {datei, status: uebernommen|abgelehnt, ...}.
    Gespeichert wird hier nichts; das erledigt aaii_eingang_uebernehmen."""
    if not os.path.isdir(ordner):
        return []
    ergebnisse = []
    for name in sorted(os.listdir(ordner)):
        pfad = os.path.join(ordner, name)
        if os.path.isdir(pfad) and not os.path.islink(pfad):
            continue
        try:
            if os.path.islink(pfad) or not os.path.isfile(pfad):
                raise ValueError("keine normale Datei")
            if not AAII_EINGANG_NAME.match(name):
                raise ValueError("Dateiname ist nicht <JJJJ-MM-TT>.json")
            if os.path.getsize(pfad) > AAII_EINGANG_MAX_BYTES:
                raise ValueError("Datei zu groß")
            with open(pfad, encoding="utf-8") as fh:
                d = json.load(fh)
            if not isinstance(d, dict):
                raise ValueError("kein JSON-Objekt")
            datum, werte = aaii_pruefen(d.get("datum"), d.get("bullisch"), d.get("neutral"), d.get("baerisch"), heute)
            if f"{datum}.json" != name:
                raise ValueError(f"Datum {datum} passt nicht zum Dateinamen")
            ergebnisse.append(dict(datei=name, status="uebernommen", datum=datum, werte=werte))
        except (OSError, ValueError) as e:  # json.JSONDecodeError ist ein ValueError
            # Der Grund kann Text aus der Datei enthalten: ohne Zeilenumbrüche und „::“, damit er im
            # Protokoll von GitHub Actions keine Workflow-Befehle auslösen kann
            grund = re.sub(r"[\r\n]+", " ", str(e))[:200].replace("::", ": :")
            ergebnisse.append(dict(datei=name, status="abgelehnt", grund=grund))
    return ergebnisse


AAII_AUFGABE_QUELLE = "aaii-aufgabe"


def aaii_eingang_uebernehmen(conn, ordner: str, heute: dt.date | None = None) -> list[dict]:
    """Speichert alle gültigen Eingangsdateien in `eingabe` (eine Transaktion). Der folgende Tageslauf
    übernimmt sie von dort in `beobachtung`. Eine Woche, die von Hand erfasst wurde (andere Quelle als
    die Aufgabe), bleibt unverändert: Der Handeintrag hat Vorrang; die Datei gilt als erledigt."""
    ergebnisse = aaii_eingaenge(ordner, heute)
    with conn.transaction():
        for e in ergebnisse:
            if e["status"] != "uebernommen":
                continue
            with conn.cursor() as cur:
                cur.execute("""select distinct quelle from eingabe
                               where reihe_id like 'aaii:%%' and datum = %s and quelle <> %s""",
                            (e["datum"], AAII_AUFGABE_QUELLE))
                hand = [q for (q,) in cur.fetchall()]
            if hand:
                e["status"] = "uebersprungen"
                e["grund"] = f"Woche bereits von Hand erfasst (Quelle {', '.join(sorted(hand))}); Handeintrag bleibt"
                continue
            db.eingabe_speichern(conn, e["werte"], e["datum"], AAII_AUFGABE_QUELLE)
    return ergebnisse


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
    s.add_argument("--datum", required=True, help="Wochenstichtag der Umfrage, ein Mittwoch (YYYY-MM-DD)")
    s.add_argument("--bullisch", required=True, help="Prozent, Komma oder Punkt")
    s.add_argument("--neutral", required=True)
    s.add_argument("--baerisch", required=True)
    s.add_argument("--quelle", default="manuell")
    s = sub.add_parser("aaii-eingang", help="AAII-Eingangsdateien (Branch daten, aaii/eingang/) übernehmen")
    s.add_argument("ordner")
    s.add_argument("--ergebnis", required=True, help="JSON-Datei mit dem Ergebnis je Eingangsdatei")
    s = sub.add_parser("bewertung", help="Bewährung der Indikatoren aus research/ übernehmen")
    s.add_argument("datei")
    s = sub.add_parser("status", help="Letzten Lauf und Datenstand anzeigen")
    s.add_argument("--markdown", action="store_true")
    s.add_argument("--streng", action="store_true",
                   help="Exit 1 bei Problemen (Lauf nicht ok, veraltete Reihen, kurze Abrufe) – macht den Workflow rot")
    a = p.parse_args(argv)

    if a.befehl == "aaii":  # vor dem Verbindungsaufbau prüfen, damit Tippfehler sofort auffallen
        try:
            aaii_datum, aaii_werte = aaii_pruefen(a.datum, a.bullisch, a.neutral, a.baerisch)
        except ValueError as e:
            raise SystemExit(f"Eingabe abgelehnt: {e}.")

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
            with conn.transaction():
                db.eingabe_speichern(conn, aaii_werte, aaii_datum, a.quelle)
            print(f"AAII {aaii_datum} erfasst (Bullisch {aaii_werte['aaii:bullish']:.1f} %, "
                  f"Neutral {aaii_werte['aaii:neutral']:.1f} %, Bärisch {aaii_werte['aaii:bearish']:.1f} %); "
                  "wird beim nächsten täglichen Lauf übernommen.")
        elif a.befehl == "aaii-eingang":
            ergebnisse = aaii_eingang_uebernehmen(conn, a.ordner)
            with open(a.ergebnis, "w", encoding="utf-8") as fh:
                json.dump([{k: v for k, v in e.items() if k != "werte"} for e in ergebnisse], fh, ensure_ascii=False)
            if not ergebnisse:
                print("Keine AAII-Eingangsdateien.")
            for e in ergebnisse:
                if e["status"] == "uebernommen":
                    w = e["werte"]
                    print(f"AAII {e['datum']} übernommen ({w['aaii:bullish']:.1f} / {w['aaii:neutral']:.1f} / "
                          f"{w['aaii:bearish']:.1f} %) aus {e['datei']}")
                else:
                    name = re.sub(r"[^A-Za-z0-9._-]", "_", e["datei"])
                    wort = "übersprungen" if e["status"] == "uebersprungen" else "abgelehnt"
                    print(f"::warning::AAII-Eingang {name} {wort}: {e['grund']}", file=sys.stderr)
        elif a.befehl == "bewertung":
            zeilen = json.load(open(a.datei, encoding="utf-8"))
            with conn.transaction():
                db.bewertung_speichern(conn, zeilen, dt.date.today().isoformat())
            print(f"{len(zeilen)} Bewertungszeilen gespeichert.")
        elif a.befehl == "status":
            text, probleme = _status(conn, a.markdown)
            print(text)
            if a.streng and probleme:
                for p_ in probleme:
                    print(f"::error::{p_}", file=sys.stderr)
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
