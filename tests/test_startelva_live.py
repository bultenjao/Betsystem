"""Startelvan som information bredvid fotbollens singlar (plan avsnitt 44)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import startelva_live as SL  # noqa: E402

NU = datetime(2026, 11, 30, 18, 50, tzinfo=timezone.utc)
ORD = [f"M{i}" for i in range(1, 12)]


def elva(namn):
    return dict(starting_lineups=[dict(player_key=f"k-{n}", lineup_player=n, lineup_position=str(i + 1)) for i, n in enumerate(namn)])


def match(datum, hemma, borta, h_elva=None, b_elva=None, hid="10", bid="20"):
    lineup = dict(home=elva(h_elva) if h_elva else dict(starting_lineups=[]), away=elva(b_elva) if b_elva else dict(starting_lineups=[]))
    return dict(match_date=datum, match_hometeam_name=hemma, match_awayteam_name=borta, match_hometeam_id=hid, match_awayteam_id=bid,
                lineup=lineup)


def sasong(dagens_borta):
    """Milan (id 20) har spelat sex matcher med samma elva, utom att M11 bara startat två gånger."""
    ev = []
    for i in range(6):
        e = ORD[:10] + ([ORD[10]] if i < 2 else [f"Inhoppare{i}"])
        ev.append(match(f"2026-11-{10 + i:02d}", "AC Milan", f"Lag{i}", e, [f"X{i}{j}" for j in range(11)], hid="20", bid=str(50 + i)))
    ev.append(match("2026-11-30", "Cagliari", "AC Milan", [f"C{j}" for j in range(11)], dagens_borta, hid="10", bid="20"))
    return ev + ["trasig post", dict(match_date="inget datum")]


def lage_med_tips(tmp_path, start, sida="away"):
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[dict(
        id="1|fb_hornor_lag|5.5|away|OT_UNDER", liga="I1", home="Cagliari", away="Milan", match="Cagliari - AC Milan",
        start=start.isoformat().replace("+00:00", "Z"), sida=sida)])), encoding="utf-8")
    return data


def api(events, anrop):
    def anropa(key, **par):
        anrop.append(par.get("action"))
        assert key == "hemlig"
        if par["action"] == "get_leagues":
            return [dict(country_name="Italy", league_name="Serie A", league_id="207"),
                    dict(country_name="Italy", league_name="Serie A Women", league_id="999")]
        assert par["league_id"] == "207" and par["from"] == "2026-07-01" and par["to"] == "2026-11-30"
        return events
    return anropa


def test_ordinarie_ar_de_som_brukar_starta():
    ev = sasong(ORD)
    ord_ = SL.ordinarie(ev, "20", "2026-11-30")
    assert len(ord_) == 10 and "k-M11" not in ord_ and ord_["k-M1"] == "M1"          # M11 startade bara 2 av 6
    assert SL.ordinarie(ev[:3], "20", "2026-11-30") == {}                              # för få matcher
    assert SL.ordinarie(ev, "20", "2026-11-12")  == {}                                 # bara matcher före datumet räknas


def test_startelvan_hamtas_bara_nar_matchen_ar_nara_och_visar_vilka_som_saknas(tmp_path):
    anrop = []
    data = lage_med_tips(tmp_path, NU + timedelta(minutes=55))
    startar = ORD[:7] + ["Ny1", "Ny2", "Ny3", "Ny4"]                                  # tre ordinarie saknas
    assert SL.uppdatera(tmp_path, NU, api(sasong(startar), anrop), "hemlig") is True
    assert anrop == ["get_leagues", "get_events"]
    st = SL.las(data)["1|fb_hornor_lag|5.5|away|OT_UNDER"]
    assert st["lag"] == [dict(lag="AC Milan", ute=True, ordinarie=10, startar=7, saknas=["M10", "M8", "M9"])]
    assert SL.text(st) == "Startelva AC Milan: 7 av 10 ordinarie startar (saknas: M10, M8, M9)"
    assert SL.uppdatera(tmp_path, NU, api(sasong(startar), anrop), "hemlig") is False        # oförändrat andra gången
    assert anrop.count("get_leagues") == 1                                             # ligalistan sparas
    assert "hemlig" not in (data / SL.FIL).read_text() and "hemlig" not in (data / SL.LIGAFIL).read_text()
    # många ordinarie borta: osäker
    SL.uppdatera(tmp_path, NU, api(sasong(ORD[:5] + [f"Ny{i}" for i in range(6)]), anrop), "hemlig")
    assert SL.text(SL.las(data)["1|fb_hornor_lag|5.5|away|OT_UNDER"]).startswith("Osäker: bara 5 av 10 ordinarie startar för AC Milan")


def test_elvan_inte_ute_for_tidigt_ingen_nyckel_och_fel_fran_kallan(tmp_path):
    anrop = []
    lage_med_tips(tmp_path, NU + timedelta(hours=40))
    assert SL.uppdatera(tmp_path, NU, api(sasong(ORD), anrop), "hemlig") is False and anrop == []      # för tidigt: inget anrop
    data = lage_med_tips(tmp_path, NU + timedelta(minutes=90))
    assert SL.uppdatera(tmp_path, NU, api(sasong(ORD), anrop), "") is False and anrop == []            # ingen nyckel: inget anrop
    assert SL.uppdatera(tmp_path, NU, api(sasong(None), anrop), "hemlig") is True                      # elvan inte ute än
    nyckel = "1|fb_hornor_lag|5.5|away|OT_UNDER"
    assert SL.text(SL.las(data)[nyckel]) == "AC Milan: startelvan inte ute än. Brukar starta: " + ", ".join(sorted(ORD[:10]))
    SL.uppdatera(tmp_path, NU, lambda key, **par: [dict(country_name="Italy", league_name="Serie A", league_id="207")]
                 if par["action"] == "get_leagues" else {"fel": "HTTP 500"}, "hemlig")
    assert SL.text(SL.las(data)[nyckel]) == "Startelva: källan har inte ligan eller svarade inte"
    SL.uppdatera(tmp_path, NU, api([match("2026-11-30", "Lecce", "Atalanta", ORD, ORD)], anrop), "hemlig")
    assert SL.text(SL.las(data)[nyckel]) == "Startelva: matchen hittades inte hos källan"
    assert SL.uppdatera(tmp_path / "saknas", NU, api([], anrop), "hemlig") is False and SL.text(None) == ""
    # spel på matchens total: båda lagen
    data = lage_med_tips(tmp_path, NU + timedelta(minutes=30), sida=None)
    SL.uppdatera(tmp_path, NU, api(sasong(ORD), anrop), "hemlig")
    assert [x["lag"] for x in SL.las(data)[nyckel]["lag"]] == ["Cagliari", "AC Milan"]


def test_sidan_visar_startelvan_bredvid_singeln(tmp_path):
    from felodds import dashboard
    nu = datetime.now(timezone.utc)
    rad = dict(id="1|fb_hornor_lag|5.5|away|OT_UNDER", liga="I1", home="Cagliari", away="Milan", match="Cagliari - AC Milan",
               start=(nu + timedelta(minutes=40)).isoformat(), sida="away", val="AC Milan under 5.5 hörnor", odds=1.71, p=0.76, ev=0.29,
               traff=10, matcher=10, oddschans=1 / 1.71, tips=True)
    (tmp_path / "fotboll_marknad.json").write_text(json.dumps(dict(tid=nu.isoformat(), matcher=[dict(match="x")], granskade=1,
                                                                    tips=[rad], kombos=[])), encoding="utf-8")
    assert "Startelvan hämtas inom två timmar före avspark" in dashboard._fotbollsfiler_sektion(tmp_path)
    (tmp_path / SL.FIL).write_text(json.dumps(dict(spel={rad["id"]: dict(lag=[dict(lag="AC <b>Milan</b>", ute=True, ordinarie=10,
                                                                                  startar=9, saknas=["Leão"])])})), encoding="utf-8")
    html = dashboard._fotbollsfiler_sektion(tmp_path)
    assert "9 av 10 ordinarie startar (saknas: Leão)" in html and "AC &lt;b&gt;Milan" in html      # text ur källan escapas


def test_ordinarie_hamtas_en_gang_i_forvag_sa_att_elvan_kan_jamforas_var_som_helst(tmp_path):
    """Källan har elvan först en knapp halvtimme före avspark: de ordinarie visas därför på kortet redan innan."""
    anrop = []
    data = lage_med_tips(tmp_path, NU + timedelta(hours=5))
    nyckel = "1|fb_hornor_lag|5.5|away|OT_UNDER"
    assert SL.uppdatera(tmp_path, NU, api(sasong(None), anrop), "hemlig") is True and anrop == ["get_leagues", "get_events"]
    st = SL.las(data)[nyckel]["lag"][0]
    assert st["ute"] is False and st["brukar"] == sorted(ORD[:10])
    assert SL.uppdatera(tmp_path, NU + timedelta(hours=1), api(sasong(None), anrop), "hemlig") is False
    assert anrop == ["get_leagues", "get_events"]                                      # inget nytt anrop förrän matchen är nära
    # inom två timmar hämtas elvan på nytt vid varje körning, som förut
    sen = NU + timedelta(hours=4)
    def anropa(key, **par):
        anrop.append(par["action"])
        return sasong(ORD[:9] + ["Ny1", "Ny2"])
    assert SL.uppdatera(tmp_path, sen, anropa, "hemlig") is True and anrop[-1] == "get_events"
    assert SL.text(SL.las(data)[nyckel]) == "Startelva AC Milan: 9 av 10 ordinarie startar (saknas: M10)"
    # en match i morgon: källan frågas fram till matchdagen
    fragor = []
    lage_med_tips(tmp_path / "imorgon", NU + timedelta(hours=26))
    def anropa2(key, **par):
        fragor.append(par)
        return [dict(country_name="Italy", league_name="Serie A", league_id="207")] if par["action"] == "get_leagues" else []
    SL.uppdatera(tmp_path / "imorgon", NU, anropa2, "hemlig")
    assert fragor[-1]["to"] == "2026-12-01"
