"""Datenbankzugriff (PostgreSQL, z. B. Neon). Verbindung über die Umgebungsvariable DATABASE_URL."""
from __future__ import annotations

import csv
import gzip
import json
import math
import os
from importlib import resources
from typing import Iterable

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from .quellen import STAMM


def lade_env(pfad: str = ".env") -> None:
    """Liest eine einfache .env-Datei (KEY=VALUE), ohne bereits gesetzte Variablen zu überschreiben."""
    if not os.path.exists(pfad):
        return
    for zeile in open(pfad, encoding="utf-8"):
        zeile = zeile.strip()
        if zeile and not zeile.startswith("#") and "=" in zeile:
            k, v = zeile.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def verbinden(url: str | None = None) -> psycopg.Connection:
    url = url or os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL ist nicht gesetzt (siehe .env.example).")
    # prepare_threshold=None: kompatibel mit Verbindungs-Poolern wie dem von Neon (PgBouncer)
    return psycopg.connect(url, autocommit=True, prepare_threshold=None, connect_timeout=30)


# ---------------------------------------------------------------------------
# Schema und Startdaten
# ---------------------------------------------------------------------------
def migrieren(conn: psycopg.Connection) -> list[str]:
    """Wendet neue SQL-Migrationen und Startdaten an. Mehrfach ausführbar."""
    with conn.cursor() as cur:
        cur.execute("create table if not exists schema_migration (name text primary key, angewendet timestamptz not null default now())")
        cur.execute("select name from schema_migration")
        erledigt = {r[0] for r in cur.fetchall()}
    neu = []
    sql_dir = resources.files("fruehwarn") / "sql"
    for f in sorted(p for p in sql_dir.iterdir() if p.name.endswith(".sql")):
        if f.name in erledigt:
            continue
        with conn.transaction(), conn.cursor() as cur:
            cur.execute(f.read_text(encoding="utf-8"))
            cur.execute("insert into schema_migration (name) values (%s)", (f.name,))
        neu.append(f.name)
    with conn.transaction():
        reihen_registrieren(conn)
    for name, fn in (("seed:gesammelte_reihen_v1", _seed_gesammelte_reihen), ("seed:bewertung_v1", _seed_bewertung)):
        if name in erledigt:
            continue
        with conn.transaction(), conn.cursor() as cur:
            fn(conn)
            cur.execute("insert into schema_migration (name) values (%s)", (name,))
        neu.append(name)
    rechte_setzen(conn)
    return neu


LAUFROLLE = "fruehwarn_lauf"

# Rechte der Rolle fruehwarn_lauf je Tabelle; alles andere (auch neue Tabellen) nur lesen.
# Bewusst ohne Schreibrecht: das Revisionsprotokoll (nur anhängen, über den Trigger) und die Migrationsliste.
LAUFRECHTE = {
    "reihe": "update",                                    # letzte_beobachtung, zuletzt_geladen
    "beobachtung": "insert, update, delete",              # Ersetzen der Historie; Änderungen protokolliert der Trigger
    "beobachtung_revision": "insert",                     # nur anhängen
    "eingabe": "insert, update",                          # AAII-Formular und -Eingang
    "lauf": "insert, update",
    "stand_ampel": "insert, delete", "stand_indikator": "insert, delete", "stand_risiko": "insert, delete",
    "verlauf": "insert, delete", "ampel_verlauf": "insert, delete", "risiko_verlauf": "insert, delete",
    "bewertung": "insert, delete",                        # fruehwarn bewertung (neuer Rücktest)
}


def rechte_setzen(conn: psycopg.Connection) -> bool:
    """Gibt der Rolle fruehwarn_lauf (falls angelegt) Lesen auf allem und Schreiben nur laut LAUFRECHTE, keine
    Schemarechte: Sie kann keine Tabellen anlegen, ändern, löschen oder per TRUNCATE leeren und weder das
    Revisionsprotokoll noch die Migrationsliste ändern. Migrationen laufen mit der Eigentümerrolle (`init-db`,
    Secret DATABASE_URL_ADMIN), der Tageslauf mit dieser Rolle (DATABASE_URL). Setzt die Rechte jedes Mal neu
    (erst entziehen, dann vergeben), damit auch frühere, weitere Rechte verschwinden."""
    with conn.cursor() as cur:
        cur.execute("select 1 from pg_roles where rolname = %s", (LAUFROLLE,))
        if not cur.fetchone():
            return False
        with conn.transaction():
            cur.execute(f"revoke all on all tables in schema public from {LAUFROLLE}")
            cur.execute(f"revoke all on all sequences in schema public from {LAUFROLLE}")
            cur.execute(f"revoke create on schema public from {LAUFROLLE}")
            cur.execute(f"grant usage on schema public to {LAUFROLLE}")
            cur.execute(f"grant select on all tables in schema public to {LAUFROLLE}")
            for tabelle, rechte in LAUFRECHTE.items():
                cur.execute(f"grant {rechte} on {tabelle} to {LAUFROLLE}")
            cur.execute(f"grant usage, select on all sequences in schema public to {LAUFROLLE}")
    return True


def rolle(conn: psycopg.Connection) -> tuple[str, bool]:
    """Angemeldete Rolle und ob sie Schemarechte hat (Tabellen anlegen oder als Eigentümer ändern)."""
    with conn.cursor() as cur:
        cur.execute("""select current_user,
                              has_schema_privilege(current_user, 'public', 'CREATE')
                              or exists (select 1 from pg_tables where schemaname = 'public'
                                         and pg_has_role(current_user, tableowner, 'USAGE'))""")
        name, ddl = cur.fetchone()
    return name, bool(ddl)


def reihen_registrieren(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            """insert into reihe (id, quelle, bezeichnung, einheit, frequenz, url) values (%s, %s, %s, %s, %s, %s)
               on conflict (id) do update set quelle = excluded.quelle, bezeichnung = excluded.bezeichnung,
                 einheit = excluded.einheit, frequenz = excluded.frequenz, url = excluded.url""",
            [(k, *v) for k, v in STAMM.items()],
        )


def _seed_gesammelte_reihen(conn: psycopg.Connection) -> None:
    """Historie der selbst gesammelten Reihen (Put-Call ab 2006, AAII ab Mai 2026, RSP/SPY ab 2003)."""
    pfad = resources.files("fruehwarn") / "seed" / "gesammelte_reihen.csv.gz"
    with pfad.open("rb") as fh, gzip.open(fh, "rt", encoding="utf-8") as gz:
        zeilen = [(r["reihe_id"], r["datum"], float(r["wert"])) for r in csv.DictReader(gz)]
    with conn.cursor() as cur:
        cur.executemany(
            "insert into beobachtung (reihe_id, datum, wert) values (%s, %s, %s) on conflict do nothing", zeilen)
        _stand_aktualisieren(cur, sorted({z[0] for z in zeilen}), geladen=False)


def _seed_bewertung(conn: psycopg.Connection) -> None:
    pfad = resources.files("fruehwarn") / "seed" / "bewertung.json"
    bewertung_speichern(conn, json.loads(pfad.read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# Rohdaten
# ---------------------------------------------------------------------------
def _stand_aktualisieren(cur, ids: list[str], geladen: bool = True) -> None:
    cur.execute(
        f"""update reihe r set letzte_beobachtung = (select max(datum) from beobachtung b where b.reihe_id = r.id)
            {", zuletzt_geladen = now()" if geladen else ""} where r.id = any(%s)""", (ids,))


def beobachtungen_schreiben(conn: psycopg.Connection, daten: dict[str, pd.Series], ersetzen: bool) -> dict[str, dict]:
    """Schreibt Reihen per Upsert. Bei ersetzen=True werden gespeicherte Daten ohne Gegenstück im Abruf
    gelöscht (vollständige Historie), außer der Abruf ist auffällig kurz. Änderungen landen per Trigger
    in beobachtung_revision."""
    bericht = {}
    with conn.cursor() as cur:
        # Bestand vor dem Schreiben zählen: Nur so ist „auffällig kurz“ ein Vergleich mit dem bisherigen Stand
        cur.execute("select reihe_id, count(*) from beobachtung where reihe_id = any(%s) group by reihe_id", (list(daten),))
        bestand = dict(cur.fetchall())
        cur.execute("create temp table if not exists neu (reihe_id text, datum date, wert double precision) on commit drop")
        cur.execute("truncate neu")
        with cur.copy("copy neu (reihe_id, datum, wert) from stdin") as cp:
            for rid, s in daten.items():
                for d, v in s.items():
                    if v is not None and not (isinstance(v, float) and math.isnan(v)):
                        cp.write_row((rid, d.date(), float(v)))
        cur.execute("""insert into beobachtung (reihe_id, datum, wert)
                       select reihe_id, datum, wert from neu
                       on conflict (reihe_id, datum) do update set wert = excluded.wert, geaendert_am = now()
                       where beobachtung.wert is distinct from excluded.wert""")
        for rid, s in daten.items():
            vorher = bestand.get(rid, 0)
            info = dict(geladen=len(s), letzte=s.index.max().strftime("%Y-%m-%d") if len(s) else None)
            if ersetzen and len(s) and vorher:
                if len(s) >= 0.8 * vorher:
                    cur.execute("""delete from beobachtung b where b.reihe_id = %s
                                   and not exists (select 1 from neu n where n.reihe_id = b.reihe_id and n.datum = b.datum)""", (rid,))
                    info["geloescht"] = cur.rowcount
                else:
                    info["warnung"] = f"Abruf mit {len(s)} statt {vorher} Werten – gespeicherte Historie bleibt erhalten"
            bericht[rid] = info
        _stand_aktualisieren(cur, list(daten))
    return bericht


def eingaben_uebernehmen(conn: psycopg.Connection) -> int:
    with conn.cursor() as cur:
        cur.execute("""insert into beobachtung (reihe_id, datum, wert)
                       select reihe_id, datum, wert from eingabe
                       on conflict (reihe_id, datum) do update set wert = excluded.wert, geaendert_am = now()
                       where beobachtung.wert is distinct from excluded.wert""")
        n = cur.rowcount
        _stand_aktualisieren(cur, ["aaii:bullish", "aaii:neutral", "aaii:bearish"], geladen=False)
    return n


def eingabe_speichern(conn: psycopg.Connection, werte: dict[str, float], datum: str, quelle: str) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            """insert into eingabe (reihe_id, datum, wert, quelle) values (%s, %s, %s, %s)
               on conflict (reihe_id, datum) do update set wert = excluded.wert, quelle = excluded.quelle, erfasst_am = now()""",
            [(rid, datum, float(w), quelle) for rid, w in werte.items()])


def reihen_laden(conn: psycopg.Connection, ids: Iterable[str] | None = None) -> dict[str, pd.Series]:
    with conn.cursor() as cur:
        if ids is None:
            cur.execute("select reihe_id, datum, wert from beobachtung order by reihe_id, datum")
        else:
            cur.execute("select reihe_id, datum, wert from beobachtung where reihe_id = any(%s) order by reihe_id, datum", (list(ids),))
        df = pd.DataFrame(cur.fetchall(), columns=["reihe_id", "datum", "wert"])
    out = {}
    for rid, g in df.groupby("reihe_id", sort=False):
        idx = pd.DatetimeIndex(pd.to_datetime(g["datum"])).astype("datetime64[us]")
        out[rid] = pd.Series(g["wert"].astype(float).values, index=idx)
    return out


# ---------------------------------------------------------------------------
# Läufe und Ergebnisse
# ---------------------------------------------------------------------------
LAUF_HOECHSTDAUER = "1 hour"  # länger „laeuft“ = abgebrochen (z. B. Job-Timeout); Job-Limit sind 30 Minuten


def lauf_starten(conn: psycopg.Connection, ausloeser: str) -> int:
    with conn.transaction(), conn.cursor() as cur:
        # beendet bleibt leer: Das Ende des abgebrochenen Laufs ist unbekannt
        cur.execute("""update lauf set status = 'fehler',
                              fehler = coalesce(fehler, 'abgebrochen: kein Abschluss protokolliert')
                       where status = 'laeuft' and gestartet < now() - %s::interval""", (LAUF_HOECHSTDAUER,))
        cur.execute("insert into lauf (ausloeser) values (%s) returning id", (ausloeser,))
        return cur.fetchone()[0]


def lauf_beenden(conn: psycopg.Connection, lauf_id: int, status: str, quellen: dict | None = None,
                 ergebnis: dict | None = None, fehler: str | None = None) -> None:
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("update lauf set beendet = now(), status = %s, quellen = %s, ergebnis = %s, fehler = %s where id = %s",
                    (status, Jsonb(quellen) if quellen is not None else None,
                     Jsonb(ergebnis) if ergebnis is not None else None, fehler, lauf_id))


def _jsonsicher(o):
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    if isinstance(o, dict):
        return {k: _jsonsicher(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_jsonsicher(v) for v in o]
    return o


def ergebnis_speichern(conn: psycopg.Connection, stichtag: str, erg: dict, lauf_id: int | None) -> None:
    """Speichert Tagesstand (Ampel, Indikatoren, Risiko) und ersetzt die abgeleiteten Verläufe."""
    with conn.cursor() as cur:
        for tab, key in (("stand_ampel", "ampel"), ("stand_indikator", "indikatoren"), ("stand_risiko", "risiko")):
            cur.execute(f"delete from {tab} where stichtag = %s", (stichtag,))
            cur.executemany(f"insert into {tab} (stichtag, id, pos, daten, lauf_id) values (%s, %s, %s, %s, %s)",
                            [(stichtag, r["id"], i, Jsonb(_jsonsicher(r)), lauf_id) for i, r in enumerate(erg[key])])
        cur.execute("delete from verlauf")
        with cur.copy("copy verlauf (id, datum, wert) from stdin") as cp:
            for r in erg["verlauf"]:
                cp.write_row((r["id"], r["datum"], r["wert"]))
        cur.execute("delete from ampel_verlauf")
        sp = ["datum", "gesamt", "stabilitaet", "ueberhitzung", "sentiment", "sentiment_index", "rot_stab", "gelb_stab", "n_stab"]
        with cur.copy(f"copy ampel_verlauf ({', '.join(sp)}) from stdin") as cp:
            for r in erg["ampel_verlauf"]:
                cp.write_row(tuple(r[k] for k in sp))
        cur.execute("delete from risiko_verlauf")
        sp = ["datum", "zustand", "p10", "basis10", "eintritt10", "p20", "basis20", "eintritt20"]
        with cur.copy(f"copy risiko_verlauf ({', '.join(sp)}) from stdin") as cp:
            for r in erg["risiko_verlauf"]:
                cp.write_row(tuple(r[k] for k in sp))


def bewertung_speichern(conn: psycopg.Connection, zeilen: list[dict], stand: str | None = None) -> None:
    with conn.cursor() as cur:
        cur.execute("delete from bewertung")
        cur.executemany("insert into bewertung (id, pos, daten, stand) values (%s, %s, %s, %s)",
                        [(r["id"], i, Jsonb(_jsonsicher(r)), stand) for i, r in enumerate(zeilen)])
