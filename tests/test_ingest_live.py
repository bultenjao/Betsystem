import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from felodds.flagging import classify, find_combos
from felodds.ingest import classify_market, nhl_schedule_games, read_kambi, save_snapshot
from felodds.live import GameInput, TeamStats, evaluate_game, lambdas_from_team_stats
from felodds.odds import devig
from felodds.players import PlayerInput
from felodds.report import render

FIX = Path(__file__).parent / "fixtures" / "kambi_sample.json"


@pytest.fixture(scope="module")
def offers():
    return read_kambi(FIX)


def test_read_kambi(offers):
    assert {"kriterium_en", "odds", "linje", "deltagare"} <= set(offers.columns)
    assert (offers["odds"] > 1).all()
    assert offers["home"].iloc[0] == "Washington Capitals"


def test_market_mapping():
    assert classify_market("Match Odds - Regular Time") == ("reg_1x2", None)
    assert classify_market("Total Goals by Florida Panthers - Regular Time") == ("team_total_reg", "Florida Panthers")
    assert classify_market("Player to score at least 2 points - Including Overtime") == ("player_points", "2")
    assert classify_market("Något okänt") == (None, None)


def test_bookmaker_margin_in_sample(offers):
    m = offers[offers["kriterium_en"] == "Match Odds - Regular Time"]["odds"].to_numpy()
    assert len(m) == 3
    assert devig(m, "shin").sum() == pytest.approx(1)


def test_lambdas_from_team_stats():
    h = TeamStats(22, 3.59, 3.91, 29.2, 27.0, 3.6, 4.9, 0.878, 14)
    a = TeamStats(25, 3.24, 2.96, 29.1, 25.4, 3.4, 3.0, 0.894, 13)
    lh, la, sh, sa = lambdas_from_team_stats(h, a)
    assert 2.5 < lh < 4.5 and 2.5 < la < 4.5 and 22 < sh < 33


def test_evaluate_game_and_report(offers, tmp_path):
    reinhart = PlayerInput("Sam Reinhart", "F", 79, 25 * 20, [6, 1, 2, 2, 4], [19.3, 19.3, 19.2, 20.6, 17.2])
    g = GameInput("Washington Capitals", "Florida Panthers", 3.3, 3.45, 27.4, 28.4,
                  players={"Sam Reinhart": (reinhart, "första kedjan, PP1")})
    bets = evaluate_game(g, offers)
    assert len(bets) > 20
    assert all(0 < b.p < 1 and b.se > 0 for b in bets)
    # komplementära utfall i samma marknad summerar till ~1
    reg = [b for b in bets if b.marknad.startswith("Match Odds")]
    assert sum(b.p for b in reg) == pytest.approx(1, abs=1e-6)
    cl = classify(bets)
    html = render(cl, find_combos(bets))
    assert "obevisade" in html and "Spelpaus" in html and "Stödlinjen" in html
    s = save_snapshot(offers.head(5), tmp_path, "unibet-manuell")
    assert pd.read_csv(s)["hamtad"].notna().all()


def test_nhl_schedule_parser(tmp_path):
    sample = {"games": [{"id": 1, "gameType": 2, "gameState": "OFF", "gameDate": "2025-01-01", "season": 20242025,
                         "homeTeam": {"abbrev": "BOS", "score": 3}, "awayTeam": {"abbrev": "TOR", "score": 2},
                         "gameOutcome": {"lastPeriodType": "OT"}},
                        {"id": 2, "gameType": 2, "gameState": "OFF", "gameDate": "2025-01-01", "season": 20242025,
                         "homeTeam": {"abbrev": "NYR", "score": 1}, "awayTeam": {"abbrev": "NJD", "score": 4},
                         "gameOutcome": {"lastPeriodType": "REG"}}]}
    p = tmp_path / "s.json"
    p.write_text(json.dumps(sample))
    g = nhl_schedule_games([p]).set_index("game_id")
    assert (g.loc[1, "hg_reg"], g.loc[1, "ag_reg"], g.loc[1, "outcome"]) == (2, 2, "OT")
    assert g.loc[2, "home_win"] == False and g.loc[2, "hg_reg"] == 1
