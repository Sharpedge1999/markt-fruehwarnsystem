# Einrichtung: Neon, GitHub Actions, Claude-Dashboard

## 1. Datenbank bei Neon

1. Registrieren auf <https://console.neon.tech/signup>. Login mit GitHub geht, der Free-Plan reicht.
   Der Bedarf liegt bei rund 25 MB plus wenigen MB pro Jahr.
2. Neues Projekt anlegen:
   - Name: `markt-fruehwarnsystem`
   - Region: **AWS Europe Central 1 (Frankfurt)**
   - Postgres: 16 oder neuer
   - Datenbank: `fruehwarn` (oder der Standard `neondb`)
3. Im Projekt **Connect** wählen und den Verbindungsstring `postgresql://…` kopieren.
   - Connection Pooling darf aktiv sein; der Code deaktiviert dafür Prepared Statements.
   - Der String enthält das Passwort der Eigentümerrolle (Vollzugriff). Er gehört nur in GitHub-Secrets
     bzw. die lokale `.env`, nie ins Repo oder in einen Chat.

## 2. GitHub-Secrets

Unter *Settings → Secrets and variables → Actions → New repository secret*:

| Name | Wert | Pflicht |
|---|---|---|
| `DATABASE_URL` | Verbindungsstring aus Schritt 1 | ja |
| `ALPHAVANTAGE_API_KEY` | kostenloser Schlüssel von <https://www.alphavantage.co/support/#api-key> | nein: ohne Schlüssel bleibt die Marktbreite auf dem letzten Stand |

## 3. Erster Lauf

*Actions → Tägliches Update → Run workflow*. Der Lauf:

1. legt das Schema an (`fruehwarn init-db`) und lädt die Startdaten aus `src/fruehwarn/seed/`: Put-Call
   ab 2006, AAII ab Mai 2026, RSP/SPY ab 2003 und das Bewährungs-Rating,
2. lädt alle Quellen, berechnet Ampel, Stimmung und Risiko und speichert den Tagesstand,
3. schreibt einen Bericht in die Zusammenfassung des Laufs (Quellen, veraltete Reihen).

Danach läuft der Workflow automatisch Montag bis Samstag um 05:10 UTC, also 06:10 Uhr MEZ bzw.
07:10 Uhr MESZ. Schlägt ein Lauf fehl, schickt GitHub eine E-Mail. Fällt nur eine Quelle aus, läuft
alles weiter mit dem letzten Stand. Der Lauf erscheint dann als „teilweise“ im Bericht.

Fehlt das Secret `DATABASE_URL`, überspringt der Workflow das Update mit einer Warnung.

## 4. Lesezugang für das Claude-Dashboard

Die geplante Claude-Aufgabe liest nur aus der Datenbank und trägt höchstens AAII-Werte ein. Dafür
gibt es eine eigene Rolle mit minimalen Rechten. Im Neon **SQL Editor** ausführen:

```sql
create role dashboard_leser with login password '<mindestens 20 zufällige Zeichen>';
```

- Die Rolle per SQL anlegen, nicht über die Rollen-Seite der Konsole: Dort angelegte Rollen werden
  Mitglied von `neon_superuser` und hätten damit weitgehende Rechte.
- Die Rechte setzt `fruehwarn init-db` bei jedem Lauf automatisch: Lesen auf allen Tabellen,
  Schreiben nur auf `eingabe`.
- Den Verbindungsstring dieser Rolle (Benutzer `dashboard_leser`, sonst wie oben) bekommt die
  Claude-Aufgabe. Siehe [claude/README.md](../claude/README.md).

> **Überholt durch ADR 0001 (25.10.2026):** Die Rolle `dashboard_leser` wird nicht angelegt. Nur
> GitHub Actions verbindet sich mit Neon; die Claude-Aufgabe liest die Datensätze aus dem Repo.
> Siehe [adr/0001-neon-nur-fuer-actions.md](adr/0001-neon-nur-fuer-actions.md).

## Lokal entwickeln

```bash
docker compose up -d
cp .env.example .env
pip install -r requirements.txt && pip install -e . --no-deps
fruehwarn init-db && fruehwarn lauf
```

Tests brauchen eine eigene, leere Datenbank. Sie wird bei jedem Lauf geleert:

```bash
createdb -h localhost -U fruehwarn fruehwarn_test
TEST_DATABASE_URL=postgresql://fruehwarn:fruehwarn@localhost:5432/fruehwarn_test pytest
```

Ohne `TEST_DATABASE_URL` laufen nur die Tests ohne Datenbank (Regeln und Regressionstest).
