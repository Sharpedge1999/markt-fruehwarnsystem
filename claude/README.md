# Anbindung an Claude

## Dashboard

- **Artifact:** <https://claude.ai/artifact/9kaDL1d7A4SgDVMaykZdCP> (Typ „Dashboard“, privat)
- **Seite:** `files/index.html` = `web/index.html` aus diesem Repo (erzeugt mit `web/build_page.py`)
- **Datensätze:** je ein JSON-Asset, verknüpft über die Dokumente `datasets/<id>` (Felder `source`, `updated`)

| Datensatz | Inhalt | Quelle im Repo |
|---|---|---|
| `ampel` | Gesamtampel und drei Säulen | `stand_ampel` |
| `indikatoren` | 20 Indikatoren mit Wert, Status, Regel, Bilanz | `stand_indikator` |
| `verlauf` | Verläufe aller Indikatoren und des S&P 500 | `verlauf` |
| `ampel_verlauf` | Ampel je Woche seit 2017 | `ampel_verlauf` |
| `sammelreihen` | Put-Call, AAII, RSP/SPY | `beobachtung` |
| `risiko` | Korrekturrisiko, Gütemaße, Kalibrierung | `stand_risiko` |
| `risiko_verlauf` | Risiko je Monat seit 1985 im Echtzeit-Test | `risiko_verlauf` |
| `bewertung` | Bewährungs-Rating (fest, nur bei neuem Rücktest) | `bewertung` |

`src/fruehwarn/export.py` erzeugt genau diese Dateien.

## Geplante Aufgabe „Markt-Frühwarnsystem aktualisieren“

**Heute:**

- Läuft Mo–Sa 07:40 Uhr (Berlin).
- Rechnet mit einer eingebetteten Komplettversion des Skripts (Kopie der Logik aus
  `berechnung.py`, nicht automatisch geprüft) und lädt das Ergebnis ins Dashboard.
- Daten liegen dabei nur als Dateien am Dashboard.

**Ziel (ADR 0001, [docs/adr/0001-neon-nur-fuer-actions.md](../docs/adr/0001-neon-nur-fuer-actions.md)):**

1. GitHub Actions rechnet, schreibt in die Datenbank und liefert die Dashboard-Datensätze samt
   Manifest auf den Branch `daten` (Ordner `dashboard/`).
2. Die geplante Aufgabe „Markt-Frühwarnsystem veröffentlichen“ liest diesen Branch.
   - Sie prüft das Manifest mit `src/fruehwarn/lieferung.py` aus `main`. Veröffentlicht wird nur eine
     Lieferung aus einem erfolgreichen Lauf mit stimmenden Prüfsummen, deren Stichtag höchstens
     3 Tage zurückliegt.
   - Takt (ADR 0002): Actions rechnet täglich, die Aufgabe veröffentlicht im LIVE-Betrieb wöchentlich,
     samstags um 14:40 Uhr.
   - Dann lädt sie die Dateien als Assets hoch und aktualisiert die `datasets/*`-Dokumente.
   - Sie rechnet nicht, liest keine fremden Webseiten und hat keinen Datenbankzugang.
   - Prompt: [veroeffentlicher.md](veroeffentlicher.md).
3. Damit gibt es nur noch eine Rechenlogik (dieses Repo) und eine Datenhaltung (PostgreSQL).
4. AAII-Werte kommen über den Workflow „AAII erfassen“. Gestartet wird er automatisch von der geplanten
   Aufgabe „AAII erfassen (automatisch)“, donnerstags und freitags um 19:40 Uhr (Prompt:
   [aaii_aufgabe.md](aaii_aufgabe.md)). Von Hand bleibt er als Rückfall möglich.

Ein direkter Zugriff der Claude-Aufgabe auf Neon ist verworfen: Port 5432 ist aus der Claude-Cloud
nicht erreichbar (getestet 25.10.2026), und jeder andere Weg bräuchte Zugangsdaten in der Aufgabe.

## Parallelbetrieb und Gate 1

- **Probelauf:** Seit 25.10.2026 läuft der Veröffentlicher im Modus PROBELAUF.
  - Täglich um 14:40 Uhr (bis 29.10.2026: 08:40 Uhr) vergleicht er das Dashboard (gefüllt von der alten Aufgabe um 07:40 Uhr)
    mit der Lieferung.
  - Den Bericht legt er auf dem Branch `daten` unter `vergleich/<Datum>.md` ab. Das Dashboard
    ändert er nicht.
- **Gate 1:** 5 Börsentage in Folge ohne Abweichung oder nur mit erklärten Abweichungen, etwa AAII
  zu unterschiedlichen Zeitpunkten erfasst. Danach:
  1. Fehlende Put-Call- und AAII-Werte aus dem Dashboard-Asset `sammelreihen` in die Datenbank
     übernehmen.
  2. Den Veröffentlicher auf LIVE umstellen, Zeitplan samstags 14:40 Uhr.
  3. Die alte Aufgabe abschalten.
