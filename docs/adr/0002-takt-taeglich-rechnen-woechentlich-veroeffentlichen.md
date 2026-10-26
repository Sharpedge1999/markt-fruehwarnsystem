# ADR 0002: Täglich rechnen, wöchentlich veröffentlichen

- **Status:** angenommen, 26.10.2026 (Heiko, Variante A)
- **Ergänzt:** ADR 0001

## Kontext

Heiko will das Dashboard seltener aktualisieren: Die meisten Indikatoren ändern sich nicht täglich.
Gleichzeitig fiel am 26.10.2026 der erste geplante Lauf von GitHub Actions aus; GitHub startet
Zeitpläne nur nach bestem Bemühen.

Für das System gilt dabei:

- **Put-Call nur 16 Tage rückwirkend:** Der Code lädt die Cboe-Tageswerte nur für die letzten 16 Tage
  (`quellen.lade_cboe`). Ein wöchentlicher Lauf hätte damit höchstens einen Ausfall Puffer; danach
  gehen Werte endgültig verloren.
- **Ausfall-Kosten:** Ein ausgefallener täglicher Lauf kostet einen Tag Aktualität, ein
  wöchentlicher eine Woche.
- **Laufkosten:** Ein Lauf in GitHub Actions dauert rund 1,5 Minuten, ohne Sprachmodell. Täglich sind
  das etwa 40 Minuten im Monat.
- **Teuerster Teil:** Am teuersten und störanfälligsten ist die geplante Claude-Aufgabe, die
  veröffentlicht.

## Entscheidung

- **Rechnen:** GitHub Actions lädt, rechnet und liefert weiter täglich (Mo–Sa, 05:10 UTC). Datenbank,
  Tagesstände und Lieferung auf dem Branch `daten` bleiben täglich.
- **Veröffentlichen:** Der Veröffentlicher übernimmt die Lieferung ab dem LIVE-Betrieb einmal pro Woche
  ins Dashboard, samstags um 08:40 Uhr (Europe/Berlin). Dann sind die Wochenwerte enthalten:
  Erstanträge, NFCI, AAII-Eingabe vom Donnerstag und der Freitagsschluss.
- **Frische-Regel:** `lieferung.py pruefen` akzeptiert eine Lieferung, deren Stichtag höchstens 3 Tage
  vor heute liegt (bisher: genau heute). Ein ausgefallener Samstagslauf blockiert so nicht die ganze
  Woche; dann wird die Lieferung vom Donnerstag oder Freitag veröffentlicht.
- **Gate 1:** Bis Gate 1 vergleicht der Probelauf weiter täglich, damit Gate 1 nicht 5 Wochen dauert.

## Verworfene Alternativen

| Alternative | Grund |
|---|---|
| **B: Alles wöchentlich** | Ein ausgefallener Lauf kostet eine Woche, zwei kosten Put-Call-Werte endgültig. Das ginge nur nach einem Test, ob Cboe ältere Tagesdateien länger bereithält. |
| **Reserve-Zeitplan für Actions** | Bei täglichem Rechnen holt der nächste Lauf einen Ausfall ohnehin nach (Heiko, 26.10.2026). |

## Folgen

- **Anzeige:** Tagesreihen im Dashboard sind bis zu 6 Tage alt. Betroffen sind Zinskurve,
  Hochzins-Aufschlag, 200-Tage-Linie und 6 der 8 Stimmungsbausteine. Die Datenbank hat sie täglich.
- **Ausfall am Samstag:** Fällt der Samstagslauf von Actions aus, zeigt das Dashboard den Stand von
  Donnerstag oder Freitag.
- **Satellit:** Er kann täglich aus der Lieferung lesen, unabhängig vom Dashboard-Takt.
