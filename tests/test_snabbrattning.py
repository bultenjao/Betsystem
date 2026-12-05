"""Fotbollsspelen rättas direkt efter matchen mot apifootball.com; football-data är facit (plan avsnitt 54)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import fotbollsfiler as FF, notiser, snabbrattning as SR  # noqa: E402

START = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)


def spel(**k):
    s = dict(id="1|fb_hornor_lag|4.5|away|OT_UNDER", liga="E0", home="Coventry", away="Ipswich", match="Coventry City - Ipswich Town",
             stat="hornor", familj="fb_hornor_lag", sida="away", linje=4.5, utfallstyp="OT_UNDER", odds=1.68, insats=100.0,
             status="oppen", tips=True, val="Ipswich Town under 4.5 hörnor", start=START.isoformat().replace("+00:00", "Z"))
    s.update(k)
    return s


def event(status="Finished", hornor=("6", "3"), **k):
    e = dict(match_id="77", match_date="2026-12-01", match_status=status, match_hometeam_name="Coventry",
             match_awayteam_name="Ipswich", match_hometeam_score="2", match_awayteam_score="1",
             statistics=[{"type": "Corners", "home": hornor[0], "away": hornor[1]}, {"type": "Corners", "home": "0", "away": "0"},
                         {"type": "Yellow Cards", "home": "2", "away": "1"}, {"type": "Shots Total", "home": "14", "away": "9"},
                         {"type": "Shots On Goal", "home": "5", "away": "3"}])
    e.update(k)
    return e


def anropare(ev):
    anrop = []

    def anropa(nyckel, action, **p):
        anrop.append(action)
        if action == "get_leagues":
            return [dict(country_name="England", league_name="Premier League", league_id="152")]
        return ev
    return anropa, anrop


def test_rattas_efter_matchen_och_inte_fore(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    FF.spara_bok(data, [spel(), spel(id="k", niva="kombo", ben=[spel(), spel(id="2", home="Leeds", away="Burnley", match="Leeds - Burnley", start="2026-12-03T20:00:00Z")])])
    anropa, anrop = anropare([event()])
    assert SR.uppdatera(tmp_path, START + timedelta(minutes=60), anropa, "nyckel") == 0 and anrop == []   # matchen pågår
    assert SR.uppdatera(tmp_path, START + timedelta(minutes=130), anropa, "", ) == 0                    # ingen nyckel
    assert SR.uppdatera(tmp_path, START + timedelta(minutes=130), anropa, "nyckel") == 1
    bok = FF.las_bok(data)
    assert bok[0]["status"] == "vann" and bok[0]["kalla"] == "apifootball" and bok[0]["faktiskt"] == 3.0
    assert bok[1]["status"] == "oppen"                     # kombon väntar på sitt andra ben
    sparat = json.loads((data / SR.FIL).read_text(encoding="utf-8"))
    assert sparat[0]["hc"] == 6.0 and sparat[0]["hy"] == 2.0 and sparat[0]["hr"] == 0.0


def test_ej_fardigspelad_eller_utan_statistik_vantar(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    FF.spara_bok(data, [spel()])
    nu = START + timedelta(minutes=130)
    assert SR.uppdatera(tmp_path, nu, anropare([event(status="2nd Half")])[0], "nyckel") == 0
    assert SR.uppdatera(tmp_path, nu, anropare([event(statistics=[])])[0], "nyckel") == 0
    assert SR.uppdatera(tmp_path, nu, anropare([event(match_awayteam_name="Leeds")])[0], "nyckel") == 0
    assert FF.las_bok(data)[0]["status"] == "oppen"
    assert SR.uppdatera(tmp_path, START + timedelta(hours=60), anropare([event()])[0], "nyckel") == 0   # för gammal: football-data


def test_football_data_ar_facit_och_omrattning_aviseras(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    FF.spara_bok(data, [spel(), spel(id="2", away="Ipswich", linje=5.5, val="Ipswich Town under 5.5 hörnor")])
    SR.uppdatera(tmp_path, START + timedelta(minutes=130), anropare([event()])[0], "nyckel")
    assert [s["status"] for s in FF.las_bok(data)] == ["vann", "vann"]
    fd = pd.DataFrame([dict(liga="E0", home="Coventry", away="Ipswich", datum=pd.Timestamp("2026-12-01"), hg=2, ag=1,
                            hc=6, ac=5, hy=2, ay=1, hr=0, ar=0, hs=14, as_=9, hst=5, ast=3)])
    assert FF.avgor(data, fd, START + timedelta(hours=14)) == 2
    bok = FF.las_bok(data)
    assert bok[0]["status"] == "forlorade" and bok[0]["omrattad"] and bok[0]["kontrollerad"] and bok[0]["faktiskt"] == 5.0
    assert bok[1]["status"] == "vann" and bok[1]["kontrollerad"] and "omrattad" not in bok[1]
    assert FF.avgor(data, fd, START + timedelta(hours=15)) == 0            # kontrollen görs en gång
    texter = {h["nyckel"].split("|")[0]: h["text"] for h in notiser.handelser(data, START + timedelta(hours=15))}
    assert "enligt football-data" in texter["omrattad"] and "gick inte in" in texter["omrattad"]


def test_molnet_rattar_i_varje_korning():
    text = (ROOT / "scripts" / "moln.py").read_text(encoding="utf-8")
    assert "snabbrattning.uppdatera(lage)" in text and "not ny_ratt" in text


def test_gula_kort_ur_kortlistan_nar_statistiken_saknar_dem():
    e = event(statistics=[{"type": "Corners", "home": "5", "away": "5"}],
              cards=[dict(card="yellow card", home_fault="A", away_fault=""), dict(card="yellow card", home_fault="", away_fault="B"),
                     dict(card="yellow card", home_fault="", away_fault="C"), dict(card="red card", home_fault="D", away_fault="")])
    r = SR.rad(e, spel())
    assert (r["hy"], r["ay"], r["hr"], r["ar"]) == (1.0, 2.0, 1.0, 0.0)
    utan = SR.rad(event(statistics=[{"type": "Corners", "home": "5", "away": "5"}], cards=[]), spel())
    assert (utan["hy"], utan["ay"], utan["hr"], utan["ar"]) == (0.0, 0.0, 0.0, 0.0)   # tom lista: noll kort (football-data kontrollerar)


# --- Framflyttade och inställda matcher (2026-12-05, Manchester United–Coventry flyttades) ---

def test_framflyttad_match_ger_ogiltigt_och_stryks_ur_kombon(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    leeds = spel(id="2|x", home="Leeds", away="Burnley", match="Leeds - Burnley", odds=1.5, linje=4.5,
                 start="2026-12-01T17:00:00Z")
    FF.spara_bok(data, [spel(), spel(id="k", niva="kombo", odds=2.52, ben=[spel(), leeds])])
    leeds_ev = event(match_id="78", match_hometeam_name="Leeds", match_awayteam_name="Burnley", hornor=("5", "2"))
    anropa, _ = anropare([event(status="Postponed"), leeds_ev])
    SR.uppdatera(tmp_path, START + timedelta(minutes=130), anropa, "nyckel")
    bok = FF.las_bok(data)
    assert bok[0]["status"] == "ogiltigt" and bok[0]["vinst"] == 0.0 and "Postponed" in bok[0]["ogiltig_orsak"]
    k = bok[1]
    assert k["ben"][0]["status"] == "ogiltigt"
    assert k["status"] == "vann" and abs(k["vinst"] - 50.0) < 1e-9 and k["odds_eff"] == 1.5   # bara Leeds-benet räknas
    ogiltiga = json.loads((data / FF.OGILTIGA).read_text(encoding="utf-8"))
    assert ogiltiga[0]["home"] == "Coventry" and ogiltiga[0]["dag"] == "2026-12-01"
    # football-data senare: ändrar inget på ogiltiga spel
    assert FF.avgor(data, pd.DataFrame(columns=["liga", "home", "away", "datum", "hy", "ay", "hr", "ar"]),
                    START + timedelta(days=1)) == 0


def test_bara_framflyttad_match_i_kallan_rattas_utan_statistik(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    FF.spara_bok(data, [spel()])
    anropa, _ = anropare([event(status="Postponed", statistics=[])])
    assert SR.uppdatera(tmp_path, START + timedelta(minutes=130), anropa, "nyckel") == 1
    assert FF.las_bok(data)[0]["status"] == "ogiltigt"


def test_inget_resultat_efter_fem_dygn_ger_ogiltigt_bara_mot_facit(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    FF.spara_bok(data, [spel()])
    tom = pd.DataFrame(columns=["liga", "home", "away", "datum", "hy", "ay", "hr", "ar"])
    assert FF.avgor(data, tom, START + timedelta(days=4)) == 0                          # väntar fortfarande
    assert FF.avgor(data, tom, START + timedelta(days=6), kalla="apifootball") == 0     # snabbkällan avgör aldrig så
    assert FF.avgor(data, tom, START + timedelta(days=6)) == 1
    s = FF.las_bok(data)[0]
    assert s["status"] == "ogiltigt" and s["ogiltig_orsak"].startswith("inget resultat")
    assert FF.sammanfatta(FF.las_bok(data))["ogiltiga"] == 1


def test_avbruten_och_installd_kanns_igen():
    assert SR.ej_spelad({"match_status": "Postponed"}) and SR.ej_spelad({"match_status": "Cancelled"})
    assert SR.ej_spelad({"match_status": "Abandoned"})
    assert SR.ej_spelad({"match_status": "Finished"}) is None and SR.ej_spelad({"match_status": "80"}) is None
