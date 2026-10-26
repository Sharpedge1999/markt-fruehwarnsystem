import csv
import gzip
import json
import os

import pandas as pd
import pytest

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


@pytest.fixture(scope="session")
def rohdaten() -> dict[str, pd.Series]:
    """Eingefrorener Datenstand vom 25.10.2026 (alle Rohreihen)."""
    zeilen: dict[str, list] = {}
    with gzip.open(os.path.join(FIX, "rohdaten.csv.gz"), "rt", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            zeilen.setdefault(r["reihe_id"], []).append((r["datum"], float(r["wert"])))
    out = {}
    for rid, z in zeilen.items():
        idx = pd.DatetimeIndex(pd.to_datetime([d for d, _ in z])).astype("datetime64[us]")
        out[rid] = pd.Series([v for _, v in z], index=idx)
    return out


@pytest.fixture(scope="session")
def erwartet() -> dict:
    return json.load(open(os.path.join(FIX, "erwartet.json"), encoding="utf-8"))


@pytest.fixture(scope="session")
def ergebnis(rohdaten, erwartet) -> dict:
    from fruehwarn.berechnung import berechne
    return berechne(rohdaten, erwartet["stichtag"])


LOKAL = {"localhost", "127.0.0.1", "::1"}


def lokale_testdatenbank(url: str) -> bool:
    """True nur für eine lokale Datenbank mit Namen *_test, gemessen an den wirksamen Verbindungsparametern."""
    from psycopg.conninfo import conninfo_to_dict
    try:
        p = conninfo_to_dict(url)
    except Exception:
        return False
    if p.get("service"):
        return False
    hosts = [h for k in ("host", "hostaddr") for h in str(p.get(k) or "").split(",") if h]
    return bool(hosts) and all(h in LOKAL for h in hosts) and str(p.get("dbname") or "").endswith("_test")


@pytest.fixture()
def testdb():
    """Leere Testdatenbank. Nur aktiv, wenn TEST_DATABASE_URL gesetzt ist – sie wird vollständig geleert."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL nicht gesetzt")
    # Die Fixture löscht das ganze Schema. Erlaubt ist deshalb nur eine lokale Datenbank mit Namen *_test,
    # nie Neon oder ein anderer entfernter Server – auch nicht, wenn DATABASE_URL gerade nicht gesetzt ist.
    # Geprüft werden die tatsächlich wirksamen Parameter (Abfrageparameter wie ?host= überschreiben die URL).
    if not lokale_testdatenbank(url):
        pytest.fail("TEST_DATABASE_URL muss auf eine lokale Datenbank mit Namen *_test zeigen")
    from fruehwarn import db
    conn = db.verbinden(url)
    with conn.cursor() as cur:
        cur.execute("drop schema public cascade; create schema public")
    yield conn
    conn.close()
