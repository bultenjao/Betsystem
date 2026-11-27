import importlib.util
from pathlib import Path

import pandas as pd

from felodds.ingest import moneypuck_games

ROOT = Path(__file__).resolve().parents[1]


def _rad(game_id, team, opp, ha, gf, xg=1.0, situation="all"):
    return dict(gameId=game_id, gameDate=20261010, playerTeam=team, opposingTeam=opp, home_or_away=ha,
                season=2026, xGoalsFor=xg, goalsFor=gf, shotsOnGoalFor=30, penaltiesAgainst=3, situation=situation)


def test_moneypuck_games_rensar_trasiga_rader_och_lagkoder(tmp_path):
    rows = [
        _rad(1, "L.A", "N.J", "HOME", 3, 2.5), _rad(1, "N.J", "L.A", "AWAY", 2, 1.5),
        _rad(1, "L.A", "N.J", "HOME", 9, situation="5on5"),          # annan situation ignoreras
        # Trasig match som i källfilen 2011: ett lag står som både lag och motståndare.
        _rad(2, "WPG", "ARI", "AWAY", 1), _rad(2, "ARI", "ARI", "AWAY", 4),
        # Två hemmarader för samma match: tvetydigt, tas bort.
        _rad(3, "S.J", "T.B", "HOME", 1), _rad(3, "T.B", "S.J", "HOME", 2), _rad(3, "T.B", "S.J", "AWAY", 2),
    ]
    p = tmp_path / "all_teams.csv"
    pd.DataFrame(rows).to_csv(p, index=False)
    g = moneypuck_games(p)
    assert list(g["game_id"]) == [1]
    r = g.iloc[0]
    assert (r["home"], r["away"], r["hg_total"], r["ag_total"]) == ("LAK", "NJD", 3, 2)
    assert (r["hxg"], r["axg"]) == (2.5, 1.5)


def _hamta():
    spec = importlib.util.spec_from_file_location("hamta_nhl", ROOT / "scripts" / "hamta_nhl.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_moneypuck_fillista_bara_listade_nedladdningar():
    files = _hamta().moneypuck_files(["2024", "2025", "2026"])
    names = [n for _, n in files]
    assert names == ["all_teams.csv", "goalies_2024.zip", "goalies_2025.zip", "goalies_2026.zip",
                     "skaters_2024.zip", "skaters_2025.zip", "skaters_2026.zip"]
    for url, _ in files:
        assert url.startswith(("https://moneypuck.com/moneypuck/playerData/careers/gameByGame/",
                               "https://peter-tanner.com/moneypuck/downloads/seasonPlayersSummary/"))
