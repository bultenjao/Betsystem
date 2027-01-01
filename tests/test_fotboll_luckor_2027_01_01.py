"""Spelade matcher som football-datas filer ännu saknar räknas in samma dag (Sheffield United, 29 december 2026)."""
import json
from datetime import datetime, timedelta, timezone

import pandas as pd

from felodds import fotboll_luckor as LU
from felodds import fotbollsmodell as M
from felodds import kalibrering as KAL

NU = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
LAG = ["Derby", "Sheffield United", "Burnley", "Man United"]


def _mapp(tmp_path, rader=()):
    mapp = tmp_path / "fotboll_historik"
    mapp.mkdir(exist_ok=True)
    rubrik = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,Referee,HS,AS,HST,AST,HC,AC,HY,AY,HR,AR\n"
    bas = ["E1,26/12/2026,Sheffield United,Burnley,1,0,H,R Ricardo,10,9,4,3,4,5,1,2,0,0",
           "E1,20/12/2026,Derby,Man United,1,0,H,R Ricardo,10,9,4,3,4,5,1,2,0,0", *rader]
    (mapp / "E1_2627.csv").write_text(rubrik + "\n".join(bas) + "\n", encoding="utf-8")
    return mapp


def _match(hemma="Derby", borta="Sheffield Utd", status="Finished", stat=None):
    stat = stat or dict(Corners=(3, 5), **{"Shots Total": (13, 15), "Shots On Goal": (4, 4), "Yellow Cards": (0, 2)})
    return dict(match_id="1", match_status=status, match_date="2026-12-29", match_hometeam_name=hemma, match_awayteam_name=borta,
                match_hometeam_score="2", match_awayteam_score="2", match_referee="Ruebyn Ricardo, England", cards=[],
                statistics=[dict(type=k, home=str(a), away=str(b)) for k, (a, b) in stat.items()])


def _hamta(tmp_path, svar, nu=NU):
    return LU.hamta(tmp_path, nu, lambda key, **p: svar, "hemlig-nyckel", ligor=("E1",))["E1"]


def test_matchen_som_filen_saknar_raknas_in(tmp_path):
    mapp = _mapp(tmp_path)
    assert LU.brister(mapp, {"E1"}) == ["E1 kunde inte kontrolleras (inte hämtad)"]
    x = _hamta(tmp_path, [_match(), _match("Burnley", "Derby", status="")])       # en ospelad match räknas aldrig
    assert (x["spelade"], x["egna"], x["saknas"]) == (1, 1, []) and LU.brister(mapp, {"E1"}) == []
    d = M.las_historik(mapp, ligor=("E1",), egna=True)
    r = d.iloc[-1]
    assert len(d) == 3 and (r.home, r.away, r.hc, r.ac, r.res) == ("Derby", "Sheffield United", 3, 5, "D")
    assert r.datum == pd.Timestamp("2026-12-29")
    assert len(M.las_historik(mapp, ligor=("E1",))) == 2                         # rättningen och proven: bara football-data
    assert "hemlig" not in (mapp / LU.FIL).read_text(encoding="utf-8")


def test_football_data_gar_fore_nar_matchen_kommer_dar(tmp_path):
    mapp = _mapp(tmp_path)
    _hamta(tmp_path, [_match()])
    d = KAL.Domare(mapp)
    assert d.antal[("E1", "R Ricardo")] == 3 and d.summa[("E1", "R Ricardo")] == 8
    _mapp(tmp_path, ["E1,29/12/2026,Derby,Sheffield United,2,2,D,R Ricardo,13,15,4,4,3,6,0,2,0,0"])
    d = M.las_historik(mapp, ligor=("E1",), egna=True)
    assert len(d) == 3 and d.iloc[-1].ac == 6 and KAL.Domare(mapp).antal[("E1", "R Ricardo")] == 3
    assert LU.csv_rader(mapp, "E1", "2627", {("Derby", "Sheffield United")}) == []


def test_det_som_inte_gar_att_fylla_sags_till(tmp_path):
    mapp = _mapp(tmp_path)
    x = _hamta(tmp_path, [_match("Okänt FC"), _match(stat=dict(Corners=(3, 5)))])
    assert x["egna"] == 1 and x["saknas"] == ["Okänt FC - Sheffield Utd", "Derby - Sheffield Utd (delar av statistiken)"]
    r = M.las_historik(mapp, ligor=("E1",), egna=True).iloc[-1]
    assert r.ac == 5 and r.hs != r.hs                                            # hörnorna räknas, skotten gissas inte
    assert LU.brister(mapp, {"E1", "E0"})[0].startswith("E0 kunde inte")


def test_ett_fel_hos_kallan_behaller_matcherna_och_provas_igen(tmp_path):
    mapp = _mapp(tmp_path)
    _hamta(tmp_path, [_match()])
    gjort = []
    LU.hamta(tmp_path, NU + timedelta(hours=1), lambda key, **p: gjort.append(1) or [], "n", ligor=("E1",))
    assert not gjort                                                             # högst var tredje timme
    senare = NU + timedelta(hours=4)
    assert _hamta(tmp_path, {"fel": "HTTP 500"}, senare)["fel"] == "HTTP 500"
    assert len(json.loads((mapp / LU.FIL).read_text(encoding="utf-8"))["rader"]) == 1
    assert LU.brister(mapp, {"E1"}) == ["E1 kunde inte kontrolleras (HTTP 500)"]
    assert _hamta(tmp_path, [_match()], senare + timedelta(minutes=20))["egna"] == 1


def test_lagnamnen_som_apifootball_forkortar():
    lag = {"Man United", "Man City", "Ath Madrid", "Real Madrid", "La Coruna", "M'gladbach", "Schalke 04"}
    assert [LU.lagnamn(x, lag) for x in ("Manchester Utd", "Atl. Madrid", "Dep. A Coruna", "B. Monchengladbach", "Schalke", "Leeds")] \
        == ["Man United", "Ath Madrid", "La Coruna", "M'gladbach", "Schalke 04", None]


def test_fliken_lag_far_med_omgangen(tmp_path):
    from felodds import lagsidor
    _mapp(tmp_path)
    _hamta(tmp_path, [_match()])
    d = lagsidor.fotboll_data(tmp_path, NU)["ligor"][0]
    derby = next(x for x in d["lag"].values() if x["namn"] == "Derby")
    assert derby["m"] == 2 and derby["senaste"][0][0] == "2026-12-29" and d["senast"] == "2026-12-29"
