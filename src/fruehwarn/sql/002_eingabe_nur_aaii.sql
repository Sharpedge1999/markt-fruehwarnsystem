-- Eingaben von Hand (GitHub-Formular „AAII erfassen“) sind nur für die AAII-Umfrage vorgesehen.
-- Alle anderen Reihen kommen aus ihren Quellen; eine Eingabe dürfte sie sonst bei jedem Lauf überschreiben.
-- NOT VALID: prüft nur neue und geänderte Zeilen, damit die Migration bestehende Einträge nie blockiert.
alter table eingabe add constraint eingabe_nur_aaii check (reihe_id like 'aaii:%') not valid;
