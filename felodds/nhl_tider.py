"""NHL:s officiella nedsläppstider (2026-12-14, användarens val "samma starttid överallt").

The Odds API anger NHL-matcher ungefär tio minuter efter NHL:s schema (San Jose–Vancouver 04:10 mot 04:00), medan
Unibet och NHL är överens. Sidan visar därför NHL:s tid när matchen finns i NHL:s schema (data/raw/nhl_games_*.json,
som scripts/hamta_nhl.py hämtar) och samma lag möts inom 45 minuter. Bara visning; analysen och rättningen är
oförändrade.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

_START: dict[tuple[str, str], list[pd.Timestamp]] = {}
_OST = ZoneInfo("America/New_York")


def ladda(raw: Path) -> int:
    """Läser schemat. Returnerar antal matcher. Kastar aldrig fel vidare."""
    _START.clear()
    try:
        filer = sorted(Path(raw).glob("nhl_games_2*.json"))
        lag = {t["id"]: t.get("triCode") for t in json.loads((Path(raw) / "nhl_teams.json").read_text())["data"]}
        spel = json.loads(filer[-1].read_text()) if filer else []
    except (OSError, ValueError, KeyError, TypeError):
        return 0
    idag = datetime.now().date()
    for g in spel:
        try:
            ost = datetime.fromisoformat(str(g["easternStartTime"]))
            if abs((ost.date() - idag).days) > 3:
                continue
            t = pd.Timestamp(ost.replace(tzinfo=_OST)).tz_convert("UTC")
            h, a = lag.get(g["homeTeamId"]), lag.get(g["visitingTeamId"])
        except (KeyError, ValueError, TypeError):
            continue
        if h and a:
            _START.setdefault((h, a), []).append(t)
    return sum(len(v) for v in _START.values())


def officiell(start, home: str, away: str) -> str:
    """NHL:s tid (ISO, UTC) för matchen om den finns i schemat inom 45 minuter, annars start oförändrad."""
    from .livemodel import FULLNAME_TO_ABBR
    try:
        t = pd.Timestamp(start)
        t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    except (ValueError, TypeError):
        return start
    h = FULLNAME_TO_ABBR.get(str(home).strip(), str(home).strip())
    a = FULLNAME_TO_ABBR.get(str(away).strip(), str(away).strip())
    kand = [x for x in _START.get((h, a), []) if abs(x - t) <= timedelta(minutes=45)]
    if not kand:
        return start
    return min(kand, key=lambda x: abs(x - t)).isoformat()
