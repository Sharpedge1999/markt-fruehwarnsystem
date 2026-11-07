# ADR 0003: AAII-Übergabe per Datei auf Branch daten statt Workflow-Start

- **Status:** angenommen, 07.11.2026 (Claude, im Rahmen von Heikos Entscheidung vom 30.10.2026, AAII zu
  automatisieren; Heiko informiert)
- **Ergänzt:** ADR 0001

## Kontext

- **Bisheriger Weg (30.10.2026):** Die geplante Aufgabe „AAII erfassen (automatisch)“ liest die
  AAII-Umfrage per WebFetch. Bei neuen Werten startet sie per `gh api … /dispatches` den Workflow
  „AAII erfassen“.
- **Befund im Parallelbetrieb:** Am 05. und 06.11.2026 meldete die Aufgabe „erfolgreich“, aber es gab
  keinen einzigen Lauf von „AAII erfassen“. Die Woche 04.11. fehlte in der Datenbank; die alte Aufgabe
  hatte sie über ihren eigenen Weg erfasst.
- **Nachprüfung 07.11.2026:**
  - WebFetch und `aaii_auto.py` liefern heute „NEU, Vorwoche bestätigt“.
  - Den Workflow-Start hatte bisher nur eine interaktive Sitzung erfolgreich getestet, nie eine
    geplante Aufgabe.
  - Die Ausgabe der geplanten Sitzungen ist aus anderen Sitzungen nicht einsehbar. Die genaue Ursache
    bleibt damit offen.
- **Erprobter Weg:** Pushen auf den Branch `daten` funktioniert aus geplanten Aufgaben nachweislich. Der
  Probelauf tut das seit dem 26.10.2026 täglich.

## Entscheidung

- **Übergabe per Datei:** Die Aufgabe startet keinen Workflow mehr. Bei NEU oder KORREKTUR schreibt
  `aaii_auto.py` die Datei `aaii/eingang/<Woche>.json`. Die Aufgabe pusht sie auf den Branch `daten`.
- **Protokoll:** Jede Entscheidung hängt `aaii_auto.py` an `aaii/protokoll/<Datum>.txt` an, auch
  VORHANDEN, NICHT AKTUELL und UNGÜLTIG. Fehlschläge davor protokolliert die Aufgabe selbst. Die Aufgabe
  pusht das Protokoll immer, damit kein Lauf mehr still endet.
- **Übernahme im Tageslauf:** GitHub Actions holt den Branch `daten` vor dem Lauf.
  - `fruehwarn aaii-eingang` prüft jede Eingangsdatei wie das Formular: Dateiname = Mittwoch,
    höchstens 120 Tage alt, Werte 0–100, Summe 99–101. Gültige Werte schreibt der Befehl in `eingabe`.
  - Der Lieferschritt entfernt übernommene Dateien. Abgelehnte verschiebt er nach `aaii/abgelehnt/` und
    macht den Lauf rot (E-Mail).
- **Rückfall:** Der Formular-Workflow „AAII erfassen“ bleibt für die Erfassung von Hand.

## Folgen

- **Schreibweg:** Nur GitHub Actions schreibt in die Datenbank, und Claude startet keine Workflows mehr.
  Die Aufgabe braucht kein `gh`, nur git.
- **Übernahme:** Eingetragen wird mit dem nächsten Tageslauf statt sofort. Die Daten vom Donnerstag-
  oder Freitagabend sind damit spätestens im Samstagslauf und in der Veröffentlichung am Samstag um
  14:40 Uhr, sofern GitHub den Samstagslauf vor 13:40 UTC startet.
- **Konflikt:** Ändert die Aufgabe eine Eingangsdatei, während der Tageslauf sie entfernt, scheitert der
  Rebase. Der Lauf wird rot, und die Lieferung dieses Tages fällt aus. Der nächste Lauf übernimmt die
  neue Fassung und liefert wieder.
- **Handeintrag hat Vorrang:** Ist eine Woche schon über das Formular erfasst, überspringt der Tageslauf
  die Eingangsdatei mit einer Warnung.
- **Fehler im Übernahme-Schritt:** Er hält den Tageslauf nicht auf (`continue-on-error`). Die Dateien
  bleiben liegen, und der Lieferschritt macht den Lauf am Ende rot.
- **Restrisiko Schreibrecht:** Jede Claude-Aufgabe mit Schreibrecht auf `daten` könnte auch
  `dashboard/` und das Manifest ändern, auch die AAII-Aufgabe, die eine fremde Webseite liest.
  - Gegenmaßnahmen:
    - Die Prompts erlauben nur bestimmte Ordner.
    - `lieferung.py pruefen --herkunft` verlangt, dass die letzte Änderung an `dashboard/` vom
      Lieferschritt stammt (Autor und Betreff).
    - Geprüft wird genau die Datei, die hochgeladen wird.
    - Meldungen geben nur bereinigte Werte aus.
  - Autor und Betreff lassen sich fälschen. Ein echter Herkunftsnachweis (signierte Commits oder ein
    eigener Branch mit Schutzregel für GitHub Actions) bleibt eine Option für später.

## Verworfene Alternativen

| Alternative | Grund |
|---|---|
| Workflow-Start beibehalten und nur protokollieren | Ursache unbekannt; die nächste Woche wäre wahrscheinlich wieder verloren. |
| AAII direkt in GitHub Actions abrufen | Die Seite ist bot-geschützt (Incapsula); nur WebFetch kommt durch. |
