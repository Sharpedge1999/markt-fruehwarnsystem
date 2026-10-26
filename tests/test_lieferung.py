"""Manifest-Prüfung und Vergleich der Dashboard-Lieferung. Ohne Datenbank und ohne Netz."""
import datetime as dt
import hashlib
import json
import os

import pytest

from fruehwarn import lieferung

JETZT = dt.datetime(2026, 10, 26, 7, 10, tzinfo=dt.timezone.utc)  # 08:10 Uhr in Berlin, Montag
DATEN = {
    "ampel": [{"id": "gesamt", "status": "gelb", "stand": "2026-10-26"}, {"id": "sentiment", "status": "gruen", "score": 33.07}],
    "indikatoren": [{"id": "zinskurve", "wert": 0.52, "status": "gelb"}, {"id": "cape", "wert": 40.4, "status": "rot"}],
    "risiko": [{"id": "p10", "wert": 12.66}, {"id": "p20", "wert": 0.95}, {"id": "z0", "aktuell": True}],
    "verlauf": [{"id": "cape", "datum": "2026-09-01", "wert": 40.1}, {"id": "cape", "datum": "2026-10-01", "wert": 40.4}],
    "ampel_verlauf": [{"datum": "2026-10-23", "gesamt": "gelb"}],
    "risiko_verlauf": [{"datum": "2025-10-01", "zustand": 0, "p10": 11.0}],
    "sammelreihen": [{"reihe": "aaii", "datum": "2026-10-21", "wert1": 30.1, "wert2": 17.3, "wert3": 52.6}],
    "bewertung": [{"id": "zinskurve", "sterne": 3}],
}


def _kopie():
    return json.loads(json.dumps(DATEN))


def _schreiben(ordner, daten=None, erstellt="2026-10-26T05:12:00Z", status="ok", stichtag="2026-10-26",
               manifest_aendern=None):
    daten = DATEN if daten is None else daten
    os.makedirs(ordner, exist_ok=True)
    ds = {}
    for name, zeilen in daten.items():
        inhalt = json.dumps(zeilen).encode()
        open(os.path.join(ordner, f"{name}.json"), "wb").write(inhalt)
        ds[name] = dict(datei=f"{name}.json", zeilen=len(zeilen), sha256=hashlib.sha256(inhalt).hexdigest())
    m = dict(schema=1, erstellt=erstellt, lauf=dict(id=7, status=status), stichtag=stichtag, datensaetze=ds)
    if manifest_aendern:
        manifest_aendern(m)
    json.dump(m, open(os.path.join(ordner, "manifest.json"), "w"))
    return ordner


# ---------- pruefen ----------
def test_manifest_ok(tmp_path):
    assert lieferung.pruefen(_schreiben(str(tmp_path)), JETZT) == []


def test_manifest_teilweise_ist_erlaubt(tmp_path):
    assert lieferung.pruefen(_schreiben(str(tmp_path), status="teilweise"), JETZT) == []


def test_lieferung_bis_drei_tage_alt_ist_erlaubt(tmp_path):
    # Samstagslauf fiel aus: die Lieferung vom Mittwoch (3 Tage) darf noch veröffentlicht werden
    ordner = _schreiben(str(tmp_path), stichtag="2026-10-23", erstellt="2026-10-23T04:12:00Z")
    assert lieferung.pruefen(ordner, JETZT) == []


def test_heute_berlin_nach_mitternacht():
    # 23:30 UTC ist in Berlin bereits der nächste Tag
    assert lieferung.heute_berlin(dt.datetime(2026, 10, 26, 23, 30, tzinfo=dt.timezone.utc)) == dt.date(2026, 10, 27)


def _leeres_ampel():
    d = _kopie()
    d["ampel"] = []
    return d


@pytest.mark.parametrize("kwargs, erwartet", [
    (dict(status="fehler"), "Status"),
    (dict(manifest_aendern=lambda m: m.update(lauf=None)), "Status"),
    (dict(stichtag="2026-10-22"), "Stichtag 2026-10-22 ist 4 Tage alt"),
    (dict(stichtag="2026-10-27"), "liegt nach heute"),
    (dict(stichtag=None), "ungültig"),
    (dict(erstellt="2026-10-21T05:12:00Z"), "Stunden alt"),
    (dict(erstellt="2026-10-27T05:12:00Z"), "Zukunft"),
    (dict(erstellt="gestern"), "Zeitstempel"),
    (dict(manifest_aendern=lambda m: m.update(schema=2)), "Schema"),
    (dict(manifest_aendern=lambda m: m["datensaetze"]["verlauf"].update(sha256="0" * 64)), "Prüfsumme"),
    (dict(manifest_aendern=lambda m: m["datensaetze"].pop("risiko")), "risiko: fehlt"),
    (dict(daten=_leeres_ampel()), "ampel: leer"),
])
def test_manifest_abgelehnt(tmp_path, kwargs, erwartet):
    gruende = lieferung.pruefen(_schreiben(str(tmp_path), **kwargs), JETZT)
    assert any(erwartet in g for g in gruende), gruende


def test_datendatei_fehlt(tmp_path):
    ordner = _schreiben(str(tmp_path))
    os.remove(os.path.join(ordner, "verlauf.json"))
    assert any("verlauf: Datei" in g for g in lieferung.pruefen(ordner, JETZT))


def test_manifest_fehlt(tmp_path):
    assert "nicht lesbar" in lieferung.pruefen(str(tmp_path), JETZT)[0]


# ---------- vergleichen ----------
def test_vergleich_identisch(tmp_path):
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"))
    identisch, md = lieferung.vergleichen(alt, neu)
    assert identisch and md.startswith("**Ergebnis: identisch**")


def test_vergleich_findet_abweichungen(tmp_path):
    geaendert = _kopie()
    geaendert["indikatoren"][1]["wert"] = 40.5
    geaendert["verlauf"].append({"id": "cape", "datum": "2026-11-01", "wert": 40.6})
    geaendert["sammelreihen"] = []
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"), daten=geaendert)
    identisch, md = lieferung.vergleichen(alt, neu)
    assert not identisch
    assert "cape · wert: Dashboard 40.4 → Lieferung 40.5" in md
    assert "Nur in der Lieferung: cape / 2026-11-01" in md
    assert "Nur im Dashboard: aaii / 2026-10-21" in md


def test_doppelte_schluessel_sind_abweichung(tmp_path):
    doppelt = _kopie()
    doppelt["ampel_verlauf"].append(dict(doppelt["ampel_verlauf"][0]))
    alt, neu = _schreiben(str(tmp_path / "alt"), daten=doppelt), _schreiben(str(tmp_path / "neu"))
    identisch, md = lieferung.vergleichen(alt, neu)
    assert not identisch and "Doppelte Schlüssel: Dashboard 1, Lieferung 0" in md


def test_wahrheitswert_ist_nicht_gleich_zahl(tmp_path):
    zahl = _kopie()
    zahl["risiko"][2]["aktuell"] = 1
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"), daten=zahl)
    assert not lieferung.vergleichen(alt, neu)[0]


def test_unbekanntes_format_wird_nicht_still_verglichen(tmp_path):
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"))
    json.dump({"etwas": "anderes"}, open(os.path.join(alt, "sammelreihen.json"), "w"))
    identisch, md = lieferung.vergleichen(alt, neu)
    assert not identisch and "sammelreihen" in md.splitlines()[0] and "nicht lesbar" in md


def test_dashboard_format_mit_rows(tmp_path):
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"))
    json.dump({"rows": DATEN["sammelreihen"]}, open(os.path.join(alt, "sammelreihen.json"), "w"))
    assert lieferung.vergleichen(alt, neu)[0]


def test_fehlendes_feld_gilt_wie_none(tmp_path):
    ohne, mit = _kopie(), _kopie()
    ohne["sammelreihen"][0].pop("wert3")
    mit["sammelreihen"][0]["wert3"] = None
    alt, neu = _schreiben(str(tmp_path / "alt"), daten=ohne), _schreiben(str(tmp_path / "neu"), daten=mit)
    assert lieferung.vergleichen(alt, neu)[0]


# ---------- bericht ----------
def test_bericht_schreibt_datei_und_kurze_zeile(tmp_path):
    geaendert = _kopie()
    geaendert["indikatoren"][1]["wert"] = 40.5
    alt, neu = _schreiben(str(tmp_path / "alt")), _schreiben(str(tmp_path / "neu"), daten=geaendert)
    pfad, zeile = lieferung.bericht(alt, neu, str(tmp_path / "vergleich"), JETZT)
    assert pfad.endswith("2026-10-26.md")
    inhalt = open(pfad, encoding="utf-8").read()
    assert inhalt.startswith("# Vergleich 2026-10-26\n\nManifest: MANIFEST OK")
    assert "cape · wert" in inhalt
    # Die Zusammenfassung nennt nur Ergebnis und Manifest, keine Werte aus den Datensätzen
    assert zeile == "Probelauf 2026-10-26: Ergebnis: abweichend in 1 von 7 Datensätzen (indikatoren); MANIFEST OK"
