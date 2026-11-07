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
| `DATABASE_URL_ADMIN` | Verbindungsstring der Eigentümerrolle, nur für „Schema aktualisieren“ (Abschnitt 4) | nein: ohne gilt `DATABASE_URL` |
| `ALPHAVANTAGE_API_KEY` | kostenloser Schlüssel von <https://www.alphavantage.co/support/#api-key> | nein: ohne Schlüssel bleibt die Marktbreite auf dem letzten Stand |

## 3. Erster Lauf

*Actions → Tägliches Update → Run workflow*. Der Lauf:

1. legt das Schema an (`fruehwarn init-db`) und lädt die Startdaten aus `src/fruehwarn/seed/`: Put-Call
   ab 2006, AAII ab Mai 2026, RSP/SPY ab 2003 und das Bewährungs-Rating,
2. lädt alle Quellen, berechnet Ampel, Stimmung und Risiko und speichert den Tagesstand,
3. exportiert die Dashboard-Datensätze samt `manifest.json`, prüft sie mit
   `src/fruehwarn/lieferung.py` und liefert sie auf den Branch `daten` (Ordner `dashboard/`). Das
   Schreibrecht hat nur dieser letzte Schritt; geliefert wird nur aus `main`.
4. schreibt einen Bericht in die Zusammenfassung des Laufs (Quellen, veraltete Reihen).

Der Stichtag ist das Berliner Datum (`TZ=Europe/Berlin` im Workflow). Der Veröffentlicher übernimmt nur
eine Lieferung, deren Stichtag höchstens 3 Tage zurückliegt. Gerechnet wird täglich, ins Dashboard
veröffentlicht wird wöchentlich, samstags (ADR 0002).

Danach läuft der Workflow automatisch Montag bis Samstag um 05:10 UTC, also 06:10 Uhr MEZ bzw.
07:10 Uhr MESZ. Fällt eine Quelle aus, läuft alles weiter mit dem letzten Stand, und geliefert wird
trotzdem. GitHub schickt eine E-Mail, wenn ein Lauf fehlschlägt. Das gilt auch, wenn der abschließende
Schritt „Bericht und Prüfung“ (`fruehwarn status --streng`) ein Problem findet:

- der Lauf hat den Status „teilweise“,
- eine Reihe aus einer Pflichtquelle ist deutlich veraltet (Frist plus 25 %, z. B. Monatsreihen nach
  100 Tagen),
- ein Abruf war auffällig kurz.

Veraltete Werte aus optionalen Quellen (Marktbreite über Alpha Vantage, AAII) stehen nur im
Bericht und machen den Lauf nicht rot.

Fehlt das Secret `DATABASE_URL`, bricht der Workflow mit einem Fehler ab (und GitHub schickt eine E-Mail).

## AAII-Werte erfassen (wöchentlich)

Die AAII-Umfrage erscheint donnerstags auf <https://www.aaii.com/sentimentsurvey>.

**Automatisch (seit 30.10.2026, Übergabe per Datei seit 07.11.2026, ADR 0003):**

- Die geplante Claude-Aufgabe „AAII erfassen (automatisch)“ liest die Werte donnerstags und freitags um
  19:40 Uhr. `src/fruehwarn/aaii_auto.py` prüft sie gegen die Vorwoche.
- Bei neuen Werten legt die Aufgabe `aaii/eingang/<Woche>.json` auf den Branch `daten`. Jede
  Entscheidung steht in `aaii/protokoll/<Datum>.txt`, auch „VORHANDEN“ und Fehlschläge.
- Der nächste Tageslauf prüft die Datei wie das Formular und übernimmt sie (Schritt „AAII-Eingänge
  übernehmen“). Danach entfernt er sie; eine abgelehnte Datei verschiebt er nach `aaii/abgelehnt/`
  und wird rot.
- Details: [claude/aaii_aufgabe.md](../claude/aaii_aufgabe.md).

**Von Hand (Rückfall, ca. 1 Minute):**

1. *Actions → AAII erfassen → Run workflow*.
2. Eintragen: den Wochenstichtag, den AAII nennt (ein Mittwoch, Format JJJJ-MM-TT), sowie Bullish,
   Neutral und Bearish in Prozent. Komma oder Punkt sind beide erlaubt.
3. Der Workflow prüft die Eingabe. Abgelehnt werden: kein Mittwoch, Datum in der Zukunft oder älter
   als 120 Tage, Werte außerhalb 0–100 und eine Summe außerhalb 99–101.
4. Der nächste tägliche Lauf übernimmt die Werte.

Ein falscher Wert wird korrigiert, indem man dieselbe Woche einfach erneut erfasst. Fällt eine Woche
aus, rechnet der Angst-und-Gier-Index mit den übrigen Bausteinen weiter.

Wurde eine Woche mit falschem Datum erfasst (ein anderer, aber gültiger Mittwoch), muss der Eintrag
im Neon **SQL Editor** gelöscht werden. Er steht dann sowohl in `eingabe` als auch in `beobachtung`;
jede Löschung protokolliert `beobachtung_revision`:

```sql
delete from eingabe     where reihe_id like 'aaii:%' and datum = 'JJJJ-MM-TT';
delete from beobachtung where reihe_id like 'aaii:%' and datum = 'JJJJ-MM-TT';
```

## 4. Eigene Rolle für den Tageslauf (ohne Schemarechte)

Bis zu diesem Schritt nutzt der Tageslauf die Eigentümerrolle: Ein Fehler im Code oder in einem Paket
könnte Tabellen löschen, leeren oder das Revisionsprotokoll überschreiben. Die Rolle `fruehwarn_lauf` darf
nur, was der Tageslauf braucht (`db.LAUFRECHTE`):

- Sie kann keine Tabellen anlegen, ändern oder löschen (DROP), keine per TRUNCATE leeren und den
  Revisions-Trigger nicht entfernen.
- Das Revisionsprotokoll kann sie nur ergänzen, die Migrationsliste nur lesen.
- Beobachtungen darf sie ändern und löschen, weil der Tageslauf revidierte Historien ersetzt. Jede
  Änderung und Löschung landet im Revisionsprotokoll und lässt sich daraus wiederherstellen.

Nur der Schritt „Schema aktualisieren“ (`fruehwarn init-db`) behält die Eigentümerrolle. Dauer: etwa
10 Minuten.

1. **Passwort wählen:** mindestens 24 Zeichen, nur Buchstaben und Ziffern (dann braucht der
   Verbindungsstring keine Sonderzeichen-Kodierung), z. B. aus dem Passwort-Manager.
2. **Rolle anlegen** im Neon **SQL Editor** (Datenbank wie in Schritt 1):

   ```sql
   create role fruehwarn_lauf with login password '<Passwort>';
   ```

   - Per SQL anlegen, nicht über die Rollen-Seite der Konsole: Dort angelegte Rollen werden Mitglied
     von `neon_superuser` und hätten weitgehende Rechte.
   - Die Rechte setzt `fruehwarn init-db` bei jedem Lauf selbst (siehe oben).
   - Danach im SQL Editor den Eintrag mit dem Passwort aus dem Abfrageverlauf (*History*) löschen.
3. **Verbindungsstring bauen:** den bisherigen aus Schritt 1 nehmen und nur den Teil vor dem `@`
   ersetzen: `postgresql://fruehwarn_lauf:<Passwort>@…`. Alles ab dem `@` (Host, Datenbank,
   Parameter) bleibt gleich.
4. **Secrets in GitHub** (*Settings → Secrets and variables → Actions*), genau in dieser Reihenfolge
   (umgekehrt schlägt „Schema aktualisieren“ fehl, ohne Schaden, aber der Tageslauf wird rot):
   1. Neues Secret `DATABASE_URL_ADMIN` mit dem bisherigen Verbindungsstring der Eigentümerrolle
      (in Neon unter *Connect* erneut kopieren; GitHub zeigt gespeicherte Secrets nicht wieder an).
   2. Secret `DATABASE_URL` mit dem neuen String aus Schritt 3 überschreiben.
5. **Prüfen:** *Actions → Tägliches Update → Run workflow*. Im Bericht am Ende steht
   „Datenbankrolle: fruehwarn_lauf, Schemarechte: nein“. Dieser Lauf vergibt auch die Rechte. Erst danach
   funktioniert das AAII-Formular (Erfassung von Hand) mit der neuen Rolle; deshalb Schritt 5 direkt nach
   Schritt 4. Die automatische AAII-Aufgabe ist nicht betroffen, sie schreibt nur Dateien (ADR 0003).

**Zurück:** `DATABASE_URL` wieder auf den Eigentümer-String setzen. Ohne `DATABASE_URL_ADMIN` nutzt
auch „Schema aktualisieren“ `DATABASE_URL`, also genau das Verhalten vor diesem Schritt.

> Bis 25.10.2026 stand hier die Rolle `dashboard_leser` für einen direkten Zugriff der Claude-Aufgabe.
> Sie entfällt laut [adr/0001-neon-nur-fuer-actions.md](adr/0001-neon-nur-fuer-actions.md).

## Lokal entwickeln

```bash
docker compose up -d
cp .env.example .env
pip install --require-hashes --no-deps -r requirements.lock && pip install --no-deps --no-build-isolation -e .
fruehwarn init-db && fruehwarn lauf
```

Abhängigkeiten ändern: Version in `requirements.txt` anpassen, dann die Lockdatei mit allen indirekten
Paketen und Prüfsummen neu erzeugen (`pip install pip-tools`):

```bash
pip-compile --allow-unsafe --generate-hashes --no-emit-index-url --strip-extras --output-file=requirements.lock requirements.txt
```

GitHub Actions installiert nur aus `requirements.lock` mit `--require-hashes`; ein Paket mit abweichender
Prüfsumme bricht die Installation ab.

Die Lockdatei gilt für Linux und Python 3.13 (wie GitHub Actions). Unter Windows oder macOS lokal ohne
Prüfsummen installieren: `pip install -r requirements.txt && pip install -e . --no-deps`.

Tests brauchen eine eigene, leere Datenbank. Sie wird bei jedem Lauf geleert:

```bash
createdb -h localhost -U fruehwarn fruehwarn_test
TEST_DATABASE_URL=postgresql://fruehwarn:fruehwarn@localhost:5432/fruehwarn_test pytest
```

Ohne `TEST_DATABASE_URL` laufen nur die Tests ohne Datenbank (Regeln und Regressionstest).
