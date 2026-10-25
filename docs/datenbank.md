# Datenmodell

PostgreSQL 16+. Das Schema steht in `src/fruehwarn/sql/` und wird über `fruehwarn init-db` versioniert
angewendet (Tabelle `schema_migration`).

## Rohdaten – Quelle der Wahrheit

| Tabelle | Inhalt | Schlüssel |
|---|---|---|
| `reihe` | Stammdaten je Zeitreihe: Quelle, Bezeichnung, Einheit, Frequenz, letzter Wert | `id`, z. B. `fred:T10Y3M` |
| `beobachtung` | Ein Wert je Reihe und Datum, rund 100.000 Zeilen | `reihe_id, datum` |
| `beobachtung_revision` | Jede Änderung oder Löschung eines gespeicherten Werts (per Trigger) | `id` |
| `eingabe` | Manuell oder von Claude erfasste Werte (AAII). Jeder Lauf übernimmt sie in `beobachtung` | `reihe_id, datum` |

Ladelogik (`db.beobachtungen_schreiben`):

- Quellen mit vollständiger Historie (FRED, multpl, FINRA, Fed, OECD, Alpha Vantage) ersetzen den
  gespeicherten Stand.
- Liefert ein Abruf weniger als 80 % der gespeicherten Werte, wird nichts gelöscht, nur ergänzt.
  Der Lauf vermerkt dann eine Warnung.
- Inkrementelle Quellen (Cboe-Tageswerte, AAII) ergänzen nur.
- Unveränderte Werte werden nicht neu geschrieben.

## Ergebnisse

| Tabelle | Inhalt |
|---|---|
| `lauf` | Protokoll je Lauf: Status `ok`, `teilweise` oder `fehler`, Quellenbericht, Zusammenfassung, Fehlertext |
| `stand_ampel`, `stand_indikator`, `stand_risiko` | Tagesstand je Stichtag als `jsonb`. Wichtige Felder (`status`, `wert`, `saeule`) als berechnete Spalten |
| `verlauf`, `ampel_verlauf`, `risiko_verlauf` | Abgeleitete Verläufe, bei jedem Lauf neu berechnet |
| `bewertung` | Bewährungs-Rating der Indikatoren aus `research/` |

Sichten: `aktueller_stand` (Indikatoren des letzten Stichtags), `datenstand` (letzter Wert und Anzahl je Reihe).

## Beispielabfragen

```sql
-- Wie hat sich die Ampel der Stabilitätsindikatoren in den letzten 30 Tagen entwickelt?
select stichtag, id, status, wert from stand_indikator
where saeule = 'stabilitaet' and stichtag > current_date - 30 order by stichtag, pos;

-- Korrekturrisiko je Tag
select stichtag, wert as p10 from stand_risiko where id = 'p10' order by stichtag;

-- Welche Werte hat FRED nachträglich revidiert?
select * from beobachtung_revision where reihe_id like 'fred:%' order by geaendert_am desc limit 50;

-- Letzte Läufe
select id, gestartet, status, ergebnis ->> 'gesamt' as ampel from lauf order by id desc limit 10;
```

## Rollen

| Rolle | Rechte | Verwendet von |
|---|---|---|
| Eigentümer (Neon-Standard) | alles | GitHub Actions (`DATABASE_URL`), lokale Entwicklung |
| `dashboard_leser` | Lesen auf allen Tabellen, Schreiben nur auf `eingabe` | Claude-Aufgabe |

## Skalierung

- Neon trennt Speicher und Rechenleistung. Beides wächst ohne Umbau mit; der Free-Plan reicht für
  dieses Projekt viele Jahre.
- Weitere Reihen, etwa für das Projekt „Markt-Satellit“, sind neue Zeilen in `reihe` und
  `beobachtung`. Das Schema muss dafür nicht geändert werden.
- Der Code nutzt nur Standard-PostgreSQL. Ein Wechsel zu Supabase, AWS RDS oder einem eigenen Server
  ist nur ein anderer Verbindungsstring.
