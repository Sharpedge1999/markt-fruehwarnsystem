"""Regel-Register: Schwellen im Code, im Regeltext, in der Methodik und in der Monatsnäherung passen zusammen."""
import os
import re

import pytest

from fruehwarn import berechnung, regeln
from fruehwarn.regeln import ERGAENZEND, REGELN, STABILITAET, STIMMUNG, UEBERHITZUNG

# Schwellen, die im Regeltext bewusst in Worten stehen
IN_WORTEN = {("trend", "gelb")}  # „knapp darunter“ = unter 0 %
# Modellparameter, keine Schwellen
KEINE_SCHWELLE = {("zinskurve", "nyfed_a"), ("zinskurve", "nyfed_b")}
# Monatsnäherungen, die bewusst von der Tagesregel abweichen (Begründung in regeln.py)
MONAT_ABWEICHEND = {"hy_spread", "trend"}

METHODIK = os.path.join(os.path.dirname(__file__), "..", "docs", "methodik.md")
METHODIK_ZEILE = {
    "zinskurve": "Zinskurve 10J–3M", "hy_spread": "Hochzins-Aufschlag", "sahm": "Sahm-Regel",
    "erstantraege": "Erstanträge", "nfci": "NFCI", "trend": "S&P 500 ggü. 200-Tage-Linie",
    "cape": "Shiller-KGV", "buffett": "Buffett-Indikator", "margin": "Margin Debt ggü. Vorjahr",
}


def _de(x) -> str:
    """6.0 -> '6', 1.5 -> '1,5', -0.3 -> '0,3' (Vorzeichen steht im Text als Wort oder −)."""
    return f"{abs(x):g}".replace(".", ",")


def _enthaelt(text: str, zahl) -> bool:
    return re.search(rf"(?<![\d,]){re.escape(_de(zahl))}(?![\d,])", text) is not None


def _schwellen(g):
    for name in ("gelb", "rot"):
        v = getattr(g, name)
        if v is not None:
            yield name, v
    for name, v in g.p.items():
        if (g.id, name) not in KEINE_SCHWELLE:
            yield name, v


@pytest.mark.parametrize("rid", list(REGELN))
def test_schwellen_stehen_im_regeltext(rid):
    g = REGELN[rid]
    fehlt = [(n, v) for n, v in _schwellen(g) if (rid, n) not in IN_WORTEN and not _enthaelt(g.regel, v)]
    assert not fehlt, f"{rid}: Schwelle nicht im Regeltext: {fehlt} – Text: {g.regel}"


@pytest.mark.parametrize("rid", list(METHODIK_ZEILE))
def test_schwellen_stehen_in_der_methodik(rid):
    g = REGELN[rid]
    zeilen = [z for z in open(METHODIK, encoding="utf-8") if z.startswith(f"| {METHODIK_ZEILE[rid]}")]
    assert len(zeilen) == 1, f"Methodik-Zeile für {rid} nicht eindeutig"
    fehlt = [(n, v) for n, v in _schwellen(g) if not _enthaelt(zeilen[0], v)]
    assert not fehlt, f"{rid}: Schwelle fehlt in docs/methodik.md: {fehlt}"


@pytest.mark.parametrize("rid", list(REGELN))
def test_schwellen_in_richtiger_reihenfolge(rid):
    g = REGELN[rid]
    if g.rot is None:
        return
    if g.vergleich in (">=", ">"):
        assert g.gelb < g.rot and g.richtung == "hoch_schlecht"
    else:
        assert g.gelb > g.rot and g.richtung == "tief_schlecht"


def test_stufenregel():
    g = REGELN["hy_spread"]  # >=
    assert [g.stufe(v) for v in (4.49, 4.5, 5.99, 6.0)] == ["gruen", "gelb", "gelb", "rot"]
    g = REGELN["baugenehmigungen"]  # <=
    assert [g.stufe(v) for v in (-9.9, -10, -19.9, -20)] == ["gruen", "gelb", "gelb", "rot"]
    g = REGELN["nfci"]  # >
    assert [g.stufe(v) for v in (-0.3, -0.29, 0, 0.01)] == ["gruen", "gelb", "gelb", "rot"]
    assert REGELN["sahm"].stufe(float("nan")) == "gruen"  # wie bisher: fehlender Wert ist nie Warnung


def test_monatsnaeherung_wie_tagesregel():
    """Das Korrekturrisiko zählt rote Stressindikatoren mit Monatsdaten. Wo die Näherung eine eigene Schwelle
    hat, muss sie in MONAT_ABWEICHEND stehen und in regeln.py begründet sein."""
    abweichend = set()
    for rid in STABILITAET:
        g = REGELN[rid]
        assert g.monat, f"{rid}: Monatsnäherung fehlt"
        if g.monat.get("rot") != g.rot:
            abweichend.add(rid)
    assert abweichend == MONAT_ABWEICHEND


def test_register_vollstaendig():
    assert list(REGELN) == STABILITAET + UEBERHITZUNG + ERGAENZEND
    assert not set(REGELN) & set(STIMMUNG)
    assert {g.saeule for g in REGELN.values()} == {"stabilitaet", "ueberhitzung", "ergaenzend"}
    assert {g.saeule for g in STIMMUNG.values()} == {"sentiment"}
    for g in list(REGELN.values()) + list(STIMMUNG.values()):
        assert g.vergleich in (">=", ">", "<", "<=")


def test_zeilen_kommen_aus_dem_register(ergebnis):
    alle = {**REGELN, **STIMMUNG}
    for z in ergebnis["indikatoren"]:
        g = alle[z["id"]]
        assert (z["schwelle_gelb"], z["schwelle_rot"], z["regel"], z["name"]) == (g.gelb, g.rot, g.regel, g.name)


def test_berechnung_exportiert_klassifikation():
    # bestehende Importe aus fruehwarn.berechnung bleiben gültig
    assert berechnung.gesamt is regeln.gesamt and berechnung.sent_label is regeln.sent_label
