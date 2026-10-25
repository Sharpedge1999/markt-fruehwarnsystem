import pytest

from fruehwarn.berechnung import gesamt, saeule, sent_label, sent_status


@pytest.mark.parametrize("stati, erwartet", [
    (["gruen"] * 6, ("gruen", 0, 0, 6)),
    (["gelb", "gruen", "gruen"], ("gruen", 0, 1, 3)),
    (["gelb", "gelb", "gruen"], ("gelb", 0, 2, 3)),
    (["rot", "gruen", "gruen"], ("gelb", 1, 0, 3)),
    (["rot", "rot", "gruen"], ("rot", 2, 0, 3)),
    ([None, "rot", "gruen"], ("gelb", 1, 0, 2)),  # fehlende Daten zählen nicht
])
def test_saeule(stati, erwartet):
    assert saeule(stati) == erwartet


def test_gesamt_bewertung_allein_nie_rot():
    assert gesamt("gruen", 0, "rot", 50) == "gelb"


def test_gesamt_stress_trifft_ueberhitzung():
    assert gesamt("gelb", 1, "rot", 50) == "rot"
    assert gesamt("gelb", 1, "gruen", 80) == "rot"


def test_gesamt_stabilitaet_rot():
    assert gesamt("rot", 2, "gruen", 40) == "rot"


def test_gesamt_ruhig():
    assert gesamt("gruen", 0, "gruen", 50) == "gruen"
    assert gesamt("gruen", 0, "gruen", 20) == "gelb"  # extreme Angst


@pytest.mark.parametrize("x, label, status", [
    (10, "Extreme Angst", "gelb"), (33, "Angst", "gruen"), (50, "Neutral", "gruen"),
    (60, "Gier", "gelb"), (80, "Extreme Gier", "rot"),
])
def test_stimmung(x, label, status):
    assert sent_label(x) == label
    assert sent_status(x) == status
