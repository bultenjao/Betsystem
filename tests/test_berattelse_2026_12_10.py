"""Spelets berättelse efter matchen (2026-12-10, plan avsnitt 60; bara visning)."""
import json
from datetime import datetime, timezone

from felodds import berattelse as B
from felodds import dashboard as D
from felodds import livelage as LL

NU = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)


def _play(typ, per, tid, lag, **d):
    return dict(typeDescKey=typ, timeInPeriod=tid, periodDescriptor=dict(number=per, periodType="REG" if per <= 3 else "OT"),
                details=dict(eventOwnerTeamId=lag, **d))


def _pbp(hem_skott: int, bort_skott: int = 5):
    plays = []
    for i in range(hem_skott):        # jämnt över tre perioder
        per, sek = divmod(i * 3600 // hem_skott, 1200)
        plays.append(_play("shot-on-goal", per + 1, f"{sek // 60:02d}:{sek % 60:02d}", 1, shootingPlayerId=7))
    for i in range(bort_skott):
        plays.append(_play("shot-on-goal", 1, f"{i:02d}:30", 2))
    plays.append(_play("goal", 3, "19:00", 1, scoringPlayerId=7, assist1PlayerId=8))
    plays.append(dict(typeDescKey="shot-on-goal", timeInPeriod="00:00",
                      periodDescriptor=dict(number=5, periodType="SO"), details=dict(eventOwnerTeamId=1)))
    return dict(gameState="OFF", homeTeam=dict(id=1, abbrev="CAR"), awayTeam=dict(id=2, abbrev="NYR"), plays=plays,
                rosterSpots=[dict(playerId=7, firstName={"default": "Sebastian"}, lastName={"default": "Aho"}, teamId=1),
                             dict(playerId=8, firstName={"default": "Seth"}, lastName={"default": "Jarvis"}, teamId=1)])


def test_hockeyserien_raknar_lagets_skott_och_mal_men_inte_straffar():
    ber = B.hockey_serie(_pbp(29), dict(familj="shots_team", lag="home"))
    assert len(ber["t"]) == 30 and sum(ber["per"]) == 30 and ber["slut"] == 3600
    tot = B.hockey_serie(_pbp(29), dict(familj="shots_total"))
    assert len(tot["t"]) == 35
    spelare = B.hockey_serie(_pbp(29), dict(familj="player_points", deltagare="Seth Jarvis"))
    assert spelare["t"] == [3540]


def test_texten_anger_skottet_och_tiden_som_passerade_linjen():
    ber = B.hockey_serie(_pbp(29), dict(familj="shots_team", lag="home"))
    ber.update(off=30.0, ok=True)
    txt = B.text(ber, 27.5, True)
    assert txt.startswith("Linjen passerades med 28:e skottet, P3 ") and "Per period: P1 10 · P2 10 · P3 10" in txt
    assert B.text(ber, 30.5, True).startswith("Slutade 30, 1 från de 31 som behövdes.")
    assert B.text(ber, 33.5, False).startswith("Slutade 30, 3 under taket på 33.")
    assert B.text(ber, 30.5, False).startswith("Slutade 30, precis på taket.")
    assert B.text(ber, 29.5, True).startswith("Linjen passerades med 30:e skottet")


def test_avviker_play_by_play_fran_rattningen_sags_inget_om_vilket_skott():
    ber = B.hockey_serie(_pbp(29), dict(familj="shots_team", lag="home"))
    ber.update(off=31.0, ok=False)           # NHL:s officiella siffra skiljer sig
    txt = B.text(ber, 27.5, True)
    assert txt == "Slutade 31, 3 fler än de 28 som behövdes."
    assert "Per period" not in txt


def test_hockey_sparar_berattelsen_pa_avgjorda_tips(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    spel = [dict(match="Carolina Hurricanes - NY Rangers", home="Carolina Hurricanes", away="NY Rangers",
                 start="2026-12-09T00:00:00Z", familj="shots_team", lag="home", val="Över 27.5", linje=27.5,
                 utfallstyp="OT_OVER", odds=1.8, insats=100.0, tips=True, status="vann", utfall=80.0,
                 forklaring="30 skott på mål (NYR 0–6 CAR; NHL)", tid="t", beskrivning="x"),
            dict(match="Carolina Hurricanes - NY Rangers", home="Carolina Hurricanes", away="NY Rangers",
                 start="2026-12-09T00:00:00Z", familj="shots_team", lag="home", val="Över 29.5", linje=29.5,
                 odds=1.8, insats=100.0, tips=True, tid="t", beskrivning="y")]       # öppet: rörs inte
    (data / "spelbok_mojliga.json").write_text(json.dumps({"spel": spel}), encoding="utf-8")
    anrop = []

    def hamta(url):
        anrop.append(url)
        if "/score/" in url:
            return dict(games=[dict(id=2026020490, homeTeam=dict(abbrev="CAR"), awayTeam=dict(abbrev="NYR"),
                                    startTimeUTC="2026-12-09T00:00:00Z")])
        return _pbp(29)
    assert B.hockey(tmp_path, NU, hamta) == 1
    sparat = json.loads((data / "spelbok_mojliga.json").read_text(encoding="utf-8"))
    sparat = sparat["spel"] if isinstance(sparat, dict) else sparat
    assert sparat[0]["berattelse"]["ok"] is True and sparat[0]["berattelse"]["off"] == 30.0
    assert "berattelse" not in sparat[1]
    assert sum("play-by-play" in u for u in anrop) == 1
    anrop.clear()
    assert B.hockey(tmp_path, NU, hamta) == 0 and anrop == []         # en gång per spel


def test_misslyckat_forsok_raknas_och_ger_upp_efter_tre(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    spel = [dict(match="Carolina Hurricanes - NY Rangers", home="Carolina Hurricanes", away="NY Rangers",
                 start="2026-12-09T00:00:00Z", familj="shots_team", lag="home", val="Över 27.5", linje=27.5, odds=1.8,
                 insats=100.0, tips=True, status="vann", utfall=80.0, tid="t", beskrivning="x")]
    (data / "spelbok_mojliga.json").write_text(json.dumps({"spel": spel}), encoding="utf-8")

    def hamta(url):
        raise OSError("nere")
    for _ in range(5):
        B.hockey(tmp_path, NU, hamta)
    sparat = json.loads((data / "spelbok_mojliga.json").read_text(encoding="utf-8"))
    sparat = sparat["spel"] if isinstance(sparat, dict) else sparat
    assert sparat[0]["berattelse_forsok"] == 3


MATCH = {"id": "1", "status": "Finished", "datum": "2026-12-09", "home": "Southampton", "away": "Burnley",
         "hm": "1", "am": "1", "hth": "0", "hta": "0",
         "mal": [{"t": "63", "s": "h"}, {"t": "90+6", "s": "a"}],
         "kort": [{"t": "16", "s": "h", "k": "y", "h": "1st Half"}, {"t": "34", "s": "h", "k": "y", "h": "1st Half"},
                  {"t": "62", "s": "a", "k": "y", "h": "2nd Half"}, {"t": "87", "s": "h", "k": "y", "h": "2nd Half"}],
         "stat": [["Corners", "8", "3"], ["Shots Total", "22", "15"]], "stat1": [["Corners", "5", "1"], ["Shots Total", "9", "6"]]}


def test_fotboll_halvtid_och_minuter():
    h = B.fotboll_serie(MATCH, dict(stat="hornor", sida="home"))
    assert (h["h1"], h["slut"]) == (5.0, 8.0)
    assert B.text(dict(h, off=8.0), 5.5, True) == "Halvtid 5, slut 8. Linjen passerades i andra halvlek."
    assert B.text(dict(h, off=8.0), 4.5, True) == "Halvtid 5, slut 8. Linjen passerades redan i första halvlek."
    k = B.fotboll_serie(MATCH, dict(stat="kort", sida="home"))
    assert (k["h1"], k["slut"], k["min"]) == (2.0, 3.0, [16.0, 34.0, 87.0])
    assert B.text(dict(k, off=3.0), 2.5, False) == "Halvtid 2, slut 3. Linjen passerades i minut 87."
    m = B.fotboll_serie(MATCH, dict(stat="mal", sida=None))
    assert m["min"] == [63.0, 90.6] and B.text(dict(m, off=2.0), 1.5, True).endswith("minut 90+6.")
    assert B.text(dict(k, off=3.0), 4.5, False) == "Halvtid 2, slut 3. 1 under taket på 4."


def test_fotboll_sparar_ur_matchdetaljen_utan_anrop(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    bok = [dict(id="a", tips=True, niva="mojligt", match="Southampton - Burnley", liga="E1", home="Southampton",
                away="Burnley", start="2026-12-09T20:00:00Z", familj="fb_hornor_lag", stat="hornor", sida="home",
                linje=5.5, utfallstyp="OT_OVER", odds=1.8, insats=100.0, status="vann", vinst=80.0, faktiskt=8.0)]
    (data / "spelbok_fotboll.json").write_text(json.dumps({"spel": bok}), encoding="utf-8")
    (data / "fotboll_matchdetalj.json").write_text(json.dumps({"1": MATCH}), encoding="utf-8")
    (data / "fotboll_snabbresultat.json").write_text(json.dumps([dict(liga="E1", home="Southampton", away="Burnley",
                                                                    datum="2026-12-09", match_id="1")]), encoding="utf-8")
    assert B.fotboll(tmp_path, NU) == 1
    from felodds import fotbollsfiler as FF
    assert FF.las_bok(data)[0]["berattelse"]["h1"] == 5.0


def test_avgjort_kortet_och_historiken_visar_kurvan(tmp_path):
    ber = B.hockey_serie(_pbp(29), dict(familj="shots_team", lag="home"))
    ber.update(off=30.0, ok=True)
    spel = [dict(match="Carolina Hurricanes - NY Rangers", home="Carolina Hurricanes", away="NY Rangers",
                 start="2026-12-10T00:00:00Z", familj="shots_team", lag="home", val="Över 27.5", linje=27.5,
                 utfallstyp="OT_OVER", odds=1.8, insats=100.0, tips=True, status="vann", utfall=80.0, tid="t",
                 forklaring="30 skott på mål (x; NHL)", berattelse=ber,
                 marknad="Antal skott på mål av Carolina Hurricanes - Inklusive förlängning")]
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps({"spel": spel}), encoding="utf-8")
    p = LL.poster(tmp_path, "hockey", nu=datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc))
    html_ = D._pagar_html(p, nu=datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc))
    assert "class='berk vann'" in html_ and "Linjen passerades med 28:e skottet" in html_
    rader = D._historik_hockey(tmp_path, [])
    assert "Linjen passerades med 28:e skottet" in D._historik_html(rader)


def test_ingen_berattelse_inget_extra():
    assert D._berdel(dict(status="vann", linje=27.5, over=True)) == ""
    assert D._berdel(dict(status="oppen", linje=27.5, over=True, berattelse=dict(k="nhl", t=[1], off=1, ok=True))) == ""
