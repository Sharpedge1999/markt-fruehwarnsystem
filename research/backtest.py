#!/usr/bin/env python3
"""Backtest der Frühwarnindikatoren gegen S&P-500-Einbrüche und US-Rezessionen (Monatsbasis).
Aufruf: DATABASE_URL=... python3 research/backtest.py research/ergebnisse   -> bewertung_backtest.json
Put-Call-Historie und Marktbreite (RSP/SPY) kommen aus der Datenbank; alle übrigen Reihen lädt das Skript selbst.
"""
import io, json, sys, time, subprocess
import numpy as np, pandas as pd

OUT = sys.argv[1] if len(sys.argv) > 1 else "."


def get(url, tries=4):
    for i in range(tries):
        p = subprocess.run(["curl", "-sS", "--http1.1", "-m", "60", "-w", "\n%{http_code}", url], capture_output=True)
        body, _, code = p.stdout.rpartition(b"\n")
        if p.returncode == 0 and code == b"200" and body:
            return body
        time.sleep(3 * (i + 1))
    raise RuntimeError(url)


def fred(sid):
    df = pd.read_csv(io.BytesIO(get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}")))
    df.columns = ["d", "v"]; df["d"] = pd.to_datetime(df["d"]); df["v"] = pd.to_numeric(df["v"], errors="coerce")
    time.sleep(1.2)
    return df.dropna().set_index("d")["v"]


def me(s, how="last"):
    """Auf Monatsanfang-Index (Monat t = Stand am Monatsende t)."""
    r = s.resample("MS")
    return (r.last() if how == "last" else r.mean()).dropna()


# ---------- S&P 500 monatlich (multpl, Monatsdurchschnitte seit 1871) ----------
t = pd.read_html(io.StringIO(get("https://www.multpl.com/s-p-500-historical-prices/table/by-month").decode()))[0]
t.columns = ["d", "v"]; t["d"] = pd.to_datetime(t["d"], format="%b %d, %Y")
t["v"] = pd.to_numeric(t["v"].astype(str).str.replace(",", ""), errors="coerce")
spx = t[t["d"].dt.day == 1].set_index("d")["v"].sort_index().dropna()

fwd_min = pd.concat([spx.shift(-k) for k in range(1, 13)], axis=1).min(axis=1)
dd12 = (fwd_min / spx - 1) * 100            # max. Rückgang in den nächsten 12 Monaten
ret12 = (spx.shift(-12) / spx - 1) * 100
valid_fwd = spx.shift(-12).notna()

usrec = me(fred("USREC"))
rec_starts = list(usrec.index[(usrec == 1) & (usrec.shift(1) == 0)])

# Bekannte Gipfel vor Rückgängen von rund 20 % und mehr (Schlusskurse), inkl. Beinahe-Bärenmärkte >= 19 %
BAER = ["1946-05", "1956-08", "1961-12", "1966-02", "1968-11", "1973-01", "1980-11", "1987-08", "1990-07",
        "1998-07", "2000-03", "2007-10", "2011-04", "2018-09", "2020-02", "2022-01", "2025-02"]
BAER = [pd.Timestamp(b + "-01") for b in BAER]

# ---------- Indikatoren ----------
gs10, tb3 = me(fred("GS10")), me(fred("TB3MS"))
t10y3m_d = fred("T10Y3M")
curve = (gs10 - tb3).dropna()
curve.update(me(t10y3m_d, "mean"))
curve = curve.combine_first(me(t10y3m_d, "mean"))
t10y2y = me(fred("T10Y2Y"), "mean")
baa10y = me(fred("BAA10Y"))
baa_m = me(fred("BAA"))
credit = (baa_m - gs10).dropna()
credit = credit.combine_first(baa10y); credit.update(baa10y)
ebp_raw = pd.read_csv(io.BytesIO(get("https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv")))
ebp_raw["date"] = pd.to_datetime(ebp_raw["date"])
ebp = ebp_raw.set_index("date")["ebp"].shift(1)  # ~1 Monat Verzug
sahm = fred("SAHMREALTIME").shift(1)
claims = fred("ICSA")
c4 = claims.rolling(4).mean()
claims_up = me((c4 / c4.rolling(52).min() - 1) * 100)
nfci = me(fred("NFCI"))
vix = me(fred("VIXCLS"))
vix3m = me(fred("VXVCLS"))
umich = fred("UMCSENT").shift(1)
permit = fred("PERMIT").shift(1)
eq, gdp = fred("NCBEILQ027S"), fred("GDP")
buff = (eq / 1000 / gdp * 100).dropna()
buff.index = buff.index + pd.DateOffset(months=5)     # ~5 Monate Veröffentlichungsverzug
buff = buff.resample("MS").ffill()

ct = pd.read_html(io.StringIO(get("https://www.multpl.com/shiller-pe/table/by-month").decode()))[0]
ct.columns = ["d", "v"]; ct["d"] = pd.to_datetime(ct["d"], format="%b %d, %Y")
ct["v"] = pd.to_numeric(ct["v"].astype(str).str.extract(r"([\d.]+)")[0], errors="coerce")
cape = ct[ct["d"].dt.day == 1].set_index("d")["v"].sort_index().dropna()

fx = pd.read_excel(io.BytesIO(get("https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx")))
mcol = [c for c in fx.columns if str(c).lower().startswith("debit")][0]
fx["d"] = pd.to_datetime(fx["Year-Month"].astype(str) + "-01")
margin = fx.set_index("d")[mcol].astype(float).sort_index()
margin_yoy = ((margin / margin.shift(12) - 1) * 100).shift(1)

cli_raw = pd.read_csv(io.BytesIO(get("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,/USA.M.LI...AA...H?startPeriod=1950-01&format=csvfilewithlabels")))
cli = cli_raw.assign(d=pd.to_datetime(cli_raw["TIME_PERIOD"])).set_index("d")["OBS_VALUE"].sort_index().shift(2)

pc = pd.read_csv(io.BytesIO(get("https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/totalpc.csv")), skiprows=2)
pc.columns = [c.strip() for c in pc.columns]
pc["d"] = pd.to_datetime(pc["DATE"].astype(str).str.strip(), errors="coerce")
pcr = pd.to_numeric(pc["P/C Ratio"], errors="coerce")
pcr = pd.Series(pcr.values, index=pc["d"]).dropna().sort_index()
pc_m = me(pcr.rolling(10).mean())

# Selbst gesammelte Reihen (Put-Call ab 2006, RSP/SPY) aus der Datenbank, falls DATABASE_URL gesetzt ist
import os
GES = {}
if os.environ.get("DATABASE_URL"):
    from fruehwarn import db as _db
    with _db.verbinden() as _c:
        GES = _db.reihen_laden(_c, ["cboe:putcall_total", "alphavantage:RSP", "alphavantage:SPY"])
if "cboe:putcall_total" in GES:
    pcr = GES["cboe:putcall_total"]
    pc_m = me(pcr.rolling(10).mean())

if "alphavantage:RSP" in GES and "alphavantage:SPY" in GES:
    rel = (GES["alphavantage:RSP"] / GES["alphavantage:SPY"]).dropna()
    breite = me((rel / rel.shift(26) - 1) * 100)
else:
    breite = pd.Series(dtype=float)

sma10 = spx.rolling(10).mean()

# ---------- Signale (Monatsende, True = Warnung) ----------
r63 = curve.rolling(3).mean()
inv_end = None
resteep = pd.Series(False, index=curve.index)
last_inv = None
for d in curve.index:
    if r63.get(d, np.nan) < 0:
        last_inv = d
    resteep[d] = last_inv is not None and curve[d] > 0 and (d - last_inv).days <= 365

cred_rise = credit - credit.rolling(6).min()

def nn(cond, *refs):
    """Bedingung nur dort werten, wo alle Eingangsreihen Daten haben (sonst NaN statt False)."""
    mask = refs[0].notna()
    for r in refs[1:]:
        mask = mask & r.reindex(mask.index).notna()
    return cond.reindex(mask.index).where(mask)


SIG = {
    "zinskurve": ("Zinskurve 10J–3M invertiert", nn(curve < 0, curve)),
    "zinskurve_plus": ("Zinskurve: invertiert oder Wiederanstieg ≤ 12 Mon.", nn((curve < 0) | resteep, curve)),
    "zinskurve_2j": ("Zinskurve 10J–2J invertiert", nn(t10y2y < 0, t10y2y)),
    "kredit": ("Kreditaufschlag (Baa) steigt ≥ 0,5 Pp. ggü. 6-Monats-Tief", nn(cred_rise >= 0.5, cred_rise)),
    "ebp": ("Excess Bond Premium > 0,5 (Fed)", nn(ebp > 0.5, ebp)),
    "sahm": ("Sahm-Regel ≥ 0,5", nn(sahm >= 0.5, sahm)),
    "erstantraege": ("Erstanträge ≥ 15 % über 52-Wochen-Tief", nn(claims_up >= 15, claims_up)),
    "nfci": ("NFCI > 0 (straffer als Durchschnitt)", nn(nfci > 0, nfci)),
    "trend": ("S&P 500 > 3 % unter 10-Monats-Linie", nn(spx < sma10 * 0.97, sma10)),
    "cli": ("OECD-Frühindikator < 100 und fallend", nn((cli < 100) & (cli.diff(3) < 0), cli.diff(3))),
    "cape": ("Shiller-KGV ≥ 30", nn(cape >= 30, cape)),
    "buffett": ("Buffett-Indikator ≥ 150 %", nn(buff >= 150, buff)),
    "margin": ("Margin Debt ≥ 40 % ggü. Vorjahr", nn(margin_yoy >= 40, margin_yoy)),
    "vix_hoch": ("VIX > 30 (Panik)", nn(vix > 30, vix)),
    "vix_tief": ("VIX < 13 (Sorglosigkeit)", nn(vix < 13, vix)),
    "vix_kurve": ("VIX über VIX3M (Backwardation)", nn((vix / vix3m) > 1, vix3m)),
    "putcall_tief": ("Put-Call-Ratio (10 T.) < 0,85 (Sorglosigkeit)", nn(pc_m < 0.85, pc_m)),
    "putcall_hoch": ("Put-Call-Ratio (10 T.) > 1,05 (Angst)", nn(pc_m > 1.05, pc_m)),
    "marktbreite": ("Gleichgewichteter S&P 500 liegt 26 Wochen ≥ 5 % hinter dem marktgewichteten", nn(breite <= -5, breite)),
    "konsumklima": ("Konsumklima Uni Michigan −15 % ggü. Vorjahr", nn((umich / umich.shift(12) - 1) * 100 <= -15, umich.shift(12))),
    "baugenehmigungen": ("Baugenehmigungen −20 % ggü. Vorjahr", nn((permit / permit.shift(12) - 1) * 100 <= -20, permit.shift(12))),
}


def runs(sig):
    """Startmonate von Warnphasen (Lücken < 6 Monate verbunden)."""
    on = sig[sig].index
    starts, prev = [], None
    for d in on:
        if prev is None or (d.year - prev.year) * 12 + d.month - prev.month > 6:
            starts.append(d)
        prev = d
    return starts


def mdiff(a, b):
    return (a.year - b.year) * 12 + a.month - b.month


def evaluate(key, label, sig):
    sig = sig.dropna().astype(bool)
    sig = sig[sig.index >= spx.index[0]]
    start, end = sig.index[0], sig.index[-1]
    s = sig.reindex(spx.index).loc[start:end]
    s = s.ffill(limit=2).dropna().astype(bool)
    m = valid_fwd.reindex(s.index).fillna(False)
    on, off = s & m, (~s) & m
    n_on, n_off = int(on.sum()), int(off.sum())
    res = dict(id=key, regel=label, ab=start.strftime("%Y-%m"), monate=int(len(s)), anteil_warnung=round(100 * s.mean(), 1))
    if n_on >= 6 and n_off >= 6:
        i_on, i_off = on[on].index, off[off].index
        p10_on, p10_off = (dd12.loc[i_on] <= -10).mean() * 100, (dd12.loc[i_off] <= -10).mean() * 100
        p20_on, p20_off = (dd12.loc[i_on] <= -20).mean() * 100, (dd12.loc[i_off] <= -20).mean() * 100
        res.update(p10_warn=round(p10_on, 1), p10_sonst=round(p10_off, 1), lift10=round(p10_on / p10_off, 2) if p10_off else None,
                   p20_warn=round(p20_on, 1), p20_sonst=round(p20_off, 1),
                   rendite_warn=round(ret12.loc[i_on].mean(), 1), rendite_sonst=round(ret12.loc[i_off].mean(), 1), n_warn=n_on)
    # Bärenmärkte im Zeitraum
    ev = [b for b in BAER if start <= b - pd.DateOffset(months=12) and b <= end]
    hits, leads, spaet = 0, [], 0
    starts_all = runs(s)
    for b in ev:
        win = s.loc[b - pd.DateOffset(months=12): b]
        if win.any():
            first = win[win].index[0]
            ep = max([x for x in starts_all if x <= first], default=first)
            hits += 1; leads.append(mdiff(b, ep))
        elif s.loc[b: b + pd.DateOffset(months=6)].any():
            spaet += 1
    res.update(baer_n=len(ev), baer_vorher=hits, baer_spaet=spaet, vorlauf_median=float(np.median(leads)) if leads else None)
    # Rezessionen
    rv = [r for r in rec_starts if start <= r - pd.DateOffset(months=12) and r <= end]
    rh, rl = 0, []
    for r in rv:
        win = s.loc[r - pd.DateOffset(months=12): r]
        if win.any():
            first = win[win].index[0]
            ep = max([x for x in starts_all if x <= first], default=first)
            rh += 1; rl.append(mdiff(r, ep))
    res.update(rez_n=len(rv), rez_vorher=rh, rez_vorlauf_median=float(np.median(rl)) if rl else None)
    # Fehlalarme: Warnphasen ohne Bärenmarkt-Gipfel und ohne Rezessionsbeginn binnen 18 Monaten (oder 6 Monate davor)
    st = [x for x in runs(s) if x <= end - pd.DateOffset(months=18)]
    fa = [x for x in st if not any(-6 <= mdiff(b, x) <= 18 for b in BAER + rec_starts)]
    res.update(phasen=len(st), fehlalarme=len(fa), fehlalarm_jahre=", ".join(sorted({str(x.year) for x in fa})))
    return res


rows = [evaluate(k, lab, sig) for k, (lab, sig) in SIG.items()]

# ---------- Säule Stabilität als Ganzes (Proxy seit 1973, Regel: >= 2 rote Indikatoren) ----------
idx = pd.date_range("1973-01-01", spx.index[-1], freq="MS")
comp = pd.DataFrame({
    "curve": (curve < 0).reindex(idx), "credit": (cred_rise >= 0.5).reindex(idx), "sahm": (sahm >= 0.5).reindex(idx),
    "claims": (claims_up >= 15).reindex(idx), "nfci": (nfci > 0).reindex(idx), "trend": (spx < sma10 * 0.97).reindex(idx),
}).astype(float)
stab = comp.sum(axis=1) >= 2
rows.append(evaluate("saeule_stabilitaet", "Säule Stabilität: ≥ 2 von 6 Indikatoren rot (Proxy)", stab))
comp_b = pd.DataFrame({
    "curve": (curve < 0).reindex(idx), "claims": (claims_up >= 15).reindex(idx), "nfci": (nfci > 0).reindex(idx),
    "trend": (spx < sma10 * 0.97).reindex(idx), "ebp": (ebp > 0.5).reindex(idx),
    "permit": ((permit / permit.shift(12) - 1) * 100 <= -20).reindex(idx),
}).astype(float)
rows.append(evaluate("saeule_bewaehrt", "Variante: ≥ 2 von 6 bewährteren Indikatoren rot (Zinskurve, Erstanträge, NFCI, Trend, EBP, Baugenehmigungen)",
                     comp_b.sum(axis=1) >= 2))
ueb = ((cape >= 30).reindex(idx).fillna(False).astype(int) + (buff >= 150).reindex(idx).fillna(False).astype(int)) >= 1
gesamt_rot = stab | ((comp.sum(axis=1) >= 1) & ueb)
rows.append(evaluate("gesamt_rot", "Gesamtampel rot (Proxy ohne Stimmung)", gesamt_rot))

base = dict(p10=round((dd12[valid_fwd] <= -10).mean() * 100, 1), p20=round((dd12[valid_fwd] <= -20).mean() * 100, 1))
json.dump(dict(stand=pd.Timestamp.today().strftime("%Y-%m-%d"), basis=base, zeilen=rows),
          open(f"{OUT}/bewertung_backtest.json", "w"), ensure_ascii=False, indent=1, default=str)
print("Basis seit 1871:", base)
for r in rows:
    print(f"{r['id']:<20} ab {r['ab']} warn {r['anteil_warnung']:>5}% | P10 {r.get('p10_warn')}/{r.get('p10_sonst')} lift {r.get('lift10')} | "
          f"R12 {r.get('rendite_warn')}/{r.get('rendite_sonst')} | Bär {r['baer_vorher']}/{r['baer_n']} (spät {r['baer_spaet']}, Vorlauf {r['vorlauf_median']}) | "
          f"Rez {r['rez_vorher']}/{r['rez_n']} | Fehlalarm {r['fehlalarme']}/{r['phasen']} {r['fehlalarm_jahre']}")
