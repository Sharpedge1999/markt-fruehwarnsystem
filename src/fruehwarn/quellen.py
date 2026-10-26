"""Abruf der Rohdaten aus den öffentlichen Quellen.

Jede Quelle liefert ein Dict {reihen_id: pd.Series} mit Datumsindex. Abrufe laufen per curl mit
Standardkennung; Bot-Sperren werden nicht umgangen. Fällt eine Quelle aus, rechnet das System mit
dem letzten Stand aus der Datenbank weiter.

Die AAII-Umfrage ist bot-geschützt und wird deshalb nicht abgerufen, sondern über die Tabelle
`eingabe` erfasst (Befehl `fruehwarn aaii`, z. B. durch die geplante Claude-Aufgabe).
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from typing import Callable

import pandas as pd


class AbrufFehler(RuntimeError):
    pass


_SCHLUESSEL_PARAMETER = re.compile(r"(?i)(apikey=)[^&\s\"']+")


def maskieren(text) -> str:
    """Entfernt API-Schlüssel aus Texten, bevor sie in Fehlermeldungen, Protokoll oder Datenbank landen.
    Erfasst den URL-Parameter `apikey=` und den tatsächlichen Wert aus ALPHAVANTAGE_API_KEY."""
    text = _SCHLUESSEL_PARAMETER.sub(r"\1***", str(text))
    schluessel = os.environ.get("ALPHAVANTAGE_API_KEY", "").strip()
    return text.replace(schluessel, "***") if schluessel else text


_FRIST: float | None = None  # Ende des Zeitbudgets für Abrufe (time.monotonic), None = unbegrenzt


def zeitbudget_setzen(sekunden: float | None) -> None:
    """Begrenzt die Gesamtzeit aller folgenden Abrufe. Danach scheitern Abrufe sofort, und der Lauf rechnet
    mit dem letzten Stand der Datenbank weiter, statt am Job-Timeout von GitHub Actions abzubrechen."""
    global _FRIST
    _FRIST = None if sekunden is None else time.monotonic() + sekunden


def _restzeit() -> float | None:
    return None if _FRIST is None else _FRIST - time.monotonic()


def get(url: str, tries: int = 4, fatal: bool = True) -> bytes | None:
    """Lädt per curl (HTTP/1.1, Standardkennung). Funktioniert auch hinter Proxys mit eigener CA.
    Jeder Versuch dauert höchstens 60 Sekunden und nie länger als das restliche Zeitbudget."""
    letzter = ""
    for i in range(tries):
        rest = _restzeit()
        if rest is not None and rest < 1:
            letzter = (letzter + "; " if letzter else "") + "Zeitbudget für Abrufe erschöpft"
            break
        max_zeit = 60 if rest is None else max(1, int(min(60, rest)))
        p = subprocess.run(["curl", "-sS", "--http1.1", "-m", str(max_zeit), "-w", "\n%{http_code}", url],
                           capture_output=True)
        body, _, code = p.stdout.rpartition(b"\n")
        if p.returncode == 0 and code == b"200" and body:
            return body
        letzter = f"HTTP {code.decode(errors='replace')} {p.stderr.decode(errors='replace').strip()}".strip()
        if i < tries - 1:
            pause = 3 * (i + 1)
            rest = _restzeit()
            if rest is not None and rest < pause + 1:
                letzter += " (Zeitbudget reicht für keinen weiteren Versuch)"
                break
            time.sleep(pause)
    if fatal:
        raise AbrufFehler(maskieren(f"{url}: {letzter}"))
    return None


def _serie(index, werte) -> pd.Series:
    s = pd.Series(pd.to_numeric(pd.Series(werte), errors="coerce").values, index=pd.DatetimeIndex(index))
    return s.dropna().sort_index()


# ---------------------------------------------------------------------------
# Stammdaten: id -> (Bezeichnung, Einheit, Frequenz)
# ---------------------------------------------------------------------------
FRED = {
    "T10Y3M": ("Zinskurve 10 Jahre minus 3 Monate", "Pp.", "täglich"),
    "T10Y2Y": ("Zinskurve 10 Jahre minus 2 Jahre", "Pp.", "täglich"),
    "BAMLH0A0HYM2": ("Hochzins-Risikoaufschlag (ICE BofA US High Yield OAS)", "%", "täglich"),
    "BAMLC0A0CM": ("Investment-Grade-Risikoaufschlag (ICE BofA US Corporate OAS)", "%", "täglich"),
    "SAHMREALTIME": ("Sahm-Regel (Echtzeit)", "Pp.", "monatlich"),
    "IC4WSA": ("Erstanträge Arbeitslosenhilfe, 4-Wochen-Schnitt", "Anzahl", "wöchentlich"),
    "NFCI": ("Chicago Fed National Financial Conditions Index", "Index", "wöchentlich"),
    "SP500": ("S&P 500 Schlusskurs", "Punkte", "täglich"),
    "VIXCLS": ("Cboe Volatilitätsindex VIX", "Index", "täglich"),
    "VXVCLS": ("Cboe 3-Monats-Volatilitätsindex", "Index", "täglich"),
    "DGS10": ("Rendite US-Staatsanleihen 10 Jahre", "%", "täglich"),
    "DFII10": ("Realrendite US-Staatsanleihen 10 Jahre (TIPS)", "%", "täglich"),
    "NCBEILQ027S": ("Marktwert Aktien nichtfinanzieller US-Unternehmen (Fed Z.1)", "Mio. USD", "quartalsweise"),
    "GDP": ("US-BIP nominal, annualisiert", "Mrd. USD", "quartalsweise"),
    "PERMIT": ("US-Baugenehmigungen", "Tsd., Jahresrate", "monatlich"),
    "GS10": ("Rendite 10 Jahre, Monatsschnitt", "%", "monatlich"),
    "TB3MS": ("3-Monats-T-Bill, Monatsschnitt", "%", "monatlich"),
    "BAA": ("Moody's Baa-Unternehmensanleihen, Rendite", "%", "monatlich"),
    "BAA10Y": ("Moody's Baa minus 10-jährige Staatsanleihe", "Pp.", "täglich"),
}

STAMM: dict[str, tuple[str, str, str, str, str]] = {}  # id -> (quelle, bezeichnung, einheit, frequenz, url)
for _k, (_b, _e, _f) in FRED.items():
    STAMM[f"fred:{_k}"] = ("fred", _b, _e, _f, f"https://fred.stlouisfed.org/series/{_k}")
STAMM.update({
    "multpl:shiller-pe": ("multpl", "Shiller-KGV (CAPE)", "", "monatlich", "https://www.multpl.com/shiller-pe/table/by-month"),
    "multpl:sp500": ("multpl", "S&P 500, Monatswerte seit 1871", "Punkte", "monatlich", "https://www.multpl.com/s-p-500-historical-prices/table/by-month"),
    "finra:margin_debit": ("finra", "Wertpapierkredite (Debit Balances in Margin Accounts)", "Mio. USD", "monatlich", "https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics"),
    "fed:ebp": ("fed", "Excess Bond Premium", "Pp.", "monatlich", "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"),
    "fed:ebp_prob": ("fed", "Rezessionswahrscheinlichkeit 12 Monate (EBP-Modell)", "Anteil 0–1", "monatlich", "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"),
    "oecd:cli_usa": ("oecd", "OECD Composite Leading Indicator USA (amplitudenbereinigt)", "Index, 100 = Trend", "monatlich", "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,/USA.M.LI...AA...H"),
    "cboe:putcall_total": ("cboe", "Put-Call-Ratio gesamt", "Verhältnis", "täglich", "https://www.cboe.com/us/options/market_statistics/daily/"),
    "cboe:putcall_equity": ("cboe", "Put-Call-Ratio Aktienoptionen", "Verhältnis", "täglich", "https://www.cboe.com/us/options/market_statistics/daily/"),
    "cboe:putcall_index": ("cboe", "Put-Call-Ratio Indexoptionen", "Verhältnis", "täglich", "https://www.cboe.com/us/options/market_statistics/daily/"),
    "aaii:bullish": ("aaii", "AAII-Umfrage: Bullen", "%", "wöchentlich", "https://www.aaii.com/sentimentsurvey"),
    "aaii:neutral": ("aaii", "AAII-Umfrage: Neutral", "%", "wöchentlich", "https://www.aaii.com/sentimentsurvey"),
    "aaii:bearish": ("aaii", "AAII-Umfrage: Bären", "%", "wöchentlich", "https://www.aaii.com/sentimentsurvey"),
    "alphavantage:RSP": ("alphavantage", "Invesco S&P 500 Equal Weight ETF, Wochenschluss bereinigt", "USD", "wöchentlich", "https://www.alphavantage.co/documentation/#weeklyadj"),
    "alphavantage:SPY": ("alphavantage", "SPDR S&P 500 ETF, Wochenschluss bereinigt", "USD", "wöchentlich", "https://www.alphavantage.co/documentation/#weeklyadj"),
})


# ---------------------------------------------------------------------------
# Lader je Quelle
# ---------------------------------------------------------------------------
def _fred_csv(sid: str) -> pd.Series:
    df = pd.read_csv(io.BytesIO(get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}")))
    df.columns = ["d", "v"]
    return _serie(pd.to_datetime(df["d"]), df["v"])


def lade_fred() -> tuple[dict[str, pd.Series], dict[str, str]]:
    daten, fehler = {}, {}
    for sid in FRED:
        try:
            daten[f"fred:{sid}"] = _fred_csv(sid)
        except Exception as e:  # einzelne Reihe darf ausfallen
            fehler[f"fred:{sid}"] = str(e)[:300]
        time.sleep(1.5)
    return daten, fehler


def _multpl(pfad: str) -> pd.Series:
    t = pd.read_html(io.StringIO(get(f"https://www.multpl.com/{pfad}/table/by-month").decode("utf-8", "replace")))[0]
    t.columns = ["d", "v"]
    d = pd.to_datetime(t["d"], format="%b %d, %Y")
    v = pd.to_numeric(t["v"].astype(str).str.replace(",", "").str.extract(r"([\d.]+)")[0], errors="coerce")
    return _serie(d, v)


def lade_multpl():
    return {"multpl:shiller-pe": _multpl("shiller-pe"), "multpl:sp500": _multpl("s-p-500-historical-prices")}, {}


def lade_finra():
    fx = pd.read_excel(io.BytesIO(get("https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx")))
    mcol = [c for c in fx.columns if str(c).lower().startswith("debit")][0]
    d = pd.to_datetime(fx["Year-Month"].astype(str) + "-01")
    return {"finra:margin_debit": _serie(d, fx[mcol].astype(float))}, {}


def lade_fed():
    raw = pd.read_csv(io.BytesIO(get("https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv")))
    d = pd.to_datetime(raw["date"])
    return {"fed:ebp": _serie(d, raw["ebp"].astype(float)), "fed:ebp_prob": _serie(d, raw["est_prob"].astype(float))}, {}


def lade_oecd():
    raw = pd.read_csv(io.BytesIO(get(
        "https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_CLI,/USA.M.LI...AA...H"
        "?startPeriod=1955-01&format=csvfilewithlabels")))
    return {"oecd:cli_usa": _serie(pd.to_datetime(raw["TIME_PERIOD"]), raw["OBS_VALUE"].astype(float))}, {}


def lade_cboe(heute: pd.Timestamp | None = None, tage: int = 16):
    """Tagesstatistik der letzten Handelstage; die Historie liegt bereits in der Datenbank."""
    heute = heute or pd.Timestamp.today().normalize()
    tot, eq, ix = {}, {}, {}
    for d in pd.bdate_range(heute - pd.Timedelta(days=tage), heute):
        ds = d.strftime("%Y-%m-%d")
        b = get(f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{ds}_daily_options", tries=1, fatal=False)
        time.sleep(0.3)
        if not b:
            continue
        try:
            r = {x["name"]: x["value"] for x in json.loads(b).get("ratios", [])}
            tot[d] = float(r["TOTAL PUT/CALL RATIO"])
        except (ValueError, KeyError, TypeError):
            continue
        for ziel, k in ((eq, "EQUITY PUT/CALL RATIO"), (ix, "INDEX PUT/CALL RATIO")):
            try:
                ziel[d] = float(r[k])
            except (KeyError, ValueError, TypeError):
                pass
    if not tot:
        raise AbrufFehler("Cboe: keine Tagesstatistik der letzten Handelstage abrufbar")
    mk = lambda x: _serie(list(x.keys()), list(x.values())) if x else pd.Series(dtype=float)
    return {"cboe:putcall_total": mk(tot), "cboe:putcall_equity": mk(eq), "cboe:putcall_index": mk(ix)}, {}


def lade_alphavantage():
    """Wochenschlusskurse RSP und SPY (Marktbreite). Benötigt ALPHAVANTAGE_API_KEY (kostenlos)."""
    key = os.environ.get("ALPHAVANTAGE_API_KEY", "").strip()
    if not key:
        raise AbrufFehler("ALPHAVANTAGE_API_KEY nicht gesetzt – Marktbreite bleibt auf dem letzten Stand")
    daten = {}
    for sym in ("RSP", "SPY"):
        b = get(f"https://www.alphavantage.co/query?function=TIME_SERIES_WEEKLY_ADJUSTED&symbol={sym}&datatype=csv&apikey={key}")
        if not b.lstrip().startswith(b"timestamp"):
            raise AbrufFehler(f"Alpha Vantage {sym}: {b[:200].decode(errors='replace')}")
        w = pd.read_csv(io.BytesIO(b))
        col = "adjusted close" if "adjusted close" in w.columns else "close"
        s = _serie(pd.to_datetime(w["timestamp"]), w[col])
        if len(s) < 200:
            raise AbrufFehler(f"Alpha Vantage {sym}: nur {len(s)} Wochen geliefert")
        daten[f"alphavantage:{sym}"] = s
        time.sleep(1.5)
    return daten, {}


@dataclass
class Quelle:
    name: str
    lader: Callable[[], tuple[dict[str, pd.Series], dict[str, str]]]
    ersetzen: bool              # True: Abruf liefert die vollständige Historie und ersetzt den gespeicherten Stand
    pflicht: bool = True        # False: Ausfall ist erwartbar und wird nur vermerkt
    reihen: list[str] = field(default_factory=list)


QUELLEN = [
    Quelle("fred", lade_fred, ersetzen=True),
    Quelle("multpl", lade_multpl, ersetzen=True),
    Quelle("finra", lade_finra, ersetzen=True),
    Quelle("fed", lade_fed, ersetzen=True),
    Quelle("oecd", lade_oecd, ersetzen=True),
    Quelle("cboe", lade_cboe, ersetzen=False),
    Quelle("alphavantage", lade_alphavantage, ersetzen=True, pflicht=False),
]
