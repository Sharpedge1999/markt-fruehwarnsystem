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
