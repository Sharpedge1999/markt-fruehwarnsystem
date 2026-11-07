"""Regel-Register: die einzige Stelle, an der Schwellen, Vergleichsoperatoren, Regeltexte und
Veröffentlichungsverzug stehen.

- `berechnung.py` vergleicht nur über `Regel.trifft` bzw. `Regel.stufe`; Schwelle und Operator kommen von hier.
- Die Regeltexte sind Vorlagen: Die Zahlen werden aus den Schwellen eingesetzt und können nicht abweichen.
  `test_regeln.py` prüft zusätzlich, dass das Vergleichszeichen im Text zum Operator passt und jede Schwelle
  im richtigen Abschnitt („Rot:“/„Gelb:“) steht.
- Nicht im Register: Betrachtungsfenster (z. B. 6-Monats-Tief, 52 Wochen, 13 Wochen) stehen weiter im Code der
  Statusregeln; sie sind Teil der Indikatordefinition, keine Schwelle.

Bewusst nicht angebunden sind die Skripte in `research/`. Sie dokumentieren die Herleitung (Rücktest
und Modellvergleich vom 25.10.2026) mit eigenen Datenabrufen und bleiben als Beleg unverändert.
"""
from __future__ import annotations

import operator
from dataclasses import dataclass, field

# Veröffentlichungsverzug in Tagen (Beobachtungsdatum -> bekannt)
VERZUG = dict(daily=1, nfci=5, claims=5, sahm=37, cape=0, buffett=165, margin=50, ebp=35, cli=45, permit=48,
              aaii=1, breite=1, fred_monat=32)  # fred_monat: Monatsmittel, erscheint Anfang des Folgemonats

# Verzug je Rohreihe, für Berechnungen zu einem vergangenen Stichtag (berechne(..., nur_veroeffentlicht=True)).
# Jede nicht tägliche Reihe steht hier ausdrücklich (test_regeln prüft das); tägliche: VERZUG["daily"].
REIHE_VERZUG = {
    "fred:GS10": VERZUG["fred_monat"], "fred:TB3MS": VERZUG["fred_monat"], "fred:BAA": VERZUG["fred_monat"],
    # multpl schreibt den laufenden Monat fort (wie beim CAPE): kein Verzug, aber spätere Revision
    "multpl:sp500": VERZUG["cape"],
    "fred:SAHMREALTIME": VERZUG["sahm"], "fred:IC4WSA": VERZUG["claims"], "fred:NFCI": VERZUG["nfci"],
    "multpl:shiller-pe": VERZUG["cape"], "fred:NCBEILQ027S": VERZUG["buffett"], "fred:GDP": VERZUG["buffett"],
    "finra:margin_debit": VERZUG["margin"], "fed:ebp": VERZUG["ebp"], "fed:ebp_prob": VERZUG["ebp"],
    "oecd:cli_usa": VERZUG["cli"], "fred:PERMIT": VERZUG["permit"],
    "aaii:bullish": VERZUG["aaii"], "aaii:neutral": VERZUG["aaii"], "aaii:bearish": VERZUG["aaii"],
    "alphavantage:RSP": VERZUG["breite"], "alphavantage:SPY": VERZUG["breite"],
}


def verzug_tage(reihe_id: str) -> int:
    return REIHE_VERZUG.get(reihe_id, VERZUG["daily"])


_OPS = {">=": operator.ge, ">": operator.gt, "<": operator.lt, "<=": operator.le}


def deutsch(x) -> str:
    """6.0 -> '6', 1.5 -> '1,5', -0.3 -> '−0,3' (typografisches Minus wie in den Texten)."""
    return ("−" if x < 0 else "") + f"{abs(x):g}".replace(".", ",")


@dataclass(frozen=True)
class Regel:
    """Ein Indikator: Schwellen, Operatoren und alle festen Texte der Dashboard-Zeile."""
    id: str
    saeule: str            # stabilitaet | ueberhitzung | ergaenzend | sentiment
    name: str
    einheit: str
    gelb: float | int | None
    rot: float | int | None
    richtung: str          # hoch_schlecht | tief_schlecht (Anzeige im Dashboard)
    vergleich: str         # Operator für gelb und rot: >=, >, <, <=
    vorlage: str           # Regeltext mit Platzhaltern {gelb}, {rot}, {<name>} und {<name>_betrag}
    bilanz: str
    vorlauf: str
    frequenz: str
    quelle: str
    zusatz_label: str | None = None
    zusatz_einheit: str = ""
    vergleich_label: str | None = None
    p: dict = field(default_factory=dict)       # weitere Schwellen: name -> (Operator, Wert), Name endet auf _gelb/_rot
    monat: dict = field(default_factory=dict)   # Monatsnäherung für das Korrekturrisiko
    modell: dict = field(default_factory=dict)  # Modellparameter, keine Schwellen

    def schwelle(self, name: str):
        return getattr(self, name) if name in ("gelb", "rot") else self.p[name][1]

    def operator(self, name: str) -> str:
        return self.vergleich if name in ("gelb", "rot") else self.p[name][0]

    def trifft(self, name: str, x):
        """True, wenn x die Schwelle `name` erreicht (mit dem Operator der Regel)."""
        return _OPS[self.operator(name)](x, self.schwelle(name))

    def trifft_monat(self, name: str, x):
        """Monatsnäherung fürs Korrekturrisiko: Schwelle aus `monat`, Operator wie die Tagesregel."""
        return _OPS[self.operator(name)](x, self.monat[name])

    def stufe(self, v) -> str:
        """Einfache Stufenregel: rot, wenn v die rote Schwelle erreicht, sonst gelb bzw. grün."""
        if self.rot is None:
            raise ValueError(f"{self.id} hat keine rote Schwelle und damit keine einfache Stufenregel")
        return "rot" if self.trifft("rot", v) else "gelb" if self.trifft("gelb", v) else "gruen"

    @property
    def werte(self) -> dict[str, str]:
        w = {}
        for name in ("gelb", "rot", *self.p):
            v = self.schwelle(name)
            if v is not None:
                w[name], w[f"{name}_betrag"] = deutsch(v), deutsch(abs(v))
        return w

    @property
    def regel(self) -> str:
        return self.vorlage.format(**self.werte)


def _r(**k) -> Regel:
    return Regel(**k)


REGELN: dict[str, Regel] = {r.id: r for r in [
    # ---------- Stabilität (Stressindikatoren) ----------
    _r(id="zinskurve", saeule="stabilitaet", name="Zinskurve 10J – 3M", einheit="Pp.", gelb=0.5, rot=0,
       richtung="tief_schlecht", vergleich="<",
       zusatz_label="Rezessionsrisiko 12 Mon. (NY-Fed-Modell)", zusatz_einheit="%", vergleich_label="10J – 2J",
       vorlage="Rot: invertiert (Monatsmittel < {rot}). Gelb: flach (< {gelb} Pp.) oder eine mindestens dreimonatige Inversion endete vor weniger als 12 Monaten.",
       bilanz="Ging jeder US-Rezession seit Ende der 1960er voraus. Fehlsignale: 1966 und 2022–24 (bislang keine Rezession).",
       vorlauf="6–18 Monate", frequenz="täglich", quelle="FRED T10Y3M, T10Y2Y",
       modell=dict(nyfed_a=-0.5333, nyfed_b=0.6330), monat=dict(rot=0)),
    _r(id="hy_spread", saeule="stabilitaet", name="Hochzins-Risikoaufschlag", einheit="%", gelb=4.5, rot=6.0,
       richtung="hoch_schlecht", vergleich=">=",
       zusatz_label="Anstieg ggü. 6-Monats-Tief", zusatz_einheit="Pp.",
       vorlage="Rot: ≥ {rot} % oder Anstieg ≥ {anstieg_rot} Pp. ggü. 6-Monats-Tief. Gelb: ≥ {gelb} % oder Anstieg ≥ {anstieg_gelb} Pp.",
       bilanz="Weitete sich vor 2000, 2007/08 und 2020 aus, bevor Aktien einbrachen. Der Kreditmarkt reagiert oft vor dem Aktienmarkt.",
       vorlauf="Wochen bis Monate", frequenz="täglich", quelle="FRED BAMLH0A0HYM2 (ICE BofA US High Yield OAS)",
       p=dict(anstieg_gelb=(">=", 0.75), anstieg_rot=(">=", 1.5)),
       # Hochzinsdaten gibt es erst ab 1997; für das Risikomodell ab 1973 dient der Baa-Aufschlag.
       monat=dict(anstieg_rot=0.5)),
    _r(id="sahm", saeule="stabilitaet", name="Sahm-Regel (Arbeitslosigkeit)", einheit="Pp.", gelb=0.3, rot=0.5,
       richtung="hoch_schlecht", vergleich=">=",
       zusatz_label="Veränderung ggü. 3 Monaten", zusatz_einheit="Pp.",
       vorlage="Rot: ≥ {rot} Pp. (3-Monats-Schnitt der Arbeitslosenquote über dem Tief der letzten 12 Monate). Gelb: ≥ {gelb} Pp.",
       bilanz="Seit 1970 bei jeder Rezession ausgelöst; erstes klares Fehlsignal 2024 (Spitze 0,57). Bestätigt den Beginn einer Rezession früh.",
       vorlauf="0–3 Monate", frequenz="monatlich", quelle="FRED SAHMREALTIME", monat=dict(rot=0.5)),
    _r(id="erstantraege", saeule="stabilitaet", name="Erstanträge Arbeitslosenhilfe", einheit="Tsd.", gelb=10, rot=15,
       richtung="hoch_schlecht", vergleich=">=",
       zusatz_label="über 52-Wochen-Tief", zusatz_einheit="%", vergleich_label="ggü. Vorjahr (%)",
       vorlage="Bewertet wird der Abstand des 4-Wochen-Schnitts zum 52-Wochen-Tief. Rot: ≥ {rot} %. Gelb: ≥ {gelb} % oder ≥ {vorjahr_gelb} % über Vorjahr.",
       bilanz="Steigen typischerweise 3–9 Monate vor einer Rezession; ein Anstieg um 15 % über das Tief ging fast immer einer Rezession voraus.",
       vorlauf="3–9 Monate", frequenz="wöchentlich", quelle="FRED IC4WSA",
       p=dict(vorjahr_gelb=(">=", 5)), monat=dict(rot=15)),
    _r(id="nfci", saeule="stabilitaet", name="Finanzbedingungen (NFCI)", einheit="", gelb=-0.3, rot=0,
       richtung="hoch_schlecht", vergleich=">",
       zusatz_label="Veränderung ggü. 13 Wochen",
       vorlage="0 = historischer Durchschnitt, negativ = locker. Rot: > {rot}. Gelb: > {gelb} oder Anstieg ≥ {anstieg_gelb} in 13 Wochen.",
       bilanz="Chicago-Fed-Studie: verlässlicher Frühindikator für Finanzstress mit bis zu einem Jahr Vorlauf; Verschuldungskomponenten warnen am frühesten.",
       vorlauf="bis 12 Monate", frequenz="wöchentlich", quelle="FRED NFCI (Chicago Fed)",
       p=dict(anstieg_gelb=(">=", 0.2)), monat=dict(rot=0)),
    _r(id="trend", saeule="stabilitaet", name="S&P 500 ggü. 200-Tage-Linie", einheit="%", gelb=0, rot=-3,
       richtung="tief_schlecht", vergleich="<",
       zusatz_label="S&P 500 Schlusskurs", vergleich_label="200-Tage-Linie",
       vorlage="Rot: mehr als {rot_betrag} % unter der 200-Tage-Linie (Filter gegen Fehlsignale). Gelb: knapp darunter.",
       bilanz="Faber (110 Jahre, 5 Märkte): unter der 200-Tage-Linie im Schnitt 60 % weniger Rendite und 30 % mehr Volatilität. Häufige Fehlsignale ohne Filter.",
       vorlauf="gleichlaufend", frequenz="täglich", quelle="FRED SP500",
       # Für das Risikomodell ab 1973: Monatsschnitte unter 97 % der 10-Monats-Linie (FRED-Tagesdaten reichen nur 10 Jahre zurück).
       monat=dict(faktor=0.97)),
    # ---------- Überhitzung ----------
    _r(id="cape", saeule="ueberhitzung", name="Shiller-KGV (CAPE)", einheit="", gelb=20, rot=30,
       richtung="hoch_schlecht", vergleich=">=",
       zusatz_label="Excess CAPE Yield (Gewinnrendite − Realzins)", zusatz_einheit="%", vergleich_label="Perzentil seit 1871",
       vorlage="Rot: ≥ {rot}. Gelb: ≥ {gelb}. Langfristiger Durchschnitt rund 17.",
       bilanz="Erklärt rund 40 % der realen 10-Jahres-Renditen, aber kaum die nächsten 12 Monate. Werte über 30 nur um 1929, 1997–2001 und seit 2017.",
       vorlauf="Jahre (kein Timing)", frequenz="monatlich", quelle="multpl.com (Shiller-Daten), FRED DFII10"),
    _r(id="buffett", saeule="ueberhitzung", name="Buffett-Indikator", einheit="% BIP", gelb=100, rot=150,
       richtung="hoch_schlecht", vergleich=">=",
       zusatz_label="Perzentil seit 1947",
       vorlage="Börsenwert der US-Unternehmen (Fed Z.1) in % des BIP. Rot: ≥ {rot} % (über dem Dotcom-Hoch). Gelb: ≥ {gelb} %.",
       bilanz="Laut Buffett (2001) das wohl beste Einzelmaß der Bewertung; die Hochs 2000 und 2021 gingen Bärenmärkten voraus. Kein Timing-Instrument.",
       vorlauf="Jahre (kein Timing)", frequenz="quartalsweise", quelle="FRED NCBEILQ027S, GDP"),
    _r(id="margin", saeule="ueberhitzung", name="Wertpapierkredite (Margin Debt)", einheit="% ggü. Vorjahr", gelb=20, rot=40,
       richtung="hoch_schlecht", vergleich=">=",
       zusatz_label="Bestand (Mrd. USD)",
       vorlage="Wachstum der Kredite für Aktienkäufe ggü. Vorjahr. Rot: ≥ {rot} %. Gelb: ≥ {gelb} %.",
       bilanz="Spitzen 2000, 2007 und 2021 lagen 0–6 Monate vor dem Marktgipfel; ein Jahr nach einem Margin-Hoch lag der S&P 500 in 71 % der Fälle tiefer.",
       vorlauf="0–6 Monate", frequenz="monatlich", quelle="FINRA Margin Statistics"),
    # ---------- ergänzend beobachtet (nicht in der Ampel) ----------
    _r(id="ebp", saeule="ergaenzend", name="Excess Bond Premium (Fed)", einheit="Pp.", gelb=0, rot=0.5,
       richtung="hoch_schlecht", vergleich=">",
       zusatz_label="Rezessionswahrscheinlichkeit 12 Mon. (Fed-Modell)", zusatz_einheit="%",
       vorlage="Teil des Kreditaufschlags, der nicht durch Ausfallrisiko erklärt ist (Risikobereitschaft der Anleger). Rot: > {rot}. Gelb: > {gelb}.",
       bilanz="Gilchrist/Zakrajšek (2012): einer der besten Rezessionsprognostiker aus dem Finanzmarkt. Monatlich, mit etwa einem Monat Verzug.",
       vorlauf="6–12 Monate", frequenz="monatlich", quelle="Federal Reserve Board (ebp_csv.csv)"),
    _r(id="cli", saeule="ergaenzend", name="OECD-Frühindikator (statt Conference Board LEI)", einheit="", gelb=100, rot=None,
       richtung="tief_schlecht", vergleich="<",
       zusatz_label="Veränderung ggü. 3 Monaten",
       vorlage="100 = langfristiger Trend. Rot: unter {gelb} und fallend. Gelb: unter {gelb} oder fallend.",
       bilanz="Frei verfügbarer Ersatz für den lizenzierten Conference Board LEI. Im eigenen Test kaum Aussagekraft für Aktienrückgänge (Faktor 1,06).",
       vorlauf="3–9 Monate", frequenz="monatlich", quelle="OECD Composite Leading Indicator (SDMX-API)"),
    _r(id="baugenehmigungen", saeule="ergaenzend", name="Baugenehmigungen", einheit="% ggü. Vorjahr", gelb=-10, rot=-20,
       richtung="tief_schlecht", vergleich="<=",
       zusatz_label="Genehmigungen (Tsd., Jahresrate)",
       vorlage="Rot: ≥ {rot_betrag} % unter Vorjahr. Gelb: ≥ {gelb_betrag} % darunter.",
       bilanz="Der Wohnungsbau dreht meist vor der Gesamtwirtschaft. Im eigenen Test seit 1960 Faktor 2,0 und 5 von 8 Rezessionen vorher angezeigt.",
       vorlauf="6–18 Monate", frequenz="monatlich", quelle="FRED PERMIT"),
]}

STABILITAET = ["zinskurve", "hy_spread", "sahm", "erstantraege", "nfci", "trend"]
UEBERHITZUNG = ["cape", "buffett", "margin"]
ERGAENZEND = ["ebp", "cli", "baugenehmigungen"]

# ---------- Stimmung (Angst & Gier, 0-100) ----------
SENT_GELB, SENT_ROT = 55, 75           # Status einer Komponente und des Index
SENT_EXTREM_ANGST, SENT_ANGST = 25, 45  # Grenzen der Beschriftung (Neutral bis 55, Gier bis 75)
SENT_MIN_KOMPONENTEN = 5               # Index nur, wenn mindestens so viele Komponenten Werte haben
AAII_MITTEL = 37.5 - 31.5              # langfristige Durchschnitte Bullen/Bären laut AAII
AAII_SPANNE = 30                       # ±30 Punkte um den Schnitt = 0 bzw. 100

_RANG = " Wert = Rang des heutigen Werts in den letzten 2 Jahren (0 = maximale Angst, 100 = maximale Gier)."
_SENT_BILANZ = "Angelehnt an die Methodik des CNN Fear & Greed Index. Extreme wirken konträr: Nach extremer Angst folgten meist überdurchschnittliche Renditen."
_SENT_FRED = "FRED SP500, VIXCLS, VXVCLS, BAMLH0A0HYM2, BAMLC0A0CM, DGS10"


def _s(id, name, zusatz_label, regel, frequenz="täglich", quelle=_SENT_FRED, rang=True) -> Regel:
    text = (regel + (_RANG if rang else "")).replace("{", "{{").replace("}", "}}")
    return Regel(id=id, saeule="sentiment", name=name, einheit="/100", gelb=SENT_GELB, rot=SENT_ROT,
                 richtung="hoch_schlecht", vergleich=">", vorlage=text, bilanz=_SENT_BILANZ,
                 vorlauf="Wochen bis Monate", frequenz=frequenz, quelle=quelle, zusatz_label=zusatz_label)


STIMMUNG: dict[str, Regel] = {r.id: r for r in [
    _s("sent_momentum", "Momentum", "S&P 500 ggü. 125-Tage-Schnitt (%)", "Hoher Abstand nach oben = Gier."),
    _s("sent_vix", "Volatilität", "VIX ggü. 50-Tage-Schnitt (Faktor)", "Niedriger VIX ggü. Schnitt = Sorglosigkeit."),
    _s("sent_kurve", "Volatilitätskurve", "VIX ÷ VIX3M", "Über 1 (Backwardation) = akute Panik; seit 2010 nur an rund 8 % der Tage."),
    _s("sent_kredit", "Nachfrage nach Hochzinsanleihen", "Hochzins- minus Investment-Grade-Aufschlag (Pp.)", "Enger Abstand = Risikofreude."),
    _s("sent_hafen", "Flucht in sichere Häfen", "Aktien- minus Anleiherendite, 20 Tage (Pp.)", "Aktien vorn = Gier, Anleihen vorn = Angst."),
    _s("sent_putcall", "Put-Call-Ratio", "Cboe gesamt, 10-Tage-Schnitt", "Viele Puts (hohe Ratio) = Absicherung und Angst.",
       quelle="Cboe Daily Market Statistics"),
    _s("sent_breite", "Marktbreite", "Gleich- ggü. marktgewichtetem S&P 500, 13 Wochen (%)",
       "Breiter Anstieg (Gleichgewichtung vorn) = Gier, enge Spitze = Vorsicht.", frequenz="wöchentlich",
       quelle="Alpha Vantage (RSP, SPY)"),
    _s("sent_aaii", "AAII-Anlegerumfrage", "Bullen minus Bären (Pp.)",
       f"Skala: langfristiger Schnitt (+{AAII_MITTEL:g}) = 50, ±{AAII_SPANNE} Punkte = 0 bzw. 100.", frequenz="wöchentlich",
       quelle="AAII Sentiment Survey", rang=False),
]}


def sent_label(x):
    return ("Extreme Angst" if x < SENT_EXTREM_ANGST else "Angst" if x < SENT_ANGST else "Neutral" if x <= SENT_GELB
            else "Gier" if x <= SENT_ROT else "Extreme Gier")


def sent_status(x):
    return "rot" if x > SENT_ROT else "gelb" if (x > SENT_GELB or x < SENT_EXTREM_ANGST) else "gruen"


# ---------- Säulen und Gesamtampel ----------
SAEULE_ROT_AB, SAEULE_GELB_AB = 2, 2   # Säule rot ab 2 roten; gelb ab 1 rotem oder 2 gelben Indikatoren


def saeule(stati):
    stati = [s for s in stati if s]
    r, g = stati.count("rot"), stati.count("gelb")
    st = "rot" if r >= SAEULE_ROT_AB else "gelb" if (r >= 1 or g >= SAEULE_GELB_AB) else "gruen"
    return st, r, g, len(stati)


def gesamt(stab, r_stab, ueb, sent):
    """Rot nur bei echtem Stress: Stabilität rot, oder mindestens ein roter Stressindikator
    trifft auf Überhitzung bzw. extreme Gier. Bewertung allein reicht nie für Rot."""
    extrem = sent > SENT_ROT or sent < SENT_EXTREM_ANGST
    if stab == "rot" or (r_stab >= 1 and (ueb == "rot" or sent > SENT_ROT)):
        return "rot"
    if stab == "gelb" or ueb == "rot" or extrem:
        return "gelb"
    return "gruen"


# ---------- Korrekturrisiko ----------
RISIKO_START = "1973-01-01"   # Beginn der Zustandshistorie
RISIKO_TEST_AB = "1985-01-01"  # Beginn des Echtzeit-Tests
RISIKO_GLAETTUNG = 8          # Pseudo-Monate in Richtung Gesamtdurchschnitt
RISIKO_MAX_ZUSTAND = 3        # 3 steht für „3 oder mehr“ rote Stressindikatoren
RISIKO_SCHWELLEN = (10, 20)   # Rückgang in % binnen 12 Monaten
