"""Regressionstest: Mit eingefrorenen Rohdaten muss die Berechnung exakt den Dashboard-Stand vom
25.10.2026 ergeben. Schlägt er nach einer Regeländerung fehl, Fixture bewusst neu erzeugen
(tests/fixtures/erzeugen.py) und die Änderung im Commit begründen."""
import hashlib
import json


def _fp(zeilen):
    return hashlib.sha256(json.dumps(zeilen, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def test_ampel(ergebnis, erwartet):
    assert ergebnis["ampel"] == erwartet["ampel"]


def test_indikatoren(ergebnis, erwartet):
    assert ergebnis["indikatoren"] == erwartet["indikatoren"]


def test_risiko(ergebnis, erwartet):
    assert ergebnis["risiko"] == erwartet["risiko"]


def test_verlaeufe(ergebnis, erwartet):
    for k in ("verlauf", "ampel_verlauf", "risiko_verlauf"):
        assert _fp(ergebnis[k]) == erwartet["fingerabdruck"][k], k


def test_risiko_plausibel(ergebnis):
    r = {z["id"]: z for z in ergebnis["risiko"]}
    # Wahrscheinlichkeiten steigen mit der Zahl roter Stressindikatoren (≥ 10 %: 0 rot < 3+ rot)
    assert r["z0"]["p10"] < r["z3"]["p10"]
    assert r["z0"]["p20"] < r["z3"]["p20"]
    assert 0 < r["p10"]["wert"] < 100 and 0 < r["p20"]["wert"] < 100
    assert r["p20"]["auc"] > 0.6  # Bärenmärkte: im Echtzeit-Test deutlich besser als Zufall


def test_keine_nan(ergebnis):
    text = json.dumps({k: ergebnis[k] for k in ("ampel", "indikatoren", "risiko", "verlauf")}, allow_nan=False)
    assert "NaN" not in text
