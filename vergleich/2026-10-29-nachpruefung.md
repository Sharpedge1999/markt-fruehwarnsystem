# Nachprüfung 29.10.2026: Vergleich mit der Lieferung desselben Tages

Die automatischen Berichte vom 27., 28. und 29.10. verglichen das Dashboard des Tages mit der Lieferung
des Vortags. Grund: GitHub hat das tägliche Update (geplant 05:10 UTC) erst zwischen 10:25 und 11:28 UTC
gestartet, der Probelauf lief aber schon um 07:40 UTC. Diese Nachprüfung vergleicht jeweils mit der
Lieferung desselben Stichtags (Commits auf diesem Branch).

## 29.10.2026 – vollständig

Dashboard: Stand der Aufgabe „Markt-Frühwarnsystem aktualisieren“, gerechnet 06:45 UTC.
Lieferung: Commit bf04f09, Lauf 8 (github-actions), gerechnet 11:28–11:29 UTC, alle Quellen ok.

**Ergebnis: identisch** – alle 7 Datensätze stimmen Zeile für Zeile überein.

| Kernwert | Dashboard | Lieferung |
|---|---|---|
| Stand | 2026-10-29 | 2026-10-29 |
| Gesamtampel | gelb | gelb |
| Stabilität | gruen | gruen |
| Überhitzung | rot | rot |
| Stimmung | 28.59 | 28.59 |
| Risiko ≥ 10 % | 12.66 | 12.66 |
| Risiko ≥ 20 % | 0.95 | 0.95 |

| Datensatz | Zeilen Dashboard | Zeilen Lieferung | doppelt | nur Dashboard | nur Lieferung | abweichende Felder |
|---|---|---|---|---|---|---|
| ampel | 4 | 4 | 0 / 0 | 0 | 0 | 0 |
| indikatoren | 20 | 20 | 0 / 0 | 0 | 0 | 0 |
| risiko | 7 | 7 | 0 / 0 | 0 | 0 | 0 |
| verlauf | 15805 | 15805 | 0 / 0 | 0 | 0 | 0 |
| ampel_verlauf | 466 | 466 | 0 / 0 | 0 | 0 | 0 |
| risiko_verlauf | 502 | 502 | 0 / 0 | 0 | 0 | 0 |
| sammelreihen | 6277 | 6277 | 0 / 0 | 0 | 0 | 0 |

## 27. und 28.10.2026 – Stichprobe

Das Dashboard bewahrt frühere Stände nicht auf. Geprüft wurden deshalb alle Werte, die der automatische
Bericht des Tages für das Dashboard ausweist, gegen die Lieferung desselben Stichtags (Commits 436ce77
und 423e77a): Zeilenzahlen aller 7 Datensätze, die 7 Kernwerte, alle ausgeschriebenen Feldabweichungen
und alle Schlüssel „nur im Dashboard“.

| Tag | Prüfpunkte | identisch | abweichend |
|---|---|---|---|
| 27.10.2026 | 50 | 50 | 0 |
| 28.10.2026 | 57 | 57 | 0 |

## Einordnung für Gate 1

- 27.10. und 28.10.: Abweichungen erklärt (Tagesversatz), Stichprobe ohne Befund.
- 29.10.: identisch.
- 26.10. zählt nicht (Entscheidung vom 26.10.).
- Stand: 3 von 5 Börsentagen. Gate 1 frühestens nach dem Bericht vom 02.11.2026.
