"""Entscheidungslogik der automatischen AAII-Erfassung (aaii_auto.py). Ohne Datenbank und Netz."""
import datetime as dt
import json

import pytest

from fruehwarn import aaii_auto

HEUTE = dt.date(2026, 10, 29)  # Donnerstag; Wochenstichtag 28.10., Vorwoche 21.10.
GESPEICHERT = [
    {"reihe": "aaii", "datum": "2026-10-21", "wert1": 36.9, "wert2": 17.3, "wert3": 45.8},
    {"reihe": "putcall", "datum": "2026-10-28", "wert1": 0.9, "wert2": 0.7, "wert3": 1.1},
]
VORWOCHE = {"datum": "2026-10-21", "bullisch": 36.9, "neutral": 17.3, "baerisch": 45.8}


def eingabe(**kw):
    e = {"datum": "2026-10-28", "bullisch": 37.8, "neutral": 20.7, "baerisch": 41.4, "vorwoche": dict(VORWOCHE)}
    e.update(kw)
    return e


def test_neue_woche_mit_bestaetigter_vorwoche():
    code, zeile, payload = aaii_auto.pruefen(eingabe(), GESPEICHERT, HEUTE)
    assert code == 0 and zeile.startswith("NEU: 2026-10-28 37.8/20.7/41.4") and "Vorwoche bestätigt" in zeile
    assert payload == {"datum": "2026-10-28", "bullisch": 37.8, "neutral": 20.7, "baerisch": 41.4}


def test_vorhandene_woche_wird_nicht_erneut_eingetragen():
    gespeichert = GESPEICHERT + [{"reihe": "aaii", "datum": "2026-10-28", "wert1": 37.8, "wert2": 20.7, "wert3": 41.4}]
    code, zeile, payload = aaii_auto.pruefen(eingabe(), gespeichert, HEUTE)
    assert code == 10 and zeile.startswith("VORHANDEN") and payload is None


def test_abweichender_gespeicherter_wert_ist_korrektur():
    gespeichert = GESPEICHERT + [{"reihe": "aaii", "datum": "2026-10-28", "wert1": 30.0, "wert2": 28.5, "wert3": 41.5}]
    code, zeile, payload = aaii_auto.pruefen(eingabe(), gespeichert, HEUTE)
    assert code == 0 and zeile.startswith("KORREKTUR") and payload["bullisch"] == 37.8


def test_vorwoche_weicht_ab_dann_nichts_eintragen():
    vw = dict(VORWOCHE, bullisch=38.9, baerisch=43.8)  # Lesefehler der Webseite simuliert
    code, zeile, payload = aaii_auto.pruefen(eingabe(vorwoche=vw), GESPEICHERT, HEUTE)
    assert code == 1 and "Vorwoche" in zeile and payload is None


def test_seite_noch_nicht_aktualisiert():
    alt = {"datum": "2026-10-21", "bullisch": 36.9, "neutral": 17.3, "baerisch": 45.8,
           "vorwoche": {"datum": "2026-10-14", "bullisch": 30, "neutral": 30, "baerisch": 40}}
    code, zeile, _ = aaii_auto.pruefen(alt, GESPEICHERT, dt.date(2026, 10, 29) + dt.timedelta(days=7))
    assert code == 3 and zeile.startswith("NICHT AKTUELL")


@pytest.mark.parametrize("aenderung, meldung", [
    ({"datum": "2026-10-29"}, "kein Mittwoch"),
    ({"datum": "2026-11-04"}, "Zukunft"),
    ({"datum": "28.10.2026"}, "Format"),
    ({"baerisch": 31.4}, "Summe"),
    ({"bullisch": "abc"}, "keine Zahl"),
    ({"neutral": 120}, "zwischen 0 und 100"),
])
def test_unplausible_eingaben(aenderung, meldung):
    code, zeile, payload = aaii_auto.pruefen(eingabe(**aenderung), GESPEICHERT, HEUTE)
    assert code == 1 and meldung in zeile and payload is None


def test_vorwoche_muss_sieben_tage_vorher_liegen():
    vw = dict(VORWOCHE, datum="2026-10-14")
    code, zeile, _ = aaii_auto.pruefen(eingabe(vorwoche=vw), GESPEICHERT, HEUTE)
    assert code == 1 and "7 Tage" in zeile


def test_komma_und_prozentzeichen():
    code, _, payload = aaii_auto.pruefen(eingabe(bullisch="37,8 %", neutral="20,7", baerisch="41,4%"), GESPEICHERT, HEUTE)
    assert code == 0 and payload == {"datum": "2026-10-28", "bullisch": 37.8, "neutral": 20.7, "baerisch": 41.4}


def test_kommandozeile_schreibt_eingang_und_protokoll(tmp_path, monkeypatch):
    e, s = tmp_path / "e.json", tmp_path / "s.json"
    ordner, protokoll = tmp_path / "aaii" / "eingang", tmp_path / "aaii" / "protokoll" / "2026-10-29.txt"
    e.write_text(json.dumps(eingabe()), encoding="utf-8")
    s.write_text(json.dumps(GESPEICHERT), encoding="utf-8")
    monkeypatch.setattr(aaii_auto, "heute_berlin", lambda: HEUTE)
    args = ["pruefen", str(e), str(s), str(ordner), str(protokoll)]
    assert aaii_auto.main(args) == 0
    assert json.loads((ordner / "2026-10-28.json").read_text(encoding="utf-8")) == {
        "datum": "2026-10-28", "bullisch": 37.8, "neutral": 20.7, "baerisch": 41.4}
    # Unlesbare Eingabe: keine weitere Eingangsdatei, aber ein Protokolleintrag
    (ordner / "2026-10-28.json").unlink()
    e.write_text("kein json", encoding="utf-8")
    assert aaii_auto.main(args) == 1 and not any(ordner.iterdir())
    zeilen = protokoll.read_text(encoding="utf-8").splitlines()
    assert len(zeilen) == 2
    assert " Exit 0 NEU: 2026-10-28 37.8/20.7/41.4" in zeilen[0]
    assert " Exit 1 UNGÜLTIG: Datei nicht lesbar" in zeilen[1]


def test_vorhandene_woche_schreibt_nur_protokoll(tmp_path, monkeypatch):
    gespeichert = GESPEICHERT + [{"reihe": "aaii", "datum": "2026-10-28", "wert1": 37.8, "wert2": 20.7, "wert3": 41.4}]
    e, s = tmp_path / "e.json", tmp_path / "s.json"
    e.write_text(json.dumps(eingabe()), encoding="utf-8")
    s.write_text(json.dumps({"rows": gespeichert}), encoding="utf-8")
    monkeypatch.setattr(aaii_auto, "heute_berlin", lambda: HEUTE)
    ordner, protokoll = tmp_path / "eingang", tmp_path / "protokoll.txt"
    assert aaii_auto.main(["pruefen", str(e), str(s), str(ordner), str(protokoll)]) == 10
    assert not ordner.exists() and "VORHANDEN" in protokoll.read_text(encoding="utf-8")


def test_falsche_argumentzahl():
    assert aaii_auto.main(["pruefen", "a", "b", "c"]) == 2


@pytest.mark.parametrize("vorwoche", ["n/a", [1, 2], 5])
def test_vorwoche_kein_objekt(vorwoche):
    code, zeile, payload = aaii_auto.pruefen(eingabe(vorwoche=vorwoche), GESPEICHERT, HEUTE)
    assert code == 1 and "Vorwoche" in zeile and payload is None


def test_kaputte_sammelreihen_werden_protokolliert(tmp_path, monkeypatch):
    e, s = tmp_path / "e.json", tmp_path / "s.json"
    e.write_text(json.dumps(eingabe()), encoding="utf-8")
    s.write_text(json.dumps(["text", 5, {"reihe": "aaii", "datum": "2026-10-21", "wert1": "x", "wert2": 1, "wert3": 1}]),
                 encoding="utf-8")
    monkeypatch.setattr(aaii_auto, "heute_berlin", lambda: HEUTE)
    protokoll = tmp_path / "p.txt"
    assert aaii_auto.main(["pruefen", str(e), str(s), str(tmp_path / "eingang"), str(protokoll)]) == 1
    assert "UNGÜLTIG: interner Fehler (ValueError)" in protokoll.read_text(encoding="utf-8")
