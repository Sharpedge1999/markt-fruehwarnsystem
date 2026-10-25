#!/usr/bin/env python3
"""Baut die Cboe-Put-Call-Historie: Archiv 2006–2019 (CSV) + tägliche JSON-Dateien ab Okt. 2019.
Aufruf: python3 cboe_history.py <ausgabe.json> [startdatum]"""
import json, sys, time, subprocess, io
import pandas as pd

out = sys.argv[1]
start = sys.argv[2] if len(sys.argv) > 2 else "2019-10-07"


def get(url):
    p = subprocess.run(["curl", "-sS", "--http1.1", "-m", "30", "-w", "\n%{http_code}", url], capture_output=True)
    body, _, code = p.stdout.rpartition(b"\n")
    return body if p.returncode == 0 and code == b"200" else None


rows = {}
arch = get("https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/totalpc.csv")
if arch:
    df = pd.read_csv(io.BytesIO(arch), skiprows=2)
    df.columns = [c.strip() for c in df.columns]
    for d, v in zip(pd.to_datetime(df["DATE"].astype(str).str.strip(), errors="coerce"), pd.to_numeric(df["P/C Ratio"], errors="coerce")):
        if pd.notna(d) and pd.notna(v):
            rows[d.strftime("%Y-%m-%d")] = {"total": float(v)}

for d in pd.bdate_range(start, pd.Timestamp.today()):
    ds = d.strftime("%Y-%m-%d")
    b = get(f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{ds}_daily_options")
    time.sleep(0.15)
    if not b:
        continue
    try:
        j = json.loads(b)
    except ValueError:
        continue
    r = {x["name"]: x["value"] for x in j.get("ratios", [])}
    def num(k):
        try:
            return float(r[k])
        except (KeyError, ValueError, TypeError):
            return None
    rec = {"total": num("TOTAL PUT/CALL RATIO"), "equity": num("EQUITY PUT/CALL RATIO"), "index": num("INDEX PUT/CALL RATIO")}
    if rec["total"] is not None:
        rows[ds] = rec

json.dump([{"datum": k, **v} for k, v in sorted(rows.items())], open(out, "w"))
print(len(rows), "Tage", min(rows), max(rows))
