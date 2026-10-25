"""Ablauf eines Updates: Rohdaten laden, Kennzahlen berechnen, Ergebnisse speichern."""
from __future__ import annotations

import time
import traceback

import psycopg

from . import db
from .berechnung import berechne
from .quellen import QUELLEN, maskieren


def laden(conn: psycopg.Connection, nur: list[str] | None = None) -> dict[str, dict]:
    """Lädt jede Quelle einzeln. Ein Ausfall stoppt den Lauf nicht; gerechnet wird dann mit dem
    letzten Stand aus der Datenbank."""
    bericht = {}
    for q in QUELLEN:
        if nur and q.name not in nur:
            continue
        t0 = time.time()
        try:
            daten, teilfehler = q.lader()
            with conn.transaction():
                reihen = db.beobachtungen_schreiben(conn, daten, q.ersetzen)
            status = "teilweise" if teilfehler else "ok"
            teilfehler = {k: maskieren(v) for k, v in teilfehler.items()} if teilfehler else None
            bericht[q.name] = dict(status=status, reihen=reihen, fehler=teilfehler, pflicht=q.pflicht)
        except Exception as e:
            # erst maskieren, dann kürzen: sonst könnte ein abgeschnittener Schlüsselrest stehen bleiben
            bericht[q.name] = dict(status="fehler", fehler=maskieren(e)[:500], pflicht=q.pflicht)
        bericht[q.name]["sekunden"] = round(time.time() - t0, 1)
        print(f"  {q.name:<13} {bericht[q.name]['status']:<10} {bericht[q.name]['sekunden']:>6} s"
              + (f"  {bericht[q.name]['fehler']}" if bericht[q.name]["status"] != "ok" else ""), flush=True)
    with conn.transaction():
        n = db.eingaben_uebernehmen(conn)
    bericht["eingabe"] = dict(status="ok", uebernommen=n, pflicht=False)
    return bericht


def berechnen(conn: psycopg.Connection, heute=None, lauf_id: int | None = None) -> dict:
    S = db.reihen_laden(conn)
    erg = berechne(S, heute)
    with conn.transaction():
        db.ergebnis_speichern(conn, erg["stichtag"], erg, lauf_id)
    return erg


def taeglich(conn: psycopg.Connection, ausloeser: str = "manuell", nur: list[str] | None = None, heute=None) -> dict:
    lauf_id = db.lauf_starten(conn, ausloeser)
    quellen = {}
    try:
        print("Rohdaten laden …", flush=True)
        quellen = laden(conn, nur)
        print("Berechnen …", flush=True)
        erg = berechnen(conn, heute, lauf_id)
        ausfall = [k for k, v in quellen.items() if v["status"] != "ok" and v.get("pflicht")]
        status = "teilweise" if ausfall else "ok"
        db.lauf_beenden(conn, lauf_id, status, quellen, erg["zusammenfassung"])
        return dict(lauf_id=lauf_id, status=status, ausfall=ausfall, quellen=quellen, zusammenfassung=erg["zusammenfassung"])
    except Exception:
        db.lauf_beenden(conn, lauf_id, "fehler", quellen, None, maskieren(traceback.format_exc())[-4000:])
        raise
