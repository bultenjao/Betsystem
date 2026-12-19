import json
from datetime import datetime, timedelta, timezone

from felodds import pinnacle_spelare as PS

NU = datetime(2026, 12, 20, 20, 0, tzinfo=timezone.utc)


def _svar():
    o = lambda m, d, n, pt, pr: dict(name=n, description=d, point=pt, price=pr)
    return {"bookmakers": [{"key": "pinnacle", "markets": [
        {"key": "player_shots_on_goal", "outcomes": [o(0, "Connor McDavid", "Over", 3.5, 1.80), o(0, "Connor McDavid", "Under", 3.5, 2.05)]},
        {"key": "player_points", "outcomes": [o(0, "Connor McDavid", "Over", 0.5, 1.30), o(0, "Connor McDavid", "Under", 0.5, 3.60)]}]}]}


def test_chans_utan_marginal_for_tipsets_sida():
    rr = PS.rader(_svar())
    under = PS.chans(rr, dict(familj="player_shots", linje=3.5, deltagare="Connor McDavid", utfallstyp="OT_UNDER"))
    po = (1 / 1.80) / (1 / 1.80 + 1 / 2.05)
    assert abs(under["p"] - round(1 - po, 4)) < 1e-9
    poang = PS.chans(rr, dict(familj="player_points", linje=1, deltagare="Connor McDavid", utfallstyp="OT_YES"))
    assert poang["punkt"] == 0.5 and poang["p"] > 0.7
    assert PS.chans(rr, dict(familj="player_shots", linje=2.5, deltagare="Connor McDavid", utfallstyp="OT_OVER")) is None


def test_behov_forsta_och_slut():
    start = NU + timedelta(hours=3)
    assert PS.behov({}, "A - B", start, NU) == "forsta"
    assert PS.behov({}, "A - B", NU + timedelta(hours=10), NU) is None
    st = {"matcher": {"A - B": {"forsta": (NU - timedelta(hours=2)).isoformat()}}}
    assert PS.behov(st, "A - B", NU + timedelta(minutes=40), NU) == "slut"
    assert PS.behov(st, "A - B", start, NU) is None


def test_bokfor_sparar_pa_singel_och_kombons_ben(tmp_path):
    x = dict(match="A - B", val="Connor McDavid skott Under 3.5", familj="player_shots")
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps({"spel": [dict(x), dict(niva="kombo", ben=[dict(x)])]}))
    st = {"tips": {PS.nyckel(x): {"forsta": {"p": 0.53}, "slut": {"p": 0.55}}}}
    assert PS.bokfor(tmp_path, st) == 4
    d = json.loads((tmp_path / "spelbok_mojliga.json").read_text())["spel"]
    assert d[0]["p_pinnacle"] == 0.53 and d[1]["ben"][0]["p_pinnacle_slut"] == 0.55


def test_inget_anrop_utan_spelartips(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "senaste_matchdag.json").write_text(json.dumps({"tips": [dict(familj="shots_team", match="A - B")]}))
    assert PS.hamta(tmp_path, tmp_path, NU)["hamtade"] == 0
