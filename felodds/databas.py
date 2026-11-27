"""Lokal databas (SQLite, data/felodds.db): hämtningar, odds och dagens spel.

Filen ligger bara på din dator och versionshanteras inte.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS hamtningar (
    id INTEGER PRIMARY KEY, hamtad TEXT NOT NULL, syfte TEXT, kvar INTEGER, anvant INTEGER, kostnad INTEGER, fil TEXT);
CREATE TABLE IF NOT EXISTS odds (
    hamtning_id INTEGER REFERENCES hamtningar(id), event_id TEXT, start TEXT, home TEXT, away TEXT, bookmaker TEXT,
    market TEXT, outcome TEXT, point REAL, price REAL, last_update TEXT);
CREATE INDEX IF NOT EXISTS odds_event ON odds(event_id, market, outcome, point);
CREATE TABLE IF NOT EXISTS dagens_spel (
    id INTEGER PRIMARY KEY, datum TEXT NOT NULL, nr INTEGER, typ TEXT, odds REAL, p REAL, ev REAL, ev_lag REAL,
    insats REAL, ben TEXT, spelbok_index INTEGER, skapad TEXT);
CREATE TABLE IF NOT EXISTS ben_clv (
    spel_id INTEGER REFERENCES dagens_spel(id), ben_nr INTEGER, p_stangning REAL, clv REAL, hamtning_id INTEGER,
    PRIMARY KEY (spel_id, ben_nr));
CREATE TABLE IF NOT EXISTS dagens_analys (
    datum TEXT PRIMARY KEY, hamtning_id INTEGER, jamforda INTEGER, godkanda_ben INTEGER, spel INTEGER, notering TEXT);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con


def save_fetch(con, hamtad: str, syfte: str, kvot: dict, fil: str, rows: pd.DataFrame) -> int:
    cur = con.execute("INSERT INTO hamtningar (hamtad, syfte, kvar, anvant, kostnad, fil) VALUES (?,?,?,?,?,?)",
                      (hamtad, syfte, kvot.get("kvar"), kvot.get("anvant"), kvot.get("kostnad"), fil))
    hid = cur.lastrowid
    if not rows.empty:
        r = rows.drop(columns=["hamtad"], errors="ignore").assign(hamtning_id=hid)
        r = r[["hamtning_id", "event_id", "start", "home", "away", "bookmaker", "market", "outcome", "point", "price",
               "last_update"]]
        con.executemany("INSERT INTO odds VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        [tuple(None if pd.isna(v) else v for v in t) for t in r.itertuples(index=False)])
    con.commit()
    return hid


def odds_for_fetch(con, hamtning_id: int) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM odds WHERE hamtning_id = ?", con, params=(hamtning_id,))


def senaste_kvot(con) -> int | None:
    r = con.execute("SELECT kvar FROM hamtningar WHERE kvar IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return None if r is None else r[0]


def spel_for_datum(con, datum: str) -> list[dict]:
    cur = con.execute("SELECT id, nr, typ, odds, p, ev, ev_lag, insats, ben, spelbok_index FROM dagens_spel "
                      "WHERE datum = ? ORDER BY nr", (datum,))
    return [dict(id=r[0], nr=r[1], typ=r[2], odds=r[3], p=r[4], ev=r[5], ev_lag=r[6], insats=r[7],
                 ben=json.loads(r[8]), spelbok_index=r[9]) for r in cur.fetchall()]


def alla_spel(con) -> list[dict]:
    cur = con.execute("SELECT id, datum, nr, typ, odds, p, ev, ev_lag, insats, ben, spelbok_index FROM dagens_spel "
                      "ORDER BY datum, nr")
    return [dict(id=r[0], datum=r[1], nr=r[2], typ=r[3], odds=r[4], p=r[5], ev=r[6], ev_lag=r[7], insats=r[8],
                 ben=json.loads(r[9]), spelbok_index=r[10]) for r in cur.fetchall()]


def spara_spel(con, datum: str, spel: list[dict], skapad: str) -> list[int]:
    ids = []
    for i, s in enumerate(spel, 1):
        cur = con.execute("INSERT INTO dagens_spel (datum, nr, typ, odds, p, ev, ev_lag, insats, ben, spelbok_index, "
                          "skapad) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (datum, i, s["typ"], s["odds"], s["p"], s["ev"], s["ev_lag"], s.get("insats"),
                           json.dumps(s["ben"], ensure_ascii=False, default=float), s.get("spelbok_index"), skapad))
        ids.append(cur.lastrowid)
    con.commit()
    return ids


def spara_analys(con, datum: str, hamtning_id: int, jamforda: int, godkanda: int, spel: int, notering: str = ""):
    con.execute("INSERT OR REPLACE INTO dagens_analys VALUES (?,?,?,?,?,?)",
                (datum, hamtning_id, jamforda, godkanda, spel, notering))
    con.commit()


def spara_clv(con, spel_id: int, ben_nr: int, p_stangning: float, clv: float, hamtning_id: int):
    con.execute("INSERT OR REPLACE INTO ben_clv VALUES (?,?,?,?,?)", (spel_id, ben_nr, p_stangning, clv, hamtning_id))
    con.commit()


def alla_clv(con) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM ben_clv", con)
