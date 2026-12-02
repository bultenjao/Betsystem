"""NHL:s resultat hämtas ur api-web när statistik-API:t inte svarar (upptäckt 2026-12-02)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hamta_nhl as H  # noqa: E402


def match(gid, state, hs=None, as_=None, typ="REG", per=3, gtype=2):
    g = dict(id=gid, season=20262027, gameType=gtype, startTimeUTC="2026-12-02T03:00:00Z", easternUTCOffset="-05:00",
             gameState=state, gameScheduleState="OK", homeTeam=dict(id=24, score=hs), awayTeam=dict(id=30, score=as_),
             periodDescriptor=dict(number=per, periodType=typ))
    if state in ("OFF", "FINAL"):
        g["gameOutcome"] = dict(lastPeriodType=typ)
    return g


def test_schemat_blir_samma_form_som_statistik_api():
    vecka = dict(gameWeek=[dict(date="2026-12-01", games=[match(2026020443, "OFF", 4, 5, "OT", 4), match(2026010001, "OFF", 1, 0, gtype=1)]),
                           dict(date="2026-12-02", games=[match(2026020445, "FUT", per=1)])])
    ut = H.fran_schema(vecka)
    assert [g["id"] for g in ut] == [2026020443, 2026020445]             # försäsongen tas inte med
    a, b = ut
    assert a == dict(id=2026020443, easternStartTime="2026-12-01T22:00:00", gameDate="2026-12-01", gameNumber=443,
                     gameScheduleStateId=1, gameStateId=7, gameType=2, homeScore=4, homeTeamId=24, period=4, season=20262027,
                     visitingScore=5, visitingTeamId=30)
    assert b["gameStateId"] == 1 and b["homeScore"] == 0 and b["period"] == 1


def test_hela_sasongen_vecka_for_vecka_och_reserv_vid_fel(monkeypatch, tmp_path):
    veckor = {"2026-09-20": dict(gameWeek=[], nextStartDate="2026-10-07", regularSeasonEndDate="2027-04-15"),
              "2026-10-07": dict(gameWeek=[dict(date="2026-10-07", games=[match(2026020001, "OFF", 2, 1)])],
                                 nextStartDate="2027-04-20")}
    anrop = []

    def hamta(url):
        anrop.append(url)
        return veckor[url.rsplit("/", 1)[1]]
    monkeypatch.setattr(H.time, "sleep", lambda s: None)
    ut = H.fetch_nhl_web("20262027", hamta)
    assert [g["id"] for g in ut] == [2026020001] and len(anrop) == 2       # slutar efter grundseriens sista dag
    # statistik-API:t svarar 400: schemat används i stället, och filen får samma namn som förut
    import urllib.error
    monkeypatch.setattr(H, "OUT", tmp_path)

    def fel(season):
        raise urllib.error.HTTPError("x", 400, "Invalid filter", {}, None)
    monkeypatch.setattr(H, "fetch_nhl", fel)
    monkeypatch.setattr(H, "fetch_nhl_web", lambda s: ut)
    monkeypatch.setattr(H, "download", lambda *a, **k: (tmp_path / "nhl_teams.json").write_text("{}"))
    monkeypatch.setattr(H, "fetch_team_games", lambda s: [])
    monkeypatch.setattr(H, "fetch_goalie_games", lambda s: [])
    H.hamta_nhl(["20262027"], forny=True)
    assert (tmp_path / "nhl_games_20262027.json").read_text().startswith('[{"id": 2026020001')
