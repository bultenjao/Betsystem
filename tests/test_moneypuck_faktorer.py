import numpy as np
import pandas as pd
import pytest

from felodds.backtest import ablation_runs
from felodds.moneypuck import GOALIE_PRIOR_HOURS, goalie_pregame, missing_pregame, team_game_stats


# ------------------------------------------------------------------ lagstatistik
def test_team_game_stats_pp_och_lagkoder():
    rows = []
    for ha, team, opp, xg, sog, pp_time, ppg in (("HOME", "L.A", "N.J", 3.1, 33, 240.0, 1), ("AWAY", "N.J", "L.A", 2.0, 25, 120.0, 0)):
        rows.append(dict(gameId=1, situation="all", playerTeam=team, opposingTeam=opp, home_or_away=ha,
                         xGoalsFor=xg, shotsOnGoalFor=sog, goalsFor=3, iceTime=3600.0))
        rows.append(dict(gameId=1, situation="5on4", playerTeam=team, opposingTeam=opp, home_or_away=ha,
                         xGoalsFor=0.5, shotsOnGoalFor=4, goalsFor=ppg, iceTime=pp_time))
    s = team_game_stats(pd.DataFrame(rows)).loc[1]
    assert (s["hxg"], s["axg"], s["hsog"], s["asog"]) == (3.1, 2.0, 33, 25)
    assert (s["hpp_opp"], s["hpp_g"], s["app_opp"], s["app_g"]) == (2.0, 1, 1.0, 0)


# ------------------------------------------------------------------ målvakter
def _goalie(gid, date, pid, team, ha, xg, goals, icetime=3600.0):
    return dict(gameId=gid, gameDate=date, playerId=pid, playerTeam=team, home_or_away=ha, situation="all",
                icetime=icetime, xGoals=xg, goals=goals)


def _goalie_frames(g2_goals=0):
    # Lag A: ordinarie målvakt 1 räddar mycket mer än väntat i match 1 och 2; i match 3 står reserven 2.
    g = [_goalie(1, 20251001, 1, "AAA", "HOME", 4.0, 0), _goalie(1, 20251001, 9, "BBB", "AWAY", 3.0, 3),
         _goalie(2, 20251003, 1, "AAA", "AWAY", 4.0, g2_goals), _goalie(2, 20251003, 9, "BBB", "HOME", 3.0, 3),
         # match 3: startern 2 byts ut efter 20 minuter, målvakt 1 spelar 40 (mest istid men inte starter)
         _goalie(3, 20251005, 2, "AAA", "HOME", 1.0, 3, 1200.0), _goalie(3, 20251005, 1, "AAA", "HOME", 1.0, 0, 2400.0),
         _goalie(3, 20251005, 9, "BBB", "AWAY", 3.0, 3)]
    starts = pd.DataFrame([dict(game_id=1, starter=1, team="AAA"), dict(game_id=1, starter=9, team="BBB"),
                           dict(game_id=2, starter=1, team="AAA"), dict(game_id=2, starter=9, team="BBB"),
                           dict(game_id=3, starter=2, team="AAA"), dict(game_id=3, starter=9, team="BBB")])
    return pd.DataFrame(g), starts


def test_goalie_pregame_bara_tidigare_matcher_och_riktig_starter():
    g, starts = _goalie_frames()
    out = goalie_pregame(g, starts)
    assert out.loc[1, "home_goalie_gsax"] == 0.0                       # ingen historik före första matchen
    assert out.loc[2, "away_goalie_gsax"] == pytest.approx(4.0 / (1 + GOALIE_PRIOR_HOURS))
    # match 3: startern är reserven 2 (utan historik), inte målvakt 1 som hade mest istid
    assert out.loc[3, "home_goalie_gsax"] == 0.0
    assert out.loc[3, "home_goalie_rel"] < 0                           # sämre än lagets vanliga målvakt


def test_goalie_pregame_paverkas_inte_av_matchens_eget_utfall():
    a = goalie_pregame(*_goalie_frames(g2_goals=0))
    b = goalie_pregame(*_goalie_frames(g2_goals=9))
    assert a.loc[2, "away_goalie_gsax"] == b.loc[2, "away_goalie_gsax"]   # match 2 ser inte sitt eget utfall
    assert a.loc[1].equals(b.loc[1])


# ------------------------------------------------------------------ frånvaro
def _skater_frames():
    rows = []
    stars = {10: 3.0, 11: 1.0, 12: -1.0}   # gameScore per match
    for k in range(8):
        gid, date = 100 + k, 20251001 + k
        lineup_a = [10, 11, 12] if k < 6 else [11, 12]       # spelare 10 saknas i match 6 och 7
        if k == 7:
            lineup_a = [10, 11]                             # 10 tillbaka, 12 (svag) saknas
        for pid in lineup_a:
            rows.append(dict(playerId=pid, gameId=gid, season=2025, playerTeam="AAA", home_or_away="HOME",
                             gameDate=date, situation="all", gameScore=stars[pid]))
        rows.append(dict(playerId=20, gameId=gid, season=2025, playerTeam="BBB", home_or_away="AWAY",
                         gameDate=date, situation="all", gameScore=0.5))
    return pd.DataFrame(rows)


def test_missing_pregame_viktar_efter_spelarvarde():
    out = missing_pregame(_skater_frames())
    assert (out.loc[100:104, "home_missing"] == 0).all()     # ingen saknas (och för få matcher i början)
    assert out.loc[106, "home_missing"] > 1.0                  # stjärnan saknas
    assert out.loc[107, "home_missing"] == 0.0                 # bara en spelare med negativt värde saknas


def test_missing_pregame_lagbyte_raknas_inte():
    s = _skater_frames()
    # spelare 10 byter till BBB efter match 105 och spelar där i match 106 (samma dag som AAA)
    s.loc[(s.playerId == 10) & (s.gameId >= 106), "playerTeam"] = "BBB"
    s.loc[(s.playerId == 10) & (s.gameId >= 106), "home_or_away"] = "AWAY"
    s = s[~((s.playerId == 10) & (s.gameId == 107) & (s.playerTeam == "AAA"))]
    extra = pd.DataFrame([dict(playerId=10, gameId=108, season=2025, playerTeam="BBB", home_or_away="AWAY",
                               gameDate=20251009, situation="all", gameScore=3.0),
                          dict(playerId=11, gameId=108, season=2025, playerTeam="AAA", home_or_away="HOME",
                               gameDate=20251009, situation="all", gameScore=1.0)])
    out = missing_pregame(pd.concat([s, extra]))
    # match 106: senaste matchen FÖRE dagen var för AAA -> räknas som frånvaro den dagen
    assert out.loc[106, "home_missing"] > 1.0
    # match 108: senast spelat för BBB -> inte frånvarande för AAA längre
    assert out.loc[108, "home_missing"] == 0.0   # 12 saknas också, men har negativt värde


# ------------------------------------------------------------------ ablation
def test_ablation_runs_behaller_bara_faktorer_som_hjalper():
    rng = np.random.default_rng(0)
    n = 3000
    signal = rng.normal(size=n)
    y = (rng.random(n) < 1 / (1 + np.exp(-0.8 * signal))).astype(int)
    idx = pd.RangeIndex(n)

    def run(feats):
        z = 0.8 * signal if "bra" in feats else np.zeros(n)
        if "brus" in feats:
            z = z + rng.normal(scale=0.01, size=n)
        return pd.DataFrame({"p": 1 / (1 + np.exp(-z)), "y": y}, index=idx)

    tab, preds = ablation_runs(run, ["bra", "brus"], "p", "y", q=0.2)
    t = tab.set_index("faktor")
    assert bool(t.loc["bra", "behall"]) and t.loc["bra", "ki_lag"] > 0
    assert not bool(t.loc["brus", "behall"])
    assert set(preds) == {None, "bra", "brus"}


def test_variantlogg_raknar_omkorning_en_gang(tmp_path):
    from felodds.evaluate import VariantLog
    log = VariantLog(tmp_path / "v.json")
    log.add("a", {"x": 1, "g": ["vila"]}, {"ll": 0.69})
    log.add("a", {"x": 1, "g": ["vila"]}, {"ll": 0.69})   # samma variant körd igen
    log.add("a", {"x": 2, "g": ["vila"]}, {"ll": 0.68})   # annan parameter = ny variant
    log.add("b", {"x": 1, "g": ["vila"]}, {"ll": 0.70})
    assert log.count() == 3
