"""Point-in-time nach Datum: Eine Berechnung zum Stichtag T hängt nicht von Beobachtungen nach T ab."""
import json

import pandas as pd
import pytest

from fruehwarn.berechnung import berechne


def _bis(roh, tag):
    t = pd.Timestamp(tag)
    return {k: s[s.index <= t] for k, s in roh.items()}


@pytest.mark.parametrize("tag", ["2026-06-30", "2025-12-31"])
def test_spaetere_daten_aendern_nichts(rohdaten, tag):
    mit_zukunft = berechne(rohdaten, tag)
    ohne_zukunft = berechne(_bis(rohdaten, tag), tag)
    assert json.dumps(mit_zukunft, sort_keys=True) == json.dumps(ohne_zukunft, sort_keys=True)


def test_kein_datum_nach_stichtag(rohdaten):
    tag = "2026-06-30"
    e = berechne(rohdaten, tag)
    # Wochenwerte tragen das Datum ihres Freitags (W-FRI); die laufende Woche darf deshalb bis zu 6 Tage
    # nach dem Stichtag beschriftet sein, enthält aber nur Daten bis zum Stichtag (siehe Test oben).
    wochenende = (pd.Timestamp(tag) + pd.Timedelta(days=6)).strftime("%Y-%m-%d")
    assert max(z["datum"] for z in e["verlauf"]) <= wochenende
    assert max(z["stand"] for z in e["indikatoren"]) <= tag
    assert max(z["datum"] for z in e["ampel_verlauf"]) <= tag
    assert max(z["datum"] for z in e["risiko_verlauf"]) <= tag
