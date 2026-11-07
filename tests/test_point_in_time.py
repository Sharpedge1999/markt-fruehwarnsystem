"""Point-in-time: Eine Berechnung zum Stichtag T hängt nicht von Daten ab, die an T noch nicht bekannt waren.

Geprüft wird durch Verfälschen: Werte, die an T nicht bekannt sein konnten, werden verändert; das Ergebnis
muss gleich bleiben. Gegenproben zeigen, dass die Verfälschung sonst sichtbar wäre."""
import contextlib
import datetime as dt
import hashlib
import json
import types

import pandas as pd
import pytest

from fruehwarn import lauf
from fruehwarn.berechnung import berechne
from fruehwarn.regeln import verzug_tage

TAG = pd.Timedelta(days=1)


def _verfaelscht(roh, maske):
    """Kopie, in der alle Werte mit maske(reihe_id, index) == True verändert sind."""
    out = {}
    for k, s in roh.items():
        s = s.copy()
        m = maske(k, s.index)
        s[m] = s[m] * 1.37 + 1
        out[k] = s
    return out


def _json(e):
    """Prüfsumme statt Volltext: Bei einem Fehlschlag soll pytest keinen Diff über Megabytes erzeugen."""
    return hashlib.sha256(json.dumps(e, sort_keys=True).encode()).hexdigest()


@pytest.fixture(scope="module")
def basis(rohdaten):
    cache = {}

    def rechne(tag, nur_veroeffentlicht=False):
        key = (tag, nur_veroeffentlicht)
        if key not in cache:
            cache[key] = _json(berechne(rohdaten, tag, nur_veroeffentlicht=nur_veroeffentlicht))
        return cache[key]
    return rechne


@pytest.mark.parametrize("tag", ["2026-06-30", "2025-12-31"])
def test_spaetere_beobachtungen_aendern_nichts(rohdaten, basis, tag):
    t = pd.Timestamp(tag)
    spaeter = _verfaelscht(rohdaten, lambda k, idx: idx > t)
    assert _json(berechne(spaeter, tag)) == basis(tag)


def test_unveroeffentlichtes_aendert_nichts(rohdaten, basis):
    """Beobachtet vor T, aber laut Verzug erst nach T veröffentlicht (z. B. Sahm vom Juni am 30.06.)."""
    tag = "2026-06-30"
    bekannt = pd.Timestamp(tag) + TAG
    t = pd.Timestamp(tag)
    unbekannt = _verfaelscht(rohdaten, lambda k, idx: (idx <= t) & (idx + pd.Timedelta(days=verzug_tage(k)) > bekannt))
    assert _json(berechne(unbekannt, tag, nur_veroeffentlicht=True)) == basis(tag, True)
    # Gegenprobe: Ohne den Schnitt nach Veröffentlichung wäre die Verfälschung sichtbar (Anzeigefelder, Verlauf)
    assert _json(berechne(unbekannt, tag)) != basis(tag)


def test_grenze_tagesreihe(rohdaten, basis):
    """Ein Tageswert vom Stichtag selbst zählt mit (Verzug 1 Tag: am Folgetag bekannt)."""
    spx = rohdaten["fred:SP500"]
    tag = spx.index[spx.index <= pd.Timestamp("2026-06-30")][-1]
    geaendert = _verfaelscht(rohdaten, lambda k, idx: (idx == tag) if k == "fred:SP500" else (idx != idx))
    for nv in (False, True):
        assert _json(berechne(geaendert, tag.strftime("%Y-%m-%d"), nur_veroeffentlicht=nv)) != basis(tag.strftime("%Y-%m-%d"), nv)


def test_grenze_monatsreihe_mit_verzug(rohdaten):
    """Sahm vom 01.05. ist nach 37 Tagen bekannt: ab Stichtag 06.06. (Folgetag 07.06.) zählt er, am 05.06. nicht."""
    beob = pd.Timestamp("2026-05-01")
    assert beob in rohdaten["fred:SAHMREALTIME"].index
    geaendert = _verfaelscht(rohdaten, lambda k, idx: (idx == beob) if k == "fred:SAHMREALTIME" else (idx != idx))

    def sahm(daten, tag):
        z = {r["id"]: r for r in berechne(daten, tag, nur_veroeffentlicht=True)["indikatoren"]}["sahm"]
        return z["wert"], z["zusatz"], z["stand"]
    assert sahm(geaendert, "2026-06-05") == sahm(rohdaten, "2026-06-05")
    assert sahm(geaendert, "2026-06-06") != sahm(rohdaten, "2026-06-06")


def test_kein_datum_nach_stichtag(rohdaten):
    tag = "2026-06-30"
    e = berechne(rohdaten, tag, nur_veroeffentlicht=True)
    # Wochenwerte tragen das Datum ihres Freitags (W-FRI); die laufende Woche darf deshalb bis zu 6 Tage
    # nach dem Stichtag beschriftet sein, enthält aber nur Daten bis zum Stichtag (siehe Tests oben).
    wochenende = (pd.Timestamp(tag) + pd.Timedelta(days=6)).strftime("%Y-%m-%d")
    assert max(z["datum"] for z in e["verlauf"]) <= wochenende
    assert max(z["stand"] for z in e["indikatoren"]) <= tag
    assert max(z["datum"] for z in e["ampel_verlauf"]) <= tag
    assert max(z["datum"] for z in e["risiko_verlauf"]) <= tag


def test_tageslauf_rechnet_mit_allem_vergangenheit_nur_mit_veroeffentlichtem(monkeypatch):
    aufrufe = []
    monkeypatch.setattr(lauf.db, "reihen_laden", lambda conn: {})
    monkeypatch.setattr(lauf.db, "ergebnis_speichern", lambda *a, **k: None)
    monkeypatch.setattr(lauf, "berechne", lambda S, heute, nur_veroeffentlicht: aufrufe.append(nur_veroeffentlicht)
                        or {"stichtag": heute or pd.Timestamp.today().strftime("%Y-%m-%d")})
    conn = types.SimpleNamespace(transaction=contextlib.nullcontext)
    lauf.berechnen(conn, None)
    lauf.berechnen(conn, "2026-06-30")
    lauf.berechnen(conn, dt.date.today().isoformat())  # ausdrücklich heute = Tageslauf
    assert aufrufe == [False, True, False]


def test_leere_reihe_ohne_datumsindex(rohdaten):
    """Optionale Reihen dürfen als leere Series ohne Datumsindex kommen (wie vor Point-in-time)."""
    daten = dict(rohdaten, **{"cboe:putcall_total": pd.Series(dtype=float)})
    berechne(daten, "2026-10-25")
