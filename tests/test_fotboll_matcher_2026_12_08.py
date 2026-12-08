"""Fotbollens Matcher-flik: 1X2 och startelva för alla kommande matcher (2026-12-08, "varför är inte allt uppdaterat")."""
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import dashboard as D  # noqa: E402
from felodds import startelva_live as SL  # noqa: E402

NU = datetime(2026, 12, 8, 14, 0, tzinfo=timezone.utc)
ORD = [f"S{i}" for i in range(1, 12)]


def _match(datum, hemma, borta, hid, bid, h_elva=None, b_elva=None):
    def elva(n):
        return dict(starting_lineups=[dict(player_key=f"k-{x}", lineup_player=x) for x in n] if n else [])
    return dict(match_id=f"{hid}-{bid}-{datum}", match_date=datum, match_hometeam_name=hemma, match_awayteam_name=borta,
                match_hometeam_id=hid, match_awayteam_id=bid, lineup=dict(home=elva(h_elva), away=elva(b_elva)))


def _sasong():
    """Derby (id 1) och Bristol City (id 2) har spelat fem matcher var med samma elva; i morgon möts de."""
    ev = []
    for i in range(5):
        ev.append(_match(f"2026-11-{10 + i:02d}", "Derby", f"Lag{i}", "1", str(50 + i), [f"D{j}" for j in range(11)], ORD))
        ev.append(_match(f"2026-11-{10 + i:02d}", f"Lag{i}", "Bristol City", str(60 + i), "2", ORD, [f"B{j}" for j in range(11)]))
    return ev + [_match("2026-12-09", "Derby", "Bristol City", "1", "2")]


def _lage(tmp_path, gammal=None):
    data = tmp_path / "data"
    data.mkdir()
    (data / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[])), encoding="utf-8")
    (data / "kommande.json").write_text(json.dumps(dict(fotboll=dict(E1=[
        dict(home="Derby County", away="Bristol City", start="2026-12-09T19:45:00Z")]))), encoding="utf-8")
    (data / SL.LIGAFIL).write_text(json.dumps(dict(E1="149")), encoding="utf-8")
    if gammal is not None:
        (data / SL.FIL).write_text(json.dumps(dict(spel=gammal)), encoding="utf-8")
    return data


def test_alla_kommande_matcher_far_brukar_starta_och_gamla_svar_tas_bort(tmp_path):
    gammal = {"1|fb_kort_lag|2.5|home|OT_UNDER": dict(lag=[dict(lag="Derby", ute=True, ordinarie=10, startar=6, saknas=[])])}
    data = _lage(tmp_path, gammal)
    anrop = []

    def anropa(key, **par):
        anrop.append(par["action"])
        assert par["league_id"] == "149" and key == "hemlig"
        return _sasong()
    assert SL.uppdatera(tmp_path, NU, anropa, "hemlig") is True and anrop == ["get_events"]   # ett anrop för ligan
    spel = SL.las(data)
    assert list(spel) == ["match|E1|2026-12-09T19:45:00Z|Derby County|Bristol City"]          # det gamla svaret utan tid är borta
    st = spel["match|E1|2026-12-09T19:45:00Z|Derby County|Bristol City"]
    assert st["start"] == "2026-12-09T19:45:00Z" and [x["lag"] for x in st["lag"]] == ["Derby", "Bristol City"]
    assert st["lag"][0]["brukar"] == sorted(f"D{j}" for j in range(11)) and st["lag"][1]["ute"] is False
    assert SL.uppdatera(tmp_path, NU + timedelta(hours=1), anropa, "hemlig") is False and len(anrop) == 1   # redan hämtat
    # när matchen är spelad och tolv timmar gått tas svaret bort utan att källan frågas
    assert SL.uppdatera(tmp_path, NU + timedelta(days=2), anropa, "hemlig") is True and len(anrop) == 1
    assert SL.las(data) == {}


def test_kanda_lag_jamfors_pa_nyckeln():
    assert SL._samma_lag("West Brom", "West Bromwich Albion") and SL._samma_lag("QPR", "Queens Park Rangers")
    assert SL._samma_lag("Wolves", "Wolverhampton Wanderers") and SL._samma_lag("Atl. Madrid", "Atletico Madrid")
    assert not SL._samma_lag("Manchester City", "Manchester United")                         # derbyn: förr samma lag
    assert not SL._samma_lag("Sheffield Wednesday", "Sheffield United")


def _db(tmp_path):
    con = sqlite3.connect(tmp_path / "f.db")
    con.execute("CREATE TABLE matcher (event_id TEXT, liga TEXT, home TEXT, away TEXT, start TEXT)")
    con.execute("CREATE TABLE match_analys (datum TEXT, event_id TEXT, home TEXT, away TEXT, start TEXT, detaljer TEXT)")
    con.execute("CREATE TABLE odds (hamtning_id INTEGER, event_id TEXT, start TEXT, home TEXT, away TEXT, bookmaker TEXT,"
                " market TEXT, outcome TEXT, point REAL, price REAL, last_update TEXT)")
    for eid, start in (("e1", "2026-12-09T19:45:00Z"), ("e2", "2026-12-20T15:00:00Z")):
        con.execute("INSERT INTO matcher VALUES (?,?,?,?,?)", (eid, "championship", "Derby County", "Bristol City", start))
        con.execute("INSERT INTO match_analys VALUES (?,?,?,?,?,?)", ("2026-12-08", eid, "Derby County", "Bristol City", start,
                                                                     json.dumps(dict(reg_1x2={"1": 0.35, "X": 0.29, "2": 0.36}))))
        for hid, pris in ((71, (2.6, 3.3, 2.7)), (73, (2.56, 3.41, 2.76))):
            for oc, p in zip(("Derby County", "Draw", "Bristol City"), pris):
                con.execute("INSERT INTO odds VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (hid, eid, start, "Derby County", "Bristol City", "pinnacle", "h2h_3_way", oc, None, p, None))
    return con


def test_1x2_for_kommande_matcher_ur_senaste_hamtningen(tmp_path):
    ut = D._fotboll_1x2_kommande(_db(tmp_path), pd.Timestamp(NU))
    assert len(ut) == 1                                                                        # e2 ligger längre bort än 36 h
    m = ut[0]
    assert m["kod"] == "E1" and m["hemma"] == "Derby County" and m["p"]["h"][0] == 0.35
    assert abs(sum(v[1] for v in m["p"].values()) - 1) < 1e-9 and m["p"]["b"][1] < m["p"]["h"][1]   # 2.56 mot 2.76
    assert D._fotboll_1x2_kommande(sqlite3.connect(":memory:"), pd.Timestamp(NU)) == []        # utan tabeller: inget


def test_matcher_fliken_visar_1x2_och_bara_samma_matchs_startelva(tmp_path):
    fler = D._fotboll_1x2_kommande(_db(tmp_path), pd.Timestamp.now(tz="UTC").floor("D") - pd.Timedelta(days=1), h=10 ** 6)
    start = (datetime.now(timezone.utc) + timedelta(hours=5)).replace(microsecond=0)
    for m in fler:
        m["start"] = pd.Timestamp(start)
    fler = fler[:1]
    iso = start.isoformat().replace("+00:00", "Z")
    (tmp_path / SL.FIL).write_text(json.dumps(dict(spel={
        "gammal": dict(start="2026-11-01T15:00:00Z", lag=[dict(lag="Derby", ute=True, ordinarie=10, startar=6, saknas=[])]),
        "utan tid": dict(lag=[dict(lag="Bristol City", ute=True, ordinarie=10, startar=5, saknas=[])]),
        "match|E1": dict(start=iso, lag=[dict(lag="Derby", ute=False, brukar=["D1", "D2"])]),
    })), encoding="utf-8")
    html = D._fotboll_matcher(tmp_path, None, {}, fler)
    assert "Derby County" in html and "35 %" in html and "f1x2" in html                         # 1X2 utan dagens jämförelse
    assert "Startelvan inte ute än · brukar starta" in html and "D1, D2" in html
    assert "6 av 10 ordinarie" not in html and "5 av 10 ordinarie" not in html                # inga gamla elvor


def test_tips_pa_ena_laget_hindrar_inte_matchens_bada_lag(tmp_path):
    data = _lage(tmp_path)
    (data / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[dict(
        id="9|fb_kort_lag|2.5|away|OT_UNDER", liga="E1", home="Derby County", away="Bristol City", sida="away",
        match="Derby County - Bristol City", start="2026-12-09T19:45:00Z")])), encoding="utf-8")
    SL.uppdatera(tmp_path, NU, lambda key, **par: _sasong(), "hemlig")
    spel = SL.las(data)
    assert [x["lag"] for x in spel["9|fb_kort_lag|2.5|away|OT_UNDER"]["lag"]] == ["Bristol City"]
    assert [x["lag"] for x in spel["match|E1|2026-12-09T19:45:00Z|Derby County|Bristol City"]["lag"]] == ["Derby", "Bristol City"]


def test_livenamnen_tar_med_kallans_korta_namn():
    # livelistan (apifootball) skriver "West Brom", "QPR" och "Wolves"; korten måste ha de namnen för att följas live
    from felodds import lagmarken as LM
    from felodds.livelage import _norm
    assert _norm("West Brom") in LM.livenamn("West Bromwich Albion")
    assert _norm("QPR") in LM.livenamn("Queens Park Rangers")
    assert _norm("Wolves") in LM.livenamn("Wolverhampton Wanderers")
    assert _norm("Man United") not in LM.livenamn("Manchester City")


def test_skriptet_tal_pagaende_fotboll_och_exakta_namn_forst():
    js = D.KASSA_JS
    # FBMV används av livehämtningen som körs direkt: den måste deklareras före första användningen
    assert js.index("const FBMV=") < js.index("FBMV[")
    assert "function lagExakt(" in js and "lv.find(pe)||lv.find(p)" in js
    assert "spel live" in js and "'1 live'" not in js
    assert "Målen och händelserna har inte kommit från källan än" in js


def test_ligavaljaren_overst_med_antal_idag(tmp_path):
    nu = pd.Timestamp.now(tz="UTC")
    p = {"h": (0.4, 0.4), "x": (0.3, 0.3), "b": (0.3, 0.3)}
    fler = [dict(start=nu + pd.Timedelta(minutes=30), hemma="Derby County", borta="Bristol City", p=p, kod="E1"),
            dict(start=nu + pd.Timedelta(minutes=40), hemma="Lens", borta="Lille", p=p, kod="F1")]
    html = D._fotboll_matcher(tmp_path, None, {}, fler)
    assert "class='fmligval'" in html and ">Alla <span class='fmlvn'>(" in html
    assert "data-liga='E1'" in html and "Championship <span class='fmlvn'>(" in html
    assert html.index("fmligval") < html.index("class='sektion fmliga'")          # väljaren står överst
    for g, t in (("live", "Live"), ("kom", "Kommande"), ("slut", "Avslutade")):
        assert f"data-g='{g}'" in html and f"{t}<span class='fmgn'>" in html
    js = D.KASSA_JS
    assert "betsystem-fbliga" in js and "function fbLigaVal()" in js and "visa(s.dataset.liga)" in js


def test_matchstatistik_omgjord_startelvor_lag_for_lag():
    from felodds import dashboard as D
    js = D.KASSA_JS
    # startelvorna: ett lag i taget på en ritad planhalva, lista som reserv
    assert "const FBELV=" in js and "function fbLinjer(" in js and "function fbPlan(" in js
    assert "fbelval" in js and "PLAN_SVG" in js
    # översikten: minuten i mitten och filter
    assert "const FBOVF=" in js and "fbfilt" in js and "function fbHandelse(" in js
    # lag-fliken: bollinnehav överst och grupper
    assert "const FBGRUPP=" in js and "fbbol" in js
    assert js.count("function fbSamma(") == 1
    # två kort per rad på datorn
    assert "#fotbollmatch .fmlista{grid-template-columns:repeat(2,minmax(0,1fr))" in D.CSS


def test_tidslinjen_har_lagmarken_i_stallet_for_koder():
    from felodds import dashboard as D
    kod = Path(D.__file__).read_text(encoding="utf-8")
    assert "<span class='tlmf'>{LM.marke(hemma, 'liten')}" in kod
    assert "fl=!!e.querySelector('.tlmf')" in D.KASSA_JS


def test_bollinnehavet_tas_fran_sista_raden_hos_kallan():
    # källan har två bollinnehav; det första kan vara 10 % mot 90 % (West Ham–Middlesbrough 2026-12-08)
    from felodds.fotboll_detalj import statistik
    lista = [{"type": "Corners", "home": "5", "away": "1"}, {"type": "Corners", "home": "0", "away": "0"},
             {"type": "Ball Possession", "home": "10%", "away": "90%"}, {"type": "Shots Total", "home": "14", "away": "15"},
             {"type": "Corners", "home": "4", "away": "1"}, {"type": "Ball Possession", "home": "49%", "away": "51%"},
             {"type": "Passes Total", "home": "371", "away": "383"}]
    ut = {t: (h, a) for t, h, a in statistik(lista)}
    assert ut["Ball Possession"] == ("49%", "51%")
    assert ut["Corners"] == ("5", "1")                      # hörnorna: den första raden gäller som förut
    # en tom sista rad ersätter inte ett riktigt värde
    ut2 = {t: (h, a) for t, h, a in statistik(lista + [{"type": "Ball Possession", "home": "0%", "away": "0%"}])}
    assert ut2["Ball Possession"] == ("49%", "51%")
    worker = (Path(__file__).parents[1] / "live" / "worker.js").read_text(encoding="utf-8")
    assert "(typ === 'Ball Possession' && !tom)" in worker


def test_sidan_visar_inte_bollinnehav_som_inte_stammer_med_passningarna():
    from felodds import dashboard as D
    js = D.KASSA_JS
    assert "Math.abs(h-100*ph/(ph+pa))>8)delete ut['Ball Possession']" in js
    assert "function fbHalvtidslage(" in js and "'läge från halvtid'" in js
    assert "if(q.k==='y')ev.y[i]++;else ev.r[i]++" in js             # gula kort under matchen ur händelselistan


def test_utfallt_varfor_drar_inte_isar_de_andra_korten():
    css = D.CSS
    assert ".tkgrid.t3,.tkgrid.t2{align-items:start}" in css and ".tkgrid.t3>.tk>.tksek+.tksek{min-height:82px}" in css
