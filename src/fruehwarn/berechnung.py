"""Berechnung von Ampel, Indikatorstatus, Stimmung und Korrekturrisiko aus den Rohdaten.

Eingabe ist ein Dict {reihen_id: pd.Series} (siehe db.reihen_laden), Ausgabe ein Dict mit den Zeilen für
Ampel, Indikatoren, Verläufe und Risiko. Die Regeln entsprechen dem Dashboard-Stand v3 (25.10.2026);
ihre Herleitung steht in research/ und docs/methodik.md.
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd

LEER = pd.Series(dtype=float)


def asof(s, d, lag_days=0):
    """Letzter Wert, der am Tag d (nach Veröffentlichungsverzug) bekannt war."""
    s2 = s[s.index + pd.Timedelta(days=lag_days) <= d]
    return (s2.index[-1], s2.iloc[-1]) if len(s2) else (None, np.nan)


# ---------- Klassifikation (rein, testbar) ----------
def sent_label(x):
    return ("Extreme Angst" if x < 25 else "Angst" if x < 45 else "Neutral" if x <= 55
            else "Gier" if x <= 75 else "Extreme Gier")


def sent_status(x):
    return "rot" if x > 75 else "gelb" if (x > 55 or x < 25) else "gruen"


# ---------- Säulen und Gesamtampel ----------
def saeule(stati):
    stati = [s for s in stati if s]
    r, g = stati.count("rot"), stati.count("gelb")
    st = "rot" if r >= 2 else "gelb" if (r >= 1 or g >= 2) else "gruen"
    return st, r, g, len(stati)


def gesamt(stab, r_stab, ueb, sent):
    """Rot nur bei echtem Stress: Stabilität rot, oder mindestens ein roter Stressindikator
    trifft auf Überhitzung bzw. extreme Gier. Bewertung allein reicht nie für Rot."""
    extrem = sent > 75 or sent < 25
    if stab == "rot" or (r_stab >= 1 and (ueb == "rot" or sent > 75)):
        return "rot"
    if stab == "gelb" or ueb == "rot" or extrem:
        return "gelb"
    return "gruen"


def berechne(S: dict[str, pd.Series], heute=None) -> dict:
    """Berechnet alle Dashboard-Zeilen zum Stichtag `heute` (Standard: heutiges Datum)."""
    HEUTE = pd.Timestamp(heute) if heute is not None else pd.Timestamp(dt.date.today())
    opt = lambda k: S.get(k, LEER)  # optionale Reihen dürfen fehlen
    t10y3m, t10y2y = S["fred:T10Y3M"], S["fred:T10Y2Y"]
    hy, ig = S["fred:BAMLH0A0HYM2"], S["fred:BAMLC0A0CM"]
    sahm, claims, nfci = S["fred:SAHMREALTIME"], S["fred:IC4WSA"], S["fred:NFCI"]
    spx, vix, vix3m = S["fred:SP500"], S["fred:VIXCLS"], S["fred:VXVCLS"]
    dgs10, real10 = S["fred:DGS10"], S["fred:DFII10"]
    equities, gdp, permit = S["fred:NCBEILQ027S"], S["fred:GDP"], S["fred:PERMIT"]  # Mio. USD; Mrd. USD annualisiert
    cape = S["multpl:shiller-pe"]
    margin = S["finra:margin_debit"]
    ebp, ebp_prob = S["fed:ebp"], S["fed:ebp_prob"] * 100
    cli = S["oecd:cli_usa"]
    putcall = opt("cboe:putcall_total")
    aaii_bull, aaii_bear = opt("aaii:bullish"), opt("aaii:bearish")
    aaii_spread = (aaii_bull - aaii_bear).dropna()
    breite_rel = (opt("alphavantage:RSP") / opt("alphavantage:SPY")).dropna()

    # ---------- abgeleitete Reihen ----------
    buffett = (equities / 1000 / gdp * 100).dropna()  # in % des BIP
    margin_yoy = (margin / margin.shift(12) - 1).dropna() * 100
    spx_sma200 = spx.rolling(200).mean()
    spx_dist200 = (spx / spx_sma200 - 1).dropna() * 100
    permit_yoy = (permit / permit.shift(12) - 1).dropna() * 100
    breite_26 = (breite_rel / breite_rel.shift(26) - 1).dropna() * 100
    breite_13 = (breite_rel / breite_rel.shift(13) - 1).dropna() * 100
    pc10 = putcall.rolling(10).mean().dropna()

    # Veröffentlichungsverzug in Tagen (Beobachtungsdatum -> bekannt)
    LAG = dict(daily=1, nfci=5, claims=5, sahm=37, cape=0, buffett=165, margin=50, ebp=35, cli=45, permit=48, aaii=1, breite=1)

    # ---------- Statusregeln (None = für diesen Zeitpunkt keine Daten) ----------
    def st_zinskurve(d):
        s = t10y3m[t10y3m.index <= d - pd.Timedelta(days=LAG["daily"])]
        if len(s) < 63:
            return None, np.nan, np.nan, None
        m = s.tail(21).mean()  # ~Monatsmittel
        r63 = s.rolling(63).mean()
        inv = r63[r63 < 0]
        ende_inv = inv.index[-1] if len(inv) else None
        kurz_nach_inv = ende_inv is not None and (d - ende_inv).days <= 365 and m > 0
        prob = 0.5 * (1 + math.erf((-0.5333 - 0.6330 * m) / math.sqrt(2)))
        st = "rot" if m < 0 else "gelb" if (m < 0.5 or kurz_nach_inv) else "gruen"
        return st, m, prob, s.index[-1]


    def st_hy(d):
        s = hy[hy.index <= d - pd.Timedelta(days=LAG["daily"])]
        if len(s) < 60:
            return None, np.nan, np.nan, None
        v = s.iloc[-1]
        tief = s[s.index > s.index[-1] - pd.Timedelta(days=182)].min()
        anstieg = v - tief
        st = "rot" if (v >= 6.0 or anstieg >= 1.5) else "gelb" if (v >= 4.5 or anstieg >= 0.75) else "gruen"
        return st, v, anstieg, s.index[-1]


    def st_sahm(d):
        dd, v = asof(sahm, d, LAG["sahm"])
        if dd is None:
            return None, np.nan, None
        return ("rot" if v >= 0.5 else "gelb" if v >= 0.3 else "gruen"), v, dd


    def st_claims(d):
        s = claims[claims.index + pd.Timedelta(days=LAG["claims"]) <= d]
        if len(s) < 60:
            return None, np.nan, np.nan, np.nan, None
        v = s.iloc[-1]
        tief = s[s.index > s.index[-1] - pd.Timedelta(days=364)].min()
        ueber_tief = (v / tief - 1) * 100
        vj = s[s.index <= s.index[-1] - pd.Timedelta(days=364)]
        yoy = (v / vj.iloc[-1] - 1) * 100 if len(vj) else np.nan
        st = "rot" if ueber_tief >= 15 else "gelb" if (ueber_tief >= 10 or yoy >= 5) else "gruen"
        return st, v, ueber_tief, yoy, s.index[-1]


    def st_nfci(d):
        s = nfci[nfci.index + pd.Timedelta(days=LAG["nfci"]) <= d]
        if len(s) < 15:
            return None, np.nan, np.nan, None
        v = s.iloc[-1]
        chg = v - s.iloc[-14]
        st = "rot" if v > 0 else "gelb" if (v > -0.3 or chg >= 0.2) else "gruen"
        return st, v, chg, s.index[-1]


    def st_trend(d):
        s = spx_dist200[spx_dist200.index <= d - pd.Timedelta(days=LAG["daily"])]
        if len(s) == 0:
            return None, np.nan, None
        v = s.iloc[-1]
        return ("rot" if v < -3 else "gelb" if v < 0 else "gruen"), v, s.index[-1]


    def st_cape(d):
        dd, v = asof(cape, d, LAG["cape"])
        _, r = asof(real10, d, LAG["daily"])
        ecy = 100 / v - r
        return ("rot" if v >= 30 else "gelb" if v >= 20 else "gruen"), v, ecy, dd


    def st_buffett(d):
        dd, v = asof(buffett, d, LAG["buffett"])
        return ("rot" if v >= 150 else "gelb" if v >= 100 else "gruen"), v, dd


    def st_margin(d):
        dd, v = asof(margin_yoy, d, LAG["margin"])
        return ("rot" if v >= 40 else "gelb" if v >= 20 else "gruen"), v, dd


    def st_ebp(d):
        dd, v = asof(ebp, d, LAG["ebp"])
        return ("rot" if v > 0.5 else "gelb" if v > 0 else "gruen"), v, dd


    def st_cli(d):
        s = cli[cli.index + pd.Timedelta(days=LAG["cli"]) <= d]
        v, chg = s.iloc[-1], s.iloc[-1] - s.iloc[-4]
        st = "rot" if (v < 100 and chg < 0) else "gelb" if (v < 100 or chg < 0) else "gruen"
        return st, v, chg, s.index[-1]


    def st_permit(d):
        dd, v = asof(permit_yoy, d, LAG["permit"])
        return ("rot" if v <= -20 else "gelb" if v <= -10 else "gruen"), v, dd


    # ---------- Stimmung (Angst & Gier, 0-100) ----------
    def pct_rank(series, window=504, minp=250):
        return series.rolling(window, min_periods=minp).apply(lambda a: (a[:-1] < a[-1]).mean() * 100, raw=True)

    idx = spx.index
    mom = (spx / spx.rolling(125).mean() - 1)
    vix_rel = (vix / vix.rolling(50).mean()).reindex(idx, method="ffill")
    kurve = (vix / vix3m).dropna().reindex(idx, method="ffill")
    junk = (hy - ig).reindex(idx, method="ffill")
    spx20 = spx.pct_change(20)
    bond20 = -8 * dgs10.reindex(idx, method="ffill").diff(20) / 100
    hafen = spx20 - bond20
    pc_d = pc10.reindex(idx, method="ffill") if len(pc10) else pd.Series(np.nan, index=idx)
    br_d = breite_13.reindex(idx, method="ffill") if len(breite_13) else pd.Series(np.nan, index=idx)
    AAII_MITTEL = 37.5 - 31.5   # langfristige Durchschnitte Bullen/Bären laut AAII
    aaii_score = (50 + (aaii_spread - AAII_MITTEL) * 50 / 30).clip(0, 100)
    aaii_d = aaii_score.reindex(idx, method="ffill", limit=10) if len(aaii_score) else pd.Series(np.nan, index=idx)

    komp = pd.DataFrame({
        "sent_momentum": pct_rank(mom),
        "sent_vix": 100 - pct_rank(vix_rel),
        "sent_kurve": 100 - pct_rank(kurve),
        "sent_kredit": 100 - pct_rank(junk),
        "sent_hafen": pct_rank(hafen),
        "sent_putcall": 100 - pct_rank(pc_d),
        "sent_breite": pct_rank(br_d),
        "sent_aaii": aaii_d,
    })
    sent_index = komp.mean(axis=1)[komp.notna().sum(axis=1) >= 5]
    roh = pd.DataFrame({"sent_momentum": mom * 100, "sent_vix": vix_rel, "sent_kurve": kurve, "sent_kredit": junk,
                        "sent_hafen": hafen * 100, "sent_putcall": pc_d, "sent_breite": br_d,
                        "sent_aaii": (aaii_spread.reindex(idx, method="ffill", limit=10) if len(aaii_spread) else pd.Series(np.nan, index=idx))})

    def bewerten(d):
        z = st_zinskurve(d); h = st_hy(d); sa = st_sahm(d); c = st_claims(d); n = st_nfci(d); t = st_trend(d)
        ca = st_cape(d); b = st_buffett(d); m = st_margin(d)
        s_dates = sent_index[sent_index.index <= d - pd.Timedelta(days=LAG["daily"])]
        s_val = s_dates.iloc[-1]
        stab = saeule([z[0], h[0], sa[0], c[0], n[0], t[0]])
        ueb = saeule([ca[0], b[0], m[0]])
        ges = gesamt(stab[0], stab[1], ueb[0], s_val)
        return dict(z=z, h=h, sa=sa, c=c, n=n, t=t, ca=ca, b=b, m=m, s=s_val, s_date=s_dates.index[-1],
                    stab=stab, ueb=ueb, ges=ges)


    # ---------- aktueller Stand ----------
    stichtag = HEUTE + pd.Timedelta(days=1)
    B = bewerten(stichtag)
    f = lambda ts: ts.strftime("%Y-%m-%d")
    r2 = lambda x: None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 2)

    LABEL = {"gruen": "Stabil", "gelb": "Erhöhte Wachsamkeit", "rot": "Hohe Korrekturgefahr"}
    SLABEL = {"gruen": "Unauffällig", "gelb": "Warnsignale", "rot": "Alarm"}

    ind = []
    def add(**k):
        ind.append(k)

    z = B["z"]
    add(id="zinskurve", saeule="stabilitaet", name="Zinskurve 10J – 3M", wert=r2(z[1]), einheit="Pp.",
        status=z[0], stand=f(z[3]), zusatz=r2(z[2] * 100), zusatz_label="Rezessionsrisiko 12 Mon. (NY-Fed-Modell)", zusatz_einheit="%",
        vergleich=r2(t10y2y.iloc[-1]), vergleich_label="10J – 2J", schwelle_gelb=0.5, schwelle_rot=0, richtung="tief_schlecht",
        regel="Rot: invertiert (Monatsmittel < 0). Gelb: flach (< 0,5 Pp.) oder eine mindestens dreimonatige Inversion endete vor weniger als 12 Monaten.",
        bilanz="Ging jeder US-Rezession seit Ende der 1960er voraus. Fehlsignale: 1966 und 2022–24 (bislang keine Rezession).",
        vorlauf="6–18 Monate", frequenz="täglich", quelle="FRED T10Y3M, T10Y2Y")
    h = B["h"]
    add(id="hy_spread", saeule="stabilitaet", name="Hochzins-Risikoaufschlag", wert=r2(h[1]), einheit="%",
        status=h[0], stand=f(h[3]), zusatz=r2(h[2]), zusatz_label="Anstieg ggü. 6-Monats-Tief", zusatz_einheit="Pp.",
        vergleich=None, vergleich_label=None, schwelle_gelb=4.5, schwelle_rot=6.0, richtung="hoch_schlecht",
        regel="Rot: ≥ 6 % oder Anstieg ≥ 1,5 Pp. ggü. 6-Monats-Tief. Gelb: ≥ 4,5 % oder Anstieg ≥ 0,75 Pp.",
        bilanz="Weitete sich vor 2000, 2007/08 und 2020 aus, bevor Aktien einbrachen. Der Kreditmarkt reagiert oft vor dem Aktienmarkt.",
        vorlauf="Wochen bis Monate", frequenz="täglich", quelle="FRED BAMLH0A0HYM2 (ICE BofA US High Yield OAS)")
    sa = B["sa"]
    add(id="sahm", saeule="stabilitaet", name="Sahm-Regel (Arbeitslosigkeit)", wert=r2(sa[1]), einheit="Pp.",
        status=sa[0], stand=f(sa[2]), zusatz=r2(sahm.iloc[-1] - sahm.iloc[-4]) if len(sahm) > 4 else None, zusatz_label="Veränderung ggü. 3 Monaten", zusatz_einheit="Pp.",
        vergleich=None, vergleich_label=None, schwelle_gelb=0.3, schwelle_rot=0.5, richtung="hoch_schlecht",
        regel="Rot: ≥ 0,5 Pp. (3-Monats-Schnitt der Arbeitslosenquote über dem Tief der letzten 12 Monate). Gelb: ≥ 0,3 Pp.",
        bilanz="Seit 1970 bei jeder Rezession ausgelöst; erstes klares Fehlsignal 2024 (Spitze 0,57). Bestätigt den Beginn einer Rezession früh.",
        vorlauf="0–3 Monate", frequenz="monatlich", quelle="FRED SAHMREALTIME")
    c = B["c"]
    add(id="erstantraege", saeule="stabilitaet", name="Erstanträge Arbeitslosenhilfe", wert=r2(c[1] / 1000), einheit="Tsd.",
        status=c[0], stand=f(c[4]), zusatz=r2(c[2]), zusatz_label="über 52-Wochen-Tief", zusatz_einheit="%",
        vergleich=r2(c[3]), vergleich_label="ggü. Vorjahr (%)", schwelle_gelb=10, schwelle_rot=15, richtung="hoch_schlecht",
        regel="Bewertet wird der Abstand des 4-Wochen-Schnitts zum 52-Wochen-Tief. Rot: ≥ 15 %. Gelb: ≥ 10 % oder > 5 % über Vorjahr.",
        bilanz="Steigen typischerweise 3–9 Monate vor einer Rezession; ein Anstieg um 15 % über das Tief ging fast immer einer Rezession voraus.",
        vorlauf="3–9 Monate", frequenz="wöchentlich", quelle="FRED IC4WSA")
    n = B["n"]
    add(id="nfci", saeule="stabilitaet", name="Finanzbedingungen (NFCI)", wert=r2(n[1]), einheit="",
        status=n[0], stand=f(n[3]), zusatz=r2(n[2]), zusatz_label="Veränderung ggü. 13 Wochen", zusatz_einheit="",
        vergleich=None, vergleich_label=None, schwelle_gelb=-0.3, schwelle_rot=0, richtung="hoch_schlecht",
        regel="0 = historischer Durchschnitt, negativ = locker. Rot: > 0. Gelb: > −0,3 oder Anstieg ≥ 0,2 in 13 Wochen.",
        bilanz="Chicago-Fed-Studie: verlässlicher Frühindikator für Finanzstress mit bis zu einem Jahr Vorlauf; Verschuldungskomponenten warnen am frühesten.",
        vorlauf="bis 12 Monate", frequenz="wöchentlich", quelle="FRED NFCI (Chicago Fed)")
    t = B["t"]
    add(id="trend", saeule="stabilitaet", name="S&P 500 ggü. 200-Tage-Linie", wert=r2(t[1]), einheit="%",
        status=t[0], stand=f(t[2]), zusatz=r2(spx.iloc[-1]), zusatz_label="S&P 500 Schlusskurs", zusatz_einheit="",
        vergleich=r2(spx_sma200.iloc[-1]), vergleich_label="200-Tage-Linie", schwelle_gelb=0, schwelle_rot=-3, richtung="tief_schlecht",
        regel="Rot: mehr als 3 % unter der 200-Tage-Linie (Filter gegen Fehlsignale). Gelb: knapp darunter.",
        bilanz="Faber (110 Jahre, 5 Märkte): unter der 200-Tage-Linie im Schnitt 60 % weniger Rendite und 30 % mehr Volatilität. Häufige Fehlsignale ohne Filter.",
        vorlauf="gleichlaufend", frequenz="täglich", quelle="FRED SP500")
    ca = B["ca"]
    add(id="cape", saeule="ueberhitzung", name="Shiller-KGV (CAPE)", wert=r2(ca[1]), einheit="",
        status=ca[0], stand=f(ca[3]), zusatz=r2(ca[2]), zusatz_label="Excess CAPE Yield (Gewinnrendite − Realzins)", zusatz_einheit="%",
        vergleich=r2((cape < ca[1]).mean() * 100), vergleich_label="Perzentil seit 1871", schwelle_gelb=20, schwelle_rot=30, richtung="hoch_schlecht",
        regel="Rot: ≥ 30. Gelb: ≥ 20. Langfristiger Durchschnitt rund 17.",
        bilanz="Erklärt rund 40 % der realen 10-Jahres-Renditen, aber kaum die nächsten 12 Monate. Werte über 30 nur um 1929, 1997–2001 und seit 2017.",
        vorlauf="Jahre (kein Timing)", frequenz="monatlich", quelle="multpl.com (Shiller-Daten), FRED DFII10")
    b = B["b"]
    add(id="buffett", saeule="ueberhitzung", name="Buffett-Indikator", wert=r2(b[1]), einheit="% BIP",
        status=b[0], stand=f(b[2]), zusatz=r2((buffett < b[1]).mean() * 100), zusatz_label="Perzentil seit 1947", zusatz_einheit="",
        vergleich=None, vergleich_label=None, schwelle_gelb=100, schwelle_rot=150, richtung="hoch_schlecht",
        regel="Börsenwert der US-Unternehmen (Fed Z.1) in % des BIP. Rot: ≥ 150 % (über dem Dotcom-Hoch). Gelb: ≥ 100 %.",
        bilanz="Laut Buffett (2001) das wohl beste Einzelmaß der Bewertung; die Hochs 2000 und 2021 gingen Bärenmärkten voraus. Kein Timing-Instrument.",
        vorlauf="Jahre (kein Timing)", frequenz="quartalsweise", quelle="FRED NCBEILQ027S, GDP")
    m = B["m"]
    add(id="margin", saeule="ueberhitzung", name="Wertpapierkredite (Margin Debt)", wert=r2(m[1]), einheit="% ggü. Vorjahr",
        status=m[0], stand=f(m[2]), zusatz=r2(margin.iloc[-1] / 1000), zusatz_label="Bestand (Mrd. USD)", zusatz_einheit="",
        vergleich=None, vergleich_label=None, schwelle_gelb=20, schwelle_rot=40, richtung="hoch_schlecht",
        regel="Wachstum der Kredite für Aktienkäufe ggü. Vorjahr. Rot: ≥ 40 %. Gelb: ≥ 20 %.",
        bilanz="Spitzen 2000, 2007 und 2021 lagen 0–6 Monate vor dem Marktgipfel; ein Jahr nach einem Margin-Hoch lag der S&P 500 in 71 % der Fälle tiefer.",
        vorlauf="0–6 Monate", frequenz="monatlich", quelle="FINRA Margin Statistics")

    # ergänzend beobachtet (nicht in der Ampel)
    e = st_ebp(stichtag)
    add(id="ebp", saeule="ergaenzend", name="Excess Bond Premium (Fed)", wert=r2(e[1]), einheit="Pp.",
        status=e[0], stand=f(e[2]), zusatz=r2(ebp_prob.loc[e[2]]) if e[2] in ebp_prob.index else None,
        zusatz_label="Rezessionswahrscheinlichkeit 12 Mon. (Fed-Modell)", zusatz_einheit="%",
        vergleich=None, vergleich_label=None, schwelle_gelb=0, schwelle_rot=0.5, richtung="hoch_schlecht",
        regel="Teil des Kreditaufschlags, der nicht durch Ausfallrisiko erklärt ist (Risikobereitschaft der Anleger). Rot: > 0,5. Gelb: > 0.",
        bilanz="Gilchrist/Zakrajšek (2012): einer der besten Rezessionsprognostiker aus dem Finanzmarkt. Monatlich, mit etwa einem Monat Verzug.",
        vorlauf="6–12 Monate", frequenz="monatlich", quelle="Federal Reserve Board (ebp_csv.csv)")
    cl = st_cli(stichtag)
    add(id="cli", saeule="ergaenzend", name="OECD-Frühindikator (statt Conference Board LEI)", wert=r2(cl[1]), einheit="",
        status=cl[0], stand=f(cl[3]), zusatz=r2(cl[2]), zusatz_label="Veränderung ggü. 3 Monaten", zusatz_einheit="",
        vergleich=None, vergleich_label=None, schwelle_gelb=100, schwelle_rot=None, richtung="tief_schlecht",
        regel="100 = langfristiger Trend. Rot: unter 100 und fallend. Gelb: unter 100 oder fallend.",
        bilanz="Frei verfügbarer Ersatz für den lizenzierten Conference Board LEI. Im eigenen Test kaum Aussagekraft für Aktienrückgänge (Faktor 1,06).",
        vorlauf="3–9 Monate", frequenz="monatlich", quelle="OECD Composite Leading Indicator (SDMX-API)")
    pe = st_permit(stichtag)
    add(id="baugenehmigungen", saeule="ergaenzend", name="Baugenehmigungen", wert=r2(pe[1]), einheit="% ggü. Vorjahr",
        status=pe[0], stand=f(pe[2]), zusatz=r2(permit.loc[pe[2]]) if pe[2] in permit.index else None, zusatz_label="Genehmigungen (Tsd., Jahresrate)", zusatz_einheit="",
        vergleich=None, vergleich_label=None, schwelle_gelb=-10, schwelle_rot=-20, richtung="tief_schlecht",
        regel="Rot: ≥ 20 % unter Vorjahr. Gelb: ≥ 10 % darunter.",
        bilanz="Der Wohnungsbau dreht meist vor der Gesamtwirtschaft. Im eigenen Test seit 1960 Faktor 2,0 und 5 von 8 Rezessionen vorher angezeigt.",
        vorlauf="6–18 Monate", frequenz="monatlich", quelle="FRED PERMIT")

    SENT = [
        ("sent_momentum", "Momentum", "S&P 500 ggü. 125-Tage-Schnitt (%)", "Hoher Abstand nach oben = Gier."),
        ("sent_vix", "Volatilität", "VIX ggü. 50-Tage-Schnitt (Faktor)", "Niedriger VIX ggü. Schnitt = Sorglosigkeit."),
        ("sent_kurve", "Volatilitätskurve", "VIX ÷ VIX3M", "Über 1 (Backwardation) = akute Panik; seit 2010 nur an rund 8 % der Tage."),
        ("sent_kredit", "Nachfrage nach Hochzinsanleihen", "Hochzins- minus Investment-Grade-Aufschlag (Pp.)", "Enger Abstand = Risikofreude."),
        ("sent_hafen", "Flucht in sichere Häfen", "Aktien- minus Anleiherendite, 20 Tage (Pp.)", "Aktien vorn = Gier, Anleihen vorn = Angst."),
        ("sent_putcall", "Put-Call-Ratio", "Cboe gesamt, 10-Tage-Schnitt", "Viele Puts (hohe Ratio) = Absicherung und Angst."),
        ("sent_breite", "Marktbreite", "Gleich- ggü. marktgewichtetem S&P 500, 13 Wochen (%)", "Breiter Anstieg (Gleichgewichtung vorn) = Gier, enge Spitze = Vorsicht."),
        ("sent_aaii", "AAII-Anlegerumfrage", "Bullen minus Bären (Pp.)", "Skala: langfristiger Schnitt (+6) = 50, ±30 Punkte = 0 bzw. 100."),
    ]
    for sid, name, roh_label, regel in SENT:
        s_ok = komp[sid].dropna()
        if len(s_ok) == 0:
            continue
        kd = s_ok.index[-1]
        v = s_ok.iloc[-1]
        vgl_label = sent_label(v)
        add(id=sid, saeule="sentiment", name=name, wert=r2(v), einheit="/100", status=sent_status(v), stand=f(kd),
            zusatz=r2(roh[sid].loc[kd]), zusatz_label=roh_label, zusatz_einheit="", vergleich=None, vergleich_label=vgl_label,
            schwelle_gelb=55, schwelle_rot=75, richtung="hoch_schlecht",
            regel=regel + (" Wert = Rang des heutigen Werts in den letzten 2 Jahren (0 = maximale Angst, 100 = maximale Gier)." if sid != "sent_aaii" else ""),
            bilanz="Angelehnt an die Methodik des CNN Fear & Greed Index. Extreme wirken konträr: Nach extremer Angst folgten meist überdurchschnittliche Renditen.",
            vorlauf="Wochen bis Monate", frequenz="wöchentlich" if sid in ("sent_aaii", "sent_breite") else "täglich",
            quelle={"sent_putcall": "Cboe Daily Market Statistics", "sent_breite": "Alpha Vantage (RSP, SPY)",
                    "sent_aaii": "AAII Sentiment Survey"}.get(sid, "FRED SP500, VIXCLS, VXVCLS, BAMLH0A0HYM2, BAMLC0A0CM, DGS10"))

    # ---------- Korrekturrisiko: historische Häufigkeit je Anzahl roter Stressindikatoren ----------
    # Validiert im Walk-forward-Test ab 1985; ein Regressionsmodell mit stetigen Indikatoren schlug den Durchschnitt nicht.
    MSm = lambda s_: s_.resample("MS").mean().dropna()
    MSl = lambda s_: s_.resample("MS").last().dropna()
    spx_m = S["multpl:sp500"]
    spx_m = spx_m[spx_m.index.day == 1].sort_index().dropna()
    gs10_m, tb3_m = MSm(S["fred:GS10"]), MSm(S["fred:TB3MS"])
    baa_m, baa10_m = MSl(S["fred:BAA"]), MSl(S["fred:BAA10Y"])
    curve_m = MSm(t10y3m).combine_first((gs10_m - tb3_m).dropna())
    credit_m = (baa_m - gs10_m).dropna().combine_first(baa10_m); credit_m.update(baa10_m)
    claims_up_m = MSl((claims / claims.rolling(52).min() - 1) * 100)
    rmon = pd.date_range("1973-01-01", spx_m.index[-1], freq="MS")
    flags = pd.DataFrame({
        "zinskurve": curve_m.reindex(rmon) < 0,
        "kredit": (credit_m - credit_m.rolling(6).min()).reindex(rmon) >= 0.5,
        "sahm": sahm.shift(1).reindex(rmon) >= 0.5,
        "erstantraege": claims_up_m.reindex(rmon) >= 15,
        "nfci": MSl(nfci).reindex(rmon) > 0,
        "trend": (spx_m < spx_m.rolling(10).mean() * 0.97).reindex(rmon),
    }).fillna(False)
    zst = flags.sum(axis=1).clip(upper=3).astype(int)
    fmin = pd.concat([spx_m.shift(-k) for k in range(1, 13)], axis=1).min(axis=1)
    ddm = (fmin / spx_m - 1) * 100
    bekannt = spx_m.shift(-12).notna()
    Y = {10: (ddm <= -10).astype(float).where(bekannt).reindex(rmon), 20: (ddm <= -20).astype(float).where(bekannt).reindex(rmon)}
    GLAETT = 8  # Pseudo-Monate in Richtung Gesamtdurchschnitt, damit seltene Zustände nicht 0 oder 100 % ergeben


    def p_zustand(z_, y_, bis):
        yk = y_.loc[:bis].dropna()
        zk = zst.loc[yk.index]
        gleich = yk[zk == z_]
        return (gleich.sum() + GLAETT * yk.mean()) / (len(gleich) + GLAETT), yk.mean(), len(gleich)


    def auc_(p_, y_):
        p_, y_ = np.asarray(p_), np.asarray(y_)
        pos, neg = p_[y_ == 1], p_[y_ == 0]
        if not len(pos) or not len(neg):
            return np.nan
        rk = pd.Series(np.concatenate([pos, neg])).rank().values
        return (rk[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


    wf = []
    for t_ in rmon[rmon >= pd.Timestamp("1985-01-01")]:
        zeile = dict(datum=f(t_), zustand=int(zst[t_]))
        for g_ in (10, 20):
            p_, b_, _ = p_zustand(zst[t_], Y[g_], t_ - pd.DateOffset(months=12))
            zeile[f"p{g_}"] = r2(p_ * 100); zeile[f"basis{g_}"] = r2(b_ * 100)
            zeile[f"eintritt{g_}"] = None if pd.isna(Y[g_][t_]) else int(Y[g_][t_])
        wf.append(zeile)
    wfd = pd.DataFrame(wf)
    guete = {}
    for g_ in (10, 20):
        d_ = wfd.dropna(subset=[f"eintritt{g_}"])
        y_, p_, b_ = d_[f"eintritt{g_}"].astype(float), d_[f"p{g_}"] / 100, d_[f"basis{g_}"] / 100
        guete[g_] = dict(auc=r2(auc_(p_, y_)), bss=r2((1 - ((p_ - y_) ** 2).mean() / ((b_ - y_) ** 2).mean()) * 100), n=len(d_))

    z_jetzt = min(3, int(B["stab"][1]))
    letzt = Y[10].dropna().index[-1]
    risiko = []
    for g_ in (10, 20):
        p_, b_, n_ = p_zustand(z_jetzt, Y[g_], letzt)
        risiko.append(dict(id=f"p{g_}", name=f"Rückgang ≥ {g_} % binnen 12 Monaten", wert=r2(p_ * 100), basis=r2(b_ * 100),
                           zustand=z_jetzt, zustand_text=f"{z_jetzt}{'+' if z_jetzt == 3 else ''} von 6 Stressindikatoren rot",
                           n_zustand=n_, auc=guete[g_]["auc"], bss=guete[g_]["bss"], n_test=guete[g_]["n"], stand=f(HEUTE), ab="1973"))
    for z_ in range(4):
        zeile = dict(id=f"z{z_}", name=f"{z_}{'+' if z_ == 3 else ''} rot", aktuell=z_ == z_jetzt)
        for g_ in (10, 20):
            p_, _, n_ = p_zustand(z_, Y[g_], letzt)
            zeile[f"p{g_}"] = r2(p_ * 100); zeile["n"] = n_
            d_ = wfd[(wfd.zustand == z_)].dropna(subset=[f"eintritt{g_}"])
            zeile[f"oos_prognose{g_}"] = r2(d_[f"p{g_}"].mean()) if len(d_) else None
            zeile[f"oos_eintritt{g_}"] = r2(d_[f"eintritt{g_}"].mean() * 100) if len(d_) else None
        risiko.append(zeile)
    bf_ = buffett.copy(); bf_.index = bf_.index + pd.DateOffset(months=5)
    ueb_hist = (cape.reindex(rmon, method="ffill") >= 30) | (bf_.resample("MS").ffill().reindex(rmon) >= 150)
    yk = Y[10].dropna()
    m0 = (zst.loc[yk.index] == 0)
    u0 = ueb_hist.loc[yk.index]
    risiko.append(dict(id="bewertung_hinweis", name="Ohne Stresssignal: überhitzt vs. nicht überhitzt",
                       p_ueb=r2(yk[m0 & u0].mean() * 100), n_ueb=int((m0 & u0).sum()),
                       p_nicht=r2(yk[m0 & ~u0].mean() * 100), n_nicht=int((m0 & ~u0).sum())))
    risiko_verlauf = wf

    # Ampel-Zeilen
    stab, ueb = B["stab"], B["ueb"]
    sv = B["s"]
    n_komp = int(komp.iloc[-30:].notna().any().sum())
    def satz_saeule(name, st, r, g, n):
        if st == "gruen":
            return f"{name}: keine Warnsignale auffällig ({g} von {n} gelb)." if g else f"{name}: alle {n} Indikatoren unauffällig."
        return f"{name}: {r} von {n} Indikatoren rot, {g} gelb."

    ges = B["ges"]
    AMP = {"gruen": "Grün", "gelb": "Gelb", "rot": "Rot"}
    for r in ind:
        r["ampel"] = AMP[r["status"]] if r["status"] else "–"
    P_UEB = {"gruen": "Bewertung unauffällig", "gelb": "Bewertung erhöht",
             "rot": "Bewertung und Spekulation auf Extremniveau"}
    P_STAB = {"gruen": "keine Stresssignale in Konjunktur, Kredit- und Finanzmarkt",
              "gelb": "erste Stresssignale in Konjunktur oder Kreditmarkt",
              "rot": "deutliche Stresssignale in Konjunktur oder Kreditmarkt"}
    konj = "aber" if (ueb[0] == "rot") != (stab[0] == "rot") and "gruen" in (ueb[0], stab[0]) else "und"
    fazit = (f"{P_UEB[ueb[0]]}, {konj} {P_STAB[stab[0]]}. Stimmung: {sent_label(sv)} ({round(sv)} von 100). "
             f"Risiko eines Rückgangs um 10 % oder mehr binnen 12 Monaten: {round(risiko[0]['wert'])} % (Durchschnitt {round(risiko[0]['basis'])} %).")
    begr = {
        "rot": "Stress im Finanzsystem oder in der Konjunktur trifft auf hohe Bewertung bzw. Euphorie – die Kombination, die historisch Korrekturen vorausging.",
        "gelb": "Einzelne Warnsignale: entweder erste Stresszeichen, sehr hohe Bewertung oder extreme Stimmung. Bewertung allein sagt wenig über den Zeitpunkt.",
        "gruen": "Konjunktur, Kredit- und Finanzmarkt zeigen keinen Stress, Bewertung und Stimmung sind nicht extrem.",
    }[ges]
    ampel = [
        dict(id="gesamt", name="Gesamtlage", status=ges, label=LABEL[ges], score=None, rot=None, gelb=None, anzahl=None, text=begr,
             fazit=fazit, stand=f(HEUTE)),
        dict(id="stabilitaet", name="Stabilität", status=stab[0], label=SLABEL[stab[0]], score=None, rot=stab[1], gelb=stab[2], anzahl=stab[3],
             text=satz_saeule("Konjunktur & Finanzstress", stab[0], stab[1], stab[2], stab[3]), stand=f(HEUTE)),
        dict(id="ueberhitzung", name="Überhitzung", status=ueb[0], label=SLABEL[ueb[0]], score=None, rot=ueb[1], gelb=ueb[2], anzahl=ueb[3],
             text=satz_saeule("Bewertung & Spekulation", ueb[0], ueb[1], ueb[2], ueb[3]), stand=f(HEUTE)),
        dict(id="sentiment", name="Stimmung", status=sent_status(sv), label=sent_label(sv), score=r2(sv), rot=None, gelb=None, anzahl=n_komp,
             text=f"Angst-und-Gier-Index {round(sv)} von 100 aus {n_komp} Marktsignalen: {sent_label(sv)}.", stand=f(B['s_date'])),
    ]

    # ---------- Verläufe: wöchentlich ab 2000, davor monatlich; Monatsreihen vollständig ----------
    GRENZE = pd.Timestamp("2000-01-01")
    reihen = {
        "zinskurve": t10y3m, "hy_spread": hy, "sahm": sahm, "erstantraege": claims / 1000, "nfci": nfci,
        "trend": spx_dist200, "cape": cape, "buffett": buffett, "margin": margin_yoy,
        "ebp": ebp, "cli": cli, "baugenehmigungen": permit_yoy,
        "sp500": spx, "sp500_sma200": spx_sma200.dropna(), "sentiment_index": sent_index,
        **{k: komp[k] for k in komp.columns},
    }
    MONATLICH = {"sahm", "cape", "buffett", "margin", "ebp", "cli", "baugenehmigungen"}
    verlauf = []
    for k, s in reihen.items():
        s = s.dropna()
        if len(s) == 0:
            continue
        if k in MONATLICH:
            w = s
        else:
            alt_teil = s[s.index < GRENZE].resample("MS").last().dropna()
            neu_teil = s[s.index >= GRENZE - pd.Timedelta(days=10)].resample("W-FRI").last().dropna()
            w = pd.concat([alt_teil, neu_teil[neu_teil.index >= GRENZE]])
        for d, v in w.items():
            verlauf.append(dict(id=k, datum=f(d), wert=r2(v)))

    ampel_verlauf = []
    for d in pd.date_range("2017-01-06", HEUTE, freq="W-FRI"):
        try:
            bb = bewerten(d + pd.Timedelta(days=1))
        except (IndexError, KeyError):
            continue
        ampel_verlauf.append(dict(datum=f(d), gesamt=bb["ges"], stabilitaet=bb["stab"][0], ueberhitzung=bb["ueb"][0],
                                  sentiment=sent_status(bb["s"]), sentiment_index=r2(bb["s"]),
                                  rot_stab=bb["stab"][1], gelb_stab=bb["stab"][2], n_stab=bb["stab"][3]))

    for r in ampel:
        r["ampel"] = AMP[r["status"]]
        r.setdefault("fazit", None)
    zusammenfassung = {"stand": f(HEUTE), "gesamt": ges, "stab": list(stab), "ueb": list(ueb), "sentiment": r2(sv),
                       "komponenten": n_komp, "risiko": {r["id"]: r["wert"] for r in risiko[:2]},
                       "guete": {str(k): v for k, v in guete.items()},
                       "zeilen": {"indikatoren": len(ind), "verlauf": len(verlauf), "ampel_verlauf": len(ampel_verlauf),
                                  "risiko_verlauf": len(risiko_verlauf)},
                       "letzte": {"putcall": f(putcall.index[-1]) if len(putcall) else None,
                                  "aaii": f(aaii_spread.index[-1]) if len(aaii_spread) else None,
                                  "breite": f(breite_rel.index[-1]) if len(breite_rel) else None}}
    return dict(stichtag=f(HEUTE), ampel=ampel, indikatoren=ind, verlauf=verlauf, ampel_verlauf=ampel_verlauf,
                risiko=risiko, risiko_verlauf=risiko_verlauf, zusammenfassung=zusammenfassung)
