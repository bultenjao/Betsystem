"""Fotboll, första versionen (plan avsnitt 20): tre ligor, 1X2 hos Unibet/ATG mot de skarpa referenserna.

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
HORISONT_SPEL_H = 24      # dagens spel: matcher som startar inom så många timmar
HORISONT_HAMTA_H = 36     # en liga hämtas bara om den har match inom så många timmar
ANALYS_UTC = (8, 0)
DB_NAMN = "fotboll.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS matcher (
    event_id TEXT PRIMARY KEY, liga TEXT, home TEXT, away TEXT, start TEXT);
"""


def far_hamta(kvar: int | None, now: datetime, kostnad: int = 1) -> tuple[bool, str]:
    """Hockeyn går före: fotbollen hämtar bara om det som blir kvar räcker till hockeyns körningar månaden ut."""
    if kvar is None:
        return True, "kvoten okänd"
    behov = RESERV + KORNINGAR_PER_DAG * dagar_kvar(now)
    if kvar - kostnad >= behov:
        return True, f"{kvar} kvar, hockeyn behöver {behov}"
    return False, f"sparar anropen åt hockeyn ({kvar} kvar, hockeyn behöver {behov})"


def senaste_kvot(udata: Path) -> int | None:
    """Anrop kvar enligt den senaste hämtningen, oavsett sport (kvoten är gemensam)."""
    bast = None
    for namn in ("felodds.db", DB_NAMN):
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
    return None if bast is None else int(bast[1])


def val_text(outcome: str) -> str:
    return "Oavgjort" if outcome == "Draw" else f"{outcome} vinner"
