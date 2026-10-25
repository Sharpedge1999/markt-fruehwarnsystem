-- Markt-Frühwarnsystem: Grundschema
-- Rohdaten (reihe, beobachtung) sind die Quelle der Wahrheit; alle Kennzahlen werden daraus berechnet.

-- Stammdaten je Zeitreihe, z. B. 'fred:T10Y3M' oder 'cboe:putcall_total'
create table reihe (
    id                 text primary key,
    quelle             text not null,
    bezeichnung        text not null,
    einheit            text,
    frequenz           text,
    url                text,
    zuletzt_geladen    timestamptz,
    letzte_beobachtung date
);

-- Eine Zeile je Reihe und Datum
create table beobachtung (
    reihe_id     text not null references reihe (id) on delete cascade,
    datum        date not null,
    wert         double precision not null,
    geaendert_am timestamptz not null default now(),
    primary key (reihe_id, datum)
);

-- Jede Datenrevision einer Quelle wird festgehalten (Grundlage für spätere Echtzeit-Rücktests)
create table beobachtung_revision (
    id           bigserial primary key,
    reihe_id     text not null,
    datum        date not null,
    wert_alt     double precision,
    wert_neu     double precision,
    geaendert_am timestamptz not null default now()
);
create index beobachtung_revision_reihe on beobachtung_revision (reihe_id, datum);

create function beobachtung_revision_protokollieren() returns trigger
language plpgsql as $$
begin
    if tg_op = 'UPDATE' then
        if new.wert is distinct from old.wert then
            insert into beobachtung_revision (reihe_id, datum, wert_alt, wert_neu)
            values (old.reihe_id, old.datum, old.wert, new.wert);
        end if;
        return new;
    elsif tg_op = 'DELETE' then
        insert into beobachtung_revision (reihe_id, datum, wert_alt, wert_neu)
        values (old.reihe_id, old.datum, old.wert, null);
        return old;
    end if;
    return null;
end $$;

create trigger beobachtung_revision
after update or delete on beobachtung
for each row execute function beobachtung_revision_protokollieren();

-- Werte, die nicht automatisch geladen werden können (z. B. AAII-Umfrage); werden beim nächsten Lauf übernommen
create table eingabe (
    reihe_id   text not null references reihe (id),
    datum      date not null,
    wert       double precision not null,
    quelle     text not null,
    erfasst_am timestamptz not null default now(),
    primary key (reihe_id, datum)
);

-- Protokoll jedes Laufs
create table lauf (
    id        bigserial primary key,
    gestartet timestamptz not null default now(),
    beendet   timestamptz,
    status    text not null default 'laeuft' check (status in ('laeuft', 'ok', 'teilweise', 'fehler')),
    ausloeser text,
    quellen   jsonb,
    ergebnis  jsonb,
    fehler    text
);

-- Tagesstände: was das Dashboard an einem Stichtag gezeigt hat (wächst um eine Zeile je Tag und Eintrag)
create table stand_ampel (
    stichtag date not null,
    id       text not null,
    pos      int not null,
    daten    jsonb not null,
    status   text generated always as (daten ->> 'status') stored,
    lauf_id  bigint references lauf (id) on delete set null,
    primary key (stichtag, id)
);

create table stand_indikator (
    stichtag date not null,
    id       text not null,
    pos      int not null,
    daten    jsonb not null,
    saeule   text generated always as (daten ->> 'saeule') stored,
    status   text generated always as (daten ->> 'status') stored,
    wert     double precision generated always as ((daten ->> 'wert')::double precision) stored,
    lauf_id  bigint references lauf (id) on delete set null,
    primary key (stichtag, id)
);

create table stand_risiko (
    stichtag date not null,
    id       text not null,
    pos      int not null,
    daten    jsonb not null,
    wert     double precision generated always as ((daten ->> 'wert')::double precision) stored,
    lauf_id  bigint references lauf (id) on delete set null,
    primary key (stichtag, id)
);

-- Abgeleitete Verläufe: bei jedem Lauf vollständig neu berechnet
create table verlauf (
    id    text not null,
    datum date not null,
    wert  double precision not null,
    primary key (id, datum)
);

create table ampel_verlauf (
    datum           date primary key,
    gesamt          text not null,
    stabilitaet     text not null,
    ueberhitzung    text not null,
    sentiment       text not null,
    sentiment_index double precision,
    rot_stab        int,
    gelb_stab       int,
    n_stab          int
);

create table risiko_verlauf (
    datum      date primary key,
    zustand    int not null,
    p10        double precision,
    basis10    double precision,
    eintritt10 smallint,
    p20        double precision,
    basis20    double precision,
    eintritt20 smallint
);

-- Bewährung der Indikatoren (Ergebnis von research/, ändert sich nur bei neuem Rücktest)
create table bewertung (
    id    text primary key,
    pos   int not null,
    daten jsonb not null,
    stand date
);

-- Bequeme Sichten
create view aktueller_stand as
select i.id, i.saeule, i.status, i.wert, i.daten ->> 'name' as name, i.daten ->> 'stand' as datenstand, i.stichtag
from stand_indikator i
where i.stichtag = (select max(stichtag) from stand_indikator)
order by i.pos;

create view datenstand as
select r.id, r.quelle, r.bezeichnung, r.frequenz, r.letzte_beobachtung, r.zuletzt_geladen,
       (select count(*) from beobachtung b where b.reihe_id = r.id) as anzahl
from reihe r
order by r.quelle, r.id;
