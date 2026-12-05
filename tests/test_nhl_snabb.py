"""Hockeyns lagspel rättas direkt efter matchen mot NHL:s öppna API (2026-12-05)."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import avgorande as AV, nhl_snabb as NS  # noqa: E402
from felodds.spelbok import Spelbok  # noqa: E402

START = datetime(2026, 12, 5, 18, 0, tzinfo=timezone.utc)


def score(state="OFF", hs=3, as_=2, typ="REG"):
    return dict(games=[dict(id=2025020999, gameType=2, gameState=state, gameDate="2026-12-05",
                            startTimeUTC="2026-12-05T18:00:00Z", season=20252026, gameOutcome=dict(lastPeriodType=typ),
                            homeTeam=dict(abbrev="MTL", score=hs), awayTeam=dict(abbrev="FLA", score=as_))])


def hamtare(state="OFF", box_state="OFF", sog=(27, 31)):
    anrop = []

    def hamta(url):
        anrop.append(url)
        if "/score/" in url:
            return score(state) if url.endswith("2026-12-05") else dict(games=[])
        return dict(gameState=box_state, homeTeam=dict(sog=sog[0]), awayTeam=dict(sog=sog[1]))
    return hamta, anrop


def bok(tmp_path, *spel):
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    sb = Spelbok(path=data / "spelbok_mojliga.json")
    for s in spel:
        sb.spel.append(dict(dict(insats=100.0, utfall=None, home="Montreal Canadiens", away="Florida Panthers",
                                 match="Montreal Canadiens - Florida Panthers", start="2026-12-05T18:00:00Z"), **s))
    sb.save()
    return data / "spelbok_mojliga.json"


TOT = dict(familj="shots_total", val="Under 55.5", odds=1.88, linje=55.5, marknadslinje=55.5, utfallstyp="OT_UNDER",
           marknad="Antal skott på mål - Inklusive förlängning")


def test_rattas_tre_timmar_efter_nedslapp_och_inte_fore(tmp_path):
    p = bok(tmp_path, TOT)
    hamta, anrop = hamtare()
    assert NS.uppdatera(tmp_path, START + timedelta(hours=2), hamta) == 0 and anrop == []    # matchen pågår: inga anrop
    nu = START + AV.VANTA_EFTER_START + timedelta(minutes=5)
    import felodds.avgorande
    orig = felodds.avgorande.pd.Timestamp.now
    try:      # _nhl_lagskott jämför med klockan: låt den visa samma tid som körningen
        felodds.avgorande.pd.Timestamp.now = staticmethod(lambda tz=None: felodds.avgorande.pd.Timestamp(nu))
        assert NS.uppdatera(tmp_path, nu, hamta) == 1
    finally:
        felodds.avgorande.pd.Timestamp.now = orig
    s = Spelbok.load(p).spel[0]
    assert s["status"] == "forlorade" and s["utfall"] == -100.0 and "58 skott" in s["forklaring"] and "NHL" in s["forklaring"]
    assert AV.BOXSKOTT is None or AV.BOXSKOTT.__name__ != "boxskott"      # återställd efter körningen


def test_vantar_utan_officiell_statistik_och_rattar_inte_spelarspel(tmp_path):
    p = bok(tmp_path, TOT, dict(familj="player_shots", val="Över 2.5", odds=1.9, linje=2.5, deltagare="Nick Suzuki",
                                utfallstyp="OT_OVER"))
    hamta, _ = hamtare(box_state="FINAL")
    nu = START + timedelta(hours=4)
    assert NS.uppdatera(tmp_path, nu, hamta) == 0
    assert all(s.get("utfall") is None for s in Spelbok.load(p).spel)
    assert NS.att_ratta(Spelbok.load(p).spel, nu)[0]["familj"] == "shots_total"        # spelarspelet väntar på MoneyPuck


def test_vinnare_rattas_mot_resultatet(tmp_path):
    p = bok(tmp_path, dict(familj="ml", val="Montreal Canadiens", odds=2.1, utfallstyp="OT_ONE", deltagare="Montreal Canadiens"))
    hamta, _ = hamtare()
    assert NS.uppdatera(tmp_path, START + timedelta(hours=4), hamta) == 1
    s = Spelbok.load(p).spel[0]
    assert s["status"] == "vann" and abs(s["utfall"] - 110.0) < 1e-9
