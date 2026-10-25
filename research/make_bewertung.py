#!/usr/bin/env python3
"""Erzeugt bewertung.json: Rücktest-Kennzahlen (bewertung_backtest.json) + Urteil, Begründung und Studienlage.
Aufruf: python3 make_bewertung.py <bewertung_backtest.json> <ausgabe.json>"""
import json, sys

bt = json.load(open(sys.argv[1]))
BT = {r["id"]: r for r in bt["zeilen"]}
STERNE = {3: "★★★", 2: "★★☆", 1: "★☆☆", 0: "✗"}
URTEIL = {3: "Vertrauenswürdig", 2: "Bedingt", 1: "Nur Kontext", 0: "Verworfen"}


def de(x, d=0):
    if x is None:
        return "–"
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# id, Backtest-Schlüssel, Name, Gruppe, Ziel, Rang, Begründung (mit {Platzhaltern}), Studienlage
D = [
    ("gesamt_rot", "gesamt_rot", "Gesamtampel Rot (Nachbau seit 1973)", "Ampel als Ganzes", "Korrekturen und Rezessionen", 2,
     "Bester Wert im Test, aber ein eigener Nachbau ohne unabhängige Prüfung: Bei Rot folgte in {p10_warn} % der Monate binnen eines Jahres ein Rückgang von mindestens 10 % (sonst {p10_sonst} %). "
     "{baer_vorher} von {baer_n} großen Einbrüchen und {rez_vorher} von {rez_n} Rezessionen waren vorher angezeigt. Preis: Rot in {anteil_warnung} % aller Monate; Fehlalarme {fehlalarm_jahre}.",
     "Kein publizierter Test genau dieser Kombination. Die Logik – Bewertung zeigt die Fallhöhe, Stress den Zeitpunkt – folgt der Studienlage zu den Einzelindikatoren.",
     "Vereinfachter Nachbau: Stabilität mit Baa- statt Hochzins-Aufschlag und 10-Monats- statt 200-Tage-Linie; Überhitzung über CAPE oder Buffett-Indikator; ohne Stimmung."),
    ("saeule_stabilitaet", "saeule_stabilitaet", "Säule Stabilität (Nachbau seit 1973)", "Ampel als Ganzes", "Rezessionen", 2,
     "Zwei rote Stressindikatoren gleichzeitig: {rez_vorher} von {rez_n} Rezessionen seit 1973 vorher angezeigt, Rückgangsrisiko {lift10}-fach. Aktieneinbrüche kündigt die Säule allein seltener an ({baer_vorher} von {baer_n}), weil Märkte oft vor der Konjunktur fallen.",
     "Siehe Einzelindikatoren; die Kombination mehrerer unabhängiger Signale senkt Fehlalarme gegenüber einem Einzelsignal.",
     "Rot, wenn mindestens 2 von 6 Indikatoren rot sind (Baa-Aufschlag als Hochzins-Ersatz, 10-Monats-Linie)."),
    ("zinskurve", "zinskurve", "Zinskurve 10J–3M", "Stabilität", "Rezessionen", 3,
     "Bester Einzelindikator für Rezessionen: {rez_vorher} von {rez_n} seit 1953 angezeigt, nur zwei Fehlalarme ({fehlalarm_jahre}). Für Aktien ist der Zeitpunkt unscharf: Nach einer Inversion steigen Kurse oft noch Monate weiter, typischer Vorlauf vor dem Gipfel {vorlauf} Monate.",
     "{lit_zinskurve}",
     "Rot bei Monatsmittel unter 0. Mit Gelb für den Wiederanstieg nach einer Inversion steigt der Faktor auf {lift_plus}."),
    ("erstantraege", "erstantraege", "Erstanträge Arbeitslosenhilfe", "Stabilität", "Rezessionen", 2,
     "Im Test alle {rez_n} Rezessionen seit 1968 vorher angezeigt, Rückgangsrisiko {lift10}-fach. Aber {fehlalarme} Fehlalarme ({fehlalarm_jahre}), und die Fed Richmond zählt mit anderer Regel mehr Fehl- als Treffer – Streiks, Stürme oder Zuwanderung verzerren die Zahlen.",
     "{lit_erstantraege}", "{testregel}"),
    ("nfci", "nfci", "Finanzbedingungen (NFCI)", "Stabilität", "Finanzstress und Rezessionen", 2,
     "Im Test fielen alle {rez_n} Rezessionen seit 1971 in Phasen straffer Bedingungen, Rückgangsrisiko {lift10}-fach. Einschränkungen: Der Index wird rückwirkend neu berechnet (mit damaligen Daten deutlich schwächer) und war in den 1970er und 80er Jahren fast dauerhaft rot.",
     "{lit_nfci}", "{testregel}"),
    ("ebp", "ebp", "Excess Bond Premium (Fed)", "Ergänzend", "Rezessionen", 2,
     "Stärkstes Kreditsignal im Test: Rückgangsrisiko {lift10}-fach, {rez_vorher} von {rez_n} Rezessionen vorher. Kommt aber monatlich mit Verzug und meist gleichzeitig mit dem Abschwung; vor Aktieneinbrüchen warnte es nur {baer_vorher}-mal von {baer_n}.",
     "{lit_ebp}", "{testregel}"),
    ("margin", "margin", "Wertpapierkredite (Margin Debt)", "Überhitzung", "Korrekturen", 2,
     "Im Test der stärkste Korrektur-Indikator: Nach einem Kreditwachstum ab 40 % brachte der S&P 500 in den folgenden 12 Monaten im Schnitt {rendite_warn} % (sonst {rendite_sonst} %), keine Fehlalarme. Abzug, weil FINRA-Daten erst ab 1997 vorliegen und es kaum wissenschaftliche Studien gibt.",
     "{lit_margin}", "{testregel}"),
    ("hy_spread", "kredit", "Hochzins-Risikoaufschlag", "Stabilität", "Stress bestätigen", 1,
     "Bestätigt Stress, kündigt ihn selten an: Im Ersatztest mit Baa-Anleihen kaum Vorlauf (Faktor {lift10}), und Studien finden ausgeweitete Spreads eher nach als vor dem Aktiengipfel. Den Hochzins-Aufschlag selbst gibt es frei nur für drei Jahre.",
     "{lit_hy}", "Ersatztest: Baa-Unternehmensanleihen ggü. Staatsanleihen, Anstieg ≥ 0,5 Pp. über das 6-Monats-Tief."),
    ("trend", "trend", "S&P 500 ggü. 200-Tage-Linie", "Stabilität", "Tiefe Einbrüche begrenzen", 2,
     "Bestätigt Abschwünge, statt sie anzukündigen: Bei {baer_spaet} von {baer_n} Einbrüchen kam das Signal erst nach dem Gipfel. Nützlich ist es trotzdem – unter der Linie ist das Risiko weiterer Verluste {lift10}-fach und die Rendite niedriger.",
     "{lit_trend}", "Monatsbasis: Kurs mehr als 3 % unter dem 10-Monats-Durchschnitt (entspricht etwa der 200-Tage-Linie)."),
    ("buffett", "buffett", "Buffett-Indikator", "Überhitzung", "Langfristige Renditen", 1,
     "Im Test nur zwei Warnphasen (um 2000 und seit 2018), der Faktor {lift10} stammt fast allein aus dem Dotcom-Crash. Gut für die Fallhöhe über zehn Jahre, nicht für den Zeitpunkt.",
     "{lit_buffett}", "{testregel}"),
    ("sent_kurve", "vix_kurve", "Volatilitätskurve (VIX ÷ VIX3M)", "Stimmung", "Akuter Stress", 1,
     "Zeigt akute Panik zuverlässig an (Rückgangsrisiko {lift10}-fach), aber gleichzeitig mit dem Einbruch, nicht davor. Gut als Stressanzeige, ungeeignet als Frühwarnung.",
     "{lit_vix}", "{testregel}"),
    ("baugenehmigungen", "baugenehmigungen", "Baugenehmigungen", "Ergänzend", "Rezessionen", 2,
     "Wohnungsbau dreht früh: {rez_vorher} von {rez_n} Rezessionen seit 1960 vorher, Rückgangsrisiko {lift10}-fach, nur ein Fehlalarm ({fehlalarm_jahre}). Bisher nicht in der Ampel, guter Kandidat.",
     "{lit_permit}", "{testregel}"),
    ("sent_putcall", "putcall_hoch", "Put-Call-Ratio", "Stimmung", "Stimmung und Stress", 1,
     "Hohe Ratios (viel Absicherung) fielen im Test mit Rückgängen zusammen (Faktor {lift10}), niedrige Ratios waren kein Warnsignal (Faktor {lift_tief}). Als Angst-Anzeige brauchbar; die früher belegte Kontra-Wirkung hat seit den 1990ern nachgelassen.",
     "{lit_putcall}", "Cboe gesamt, 10-Tage-Schnitt über 1,05 (Angst); Gegenprobe unter 0,85 (Sorglosigkeit)."),
    ("cape", "cape", "Shiller-KGV (CAPE)", "Überhitzung", "Langfristige Renditen", 1,
     "Für den Zeitpunkt von Korrekturen fast wertlos (Faktor {lift10}): Über 30 lag das CAPE auch in langen Aufschwüngen, etwa 2019–2021 und seit Ende 2023. Für 10-Jahres-Renditen dagegen einer der besten bekannten Schätzer.",
     "{lit_cape}", "{testregel}"),
    ("sahm", "sahm", "Sahm-Regel", "Stabilität", "Rezessionsbeginn bestätigen", 1,
     "Für Aktien zu spät (Faktor {lift10}): Die Regel bestätigt eine begonnene Rezession, wenn die Kurse meist schon gefallen sind. Als Rezessionsbestätigung bleibt sie wertvoll; 2024 lieferte sie ihr erstes klares Fehlsignal.",
     "{lit_sahm}", "{testregel}"),
    ("sent_breite", "marktbreite", "Marktbreite (gleich- ggü. marktgewichtet)", "Stimmung", "Korrekturen", 1,
     "Ersatz für die nicht frei verfügbare Marktbreite. Schmale Märkte gingen zwar häufiger Rückgängen voraus (Faktor {lift10}), danach waren die Renditen im Schnitt aber höher – widersprüchlich und nur 22 Jahre Daten.",
     "{lit_breite}", "{testregel}"),
    ("cli", "cli", "OECD-Frühindikator (LEI-Ersatz)", "Ergänzend", "Rezessionen", 1,
     "Zeigt Abschwünge an ({rez_vorher} von {rez_n} Rezessionen), hilft aber nicht bei Aktien (Faktor {lift10}) und meldete {fehlalarme} Fehlalarme. Der Conference Board LEI selbst ist lizenziert und für automatische Abrufe gesperrt.",
     "{lit_lei}", "{testregel}"),
    ("sent_aaii", None, "AAII-Anlegerumfrage", "Stimmung", "Stimmung", 1,
     "Eigener Test nicht möglich, weil AAII die Historie für automatische Abrufe sperrt; die Werte werden seit Mai 2026 gesammelt. Studien zufolge ist nur extremer Pessimismus ein brauchbares Kontra-Signal, extremer Optimismus kaum.",
     "{lit_aaii}", "Bullen minus Bären, skaliert um den langfristigen Durchschnitt."),
    ("sentiment_index", None, "Angst-und-Gier-Index (gesamt)", "Stimmung", "Stimmung", 1,
     "Nicht validierbar, weil zentrale Bausteine erst seit wenigen Jahren frei verfügbar sind. Er beschreibt die Stimmung, ist aber kein geprüfter Prognoseindikator – deshalb zählen nur Extreme für die Ampel.",
     "{lit_fg}", "Mittelwert aus bis zu acht Bausteinen, je als Rang der letzten zwei Jahre."),
    ("zinskurve_2j", "zinskurve_2j", "Zinskurve 10J–2J", "Geprüft, nicht aufgenommen", "Rezessionen", 0,
     "Deutlich schwächer als die 10J–3M-Kurve (Faktor {lift10} statt {lift_3m}). Wird nur als Vergleichswert auf der Zinskurven-Karte gezeigt.",
     "{lit_zinskurve2}", "{testregel}"),
    ("vix_hoch", "vix_hoch", "VIX über 30", "Geprüft, nicht aufgenommen", "Korrekturen", 0,
     "Kein Warnsignal, sondern eher eine Kaufgelegenheit: Nach Panikphasen lag die 12-Monats-Rendite im Schnitt bei {rendite_warn} % (sonst {rendite_sonst} %).",
     "{lit_vix}", "{testregel}"),
    ("vix_tief", "vix_tief", "VIX unter 13 (Sorglosigkeit)", "Geprüft, nicht aufgenommen", "Korrekturen", 0,
     "Widerlegt: Ruhige Phasen mit niedrigem VIX waren im Test besonders sicher (Rückgangsrisiko {p10_warn} % statt {p10_sonst} %). Sorglosigkeit allein ist kein Crash-Signal.",
     "{lit_vix}", "{testregel}"),
    ("konsumklima", "konsumklima", "Konsumklima Uni Michigan", "Geprüft, nicht aufgenommen", "Rezessionen", 0,
     "Kaum Vorhersagekraft (Faktor {lift10}) und nur {rez_vorher} von {rez_n} Rezessionen vorher angezeigt – die Stimmung der Verbraucher folgt eher den Nachrichten.",
     "{lit_konsum}", "{testregel}"),
]


def build(lit):
    rows = []
    for i, (iid, key, name, gruppe, ziel, rang, begr, literatur, testregel) in enumerate(D):
        b = BT.get(key, {}) if key else {}
        ph = dict(b)
        for k in ("p10_warn", "p10_sonst", "anteil_warnung"):
            ph[k] = de(b.get(k), 0)
        for k in ("rendite_warn", "rendite_sonst"):
            v = b.get(k)
            ph[k] = ("+" if v is not None and v > 0 else "") + de(v, 0) if v is not None else "–"
        ph["lift10"] = de(b.get("lift10"), 1)
        ph["vorlauf"] = de(b.get("vorlauf_median"), 0)
        ph["fehlalarm_jahre"] = b.get("fehlalarm_jahre") or "keine"
        ph["lift_plus"] = de(BT.get("zinskurve_plus", {}).get("lift10"), 1)
        ph["lift_3m"] = de(BT.get("zinskurve", {}).get("lift10"), 1)
        ph["lift_tief"] = de(BT.get("putcall_tief", {}).get("lift10"), 1)
        ph["testregel"] = b.get("regel", "")
        ph.update(lit)
        fmt = lambda s: s.format(**ph)
        rows.append(dict(
            id=iid, name=name, gruppe=gruppe, ziel=ziel, rang=rang, reihenfolge=i,
            sterne_text=STERNE[rang], urteil=URTEIL[rang],
            begruendung=fmt(begr), literatur=fmt(literatur), testregel=fmt(testregel),
            ab=b.get("ab", "")[:4] if b else "",
            anteil_warnung=b.get("anteil_warnung"), p10_warn=b.get("p10_warn"), p10_sonst=b.get("p10_sonst"),
            lift10=b.get("lift10"), rendite_warn=b.get("rendite_warn"), rendite_sonst=b.get("rendite_sonst"),
            baer_vorher=b.get("baer_vorher"), baer_n=b.get("baer_n"), baer_spaet=b.get("baer_spaet"),
            rez_vorher=b.get("rez_vorher"), rez_n=b.get("rez_n"), vorlauf_median=b.get("vorlauf_median"),
            fehlalarme=b.get("fehlalarme"), phasen=b.get("phasen"), fehlalarm_jahre=b.get("fehlalarm_jahre"),
        ))
    return rows


if __name__ == "__main__":
    lit = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else {}
    rows = build(lit)
    json.dump(rows, open(sys.argv[2], "w"), ensure_ascii=False)
    for r in rows:
        print(r["sterne_text"], r["name"], "|", r["begruendung"][:110])
