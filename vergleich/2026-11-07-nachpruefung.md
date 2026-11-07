# Nachprüfung 2026-11-07 (Gate 1)

Geprüft am 07.11.2026 um 15:55 UTC von Claude mit `src/fruehwarn/lieferung.py` aus `main`: Dashboard (gerechnet 06:44 UTC von der alten Aufgabe) gegen die Lieferung von Lauf 17 (15:49 UTC).

Vor dem Lauf wurde die fehlende AAII-Woche 2026-11-04 (34,1 / 17,5 / 48,4 %) über den Workflow „AAII erfassen“ eingetragen (Lauf 42388031436). Quelle: aaii.com per WebFetch; die dort genannte Vorwoche 2026-10-28 stimmt mit dem gespeicherten Wert überein, der Spread −14,3 mit dem Dashboard.

Manifest: MANIFEST OK: Stichtag 2026-11-07, Lauf 17 (ok), erstellt 2026-11-07T15:49:12Z

**Ergebnis: identisch** – alle 7 Datensätze stimmen Zeile für Zeile überein.

| Kernwert | Dashboard | Lieferung |
|---|---|---|
| Stand | 2026-11-07 | 2026-11-07 |
| Gesamtampel | gelb | gelb |
| Stabilität | gruen | gruen |
| Überhitzung | rot | rot |
| Stimmung | 16.33 | 16.33 |
| Risiko ≥ 10 % | 12.61 | 12.61 |
| Risiko ≥ 20 % | 0.94 | 0.94 |

| Datensatz | Zeilen Dashboard | Zeilen Lieferung | doppelt | nur Dashboard | nur Lieferung | abweichende Felder |
|---|---|---|---|---|---|---|
| ampel | 4 | 4 | 0 / 0 | 0 | 0 | 0 |
| indikatoren | 20 | 20 | 0 / 0 | 0 | 0 | 0 |
| risiko | 7 | 7 | 0 / 0 | 0 | 0 | 0 |
| verlauf | 15812 | 15812 | 0 / 0 | 0 | 0 | 0 |
| ampel_verlauf | 467 | 467 | 0 / 0 | 0 | 0 | 0 |
| risiko_verlauf | 503 | 503 | 0 / 0 | 0 | 0 | 0 |
| sammelreihen | 6287 | 6287 | 0 / 0 | 0 | 0 | 0 |

## Gate 1: Auswertung 30.10.–07.11.2026

| Tag | Ergebnis | Erklärung |
|---|---|---|
| 30.10. | abweichend (Marktbreite) | Alpha Vantage liefert die laufende Woche je nach Abrufzeit mit anderem Datum: alte Aufgabe 06:40 UTC → 28.10., Actions 11:19 UTC → 29.10. Kein Rechenfehler. |
| 31.10. | identisch | |
| 02.11. | identisch | |
| 03.11. | identisch | |
| 04.11. | identisch | |
| 05.11. | identisch | |
| 06.11. | abweichend (AAII) | Woche 04.11. fehlte in der Datenbank: Die automatische AAII-Aufgabe hat am 05./06.11. keinen Workflow gestartet. |
| 07.11. | abweichend (AAII), nach Nachtrag identisch | siehe oben |

Ergebnis: 5 Lauftage in Folge identisch (31.10.–05.11.), alle Abweichungen erklärt. Gate 1 bestanden.
