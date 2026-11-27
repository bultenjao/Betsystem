import pandas as pd
import pytest

from felodds.matchrapport import Underlag, lagrapport, matchrapport


def _lag(n=12):
    rows = []
    for k in range(n):
        d = pd.Timestamp("2026-11-01") + pd.Timedelta(days=2 * k)
        for team, opp, hr, gf, ga in (("Colorado Avalanche", "VGK", "H", 3, 1 + k % 3),
                                      ("Vegas Golden Knights", "COL", "R", 1 + k % 3, 3)):
            win = gf > ga
            rows.append(dict(gameId=1000 + k, gameDate=str(d.date()), teamId=1, team=team, opp=opp, homeRoad=hr,
                             goalsFor=gf, goalsAgainst=ga, shotsForPerGame=30.0, shotsAgainstPerGame=28.0,
                             faceoffWinPct=0.5, wins=int(win), losses=int(not win and k % 2 == 0),
                             otLosses=int(not win and k % 2 == 1), points=2 * int(win) + int(not win and k % 2 == 1),
                             ppOpportunities=4, powerPlayGoalsFor=1, shGoalsAgainst=0, timesShorthanded=5,
                             ppGoalsAgainst=1, shGoalsFor=0, blockedShots=14, hits=20, giveaways=8, takeaways=6))
    lag = pd.DataFrame(rows)
    lag["abbr"] = lag["team"].map({"Colorado Avalanche": "COL", "Vegas Golden Knights": "VGK"})
    lag["date"] = pd.to_datetime(lag["gameDate"])
    mv = pd.DataFrame([dict(gameId=1000 + k, gameDate=str((pd.Timestamp("2026-11-01") + pd.Timedelta(days=2 * k)).date()),
                            playerId=1 if k < 11 else 2, goalieFullName="Ettan Ett" if k < 11 else "Tvåan Två",
                            teamAbbrev="COL", gamesStarted=1, timeOnIce=3600, shotsAgainst=30, goalsAgainst=2)
                       for k in range(12)])
    mv["date"] = pd.to_datetime(mv["gameDate"])
    return Underlag(lag=lag, malvakter=mv)


def test_lagrapport_nyckeltal_och_bara_tidigare_matcher():
    u = _lag()
    r = lagrapport(u, "COL", "2026-11-23", hemma=True)          # matcher 2026-11-01 ... 2026-11-21 (11 st)
    assert r["sasong"]["matcher"] == 11 and r["senaste"]["matcher"] == 10
    assert r["sasong"]["pp"] == pytest.approx(11 / 44) and r["sasong"]["bp"] == pytest.approx(1 - 11 / 55)
    assert len(r["form"]) == 10 and r["vila_dagar"] == 2 and not r["back_to_back"]
    # matchdagens egen match (och senare) får aldrig vara med
    r2 = lagrapport(u, "COL", "2026-11-21", hemma=True)
    assert r2["sasong"]["matcher"] == 10


def test_malvaktsbyte_syns():
    u = _lag()
    r = lagrapport(u, "COL", "2026-11-25", hemma=True)           # sista matchen (11-23) startade tvåan
    assert any("målvaktsbyte" in s for s in r["signaler"])
    assert r["malvakter"][0]["namn"] == "Ettan Ett" and r["malvakter"][0]["starter"] == 11


def test_matchrapport_inbordes():
    m = matchrapport(_lag(), "Colorado Avalanche", "Vegas Golden Knights", "2026-11-26T00:00:00Z")
    assert len(m["inbordes"]) == 12 and m["hemma"]["lag"] == "COL" and m["borta"]["lag"] == "VGK"
