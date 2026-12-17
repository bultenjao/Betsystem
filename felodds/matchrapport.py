"""Matchrapport: allt underlag om två lag inför en match, beräknat ENBART ur matcher före matchdagen.

Visas i dashboarden som information. Den ändrar inga sannolikheter: faktorer får bara påverka modellen
efter att ha klarat ablation (se docs/backtest-resultat.md, version 3).

Källor (alla lokala filer):
- NHL.com: lagstatistik per match (data/raw/nhl_team_games_<säsong>.json): resultat, skott, PP, BP,
  blockeringar, tacklingar, tekningar; målvakter per match (nhl_goalie_starts_<säsong>.json).
- MoneyPuck.com: xG per lag och match (moneypuck/all_teams.csv), spelare per match (moneypuck/skaters_<år>.zip).
- DailyFaceoff (sidor du sparat): startmålvakt med status, kedjor, PP-enheter, skadelista.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .ingest import MONEYPUCK_TEAM_CODES
from .livemodel import FULLNAME_TO_ABBR

SENASTE = 10


@dataclass
class Underlag:
    lag: pd.DataFrame                              # en rad per lag och match (NHL)
    malvakter: pd.DataFrame                        # en rad per målvakt och match (NHL)
    xg: pd.DataFrame = field(default_factory=pd.DataFrame)       # gameId, team, xgf, xga (MoneyPuck)
    spelare: pd.DataFrame = field(default_factory=pd.DataFrame)  # spelarloggar (spelarlogg.skater_logs)
    dfo: object = None                              # dailyfaceoff.Uppstallning


def las_underlag(raw: str | Path, dfo=None, season: str | None = None) -> Underlag | None:
    raw = Path(raw)
    tg = sorted(raw.glob("nhl_team_games_*.json"))
    if not tg:
        return None
    tg = tg[-1] if season is None else raw / f"nhl_team_games_{season}.json"
    season = season or tg.stem.split("_")[-1]
    lag = pd.DataFrame(json.loads(tg.read_text()))
    lag["abbr"] = lag["team"].map(FULLNAME_TO_ABBR)
    lag["date"] = pd.to_datetime(lag["gameDate"])
    gs = raw / f"nhl_goalie_starts_{season}.json"
    mv = pd.DataFrame(json.loads(gs.read_text())) if gs.exists() else pd.DataFrame()
    if not mv.empty:
        mv["date"] = pd.to_datetime(mv["gameDate"])
    u = Underlag(lag=lag, malvakter=mv, dfo=dfo)
    mp = raw / "moneypuck" / "all_teams.csv"
    if mp.exists():
        t = pd.read_csv(mp, usecols=["gameId", "situation", "playerTeam", "xGoalsFor", "xGoalsAgainst"])
        t = t[(t["situation"] == "all") & (t["gameId"] >= int(season[:4]) * 1_000_000)]
        u.xg = pd.DataFrame({"gameId": t["gameId"], "abbr": t["playerTeam"].replace(MONEYPUCK_TEAM_CODES),
                             "xgf": t["xGoalsFor"], "xga": t["xGoalsAgainst"]})
    sk = raw / "moneypuck" / f"skaters_{season[:4]}.zip"
    if sk.exists():
        from .spelarlogg import skater_logs
        cols = ["playerId", "name", "gameId", "season", "playerTeam", "opposingTeam", "gameDate", "position",
                "situation", "icetime", "I_F_shotsOnGoal", "I_F_points", "I_F_primaryAssists", "I_F_secondaryAssists",
                "I_F_goals"]
        from . import nhl_loggar
        u.spelare = nhl_loggar.komplettera(skater_logs(pd.read_csv(sk, usecols=cols)), raw)
    return u


def _block(g: pd.DataFrame, xg: pd.DataFrame, team: str) -> dict:
    """Nyckeltal för en mängd lagmatcher."""
    n = len(g)
    if n == 0:
        return {}
    ppo, ppg = g["ppOpportunities"].sum(), g["powerPlayGoalsFor"].sum()
    tsh, ppga = g["timesShorthanded"].sum(), g["ppGoalsAgainst"].sum()
    out = dict(matcher=n, v=int(g["wins"].sum()), f=int(g["losses"].sum()), fo=int(g["otLosses"].sum()),
               poang_pct=float(g["points"].sum() / (2 * n)), gm=float(g["goalsFor"].mean()),
               im=float(g["goalsAgainst"].mean()), skott=float(g["shotsForPerGame"].mean()),
               skott_mot=float(g["shotsAgainstPerGame"].mean()), pp=float(ppg / ppo) if ppo else None,
               pp_tillfallen=float(ppo / n), bp=float(1 - ppga / tsh) if tsh else None,
               utvisningar=float(tsh / n), block=float(g["blockedShots"].mean()), tacklingar=float(g["hits"].mean()),
               tekning=float(g["faceoffWinPct"].mean()))
    if not xg.empty:
        x = xg[xg["gameId"].isin(g["gameId"]) & (xg["abbr"] == team)]
        if len(x):
            out["xg_pct"] = float(x["xgf"].sum() / (x["xgf"].sum() + x["xga"].sum()))
            out["xgf"] = float(x["xgf"].mean())
            out["xga"] = float(x["xga"].mean())
    return out


def _form(g: pd.DataFrame) -> list[dict]:
    """Senaste matcherna, nyast sist: V (vinst), F (förlust), FO (förlust efter förlängning/straffar)."""
    out = []
    for r in g.itertuples():
        res = "V" if r.wins else ("FO" if r.otLosses else "F")
        out.append(dict(datum=r.gameDate, mot=r.opp, hemma=r.homeRoad == "H", res=res, gm=int(r.goalsFor),
                        im=int(r.goalsAgainst)))
    return out


def _malvakter(u: Underlag, team: str, fore: pd.Timestamp) -> dict:
    mv = u.malvakter
    if mv.empty:
        return {}
    t = mv[(mv["teamAbbrev"] == team) & (mv["date"] < fore)].sort_values("date")
    if t.empty:
        return {}
    starts = t[t["gamesStarted"] == 1]
    per = []
    for name, d in t.groupby("goalieFullName"):
        sa, ga = d["shotsAgainst"].sum(), d["goalsAgainst"].sum()
        s5 = d[d["gamesStarted"] == 1].tail(5)
        sa5, ga5 = s5["shotsAgainst"].sum(), s5["goalsAgainst"].sum()
        per.append(dict(namn=name, starter=int(d["gamesStarted"].sum()), raddning=float(1 - ga / sa) if sa else None,
                        raddning_5=float(1 - ga5 / sa5) if sa5 else None,
                        senast=str(d["date"].max().date())))
    per.sort(key=lambda x: -x["starter"])
    senaste = [dict(datum=str(r.date.date()), namn=r.goalieFullName, insl=int(r.goalsAgainst), skott=int(r.shotsAgainst))
               for r in starts.tail(5).itertuples()]
    out = dict(malvakter=per, senaste_starter=senaste, signaler=[])
    if len(senaste) >= 2 and senaste[-1]["namn"] != senaste[-2]["namn"]:
        out["signaler"].append(f"målvaktsbyte senaste matchen: {senaste[-2]['namn']} → {senaste[-1]['namn']}")
    dfo = u.dfo.starter(team) if u.dfo is not None else None
    if dfo:
        out["trolig_start"] = dict(namn=dfo["namn"], status=dfo["status"], nyhet=dfo.get("nyhet", ""))
        if senaste and dfo["namn"] != senaste[-1]["namn"]:
            out["signaler"].append(f"ny målvakt jämfört med förra matchen: {dfo['namn']} ({dfo['status']})")
        ettan = per[0]["namn"] if per else None
        if ettan and dfo["namn"] != ettan:
            out["signaler"].append(f"{dfo['namn']} är inte lagets förstemålvakt ({ettan}, {per[0]['starter']} starter)")
    return out


def _spelare(u: Underlag, team: str, fore: pd.Timestamp, n: int = 8) -> list[dict]:
    s = u.spelare
    if s.empty:
        return []
    s = s[s["date"] < fore]
    senaste_lag = s.sort_values("date").groupby("playerId").tail(1)
    ids = senaste_lag[senaste_lag["team"] == team]["playerId"]
    rows = []
    for pid in ids:
        d = s[(s["playerId"] == pid) & (s["team"] == team)].sort_values("date")
        if len(d) < 3:
            continue
        r = d.tail(SENASTE)
        rows.append(dict(namn=str(d["namn"].iloc[-1]), pos=str(d["position"].iloc[-1]), matcher=len(d),
                         poang=int(d["poang"].sum()), mal=int(d["mal"].sum()), poang_10=int(r["poang"].sum()),
                         skott_10=float(r["skott"].mean()), istid_10=float(r["toi"].mean()),
                         senast=str(d["date"].max().date())))
    rows.sort(key=lambda x: (-x["poang_10"], -x["istid_10"]))
    if u.dfo is not None and u.dfo.har_lag(team):
        from .spelarlogg import match_names
        dfo_names = list(u.dfo.spelare(team))
        for r in rows:
            m = match_names([r["namn"]], dfo_names).get(r["namn"])
            if m:
                r["roll"] = u.dfo.roll(team, m)
                st = u.dfo.spelare(team)[m].get("status")
                if st:
                    r["status"] = st
    return rows[:n]


def _franvaro_siffror(u: Underlag, team: str, fore: pd.Timestamp, skador: list[dict]) -> None:
    """Säsongens siffror för spelare som saknas (Att notera i matchrapporten, 2026-12-07): matcher, mål, poäng och
    istid per match ur MoneyPucks spelarloggar, bara matcher före matchdagen. Lägger till nycklar i varje post."""
    s = u.spelare
    if s is None or s.empty or not skador:
        return
    s = s[(s["date"] < fore) & (s["team"] == team)]
    if s.empty:
        return
    from .spelarlogg import match_names
    namn = list(dict.fromkeys(s["namn"].astype(str)))
    par = match_names([x["namn"] for x in skador], namn)
    for x in skador:
        m = par.get(x["namn"])
        if not m:
            continue
        d = s[s["namn"] == m]
        x.update(matcher=int(len(d)), mal=int(d["mal"].sum()), poang=int(d["poang"].sum()),
                 istid=float(d["toi"].mean()), pos=str(d["position"].iloc[-1]), senast=str(d["date"].max().date()))


def lagrapport(u: Underlag, team: str, matchdag, hemma: bool) -> dict:
    fore = pd.Timestamp(matchdag).tz_localize(None).normalize() if pd.Timestamp(matchdag).tzinfo is None \
        else pd.Timestamp(matchdag).tz_convert("America/New_York").tz_localize(None).normalize()
    g = u.lag[(u.lag["abbr"] == team) & (u.lag["date"] < fore)].sort_values("date")
    if g.empty:
        return dict(lag=team)
    last = g.tail(SENASTE)
    plats = g[g["homeRoad"] == ("H" if hemma else "R")]
    vila = int((fore - g["date"].max()).days)
    out = dict(lag=team, sasong=_block(g, u.xg, team), senaste=_block(last, u.xg, team), form=_form(last),
               plats=_block(plats, u.xg, team), plats_namn="hemma" if hemma else "borta",
               vila_dagar=vila, back_to_back=vila <= 1, matcher_7d=int((g["date"] >= fore - pd.Timedelta(days=7)).sum()),
               mal_diff_10=[int(r.goalsFor - r.goalsAgainst) for r in last.itertuples()])
    out.update(_malvakter(u, team, fore))
    out["spelare"] = _spelare(u, team, fore)
    if u.dfo is not None and u.dfo.har_lag(team):
        sp = u.dfo.spelare(team)
        out["skador"] = [dict(namn=n, status=p["status"]) for n, p in sp.items()
                         if p.get("status") in ("out", "ir", "ltir", "dtd", "gtd", "suspended")]
        _franvaro_siffror(u, team, fore, out["skador"])
        out["pp1"] = [n for n, p in sp.items() if p.get("pp") == "pp1"]
        out["uppstallning_kalla"] = u.dfo.lag[team].get("kalla", "")
        out["linjer"] = u.dfo.lag[team].get("linjer") or {}
        out["linjer_uppdaterad"] = u.dfo.lag[team].get("uppdaterad", "")
        st = u.dfo.starter(team)
        if st:
            out["startmalvakt"] = dict(namn=st["namn"], status=st.get("status", ""), datum=st.get("datum"))
    return out


def matchrapport(u: Underlag, home_full: str, away_full: str, start) -> dict | None:
    h, a = FULLNAME_TO_ABBR.get(home_full), FULLNAME_TO_ABBR.get(away_full)
    if not h or not a or u is None:
        return None
    rh, ra = lagrapport(u, h, start, True), lagrapport(u, a, start, False)
    fore = pd.Timestamp(start).tz_convert("America/New_York").tz_localize(None).normalize() \
        if pd.Timestamp(start).tzinfo else pd.Timestamp(start).normalize()
    m = u.lag[(u.lag["abbr"] == h) & (u.lag["opp"] == a) & (u.lag["date"] < fore)]
    inbordes = [dict(datum=r.gameDate, hemma=r.homeRoad == "H", gm=int(r.goalsFor), im=int(r.goalsAgainst))
                for r in m.sort_values("date").itertuples()]
    return dict(hemma=rh, borta=ra, inbordes=inbordes)


def _clean(o):
    """Gör rapporten JSON-säker (numpy-typer)."""
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if np.isnan(o) else float(o)
    return o
