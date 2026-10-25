-- Eingaben von Hand (GitHub-Formular „AAII erfassen“) sind nur für die AAII-Umfrage vorgesehen.
-- Alle anderen Reihen kommen aus ihren Quellen; eine Eingabe würde sie sonst bei jedem Lauf überschreiben.
-- Etwaige fremde Einträge werden entfernt, damit die Bedingung für alle Zeilen gilt.
delete from eingabe where reihe_id not like 'aaii:%';
alter table eingabe add constraint eingabe_nur_aaii check (reihe_id like 'aaii:%');
