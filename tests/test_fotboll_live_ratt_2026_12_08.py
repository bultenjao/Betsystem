"""Fotbollens liveläge ska vara rätt (granskningen 2026-12-08, användaren: "100 % rätt annars skrotar vi det").

Strikt matchning mot livelistan (alla pågående matcher i världen), kort ur händelselistan, slutläget för alla
startade matcher med ett anrop vid behov, och sidans regler för status, nyaste källan och okänt läge."""
import json
from datetime import datetime, timezone
from pathlib import Path

from felodds import dashboard
from felodds import fotboll_detalj as FD
from felodds import lagmarken as LM
from felodds.livelage import fotboll_norm, kallans_start, passar


def _d(hemma, borta, liga="E1", start="2026-12-08T19:45:00Z"):
    return dict(hn=LM.livenamn(hemma), an=LM.livenamn(borta), hs=LM.skilj(hemma), as_=LM.skilj(borta), liga=liga, start=start)


def _m(home, away, liga="153", datum="2026-12-08", tid="20:45", status="80"):
    return dict(home=home, away=away, liga=liga, datum=datum, tid=tid, status=status)


def test_skiljande_ord_och_ungdomslag():
    assert "city" in LM.skilj("Bristol City") and "rovers" not in LM.skilj("Bristol City")
    assert not LM.skilj_ok("Bristol Rovers", LM.skilj("Bristol City"))
    assert LM.skilj_ok("Sheffield Utd", LM.skilj("Sheffield United"))
    assert not LM.skilj_ok("Man City", LM.skilj("Manchester United"))
    for n in ("Arsenal W", "Liverpool U21", "Real Madrid II", "Chelsea Women", "Barcelona B"):
        assert LM.ungdom(n), n
    for n in ("West Brom", "Birmingham", "Bolton Wanderers", "Wolves"):
        assert not LM.ungdom(n), n


def test_kallans_tid_ar_svensk_tid():
    assert kallans_start("2026-12-08", "20:45").isoformat() == "2026-12-08T19:45:00+00:00"
    assert kallans_start("2026-07-01", "20:45").isoformat() == "2026-07-01T18:45:00+00:00"


def test_passar_tar_ratt_match_och_avvisar_lockbeten():
    d = _d("West Bromwich Albion", "Cardiff City")
    assert passar(_m("West Brom", "Cardiff"), d)
    assert not passar(_m("West Brom W", "Cardiff W"), d)                      # damlag
    assert not passar(_m("West Brom U21", "Cardiff U21"), d)                  # ungdomslag
    assert not passar(_m("West Brom", "Cardiff", liga="999"), d)              # annan liga
    assert not passar(_m("West Brom", "Cardiff", datum="2026-12-07"), d)      # i går
    assert not passar(_m("West Brom", "Cardiff", tid="16:00"), d)             # mer än tre timmar ifrån
    assert passar(_m("West Brom", "Cardiff", liga=""), d)                     # okänd liga i källan godtas
    b = _d("Bristol City", "Derby County")
    assert not passar(_m("Bristol Rovers", "Derby"), b)
    assert passar(_m("Bristol City", "Derby"), b)
    assert not passar(_m("Sheffield Wednesday", "Millwall"), _d("Sheffield United", "Millwall"))
    assert passar(_m("Millwall", "Sheffield Utd"), _d("Millwall", "Sheffield United"))


def test_fotboll_norm_har_liga_och_kort_ur_handelserna():
    e = dict(match_id="1", match_status="70", match_hometeam_name="A", match_awayteam_name="B", league_id=153,
             match_date="2026-12-08", match_time="20:45",
             cards=[dict(card="yellow card", home_fault="X"), dict(card="yellow card", away_fault="Y"),
                    dict(card="red card", away_fault="Z"), dict(card="yellow card", away_fault="Q")])
    m = fotboll_norm([e])[0]
    assert m["liga"] == "153" and m["gk"] == [1, 2] and m["rk"] == [0, 1]


def _rad(id_, home, away, status, liga="153", tid="20:45", datum="2026-12-08"):
    return dict(match_id=id_, match_status=status, match_hometeam_name=home, match_awayteam_name=away, league_id=liga,
                match_date=datum, match_time=tid, match_hometeam_score="1", match_awayteam_score="0")


def test_uppdatera_dag_ett_anrop_bara_vid_behov(tmp_path: Path):
    (tmp_path / "kommande.json").write_text(json.dumps({"fotboll_startade": {"E1": [
        {"home": "West Bromwich Albion", "away": "Cardiff City", "start": "2026-12-08T19:45:00Z"}]},
        "fotboll": {"E1": [{"home": "Derby County", "away": "Bristol City", "start": "2026-12-09T19:45:00Z"}]}}))
    nu = datetime(2026, 12, 8, 22, 30, tzinfo=timezone.utc)
    anrop = []

    def anropa(nyckel, **par):
        anrop.append(par)
        return [_rad("5", "West Brom", "Cardiff", "Finished"), _rad("6", "West Brom W", "Cardiff W", "Finished"),
                _rad("7", "West Brom", "Cardiff", "Finished", liga="999")]

    assert FD.uppdatera_dag(tmp_path, nu, nyckel="k", anropa=anropa) == 1
    assert len(anrop) == 1 and anrop[0]["action"] == "get_events" and anrop[0]["league_id"] == "153"
    assert anrop[0]["from"] == anrop[0]["to"] == "2026-12-08"           # en liga, matchens datum i svensk tid
    status = json.loads((tmp_path / FD.STATUS).read_text())
    assert status["ligor"] == [dict(liga="E1", svar=3, traffar=1)] and "k" not in json.dumps(status).replace("ligor", "")
    sparat = FD.las(tmp_path)
    assert list(sparat) == ["5"] and sparat["5"]["status"] == "Finished"
    # slutläget finns: inget nytt anrop
    assert FD.uppdatera_dag(tmp_path, nu, nyckel="k", anropa=anropa) == 0 and len(anrop) == 1
    # för tidigt efter avspark (under 105 minuter): inget anrop
    tom = tmp_path / "b"
    tom.mkdir()
    (tom / "kommande.json").write_text((tmp_path / "kommande.json").read_text())
    assert FD.uppdatera_dag(tom, datetime(2026, 12, 8, 21, 0, tzinfo=timezone.utc), nyckel="k", anropa=anropa) == 0
    assert len(anrop) == 1
    # utan nyckel: inget anrop
    assert FD.uppdatera_dag(tom, nu, nyckel="", anropa=anropa) == 0 and len(anrop) == 1


def test_sidans_regler_for_fotbollens_liveläge():
    js = dashboard.KASSA_JS
    # strikt matchning: samma regler som livelage.passar
    for s in ("FBLIG={E1:'153'", "FBSKILJ=new Set(", "function fbMatchar(m,o,exakt)", "fbUng(m.home)", "Math.abs(t-o.start)<=3*36e5"):
        assert s in js, s
    # status: uppehåll, inställd, tilldömd och straffar tolkas rätt ("Suspended" innehåller "pen")
    for s in ("txt:'Uppehåll'", "txt:'Inställd'", "txt:'Tilldömd'", "/after pen|^pen/i", "txt:'Paus före förlängning'"):
        assert s in js, s
    # nyaste källan och okänt läge, fotbollens egen källa och tid
    assert "Resultat inte bekräftat" in js and "LV.fbk='live';LV.fbt=Date.now()" in js
    assert "fbSparaLista(LV.fb,LV.fbt)" in js
    # mållarm bara på färska avläsningar, självmål och straff i båda formaten
    assert "farsk=nu-(c.t||0)<12e4" in js and "FBOG=" in js and "FBPG=" in js
    # bollinnehavet visas bara när passningarna finns och stämmer
    assert "ph+pa<100||Math.abs(h-100*ph/(ph+pa))>8" in js


def test_korten_har_skiljande_ord():
    j = json.loads(dashboard._fnamn_json("Bristol City", "Derby County", "2026-12-09T19:45:00Z", "E1"))
    assert j[5] == ["city"] and j[7] == "E1"


def test_molnkorningen_ger_datamappen():
    # molnkörningens läge är mappen ovanför data/ (som för livelage.hamta); första versionen gav fel mapp
    src = (Path(__file__).resolve().parents[1] / "scripts" / "moln.py").read_text(encoding="utf-8")
    assert 'fotboll_detalj.uppdatera_dag(Path(lage) / "data")' in src
