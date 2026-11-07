"""Betriebsregeln ohne Datenbank und ohne Netz: Zeitbudget der Abrufe, Schutz vergangener Tagesstände."""
import datetime as dt
from contextlib import nullcontext

import pytest

from fruehwarn import lauf, quellen


class _Uhr:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture()
def uhr(monkeypatch):
    u = _Uhr()
    monkeypatch.setattr(quellen.time, "monotonic", u)
    monkeypatch.setattr(quellen.time, "sleep", lambda s: setattr(u, "t", u.t + s))
    yield u
    quellen.zeitbudget_setzen(None)


class _Antwort:
    def __init__(self, ok):
        self.returncode = 0 if ok else 28
        self.stdout = b"daten\n200" if ok else b"\n000"
        self.stderr = b"" if ok else b"curl: (28) Operation timed out"


def test_ohne_budget_volle_versuchsdauer(monkeypatch, uhr):
    aufrufe = []
    monkeypatch.setattr(quellen.subprocess, "run", lambda args, **k: aufrufe.append(args) or _Antwort(True))
    assert quellen.get("https://example.test/a") == b"daten"
    assert aufrufe[0][aufrufe[0].index("-m") + 1] == "60"


def test_budget_kuerzt_versuchsdauer(monkeypatch, uhr):
    aufrufe = []
    monkeypatch.setattr(quellen.subprocess, "run", lambda args, **k: aufrufe.append(args) or _Antwort(True))
    quellen.zeitbudget_setzen(20)
    quellen.get("https://example.test/a")
    assert aufrufe[0][aufrufe[0].index("-m") + 1] == "20"


def test_erschoepftes_budget_bricht_sofort_ab(monkeypatch, uhr):
    aufrufe = []
    monkeypatch.setattr(quellen.subprocess, "run", lambda args, **k: aufrufe.append(args) or _Antwort(True))
    quellen.zeitbudget_setzen(10)
    uhr.t += 11
    with pytest.raises(quellen.AbrufFehler, match="Zeitbudget"):
        quellen.get("https://example.test/a")
    assert aufrufe == []
    assert quellen.get("https://example.test/a", fatal=False) is None


def test_kein_weiterer_versuch_wenn_budget_nicht_reicht(monkeypatch, uhr):
    def haengt(args, **k):
        uhr.t += 50  # Abruf läuft bis zum Abbruch durch curl
        return _Antwort(False)
    monkeypatch.setattr(quellen.subprocess, "run", haengt)
    quellen.zeitbudget_setzen(52)
    with pytest.raises(quellen.AbrufFehler, match="keinen weiteren Versuch"):
        quellen.get("https://example.test/a", tries=3)


def test_laden_setzt_budget_auch_bei_abbruch_zurueck(monkeypatch):
    def abbruch():
        raise KeyboardInterrupt  # BaseException: kommt am inneren except vorbei, nur finally greift

    monkeypatch.setattr(lauf, "QUELLEN", [quellen.Quelle("test", abbruch, ersetzen=False)])

    class Verbindung:
        def transaction(self):
            return nullcontext()

    with pytest.raises(KeyboardInterrupt):
        lauf.laden(Verbindung(), budget=5)
    assert quellen._FRIST is None


def test_budget_meldung_behaelt_letzten_fehler(monkeypatch, uhr):
    def langsam(args, **k):
        uhr.t += 20
        return _Antwort(False)
    monkeypatch.setattr(quellen.subprocess, "run", langsam)
    monkeypatch.setattr(quellen.time, "sleep", lambda s: setattr(uhr, "t", uhr.t + s + 10))  # Pause dauert länger
    quellen.zeitbudget_setzen(30)
    with pytest.raises(quellen.AbrufFehler) as fehler:
        quellen.get("https://example.test/a", tries=4)
    assert "timed out" in str(fehler.value) and "Zeitbudget" in str(fehler.value)


@pytest.mark.parametrize("quelle, frequenz, alter, problem", [
    ("fred", "monatlich", 90, False),           # Monatsreihe kurz vor der nächsten Veröffentlichung
    ("fred", "monatlich", 101, True),
    ("finra", "monatlich", 99, False),
    ("cboe", "täglich", 10, True),
    ("alphavantage", "wöchentlich", 60, False),  # optional: nur im Bericht, nicht rot
    ("aaii", "wöchentlich", 30, False),          # Eingabe von Hand: nicht rot
])
def test_strenge_frist(quelle, frequenz, alter, problem):
    from fruehwarn.cli import streng_veraltet
    heute = dt.date(2026, 10, 26)
    reihen = [(f"{quelle}:x", quelle, frequenz, heute - dt.timedelta(days=alter))]
    assert bool(streng_veraltet(reihen, heute)) is problem


def test_reihe_ohne_daten_aus_pflichtquelle_ist_problem():
    from fruehwarn.cli import streng_veraltet
    assert streng_veraltet([("fed:ebp", "fed", "monatlich", None)], dt.date(2026, 10, 26)) == ["fed:ebp"]


@pytest.mark.parametrize("url, erlaubt", [
    ("postgresql://test:test@localhost:5432/fruehwarn_test", True),
    ("postgresql://fruehwarn:fruehwarn@127.0.0.1/fruehwarn_test", True),
    ("postgresql://test:test@localhost:5432/fruehwarn", False),
    ("postgresql://u:p@ep-abc.eu-central-1.aws.neon.tech/fruehwarn_test?sslmode=require", False),
    ("postgresql://u:p@localhost/x_test?host=ep-abc.eu-central-1.aws.neon.tech", False),
    ("postgresql://u:p@localhost/x_test?hostaddr=10.0.0.5", False),
    ("postgresql:///fruehwarn_test", False),  # Unix-Socket: lieber ablehnen
])
def test_schutz_der_testdatenbank(url, erlaubt):
    from conftest import lokale_testdatenbank
    assert lokale_testdatenbank(url) is erlaubt


@pytest.mark.parametrize("stichtag, gespeichert", [(dt.date.today().isoformat(), True), ("2026-10-01", False)])
def test_vergangene_tagesstaende_bleiben_unveraendert(monkeypatch, stichtag, gespeichert):
    aufrufe = []
    monkeypatch.setattr(lauf.db, "reihen_laden", lambda conn: {})
    monkeypatch.setattr(lauf, "berechne", lambda S, heute, nur_veroeffentlicht=False: {"stichtag": stichtag, "zusammenfassung": {}})
    monkeypatch.setattr(lauf.db, "ergebnis_speichern", lambda *a: aufrufe.append(a))

    class Verbindung:
        def transaction(self):
            return nullcontext()

    erg = lauf.berechnen(Verbindung(), stichtag)
    assert erg["gespeichert"] is gespeichert
    assert len(aufrufe) == (1 if gespeichert else 0)
