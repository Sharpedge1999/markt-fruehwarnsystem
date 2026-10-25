"""Manifest-Prüfung und Vergleich der Dashboard-Lieferung. Ohne Datenbank und ohne Netz."""
import datetime as dt
import hashlib
import json
import os

import pytest

from fruehwarn import lieferung

JETZT = dt.datetime(2026, 10, 26, 7, 10, tzinfo=dt.timezone.utc)
DATEN = {
    "ampel": [{"id": "gesamt", "status": "gelb", "stand": "2026-10-26"}, {"id": "sentiment", "status": "gruen", "score": 33.07}],
    "indikatoren": [{"id": "zinskurve", "wert": 0.52, "status": "gelb"}, {"id": "cape", "wert": 40.4, "status": "rot"}],
    "risiko": [{"id": "p10", "wert": 12.66}, {"id": "p20", "wert": 0.95}],
    "verlauf": [{"id": "cape", "datum": "2026-09-01", "wert": 40.1}, {"id": "cape", "datum": "2026-10-01", "wert": 40.4}],
    "ampel_verlauf": [{"datum": "2026-10-23", "gesamt": "gelb"}],
    "risiko_verlauf": [{"datum": "2025-10-01", "zustand": 0, "p10": 11.0}],
    "sammelreihen": [{"reihe": "aaii", "datum": "2026-10-21", "wert1": 30.1, "wert2": 17.3, "wert3": 52.6}],
    "bewertung": [{"id": "zinskurve", "sterne": 3}],
}


def _schreiben(ordner, daten=DATEN, erstellt="2026-10-26T05:12:00Z", status="ok", manifest_aendern=None):
    os.makedirs(ordner, exist_ok=True)
    ds = {}
    for name, zeilen in daten.items():
        inhalt = json.dumps(zeilen).encode()
        open(os.path.join(ordner, f"{name}.json"), "wb").write(inhalt)
        ds[name] = dict(datei=f"{name}.json", zeilen=len(zeilen), sha256=hashlib.sha256(inhalt).hexdigest())
    m = dict(schema=1, erstellt=erstellt, lauf=dict(id=7, status=status), stichtag="2026-10-26", datensaetze=ds)
    if manifest_aendern:
        manifest_aendern(m)
    json.dump(m, open(os.path.join(ordner, "manifest.json"), "w"))
    return ordner


def test_manifest_ok(tmp_path):
    assert lieferung.pruefen(_schreiben(str(tmp_path)), JETZT) == []


def test_manifest_teilweise_ist_erlaubt(tmp_path):
    assert lieferung.pruefen(_schreiben(str(tmp_path), status="teilweise"), JETZT) == []


@pytest.mark.parametrize("kwargs, erwartet", [
    (dict(status="fehler"), "Status"),
    (dict(erstellt="2026-10-24T05:12:00Z"), "Stunden alt"),
    (dict(erstellt="2026-10-27T05:12:00Z"), "Zukunft"),
    (dict(manifest_aendern=lambda m: m.update(schema=2)), "Schema"),
    (dict(manifest_aendern=lambda m: m["datensaetze"]["verlauf"].update(sha256="0" * 64)), "Prüfsumme"),
    (dict(manifest_aendern=lambda m: m["datensaetze"].pop("risiko")), "risiko: fehlt"),
])
def test_manifest_abgelehnt(tmp_path, kwargs, erwartet):
    gruende = lieferung.pruefen(_schreiben(str(tmp_path), **kwargs), JETZT)
    assert any(erwartet in g for g in gruende), gruende


def test_manifest_fehlt(tmp_path):
    assert "nicht lesbar" in lieferung.pruefen(str(tmp_path), JETZT)[0]


def test_vergleich_identisch(tmp_path):
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"))
    identisch, bericht = lieferung.vergleichen(alt, neu)
    assert identisch and "identisch" in bericht


def test_vergleich_findet_abweichungen(tmp_path):
    geaendert = json.loads(json.dumps(DATEN))
    geaendert["indikatoren"][1]["wert"] = 40.5
    geaendert["verlauf"].append({"id": "cape", "datum": "2026-11-01", "wert": 40.6})
    geaendert["sammelreihen"] = []
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"), daten=geaendert)
    identisch, bericht = lieferung.vergleichen(alt, neu)
    assert not identisch
    assert "cape · wert: Dashboard 40.4 → Lieferung 40.5" in bericht
    assert "Nur in der Lieferung: cape / 2026-11-01" in bericht
    assert "Nur im Dashboard: aaii / 2026-10-21" in bericht


def test_vergleich_liest_dashboard_format_mit_rows(tmp_path):
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"))
    json.dump({"rows": DATEN["sammelreihen"]}, open(os.path.join(alt, "sammelreihen.json"), "w"))
    assert lieferung.vergleichen(alt, neu)[0]


def test_fehlendes_feld_gilt_wie_none(tmp_path):
    ohne = json.loads(json.dumps(DATEN))
    ohne["sammelreihen"][0].pop("wert3")
    mit = json.loads(json.dumps(DATEN))
    mit["sammelreihen"][0]["wert3"] = None
    alt, neu = _schreiben(str(tmp_path / "alt"), daten=ohne), _schreiben(str(tmp_path / "neu"), daten=mit)
    assert lieferung.vergleichen(alt, neu)[0]
