"""Pågår och avgjort, livesiffror, veckosammanfattning och Sammanfattning (2026-12-06; bara visning)."""
import json
from datetime import datetime, timedelta, timezone

import pandas as pd

from felodds import dashboard, livelage as LL, vecka as VK

NU = datetime(2026, 12, 6, 20, 0, tzinfo=timezone.utc)


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _hockeybok(d, spel):
    (d / "spelbok_mojliga.json").write_text(json.dumps({"spel": spel}), encoding="utf-8")


def _hspel(**k):
    x = dict(tid="2026-12-06T12:00", odds=1.8, insats=100.0, p_modell=0.66, utfall=None, status=None,
             match="Anaheim Ducks - Winnipeg Jets", home="Anaheim Ducks", away="Winnipeg Jets", start=_iso(NU - timedelta(hours=1)),
             familj="shots_team", marknad="Antal skott på mål av Winnipeg Jets - Inklusive förlängning", val="Under 26.5",
             utfallstyp="OT_UNDER", linje=26.5, lag="away", niva="mojligt", tips=True)
    x.update(k)
    return x


def test_faktiskt_antal_ur_hockeyns_forklaring():
    assert LL.hockey_faktiskt("29 skott på mål (MIN 5–4 ANA (OT, ordinarie tid 4–4))") == 29
    assert LL.hockey_faktiskt("MIN 5–3 LAK (REG); 8 mål") == 8
    assert LL.hockey_faktiskt("Kyle Connor: 4 skott på mål (WPG 3–2 ANA)") == 4
    assert LL.hockey_faktiskt("") is None


def test_poster_visar_startade_tips_det_senaste_dygnet(tmp_path):
    _hockeybok(tmp_path, [
        _hspel(),                                                                   # pågår
        _hspel(start=_iso(NU - timedelta(hours=5)), status="vann", utfall=80.0, forklaring="22 skott på mål (WPG 1–2 ANA; NHL)"),
        _hspel(start=_iso(NU + timedelta(hours=2))),                                # har inte startat: visas bland singlarna
        _hspel(start=_iso(NU - timedelta(hours=30))),                               # för gammal
        _hspel(tips=False),                                                         # inte visat som tips
    ])
    p = LL.poster(tmp_path, "hockey", NU)
    assert [x["status"] for x in p] == ["oppen", "vann"]
    assert p[1]["faktiskt"] == 22 and p[1]["kr"] == 80.0 and p[0]["kr"] is None
    lv = p[0]["live"]
    assert lv["s"] == "nhl" and lv["ha"] == "ANA" and lv["aa"] == "WPG" and lv["sida"] == "away" and lv["over"] is False
    assert lv["linje"] == 26.5 and lv["typ"] == "sog"


def test_fotbollens_kombo_far_benens_lage_ur_faktiskt_antal(tmp_path):
    start = _iso(NU - timedelta(hours=3))
    ben1 = dict(match="Rennes - Brest", home="Rennes", away="Brest", start=start, stat="hornor", familj="fb_hornor_lag",
                sida="home", linje=5.5, over=True, val="Rennes över 5.5 hörnor", marknad="Antal hörnor för Rennes", odds=1.8,
                utfallstyp="OT_OVER", liga="F1")
    ben2 = dict(ben1, match="Lazio - Atalanta", home="Lazio", away="Atalanta", stat="kort", familj="fb_kort_total", sida=None,
                linje=4.5, over=False, val="Under 4.5 kort", liga="I1", odds=1.4)
    singel = dict(ben1, id="s", niva="mojligt", tips=True, status="forlorade", vinst=-100.0, faktiskt=4.0, registrerad=start)
    kombo = dict(id="k", niva="kombo", tips=False, status="forlorade", vinst=-100.0, odds=2.52, ben=[ben1, ben2],
                 registrerad=start)
    (tmp_path / "spelbok_fotboll.json").write_text(json.dumps({"spel": [singel, kombo]}), encoding="utf-8")
    p = {x["id"]: x for x in LL.poster(tmp_path, "fotboll", NU)}
    assert p["s"]["faktiskt"] == 4.0 and p["s"]["status"] == "forlorade"
    b1, b2 = p["k"]["ben"]
    assert b1["faktiskt"] == 4.0 and b1["status"] == "forlorade"           # hämtat från singeln på samma match och dag
    assert b2["faktiskt"] is None and b2["status"] == "oppen"
    assert b1["live"]["hn"] == ["rennes"] and b1["live"]["typ"] == "hornor" and b1["live"]["sida"] == "home"


def test_marknader_som_inte_kan_foljas_live_far_ingen_raknare():
    x = _hspel(lag=None)
    assert LL.beskrivning(x, "hockey") is None                               # lagets skott utan lag
    assert LL.beskrivning(_hspel(familj="player_shots", deltagare="", lag=None), "hockey") is None
    assert LL.beskrivning(dict(start="2026-12-06T18:00Z", stat="mal", familj="fb_mal_btts", match="A - B"), "fotboll") is None


def test_ogonblicksbilden_hamtas_bara_nar_nagot_pagar(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    anrop = []

    def hamta(url):
        anrop.append(url)
        if "/score/" in url:
            return {"games": [{"id": 2025020999, "gameState": "LIVE", "period": 2, "periodDescriptor": {"periodType": "REG"},
                               "clock": {"timeRemaining": "08:12", "inIntermission": False}, "startTimeUTC": _iso(NU),
                               "homeTeam": {"abbrev": "ANA", "score": 2, "sog": 15}, "awayTeam": {"abbrev": "WPG", "score": 1, "sog": 11}}]}
        return {"playerByGameStats": {"awayTeam": {"forwards": [{"name": {"default": "K. Connor"}, "sog": 3}]}}}
    assert LL.hamta(tmp_path, NU, hamta_json=hamta) is False and not anrop     # ingen bok: inga anrop
    _hockeybok(data, [_hspel(), _hspel(familj="player_shots", deltagare="Kyle Connor", lag=None, val="Över 2.5",
                                       utfallstyp="OT_OVER", linje=2.5)])
    assert LL.hamta(tmp_path, NU, hamta_json=hamta, nyckel="") is True
    d = json.loads((data / LL.LIVEFIL).read_text())
    assert d["nhl"][0]["hs"] == 15 and d["nhl"][0]["as_"] == 11 and d["nhl"][0]["klocka"] == "08:12"
    assert d["nhlspelare"]["2025020999"][0]["namn"] == "K. Connor"
    assert LL.las(data, NU)["hamtad"] and LL.las(data, NU + timedelta(hours=7)) == {}


def test_fotbollens_livekalla_bantas_till_det_sidan_behover():
    ut = LL.fotboll_norm([{"match_id": "1", "match_status": "63", "match_hometeam_name": "Rennes", "match_awayteam_name": "Brest",
                           "match_hometeam_score": "1", "match_awayteam_score": "0",
                           "statistics": [{"type": "Corners", "home": "4", "away": "2"}, {"type": "Corners", "home": "9", "away": "9"},
                                          {"type": "Yellow Cards", "home": "1", "away": "2"}]}, "skräp"])
    assert ut == [dict(id="1", status="63", home="Rennes", away="Brest", hm="1", am="0",
                       stat={"hornor": [4.0, 2.0], "gula": [1.0, 2.0]}, datum="", tid="",
                       liga="", gk=[0, 0], rk=[0, 0])]
    assert LL.fotboll_norm({"fel": "HTTP 401"}) == []


def _rad(status, p=0.7, marknad="Hörnor för laget", kr=None, start="2026-12-02T18:00Z", faktiskt=None, linje=5.5, tips=False):
    kr = kr if kr is not None else {"vann": 70.0, "forlorade": -100.0}.get(status)
    return dict(kombo=False, status=status, p=p, odds=1.7, kr=kr, marknad=marknad, start=pd.Timestamp(start), tips=tips,
                titel="X under 5,5 hörnor", faktiskt=faktiskt, linje=linje, enhet="hörnor")


def test_veckan_summeras_med_basta_och_samsta_marknad_och_narmaste_missen():
    rader = [_rad("vann"), _rad("vann"), _rad("forlorade", faktiskt=6.0), _rad("forlorade", marknad="Kort i matchen", faktiskt=9.0),
             _rad("forlorade", marknad="Kort i matchen"), _rad("oppen"), _rad("vann", start="2026-11-20T18:00Z")]
    s = VK.sammanfatta(rader, VK.veckostart(NU, 0), VK.veckostart(NU, -1))
    assert s["spel"] == 6 and s["n"] == 5 and s["vunna"] == 2 and abs(s["modell"] - 3.5) < 1e-9
    assert s["basta"]["namn"] == "Hörnor för laget" and s["samsta"]["namn"] == "Kort i matchen"
    assert s["narmast_miss"]["faktiskt"] == 6.0
    html = VK.kort_html(s, "Veckan hittills")
    assert "30 nov–6 dec" in html and "en från att gå in" in html and "<b class='rakna'>2</b> av 5 gick in" in html
    assert VK.kort_html(VK.sammanfatta([], VK.veckostart(NU, 1), VK.veckostart(NU, 0)), "Förra veckan") == ""


def test_sidan_har_sammanfattning_statusrad_livedata_och_glod(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    _hockeybok(tmp_path / "data", [_hspel(start=_iso(datetime.now(timezone.utc) - timedelta(hours=1)))])
    monkeypatch.setenv("LIVE_URL", "https://betsystem-live.exempel.workers.dev/")
    html = dashboard.build(tmp_path, user_dir=tmp_path)
    assert "data-sport='sammanfattning'" in html and "<div id='sammanfattning' hidden>" in html
    assert "<div class='toppstatus'>" in html and "@@TOPPSTATUS@@" not in html and "@@ORD@@" not in html
    assert "<script type='application/json' id='livedata'>" in html
    assert "<meta name='felodds-live' content='https://betsystem-live.exempel.workers.dev'>" in html
    assert "const NHLBASER=['/nhl'].concat(" in html                         # NHL via Render-regeln först
    idag = html.split("<div class='flik' id='idag'>", 1)[1].split("<div class='flik' id='historik'>", 1)[0]
    assert "Pågår just nu</h2>" in idag and "data-live=" in idag and "<span class='pkord'>Pågår</span>" in idag
    assert "--h1" not in html                                                  # inga tonade lagfärger över korten
    monkeypatch.setenv("LIVE_URL", "javascript:alert(1)")
    assert "<meta name='felodds-live'" not in dashboard.build(tmp_path, user_dir=tmp_path)


def test_glod_bara_vid_hogt_varde_utan_stort_gap():
    assert dashboard._glod(dict(ev=0.12, p=0.66, oddschans=0.56)) == " glod"
    assert dashboard._glod(dict(ev=0.12, p=0.76, oddschans=0.58)) == ""          # stort gap: oftare modellens fel
    assert dashboard._glod(dict(ev=0.04, p=0.62, oddschans=0.58)) == ""


def test_cloudflare_tjansten_slapper_bara_igenom_tre_vagar_och_aldrig_nyckeln():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "live" / "worker.js").read_text(encoding="utf-8")
    assert "/^\\/nhl\\/score\\/(\\d{4}-\\d{2}-\\d{2})$/" in js and "/^\\/fotboll(?:\\/(\\d{1,12}))?$/" in js
    assert "env.APIFOOTBALL_KEY" in js and "JSON.stringify(fotbollNorm(d))" in js
    assert "'Access-Control-Allow-Origin': '*'" not in js
    assert "status: 502" in js and "startsWith('{')" in js                   # NHL:s spärrsida (1015) sparas aldrig


def test_pagar_och_avgjort_ar_egna_delar_med_samma_kort():
    rad = dict(typ="singel", status="vann", kr=97.0, odds=1.97, titel="Över 10,5 hörnor i matchen", match="Elversberg - Stuttgart",
               linje=10.5, faktiskt=13.0, enhet="hörnor", id="a", forst="2026-12-06T14:30:00Z", sport="fotboll")
    oppen = dict(rad, status="oppen", kr=None, faktiskt=None, id="b", live=None)
    html = dashboard._pagar_html([oppen, rad])
    assert "Pågår just nu</h2>" in html and "Avgjort</h2>" in html
    assert "1 av 1 gick in" in html and "<span class='pklin'>hörnor · linje 10,5</span>" in html and "<article class='pk vann'" in html
    assert "linjen var" not in html                                           # ingen upprepad mening på avgjorda kort
    assert "Avgjort</h2>" not in dashboard._pagar_html([oppen])
    assert "Pågår just nu" not in dashboard._pagar_html([oppen, rad], delar="avgjort")
    assert "Avgjort</h2>" not in dashboard._pagar_html([oppen, rad], delar="pagar")


def test_dagens_spel_ordning_pagar_spel_avgjort_ladda_upp(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    nu = datetime.now(timezone.utc)
    _hockeybok(d, [_hspel(start=_iso(nu - timedelta(hours=1))),
                   _hspel(start=_iso(nu - timedelta(hours=6)), status="vann", utfall=80.0, forklaring="22 skott på mål (WPG 1–2 ANA; NHL)")])
    html = dashboard.build(tmp_path, user_dir=tmp_path)
    idag = html.split("<div class='flik' id='idag'>", 1)[1].split("<div class='flik' id='historik'>", 1)[0]
    pos = [idag.find(t) for t in ("Pågår just nu</h2>", "Avgjort</h2>", "id='unibet'")]
    assert all(p >= 0 for p in pos) and pos == sorted(pos)
