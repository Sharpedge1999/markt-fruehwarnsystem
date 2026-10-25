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
   Manifest ins Repo.
2. Die Claude-Aufgabe liest nur aus dem Repo und prüft das Manifest. Danach lädt sie die Dateien als
   Assets hoch und aktualisiert die `datasets/*`-Dokumente. Sie rechnet nicht und hat keinen
   Datenbankzugang.
3. Damit gibt es nur noch eine Rechenlogik (dieses Repo) und eine Datenhaltung (PostgreSQL).

Ein direkter Zugriff der Claude-Aufgabe auf Neon ist verworfen: Port 5432 ist aus der Claude-Cloud
nicht erreichbar (getestet 25.10.2026), und jeder andere Weg bräuchte Zugangsdaten in der Aufgabe.
