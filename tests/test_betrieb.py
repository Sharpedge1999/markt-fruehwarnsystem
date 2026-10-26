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


def test_laden_setzt_budget_zurueck(monkeypatch):
    monkeypatch.setattr(lauf, "QUELLEN", [])
    monkeypatch.setattr(lauf.db, "eingaben_uebernehmen", lambda conn: 0)

    class Verbindung:
        def transaction(self):
            return nullcontext()

    lauf.laden(Verbindung(), budget=5)
    assert quellen._FRIST is None


@pytest.mark.parametrize("stichtag, gespeichert", [(dt.date.today().isoformat(), True), ("2026-10-01", False)])
def test_vergangene_tagesstaende_bleiben_unveraendert(monkeypatch, stichtag, gespeichert):
    aufrufe = []
    monkeypatch.setattr(lauf.db, "reihen_laden", lambda conn: {})
    monkeypatch.setattr(lauf, "berechne", lambda S, heute: {"stichtag": stichtag, "zusammenfassung": {}})
    monkeypatch.setattr(lauf.db, "ergebnis_speichern", lambda *a: aufrufe.append(a))

    class Verbindung:
        def transaction(self):
            return nullcontext()

    erg = lauf.berechnen(Verbindung(), stichtag)
    assert erg["gespeichert"] is gespeichert
    assert len(aufrufe) == (1 if gespeichert else 0)
