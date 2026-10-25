#!/usr/bin/env python3
"""Prototyp: Wahrscheinlichkeitsmodell für S&P-500-Rückgänge (Monatsbasis, logistische Regression mit L2).
Walk-forward: Für Monat t wird nur mit Beobachtungen trainiert, deren 12-Monats-Ergebnis vor t feststand (s <= t-12).
Aufruf: python3 modell.py <ausgabe-ordner>"""
import io, json, sys, time, subprocess, math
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


def multpl(path):
    t = pd.read_html(io.StringIO(get(f"https://www.multpl.com/{path}/table/by-month").decode()))[0]
    t.columns = ["d", "v"]; t["d"] = pd.to_datetime(t["d"], format="%b %d, %Y")
    t["v"] = pd.to_numeric(t["v"].astype(str).str.replace(",", "").str.extract(r"([\d.]+)")[0], errors="coerce")
    return t[t["d"].dt.day == 1].set_index("d")["v"].sort_index().dropna()


MS = lambda s, how="last": (s.resample("MS").last() if how == "last" else s.resample("MS").mean()).dropna()

# ---------- Daten ----------
spx = multpl("s-p-500-historical-prices")
cape = multpl("shiller-pe")
curve = (MS(fred("GS10"), "mean") - MS(fred("TB3MS"), "mean")).dropna()
curve = MS(fred("T10Y3M"), "mean").combine_first(curve)
ebp_raw = pd.read_csv(io.BytesIO(get("https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv")))
ebp = pd.Series(ebp_raw["ebp"].astype(float).values, index=pd.to_datetime(ebp_raw["date"])).sort_index()
icsa = fred("ICSA"); c4 = icsa.rolling(4).mean()
claims_up = MS((c4 / c4.rolling(52).min() - 1) * 100)
nfci = MS(fred("NFCI"))
permit = fred("PERMIT")

# ---------- Merkmale (Stand Monatsende, mit Veröffentlichungsverzug) ----------
X = pd.DataFrame({
    "zinskurve": curve,
    "ebp": ebp.shift(1),
    "erstantraege": claims_up,
    "nfci": nfci,
    "trend": (spx / spx.rolling(10).mean() - 1) * 100,
    "baugenehmigungen": ((permit / permit.shift(12) - 1) * 100).shift(1),
    "cape": np.log(cape),
}).loc["1973-01-01":].dropna()

fwd_min = pd.concat([spx.shift(-k) for k in range(1, 13)], axis=1).min(axis=1)
dd12 = (fwd_min / spx - 1) * 100
known = spx.shift(-12).notna()
Y10 = (dd12 <= -10).astype(float).where(known)
Y20 = (dd12 <= -20).astype(float).where(known)


# ---------- logistische Regression mit L2 (Newton), Achsenabschnitt unbestraft ----------
def fit(Xs, y, lam):
    n, k = Xs.shape
    A = np.column_stack([np.ones(n), Xs])
    w = np.zeros(k + 1)
    w[0] = math.log((y.mean() + 1e-6) / (1 - y.mean() + 1e-6))
    P = np.eye(k + 1) * lam; P[0, 0] = 0
    def loss(w):
        z = A @ w
        return np.sum(np.logaddexp(0, z) - y * z) + 0.5 * w @ P @ w
    for _ in range(100):
        p = 1 / (1 + np.exp(-np.clip(A @ w, -30, 30)))
        g = A.T @ (p - y) + P @ w
        H = A.T @ (A * (p * (1 - p))[:, None]) + P + np.eye(k + 1) * 1e-6
        step = np.linalg.solve(H, g)
        t, l0 = 1.0, loss(w)
        while loss(w - t * step) > l0 and t > 1e-4:
            t /= 2
        w = w - t * step
        if np.abs(t * step).max() < 1e-8:
            break
    return w


def predict(w, Xs):
    return 1 / (1 + np.exp(-np.clip(w[0] + Xs @ w[1:], -30, 30)))


def auc(p, y):
    p, y = np.asarray(p), np.asarray(y)
    pos, neg = p[y == 1], p[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return np.nan
    r = pd.Series(np.concatenate([pos, neg])).rank().values
    return (r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def walk_forward(cols, Y, lam, start="1985-01-01"):
    out = {}
    for t in X.loc[start:].index:
        tr = X.index[(X.index <= t - pd.DateOffset(months=12))]
        tr = [d for d in tr if not np.isnan(Y.get(d, np.nan))]
        if len(tr) < 120:
            continue
        Xt = X.loc[tr, cols].values; mu, sd = Xt.mean(0), Xt.std(0) + 1e-9
        w = fit((Xt - mu) / sd, Y.loc[tr].values, lam)
        out[t] = (float(predict(w, ((X.loc[[t], cols].values - mu) / sd))[0]), float(Y.loc[tr].mean()))
    return pd.DataFrame(out, index=["p", "basis"]).T


def scores(wf, Y):
    d = wf.join(Y.rename("y")).dropna()
    bs = ((d.p - d.y) ** 2).mean(); bs0 = ((d.basis - d.y) ** 2).mean()
    return dict(n=len(d), auc=round(auc(d.p, d.y), 3), brier=round(bs, 4), brier_basis=round(bs0, 4), bss=round(1 - bs / bs0, 3))


ALL = list(X.columns)
if __name__ == "__main__":
    print("Stichprobe", X.index[0].date(), "bis", X.index[-1].date(), "| n =", len(X), "| Basisrate 10 %:", round(Y10.loc[X.index].mean() * 100, 1))
    res = {}
    for name, cols, lam in [("voll_l10", ALL, 10), ("voll_l1", ALL, 1), ("voll_l50", ALL, 50),
                            ("nur_zinskurve", ["zinskurve"], 10), ("ohne_cape", [c for c in ALL if c != "cape"], 10),
                            ("nur_stress", ["zinskurve", "ebp", "erstantraege", "nfci", "trend"], 10)]:
        for tgt, Y in [("p10", Y10), ("p20", Y20)]:
            wf = walk_forward(cols, Y, lam)
            res[(name, tgt)] = scores(wf, Y)
            if name == "voll_l10":
                wf.to_csv(f"{OUT}/wf_{tgt}.csv")
        print(f"{name:<14}", "| 10 %:", res[(name, "p10")], "| 20 %:", res[(name, "p20")])
    # Gesamtstichprobe: Koeffizienten
    for tgt, Y in [("p10", Y10), ("p20", Y20)]:
        idx = [d for d in X.index if not np.isnan(Y.get(d, np.nan))]
        Xt = X.loc[idx, ALL].values; mu, sd = Xt.mean(0), Xt.std(0)
        w = fit((Xt - mu) / sd, Y.loc[idx].values, 10)
        z = (X.iloc[-1][ALL].values - mu) / sd
        print(tgt, "Koeff.:", dict(zip(ALL, np.round(w[1:], 2))), "| heute p =", round(float(predict(w, z[None, :])[0]) * 100, 1), "%",
              "| Stand", X.index[-1].date())
        print("   Beiträge:", dict(zip(ALL, np.round(w[1:] * z, 2))))
