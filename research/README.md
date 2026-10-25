# Research

Skripte, mit denen Regeln, Bewährungs-Rating und Risikomodell hergeleitet wurden. Sie laufen nicht
täglich, sondern nur bei bewussten Methodenänderungen.

| Datei | Zweck | Aufruf |
|---|---|---|
| `backtest.py` | Monatlicher Rücktest jedes Indikators gegen S&P-500-Einbrüche (ab 1871) und NBER-Rezessionen. Put-Call und RSP/SPY kommen aus der Datenbank | `DATABASE_URL=… python research/backtest.py research/ergebnisse` |
| `make_bewertung.py` | Verbindet Rücktest und Studienlage zum Rating (Sterne, Urteil, Begründung) | `python research/make_bewertung.py research/ergebnisse/bewertung_backtest.json research/ergebnisse/bewertung.json research/literatur.json` |
| `literatur.json` | Studienlage je Indikator | – |
| `modell.py` | Verworfener Prototyp: logistische Regression im Echtzeit-Test (Diagnose) | `python research/modell.py <ordner>` |
| `cboe_history.py` | Einmaliger Aufbau der Put-Call-Historie aus Cboe-Archiv und Tagesdateien. Steckt bereits in den Startdaten | `python research/cboe_history.py <ziel.json>` |

Neues Rating übernehmen:

```bash
fruehwarn bewertung research/ergebnisse/bewertung.json   # schreibt Tabelle bewertung
python web/build_page.py web/index.html research/ergebnisse/bewertung.json   # Seite neu erzeugen
```

Geprüft am 25.10.2026: `backtest.py` aus dem Repo, mit Daten aus der Datenbank, reproduziert
`ergebnisse/bewertung_backtest.json` exakt. `make_bewertung.py` reproduziert `ergebnisse/bewertung.json`
exakt.
