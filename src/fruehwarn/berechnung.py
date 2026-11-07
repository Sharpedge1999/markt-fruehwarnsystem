"""Berechnung von Ampel, Indikatorstatus, Stimmung und Korrekturrisiko aus den Rohdaten.

Eingabe ist ein Dict {reihen_id: pd.Series} (siehe db.reihen_laden), Ausgabe ein Dict mit den Zeilen für
Ampel, Indikatoren, Verläufe und Risiko. Schwellen und Texte stehen im Regel-Register (`regeln.py`);
ihre Herleitung steht in research/ und docs/methodik.md.

Aufbau von `berechne()`:
  1. `Reihen`         Rohreihen und abgeleitete Reihen
  2. `Statusregeln`   Status je Indikator zu einem Datum (mit Veröffentlichungsverzug)
  3. `_stimmung`      Angst-und-Gier-Index aus 8 Komponenten
  4. `_indikatoren`   Dashboard-Zeilen der Indikatoren
  5. `_korrekturrisiko` Risiko je Zustand, Echtzeit-Test, Kalibrierung
  6. `_ampel`, `_verlaeufe`, `_ampel_verlauf`, Zusammenfassung
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd

from .regeln import (AAII_MITTEL, AAII_SPANNE, ERGAENZEND, REGELN, RISIKO_GLAETTUNG, RISIKO_MAX_ZUSTAND,
                     RISIKO_SCHWELLEN, RISIKO_START, RISIKO_TEST_AB, SENT_MIN_KOMPONENTEN, STABILITAET, STIMMUNG,
                     UEBERHITZUNG, VERZUG, gesamt, saeule, sent_label,
                     sent_status, verzug_tage)

__all__ = ["berechne", "asof", "gesamt", "saeule", "sent_label", "sent_status"]

LEER = pd.Series(dtype=float)
TAG = pd.Timedelta(days=1)


def asof(s, d, lag_days=0):
    """Letzter Wert, der am Tag d (nach Veröffentlichungsverzug) bekannt war."""
    s2 = s[s.index + pd.Timedelta(days=lag_days) <= d]
    return (s2.index[-1], s2.iloc[-1]) if len(s2) else (None, np.nan)


def _f(ts):
    return ts.strftime("%Y-%m-%d")


def _r2(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 2)


# ---------- 1. Reihen ----------
class Reihen:
    """Rohreihen aus der Datenbank und daraus abgeleitete Reihen. Optionale Reihen dürfen fehlen."""

    def __init__(self, S: dict[str, pd.Series]):
        opt = lambda k: S.get(k, LEER)
        self.S = S
        self.t10y3m, self.t10y2y = S["fred:T10Y3M"], S["fred:T10Y2Y"]
        self.hy, self.ig = S["fred:BAMLH0A0HYM2"], S["fred:BAMLC0A0CM"]
        self.sahm, self.claims, self.nfci = S["fred:SAHMREALTIME"], S["fred:IC4WSA"], S["fred:NFCI"]
        self.spx, self.vix, self.vix3m = S["fred:SP500"], S["fred:VIXCLS"], S["fred:VXVCLS"]
        self.dgs10, self.real10 = S["fred:DGS10"], S["fred:DFII10"]
        # Mio. USD; Mrd. USD annualisiert
        self.equities, self.gdp, self.permit = S["fred:NCBEILQ027S"], S["fred:GDP"], S["fred:PERMIT"]
        self.cape = S["multpl:shiller-pe"]
        self.margin = S["finra:margin_debit"]
        self.ebp, self.ebp_prob = S["fed:ebp"], S["fed:ebp_prob"] * 100
        self.cli = S["oecd:cli_usa"]
        self.putcall = opt("cboe:putcall_total")
        aaii_bull, aaii_bear = opt("aaii:bullish"), opt("aaii:bearish")
        self.aaii_spread = (aaii_bull - aaii_bear).dropna()
        self.breite_rel = (opt("alphavantage:RSP") / opt("alphavantage:SPY")).dropna()

        # abgeleitete Reihen
        self.buffett = (self.equities / 1000 / self.gdp * 100).dropna()  # in % des BIP
        self.margin_yoy = (self.margin / self.margin.shift(12) - 1).dropna() * 100
        self.spx_sma200 = self.spx.rolling(200).mean()
        self.spx_dist200 = (self.spx / self.spx_sma200 - 1).dropna() * 100
        self.permit_yoy = (self.permit / self.permit.shift(12) - 1).dropna() * 100
        self.breite_13 = (self.breite_rel / self.breite_rel.shift(13) - 1).dropna() * 100
        self.pc10 = self.putcall.rolling(10).mean().dropna()


# ---------- 2. Statusregeln (None = für diesen Zeitpunkt keine Daten) ----------
class Statusregeln:
    """Status je Indikator zum Datum d; berücksichtigt nur, was nach Veröffentlichungsverzug bekannt war."""

    def __init__(self, R: Reihen):
        self.R = R

    def zinskurve(self, d):
        g = REGELN["zinskurve"]
        s = self.R.t10y3m[self.R.t10y3m.index <= d - pd.Timedelta(days=VERZUG["daily"])]
        if len(s) < 63:
            return None, np.nan, np.nan, None
        m = s.tail(21).mean()  # ~Monatsmittel
        r63 = s.rolling(63).mean()
        inv = r63[g.trifft("rot", r63)]  # Inversion: 63-Tage-Mittel unter der roten Schwelle
        ende_inv = inv.index[-1] if len(inv) else None
        kurz_nach_inv = ende_inv is not None and (d - ende_inv).days <= 365 and m > g.rot  # direkt: wieder positiv
        prob = 0.5 * (1 + math.erf((g.modell["nyfed_a"] - g.modell["nyfed_b"] * m) / math.sqrt(2)))
        st = "rot" if g.trifft("rot", m) else "gelb" if (g.trifft("gelb", m) or kurz_nach_inv) else "gruen"
        return st, m, prob, s.index[-1]

    def hy_spread(self, d):
        g = REGELN["hy_spread"]
        s = self.R.hy[self.R.hy.index <= d - pd.Timedelta(days=VERZUG["daily"])]
        if len(s) < 60:
            return None, np.nan, np.nan, None
        v = s.iloc[-1]
        tief = s[s.index > s.index[-1] - pd.Timedelta(days=182)].min()
        anstieg = v - tief
        st = ("rot" if (g.trifft("rot", v) or g.trifft("anstieg_rot", anstieg))
              else "gelb" if (g.trifft("gelb", v) or g.trifft("anstieg_gelb", anstieg)) else "gruen")
        return st, v, anstieg, s.index[-1]

    def sahm(self, d):
        dd, v = asof(self.R.sahm, d, VERZUG["sahm"])
        if dd is None:
            return None, np.nan, None
        return REGELN["sahm"].stufe(v), v, dd

    def erstantraege(self, d):
        g = REGELN["erstantraege"]
        s = self.R.claims[self.R.claims.index + pd.Timedelta(days=VERZUG["claims"]) <= d]
        if len(s) < 60:
            return None, np.nan, np.nan, np.nan, None
        v = s.iloc[-1]
        tief = s[s.index > s.index[-1] - pd.Timedelta(days=364)].min()
        ueber_tief = (v / tief - 1) * 100
        vj = s[s.index <= s.index[-1] - pd.Timedelta(days=364)]
        yoy = (v / vj.iloc[-1] - 1) * 100 if len(vj) else np.nan
        st = ("rot" if g.trifft("rot", ueber_tief)
              else "gelb" if (g.trifft("gelb", ueber_tief) or g.trifft("vorjahr_gelb", yoy)) else "gruen")
        return st, v, ueber_tief, yoy, s.index[-1]

    def nfci(self, d):
        g = REGELN["nfci"]
        s = self.R.nfci[self.R.nfci.index + pd.Timedelta(days=VERZUG["nfci"]) <= d]
        if len(s) < 15:
            return None, np.nan, np.nan, None
        v = s.iloc[-1]
        chg = v - s.iloc[-14]
        st = "rot" if g.trifft("rot", v) else "gelb" if (g.trifft("gelb", v) or g.trifft("anstieg_gelb", chg)) else "gruen"
        return st, v, chg, s.index[-1]

    def trend(self, d):
        s = self.R.spx_dist200[self.R.spx_dist200.index <= d - pd.Timedelta(days=VERZUG["daily"])]
        if len(s) == 0:
            return None, np.nan, None
        v = s.iloc[-1]
        return REGELN["trend"].stufe(v), v, s.index[-1]

    def cape(self, d):
        dd, v = asof(self.R.cape, d, VERZUG["cape"])
        _, r = asof(self.R.real10, d, VERZUG["daily"])
        ecy = 100 / v - r
        return REGELN["cape"].stufe(v), v, ecy, dd

    def buffett(self, d):
        dd, v = asof(self.R.buffett, d, VERZUG["buffett"])
        return REGELN["buffett"].stufe(v), v, dd

    def margin(self, d):
        dd, v = asof(self.R.margin_yoy, d, VERZUG["margin"])
        return REGELN["margin"].stufe(v), v, dd

    def ebp(self, d):
        dd, v = asof(self.R.ebp, d, VERZUG["ebp"])
        return REGELN["ebp"].stufe(v), v, dd

    def cli(self, d):
        g = REGELN["cli"]
        s = self.R.cli[self.R.cli.index + pd.Timedelta(days=VERZUG["cli"]) <= d]
        v, chg = s.iloc[-1], s.iloc[-1] - s.iloc[-4]
        unter = g.trifft("gelb", v)  # unter dem Trend (100)
        st = "rot" if (unter and chg < 0) else "gelb" if (unter or chg < 0) else "gruen"
        return st, v, chg, s.index[-1]

    def baugenehmigungen(self, d):
        dd, v = asof(self.R.permit_yoy, d, VERZUG["permit"])
        return REGELN["baugenehmigungen"].stufe(v), v, dd


# ---------- 3. Stimmung (Angst & Gier, 0-100) ----------
def _pct_rank(series, window=504, minp=250):
    return series.rolling(window, min_periods=minp).apply(lambda a: (a[:-1] < a[-1]).mean() * 100, raw=True)


def _stimmung(R: Reihen):
    """Komponenten (0-100), Rohwerte für die Anzeige und Index (Mittel bei mindestens 5 Komponenten)."""
    spx = R.spx
    idx = spx.index
    mom = (spx / spx.rolling(125).mean() - 1)
    vix_rel = (R.vix / R.vix.rolling(50).mean()).reindex(idx, method="ffill")
    kurve = (R.vix / R.vix3m).dropna().reindex(idx, method="ffill")
    junk = (R.hy - R.ig).reindex(idx, method="ffill")
    spx20 = spx.pct_change(20)
    bond20 = -8 * R.dgs10.reindex(idx, method="ffill").diff(20) / 100
    hafen = spx20 - bond20
    pc_d = R.pc10.reindex(idx, method="ffill") if len(R.pc10) else pd.Series(np.nan, index=idx)
    br_d = R.breite_13.reindex(idx, method="ffill") if len(R.breite_13) else pd.Series(np.nan, index=idx)
    aaii_score = (50 + (R.aaii_spread - AAII_MITTEL) * 50 / AAII_SPANNE).clip(0, 100)
    aaii_d = (aaii_score.reindex(idx, method="ffill", limit=10) if len(aaii_score)
              else pd.Series(np.nan, index=idx))

    komp = pd.DataFrame({
        "sent_momentum": _pct_rank(mom),
        "sent_vix": 100 - _pct_rank(vix_rel),
        "sent_kurve": 100 - _pct_rank(kurve),
        "sent_kredit": 100 - _pct_rank(junk),
        "sent_hafen": _pct_rank(hafen),
        "sent_putcall": 100 - _pct_rank(pc_d),
        "sent_breite": _pct_rank(br_d),
        "sent_aaii": aaii_d,
    })
    sent_index = komp.mean(axis=1)[komp.notna().sum(axis=1) >= SENT_MIN_KOMPONENTEN]
    roh = pd.DataFrame({"sent_momentum": mom * 100, "sent_vix": vix_rel, "sent_kurve": kurve, "sent_kredit": junk,
                        "sent_hafen": hafen * 100, "sent_putcall": pc_d, "sent_breite": br_d,
                        "sent_aaii": (R.aaii_spread.reindex(idx, method="ffill", limit=10) if len(R.aaii_spread)
                                      else pd.Series(np.nan, index=idx))})
    return komp, roh, sent_index


def _bewerten(st: Statusregeln, sent_index, d):
    """Status aller Ampel-Indikatoren, Säulen und Gesamtampel zum Datum d."""
    werte = {k: getattr(st, k)(d) for k in STABILITAET + UEBERHITZUNG}
    s_dates = sent_index[sent_index.index <= d - pd.Timedelta(days=VERZUG["daily"])]
    s_val = s_dates.iloc[-1]
    stab = saeule([werte[k][0] for k in STABILITAET])
    ueb = saeule([werte[k][0] for k in UEBERHITZUNG])
    ges = gesamt(stab[0], stab[1], ueb[0], s_val)
    return dict(werte, s=s_val, s_date=s_dates.index[-1], stab=stab, ueb=ueb, ges=ges)


# ---------- 4. Indikator-Zeilen ----------
def _zeile(g, wert, status, stand, zusatz, vergleich, vergleich_label=None):
    """Dashboard-Zeile; feste Texte und Schwellen kommen aus dem Register."""
    return dict(id=g.id, saeule=g.saeule, name=g.name, wert=wert, einheit=g.einheit, status=status, stand=stand,
                zusatz=zusatz, zusatz_label=g.zusatz_label, zusatz_einheit=g.zusatz_einheit, vergleich=vergleich,
                vergleich_label=vergleich_label if vergleich_label is not None else g.vergleich_label,
                schwelle_gelb=g.gelb, schwelle_rot=g.rot, richtung=g.richtung, regel=g.regel, bilanz=g.bilanz,
                vorlauf=g.vorlauf, frequenz=g.frequenz, quelle=g.quelle)


def _indikatoren(R: Reihen, st: Statusregeln, B: dict, komp, roh, stichtag) -> list[dict]:
    f, r2 = _f, _r2
    G = REGELN
    ind = []
    z = B["zinskurve"]
    ind.append(_zeile(G["zinskurve"], r2(z[1]), z[0], f(z[3]), r2(z[2] * 100), r2(R.t10y2y.iloc[-1])))
    h = B["hy_spread"]
    ind.append(_zeile(G["hy_spread"], r2(h[1]), h[0], f(h[3]), r2(h[2]), None))
    sa = B["sahm"]
    ind.append(_zeile(G["sahm"], r2(sa[1]), sa[0], f(sa[2]),
                      r2(R.sahm.iloc[-1] - R.sahm.iloc[-4]) if len(R.sahm) > 4 else None, None))
    c = B["erstantraege"]
    ind.append(_zeile(G["erstantraege"], r2(c[1] / 1000), c[0], f(c[4]), r2(c[2]), r2(c[3])))
    n = B["nfci"]
    ind.append(_zeile(G["nfci"], r2(n[1]), n[0], f(n[3]), r2(n[2]), None))
    t = B["trend"]
    ind.append(_zeile(G["trend"], r2(t[1]), t[0], f(t[2]), r2(R.spx.iloc[-1]), r2(R.spx_sma200.iloc[-1])))
    ca = B["cape"]
    ind.append(_zeile(G["cape"], r2(ca[1]), ca[0], f(ca[3]), r2(ca[2]), r2((R.cape < ca[1]).mean() * 100)))
    b = B["buffett"]
    ind.append(_zeile(G["buffett"], r2(b[1]), b[0], f(b[2]), r2((R.buffett < b[1]).mean() * 100), None))
    m = B["margin"]
    ind.append(_zeile(G["margin"], r2(m[1]), m[0], f(m[2]), r2(R.margin.iloc[-1] / 1000), None))

    # ergänzend beobachtet (nicht in der Ampel)
    e = st.ebp(stichtag)
    ind.append(_zeile(G["ebp"], r2(e[1]), e[0], f(e[2]),
                      r2(R.ebp_prob.loc[e[2]]) if e[2] in R.ebp_prob.index else None, None))
    cl = st.cli(stichtag)
    ind.append(_zeile(G["cli"], r2(cl[1]), cl[0], f(cl[3]), r2(cl[2]), None))
    pe = st.baugenehmigungen(stichtag)
    ind.append(_zeile(G["baugenehmigungen"], r2(pe[1]), pe[0], f(pe[2]),
                      r2(R.permit.loc[pe[2]]) if pe[2] in R.permit.index else None, None))
    assert [r["id"] for r in ind] == STABILITAET + UEBERHITZUNG + ERGAENZEND

    for sid, g in STIMMUNG.items():
        s_ok = komp[sid].dropna()
        if len(s_ok) == 0:
            continue
        kd = s_ok.index[-1]
        v = s_ok.iloc[-1]
        ind.append(_zeile(g, r2(v), sent_status(v), f(kd), r2(roh[sid].loc[kd]), None, vergleich_label=sent_label(v)))
    return ind


# ---------- 5. Korrekturrisiko: historische Häufigkeit je Anzahl roter Stressindikatoren ----------
def _auc(p_, y_):
    p_, y_ = np.asarray(p_), np.asarray(y_)
    pos, neg = p_[y_ == 1], p_[y_ == 0]
    if not len(pos) or not len(neg):
        return np.nan
    rk = pd.Series(np.concatenate([pos, neg])).rank().values
    return (rk[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def _korrekturrisiko(R: Reihen, B: dict, HEUTE):
    """Validiert im Walk-forward-Test ab 1985; ein Regressionsmodell mit stetigen Indikatoren schlug den
    Durchschnitt nicht. Die Stressflags sind Monatsnäherungen der Ampelregeln (siehe REGELN[..].monat)."""
    f, r2, S, G = _f, _r2, R.S, REGELN
    MSm = lambda s_: s_.resample("MS").mean().dropna()
    MSl = lambda s_: s_.resample("MS").last().dropna()
    spx_m = S["multpl:sp500"]
    spx_m = spx_m[spx_m.index.day == 1].sort_index().dropna()
    gs10_m, tb3_m = MSm(S["fred:GS10"]), MSm(S["fred:TB3MS"])
    baa_m, baa10_m = MSl(S["fred:BAA"]), MSl(S["fred:BAA10Y"])
    curve_m = MSm(R.t10y3m).combine_first((gs10_m - tb3_m).dropna())
    credit_m = (baa_m - gs10_m).dropna().combine_first(baa10_m); credit_m.update(baa10_m)
    claims_up_m = MSl((R.claims / R.claims.rolling(52).min() - 1) * 100)
    rmon = pd.date_range(RISIKO_START, spx_m.index[-1], freq="MS")
    flags = pd.DataFrame({
        "zinskurve": G["zinskurve"].trifft_monat("rot", curve_m.reindex(rmon)),
        "kredit": G["hy_spread"].trifft_monat("anstieg_rot", (credit_m - credit_m.rolling(6).min()).reindex(rmon)),
        "sahm": G["sahm"].trifft_monat("rot", R.sahm.shift(1).reindex(rmon)),
        "erstantraege": G["erstantraege"].trifft_monat("rot", claims_up_m.reindex(rmon)),
        "nfci": G["nfci"].trifft_monat("rot", MSl(R.nfci).reindex(rmon)),
        # direkt: unter 97 % der 10-Monats-Linie (Operator wie die Tagesregel „trend“: <)
        "trend": (spx_m < spx_m.rolling(10).mean() * G["trend"].monat["faktor"]).reindex(rmon),
    }).fillna(False)
    zst = flags.sum(axis=1).clip(upper=RISIKO_MAX_ZUSTAND).astype(int)
    fmin = pd.concat([spx_m.shift(-k) for k in range(1, 13)], axis=1).min(axis=1)
    ddm = (fmin / spx_m - 1) * 100
    bekannt = spx_m.shift(-12).notna()
    Y = {g_: (ddm <= -g_).astype(float).where(bekannt).reindex(rmon) for g_ in RISIKO_SCHWELLEN}

    def p_zustand(z_, y_, bis):
        yk = y_.loc[:bis].dropna()
        zk = zst.loc[yk.index]
        gleich = yk[zk == z_]
        return ((gleich.sum() + RISIKO_GLAETTUNG * yk.mean()) / (len(gleich) + RISIKO_GLAETTUNG), yk.mean(),
                len(gleich))

    wf = []
    for t_ in rmon[rmon >= pd.Timestamp(RISIKO_TEST_AB)]:
        zeile = dict(datum=f(t_), zustand=int(zst[t_]))
        for g_ in RISIKO_SCHWELLEN:
            p_, b_, _ = p_zustand(zst[t_], Y[g_], t_ - pd.DateOffset(months=12))
            zeile[f"p{g_}"] = r2(p_ * 100); zeile[f"basis{g_}"] = r2(b_ * 100)
            zeile[f"eintritt{g_}"] = None if pd.isna(Y[g_][t_]) else int(Y[g_][t_])
        wf.append(zeile)
    wfd = pd.DataFrame(wf)
    guete = {}
    for g_ in RISIKO_SCHWELLEN:
        d_ = wfd.dropna(subset=[f"eintritt{g_}"])
        y_, p_, b_ = d_[f"eintritt{g_}"].astype(float), d_[f"p{g_}"] / 100, d_[f"basis{g_}"] / 100
        guete[g_] = dict(auc=r2(_auc(p_, y_)), bss=r2((1 - ((p_ - y_) ** 2).mean() / ((b_ - y_) ** 2).mean()) * 100),
                         n=len(d_))

    MAXZ = RISIKO_MAX_ZUSTAND
    z_jetzt = min(MAXZ, int(B["stab"][1]))
    letzt = Y[RISIKO_SCHWELLEN[0]].dropna().index[-1]
    risiko = []
    for g_ in RISIKO_SCHWELLEN:
        p_, b_, n_ = p_zustand(z_jetzt, Y[g_], letzt)
        risiko.append(dict(id=f"p{g_}", name=f"Rückgang ≥ {g_} % binnen 12 Monaten", wert=r2(p_ * 100), basis=r2(b_ * 100),
                           zustand=z_jetzt, zustand_text=f"{z_jetzt}{'+' if z_jetzt == MAXZ else ''} von 6 Stressindikatoren rot",
                           n_zustand=n_, auc=guete[g_]["auc"], bss=guete[g_]["bss"], n_test=guete[g_]["n"], stand=f(HEUTE),
                           ab=RISIKO_START[:4]))
    for z_ in range(MAXZ + 1):
        zeile = dict(id=f"z{z_}", name=f"{z_}{'+' if z_ == MAXZ else ''} rot", aktuell=z_ == z_jetzt)
        for g_ in RISIKO_SCHWELLEN:
            p_, _, n_ = p_zustand(z_, Y[g_], letzt)
            zeile[f"p{g_}"] = r2(p_ * 100); zeile["n"] = n_
            d_ = wfd[(wfd.zustand == z_)].dropna(subset=[f"eintritt{g_}"])
            zeile[f"oos_prognose{g_}"] = r2(d_[f"p{g_}"].mean()) if len(d_) else None
            zeile[f"oos_eintritt{g_}"] = r2(d_[f"eintritt{g_}"].mean() * 100) if len(d_) else None
        risiko.append(zeile)
    bf_ = R.buffett.copy(); bf_.index = bf_.index + pd.DateOffset(months=5)
    ueb_hist = (G["cape"].trifft("rot", R.cape.reindex(rmon, method="ffill"))
                | G["buffett"].trifft("rot", bf_.resample("MS").ffill().reindex(rmon)))
    yk = Y[RISIKO_SCHWELLEN[0]].dropna()
    m0 = (zst.loc[yk.index] == 0)
    u0 = ueb_hist.loc[yk.index]
    risiko.append(dict(id="bewertung_hinweis", name="Ohne Stresssignal: überhitzt vs. nicht überhitzt",
                       p_ueb=r2(yk[m0 & u0].mean() * 100), n_ueb=int((m0 & u0).sum()),
                       p_nicht=r2(yk[m0 & ~u0].mean() * 100), n_nicht=int((m0 & ~u0).sum())))
    return risiko, wf, guete


# ---------- 6. Ampel, Verläufe, Zusammenfassung ----------
LABEL = {"gruen": "Stabil", "gelb": "Erhöhte Wachsamkeit", "rot": "Hohe Korrekturgefahr"}
SLABEL = {"gruen": "Unauffällig", "gelb": "Warnsignale", "rot": "Alarm"}
AMP = {"gruen": "Grün", "gelb": "Gelb", "rot": "Rot"}
P_UEB = {"gruen": "Bewertung unauffällig", "gelb": "Bewertung erhöht",
         "rot": "Bewertung und Spekulation auf Extremniveau"}
P_STAB = {"gruen": "keine Stresssignale in Konjunktur, Kredit- und Finanzmarkt",
          "gelb": "erste Stresssignale in Konjunktur oder Kreditmarkt",
          "rot": "deutliche Stresssignale in Konjunktur oder Kreditmarkt"}
BEGRUENDUNG = {
    "rot": "Stress im Finanzsystem oder in der Konjunktur trifft auf hohe Bewertung bzw. Euphorie – die Kombination, die historisch Korrekturen vorausging.",
    "gelb": "Einzelne Warnsignale: entweder erste Stresszeichen, sehr hohe Bewertung oder extreme Stimmung. Bewertung allein sagt wenig über den Zeitpunkt.",
    "gruen": "Konjunktur, Kredit- und Finanzmarkt zeigen keinen Stress, Bewertung und Stimmung sind nicht extrem.",
}


def _satz_saeule(name, st, r, g, n):
    if st == "gruen":
        return f"{name}: keine Warnsignale auffällig ({g} von {n} gelb)." if g else f"{name}: alle {n} Indikatoren unauffällig."
    return f"{name}: {r} von {n} Indikatoren rot, {g} gelb."


def _ampel(B: dict, n_komp: int, risiko: list, HEUTE) -> list[dict]:
    f, r2 = _f, _r2
    stab, ueb, sv, ges = B["stab"], B["ueb"], B["s"], B["ges"]
    konj = "aber" if (ueb[0] == "rot") != (stab[0] == "rot") and "gruen" in (ueb[0], stab[0]) else "und"
    fazit = (f"{P_UEB[ueb[0]]}, {konj} {P_STAB[stab[0]]}. Stimmung: {sent_label(sv)} ({round(sv)} von 100). "
             f"Risiko eines Rückgangs um 10 % oder mehr binnen 12 Monaten: {round(risiko[0]['wert'])} % (Durchschnitt {round(risiko[0]['basis'])} %).")
    ampel = [
        dict(id="gesamt", name="Gesamtlage", status=ges, label=LABEL[ges], score=None, rot=None, gelb=None, anzahl=None,
             text=BEGRUENDUNG[ges], fazit=fazit, stand=f(HEUTE)),
        dict(id="stabilitaet", name="Stabilität", status=stab[0], label=SLABEL[stab[0]], score=None, rot=stab[1], gelb=stab[2], anzahl=stab[3],
             text=_satz_saeule("Konjunktur & Finanzstress", stab[0], stab[1], stab[2], stab[3]), stand=f(HEUTE)),
        dict(id="ueberhitzung", name="Überhitzung", status=ueb[0], label=SLABEL[ueb[0]], score=None, rot=ueb[1], gelb=ueb[2], anzahl=ueb[3],
             text=_satz_saeule("Bewertung & Spekulation", ueb[0], ueb[1], ueb[2], ueb[3]), stand=f(HEUTE)),
        dict(id="sentiment", name="Stimmung", status=sent_status(sv), label=sent_label(sv), score=r2(sv), rot=None, gelb=None, anzahl=n_komp,
             text=f"Angst-und-Gier-Index {round(sv)} von 100 aus {n_komp} Marktsignalen: {sent_label(sv)}.", stand=f(B['s_date'])),
    ]
    for r in ampel:
        r["ampel"] = AMP[r["status"]]
        r.setdefault("fazit", None)
    return ampel


MONATLICH = {"sahm", "cape", "buffett", "margin", "ebp", "cli", "baugenehmigungen"}


def _verlaeufe(R: Reihen, komp, sent_index) -> list[dict]:
    """Wöchentlich ab 2000, davor monatlich; Monatsreihen vollständig."""
    GRENZE = pd.Timestamp("2000-01-01")
    reihen = {
        "zinskurve": R.t10y3m, "hy_spread": R.hy, "sahm": R.sahm, "erstantraege": R.claims / 1000, "nfci": R.nfci,
        "trend": R.spx_dist200, "cape": R.cape, "buffett": R.buffett, "margin": R.margin_yoy,
        "ebp": R.ebp, "cli": R.cli, "baugenehmigungen": R.permit_yoy,
        "sp500": R.spx, "sp500_sma200": R.spx_sma200.dropna(), "sentiment_index": sent_index,
        **{k: komp[k] for k in komp.columns},
    }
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
            verlauf.append(dict(id=k, datum=_f(d), wert=_r2(v)))
    return verlauf


def _ampel_verlauf(bewerten, HEUTE) -> list[dict]:
    zeilen = []
    for d in pd.date_range("2017-01-06", HEUTE, freq="W-FRI"):
        try:
            bb = bewerten(d + TAG)
        except (IndexError, KeyError):
            continue
        zeilen.append(dict(datum=_f(d), gesamt=bb["ges"], stabilitaet=bb["stab"][0], ueberhitzung=bb["ueb"][0],
                           sentiment=sent_status(bb["s"]), sentiment_index=_r2(bb["s"]),
                           rot_stab=bb["stab"][1], gelb_stab=bb["stab"][2], n_stab=bb["stab"][3]))
    return zeilen


def zeitpunktgenau(S: dict[str, pd.Series], heute, nur_veroeffentlicht: bool = False) -> dict[str, pd.Series]:
    """Entfernt Beobachtungen nach dem Stichtag. Mit `nur_veroeffentlicht` zusätzlich alle, die am Stichtag
    laut Veröffentlichungsverzug (regeln.REIHE_VERZUG) noch nicht bekannt waren – dieselbe Grenze, die die
    Statusregeln anwenden (Beobachtung + Verzug <= Stichtag + 1 Tag)."""
    HEUTE = pd.Timestamp(heute)
    bekannt = HEUTE + TAG
    out = {}
    for k, v in S.items():
        if isinstance(v.index, pd.DatetimeIndex) and len(v):
            v = v[v.index <= HEUTE]
            if nur_veroeffentlicht:
                v = v[v.index + pd.Timedelta(days=verzug_tage(k)) <= bekannt]
        out[k] = v
    return out


def berechne(S: dict[str, pd.Series], heute=None, nur_veroeffentlicht: bool = False) -> dict:
    """Berechnet alle Dashboard-Zeilen zum Stichtag `heute` (Standard: heutiges Datum).

    Point-in-time: Beobachtungen nach dem Stichtag werden vorher entfernt. Für einen vergangenen Stichtag
    (`nur_veroeffentlicht=True`, so ruft `lauf.berechnen` mit `--stichtag` auf) zusätzlich alle, die damals laut
    Veröffentlichungsverzug noch nicht bekannt waren. Der Tageslauf rechnet mit allem, was in der Datenbank
    steht: Dort liegt nur, was schon veröffentlicht ist.
    Grenzen: Der Verzug ist je Reihe geschätzt; Datenrevisionen bleiben unberücksichtigt (gerechnet wird mit dem
    heute gespeicherten Wert, siehe beobachtung_revision), auch bei Monatswerten, die während des Monats
    fortgeschrieben werden (z. B. multpl)."""
    HEUTE = pd.Timestamp(heute) if heute is not None else pd.Timestamp(dt.date.today())
    S = zeitpunktgenau(S, HEUTE, nur_veroeffentlicht)
    R = Reihen(S)
    st = Statusregeln(R)
    komp, roh, sent_index = _stimmung(R)
    bewerten = lambda d: _bewerten(st, sent_index, d)

    stichtag = HEUTE + TAG
    B = bewerten(stichtag)
    ind = _indikatoren(R, st, B, komp, roh, stichtag)
    for r in ind:
        r["ampel"] = AMP[r["status"]] if r["status"] else "–"
    risiko, risiko_verlauf, guete = _korrekturrisiko(R, B, HEUTE)
    n_komp = int(komp.iloc[-30:].notna().any().sum())
    ampel = _ampel(B, n_komp, risiko, HEUTE)
    verlauf = _verlaeufe(R, komp, sent_index)
    ampel_verlauf = _ampel_verlauf(bewerten, HEUTE)

    f = _f
    zusammenfassung = {"stand": f(HEUTE), "gesamt": B["ges"], "stab": list(B["stab"]), "ueb": list(B["ueb"]),
                       "sentiment": _r2(B["s"]), "komponenten": n_komp,
                       "risiko": {r["id"]: r["wert"] for r in risiko[:2]},
                       "guete": {str(k): v for k, v in guete.items()},
                       "zeilen": {"indikatoren": len(ind), "verlauf": len(verlauf), "ampel_verlauf": len(ampel_verlauf),
                                  "risiko_verlauf": len(risiko_verlauf)},
                       "letzte": {"putcall": f(R.putcall.index[-1]) if len(R.putcall) else None,
                                  "aaii": f(R.aaii_spread.index[-1]) if len(R.aaii_spread) else None,
                                  "breite": f(R.breite_rel.index[-1]) if len(R.breite_rel) else None}}
    return dict(stichtag=f(HEUTE), ampel=ampel, indikatoren=ind, verlauf=verlauf, ampel_verlauf=ampel_verlauf,
                risiko=risiko, risiko_verlauf=risiko_verlauf, zusammenfassung=zusammenfassung)
