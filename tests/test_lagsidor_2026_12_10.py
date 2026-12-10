"""Fliken Lag (2026-12-10): NHL-tabellen, fotbollens ligatabeller och lagsidor. Bara visning."""
import json
from datetime import datetime, timezone

from felodds import dashboard as D
from felodds import lagsidor as L

NU = datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc)


def _st(ab, div, konf, p, **x):
    d = dict(teamAbbrev={"default": ab}, teamName={"default": ab + " lag"}, teamCommonName={"default": ab},
             conferenceName=konf, divisionName=div, gamesPlayed=30, wins=20, losses=8, otLosses=2, goalFor=100,
             goalAgainst=80, points=p, divisionSequence=1, conferenceSequence=1, leagueSequence=1, wildcardSequence=0,
             streakCode="W", streakCount=3, l10Wins=7, l10Losses=2, l10OtLosses=1)
    d.update(x)
    return d


def test_nhl_raderna_kortas_och_sparas(tmp_path):
    rader = [_st(f"T{i:02d}", "Atlantic", "Eastern", 40 - i) for i in range(24)]
    url = []

    def hamta(u):
        url.append(u)
        return {"standings": rader}

    assert L.hamta_nhl(tmp_path, NU, hamta)
    assert url == ["https://api-web.nhle.com/v1/standings/2026-12-09"]
    t = json.loads((tmp_path / "data" / L.NHL_FIL).read_text())
    assert t["sasong"] == "20262027" and len(t["lag"]) == 24
    r = t["lag"][0]
    assert r["ab"] == "T00" and r["m"] == 30 and r["gm"] == 100 and r["im"] == 80 and r["p"] == 40
    assert r["svit"] == "W3" and r["l10"] == [7, 2, 1] and r["div"] == "Atlantic"
    assert not L.hamta_nhl(tmp_path, NU, hamta)        # oförändrad tabell skrivs inte om


def test_nhl_for_fa_lag_eller_fel_andrar_inget(tmp_path):
    assert not L.hamta_nhl(tmp_path, NU, lambda u: {"standings": [_st("A", "x", "y", 1)]})

    def fel(u):
        raise OSError("nere")

    assert not L.hamta_nhl(tmp_path, NU, fel)
    assert not (tmp_path / "data" / L.NHL_FIL).exists()


def test_sasong_och_speldag():
    assert L.sasong("2026-12-10") == "20262027" and L.sasong("2027-03-01") == "20262027"
    assert L.nhl_dag(datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)) == "2026-12-09"


def _rad(dag, h, a, hg, ag, **x):
    r = dict(Date=dag, HomeTeam=h, AwayTeam=a, FTHG=str(hg), FTAG=str(ag), HS="10", AS="8", HST="4", AST="3",
             HC="6", AC="2", HY="1", AY="2", HR="0", AR="1")
    r.update(x)
    return r


def test_ligatabellen_raknar_poang_malskillnad_och_snitt():
    rader = [_rad("01/09/2026", "Arsenal", "Chelsea", 2, 0), _rad("08/09/2026", "Chelsea", "Arsenal", 1, 1),
             _rad("15/09/2026", "Fulham", "Arsenal", 0, 3), _rad("15/09/2026", "Chelsea", "Fulham", 2, 2)]
    ordning, lag, marken = L.liga_tabell(rader)
    namn = [lag[k]["namn"] for k in ordning]
    assert namn == ["Arsenal", "Chelsea", "Fulham"]
    a = lag[ordning[0]]
    assert (a["m"], a["v"], a["o"], a["f"], a["gm"], a["im"], a["p"]) == (3, 2, 1, 0, 6, 1, 7)
    assert a["form"] == "VOV" and a["hem"] == [1, 0, 0] and a["borta"] == [1, 1, 0]
    assert a["snitt"]["hornor"] == [round((6 + 2 + 2) / 3, 1), round((2 + 6 + 6) / 3, 1)]
    assert a["snitt"]["kort"] == [round((1 + 3 + 3) / 3, 1), round((3 + 1 + 1) / 3, 1)]
    senast = a["senaste"][0]          # nyast först: [datum, mot, hemma, gjorda, insläppta, skott ..., kort ...]
    assert senast[:5] == ["2026-09-15", "Fulham", 0, 3, 0] and senast[9:11] == [2, 6]
    assert "Arsenal" in marken and "<span class='lm" in marken["Arsenal"]


def test_saknad_statistik_blir_none_och_raknas_inte():
    _, lag, _ = L.liga_tabell([_rad("01/09/2026", "Lens", "Lille", 1, 0, HC="", AC="")])
    a = next(v for v in lag.values() if v["namn"] == "Lens")
    assert "hornor" not in a["snitt"] and a["senaste"][0][9:11] == [None, None]


def test_vara_spel_per_lag_tar_tips_och_kombobens_men_inte_ovriga(tmp_path):
    spel = [dict(tips=True, match="New Jersey Devils - Detroit Red Wings", home="New Jersey Devils",
                 away="Detroit Red Wings", start="2026-12-10T00:00:00Z", odds=1.87, status=None, val="Över 27.5",
                 familj="shots_team", lag="home", linje=27.5, utfallstyp="OT_OVER",
                 marknad="Antal skott på mål av New Jersey Devils - Inklusive förlängning"),
            dict(match="Boston Bruins - Buffalo Sabres", home="Boston Bruins", away="Buffalo Sabres", odds=1.5),
            dict(niva="kombo", odds=2.4, status="vann", ben=[
                dict(match="Calgary Flames - Vancouver Canucks", home="Calgary Flames", away="Vancouver Canucks",
                     start="2026-12-08T03:00:00Z", val="Över 26.5", familj="shots_team", lag="away", linje=26.5,
                     utfallstyp="OT_OVER", marknad="Antal skott på mål av Vancouver Canucks - Inklusive förlängning")])]
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps({"spel": spel}), encoding="utf-8")
    s = L.spel_per_lag(tmp_path, "hockey", L._nhl_nyckel)
    assert set(s) == {"NJD", "DET", "CGY", "VAN"}
    assert s["NJD"][0]["status"] == "oppen" and s["NJD"][0]["rubrik"].startswith("New Jersey Devils över 27,5")
    assert s["VAN"][0]["kombo"] and s["VAN"][0]["odds"] == 2.4 and s["VAN"][0]["status"] == "vann"
    assert "BOS" not in s


def test_toppspelare_filtrerar_och_godkanner_bara_rena_bildadresser():
    p = [dict(player_name="A", player_type="Forwards", player_match_played="10", player_goals="8", player_assists="2",
              player_image="https://apiv3.apifootball.com/players/1_a.jpg"),
         dict(player_name="B", player_type="Midfielders", player_match_played="12", player_goals="1",
              player_assists="6", player_image="https://evil.example/x.jpg"),
         dict(player_name="C", player_type="Defenders", player_match_played="0", player_goals="3"),
         dict(player_name="D", player_type="Goalkeepers", player_match_played="14"),
         dict(player_name="E", player_type="Defenders", player_match_played="9", player_goals="0", player_assists="0")]
    t = L.toppspelare(p)
    assert [r["namn"] for r in t] == ["A", "B", "D"]
    assert t[0]["bild"].startswith("https://apiv3.apifootball.com/") and t[1]["bild"] == ""


def test_fotbollens_loggor_och_spelare_hamtas_en_gang_i_veckan_utan_nyckel(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "fotboll_startelva_ligor.json").write_text(json.dumps({k: str(i) for i, k in enumerate(
        ["E1", "SP1", "F1", "E0", "I1", "D1"], 1)}))
    anrop = []

    def anropa(nyckel, action, **kw):
        anrop.append(action)
        if action == "get_leagues":
            return [dict(league_id="4", league_logo="https://apiv3.apifootball.com/badges/logo_leagues/152_pl.png")]
        return [dict(team_name="Arsenal", players=[dict(player_name="Saka", player_type="Forwards",
                                                        player_match_played="14", player_goals="6",
                                                        player_assists="4")])]

    assert L.hamta_fotboll(tmp_path, NU, anropa, "hemlig123")
    assert anrop.count("get_teams") == 6 and anrop.count("get_leagues") == 1
    txt = (data / L.FB_FIL).read_text()
    assert "hemlig123" not in txt
    d = json.loads(txt)
    assert d["loggor"] == {"E0": "https://apiv3.apifootball.com/badges/logo_leagues/152_pl.png"}
    assert d["spelare"]["E0"]["Arsenal"][0]["namn"] == "Saka"
    assert not L.hamta_fotboll(tmp_path, NU, anropa, "hemlig123")        # inom en vecka: inga anrop
    assert not L.hamta_fotboll(tmp_path / "x", NU, anropa, "")              # utan nyckel: inget


def test_sidan_har_fliken_lag_i_bada_sporterna(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / L.NHL_FIL).write_text(json.dumps(dict(tid="2026-12-10T06:00+00:00", datum="2026-12-09", sasong="20262027",
                                                  lag=L.nhl_rader([_st("NJD", "Metropolitan", "Eastern", 46)]))))
    hist = data / "fotboll_historik"
    hist.mkdir()
    (hist / "E0_2627.csv").write_text("Date,HomeTeam,AwayTeam,FTHG,FTAG\n01/09/2026,Arsenal,Chelsea,2,0\n")
    html = D.build(tmp_path, user_dir=tmp_path)
    assert "href='#lag'" in html and "id='nhllag'" in html and "id='fotbolllag'" in html
    assert "id='lagdata'" in html and "function lgNhlRita" in html and "@@LAGJS@@" not in html
    blob = html.split("id='lagdata'>", 1)[1].split("</script>", 1)[0]
    d = json.loads(blob)
    assert d["nhl"]["lag"][0]["ab"] == "NJD"
    assert d["fotboll"]["ligor"][0]["namn"] == "Premier League"
    assert "['idag','matcher','system','historik','lag']" in html


def test_spelare_hittas_aven_nar_lagnamnen_skiljer():
    sp = {"Real Sociedad": [1], "Rayo Vallecano": [2], "Espanyol": [3], "Real Madrid": [4], "Bolton Wanderers": [5]}
    assert L._spelare_ord("Sociedad", sp) == [1] and L._spelare_ord("Vallecano", sp) == [2]
    assert L._spelare_ord("Espanol", sp) == [3] and L._spelare_ord("Bolton", sp) == [5]
    assert L._spelare_ord("Levante", sp) == []
