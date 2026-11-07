"""Datenbanktests gegen ein echtes PostgreSQL (TEST_DATABASE_URL, z. B. der Service-Container in CI)."""
import datetime as dt
import json
import os

import pandas as pd
import psycopg
import pytest

from fruehwarn import db, lieferung
from fruehwarn.export import DATENSAETZE, datensaetze, exportieren


def _s(werte: dict) -> pd.Series:
    return pd.Series(list(werte.values()), index=pd.DatetimeIndex(pd.to_datetime(list(werte))).astype("datetime64[us]"))


def test_migration_idempotent(testdb):
    erst = db.migrieren(testdb)
    assert "001_schema.sql" in erst and "seed:gesammelte_reihen_v1" in erst
    assert db.migrieren(testdb) == []
    with testdb.cursor() as cur:
        cur.execute("select count(*) from beobachtung where reihe_id = 'cboe:putcall_total'")
        assert cur.fetchone()[0] > 5000


def test_ersetzen_und_revisionen(testdb):
    db.migrieren(testdb)
    rid = "fred:T10Y3M"
    with testdb.transaction():
        db.beobachtungen_schreiben(testdb, {rid: _s({"2026-01-01": 1.0, "2026-01-02": 2.0, "2026-01-03": 3.0,
                                                    "2026-01-04": 4.0, "2026-01-05": 5.0})}, ersetzen=True)
    # Revision am 2. Januar, 5. Januar fällt weg (vollständige Historie ersetzt den Stand)
    with testdb.transaction():
        bericht = db.beobachtungen_schreiben(testdb, {rid: _s({"2026-01-01": 1.0, "2026-01-02": 2.5, "2026-01-03": 3.0,
                                                              "2026-01-04": 4.0})}, ersetzen=True)
    assert bericht[rid]["geloescht"] == 1
    s = db.reihen_laden(testdb, [rid])[rid]
    assert list(s.values) == [1.0, 2.5, 3.0, 4.0]
    with testdb.cursor() as cur:
        cur.execute("select datum::text, wert_alt, wert_neu from beobachtung_revision where reihe_id = %s order by id", (rid,))
        assert cur.fetchall() == [("2026-01-02", 2.0, 2.5), ("2026-01-05", 5.0, None)]


def test_kurzer_abruf_loescht_nichts(testdb):
    db.migrieren(testdb)
    rid = "fred:NFCI"
    voll = {f"2026-01-{i:02d}": float(i) for i in range(1, 21)}
    with testdb.transaction():
        db.beobachtungen_schreiben(testdb, {rid: _s(voll)}, ersetzen=True)
    with testdb.transaction():
        bericht = db.beobachtungen_schreiben(testdb, {rid: _s({"2026-01-20": 20.0})}, ersetzen=True)
    assert "warnung" in bericht[rid]
    assert len(db.reihen_laden(testdb, [rid])[rid]) == 20


def test_eingabe_aaii(testdb):
    db.migrieren(testdb)
    with testdb.transaction():
        db.eingabe_speichern(testdb, {"aaii:bullish": 40.1, "aaii:neutral": 30.0, "aaii:bearish": 29.9}, "2026-10-28", "test")
        db.eingaben_uebernehmen(testdb)
    s = db.reihen_laden(testdb, ["aaii:bullish"])["aaii:bullish"]
    assert s.index[-1] == pd.Timestamp("2026-10-28") and s.iloc[-1] == 40.1


def test_ergebnis_export_rundreise(testdb, ergebnis):
    db.migrieren(testdb)
    with testdb.transaction():
        db.ergebnis_speichern(testdb, ergebnis["stichtag"], ergebnis, None)
    d = datensaetze(testdb)
    assert d["ampel"] == ergebnis["ampel"]
    assert d["indikatoren"] == ergebnis["indikatoren"]
    assert d["risiko"] == ergebnis["risiko"]
    assert d["risiko_verlauf"] == ergebnis["risiko_verlauf"]
    assert d["ampel_verlauf"] == ergebnis["ampel_verlauf"]
    key = lambda r: (r["id"], r["datum"])
    assert sorted(d["verlauf"], key=key) == sorted(ergebnis["verlauf"], key=key)
    assert {r["reihe"] for r in d["sammelreihen"]} == {"putcall", "aaii", "breite"}
    assert len(d["bewertung"]) > 20


def test_abgebrochener_lauf_wird_als_fehler_markiert(testdb):
    db.migrieren(testdb)
    with testdb.cursor() as cur:
        cur.execute("insert into lauf (ausloeser, gestartet) values ('alt', now() - interval '2 hours') returning id")
        alt = cur.fetchone()[0]
        cur.execute("insert into lauf (ausloeser, gestartet) values ('frisch', now() - interval '5 minutes') returning id")
        frisch = cur.fetchone()[0]
    db.lauf_starten(testdb, "test")
    with testdb.cursor() as cur:
        cur.execute("select id, status, fehler from lauf where id = any(%s) order by id", ([alt, frisch],))
        zeilen = cur.fetchall()
    assert zeilen[0][1] == "fehler" and "abgebrochen" in zeilen[0][2]
    assert zeilen[1][1] == "laeuft"  # läuft womöglich noch


def test_status_meldet_probleme(testdb):
    from fruehwarn.cli import _status
    db.migrieren(testdb)
    lauf_id = db.lauf_starten(testdb, "test")
    quellen = {"fred": {"status": "ok", "reihen": {"fred:NFCI": {"geladen": 1, "warnung": "Abruf mit 1 statt 20 Werten"}}},
               "multpl": {"status": "ok", "reihen": {"multpl:sp500": {"geladen": 1800, "geloescht": 1}}}}
    db.lauf_beenden(testdb, lauf_id, "teilweise", quellen, None)
    text, probleme = _status(testdb, markdown=True)
    assert any("teilweise" in p for p in probleme)
    assert any("kurze" in p for p in probleme)
    assert "fred:NFCI: Abruf mit 1 statt 20 Werten" in text
    assert "Entfernte Werte" not in text  # eine einzelne Ersetzung ist normal und kein Hinweis
    # Ab 3 entfernten Werten erscheint ein Hinweis, der Lauf wird dadurch aber nicht rot
    quellen["multpl"]["reihen"]["multpl:sp500"]["geloescht"] = 3
    quellen["fred"]["reihen"]["fred:NFCI"].pop("warnung")
    lauf_id = db.lauf_starten(testdb, "test")
    db.lauf_beenden(testdb, lauf_id, "ok", quellen, None)
    text, probleme = _status(testdb, markdown=True)
    assert "multpl:sp500: 3 gespeicherte Werte" in text
    assert not any("kurze" in p or "Status" in p for p in probleme)


def test_kurzer_abruf_zaehlt_gegen_den_bestand_vorher(testdb):
    db.migrieren(testdb)
    rid = "fred:NFCI"
    with testdb.transaction():
        db.beobachtungen_schreiben(testdb, {rid: _s({f"2026-01-{i:02d}": float(i) for i in range(1, 11)})}, ersetzen=True)
    # Abruf mit 9 Werten (5 bekannte, 4 neue) gegen 10 gespeicherte: nicht kurz, 5 alte Werte entfallen.
    # (Gezählt nach dem Schreiben wären es 14 gespeicherte gewesen – dann fälschlich „kurz“.)
    with testdb.transaction():
        bericht = db.beobachtungen_schreiben(testdb, {rid: _s({f"2026-01-{i:02d}": float(i) for i in range(6, 15)})}, ersetzen=True)
    assert bericht[rid].get("geloescht") == 5 and "warnung" not in bericht[rid]
    # 4 Werte gegen 9 gespeicherte: kurz (< 80 %), nichts wird gelöscht, der neue Wert kommt hinzu
    with testdb.transaction():
        bericht = db.beobachtungen_schreiben(testdb, {rid: _s({f"2026-01-{i:02d}": float(i) for i in range(12, 16)})}, ersetzen=True)
    assert bericht[rid]["warnung"].startswith("Abruf mit 4 statt 9 Werten")
    assert len(db.reihen_laden(testdb, [rid])[rid]) == 10


def test_eingabe_nur_fuer_aaii(testdb):
    db.migrieren(testdb)
    with pytest.raises(psycopg.errors.CheckViolation):
        with testdb.transaction():
            db.eingabe_speichern(testdb, {"fred:T10Y3M": 9.9}, "2026-10-21", "test")


def test_export_mit_manifest_besteht_pruefung(testdb, ergebnis, tmp_path):
    db.migrieren(testdb)
    lauf_id = db.lauf_starten(testdb, "test")
    with testdb.transaction():
        db.ergebnis_speichern(testdb, ergebnis["stichtag"], ergebnis, lauf_id)
    db.lauf_beenden(testdb, lauf_id, "ok", {"fred": {"status": "ok"}}, ergebnis["zusammenfassung"])
    exportieren(testdb, str(tmp_path))
    m = json.load(open(os.path.join(tmp_path, "manifest.json"), encoding="utf-8"))
    assert set(m["datensaetze"]) == set(DATENSAETZE)
    assert m["lauf"]["id"] == lauf_id and m["lauf"]["status"] == "ok"
    assert m["stichtag"] == ergebnis["stichtag"]
    # Die Prüfung zum Stichtag der Testdaten (25.10.2026, Berliner Zeit) lässt die Lieferung durch; das
    # Alter wird gegen den echten Erstellzeitpunkt gerechnet, darum nur Stichtag und Inhalt prüfen.
    jetzt = dt.datetime(2026, 10, 25, 10, 0, tzinfo=dt.timezone.utc)
    gruende = lieferung.pruefen(str(tmp_path), jetzt)
    assert [g for g in gruende if "Stunden alt" not in g and "Zukunft" not in g] == []
    # Ein fehlgeschlagener Lauf sperrt die Veröffentlichung
    db.lauf_beenden(testdb, db.lauf_starten(testdb, "test"), "fehler", None, None, "Abbruch")
    exportieren(testdb, str(tmp_path))
    assert any("Status" in g for g in lieferung.pruefen(str(tmp_path), jetzt))


def test_aaii_eingang_wird_in_eingabe_gespeichert(testdb, tmp_path):
    from fruehwarn.cli import aaii_eingang_uebernehmen
    db.migrieren(testdb)
    o = tmp_path / "eingang"
    o.mkdir()
    (o / "2026-10-21.json").write_text(json.dumps({"datum": "2026-10-21", "bullisch": 37.5, "neutral": 20.8,
                                                   "baerisch": 41.7}), encoding="utf-8")
    (o / "2026-10-14.json").write_text("kaputt", encoding="utf-8")
    erg = aaii_eingang_uebernehmen(testdb, str(o), dt.date(2026, 10, 25))
    assert [e["status"] for e in erg] == ["abgelehnt", "uebernommen"]
    with testdb.cursor() as cur:
        cur.execute("select reihe_id, datum::text, wert, quelle from eingabe order by reihe_id")
        zeilen = cur.fetchall()
    assert zeilen == [("aaii:bearish", "2026-10-21", 41.7, "aaii-aufgabe"),
                      ("aaii:bullish", "2026-10-21", 37.5, "aaii-aufgabe"),
                      ("aaii:neutral", "2026-10-21", 20.8, "aaii-aufgabe")]
    # Der Tageslauf übernimmt die Eingabe in beobachtung
    with testdb.transaction():
        assert db.eingaben_uebernehmen(testdb) >= 3
    assert db.reihen_laden(testdb, ["aaii:bullish"])["aaii:bullish"].iloc[-1] == 37.5


def test_aaii_eingang_handeintrag_hat_vorrang(testdb, tmp_path):
    from fruehwarn.cli import aaii_eingang_uebernehmen
    db.migrieren(testdb)
    with testdb.transaction():
        db.eingabe_speichern(testdb, {"aaii:bullish": 30.0, "aaii:neutral": 30.0, "aaii:bearish": 40.0},
                             "2026-10-21", "github-formular")
    o = tmp_path / "eingang"
    o.mkdir()
    (o / "2026-10-21.json").write_text(json.dumps({"datum": "2026-10-21", "bullisch": 37.5, "neutral": 20.8,
                                                   "baerisch": 41.7}), encoding="utf-8")
    erg = aaii_eingang_uebernehmen(testdb, str(o), dt.date(2026, 10, 25))
    assert erg[0]["status"] == "uebersprungen" and "github-formular" in erg[0]["grund"]
    with testdb.cursor() as cur:
        cur.execute("select wert from eingabe where reihe_id = 'aaii:bullish' and datum = '2026-10-21'")
        assert cur.fetchone()[0] == 30.0


def test_laufrolle_ohne_schemarechte(testdb, ergebnis):
    """Mit der Rolle fruehwarn_lauf läuft der Tageslauf (lesen, schreiben, Lauf protokollieren, Ergebnis
    speichern), aber Tabellen anlegen, löschen oder leeren schlägt fehl."""
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    with testdb.cursor() as cur:
        cur.execute("select 1 from pg_roles where rolname = %s", (db.LAUFROLLE,))
        if not cur.fetchone():
            cur.execute(f"create role {db.LAUFROLLE} login password 'lauf_test'")
    db.migrieren(testdb)
    assert db.rolle(testdb)[1] is True  # Eigentümer bzw. Superuser im Test
    p = conninfo_to_dict(os.environ["TEST_DATABASE_URL"])
    p.update(user=db.LAUFROLLE, password="lauf_test")
    lauf_conn = db.verbinden(make_conninfo(**p))
    try:
        assert db.rolle(lauf_conn) == (db.LAUFROLLE, False)
        rid = "fred:T10Y3M"
        with lauf_conn.transaction():
            db.beobachtungen_schreiben(lauf_conn, {rid: _s({"2026-01-01": 1.0, "2026-01-02": 2.0})}, ersetzen=True)
        with lauf_conn.transaction():  # Revision: Trigger schreibt beobachtung_revision
            db.beobachtungen_schreiben(lauf_conn, {rid: _s({"2026-01-01": 1.0, "2026-01-02": 2.5})}, ersetzen=True)
        lid = db.lauf_starten(lauf_conn, "test")
        db.ergebnis_speichern(lauf_conn, ergebnis["stichtag"], ergebnis, lid)
        db.lauf_beenden(lauf_conn, lid, "ok", {})
        db.eingabe_speichern(lauf_conn, {"aaii:bullish": 30.0, "aaii:neutral": 30.0, "aaii:bearish": 40.0},
                             "2026-01-07", "test")
        db.bewertung_speichern(lauf_conn, [{"id": "test", "sterne": 1}], "2026-01-07")
        with lauf_conn.cursor() as cur:  # Löschen bleibt im Revisionsprotokoll sichtbar
            cur.execute("delete from beobachtung where reihe_id = %s and datum = '2026-01-02'", (rid,))
            cur.execute("select wert_alt, wert_neu from beobachtung_revision where reihe_id = %s order by id desc limit 1", (rid,))
            assert cur.fetchone() == (2.5, None)
        for sql in ("create table angriff (i int)", "drop table beobachtung", "truncate beobachtung",
                    "alter table beobachtung add column x int", "drop table beobachtung_revision",
                    "delete from beobachtung_revision", "update beobachtung_revision set wert_neu = 0",
                    "delete from schema_migration", "insert into schema_migration (name) values ('x')",
                    "delete from reihe", "delete from lauf", "delete from eingabe",
                    "drop trigger beobachtung_revision on beobachtung"):
            with pytest.raises((psycopg.errors.InsufficientPrivilege, psycopg.errors.UndefinedObject)):
                with lauf_conn.cursor() as cur:
                    cur.execute(sql)
    finally:
        lauf_conn.close()


def test_laufrechte_decken_alle_tabellen(testdb):
    """Jede Tabelle, in die der Tageslauf schreibt, steht in LAUFRECHTE; Tabellen ohne Eintrag sind nur lesbar.
    Eine neue Tabelle braucht deshalb eine bewusste Entscheidung in db.LAUFRECHTE."""
    db.migrieren(testdb)
    with testdb.cursor() as cur:
        cur.execute("select tablename from pg_tables where schemaname = 'public'")
        tabellen = {r[0] for r in cur.fetchall()}
    nur_lesen = {"schema_migration"}
    assert set(db.LAUFRECHTE) <= tabellen
    assert tabellen - set(db.LAUFRECHTE) == nur_lesen
