# ADR 0001: Neon bleibt die Datenhaltung, Zugriff nur aus GitHub Actions

- **Status:** angenommen, 25.10.2026 (Heiko)
- **Ersetzt:** den Plan, die geplante Claude-Aufgabe mit der Rolle `dashboard_leser` direkt an Neon anzubinden (bisher `claude/README.md`, `docs/einrichtung.md` Abschnitt 4)

## Kontext

Das Architektur-Review vom 25.10.2026 fand zwei getrennte Rechenwege:

1. Die geplante Claude-Aufgabe rechnet mit einer Skript-Kopie in ihrem Prompt und hält Put-Call, AAII und
   Marktbreite im Dashboard-Asset `sammelreihen.json`.
2. GitHub Actions rechnet mit diesem Repo und schreibt nach Neon.

Put-Call ist nur 16 Tage rückwirkend abrufbar, AAII gar nicht. Fehlt ein Wert in einem der beiden
Stände, lässt er sich nicht nachholen.

Der geplante Ausweg, die Claude-Aufgabe direkt mit Neon zu verbinden, trägt nicht:

- **Port 5432:** Aus der Claude-Cloud gibt es keine direkte Verbindung über Port 5432. Getestet am
  25.10.2026: Eine TCP-Verbindung zu einem öffentlichen PostgreSQL scheitert, Port 443 funktioniert.
  Der Proxy unterstützt laut Doku keine direkten Datenbankverbindungen.
- **HTTP-Weg:** Der Weg über Neons HTTP-Schnittstelle ist ungetestet.
- **Zugangsdaten:** Beide Wege bräuchten einen Verbindungsstring außerhalb von GitHub Secrets.

## Entscheidung

- **Eine Datenhaltung:** Neon-PostgreSQL bleibt die einzige Datenhaltung für Rohdaten, Revisionen,
  Tagesstände und Verläufe.
- **Ein Zugriffsweg:** Nur GitHub Actions verbindet sich mit Neon. Die Rolle `dashboard_leser` wird
  nicht angelegt, und es gibt keine weiteren Rollen mit Login.
- **Lieferung statt Abruf:** Actions schreibt die Dashboard-Datensätze und ein Manifest ins Repo. Das
  Manifest enthält Lauf-ID, Status, Datenstand und Prüfsummen. Die Claude-Aufgabe liest nur dort,
  prüft das Manifest und lädt hoch; sie rechnet nicht und hält keine Zugangsdaten. Wo die Daten im Repo
  liegen (eigener Branch), wird in Phase 1 festgelegt.
- **AAII-Eingabe:** AAII-Werte kommen über eine geprüfte Eingabe im Repo in die Datenbank, nicht über
  direkte Schreibrechte in SQL.

## Verworfene Alternativen

| Alternative | Grund |
|---|---|
| **A: versionierte Dateien im Repo statt Neon** | Weniger Infrastruktur, aber kein SQL-Server für Abfragen. Neon ist eingerichtet und läuft. |
| **Direkter Datenbankzugriff der Claude-Aufgabe (Port 5432 oder HTTP)** | Über 5432 nicht möglich, über HTTP ungetestet; braucht in beiden Fällen Zugangsdaten in der Aufgabe. |

## Folgen

- **Zugangsdaten:** Sie liegen nur noch an einem Ort, in GitHub Secrets.
- **Rechenlogik:** Das Prompt-Skript entfällt nach dem Parallelbetrieb in Phase 1. Danach gibt es eine
  Rechenlogik.
- **Repo-Größe:** Das Repo erhält regelmäßige Daten-Commits. Die Größe wird beobachtet.
- **Offene Review-Punkte zu Neon bleiben bestehen:**
  - Tagesstände nur anhängen statt überschreiben.
  - Point-in-time-Berechnung für `--stichtag`.
  - Eigene Rolle ohne DDL-Rechte für den Tageslauf; Migrationen getrennt vom Tageslauf.
    Umgesetzt in Phase 2b (Rolle `fruehwarn_lauf`, Secret `DATABASE_URL_ADMIN` nur für `init-db`;
    Einrichtung: `docs/einrichtung.md`, Abschnitt 4).
- **Satellit:** Er liest später entweder die gelieferten Dateien oder bekommt eine eigene Leserolle als
  GitHub-Secret im eigenen Repo. Entscheidung in Phase 3.
