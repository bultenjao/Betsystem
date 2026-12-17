import json
from datetime import date

from felodds import farskhet, nhl_lagmatcher as L


def _box(gid=2025020500, hs=3, as_=2):
    sk = lambda pp: {"forwards": [{"playerId": 1, "toi": "15:00", "powerPlayGoals": pp}], "defense": []}
    return {"id": gid, "gameDate": "2026-12-15", "gameState": "OFF",
            "homeTeam": {"id": 22, "abbrev": "EDM", "score": hs, "sog": 31},
            "awayTeam": {"id": 25, "abbrev": "DAL", "score": as_, "sog": 27},
            "playerByGameStats": {
                "homeTeam": {**sk(1), "goalies": [{"playerId": 10, "toi": "60:00", "starter": True, "shotsAgainst": 27,
                                                   "goalsAgainst": 2, "name": {"default": "S. Skinner"}},
                                                  {"playerId": 11, "toi": "00:00", "starter": False}]},
                "awayTeam": {**sk(0), "goalies": [{"playerId": 20, "toi": "58:30", "starter": True, "shotsAgainst": 31,
                                                   "goalsAgainst": 3, "name": {"default": "J. Oettinger"}}]}}}


RR = {"teamGameStats": [{"category": "powerPlay", "homeValue": "1/3", "awayValue": "0/2"},
                        {"category": "faceoffWinningPctg", "homeValue": 0.55, "awayValue": 0.45},
                        {"category": "hits", "homeValue": 20, "awayValue": 18},
                        {"category": "blockedShots", "homeValue": 12, "awayValue": 9}]}


def test_rader_ur_match():
    lag, mv = L.rader_ur_match({"period": 4}, _box(), RR, {10: "Stuart Skinner"})
    h, a = lag
    assert (h["homeRoad"], h["goalsFor"], h["shotsForPerGame"], h["wins"], h["points"]) == ("H", 3, 31.0, 1, 2)
    assert (a["otLosses"], a["losses"], a["points"]) == (1, 0, 1)
    assert (h["ppOpportunities"], h["powerPlayGoalsFor"], h["timesShorthanded"], h["ppGoalsAgainst"]) == (3, 1, 2, 0)
    assert h["faceoffWinPct"] == 0.55 and h["team"] == "Edmonton Oilers" and h["opp"] == "DAL"
    assert [m["goalieFullName"] for m in mv] == ["Stuart Skinner", "J. Oettinger"]
    assert [m["gamesStarted"] for m in mv] == [1, 1] and mv[0]["timeOnIce"] == 3600


def test_hamta_fyller_luckan_och_slar_ihop(tmp_path):
    s = "20252026"
    (tmp_path / f"nhl_games_{s}.json").write_text(json.dumps([
        {"id": 2025020400, "gameType": 2, "gameStateId": 7, "gameDate": "2026-12-04", "period": 3},
        {"id": 2025020500, "gameType": 2, "gameStateId": 7, "gameDate": "2026-12-15", "period": 4}]))
    (tmp_path / f"nhl_team_games_{s}.json").write_text(json.dumps([
        {"gameId": 2025020400, "gameDate": "2026-12-04", "teamId": 22}]))
    (tmp_path / f"nhl_goalie_starts_{s}.json").write_text(json.dumps([
        {"gameId": 2025020400, "gameDate": "2026-12-04", "playerId": 10, "goalieFullName": "Stuart Skinner"}]))
    anrop = []

    def h(url):
        anrop.append(url)
        if url.endswith("boxscore"):
            return _box()
        if url.endswith("right-rail"):
            return RR
        return {"rosterSpots": [{"playerId": 20, "firstName": {"default": "Jake"}, "lastName": {"default": "Oettinger"}}]}

    assert L.hamta(tmp_path, s, "2026-12-17", hamta=h, paus=0) == 1
    lag = json.loads((tmp_path / f"nhl_team_games_{s}.json").read_text())
    mv = json.loads((tmp_path / f"nhl_goalie_starts_{s}.json").read_text())
    assert [r["gameId"] for r in lag] == [2025020400, 2025020500, 2025020500]
    assert "Jake Oettinger" in {r["goalieFullName"] for r in mv}
    n = len(anrop)
    assert L.hamta(tmp_path, s, "2026-12-17", hamta=h, paus=0) == 0 and len(anrop) == n    # hämtas bara en gång
    assert len(json.loads((tmp_path / f"nhl_team_games_{s}.json").read_text())) == 3       # inga dubbletter


def test_farskhet_ser_kallor_som_star_still(tmp_path):
    (tmp_path / "nhl_games_20252026.json").write_text(json.dumps([{"gameStateId": 7, "gameDate": "2026-12-16"}]))
    (tmp_path / "nhl_team_games_20252026.json").write_text(json.dumps([{"gameDate": "2026-12-05"}]))
    (tmp_path / "nhl_goalie_starts_20252026.json").write_text(json.dumps([{"gameDate": "2026-12-16"}]))
    (tmp_path / "nhl_loggar_2025.json").write_text(json.dumps({"matcher": {"1": {"datum": "2026-12-15"}}}))
    k = farskhet.kontroll(tmp_path, date(2026, 12, 17))
    assert k["efter"] == ["Lagstatistik per match"]
