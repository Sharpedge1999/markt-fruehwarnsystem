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

## Geplante Aufgabe „Markt-Frühwarnsystem aktualisieren“ (alt, abgeschaltet seit 07.11.2026)

**Bis 07.11.2026:**

- Lief Mo–Sa 07:40 Uhr (Berlin).
- Rechnete mit einer eingebetteten Komplettversion des Skripts (Kopie der Logik aus
  `berechnung.py`, nicht automatisch geprüft) und lud das Ergebnis ins Dashboard.
- Daten lagen dabei nur als Dateien am Dashboard.
- Seit Gate 1 abgeschaltet, nicht gelöscht: Bei einem Problem im LIVE-Betrieb lässt sie sich wieder
  einschalten.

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
4. AAII-Werte liest die geplante Aufgabe „AAII erfassen (automatisch)“ donnerstags und freitags um
   19:40 Uhr (Prompt: [aaii_aufgabe.md](aaii_aufgabe.md)).
   - Sie legt neue Wochen als `aaii/eingang/<Woche>.json` auf den Branch `daten`; der nächste Tageslauf
     übernimmt sie (ADR 0003).
   - Jede Entscheidung steht in `aaii/protokoll/<Datum>.txt`.
   - Der Workflow „AAII erfassen“ bleibt als Rückfall für die Erfassung von Hand.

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
- **Gate 1 bestanden am 07.11.2026.**
  - 31.10.–05.11. waren alle Lauftage identisch.
  - Die Abweichungen vom 30.10. (Marktbreite, Abrufzeitpunkt) und 06./07.11. (fehlende AAII-Woche
    04.11.) sind erklärt.
  - Die AAII-Woche wurde nachgetragen; danach war die Lieferung mit dem Dashboard in allen 7
    Datensätzen identisch. Bericht: `vergleich/2026-11-07-nachpruefung.md` auf Branch `daten`.
  - Put-Call hatte keine Lücke.
  - Die alte Aufgabe ist seit 07.11.2026 abgeschaltet, aber nicht gelöscht, und bleibt als Rückfall
    bestehen.
  - Der LIVE-Prompt steht in [veroeffentlicher.md](veroeffentlicher.md); der Zeitplan der Aufgabe ist auf
    samstags 14:40 Uhr gestellt.
  - Den Prompt in der Aufgabe auszutauschen, hat der Sicherheitsfilter für automatisch freigegebene
    Aktionen am 07.11. abgelehnt. Die Umstellung braucht Heikos ausdrückliche Freigabe oder einen
    manuellen Austausch in den Einstellungen der Aufgabe. Bis dahin vergleicht die Aufgabe samstags
    nur, und das Dashboard bleibt auf dem Stand vom 07.11.
