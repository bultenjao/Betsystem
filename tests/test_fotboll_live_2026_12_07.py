"""Fotbollens tipsmatcher live och Matchstatistik, borttagen sidfot och granskningstid (2026-12-07)."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from felodds import dashboard, fotboll_detalj as FD

ROOT = Path(__file__).resolve().parents[1]


def _event(**andra):
    e = {"match_id": "812313", "match_date": "2026-12-07", "match_time": "16:00", "match_status": "52",
         "match_hometeam_name": "Wrexham", "match_awayteam_name": "Portsmouth",
         "match_hometeam_score": "1", "match_awayteam_score": "0",
         "match_hometeam_halftime_score": "1", "match_awayteam_halftime_score": "0",
         "match_hometeam_system": "3-4-2-1", "match_awayteam_system": "4-2-3-1", "match_referee": "R. Madley, England",
         "match_stadium": "Racecourse Ground",
         "goalscorer": [{"time": "8", "home_scorer": "C. Doyle", "home_assist": "K. Moore", "away_scorer": "", "away_assist": "",
                         "score": "1 - 0", "info": "", "score_info_time": "1st Half"}],
         "cards": [{"time": "14", "home_fault": "D. Imray", "away_fault": "", "card": "yellow card", "score_info_time": "1st Half"},
                   {"time": "70", "home_fault": "", "away_fault": "I. Mohamed", "card": "red card", "score_info_time": "2nd Half"}],
         "substitutions": {"home": [{"time": "45", "substitution": "B. Sheaf | M. James"}], "away": []},
         "statistics": [{"type": "Corners", "home": "1", "away": "5"}, {"type": "Ball Possession", "home": "0%", "away": "0%"},
                        {"type": "Ball Possession", "home": "42%", "away": "58%"}, {"type": "Corners", "home": "9", "away": "9"}],
         "lineup": {"home": {"starting_lineups": [{"lineup_player": "Callum Doyle", "lineup_number": "2", "lineup_position": "3"}],
                             "substitutes": [], "coach": [{"lineup_player": "Phil Parkinson"}]},
                    "away": {"starting_lineups": [], "substitutes": [], "coach": []}},
         "APIkey": "hemlig"}
    e.update(andra)
    return e


def test_detalj_har_handelser_statistik_och_elva_utan_nyckel():
    d = FD.detalj(_event())
    assert d["mal"] == [dict(t="8", s="h", n="C. Doyle", a="K. Moore", sc="1 - 0", i="", h="1st Half")]
    assert [k["k"] for k in d["kort"]] == ["y", "r"] and d["kort"][1]["s"] == "a"
    assert d["byten"] == [dict(t="45", s="h", ut="B. Sheaf", inn="M. James")]
    stat = {t: (h, a) for t, h, a in d["stat"]}
    assert stat["Corners"] == ("1", "5")                     # första raden gäller
    assert stat["Ball Possession"] == ("42%", "58%")         # tom rad (0 % mot 0 %) ersätts av den senare
    assert d["elva"]["h"]["start"] == [["2", "Callum Doyle", "3"]] and d["elva"]["h"]["tranare"] == "Phil Parkinson"
    assert "hemlig" not in json.dumps(d)


def test_spara_behaller_kand_elva_och_rensar_gamla(tmp_path):
    nu = datetime(2026, 12, 7, 17, tzinfo=timezone.utc)
    FD.spara(tmp_path, [_event()], nu)
    utan = _event(lineup={"home": {"starting_lineups": []}, "away": {"starting_lineups": []}}, match_status="Finished")
    gammal = _event(match_id="1", match_date="2026-12-01")
    assert FD.spara(tmp_path, [utan, gammal], nu) == 2
    d = FD.las(tmp_path)
    assert set(d) == {"812313"} and d["812313"]["status"] == "Finished"
    assert d["812313"]["elva"]["h"]["start"]                 # elvan från före avspark ligger kvar


def test_cloudflare_tjansten_har_detaljvagen_ur_samma_hamtning():
    js = (ROOT / "live" / "worker.js").read_text(encoding="utf-8")
    assert "/fotboll/<match_id>" in js and "fotbollDetalj" in js
    assert js.count("action=get_events&match_live=1") == 1   # en enda livehämtning, delad av båda vägarna


def _bygg(tmp_path, minuter_sedan=50, status="52"):
    d = tmp_path / "data"
    d.mkdir()
    nu = datetime.now(timezone.utc)
    start = (nu - timedelta(minutes=minuter_sedan)).isoformat(timespec="seconds")
    bok = [dict(id="t1", match="Wrexham - Portsmouth", home="Wrexham", away="Portsmouth", liga="E1", start=start, tips=True,
                status="oppen", stat="hornor", sida="away", linje=5.5, odds=1.7, insats=100)]
    (d / "spelbok_fotboll.json").write_text(json.dumps(dict(spel=bok)), encoding="utf-8")
    FD.spara(d, [_event(match_status=status, match_date=nu.strftime("%Y-%m-%d"))], nu)
    (d / "fotboll_marknad.json").write_text(json.dumps(dict(datum=nu.strftime("%Y-%m-%d"), tid=nu.isoformat(timespec="minutes"),
                                                            matcher=[dict(match="A - B", start=nu.isoformat())], granskade=12, tips=[], kombos=[])), encoding="utf-8")
    return dashboard.build(ROOT, user_dir=tmp_path)


def test_tipsmatchen_far_livekort_och_matchstatistik(tmp_path):
    html = _bygg(tmp_path)
    assert "<article class='fmk mk tipmatch'" in html and "data-kort='WRE|POR'" in html
    assert "class='nlmer fbstat' hidden" in html and "data-rd='elva'" in html
    fbdet = html.split("id='fbdet'>", 1)[1].split("</script>", 1)[0]
    assert json.loads(fbdet)["812313"]["mal"][0]["n"] == "C. Doyle"


def test_ingen_sidfot_spelansvar_under_teknik_och_granskad_tid_i_fotbollen(tmp_path):
    html = _bygg(tmp_path)
    assert "<footer>" not in html and "Logga ut" not in html and "giltigt svar" not in html
    assert "Data: MoneyPuck.com, NHL.com" not in html and "ingen fördel mot marknaden är bevisad" not in html
    assert html.count("class='spelansvar'") == 2 and "Stödlinjen 020-81 91 00" in html
    fot = dashboard._fotbollsfiler(tmp_path / "data")["uppladdning"]
    assert "Granskade <b>" in fot


def test_skriptet_skapar_fotbollens_tillstand_fore_livekoden():
    js = dashboard.KASSA_JS
    # livekoden anropar fbRita direkt vid start: tillståndet måste finnas före (annars ReferenceError)
    assert js.index("const FB={det:{}") < js.index("ritaLive();uppdateraLive();setInterval(uppdateraLive,1e4)")
    assert js.index("const FBTYP=") < js.index("ritaLive();uppdateraLive();setInterval(uppdateraLive,1e4)")
