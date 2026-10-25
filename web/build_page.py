#!/usr/bin/env python3
"""Erzeugt files/index.html des Markt-Frühwarnsystems v2.
Aufruf: python3 build_page.py <ziel.html> <bewertung.json>
Statische Marks je Indikator und je Bewertung; Werte, Diagramme und Zeitfilter füllt das Skript."""
import json, sys

STAB = ["zinskurve", "hy_spread", "sahm", "erstantraege", "nfci", "trend"]
UEB = ["cape", "buffett", "margin"]
ERG = ["ebp", "baugenehmigungen", "cli"]
SENT = ["sent_momentum", "sent_vix", "sent_kurve", "sent_kredit", "sent_hafen", "sent_putcall", "sent_breite", "sent_aaii"]

BEW = json.load(open(sys.argv[2]))
BEW_IDS = {r["id"] for r in BEW}
ORDER = sorted(BEW, key=lambda r: (-r["rang"], r["reihenfolge"]))


def m(field, iid, ds="indikatoren", cls="", tag="span", skel=True):
    c = (cls + " dash-skeleton").strip() if skel else cls
    return f'<{tag} class="{c}" data-source="{ds}" data-field="{field}" data-where="id={iid}">—</{tag}>'


def badge(iid):
    if iid not in BEW_IDS:
        return ""
    return (f'<a class="fw-rel" href="#bew-{iid}">Verlässlichkeit {m("sterne_text", iid, ds="bewertung", cls="fw-stars", skel=False)} '
            f'{m("urteil", iid, ds="bewertung", skel=False)}</a>')


def card(iid):
    return f"""
<article class="fw-card" id="ind-{iid}">
  <div class="fw-card-head">
    {m("name", iid, cls="fw-card-title", tag="h3")}
    {m("ampel", iid, cls="fw-chip")}
  </div>
  {badge(iid)}
  <div class="fw-valrow">{m("wert", iid, cls="fw-big")} {m("einheit", iid, cls="fw-unit", skel=False)}</div>
  <div class="fw-sub">{m("zusatz_label", iid, skel=False)}: <b class="fw-num">{m("zusatz", iid, skel=False)}</b> {m("zusatz_einheit", iid, cls="fw-unit-s", skel=False)}</div>
  <div class="fw-sub fw-cmp">{m("vergleich_label", iid, skel=False)}: <b class="fw-num">{m("vergleich", iid, skel=False)}</b></div>
  <div class="fw-spark" id="spark-{iid}" data-source="verlauf indikatoren"></div>
  <div class="fw-meta">Stand {m("stand", iid, skel=False)} · {m("frequenz", iid, skel=False)} · Vorlauf {m("vorlauf", iid, skel=False)}</div>
  <details class="fw-details">
    <summary>Regel und historische Bilanz</summary>
    <p class="fw-p"><span class="fw-k">Ampelregel.</span> {m("regel", iid, skel=False)}</p>
    <p class="fw-p"><span class="fw-k">Bilanz.</span> {m("bilanz", iid, skel=False)}</p>
    <p class="fw-p fw-src">Quelle: {m("quelle", iid, skel=False)}</p>
  </details>
</article>"""


def comp(iid):
    return f"""
<div class="fw-comp" id="comp-{iid}">
  <div class="fw-comp-top">{m("name", iid, cls="fw-comp-name")}<span class="fw-comp-score">{m("wert", iid, cls="fw-num")}</span></div>
  <div class="fw-comp-bar" id="bar-{iid}" data-source="indikatoren"></div>
  <div class="fw-comp-foot">{m("vergleich_label", iid, cls="fw-comp-label", skel=False)} · {m("zusatz_label", iid, skel=False)}: <span class="fw-num">{m("zusatz", iid, skel=False)}</span></div>
  {badge(iid)}
</div>"""


def rate(iid):
    b = lambda f, cls="fw-num": m(f, iid, ds="bewertung", cls=cls, tag="b", skel=False)
    return f"""
<article class="fw-rate" id="bew-{iid}">
  <div class="fw-card-head">
    {m("name", iid, ds="bewertung", cls="fw-card-title", tag="h3")}
    <span class="fw-rate-badge">{m("sterne_text", iid, ds="bewertung", cls="fw-stars", skel=False)} {m("urteil", iid, ds="bewertung", cls="fw-chip", skel=False)}</span>
  </div>
  <div class="fw-meta">{m("gruppe", iid, ds="bewertung", skel=False)} · Ziel: {m("ziel", iid, ds="bewertung", skel=False)}</div>
  <div class="fw-rate-stats">
    <div class="fw-rate-bars" id="rbar-{iid}" data-source="bewertung"></div>
    <div class="fw-sub">Rückgang des S&amp;P 500 um 10 % oder mehr binnen 12 Monaten: {b("p10_warn")} % der Monate mit Warnung, {b("p10_sonst")} % ohne · Faktor {b("lift10")}</div>
    <div class="fw-sub">Vor großen Einbrüchen gewarnt: {b("baer_vorher")} von {b("baer_n")} · vor Rezessionen: {b("rez_vorher")} von {b("rez_n")} · Fehlalarme: {b("fehlalarme")} von {b("phasen")} Warnphasen · Daten ab {b("ab", "fw-num-plain")}</div>
  </div>
  {m("begruendung", iid, ds="bewertung", cls="fw-p", tag="p", skel=False)}
  <details class="fw-details"><summary>Studienlage und Testregel</summary>
    <p class="fw-p"><span class="fw-k">Studien.</span> {m("literatur", iid, ds="bewertung", skel=False)}</p>
    <p class="fw-p"><span class="fw-k">Getestete Regel.</span> {m("testregel", iid, ds="bewertung", skel=False)}</p>
  </details>
</article>"""


def pillar(pid, extra=""):
    return f"""
<article class="fw-pillar" id="saeule-{pid}">
  <div class="fw-card-head">
    {m("name", pid, ds="ampel", cls="fw-pillar-name", tag="h3")}
    {m("label", pid, ds="ampel", cls="fw-chip")}
  </div>
  {extra}
  {m("text", pid, ds="ampel", cls="fw-p", tag="p", skel=False)}
</article>"""


COUNT = lambda pid: f"""<div class="fw-count"><b class="fw-num">{m("rot", pid, ds="ampel", skel=False)}</b> rot · <b class="fw-num">{m("gelb", pid, ds="ampel", skel=False)}</b> gelb · von <span class="fw-num">{m("anzahl", pid, ds="ampel", skel=False)}</span> Indikatoren</div>"""
GAUGE = """<div class="fw-count"><span class="fw-num fw-score">""" + m("score", "sentiment", ds="ampel") + """</span> von 100</div>
  <div class="fw-gauge" id="gauge-sentiment" data-source="ampel"></div>"""

CSS = r"""
<style>
.fw { max-width: 72rem; margin-inline: auto; font-family: var(--font-anthropic-sans); color: var(--color-fg); }
.fw-head { margin-block-end: var(--cds-gap-lg); }
.fw-title { font-family: var(--font-anthropic-serif); font-weight: 400; font-size: var(--cds-font-size-title); margin: 0 0 var(--cds-gap-xs); }
.fw-take { font-size: var(--cds-font-size-body); margin: 0; max-width: 48rem; }
.fw-stand { color: var(--color-fg-muted); font-size: var(--cds-font-size-caption); margin-block-start: var(--cds-gap-xs); }
.fw-filter { position: sticky; top: 0; z-index: 3; background: var(--color-bg); border-bottom: 1px solid var(--color-border-line); padding: var(--cds-pad-sm) 0; margin-block: var(--cds-gap-lg) 0; display: flex; flex-wrap: wrap; align-items: center; gap: var(--cds-gap-sm); font-size: var(--cds-font-size-caption); }
.fw-filter-label { color: var(--color-fg-muted); margin-inline-end: 2px; }
.fw-seg { display: inline-flex; border: 1px solid var(--color-border-line); border-radius: 999px; overflow: hidden; }
.fw-seg-b { appearance: none; border: 0; background: transparent; color: var(--color-fg); font: inherit; font-size: var(--cds-font-size-caption); padding: 4px 10px; cursor: pointer; min-height: 30px; }
.fw-seg-b + .fw-seg-b { border-inline-start: 1px solid var(--color-border-line); }
.fw-seg-b[aria-pressed="true"] { background: var(--color-fg); color: var(--color-bg); }
.fw-dates { display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; color: var(--color-fg-muted); }
.fw-date { font: inherit; font-size: var(--cds-font-size-caption); color: var(--color-fg); background: var(--color-panel); border: 1px solid var(--color-border-line); border-radius: var(--cds-radius); padding: 3px 6px; min-height: 30px; }
.fw-reset { appearance: none; font: inherit; font-size: var(--cds-font-size-caption); color: var(--color-fg-muted); background: transparent; border: 0; text-decoration: underline; cursor: pointer; padding: 4px; }
.fw-range { color: var(--color-fg-muted); }
.fw-section { margin-block: var(--cds-gap-xl) 0; scroll-margin-top: 4rem; }
.fw-h2 { font-size: var(--cds-font-size-heading); font-weight: var(--cds-font-weight-medium); margin: 0 0 var(--cds-gap-xs); }
.fw-lead { color: var(--color-fg-muted); font-size: var(--cds-font-size-body); margin: 0 0 var(--cds-gap-md); max-width: 48rem; }
.fw-grid { display: grid; gap: var(--cds-gap-md); grid-template-columns: repeat(auto-fit, minmax(min(100%, 19rem), 1fr)); }
.fw-card, .fw-pillar, .fw-hero, .fw-panel, .fw-rate { background: var(--color-panel); border: 1px solid var(--color-border-line); border-radius: var(--cds-radius); padding: var(--cds-pad-lg); min-width: 0; scroll-margin-top: 4rem; }
.fw-hero { display: flex; gap: var(--cds-gap-lg); align-items: center; flex-wrap: wrap; margin-block-end: var(--cds-gap-md); }
.fw-light { display: flex; gap: var(--cds-gap-sm); padding: var(--cds-pad-sm); border-radius: 999px; border: 1px solid var(--color-border-line); }
.fw-lamp { width: 2.25rem; height: 2.25rem; border-radius: 50%; border: 2px solid var(--color-border-line); opacity: .35; }
.fw-lamp.is-on { opacity: 1; border-color: transparent; }
.fw-hero-main { flex: 1 1 16rem; min-width: 0; }
.fw-hero-kicker { color: var(--color-fg-muted); font-size: var(--cds-font-size-caption); }
.fw-hero-label { font-family: var(--font-anthropic-serif); font-weight: 400; font-size: var(--cds-font-size-title); line-height: 1.15; margin: 2px 0 var(--cds-gap-xs); }
.fw-p { margin: var(--cds-gap-xs) 0 0; font-size: var(--cds-font-size-body); }
.fw-card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: var(--cds-gap-sm); }
.fw-card-title, .fw-pillar-name { font-size: var(--cds-font-size-body); font-weight: var(--cds-font-weight-medium); margin: 0; }
.fw-pillar-name { font-size: var(--cds-font-size-heading); }
.fw-chip { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; font-size: var(--cds-font-size-caption); font-weight: var(--cds-font-weight-medium); padding: 2px var(--cds-pad-sm) 2px 8px; border-radius: 999px; border: 1px solid var(--color-border-line); }
.fw-chip::before { content: ""; width: .6rem; height: .6rem; border-radius: 50%; background: var(--cds-chart-muted); flex: none; }
.fw-chip.is-gruen::before { background: var(--color-ok); } .fw-chip.is-gelb::before { background: var(--color-warn); } .fw-chip.is-rot::before { background: var(--color-bad); }
.fw-chip.is-rot { border-color: var(--color-bad); }
.fw-rel { display: inline-flex; gap: 6px; align-items: center; margin-block-start: 6px; font-size: var(--cds-font-size-caption); color: var(--color-fg-muted); text-decoration: none; }
.fw-stars { color: var(--color-fg); letter-spacing: 1px; font-variant-numeric: tabular-nums; }
.fw-rate-badge { display: inline-flex; gap: var(--cds-gap-xs); align-items: center; flex-wrap: wrap; justify-content: flex-end; }
.fw-valrow { margin-block: var(--cds-gap-sm) 2px; }
.fw-big { font-family: var(--font-anthropic-serif); font-weight: 400; font-size: var(--cds-font-size-title); font-variant-numeric: tabular-nums; }
.fw-unit { color: var(--color-fg-muted); font-size: var(--cds-font-size-body); }
.fw-unit-s { color: var(--color-fg-muted); }
.fw-sub, .fw-count { font-size: var(--cds-font-size-caption); color: var(--color-fg-muted); margin-block-start: 2px; }
.fw .fw-num { font-variant-numeric: tabular-nums; color: var(--color-fg); font-weight: var(--cds-font-weight-medium); }
.fw .fw-num-plain { font-variant-numeric: tabular-nums; color: var(--color-fg); font-weight: 400; }
.fw-score { font-family: var(--font-anthropic-serif); font-weight: 400; font-size: var(--cds-font-size-title); }
.fw-count { margin-block: var(--cds-gap-sm) 0; }
.fw-spark { position: relative; min-height: 72px; margin-block: var(--cds-gap-sm) var(--cds-gap-xs); }
.fw-meta { font-size: var(--cds-font-size-caption); color: var(--color-fg-muted); margin-block-start: 2px; }
.fw-details { margin-block-start: var(--cds-gap-sm); font-size: var(--cds-font-size-caption); }
.fw-details summary { cursor: pointer; color: var(--color-fg-muted); }
.fw-details .fw-p { font-size: var(--cds-font-size-caption); }
.fw-k { font-weight: var(--cds-font-weight-medium); }
.fw-src { color: var(--color-fg-muted); }
.fw-gauge { position: relative; min-height: 44px; margin-block-start: var(--cds-gap-sm); }
.fw-chart { position: relative; min-height: 260px; }
.fw-legend { display: flex; flex-wrap: wrap; gap: var(--cds-gap-md); font-size: var(--cds-font-size-caption); color: var(--color-fg-muted); margin-block-start: var(--cds-gap-sm); }
.fw-sw { display: inline-block; width: .7rem; height: .7rem; border-radius: 3px; margin-inline-end: 6px; vertical-align: -1px; }
.fw-sw.is-gruen { background: var(--color-ok); } .fw-sw.is-gelb { background: var(--color-warn); } .fw-sw.is-rot { background: var(--color-bad); }
.fw-sw.is-line { height: 2px; border-radius: 1px; background: var(--color-fg); vertical-align: 3px; }
.fw-sw.is-s1 { height: 2px; border-radius: 1px; vertical-align: 3px; }
.fw-comps { display: grid; gap: var(--cds-gap-md); grid-template-columns: repeat(auto-fit, minmax(min(100%, 17rem), 1fr)); margin-block-start: var(--cds-gap-md); }
.fw-comp-top { display: flex; justify-content: space-between; gap: var(--cds-gap-sm); font-size: var(--cds-font-size-body); }
.fw-comp-name { font-weight: var(--cds-font-weight-medium); }
.fw-comp-bar { position: relative; min-height: 22px; margin-block: 4px; }
.fw-comp-foot { font-size: var(--cds-font-size-caption); color: var(--color-fg-muted); }
.fw-comp-label { color: var(--color-fg); }
.fw-rates { display: grid; gap: var(--cds-gap-md); grid-template-columns: repeat(auto-fit, minmax(min(100%, 22rem), 1fr)); }
.fw-rate-stats { margin-block: var(--cds-gap-sm) 0; }
.fw-rate-bars { position: relative; min-height: 44px; margin-block-end: 4px; }
.fw-rate.is-top { border-color: var(--color-fg-muted); }
.fw-tip { position: absolute; pointer-events: none; z-index: 2; background: var(--cds-surface-popover); border: 1px solid var(--cds-border); border-radius: var(--cds-radius); box-shadow: var(--cds-shadow-popover); padding: var(--cds-pad-xs) var(--cds-pad-sm); font-size: var(--cds-font-size-caption); white-space: nowrap; opacity: 0; }
.fw-tip-d { color: var(--cds-text-secondary); }
.fw-fail, .fw-none { display: flex; align-items: center; justify-content: center; gap: 6px; min-height: inherit; color: var(--color-fg-muted); font-size: var(--cds-font-size-caption); }
.fw-fail::before { content: ""; width: .375rem; height: .375rem; border-radius: 50%; background: var(--color-bad); }
.fw-method { font-size: var(--cds-font-size-body); }
.fw-method .fw-p { max-width: 50rem; }
.fw-list { margin: var(--cds-gap-xs) 0 0; padding-inline-start: 1.2rem; max-width: 50rem; }
.fw-list-i { margin-block: 4px; }
.fw-risk { margin-block-end: var(--cds-gap-md); }
.fw-risk-head { display: flex; justify-content: space-between; align-items: baseline; gap: var(--cds-gap-sm); flex-wrap: wrap; }
.fw-risk-grid { display: grid; gap: var(--cds-gap-md); grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); margin-block: var(--cds-gap-sm); }
.fw-risk-big { font-family: var(--font-anthropic-serif); font-weight: 400; font-size: var(--cds-font-size-title); font-variant-numeric: tabular-nums; line-height: 1.1; }
.fw-risk-bars { position: relative; min-height: 150px; margin-block-start: var(--cds-gap-sm); }
.fw-risk-chart { position: relative; min-height: 190px; }
.fw-table-wrap { overflow-x: auto; margin-block-start: var(--cds-gap-sm); }
.fw-table { border-collapse: collapse; width: 100%; font-size: var(--cds-font-size-caption); font-variant-numeric: tabular-nums; }
.fw-table th, .fw-table td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--color-border-line); white-space: nowrap; }
.fw-table th:first-child, .fw-table td:first-child { text-align: left; }
.fw-table th { color: var(--color-fg-muted); font-weight: var(--cds-font-weight-medium); }
.fw-stats { display: grid; gap: var(--cds-gap-md); grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); margin-block-start: var(--cds-gap-md); }
.fw [data-dash-source-state=empty] { color: transparent; }
.fw [data-dash-source-state=refreshing] { opacity: .5; transition: opacity var(--cds-dur-slow); }
@media (prefers-reduced-motion: no-preference) { .fw-lamp.is-on { animation: fw-in var(--cds-dur-slow) var(--cds-ease-out); } }
@keyframes fw-in { from { transform: scale(.85); } to { transform: scale(1); } }
</style>"""

FILTER = """
  <div class="fw-filter" id="zeitraum" role="group" aria-label="Zeitraum aller Verläufe">
    <span class="fw-filter-label">Zeitraum</span>
    <span class="fw-seg">
      <button class="fw-seg-b" data-z="6M">6 M</button><button class="fw-seg-b" data-z="1J">1 J</button><button class="fw-seg-b" data-z="3J">3 J</button><button class="fw-seg-b" data-z="5J">5 J</button><button class="fw-seg-b" data-z="10J">10 J</button><button class="fw-seg-b" data-z="MAX">Max</button>
    </span>
    <span class="fw-dates">
      <label>von <input class="fw-date fw-von" type="date" min="1871-01-01" max="2099-12-31" aria-label="Von"></label>
      <label>bis <input class="fw-date fw-bis" type="date" min="1871-01-01" max="2099-12-31" aria-label="Bis"></label>
      <button class="fw-reset">Zurücksetzen</button>
    </span>
    <span class="fw-range" id="zeitraum-text"></span>
  </div>"""

HTML = f"""{CSS}
<div class="fw">
  <header class="fw-head" id="kopf">
    <h1 class="fw-title">Markt-Frühwarnsystem</h1>
    {m("fazit", "gesamt", ds="ampel", cls="fw-take", tag="p")}
    <div class="fw-stand">Berechnet am {m("stand", "gesamt", ds="ampel", skel=False)} · US-Aktienmarkt (S&amp;P 500) · tägliche Aktualisierung · <a href="#bewaehrung">Wie verlässlich ist das?</a></div>
  </header>

  <section id="lage">
    <div class="fw-hero">
      <div class="fw-light" id="ampel-gesamt" data-source="ampel" role="img" aria-label="Gesamtampel">
        <span class="fw-lamp" data-lamp="rot"></span><span class="fw-lamp" data-lamp="gelb"></span><span class="fw-lamp" data-lamp="gruen"></span>
      </div>
      <div class="fw-hero-main">
        <div class="fw-hero-kicker">Gesamtlage</div>
        {m("label", "gesamt", ds="ampel", cls="fw-hero-label", tag="div")}
        {m("text", "gesamt", ds="ampel", cls="fw-p", tag="p", skel=False)}
        {badge("gesamt_rot")}
      </div>
    </div>

    <section class="fw-panel fw-risk" id="risiko">
      <div class="fw-risk-head"><h2 class="fw-h2">Korrekturrisiko in den nächsten 12 Monaten</h2><a class="fw-rel" href="#risiko-details">Wie verlässlich?</a></div>
      <div class="fw-risk-grid">
        <div>
          <div class="fw-risk-big">{m('wert', 'p10', ds='risiko')} %</div>
          <div class="fw-sub">Rückgang des S&amp;P 500 um 10 % oder mehr · Durchschnitt seit 1973: <b class="fw-num">{m('basis', 'p10', ds='risiko', skel=False)} %</b></div>
        </div>
        <div>
          <div class="fw-risk-big">{m('wert', 'p20', ds='risiko')} %</div>
          <div class="fw-sub">Rückgang um 20 % oder mehr (Bärenmarkt) · Durchschnitt: <b class="fw-num">{m('basis', 'p20', ds='risiko', skel=False)} %</b></div>
        </div>
      </div>
      <p class="fw-p">Grundlage: {m('zustand_text', 'p10', ds='risiko', skel=False)}. Gezählt wird, wie oft in den {m('n_zustand', 'p10', ds='risiko', tag='b', cls='fw-num', skel=False)} vergleichbaren Monaten seit 1973 ein solcher Rückgang folgte. Die Bewertung fließt nicht ein, weil sie im Test keinen stabilen Beitrag lieferte.</p>
      <div class="fw-risk-bars" id="risk-bars" data-source="risiko"></div>
      <div class="fw-legend"><span><i class="fw-sw is-s1" id="sw-r10"></i>Rückgang ≥ 10 %</span><span><i class="fw-sw is-s1" id="sw-r20"></i>Rückgang ≥ 20 %</span><span>Hervorgehoben: aktueller Zustand</span></div>
    </section>
    <div class="fw-grid">
      {pillar("stabilitaet", COUNT("stabilitaet"))}
      {pillar("ueberhitzung", COUNT("ueberhitzung"))}
      {pillar("sentiment", GAUGE)}
    </div>
  </section>
{FILTER}
  <section class="fw-section" id="verlauf">
    <h2 class="fw-h2">Ampel im Zeitverlauf</h2>
    <p class="fw-lead">Wöchentlich mit denselben Regeln nachgerechnet, oben der S&amp;P 500; verfügbar ab Ende 2017. Vor Oktober 2023 fehlt der Hochzins-Aufschlag, die Stabilität stützt sich dann auf fünf Indikatoren.</p>
    <div class="fw-panel">
      <div class="fw-chart" id="verlauf-chart" data-source="ampel_verlauf verlauf"></div>
      <div class="fw-legend"><span><i class="fw-sw is-line"></i>S&amp;P 500</span><span><i class="fw-sw is-gruen"></i>Grün</span><span><i class="fw-sw is-gelb"></i>Gelb</span><span><i class="fw-sw is-rot"></i>Rot</span></div>
    </div>
  </section>


  <section class="fw-section" id="risiko-details">
    <h2 class="fw-h2">Korrekturrisiko im Zeitverlauf</h2>
    <p class="fw-lead">So hätte die Zahl seit 1985 in Echtzeit ausgesehen: Jeder Monat ist nur mit den damals bekannten Ergebnissen berechnet. Der Streifen darunter zeigt, ob binnen 12 Monaten tatsächlich ein Rückgang von 10 % oder mehr folgte.</p>
    <div class="fw-panel">
      <div class="fw-risk-chart" id="risk-history" data-source="risiko_verlauf"></div>
      <div class="fw-legend"><span><i class="fw-sw is-s1" id="sw-h10"></i>Risiko ≥ 10 %</span><span><i class="fw-sw is-s1" id="sw-h20"></i>Risiko ≥ 20 %</span><span><i class="fw-sw is-rot"></i>Rückgang folgte</span><span><i class="fw-sw" style="background:var(--cds-chart-grid)"></i>kein Rückgang</span></div>
    </div>
    <div class="fw-stats">
      <div class="fw-panel">
        <h3 class="fw-card-title">Bärenmärkte (Rückgang ≥ 20 %)</h3>
        <div class="fw-valrow"><span class="fw-big">{m('auc', 'p20', ds='risiko')}</span> <span class="fw-unit">Trefferqualität (AUC)</span></div>
        <p class="fw-sub">Treffsicherer als der reine Durchschnitt um <b class="fw-num">{m('bss', 'p20', ds='risiko', skel=False)} %</b> (Brier-Skill) in <b class="fw-num">{m('n_test', 'p20', ds='risiko', skel=False)}</b> Testmonaten. 0,5 wäre Zufall, 1 perfekt. Für große Einbrüche ist das Modell brauchbar.</p>
      </div>
      <div class="fw-panel">
        <h3 class="fw-card-title">Korrekturen (Rückgang ≥ 10 %)</h3>
        <div class="fw-valrow"><span class="fw-big">{m('auc', 'p10', ds='risiko')}</span> <span class="fw-unit">Trefferqualität (AUC)</span></div>
        <p class="fw-sub">Treffsicherer als der Durchschnitt um <b class="fw-num">{m('bss', 'p10', ds='risiko', skel=False)} %</b>. Der Vorsprung ist klein: Normale Korrekturen kommen oft ohne Vorwarnung aus Konjunktur und Kreditmarkt.</p>
      </div>
    </div>
    <div class="fw-panel" style="margin-block-start: var(--cds-gap-md)">
      <h3 class="fw-card-title">Kalibrierung im Test seit 1985</h3>
      <p class="fw-sub">Durchschnittlich vorhergesagte und tatsächlich eingetretene Häufigkeit je Zustand, in Prozent der Monate.</p>
      <div class="fw-table-wrap"><table class="fw-table" id="risk-table" data-source="risiko" data-row-key="id"><thead><tr><th data-field="name">Rote Stressindikatoren</th><th data-field="n">Monate seit 1973</th><th data-field="oos_prognose10">≥ 10 %: Prognose</th><th data-field="oos_eintritt10">≥ 10 %: eingetreten</th><th data-field="oos_prognose20">≥ 20 %: Prognose</th><th data-field="oos_eintritt20">≥ 20 %: eingetreten</th></tr></thead><tbody></tbody></table></div>
      <p class="fw-p fw-src"><b>Warum ohne Bewertung?</b> Ohne Stresssignal folgte bei Überhitzung in {m('p_ueb', 'bewertung_hinweis', ds='risiko', tag='b', cls='fw-num', skel=False)} % von {m('n_ueb', 'bewertung_hinweis', ds='risiko', skel=False)} Monaten ein Rückgang ≥ 10 %, sonst in {m('p_nicht', 'bewertung_hinweis', ds='risiko', tag='b', cls='fw-num', skel=False)} % von {m('n_nicht', 'bewertung_hinweis', ds='risiko', skel=False)}. Im Echtzeit-Test machte die Bewertung die Prognosen aber schlechter, weil sie seit Jahrzehnten nach oben driftet. Ein Regressionsmodell mit allen Indikatoren als stetige Größen war im Test ebenfalls nicht besser als der Durchschnitt.</p>
      <p class="fw-p fw-src"><b>Grenzen.</b> Rückgänge gemessen an Monatsdurchschnitten; auf Tagesbasis fallen sie meist größer aus. Wenige unabhängige Episoden, daher große Unsicherheit. Historische Häufigkeit, keine Vorhersage im Einzelfall.</p>
    </div>
  </section>
  <section class="fw-section" id="stabilitaet">
    <h2 class="fw-h2">Stabilität: Konjunktur und Finanzstress</h2>
    <p class="fw-lead">Sechs Indikatoren mit belegter Vorlaufzeit vor Rezessionen und Kurseinbrüchen. Zwei rote Signale färben die Säule rot.</p>
    <div class="fw-grid">{"".join(card(i) for i in STAB)}</div>
  </section>

  <section class="fw-section" id="ueberhitzung">
    <h2 class="fw-h2">Überhitzung: Bewertung und Spekulation</h2>
    <p class="fw-lead">Zeigen, wie viel Fallhöhe der Markt hat, aber nicht, wann er fällt. Hohe Bewertung allein schaltet die Gesamtampel deshalb nie auf Rot.</p>
    <div class="fw-grid">{"".join(card(i) for i in UEB)}</div>
  </section>

  <section class="fw-section" id="stimmung">
    <h2 class="fw-h2">Stimmung: Angst und Gier</h2>
    <p class="fw-lead">Eigener Index aus acht Marktsignalen nach dem Muster des CNN Fear &amp; Greed Index (0 = maximale Angst, 100 = maximale Gier). Neu: Put-Call-Ratio, Marktbreite und die AAII-Anlegerumfrage.</p>
    <div class="fw-panel">
      <div class="fw-spark" id="spark-sentiment_index" data-source="verlauf" style="min-height:96px"></div>
      <div class="fw-comps">{"".join(comp(i) for i in SENT)}</div>
    </div>
    <div class="fw-panel" style="margin-block-start: var(--cds-gap-md)">
      <h3 class="fw-card-title">AAII-Umfrage: Anteil Bullen und Bären</h3>
      <p class="fw-sub">Wöchentlich; Historie wird ab Mai 2026 gesammelt, weil AAII den Download für automatische Abrufe sperrt.</p>
      <div class="fw-spark" id="chart-aaii" data-source="sammelreihen" style="min-height:120px"></div>
      <div class="fw-legend"><span><i class="fw-sw is-s1" id="sw-bull"></i>Bullen</span><span><i class="fw-sw is-s1" id="sw-bear"></i>Bären</span></div>
    </div>
  </section>

  <section class="fw-section" id="ergaenzend">
    <h2 class="fw-h2">Ergänzend beobachtet (nicht in der Ampel)</h2>
    <p class="fw-lead">Kreditrisikoprämie der Fed, Wohnungsbau und der OECD-Frühindikator als frei verfügbarer Ersatz für den Conference Board LEI.</p>
    <div class="fw-grid">{"".join(card(i) for i in ERG)}</div>
  </section>

  <section class="fw-section" id="bewaehrung">
    <h2 class="fw-h2">Bewährung: Welche Indikatoren sich historisch gehalten haben</h2>
    <p class="fw-lead">Eigener Rücktest auf Monatsbasis gegen alle großen S&amp;P-500-Einbrüche (rund 20 % und mehr) und US-Rezessionen, kombiniert mit der Studienlage. Faktor = wie viel häufiger nach einer Warnung binnen 12 Monaten ein Rückgang von 10 % oder mehr folgte als ohne Warnung.</p>
    <div class="fw-rates">{"".join(rate(r["id"]) for r in ORDER)}</div>
    <p class="fw-p fw-src"><b>Bewertungsmaßstab.</b> ★★★ vertrauenswürdig: Faktor ab etwa 1,7, mindestens zwei Drittel der Rezessionen bzw. Einbrüche vorher angezeigt und in unabhängigen Studien bestätigt. ★★ bedingt: deutlicher Effekt mit klarer Einschränkung (spät, kurze Historie, viele Fehlalarme oder nur langfristig). ★ nur Kontext: kaum Vorhersagekraft im Test oder nicht prüfbar. ✗ verworfen: kein Warnsignal. Monatsdurchschnitte glätten kurze Einbrüche; revidierte Daten und kleine Fallzahlen machen jedes Ergebnis unsicher.</p>
  </section>

  <section class="fw-section fw-method" id="methodik">
    <h2 class="fw-h2">So entsteht die Ampel</h2>
    <ul class="fw-list">
      <li class="fw-list-i"><b>Indikator:</b> grün, gelb oder rot nach festen Schwellen aus der Forschung (je Karte unter „Regel und historische Bilanz“).</li>
      <li class="fw-list-i"><b>Säule Stabilität und Überhitzung:</b> rot ab zwei roten Indikatoren, gelb ab einem roten oder zwei gelben.</li>
      <li class="fw-list-i"><b>Säule Stimmung:</b> rot bei extremer Gier (über 75), gelb bei Gier (über 55) oder extremer Angst (unter 25).</li>
      <li class="fw-list-i"><b>Gesamtlage rot:</b> Säule Stabilität rot, oder mindestens ein roter Stressindikator trifft auf Überhitzung bzw. extreme Gier.</li>
      <li class="fw-list-i"><b>Gesamtlage gelb:</b> Stabilität gelb, Überhitzung rot oder extreme Stimmung in eine der beiden Richtungen.</li>
      <li class="fw-list-i"><b>Korrekturrisiko:</b> historische Häufigkeit eines Rückgangs nach Monaten mit gleich vielen roten Stressindikatoren (0, 1, 2, 3+), leicht zum Gesamtdurchschnitt geglättet; täglich neu berechnet.</li>
    </ul>
    <p class="fw-p"><b>Grenzen.</b> Kein Indikator trifft jeden Abschwung; Zinskurve und Sahm-Regel lieferten 2022–24 Fehlsignale. Bewertungen erklären Renditen über Jahre, kaum über Monate. Nicht frei abrufbar und daher ersetzt: Conference Board LEI (durch OECD-Frühindikator) und echte Marktbreite (durch gleich- vs. marktgewichteten S&amp;P 500). Der Verlauf nutzt revidierte Daten mit pauschalem Veröffentlichungsverzug. Keine Anlageberatung.</p>
    <p class="fw-p"><b>Daten.</b> FRED (St. Louis Fed), Chicago Fed, Federal Reserve Board, OECD, Cboe, FINRA, multpl.com, AAII und Alpha Vantage; eine geplante Aufgabe lädt sie Montag bis Samstag morgens neu.</p>
  </section>
</div>
"""

JS = r"""
<script>
(function () {
  const STAB = ['zinskurve','hy_spread','sahm','erstantraege','nfci','trend'];
  const UEB = ['cape','buffett','margin'];
  const ERG = ['ebp','baugenehmigungen','cli'];
  const SENT = ['sent_momentum','sent_vix','sent_kurve','sent_kredit','sent_hafen','sent_putcall','sent_breite','sent_aaii'];
  const DEC = {zinskurve:2, hy_spread:2, sahm:2, erstantraege:1, nfci:2, trend:1, cape:1, buffett:0, margin:1, ebp:2, cli:1, baugenehmigungen:1};
  const ZDEC = {zinskurve:1, hy_spread:2, sahm:2, erstantraege:1, nfci:2, trend:0, cape:2, buffett:1, margin:0, ebp:1, cli:2, baugenehmigungen:0,
    sent_momentum:1, sent_vix:2, sent_kurve:2, sent_kredit:2, sent_hafen:1, sent_putcall:2, sent_breite:1, sent_aaii:1};
  const VDEC = {zinskurve:2, erstantraege:1, trend:0, cape:1};
  const SIGN_W = new Set(['trend','zinskurve','nfci','ebp','baugenehmigungen']);
  const SIGN_Z = new Set(['hy_spread','sahm','erstantraege','nfci','cape','cli','sent_momentum','sent_hafen','sent_breite','sent_aaii']);
  const SIGN_V = new Set(['erstantraege','zinskurve']);
  const NO_THRESH = new Set(['erstantraege']);
  const TXT = {gruen:'Grün', gelb:'Gelb', rot:'Rot'};
  const COL = {gruen:'var(--color-ok)', gelb:'var(--color-warn)', rot:'var(--color-bad)'};
  const SPAN = {'6M': 182, '1J': 365, '3J': 1096, '5J': 1826, '10J': 3653, 'MAX': null};
  const SPAN_TXT = {'6M': '6 Monate', '1J': '1 Jahr', '3J': '3 Jahre', '5J': '5 Jahre', '10J': '10 Jahre', 'MAX': 'gesamte Historie'};
  const nf = {};
  const num = (v, d, signed) => {
    if (v === null || v === undefined || v === '' || isNaN(+v)) return '—';
    nf[d] = nf[d] || new Intl.NumberFormat('de-DE', {minimumFractionDigits: d, maximumFractionDigits: d});
    return (signed && +v > 0 ? '+' : '') + nf[d].format(+v);
  };
  const dtf = new Intl.DateTimeFormat('de-DE', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'});
  const dts = new Intl.DateTimeFormat('de-DE', {month: 'short', year: '2-digit', timeZone: 'UTC'});
  const dty = new Intl.DateTimeFormat('de-DE', {year: 'numeric', timeZone: 'UTC'});
  const pd = (s) => new Date(String(s).slice(0, 10) + 'T00:00:00Z');
  const fdate = (s) => s ? dtf.format(pd(s)) : '—';
  const iso = (d) => d.toISOString().slice(0, 10);
  const where = (el) => (el.getAttribute('data-where') || '').replace(/^id=/, '');
  const tickFmt = (a, b) => ((b - a) / 864e5 > 4 * 365 ? dty : dts);

  // ---------- Zeitfilter ----------
  const segBtns = Array.from(document.querySelectorAll('.fw-seg-b'));
  const vonEl = document.querySelector('.fw-von'), bisEl = document.querySelector('.fw-bis');
  segBtns.forEach((b) => b.addEventListener('click', () => dash.setParams({zeitraum: b.dataset.z, von: null, bis: null})));
  const takeDate = (el, key) => el.addEventListener('change', () => {
    if (el.value && el.validity.valid) dash.setParams({[key]: el.value});
  });
  takeDate(vonEl, 'von'); takeDate(bisEl, 'bis');
  const showDates = () => {
    const p = dash.params();
    if (vonEl !== document.activeElement) vonEl.value = p.von || '';
    if (bisEl !== document.activeElement) bisEl.value = p.bis || '';
  };
  vonEl.addEventListener('blur', showDates); bisEl.addEventListener('blur', showDates);
  document.querySelector('.fw-reset').addEventListener('click', () => dash.resetParams());

  function range(latest) {
    const p = dash.params();
    const z = SPAN.hasOwnProperty(p.zeitraum) ? p.zeitraum : '3J';
    const end = p.bis ? pd(p.bis) : latest;
    let start = p.von ? pd(p.von) : (SPAN[z] ? new Date(end.getTime() - SPAN[z] * 864e5) : null);
    segBtns.forEach((b) => b.setAttribute('aria-pressed', String(!p.von && !p.bis && b.dataset.z === z)));
    const t = document.getElementById('zeitraum-text');
    t.textContent = (p.von || p.bis) ? (start ? dtf.format(start) : 'Beginn') + ' – ' + dtf.format(end) : SPAN_TXT[z];
    return {start, end};
  }
  const inRange = (pts, R) => pts.filter((q) => (!R.start || q.d >= R.start) && q.d <= R.end);

  // ---------- Formatierung und Füllen ----------
  function fmtInd(field, id, r) {
    if (field === 'wert') return num(r.wert, DEC[id] ?? 0, SIGN_W.has(id));
    if (field === 'zusatz') return num(r.zusatz, ZDEC[id] ?? 2, SIGN_Z.has(id));
    if (field === 'vergleich') return num(r.vergleich, VDEC[id] ?? 2, SIGN_V.has(id));
    if (field === 'stand') return fdate(r.stand);
    const v = r[field];
    return v === null || v === undefined ? '' : String(v);
  }
  function fmtAmp(field, id, r) {
    if (field === 'stand') return fdate(r.stand);
    if (field === 'score') return num(r.score, 0, false);
    if (field === 'rot' || field === 'gelb' || field === 'anzahl') return num(r[field], 0, false);
    const v = r[field];
    return v === null || v === undefined ? '' : String(v);
  }
  function fmtBew(field, id, r) {
    if (['p10_warn','p10_sonst'].includes(field)) return num(r[field], 0, false);
    if (field === 'lift10') return num(r[field], 1, false);
    if (['baer_vorher','baer_n','rez_vorher','rez_n','fehlalarme','phasen'].includes(field)) return num(r[field], 0, false);
    const v = r[field];
    return v === null || v === undefined ? '' : String(v);
  }
  function fill(ds, rows, fmt) {
    const by = new Map(rows.map((r) => [r.id, r]));
    document.querySelectorAll('.fw [data-source="' + ds + '"][data-field]').forEach((el) => {
      const r = by.get(where(el));
      el.classList.remove('dash-skeleton');
      el.textContent = r ? fmt(el.getAttribute('data-field'), r.id, r) : '—';
    });
    return by;
  }
  function placeholder(ds, failed) {
    document.querySelectorAll('.fw [data-source="' + ds + '"][data-field]').forEach((el) => {
      el.textContent = '—';
      if (failed) el.classList.remove('dash-skeleton');
    });
  }
  function msgBox(el, cls, text) {
    el.replaceChildren();
    const d = document.createElement('div'); d.className = cls; d.textContent = text; el.appendChild(d);
  }
  const failBox = (el) => msgBox(el, 'fw-fail', 'Failed to load');
  function chip(el, status) {
    el.classList.remove('is-gruen', 'is-gelb', 'is-rot');
    if (status) el.classList.add('is-' + status);
  }

  // ---------- Tooltip ----------
  function tipFor(box) {
    let t = box.querySelector(':scope > .fw-tip');
    if (!t) { t = document.createElement('div'); t.className = 'fw-tip'; box.appendChild(t); }
    return t;
  }
  function placeTip(box, tip, x, y) {
    const bw = box.clientWidth, tw = tip.offsetWidth, th = tip.offsetHeight;
    let left = x + 12; if (left + tw > bw) left = Math.max(0, x - tw - 12);
    let top = y - th - 8; if (top < 0) top = y + 12;
    tip.style.left = left + 'px'; tip.style.top = top + 'px'; tip.style.opacity = 1;
  }
  function tipLines(tip, head, lines) {
    tip.replaceChildren();
    const h = document.createElement('div'); h.className = 'fw-tip-d'; h.textContent = head; tip.appendChild(h);
    lines.forEach((l) => { const d = document.createElement('div'); d.textContent = l; tip.appendChild(d); });
  }

  // ---------- Linien (eine oder mehrere Reihen) mit Schwellen, Hover, Endpunkt ----------
  function lines(box, series, opts) {
    box.replaceChildren();
    const all = series.flatMap((s) => s.pts);
    if (!all.length) { msgBox(box, 'fw-none', 'Keine Daten im gewählten Zeitraum'); return; }
    const W = Math.max(160, box.clientWidth), H = opts.h || 72;
    const m = {t: 6, r: 8, b: 16, l: 8};
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const xd = d3.extent(all, (p) => p.d);
    if (+xd[0] === +xd[1]) xd[0] = new Date(+xd[0] - 864e5);
    const x = d3.scaleUtc(xd, [m.l, W - m.r]);
    const ys = all.map((p) => p.v).concat((opts.refs || []).map((r) => r.v));
    const ext = d3.extent(ys); const pad = (ext[1] - ext[0]) * 0.08 || 1;
    const y = d3.scaleLinear([ext[0] - pad, ext[1] + pad], [H - m.b, m.t]);
    (opts.refs || []).forEach((r) => {
      svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(r.v)).attr('y2', y(r.v))
        .attr('stroke', r.c).attr('stroke-width', 1).attr('stroke-dasharray', '3 3').attr('opacity', .9);
    });
    series.forEach((s) => {
      if (!s.pts.length) return;
      svg.append('path').datum(s.pts).attr('fill', 'none').attr('stroke', s.color || 'var(--color-fg)')
        .attr('stroke-width', 2).attr('stroke-linejoin', 'round').attr('stroke-linecap', 'round')
        .attr('d', d3.line().x((p) => x(p.d)).y((p) => y(p.v)));
      const last = s.pts[s.pts.length - 1];
      svg.append('circle').attr('cx', x(last.d)).attr('cy', y(last.v)).attr('r', 4).attr('fill', s.dot || s.color || 'var(--color-fg)')
        .attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
    });
    const tf = tickFmt(xd[0], xd[1]);
    const lab = (t, xx, anchor) => svg.append('text').attr('x', xx).attr('y', H - 3).attr('text-anchor', anchor)
      .attr('fill', 'var(--color-fg-muted)').style('font-size', '11px').text(t);
    lab(tf.format(xd[0]), m.l, 'start'); lab(tf.format(xd[1]), W - m.r, 'end');
    const hov = series.map((s) => svg.append('circle').attr('r', 4).attr('fill', s.color || 'var(--color-fg)').attr('stroke', 'var(--color-panel)').attr('stroke-width', 2).style('opacity', 0));
    const tip = tipFor(box);
    const bis = d3.bisector((p) => p.d).center;
    svg.append('rect').attr('x', 0).attr('y', 0).attr('width', W).attr('height', H).attr('fill', 'transparent')
      .on('pointermove', (ev) => {
        const [mx] = d3.pointer(ev); const xv = x.invert(mx);
        const out = []; let xd0 = null, ytop = H;
        series.forEach((s, i) => {
          if (!s.pts.length) return;
          const p = s.pts[bis(s.pts, xv)];
          hov[i].attr('cx', x(p.d)).attr('cy', y(p.v)).style('opacity', 1);
          out.push(s.label + ': ' + s.fmt(p.v)); xd0 = xd0 || p.d; ytop = Math.min(ytop, y(p.v));
        });
        if (!xd0) return;
        tipLines(tip, dtf.format(xd0), out);
        const sc = box.clientWidth / W; placeTip(box, tip, x(xd0) * sc, ytop);
      })
      .on('pointerleave', () => { hov.forEach((h) => h.style('opacity', 0)); tip.style.opacity = 0; });
  }

  // ---------- Balken 0-100 mit Zonen ----------
  const ZONES = [[0,25],[25,45],[45,55],[55,75],[75,100]];
  function bar(box, val, opts) {
    box.replaceChildren();
    const W = Math.max(160, box.clientWidth), H = opts.h || 22, bh = opts.bh || 8;
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const x = d3.scaleLinear([0, 100], [5, W - 5]);
    const yb = opts.labels ? 4 : (H - bh) / 2;
    ZONES.forEach(([a, b], i) => {
      svg.append('rect').attr('x', x(a) + (i ? 1 : 0)).attr('y', yb).attr('width', Math.max(0, x(b) - x(a) - (i ? 2 : 0))).attr('height', bh)
        .attr('rx', 3).attr('fill', i === 0 || i === 4 ? 'var(--cds-chart-muted)' : 'var(--cds-chart-grid)');
    });
    if (opts.labels) {
      [['Angst', 5, 'start'], ['Neutral', x(50), 'middle'], ['Gier', W - 5, 'end']].forEach(([t, xx, a]) =>
        svg.append('text').attr('x', xx).attr('y', H - 2).attr('text-anchor', a).attr('fill', 'var(--color-fg-muted)').style('font-size', '11px').text(t));
    }
    if (val === null || val === undefined || isNaN(+val)) return;
    const c = +val > 75 ? COL.rot : (+val > 55 || +val < 25) ? COL.gelb : COL.gruen;
    svg.append('rect').attr('x', x(+val) - 3).attr('y', yb - 4).attr('width', 6).attr('height', bh + 8).attr('rx', 3)
      .attr('fill', c).attr('stroke', 'var(--color-panel)').attr('stroke-width', 2);
  }

  // ---------- Bewährung: Rückgangsrisiko mit und ohne Warnung ----------
  function rateBars(box, r) {
    box.replaceChildren();
    if (!r || r.p10_warn === null || r.p10_warn === undefined) { box.style.display = 'none'; return; }
    box.style.display = '';
    const W = Math.max(160, box.clientWidth), H = 44, bh = 12;
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const meas = svg.append('text').style('font-size', '11px').text('ohne Warnung'); const lw = meas.node().getComputedTextLength() + 8; meas.remove();
    const x = d3.scaleLinear([0, 100], [lw, W - 40]);
    [['mit Warnung', +r.p10_warn, r.lift10 >= 1.5 ? 'var(--color-bad)' : 'var(--color-fg)'], ['ohne Warnung', +r.p10_sonst, 'var(--cds-chart-muted)']].forEach(([t, v, c], i) => {
      const yy = 4 + i * (bh + 8);
      svg.append('text').attr('x', 0).attr('y', yy + bh - 2).attr('fill', 'var(--color-fg-muted)').style('font-size', '11px').text(t);
      svg.append('rect').attr('x', x(0)).attr('y', yy).attr('width', W - 40 - lw).attr('height', bh).attr('rx', 4).attr('fill', 'var(--cds-chart-grid)');
      svg.append('rect').attr('x', x(0)).attr('y', yy).attr('width', Math.max(2, x(v) - x(0))).attr('height', bh).attr('rx', 4).attr('fill', c);
      svg.append('text').attr('x', x(v) + 6).attr('y', yy + bh - 2).attr('fill', 'var(--color-fg)').style('font-size', '11px').text(num(v, 0) + ' %');
    });
  }

  // ---------- Ampel-Verlauf ----------
  function verlauf(box, av, sp) {
    box.replaceChildren();
    if (!av.length) { msgBox(box, 'fw-none', 'Für diesen Zeitraum gibt es noch keinen Ampel-Verlauf (ab Ende 2017)'); return; }
    const W = Math.max(300, box.clientWidth);
    const rowsDef = [['gesamt','Gesamt'],['stabilitaet','Stabilität'],['ueberhitzung','Überhitzung'],['sentiment','Stimmung']];
    const svg = d3.select(box).append('svg').attr('width', '100%');
    const meas = svg.append('text').style('font-size', '12px');
    const lw = d3.max(rowsDef, ([, t]) => { meas.text(t); return meas.node().getComputedTextLength(); });
    meas.text(num(d3.max(sp, (p) => p.v) || 0, 0)); const nw = meas.node().getComputedTextLength(); meas.remove();
    const m = {t: 10, r: 8, l: Math.ceil(Math.max(lw, nw)) + 10, b: 20};
    const lineH = 130, rowH = 16, gap = 4, H = m.t + lineH + 12 + rowsDef.length * (rowH + gap) + m.b;
    svg.attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const dates = av.map((r) => pd(r.datum));
    const x0 = dates[0], x1 = d3.utcDay.offset(dates[dates.length - 1], 7);
    const x = d3.scaleUtc([x0, x1], [m.l, W - m.r]);
    const spv = sp.filter((p) => p.d >= x0 && p.d <= x1);
    if (spv.length > 1) {
      const y = d3.scaleLinear(d3.extent(spv, (p) => p.v), [m.t + lineH, m.t]).nice(3);
      y.ticks(3).forEach((t) => {
        svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(t)).attr('y2', y(t)).attr('stroke', 'var(--cds-chart-grid)');
        svg.append('text').attr('x', m.l - 6).attr('y', y(t) + 4).attr('text-anchor', 'end').attr('fill', 'var(--color-fg-muted)').style('font-size', '11px').text(num(t, 0));
      });
      svg.append('path').datum(spv).attr('fill', 'none').attr('stroke', 'var(--color-fg)').attr('stroke-width', 2)
        .attr('stroke-linejoin', 'round').attr('stroke-linecap', 'round').attr('d', d3.line().x((p) => x(p.d)).y((p) => y(p.v)));
    }
    const top0 = m.t + lineH + 12;
    const gapPx = (W - m.l - m.r) / av.length > 4 ? 1 : 0;
    rowsDef.forEach(([k, t], i) => {
      const yy = top0 + i * (rowH + gap);
      svg.append('text').attr('x', m.l - 6).attr('y', yy + rowH - 4).attr('text-anchor', 'end').attr('fill', 'var(--color-fg-muted)').style('font-size', '12px').text(t);
      svg.append('g').selectAll('rect').data(av).join('rect')
        .attr('x', (r) => x(pd(r.datum))).attr('y', yy)
        .attr('width', (r) => Math.max(1, x(d3.utcDay.offset(pd(r.datum), 7)) - x(pd(r.datum)) - gapPx))
        .attr('height', rowH).attr('fill', (r) => COL[r[k]] || 'var(--cds-chart-muted)').attr('opacity', k === 'gesamt' ? 1 : .8);
    });
    const yr = top0 + rowsDef.length * (rowH + gap) + 12;
    const tf = tickFmt(x0, x1);
    x.ticks(W < 500 ? 4 : 8).forEach((t) => svg.append('text').attr('x', x(t)).attr('y', yr + 2).attr('text-anchor', 'middle')
      .attr('fill', 'var(--color-fg-muted)').style('font-size', '11px').text(tf.format(t)));
    const rule = svg.append('line').attr('y1', m.t).attr('y2', top0 + rowsDef.length * (rowH + gap) - gap).attr('stroke', 'var(--cds-chart-axis)').style('opacity', 0);
    const tip = tipFor(box);
    const bisect = d3.bisector((d) => d).right;
    svg.append('rect').attr('x', m.l).attr('y', 0).attr('width', W - m.l - m.r).attr('height', H).attr('fill', 'transparent')
      .on('pointermove', (ev) => {
        const [mx] = d3.pointer(ev); let i = bisect(dates, x.invert(mx)) - 1; i = Math.max(0, Math.min(av.length - 1, i));
        const r = av[i], d = dates[i];
        const sv = spv.filter((p) => p.d <= d).pop();
        rule.attr('x1', x(d)).attr('x2', x(d)).style('opacity', 1);
        const lines = ['S&P 500: ' + (sv ? num(sv.v, 0) : '—'), 'Gesamt: ' + TXT[r.gesamt],
          'Stabilität: ' + TXT[r.stabilitaet] + (r.n_stab && r.n_stab < 6 ? ' (' + r.n_stab + ' Indikatoren)' : ''),
          'Überhitzung: ' + TXT[r.ueberhitzung], 'Stimmung: ' + TXT[r.sentiment] + ' (' + num(r.sentiment_index, 0) + ')'];
        tipLines(tip, 'Woche bis ' + dtf.format(d), lines);
        const sc = box.clientWidth / W; placeTip(box, tip, x(d) * sc, 40);
      })
      .on('pointerleave', () => { rule.style('opacity', 0); tip.style.opacity = 0; });
  }


  // ---------- Korrekturrisiko ----------
  const pctFmt = (v) => num(v, (+v < 10 ? 1 : 0), false);
  function fmtRisk(field, id, r) {
    const v = r[field];
    if (['wert','basis','p10','p20','oos_prognose10','oos_eintritt10','oos_prognose20','oos_eintritt20'].includes(field)) return pctFmt(v);
    if (['p_ueb','p_nicht'].includes(field)) return num(v, 0, false);
    if (field === 'auc') return num(v, 2, false);
    if (field === 'bss') return num(v, 0, false);
    if (['n','n_zustand','n_test','n_ueb','n_nicht'].includes(field)) return num(v, 0, false);
    return v === null || v === undefined ? '' : String(v);
  }
  function riskBars(box, rows) {
    box.replaceChildren();
    const zs = ['z0','z1','z2','z3'].map((k) => rows.find((r) => r.id === k)).filter(Boolean);
    if (!zs.length) return;
    const W = Math.max(260, box.clientWidth), H = 150, m = {t: 18, r: 6, b: 34, l: 6};
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const x = d3.scaleBand(zs.map((z) => z.id), [m.l, W - m.r]).paddingInner(0.3).paddingOuter(0.1);
    const ymax = Math.max(50, d3.max(zs, (z) => +z.p10) * 1.15);
    const y = d3.scaleLinear([0, ymax], [H - m.b, m.t]);
    const bw = Math.min(32, (x.bandwidth() - 4) / 2);
    const tip = tipFor(box);
    zs.forEach((z) => {
      const x0 = x(z.id) + x.bandwidth() / 2 - bw - 2;
      [['p10', dash.colors[0], 0], ['p20', dash.colors[1], 1]].forEach(([k, c, i]) => {
        const v = +z[k] || 0, xx = x0 + i * (bw + 4);
        svg.append('rect').attr('x', xx).attr('y', y(v)).attr('width', bw).attr('height', Math.max(1, y(0) - y(v)))
          .attr('rx', 4).style('fill', c).attr('opacity', z.aktuell ? 1 : 0.35);
        svg.append('text').attr('x', xx + bw / 2).attr('y', y(v) - 4).attr('text-anchor', 'middle').attr('fill', 'var(--color-fg)')
          .style('font-size', '11px').style('font-variant-numeric', 'tabular-nums').text(pctFmt(v));
      });
      svg.append('text').attr('x', x(z.id) + x.bandwidth() / 2).attr('y', H - m.b + 15).attr('text-anchor', 'middle')
        .attr('fill', z.aktuell ? 'var(--color-fg)' : 'var(--color-fg-muted)').style('font-size', '12px')
        .style('font-weight', z.aktuell ? '600' : '400').text(z.name);
      svg.append('text').attr('x', x(z.id) + x.bandwidth() / 2).attr('y', H - m.b + 29).attr('text-anchor', 'middle')
        .attr('fill', 'var(--color-fg-muted)').style('font-size', '11px').text(z.aktuell ? 'jetzt' : num(z.n, 0) + ' Mon.');
      svg.append('rect').attr('x', x(z.id)).attr('y', 0).attr('width', x.bandwidth()).attr('height', H).attr('fill', 'transparent')
        .on('pointermove', () => {
          tipLines(tip, z.name + ' · ' + num(z.n, 0) + ' Monate seit 1973', ['Rückgang ≥ 10 %: ' + pctFmt(z.p10) + ' %', 'Rückgang ≥ 20 %: ' + pctFmt(z.p20) + ' %']);
          const sc = box.clientWidth / W; placeTip(box, tip, (x(z.id) + x.bandwidth() / 2) * sc, y(+z.p10));
        })
        .on('pointerleave', () => { tip.style.opacity = 0; });
    });
    svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(0)).attr('y2', y(0)).attr('stroke', 'var(--cds-chart-axis)');
  }
  function riskTable(rows) {
    const tb = document.querySelector('#risk-table tbody');
    tb.replaceChildren();
    ['z0','z1','z2','z3'].map((k) => rows.find((r) => r.id === k)).filter(Boolean).forEach((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.id;
      [['name', r.name], ['n', num(r.n, 0)], ['oos_prognose10', pctFmt(r.oos_prognose10)], ['oos_eintritt10', pctFmt(r.oos_eintritt10)],
       ['oos_prognose20', pctFmt(r.oos_prognose20)], ['oos_eintritt20', pctFmt(r.oos_eintritt20)]].forEach(([, t]) => {
        const td = document.createElement('td'); td.textContent = t; tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
  }
  function riskHistory(box, rows) {
    box.replaceChildren();
    if (!rows.length) { msgBox(box, 'fw-none', 'Keine Daten im gewählten Zeitraum'); return; }
    const W = Math.max(280, box.clientWidth), m = {t: 8, r: 8, b: 20, l: 34}, lineH = 130, stripH = 12, H = m.t + lineH + 10 + stripH + m.b;
    const svg = d3.select(box).append('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H);
    const d = rows.map((r) => ({d: pd(r.datum), p10: +r.p10, p20: +r.p20, e: r.eintritt10, b: +r.basis10}));
    const x0 = d[0].d, x1 = d3.utcMonth.offset(d[d.length - 1].d, 1);
    const x = d3.scaleUtc([x0, x1], [m.l, W - m.r]);
    const y = d3.scaleLinear([0, Math.max(50, d3.max(d, (q) => q.p10) * 1.1)], [m.t + lineH, m.t]).nice(4);
    y.ticks(4).forEach((t) => {
      svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(t)).attr('y2', y(t)).attr('stroke', 'var(--cds-chart-grid)');
      svg.append('text').attr('x', m.l - 6).attr('y', y(t) + 4).attr('text-anchor', 'end').attr('fill', 'var(--color-fg-muted)').style('font-size', '11px').text(num(t, 0) + ' %');
    });
    [['p20', dash.colors[1]], ['p10', dash.colors[0]]].forEach(([k, c]) => svg.append('path').datum(d).attr('fill', 'none').style('stroke', c)
      .attr('stroke-width', 2).attr('stroke-linejoin', 'round').attr('stroke-linecap', 'round').attr('d', d3.line().x((q) => x(q.d)).y((q) => y(q[k]))));
    const ys = m.t + lineH + 10;
    svg.append('g').selectAll('rect').data(d.filter((q) => q.e !== null && q.e !== undefined)).join('rect')
      .attr('x', (q) => x(q.d)).attr('y', ys).attr('width', (q) => Math.max(1, x(d3.utcMonth.offset(q.d, 1)) - x(q.d)))
      .attr('height', stripH).attr('fill', (q) => (q.e ? 'var(--color-bad)' : 'var(--cds-chart-grid)'));
    const tf = tickFmt(x0, x1);
    x.ticks(W < 500 ? 4 : 8).forEach((t) => svg.append('text').attr('x', x(t)).attr('y', H - 4).attr('text-anchor', 'middle')
      .attr('fill', 'var(--color-fg-muted)').style('font-size', '11px').text(tf.format(t)));
    const rule = svg.append('line').attr('y1', m.t).attr('y2', ys + stripH).attr('stroke', 'var(--cds-chart-axis)').style('opacity', 0);
    const tip = tipFor(box), bis = d3.bisector((q) => q.d).right;
    svg.append('rect').attr('x', m.l).attr('y', 0).attr('width', W - m.l - m.r).attr('height', H).attr('fill', 'transparent')
      .on('pointermove', (ev) => {
        const [mx] = d3.pointer(ev); let i = bis(d, x.invert(mx)) - 1; i = Math.max(0, Math.min(d.length - 1, i));
        const q = d[i];
        rule.attr('x1', x(q.d)).attr('x2', x(q.d)).style('opacity', 1);
        tipLines(tip, dts.format(q.d), ['Risiko ≥ 10 %: ' + pctFmt(q.p10) + ' %', 'Risiko ≥ 20 %: ' + pctFmt(q.p20) + ' %',
          'Durchschnitt damals: ' + pctFmt(q.b) + ' %', 'Rückgang folgte: ' + (q.e === null || q.e === undefined ? 'noch offen' : q.e ? 'ja' : 'nein')]);
        const sc = box.clientWidth / W; placeTip(box, tip, x(q.d) * sc, y(q.p10));
      })
      .on('pointerleave', () => { rule.style('opacity', 0); tip.style.opacity = 0; });
  }
  // ---------- Zeichnen ----------
  dash.onData(() => {
    showDates();
    const A = dash.data('ampel'), I = dash.data('indikatoren'), V = dash.data('verlauf'), AV = dash.data('ampel_verlauf');
    const BW = dash.data('bewertung'), SR = dash.data('sammelreihen');

    const light = document.getElementById('ampel-gesamt');
    if (A.status === 'ok') {
      const by = fill('ampel', A.data, fmtAmp);
      const g = by.get('gesamt');
      light.setAttribute('aria-label', 'Gesamtampel: ' + (g ? TXT[g.status] : '—'));
      light.querySelectorAll('.fw-lamp').forEach((l) => {
        const on = g && l.dataset.lamp === g.status;
        l.classList.toggle('is-on', !!on);
        l.style.background = on ? COL[l.dataset.lamp] : 'transparent';
      });
      ['stabilitaet','ueberhitzung','sentiment'].forEach((p) => {
        const r = by.get(p); const el = document.querySelector('#saeule-' + p + ' .fw-chip');
        if (el) chip(el, r && r.status);
      });
      const s = by.get('sentiment');
      bar(document.getElementById('gauge-sentiment'), s && s.score, {h: 40, bh: 10, labels: true});
    } else {
      placeholder('ampel', A.status === 'error');
      light.querySelectorAll('.fw-lamp').forEach((l) => { l.classList.remove('is-on'); l.style.background = 'transparent'; });
      const gb = document.getElementById('gauge-sentiment');
      if (A.status === 'error') failBox(gb); else gb.replaceChildren();
    }

    let iby = new Map();
    if (I.status === 'ok') {
      iby = fill('indikatoren', I.data, fmtInd);
      I.data.forEach((r) => {
        const c = document.querySelector('#ind-' + r.id + ' .fw-chip');
        if (c) chip(c, r.status);
        const cmp = document.querySelector('#ind-' + r.id + ' .fw-cmp');
        if (cmp) cmp.style.display = r.vergleich === null || r.vergleich === undefined ? 'none' : '';
      });
      SENT.forEach((id) => { const r = iby.get(id); const b = document.getElementById('bar-' + id); if (b) bar(b, r && r.wert, {}); });
    } else {
      placeholder('indikatoren', I.status === 'error');
      SENT.forEach((id) => { const b = document.getElementById('bar-' + id); if (b) { if (I.status === 'error') failBox(b); else b.replaceChildren(); } });
    }

    if (BW.status === 'ok') {
      const bby = fill('bewertung', BW.data, fmtBew);
      BW.data.forEach((r) => {
        const box = document.getElementById('rbar-' + r.id); if (box) rateBars(box, r);
        const card = document.getElementById('bew-' + r.id);
        if (card) {
          card.querySelectorAll('.fw-rate-stats .fw-sub').forEach((el) => { el.style.display = r.p10_warn === null || r.p10_warn === undefined ? 'none' : ''; });
          card.classList.toggle('is-top', r.id === 'gesamt_rot');
        }
      });
    } else {
      placeholder('bewertung', BW.status === 'error');
      document.querySelectorAll('.fw-rate-bars').forEach((b) => { if (BW.status === 'error') failBox(b); else b.replaceChildren(); });
    }

    const series = new Map();
    let latest = new Date();
    if (V.status === 'ok') {
      V.data.forEach((r) => {
        if (r.wert === null || r.wert === undefined) return;
        if (!series.has(r.id)) series.set(r.id, []);
        series.get(r.id).push({d: pd(r.datum), v: +r.wert});
      });
      series.forEach((a) => a.sort((p, q) => p.d - q.d));
      const sp = series.get('sp500'); if (sp && sp.length) latest = sp[sp.length - 1].d;
    }
    const R = range(latest);

    STAB.concat(UEB, ERG).forEach((id) => {
      const box = document.getElementById('spark-' + id);
      if (!box) return;
      if (V.status !== 'ok' || I.status !== 'ok') { if (V.status === 'error' || I.status === 'error') failBox(box); else box.replaceChildren(); return; }
      const r = iby.get(id) || {};
      const refs = NO_THRESH.has(id) ? [] : [{v: r.schwelle_gelb, c: 'var(--color-warn)'}, {v: r.schwelle_rot, c: 'var(--color-bad)'}]
        .filter((q) => q.v !== null && q.v !== undefined);
      lines(box, [{pts: inRange(series.get(id) || [], R), label: r.name || id, dot: COL[r.status],
        fmt: (v) => num(v, DEC[id] ?? 2, SIGN_W.has(id)) + (r.einheit ? ' ' + r.einheit : '')}], {refs});
    });
    const sbox = document.getElementById('spark-sentiment_index');
    if (V.status === 'ok') {
      lines(sbox, [{pts: inRange(series.get('sentiment_index') || [], R), label: 'Angst-und-Gier-Index', fmt: (v) => num(v, 0) + ' von 100'}],
        {h: 96, refs: [{v: 75, c: 'var(--color-bad)'}, {v: 25, c: 'var(--color-warn)'}]});
    } else if (V.status === 'error') failBox(sbox); else sbox.replaceChildren();

    const abox = document.getElementById('chart-aaii');
    document.getElementById('sw-bull').style.background = dash.colors[0];
    document.getElementById('sw-bear').style.background = dash.colors[1];
    if (SR.status === 'ok') {
      const aa = SR.data.filter((r) => r.reihe === 'aaii').map((r) => ({d: pd(r.datum), b: +r.wert1, e: +r.wert3})).sort((p, q) => p.d - q.d);
      const f1 = (v) => num(v, 1) + ' %';
      lines(abox, [
        {pts: inRange(aa.map((q) => ({d: q.d, v: q.b})), R), label: 'Bullen', color: dash.colors[0], fmt: f1},
        {pts: inRange(aa.map((q) => ({d: q.d, v: q.e})), R), label: 'Bären', color: dash.colors[1], fmt: f1},
      ], {h: 120, refs: []});
    } else if (SR.status === 'error') failBox(abox); else abox.replaceChildren();


    const RK = dash.data('risiko'), RV = dash.data('risiko_verlauf');
    ['sw-r10','sw-h10'].forEach((i) => { const e = document.getElementById(i); if (e) e.style.background = dash.colors[0]; });
    ['sw-r20','sw-h20'].forEach((i) => { const e = document.getElementById(i); if (e) e.style.background = dash.colors[1]; });
    const rbox = document.getElementById('risk-bars');
    if (RK.status === 'ok') {
      fill('risiko', RK.data, fmtRisk);
      riskBars(rbox, RK.data);
      riskTable(RK.data);
    } else {
      placeholder('risiko', RK.status === 'error');
      if (RK.status === 'error') failBox(rbox); else rbox.replaceChildren();
    }
    const hbox = document.getElementById('risk-history');
    if (RV.status === 'ok') {
      riskHistory(hbox, RV.data.filter((r) => (!R.start || pd(r.datum) >= R.start) && pd(r.datum) <= R.end));
    } else if (RV.status === 'error') failBox(hbox); else hbox.replaceChildren();
    const vbox = document.getElementById('verlauf-chart');
    if (AV.status === 'ok' && V.status === 'ok') {
      const av = AV.data.slice().sort((a, b) => (a.datum < b.datum ? -1 : 1))
        .filter((r) => (!R.start || pd(r.datum) >= R.start) && pd(r.datum) <= R.end);
      verlauf(vbox, av, series.get('sp500') || []);
    } else if (AV.status === 'error' || V.status === 'error') failBox(vbox); else vbox.replaceChildren();
  });

  const named = document.getElementById(location.hash.slice(1));
  if (named) setTimeout(() => { named.scrollIntoView(); dash.setLink(named.id); }, 400);
  document.querySelectorAll('.fw a[href^="#"]').forEach((a) => a.addEventListener('click', (ev) => {
    const el = document.getElementById(a.getAttribute('href').slice(1));
    if (el) { ev.preventDefault(); el.scrollIntoView({behavior: 'smooth'}); dash.setLink(el.id); }
  }));
})();
</script>"""

out = HTML + JS
open(sys.argv[1], "w", encoding="utf-8").write(out)
print(len(out.encode("utf-8")), "bytes")
