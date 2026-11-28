"""Faktorer ur MoneyPucks matchfiler och NHL:s målvaktsstarter, utan läckage.

Data: MoneyPuck.com (fritt för icke-kommersiellt bruk, krediteras) och NHL.com.

Tre byggstenar, alla med en rad per match (gameId) och kolumner för hemma- och bortalag:

1. team_game_stats    – matchens egen statistik (xG, skott på mål, power play). Det är UTFALL:
                        de används bara via rullande medel över tidigare matcher i features.py.
2. goalie_pregame     – startmålvaktens värde FÖRE matchen: krympt GSAx per 60 minuter från
                        målvaktens tidigare matcher, samt skillnaden mot lagets vanliga målvakt.
3. missing_pregame    – summerat spelarvärde för ordinarie spelare som inte är med i matchen.
                        Spelarvärdet är ett tidsviktat snitt av MoneyPucks gameScore från
                        spelarens tidigare matcher.

Antaganden som gör 2 och 3 till en övre gräns för faktorernas nytta: startmålvakten och
uppställningen anses kända före nedsläpp (bekräftad starter och laguppställning på matchdagen).
Startern tas från NHL:s gamesStarted, inte från "mest istid", eftersom en utbytt målvakt annars
skulle märka förlustmatcher med reservens värde (läckage via utfallet).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .ingest import MONEYPUCK_TEAM_CODES

# Förregistrerade parametrar (ändras inte efter att resultaten setts).
GOALIE_HALF_LIFE_GAMES = 40     # tidsviktning av målvaktens tidigare matcher
GOALIE_PRIOR_HOURS = 15.0       # krympning mot 0 (ligasnitt) motsvarande 15 hela matcher
TEAM_GOALIE_HALF_LIFE = 10      # lagets "vanliga" målvakt: tidsviktat snitt av tidigare starters värde
PLAYER_HALF_LIFE_GAMES = 20     # spelarvärde (gameScore)
PLAYER_PRIOR_GAMES = 5.0        # krympning av spelarvärdet mot 0
REGULAR_WINDOW = 10             # ordinarie = spelat minst REGULAR_MIN av lagets senaste REGULAR_WINDOW matcher
REGULAR_MIN = 5


def _codes(s: pd.Series) -> pd.Series:
    return s.replace(MONEYPUCK_TEAM_CODES)


# ------------------------------------------------------------------ 1. lagstatistik per match
def team_game_stats(all_teams: pd.DataFrame) -> pd.DataFrame:
    """En rad per match: hxg, axg, hsog, asog, hpp_opp, hpp_g, app_opp, app_g.

    PP-tillfällen finns inte i filen; istid i 5 mot 4 delat med 120 sekunder används som mått.
    """
    d = all_teams[all_teams["situation"].isin(["all", "5on4", "5on5"])].copy()
    d["team"] = _codes(d["playerTeam"])
    d["opp"] = _codes(d["opposingTeam"])
    d = d[d["team"] != d["opp"]]
    a = d[d["situation"] == "all"].drop_duplicates(["gameId", "home_or_away"], keep=False)
    p = d[d["situation"] == "5on4"].drop_duplicates(["gameId", "home_or_away"], keep=False)
    a = a.set_index(["gameId", "home_or_away"])
    p = p.set_index(["gameId", "home_or_away"])
    out = pd.DataFrame({
        "hxg": a["xGoalsFor"].xs("HOME", level=1), "axg": a["xGoalsFor"].xs("AWAY", level=1),
        "hsog": a["shotsOnGoalFor"].xs("HOME", level=1), "asog": a["shotsOnGoalFor"].xs("AWAY", level=1),
        "hpp_opp": p["iceTime"].xs("HOME", level=1) / 120.0, "hpp_g": p["goalsFor"].xs("HOME", level=1),
        "app_opp": p["iceTime"].xs("AWAY", level=1) / 120.0, "app_g": p["goalsFor"].xs("AWAY", level=1),
    })
    # faktorbanken (plan avsnitt 28): fler mått per lag och match, om kolumnerna finns i filen
    f = d[d["situation"] == "5on5"].drop_duplicates(["gameId", "home_or_away"], keep=False).set_index(["gameId", "home_or_away"])
    for namn, (tabell, kolumn) in BANK.items():
        if kolumn in tabell_for(tabell, a, f).columns:
            t = tabell_for(tabell, a, f)[kolumn]
            out["h" + namn], out["a" + namn] = t.xs("HOME", level=1), t.xs("AWAY", level=1)
    out.index.name = "game_id"
    return out.dropna(subset=["hxg", "axg"])


# namn i games (utan h/a) -> (situation, kolumn i MoneyPucks fil). "For" = laget självt, "Against" = motståndaren.
BANK = {
    "_x5f": ("5on5", "scoreVenueAdjustedxGoalsFor"), "_x5a": ("5on5", "scoreVenueAdjustedxGoalsAgainst"),
    "_hdf": ("all", "highDangerxGoalsFor"), "_hda": ("all", "highDangerxGoalsAgainst"),
    "_caf": ("all", "scoreAdjustedShotsAttemptsFor"), "_caa": ("all", "scoreAdjustedShotsAttemptsAgainst"),
    "_fow": ("all", "faceOffsWonFor"), "_fol": ("all", "faceOffsWonAgainst"),
    "_penf": ("all", "penaltiesFor"), "_pena": ("all", "penaltiesAgainst"),
    "_hitf": ("all", "hitsFor"), "_hita": ("all", "hitsAgainst"),
    "_tk": ("all", "takeawaysFor"), "_gv": ("all", "giveawaysFor"),
    "_gf_all": ("all", "goalsFor"), "_ga_all": ("all", "goalsAgainst"), "_xga_all": ("all", "xGoalsAgainst"),
    "_rbf": ("all", "reboundxGoalsFor"), "_rba": ("all", "reboundxGoalsAgainst"),
    "_blf": ("all", "blockedShotAttemptsFor"), "_bla": ("all", "blockedShotAttemptsAgainst"),
}
BANK_KOLUMNER = tuple(dict.fromkeys(k for _, k in BANK.values()))


def tabell_for(situation: str, alla: pd.DataFrame, fem: pd.DataFrame) -> pd.DataFrame:
    return fem if situation == "5on5" else alla


# ------------------------------------------------------------------ 2. målvakter
def read_goalie_starts(paths: list[str | Path]) -> pd.DataFrame:
    rows = [r for p in paths for r in json.loads(Path(p).read_text())]
    s = pd.DataFrame(rows)
    return s[s["gamesStarted"] == 1][["gameId", "playerId", "teamAbbrev"]].rename(
        columns={"gameId": "game_id", "playerId": "starter", "teamAbbrev": "team"})


def _ew_prior(values: np.ndarray, weights: np.ndarray, half_life: float) -> tuple[np.ndarray, np.ndarray]:
    """Tidsviktade summor av TIDIGARE rader (raden själv ingår inte)."""
    decay = 0.5 ** (1 / half_life)
    sv = sw = 0.0
    out_v, out_w = np.empty(len(values)), np.empty(len(values))
    for i, (v, w) in enumerate(zip(values, weights)):
        out_v[i], out_w[i] = sv, sw
        sv = decay * sv + v
        sw = decay * sw + w
    return out_v, out_w


def goalie_pregame(goalies: pd.DataFrame, starts: pd.DataFrame) -> pd.DataFrame:
    """Per match: home_goalie_gsax, away_goalie_gsax, home_goalie_rel, away_goalie_rel.

    goalie_gsax: startmålvaktens krympta GSAx/60 före matchen (positivt = räddar mer än väntat).
    goalie_rel:  starterns värde minus lagets tidsviktade snitt av tidigare starters värde.
                 Fångar när reserven står, vilket lagets styrkemått (Elo, målmodell) inte ser.
    """
    g = goalies[goalies["situation"] == "all"].reset_index(drop=True)
    g["team"] = _codes(g["playerTeam"])
    g["gsax"] = g["xGoals"] - g["goals"]
    g["hours"] = g["icetime"] / 3600.0
    g = g.sort_values(["gameDate", "gameId"])
    parts = []
    for _, d in g.groupby("playerId", sort=False):
        sv, sw = _ew_prior(d["gsax"].to_numpy(float), d["hours"].to_numpy(float), GOALIE_HALF_LIFE_GAMES)
        parts.append(pd.DataFrame({"rating": sv / (sw + GOALIE_PRIOR_HOURS)}, index=d.index))
    g = g.join(pd.concat(parts))
    s = starts.merge(g[["gameId", "playerId", "home_or_away", "gameDate", "rating"]],
                     left_on=["game_id", "starter"], right_on=["gameId", "playerId"], how="inner")
    s = s.rename(columns={"rating": "gsax"})
    s = s.sort_values(["gameDate", "game_id"])
    rel = []
    for _, d in s.groupby("team", sort=False):
        ones = np.ones(len(d))
        sv, sw = _ew_prior(d["gsax"].to_numpy(float), ones, TEAM_GOALIE_HALF_LIFE)
        base = np.where(sw > 0, sv / np.where(sw > 0, sw, 1), 0.0)
        rel.append(pd.Series(d["gsax"].to_numpy() - base, index=d.index))
    s["rel"] = pd.concat(rel)
    s = s.drop_duplicates(["game_id", "home_or_away"], keep=False).set_index(["game_id", "home_or_away"])
    out = pd.DataFrame({
        "home_goalie_gsax": s["gsax"].xs("HOME", level=1), "away_goalie_gsax": s["gsax"].xs("AWAY", level=1),
        "home_goalie_rel": s["rel"].xs("HOME", level=1), "away_goalie_rel": s["rel"].xs("AWAY", level=1),
    })
    out.index.name = "game_id"
    return out


# ------------------------------------------------------------------ 3. frånvaro
def missing_pregame(skaters: pd.DataFrame) -> pd.DataFrame:
    """Per match: home_missing, away_missing = summerat värde för ordinarie spelare som saknas.

    Ordinarie: spelat minst REGULAR_MIN av lagets senaste REGULAR_WINDOW matcher SAMMA säsong, och
    spelarens senaste match före dagens datum spelades för just det laget (annars har han bytt lag).
    Värde: krympt tidsviktat gameScore-snitt efter spelarens senaste match före dagens datum. Bara
    positiva värden räknas, så att en svag spelares frånvaro inte blir en fördel. Säsongsgränsen gör
    att sommarens övergångar inte räknas som frånvaro.
    """
    s = skaters[skaters["situation"] == "all"].copy()
    s["team"] = _codes(s["playerTeam"])
    s["date"] = pd.to_datetime(s["gameDate"].astype(str), format="%Y%m%d")
    s = s.sort_values(["date", "gameId"]).reset_index(drop=True)
    decay = 0.5 ** (1 / PLAYER_HALF_LIFE_GAMES)
    hist = {}  # spelare -> (datum, lag, värde efter matchen)
    for pid, d in s.groupby("playerId", sort=False):
        sv = sw = 0.0
        post = np.empty(len(d))
        for i, v in enumerate(d["gameScore"].to_numpy(float)):
            sv, sw = decay * sv + v, decay * sw + 1.0
            post[i] = sv / (sw + PLAYER_PRIOR_GAMES)
        hist[pid] = (d["date"].to_numpy(), d["team"].to_numpy(), post)

    def before(pid, date):
        dates, teams, post = hist[pid]
        k = np.searchsorted(dates, np.datetime64(date), side="left") - 1
        return (None, 0.0) if k < 0 else (teams[k], post[k])

    rows = []
    for (_, team), d in s.groupby(["season", "team"], sort=False):
        lineups = d.groupby("gameId")["playerId"].apply(frozenset)
        games = d.drop_duplicates("gameId").sort_values(["date", "gameId"])
        history = []
        for gid, date, ha in zip(games["gameId"], games["date"], games["home_or_away"]):
            counts = {}
            for lu in history[-REGULAR_WINDOW:]:
                for pid in lu:
                    counts[pid] = counts.get(pid, 0) + 1
            now = lineups[gid]
            miss = 0.0
            for pid, c in counts.items():
                if c < REGULAR_MIN or pid in now:
                    continue
                last_team, value = before(pid, date)
                if last_team == team:
                    miss += max(value, 0.0)
            rows.append((gid, ha, miss))
            history.append(now)
    m = pd.DataFrame(rows, columns=["game_id", "ha", "missing"]).drop_duplicates(["game_id", "ha"], keep=False)
    m = m.set_index(["game_id", "ha"])["missing"]
    out = pd.DataFrame({"home_missing": m.xs("HOME", level=1), "away_missing": m.xs("AWAY", level=1)})
    out.index.name = "game_id"
    return out


# ------------------------------------------------------------------ ihopslagning
def attach(games: pd.DataFrame, raw_dir: str | Path, years=(2024, 2025, 2026)) -> pd.DataFrame:
    """Lägger till MoneyPuck-kolumnerna på games (nyckel game_id). Saknade matcher får NaN."""
    raw = Path(raw_dir)
    mp = raw / "moneypuck"
    cols = ["gameId", "situation", "playerTeam", "opposingTeam", "home_or_away", "xGoalsFor", "shotsOnGoalFor",
            "goalsFor", "iceTime"]
    finns = set(pd.read_csv(mp / "all_teams.csv", nrows=0).columns)
    cols += [k for k in BANK_KOLUMNER if k in finns and k not in cols]
    teams = pd.read_csv(mp / "all_teams.csv", usecols=cols)
    teams = teams[teams["gameId"] >= years[0] * 1_000_000]
    gl = pd.concat([pd.read_csv(mp / f"goalies_{y}.zip", usecols=["playerId", "gameId", "playerTeam", "home_or_away",
                                                                    "gameDate", "situation", "icetime", "xGoals", "goals"])
                    for y in years])
    sk = pd.concat([pd.read_csv(mp / f"skaters_{y}.zip", usecols=["playerId", "gameId", "season", "playerTeam",
                                                                    "home_or_away", "gameDate", "situation", "gameScore"])
                    for y in years])
    starts = read_goalie_starts(sorted(raw.glob("nhl_goalie_starts_*.json")))
    extra = team_game_stats(teams).join(goalie_pregame(gl, starts), how="left").join(missing_pregame(sk), how="left")
    return games.join(extra, on="game_id")
