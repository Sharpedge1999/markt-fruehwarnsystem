"""API-Schlüssel dürfen weder in Fehlermeldungen noch im Lauf-Protokoll (Tabelle lauf) landen.
Läuft ohne Netz und ohne Datenbank."""
from contextlib import nullcontext

import pytest

from fruehwarn import lauf, quellen
from fruehwarn.quellen import maskieren


def test_apikey_parameter_wird_maskiert(monkeypatch):
    monkeypatch.delenv("ALPHAVANTAGE_API_KEY", raising=False)
    url = "https://www.alphavantage.co/query?function=X&symbol=RSP&apikey=GEHEIM123&datatype=csv"
    assert "GEHEIM123" not in maskieren(url)
    assert "apikey=***&datatype=csv" in maskieren(url)


def test_schluessel_aus_umgebung_wird_maskiert(monkeypatch):
    monkeypatch.setenv("ALPHAVANTAGE_API_KEY", "XYZ987")
    assert maskieren("Fehler mit XYZ987 im Text") == "Fehler mit *** im Text"


def test_ohne_schluessel_bleibt_text_unveraendert(monkeypatch):
    monkeypatch.delenv("ALPHAVANTAGE_API_KEY", raising=False)
    assert maskieren("https://fred.stlouisfed.org/graph/fredgraph.csv?id=NFCI") == \
        "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NFCI"


def test_abruffehler_enthaelt_keinen_schluessel(monkeypatch):
    class Antwort:
        returncode = 0
        stdout = b"Fehlerseite\n500"
        stderr = b""

    monkeypatch.delenv("ALPHAVANTAGE_API_KEY", raising=False)  # prüft die Maskierung über den URL-Parameter
    monkeypatch.setattr(quellen.subprocess, "run", lambda *a, **k: Antwort())
    monkeypatch.setattr(quellen.time, "sleep", lambda s: None)
    with pytest.raises(quellen.AbrufFehler) as fehler:
        quellen.get("https://example.test/query?apikey=GEHEIM123", tries=2)
    assert "GEHEIM123" not in str(fehler.value)


def test_lauf_protokoll_enthaelt_keinen_schluessel(monkeypatch):
    monkeypatch.setenv("ALPHAVANTAGE_API_KEY", "GEHEIM123")

    def kaputte_quelle():
        raise RuntimeError("Abruf fehlgeschlagen: https://example.test/query?apikey=GEHEIM123")

    class Verbindung:
        def transaction(self):
            return nullcontext()

    monkeypatch.setattr(lauf, "QUELLEN", [quellen.Quelle("test", kaputte_quelle, ersetzen=False)])
    monkeypatch.setattr(lauf.db, "eingaben_uebernehmen", lambda conn: 0)
    bericht = lauf.laden(Verbindung())
    assert bericht["test"]["status"] == "fehler"
    assert "GEHEIM123" not in str(bericht)
