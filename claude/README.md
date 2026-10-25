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
- Rechnet mit einer eingebetteten Komplettversion des Skripts, logisch identisch mit
  `berechnung.py`, und lädt das Ergebnis ins Dashboard.
- Daten liegen dabei nur als Dateien am Dashboard.

**Ziel, sobald Neon und GitHub Actions laufen:**

1. GitHub Actions rechnet um 05:10 UTC und schreibt in die Datenbank.
2. Die Claude-Aufgabe (07:40 Uhr) verbindet sich mit der Rolle `dashboard_leser` und führt dann aus:
   - `export.py` → 8 JSON-Dateien → Upload als Assets → Batch-Update der `datasets/*`-Dokumente
   - holt die AAII-Werte der Woche per WebFetch und trägt sie in `eingabe` ein. Die Rolle darf nur
     dort schreiben; der nächste Actions-Lauf übernimmt die Werte.
3. Damit gibt es nur noch eine Rechenlogik (dieses Repo) und eine Datenhaltung (PostgreSQL).

Beim Umstellen zu prüfen: Erreicht die Cloud-Umgebung der Claude-Aufgabe Neon direkt über Port 5432?
Falls nicht, bekommt `export.py` einen zweiten Zugangsweg über Neons HTTP-Schnittstelle (Port 443).
