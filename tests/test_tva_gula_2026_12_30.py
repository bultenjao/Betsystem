"""Två gula som ger rött är 3 kort hos Unibet, inte 4 (apifootball) eller 2 (football-data i England)."""
import json
from datetime import datetime, timezone

import pandas as pd

from felodds import antalsmodell as A
from felodds import berattelse as B
from felodds import fotbollsfiler as FF
from felodds import livelage as L
from felodds import snabbrattning as SR


def _k(sida, namn, typ, tid="50"):
    return {"time": tid, "home_fault": namn if sida == "h" else "", "away_fault": namn if sida == "a" else "",
            "card": typ, "score_info_time": "2nd Half"}


TVA_GULA = [_k("h", "Cantwell", "yellow card", "20"), _k("h", "Cantwell", "yellow card"), _k("h", "Cantwell", "red card"),
            _k("a", "Osborn", "yellow card")]


def _match(kort, stat):
    return {"match_id": "1", "match_status": "Finished", "match_date": "2026-12-26", "match_hometeam_score": "1",
            "match_awayteam_score": "0", "cards": kort,
            "statistics": [{"type": t, "home": h, "away": a} for t, h, a in [("Corners", "4", "5"), *stat]]}


BEN = dict(liga="E1", home="Blackburn", away="Birmingham")


def test_kort_per_spelare():
    assert A.kort_ur_lista(TVA_GULA) == ([3, 1], [1, 0])
    assert A.kort_ur_lista([_k("a", "X", "red card")]) == ([0, 2], [0, 0])                                   # direkt rött
    assert A.kort_ur_lista([_k("a", "X", "yellow card"), _k("a", "X", "red card")]) == ([0, 3], [0, 0])      # gult, sedan rött
    assert A.kort_ur_lista([_k("a", "X", "yellow card"), _k("h", "X", "red card")]) == ([2, 1], [0, 0])      # olika lag
    assert A.kort_ur_lista(None) == ([0, 0], [0, 0])


def test_snabbrattningen_raknar_tre():
    r = SR.rad(_match(TVA_GULA, [("Yellow Cards", "2", "1"), ("Red Cards", "1", "0")]), BEN)
    assert r["kr_h"] == 3 and "kr_a" not in r
    d = A.las_statistik(pd.DataFrame([r]))
    assert d["kort_h"].iloc[0] == 3 and d["kort_a"].iloc[0] == 1


def test_rott_som_saknas_i_statistiken_tas_ur_listan():
    r = SR.rad(_match([_k("a", "X", "red card")], [("Yellow Cards", "0", "0")]), BEN)
    assert A.las_statistik(pd.DataFrame([r]))["kort_a"].iloc[0] == 2


def test_football_data_rattar_inte_om_till_fel_antal(tmp_path):
    r = SR.rad(_match(TVA_GULA, [("Yellow Cards", "2", "1"), ("Red Cards", "1", "0")]), BEN)
    (tmp_path / "fotboll_snabbresultat.json").write_text(json.dumps([dict(r, datum="2026-12-26")]), encoding="utf-8")
    spel = dict(BEN, id="x|fb_kort_lag|2.5|home|OT_OVER", start="2026-12-26T15:00:00+00:00", familj="fb_kort_lag", stat="kort",
                sida="home", linje=2.5, utfallstyp="OT_OVER", odds=1.8, insats=100.0, status="vann", vinst=80.0,
                kalla="apifootball", kortregel=A.KORTREGEL)
    (tmp_path / "spelbok_fotboll.json").write_text(json.dumps(dict(spel=[spel])), encoding="utf-8")
    fd = pd.DataFrame([dict(BEN, datum=pd.Timestamp("2026-12-26"), hy=0.0, hr=1.0, ay=1.0, ar=0.0, hc=4.0, ac=5.0, hg=1.0, ag=0.0)])
    FF.avgor(tmp_path, fd, nu=datetime(2026, 12, 28, 12, tzinfo=timezone.utc))
    s = FF.las_bok(tmp_path)[0]
    assert s["status"] == "vann" and s["faktiskt"] == 3 and s["kontrollerad"] and "omrattad" not in s


def test_rakaren_och_berattelsen():
    m = _match(TVA_GULA, [])
    assert L.fotboll_norm([m])[0]["dg"] == [1, 0]
    det = dict(kort=[dict(t="20", s="h", n="C", k="y", h="1st Half"), dict(t="50", s="h", n="C", k="y", h="2nd Half"),
                     dict(t="50", s="h", n="C", k="r", h="2nd Half")])
    b = B.fotboll_serie(det, dict(stat="kort", sida="home"))
    assert (b["h1"], b["slut"], b["min"]) == (1, 3, [20.0, 50.0, 50.0])


def test_sidan_och_tjansten_anvander_dubbla():
    from pathlib import Path
    rot = Path(__file__).resolve().parents[1]
    assert "-(dg[0]||0)" in (rot / "felodds" / "dashboard.py").read_text(encoding="utf-8")
    assert "gk, rk, dg};" in (rot / "live" / "worker.js").read_text(encoding="utf-8")
