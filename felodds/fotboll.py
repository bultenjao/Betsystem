"""Fotboll, första versionen (plan avsnitt 20): tre ligor, 1X2 hos de svenska bolagen (oddsapi.SPELBARA) mot de skarpa referenserna.

Ingen egen modell än, så modellkontrollen saknas. Hockeyn går före i anropsbudgeten.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from .budget import KORNINGAR_PER_DAG, RESERV, dagar_kvar

# nyckel -> (The Odds API:s sportnyckel, namn på sidan)
LIGOR = {
    "championship": ("soccer_efl_champ", "Championship"),
    "ligue1": ("soccer_france_ligue_one", "Ligue 1"),
    "laliga": ("soccer_spain_la_liga", "La Liga"),
}
# SHL och Liiga: bevakning utan egna spel (plan avsnitt 23)
HOCKEYLIGOR = {
    "shl": ("icehockey_sweden_hockey_league", "SHL"),
    "liiga": ("icehockey_liiga", "Liiga"),
}
HOCKEY_DB = "hockeyligor.db"
OAVGJORT_ANTAGEN = 0.24     # antagen andel oavgjorda efter 60 min i SHL/Liiga (bara för att hitta kandidater)
KANDIDAT_EV = 0.015         # härlett värde som utlöser en kontroll mot Pinnacles direkta 1X2
MAX_DIREKT = 2              # direkta 1X2-hämtningar per körning (1 anrop per match)
HORISONT_SPEL_H = 24      # dagens spel: matcher som startar inom så många timmar
HORISONT_HAMTA_H = 36     # en liga hämtas bara om den har match inom så många timmar
ANALYS_UTC = (8, 0)
DB_NAMN = "fotboll.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS matcher (
    event_id TEXT PRIMARY KEY, liga TEXT, home TEXT, away TEXT, start TEXT);
CREATE TABLE IF NOT EXISTS resultat (
    spel_id INTEGER PRIMARY KEY, status TEXT, vinst REAL, avgjord TEXT);
"""


def far_hamta(kvar: int | None, now: datetime, kostnad: int = 1) -> tuple[bool, str]:
    """Hockeyn går före: fotbollen hämtar bara om det som blir kvar räcker till hockeyns körningar månaden ut."""
    if kvar is None:
        return True, "kvoten okänd"
    from .budget import SKYDDADE_SKANNINGAR, VIKTIGA
    behov = RESERV + (len(VIKTIGA) + SKYDDADE_SKANNINGAR) * dagar_kvar(now)      # plan avsnitt 42
    if kvar - kostnad >= behov:
        return True, f"{kvar} kvar, hockeyn behöver {behov}"
    return False, f"sparar anropen åt hockeyn ({kvar} kvar, hockeyn behöver {behov})"


def senaste_kvot(udata: Path) -> int | None:
    """Anrop kvar enligt den senaste hämtningen, oavsett sport (kvoten är gemensam)."""
    return senaste_kvotlage(udata)[1]


def senaste_kvotlage(udata: Path) -> tuple[str | None, int | None]:
    """(tid, anrop kvar) för den senaste hämtningen i någon av databaserna."""
    bast = None
    for namn in ("felodds.db", DB_NAMN, HOCKEY_DB):
        p = Path(udata) / namn
        if not p.exists():
            continue
        con = sqlite3.connect(p)
        try:
            r = con.execute("SELECT hamtad, kvar FROM hamtningar WHERE kvar IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
        except sqlite3.Error:
            r = None
        finally:
            con.close()
        if r and (bast is None or str(r[0]) > bast[0]):
            bast = (str(r[0]), r[1])
    return (None, None) if bast is None else (bast[0], int(bast[1]))


def val_text(outcome: str) -> str:
    return "Oavgjort" if outcome == "Draw" else f"{outcome} vinner"


def matchresultat(historik, liga: str, home: str, away: str, start: str) -> str | None:
    """Slutresultatet "H", "D" eller "A" ur football-datas historik, eller None om matchen inte finns där än.

    historik: DataFrame från fotbollsmodell.las_historik. Lagnamnen är The Odds API:s; matchen ska ligga inom
    två dagar från starttiden (datumen i källan saknar klockslag).
    """
    import pandas as pd
    from .fotbollsmodell import LIGA_KOD, fd_namn
    d = historik[historik["liga"] == LIGA_KOD.get(liga)]
    if d.empty:
        return None
    lag = set(d["home"]) | set(d["away"])
    h, a = fd_namn(home, lag), fd_namn(away, lag)
    if h is None or a is None:
        return None
    try:
        t = pd.Timestamp(start).tz_localize(None) if pd.Timestamp(start).tzinfo is None else pd.Timestamp(start).tz_convert(None)
    except (ValueError, TypeError):
        return None
    m = d[(d["home"] == h) & (d["away"] == a) & ((d["datum"] - t.normalize()).abs() <= pd.Timedelta(days=2))]
    return None if m.empty else str(m["res"].iloc[-1])


def avgor(con, historik, nu: str) -> int:
    """Rättar fotbollsspel vars alla matcher finns i historiken. Returnerar antal nyrättade spel."""
    import json
    klara = {r[0] for r in con.execute("SELECT spel_id FROM resultat")}
    liga_for = dict(con.execute("SELECT event_id, liga FROM matcher").fetchall())
    n = 0
    for sid, odds, insats, ben in con.execute("SELECT id, odds, insats, ben FROM dagens_spel").fetchall():
        if sid in klara:
            continue
        utfall = []
        for b in json.loads(ben):
            res = matchresultat(historik, liga_for.get(b["event_id"]), b["home"], b["away"], b["start"])
            if res is None:
                utfall = None
                break
            valt = "D" if b["outcome"] == "Draw" else "H" if b["outcome"] == b["home"] else "A"
            utfall.append(res == valt)
        if utfall is None:
            continue
        vann = all(utfall)
        ins = float(insats or 100.0)
        con.execute("INSERT OR REPLACE INTO resultat VALUES (?,?,?,?)",
                    (sid, "vann" if vann else "forlorade", ins * (float(odds) - 1) if vann else -ins, nu))
        n += 1
    con.commit()
    return n
