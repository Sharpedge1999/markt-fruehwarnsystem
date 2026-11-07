"""Prüfung der AAII-Eingabe aus dem GitHub-Formular. Ohne Datenbank."""
import datetime as dt

import pytest

from fruehwarn.cli import aaii_pruefen

HEUTE = dt.date(2026, 10, 25)  # Sonntag; letzter Mittwoch: 21.10.2026


def test_gueltige_eingabe():
    datum, werte = aaii_pruefen("2026-10-21", "37.5", "20.8", "41.7", HEUTE)
    assert datum == "2026-10-21"
    assert werte == {"aaii:bullish": 37.5, "aaii:neutral": 20.8, "aaii:bearish": 41.7}


def test_komma_prozentzeichen_und_leerzeichen():
    _, werte = aaii_pruefen(" 2026-10-21 ", "37,5 %", "20,8", "41,7%", HEUTE)
    assert werte["aaii:bullish"] == 37.5 and werte["aaii:bearish"] == 41.7


@pytest.mark.parametrize("datum, bull, neutral, baer, meldung", [
    ("2026-10-22", "37.5", "20.8", "41.7", "kein Mittwoch"),
    ("2026-10-28", "37.5", "20.8", "41.7", "Zukunft"),
    ("2025-10-22", "37.5", "20.8", "41.7", "zurück"),
    ("21.10.2026", "37.5", "20.8", "41.7", "Format"),
    ("2026-10-21", "37.5", "20.8", "31.7", "Summe"),
    ("2026-10-21", "137.5", "0", "0", "zwischen 0 und 100"),
    ("2026-10-21", "abc", "20.8", "41.7", "keine Zahl"),
])
def test_abgelehnte_eingaben(datum, bull, neutral, baer, meldung):
    with pytest.raises(ValueError, match=meldung):
        aaii_pruefen(datum, bull, neutral, baer, HEUTE)


# ---------- Eingangsdateien der AAII-Aufgabe (ADR 0003) ----------
import json as _json

from fruehwarn.cli import aaii_eingaenge


def _eingang(ordner, name, inhalt):
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / name).write_text(inhalt if isinstance(inhalt, str) else _json.dumps(inhalt), encoding="utf-8")


def test_eingang_fehlender_ordner(tmp_path):
    assert aaii_eingaenge(str(tmp_path / "fehlt"), HEUTE) == []


def test_eingang_gueltig_und_abgelehnt(tmp_path):
    o = tmp_path / "eingang"
    _eingang(o, "2026-10-21.json", {"datum": "2026-10-21", "bullisch": 37.5, "neutral": 20.8, "baerisch": 41.7})
    _eingang(o, "2026-10-14.json", {"datum": "2026-10-14", "bullisch": 37.5, "neutral": 20.8, "baerisch": 31.7})  # Summe
    _eingang(o, "2026-10-07.json", {"datum": "2026-10-14", "bullisch": 37.5, "neutral": 20.8, "baerisch": 41.7})  # Name
    _eingang(o, "notiz.txt", "hallo")
    _eingang(o, "2026-09-30.json", "kein json")
    _eingang(o, "2026-09-23.json", "[1, 2]")
    e = {x["datei"]: x for x in aaii_eingaenge(str(o), HEUTE)}
    assert e["2026-10-21.json"]["status"] == "uebernommen"
    assert e["2026-10-21.json"]["werte"] == {"aaii:bullish": 37.5, "aaii:neutral": 20.8, "aaii:bearish": 41.7}
    assert "Summe" in e["2026-10-14.json"]["grund"]
    assert "Dateinamen" in e["2026-10-07.json"]["grund"]
    assert "Dateiname" in e["notiz.txt"]["grund"]
    assert e["2026-09-30.json"]["status"] == "abgelehnt"
    assert "kein JSON-Objekt" in e["2026-09-23.json"]["grund"]
    assert sum(x["status"] == "uebernommen" for x in e.values()) == 1


def test_eingang_grund_ohne_workflow_befehle(tmp_path):
    o = tmp_path / "eingang"
    _eingang(o, "2026-10-21.json", {"datum": "x\n::error::boese", "bullisch": 1, "neutral": 1, "baerisch": 1})
    grund = aaii_eingaenge(str(o), HEUTE)[0]["grund"]
    assert "\n" not in grund and "::" not in grund


def test_eingang_symlink_wird_abgelehnt(tmp_path):
    import os
    o = tmp_path / "eingang"
    _eingang(tmp_path / "draussen", "geheim.json", {"datum": "2026-10-21", "bullisch": 37.5, "neutral": 20.8, "baerisch": 41.7})
    o.mkdir()
    os.symlink(tmp_path / "draussen" / "geheim.json", o / "2026-10-21.json")
    (o / "unterordner").mkdir()
    e = aaii_eingaenge(str(o), HEUTE)
    assert [(x["datei"], x["status"]) for x in e] == [("2026-10-21.json", "abgelehnt")]
