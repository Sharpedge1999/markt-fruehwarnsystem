"""Regel-Register: Schwellen, Operatoren, Regeltexte, Methodik und Monatsnäherung passen zusammen.

Die Zahlen in den Regeltexten kommen aus dem Register (Vorlagen mit Platzhaltern). Geprüft wird hier, was
dabei noch auseinanderlaufen kann: das Vergleichszeichen im Text, der Abschnitt („Rot:“/„Gelb:“), die
Tabellen in docs/methodik.md und die Monatsnäherungen für das Korrekturrisiko."""
import os
import re

import pytest

from fruehwarn import berechnung, regeln
from fruehwarn.regeln import ERGAENZEND, REGELN, STABILITAET, STIMMUNG, UEBERHITZUNG

# Schwellen, die im Regeltext bewusst in Worten stehen
IN_WORTEN = {("trend", "gelb")}  # „knapp darunter“ = unter 0 %
# Monatsnäherungen, die bewusst von der Tagesregel abweichen (Begründung in regeln.py)
MONAT_ABWEICHEND = {"hy_spread", "trend"}

# Vergleichszeichen im Text -> Operator im Code. Bei {…_betrag} steht der Betrag einer negativen Schwelle
# im Text („≥ 20 % unter Vorjahr“ = Wert <= −20), das Zeichen ist dann gespiegelt.
TEXT_OP = {"≥": ">=", ">": ">", "≤": "<=", "<": "<", "unter": "<", "mehr als": ">", "+": ">="}
GESPIEGELT = {">=": "<=", ">": "<", "<=": ">=", "<": ">"}

METHODIK = os.path.join(os.path.dirname(__file__), "..", "docs", "methodik.md")
METHODIK_ZEILE = {
    "zinskurve": "Zinskurve 10J–3M", "hy_spread": "Hochzins-Aufschlag", "sahm": "Sahm-Regel",
    "erstantraege": "Erstanträge", "nfci": "NFCI", "trend": "S&P 500 ggü. 200-Tage-Linie",
    "cape": "Shiller-KGV", "buffett": "Buffett-Indikator", "margin": "Margin Debt ggü. Vorjahr",
}


def _stufe_von(name: str) -> str:
    return "rot" if name == "rot" or name.endswith("_rot") else "gelb"


def _schwellen(g):
    """(Name, Operator, Wert) aller Schwellen einer Regel."""
    return [(n, g.operator(n), g.schwelle(n)) for n in ("gelb", "rot", *g.p) if g.schwelle(n) is not None]


def _platzhalter(g):
    """(Name, gespiegelt, Text davor) je Platzhalter der Vorlage."""
    for m in re.finditer(r"\{(\w+?)(_betrag)?\}", g.vorlage):
        yield m.group(1), bool(m.group(2)), g.vorlage[:m.start()]


@pytest.mark.parametrize("rid", list(REGELN))
def test_jede_schwelle_steht_als_platzhalter_im_text(rid):
    g = REGELN[rid]
    im_text = {n for n, _, _ in _platzhalter(g)}
    fehlt = [n for n, _, _ in _schwellen(g) if n not in im_text and (rid, n) not in IN_WORTEN]
    assert not fehlt, f"{rid}: Schwelle nicht im Regeltext: {fehlt}"
    assert not re.search(r"\{\w+\}", g.regel), "Platzhalter nicht ersetzt"


@pytest.mark.parametrize("rid", list(REGELN))
def test_vergleichszeichen_im_text_passt_zum_code(rid):
    g = REGELN[rid]
    for name, gespiegelt, davor in _platzhalter(g):
        m = re.search(r"(≥|≤|>|<|mehr als|unter)\s*$", davor)
        assert m, f"{rid}: vor {{{name}}} steht kein Vergleich: …{davor[-25:]!r}"
        op = TEXT_OP[m.group(1)]
        assert (GESPIEGELT[op] if gespiegelt else op) == g.operator(name), \
            f"{rid}: Text „{m.group(1)} {{{name}}}“, Code {g.operator(name)} {g.schwelle(name)}"


@pytest.mark.parametrize("rid", list(REGELN))
def test_schwelle_steht_im_richtigen_abschnitt(rid):
    g = REGELN[rid]
    for name, _, davor in _platzhalter(g):
        abschnitte = re.findall(r"(Rot|Gelb):", davor)
        assert abschnitte, f"{rid}: {{{name}}} steht vor „Rot:“/„Gelb:“"
        if g.rot is None and name == "gelb":
            continue  # OECD: rot = unter 100 und fallend, die Schwelle 100 gilt für beide Stufen
        assert abschnitte[-1].lower() == _stufe_von(name), f"{rid}: {{{name}}} steht im Abschnitt {abschnitte[-1]}"


def _methodik_paare(zelle: str) -> set:
    """(Operator, Wert) aus einer Tabellenzelle; Fenster wie „< 12 Monaten“ zählen nicht als Schwelle."""
    paare = set()
    for op, zahl in re.findall(r"(≥|≤|>|<|\+)\s?(−?\d+(?:,\d+)?)(?![\d,])(?!\s?(?:Monat|Woche|Tag))", zelle):
        paare.add((TEXT_OP[op], float(zahl.replace("−", "-").replace(",", "."))))
    return paare


@pytest.mark.parametrize("rid", list(METHODIK_ZEILE))
def test_methodik_tabelle_passt_zum_register(rid):
    g = REGELN[rid]
    zeilen = [z for z in open(METHODIK, encoding="utf-8") if z.startswith(f"| {METHODIK_ZEILE[rid]}")]
    assert len(zeilen) == 1, f"Methodik-Zeile für {rid} nicht eindeutig"
    _, rot_zelle, gelb_zelle = [z.strip() for z in zeilen[0].strip().strip("|").split("|")]
    for stufe, zelle in (("rot", rot_zelle), ("gelb", gelb_zelle)):
        erwartet = {(op, float(v)) for n, op, v in _schwellen(g) if _stufe_von(n) == stufe}
        assert _methodik_paare(zelle) == erwartet, f"{rid} {stufe}: Methodik „{zelle}“, Register {erwartet}"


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
    with pytest.raises(ValueError):
        REGELN["cli"].stufe(99)  # keine rote Schwelle: eigene Regel in Statusregeln.cli


def test_weitere_schwellen_nutzen_ihren_operator():
    g = REGELN["erstantraege"]
    assert g.trifft("vorjahr_gelb", 5) and not g.trifft("vorjahr_gelb", 4.99)
    g = REGELN["hy_spread"]
    assert g.trifft("anstieg_rot", 1.5) and not g.trifft("anstieg_rot", 1.49)


def test_deutsche_zahlen():
    assert [regeln.deutsch(x) for x in (6.0, 1.5, 0.75, -0.3, 0, -20, 15)] == ["6", "1,5", "0,75", "−0,3", "0", "−20", "15"]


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
        for n, (op, _) in g.p.items():
            assert op in (">=", ">", "<", "<=") and _stufe_von(n) in n, n


def test_zeilen_kommen_aus_dem_register(ergebnis):
    alle = {**REGELN, **STIMMUNG}
    for z in ergebnis["indikatoren"]:
        g = alle[z["id"]]
        assert (z["schwelle_gelb"], z["schwelle_rot"], z["regel"], z["name"]) == (g.gelb, g.rot, g.regel, g.name)


def test_berechnung_exportiert_klassifikation():
    # bestehende Importe aus fruehwarn.berechnung bleiben gültig
    assert berechnung.gesamt is regeln.gesamt and berechnung.sent_label is regeln.sent_label


def test_jede_nicht_taegliche_reihe_hat_einen_verzug():
    """Für vergangene Stichtage zählt der Veröffentlichungsverzug. Eine Monats- oder Wochenreihe ohne Eintrag
    bekäme stillschweigend einen Tag Verzug."""
    from fruehwarn.quellen import STAMM
    nicht_taeglich = {k for k, v in STAMM.items() if v[3] != "täglich"}
    assert nicht_taeglich == set(regeln.REIHE_VERZUG), (nicht_taeglich ^ set(regeln.REIHE_VERZUG))


def test_berechnung_vergleicht_nur_ueber_das_register():
    """Kein direkter Vergleich mit einer Schwelle in berechnung.py; Ausnahmen tragen den Kommentar „# direkt“."""
    pfad = os.path.join(os.path.dirname(__file__), "..", "src", "fruehwarn", "berechnung.py")
    verdaechtig = re.compile(r"(?:[<>]=?\s*[\w\[\]\"]*\.(?:rot|gelb|monat)\b)|(?:\.(?:rot|gelb)\s*[<>])|UEBERHITZT")
    treffer = [f"{i}: {z.strip()}" for i, z in enumerate(open(pfad, encoding="utf-8"), 1)
               if verdaechtig.search(z) and "# direkt" not in z]
    assert not treffer, treffer
