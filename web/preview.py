#!/usr/bin/env python3
"""Lokale Vorschau des Dashboards ohne Claude.

    fruehwarn export --out web/daten
    python web/preview.py web/daten web/vorschau.html   # danach vorschau.html im Browser öffnen

Bettet die exportierten Datensätze und eine kleine Nachbildung der Dashboard-Schnittstelle (dash.*) in
web/index.html ein. Das Original läuft als Claude-Dashboard; diese Vorschau dient der Entwicklung und
ist die Grundlage für eine spätere eigene Webseite.
"""
import json
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
NAMEN = ["ampel", "indikatoren", "verlauf", "ampel_verlauf", "sammelreihen", "risiko", "risiko_verlauf", "bewertung"]

TOKENS = """
:root{--cds-border:#d9d6cf;--cds-chart-axis:#8a8780;--cds-chart-grid:#ebe8e1;--cds-chart-muted:#b8b5ae;--cds-dur-slow:300ms;
--cds-ease-out:ease-out;--cds-font-size-body:14px;--cds-font-size-caption:12px;--cds-font-size-heading:18px;--cds-font-size-title:28px;
--cds-font-weight-medium:500;--cds-gap-lg:24px;--cds-gap-md:16px;--cds-gap-sm:8px;--cds-gap-xl:32px;--cds-gap-xs:4px;--cds-pad-lg:20px;
--cds-pad-sm:8px;--cds-pad-xs:4px;--cds-radius:8px;--cds-shadow-popover:0 4px 16px rgba(0,0,0,.12);--cds-surface-popover:#fff;
--cds-text-secondary:#6b6862;--color-bad:#c4453a;--color-bg:#faf9f5;--color-border-line:#e4e1da;--color-fg:#1f1e1c;--color-fg-muted:#6b6862;
--color-ok:#3f8f5a;--color-panel:#fff;--color-warn:#c9921f;--font-anthropic-sans:system-ui,sans-serif;--font-anthropic-serif:Georgia,serif}
@media (prefers-color-scheme:dark){:root{--cds-border:#3a3936;--cds-chart-axis:#8f8c85;--cds-chart-grid:#2e2d2a;--cds-chart-muted:#5a5853;
--cds-surface-popover:#262624;--cds-text-secondary:#a8a59e;--color-bg:#1a1a18;--color-border-line:#33322f;--color-fg:#eceae4;
--color-fg-muted:#a8a59e;--color-panel:#222220}}
body{background:var(--color-bg);color:var(--color-fg);font-family:var(--font-anthropic-sans);margin:0;padding:16px}
"""

SHIM = """<script>
const DATA = %s; let P = {}; const cbs = [];
window.dash = {
  colors: ['#2a6fdb', '#d9822b', '#7a5cc4', '#2f9e8f', '#c2417a', '#5f8f2f', '#8a6d3b', '#4a5a8a'],
  data: (id) => DATA[id] ? {status: 'ok', data: DATA[id]} : {status: 'missing', data: []},
  params: () => P,
  setParams: (o) => { P = Object.assign({}, P, o); Object.keys(P).forEach((k) => P[k] == null && delete P[k]); cbs.forEach((f) => f()); },
  resetParams: () => { P = {}; cbs.forEach((f) => f()); },
  setLink: () => {},
  onData: (f) => { cbs.push(f); setTimeout(f, 0); },
};
</script>"""


def main(daten: str, ziel: str) -> None:
    data = {}
    for n in NAMEN:
        p = os.path.join(daten, f"{n}.json")
        if os.path.exists(p):
            data[n] = json.load(open(p, encoding="utf-8"))
    seite = open(os.path.join(HIER, "index.html"), encoding="utf-8").read()
    html = ("<!doctype html><html lang='de'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'><title>Markt-Frühwarnsystem (Vorschau)</title>"
            f"<style>{TOKENS}</style>"
            "<script src='https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js'></script>"
            f"{SHIM % json.dumps(data, ensure_ascii=False)}</head><body>{seite}</body></html>")
    open(ziel, "w", encoding="utf-8").write(html)
    print(f"{ziel} geschrieben ({len(html) // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HIER, "daten"),
         sys.argv[2] if len(sys.argv) > 2 else os.path.join(HIER, "vorschau.html"))
