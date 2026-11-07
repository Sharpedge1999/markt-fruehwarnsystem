# Markt-Frühwarnsystem

Frühwarnindikatoren für Korrekturen am US-Aktienmarkt: täglich aktualisiert, als Ampel bewertet und als
**Korrekturrisiko in Prozent** zusammengefasst. Alle Rohdaten, Tagesstände und Verläufe liegen in
**PostgreSQL** (gehostet bei Neon); angezeigt wird das Ergebnis im Claude-Dashboard.

> Stand 25.10.2026 – Gesamtampel **gelb**: Bewertung auf Extremniveau, aber keine Stresssignale in
> Konjunktur und Kreditmarkt. Risiko eines Rückgangs ≥ 10 % binnen 12 Monaten: 13 % (Durchschnitt 21 %).

## So funktioniert es

```
 Quellen (FRED, Chicago Fed, Fed Board,     GitHub Actions, Mo–Sa 06:10 MEZ / 07:10 MESZ
 OECD, Cboe, FINRA, multpl, Alpha Vantage) ─────────────► fruehwarn lauf
                                                             │ 1. laden: Rohdaten → beobachtung
 AAII-Umfrage (bot-geschützt)                                │ 2. berechnen: Ampel, Stimmung, Risiko
 Claude-Aufgabe ──► Workflow „AAII erfassen“ ──► eingabe ────┤ 3. speichern: stand_*, Verläufe
                                                             ▼
                                                     PostgreSQL (Neon)
                                                             │ export (nur lesen)
                                                             ▼
                                        Claude-Dashboard „Markt-Frühwarnsystem“
```

- **Robust:** Fällt eine Quelle aus, wird mit dem letzten Stand aus der Datenbank weitergerechnet.
  Der Lauf wird als „teilweise“ protokolliert.
- **Nachvollziehbar:** Jeder Lauf steht in `lauf`. Jede Datenrevision einer Quelle landet in
  `beobachtung_revision`. Der Tagesstand jedes Indikators wird in `stand_*` festgehalten. So entsteht
  ab jetzt eine echte Echtzeit-Historie für spätere Rücktests.
- **Geprüft:** Der Regressionstest rechnet mit eingefrorenen Rohdaten. Er muss exakt den
  Dashboard-Stand vom 25.10.2026 ergeben. Der Rücktest aus `research/` reproduziert die Bewertung
  ebenfalls exakt.

## Inhalt

| Ordner | Zweck |
|---|---|
| `src/fruehwarn/quellen.py` | Abruf je Quelle (curl mit Standardkennung, keine Umgehung von Bot-Sperren) |
| `src/fruehwarn/berechnung.py` | Regeln für Indikatoren, Säulen, Gesamtampel, Angst-und-Gier-Index und Korrekturrisiko |
| `src/fruehwarn/db.py`, `sql/` | Schema, Migrationen, Startdaten (`seed/`), Lese- und Schreibzugriffe |
| `src/fruehwarn/export.py` | Dashboard-Datensätze als JSON. Eigenständig, damit die Claude-Aufgabe es direkt ausführen kann |
| `research/` | Rücktest, Bewährungs-Rating, verworfenes Regressionsmodell, Aufbau der Put-Call-Historie |
| `web/` | Dashboard-Seite (`build_page.py` → `index.html`) und lokale Vorschau |
| `claude/` | Wie das Claude-Dashboard und die geplante Aufgabe angebunden sind |
| `docs/` | Einrichtung (Neon, GitHub), Datenmodell, Methodik, Architekturentscheidungen (`adr/`) |
| `tests/` | Regeln, Regressionstest gegen den Dashboard-Stand, Datenbanktests |

## Schnellstart lokal

```bash
docker compose up -d                       # lokale PostgreSQL
cp .env.example .env                       # DATABASE_URL anpassen, falls nötig
pip install --require-hashes --no-deps -r requirements.lock && pip install --no-deps --no-build-isolation -e .
fruehwarn init-db                          # Schema + Startdaten (Put-Call ab 2006, AAII, RSP/SPY)
fruehwarn lauf                             # laden, berechnen, speichern (~1 Minute)
fruehwarn status                           # letzter Lauf, Quellen, veraltete Reihen
fruehwarn export --out web/daten && python web/preview.py   # Vorschau: web/vorschau.html öffnen
```

Betrieb mit Neon und GitHub Actions: siehe [docs/einrichtung.md](docs/einrichtung.md).

## Befehle

| Befehl | Wirkung |
|---|---|
| `fruehwarn init-db` | Schema anlegen bzw. migrieren, Startdaten laden (eine Leserolle wird laut ADR 0001 nicht angelegt) |
| `fruehwarn lauf [--nur fred cboe] [--stichtag JJJJ-MM-TT]` | Tägliches Update |
| `fruehwarn laden` / `fruehwarn berechnen` | Die beiden Schritte einzeln |
| `fruehwarn export --out DIR` | Dashboard-Datensätze als JSON plus `manifest.json` (Lauf, Stichtag, Prüfsummen) |
| `fruehwarn aaii --datum … --bullisch … --neutral … --baerisch …` | AAII-Wochenwerte erfassen (geprüft: Mittwoch, Summe ≈ 100); von Hand über den Workflow „AAII erfassen“ |
| `fruehwarn aaii-eingang ORDNER --ergebnis DATEI` | AAII-Eingangsdateien der geplanten Aufgabe übernehmen (Tageslauf, ADR 0003) |
| `python3 src/fruehwarn/lieferung.py pruefen DIR` / `vergleichen ALT NEU` / `bericht ALT NEU ORDNER` | Lieferung prüfen, mit dem Dashboard vergleichen bzw. beides als Datei ablegen (nur Standardbibliothek) |
| `fruehwarn bewertung research/ergebnisse/bewertung.json` | Neues Bewährungs-Rating übernehmen |
| `fruehwarn status [--markdown] [--streng]` | Bericht über den letzten Lauf; mit `--streng` Exit 1 bei Problemen (macht den Workflow rot) |

## Indikatoren auf einen Blick

| Säule | Indikatoren |
|---|---|
| Stabilität | Zinskurve 10J–3M, Hochzins-Aufschlag, Sahm-Regel, Erstanträge, NFCI, S&P 500 ggü. 200-Tage-Linie |
| Überhitzung | Shiller-KGV, Buffett-Indikator, Margin Debt |
| Stimmung | Angst-und-Gier-Index aus Momentum, VIX, VIX-Kurve, Junk-Nachfrage, sichere Häfen, Put-Call, Marktbreite, AAII |
| Ergänzend | Excess Bond Premium, Baugenehmigungen, OECD-Frühindikator |
| Risiko | Häufigkeit von Rückgängen ≥ 10 % / ≥ 20 % je Anzahl roter Stressindikatoren seit 1973 |

Regeln, Rücktest und Grenzen: [docs/methodik.md](docs/methodik.md).

## Ausbaustufen (vorgemerkt)

- **Eigene Webseite statt bzw. neben dem Claude-Dashboard:** `web/preview.py` zeigt, dass die Seite
  auch ohne Claude läuft. Für den Betrieb würde GitHub Actions nach jedem Lauf exportieren und die
  Seite veröffentlichen. Bei privatem Repo geht das über GitHub Pro (Pages) oder einen freien Host
  wie Cloudflare Pages.
- **Stabilitätssäule nur aus bewährteren Indikatoren:** Im Rücktest besser (Faktor 2,7 statt 2,2),
  aber ein vorab angezeigter Einbruch weniger. Bisher nicht umgesetzt.
- **Signalquelle F im Projekt „Markt-Satellit“:** Ampel und Korrekturrisiko liegen in derselben
  Datenbank und können dort Hebel und Investitionsgrad steuern.

Kein Anlagerat: Das System zeigt historische Häufigkeiten, keine Vorhersage für den Einzelfall.
