"""Unibets matchfiler mot Pinnacle: vinnare, totalmål och handikapp inklusive förlängning (plan avsnitt 24).

Filerna har användaren själv sparat och laddat upp; inget hämtas från Unibet. Pinnacles priser kommer från
The Odds API. Jämförelsen görs marknad mot marknad med samma regler som Dagens spel.
"""
from __future__ import annotations

import pandas as pd

from . import dagens as D
from .ingest import read_kambi
from .live import classify_market
from .livemodel import FULLNAME_TO_ABBR

MARKNADER = ("h2h", "totals", "spreads")
FAMILJ = {"ml": "h2h", "total_ot": "totals", "handicap_ot": "spreads"}
MAX_TIDSSKILLNAD_H = 3


def _spread_namn(lag: str, linje: float) -> str:
    return f"{lag} {linje:+g}"


def normalisera_spreads(rows: pd.DataFrame) -> pd.DataFrame:
    """Handikapp: utfallet får heta "Lag -1.5" och linjen sitt belopp, så att de två sidorna hamnar i samma grupp."""
    if rows.empty:
        return rows
    ut = rows.copy()
    s = ut["market"] == "spreads"
    ut.loc[s, "outcome"] = [_spread_namn(o, float(p)) for o, p in zip(ut.loc[s, "outcome"], ut.loc[s, "point"])]
    ut.loc[s, "point"] = ut.loc[s, "point"].astype(float).abs()
    return ut


def kambi_rader(fil, api_matcher: list[dict], hamtad: str) -> pd.DataFrame:
    """Unibets rader för en matchfil i samma form som The Odds API:s (bolag unibet_se), eller tomt om matchen saknas.

    api_matcher: dictar med id, home, away, start (The Odds API:s namn och tid).
    """
    d = read_kambi(fil)
    if d.empty:
        return pd.DataFrame()
    h, a = FULLNAME_TO_ABBR.get(d["home"].iloc[0]), FULLNAME_TO_ABBR.get(d["away"].iloc[0])
    start = pd.Timestamp(d["start"].iloc[0])
    start = start.tz_localize("UTC") if start.tzinfo is None else start
    ev = None
    for m in api_matcher:
        if (FULLNAME_TO_ABBR.get(m["home"]), FULLNAME_TO_ABBR.get(m["away"])) == (h, a) and h and a and \
                abs((pd.Timestamp(m["start"]) - start).total_seconds()) <= MAX_TIDSSKILLNAD_H * 3600:
            ev = m
            break
    if ev is None:
        return pd.DataFrame()
    namn = {h: ev["home"], a: ev["away"]}
    rader = []
    for r in d.itertuples():
        fam = FAMILJ.get(classify_market(r.kriterium_en)[0])
        if fam is None:
            continue
        if fam == "totals":
            utfall, punkt = ("Over" if r.utfallstyp == "OT_OVER" else "Under"), float(r.linje)
        else:
            lag = namn.get(FULLNAME_TO_ABBR.get(r.deltagare))
            if lag is None:
                continue
            utfall, punkt = lag, (float(r.linje) if fam == "spreads" else None)
        rader.append(dict(event_id=ev["id"], start=ev["start"], home=ev["home"], away=ev["away"], bookmaker="unibet_se",
                          market=fam, outcome=utfall, point=punkt, price=float(r.odds), last_update=None, hamtad=hamtad))
    return pd.DataFrame(rader)


def val_text(market: str, outcome: str, point) -> str:
    if market == "h2h":
        return f"{outcome} vinner (inkl. förlängning)"
    if market == "totals":
        return f"{'Över' if outcome == 'Over' else 'Under'} {float(point):g} mål (inkl. förlängning)"
    return f"{outcome} (handikapp inkl. förlängning)"


def jamfor(filer, api_rows: pd.DataFrame, modell: dict | None, hamtad: str) -> pd.DataFrame:
    """Alla jämförda utfall i de uppladdade filerna mot de skarpa referenserna (avsnitt 24)."""
    if api_rows is None or api_rows.empty:
        return pd.DataFrame()
    matcher = [dict(id=r.event_id, home=r.home, away=r.away, start=r.start)
               for r in api_rows.drop_duplicates("event_id").itertuples()]
    delar = [kambi_rader(f, matcher, hamtad) for f in filer]
    delar = [x for x in delar if not x.empty]
    if not delar:
        return pd.DataFrame()
    skarpa = api_rows[api_rows["bookmaker"] != "unibet_se"]
    rows = normalisera_spreads(pd.concat([skarpa] + delar, ignore_index=True))
    comp = D.compare(rows, modell, bettable=("unibet_se",))
    if not comp.empty:
        comp["val"] = [val_text(m, o, p) for m, o, p in zip(comp["market"], comp["outcome"], comp["point"])]
    return comp
