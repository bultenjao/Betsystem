import io
import json
import sys
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from felodds import dagens as D
from felodds import oddsapi
from felodds.avgorande import settle, settle_combo


@pytest.fixture
def utan_chanskrav(monkeypatch):
    """Testet gäller flödet, inte kravet på minst 60 % chans (plan avsnitt 38 E); det kravet har egna tester."""
    from felodds import dagens
    monkeypatch.setattr(dagens, "MIN_CHANS", 0.0)


ROOT = Path(__file__).resolve().parents[1]


def _event(eid, home, away, start, books):
    return dict(id=eid, sport_key="icehockey_nhl", commence_time=start, home_team=home, away_team=away,
                bookmakers=[dict(key=k, title=k, last_update=start, markets=[
                    dict(key=mk, outcomes=[dict(name=n, price=pr, **({"point": pt} if pt is not None else {}))
                                           for n, pr, pt in outs]) for mk, outs in markets.items()])
                            for k, markets in books.items()])


def _payload(start):
    col, vgk = "Colorado Avalanche", "Vegas Golden Knights"
    bos, tor = "Boston Bruins", "Toronto Maple Leafs"
    return [
        # VGK: Pinnacle rättvist ~46 %, Unibet ger 2,60 -> tydligt värde
        _event("e1", col, vgk, start, {
            "pinnacle": {"h2h": [(col, 1.80, None), (vgk, 2.10, None)],
                         "totals": [("Over", 1.95, 6.5), ("Under", 1.90, 6.5)]},
            "unibet_se": {"h2h": [(col, 1.75, None), (vgk, 2.60, None)],
                          "totals": [("Over", 1.90, 6.5), ("Under", 1.85, 6.5)]},
            "atg_se": {"h2h": [(col, 1.78, None), (vgk, 2.05, None)]}}),
        # BOS-TOR: Över 6,5 hos ATG 1,95 mot rättvist ~1,78 -> värde utan modellkontroll (totalmål), singel inom 1,20–2,00
        _event("e2", bos, tor, start, {
            "pinnacle": {"h2h": [(bos, 2.00, None), (tor, 1.88, None)],
                         "totals": [("Over", 1.72, 6.5), ("Under", 2.20, 6.5)]},
            "atg_se": {"h2h": [(bos, 1.95, None), (tor, 1.85, None)],
                       "totals": [("Over", 1.95, 6.5), ("Under", 1.80, 6.5)]},
            "nordicbet": {"h2h": [(bos, 2.40, None), (tor, 1.70, None)]}}),   # NordicBet är inte spelbart i systemet
    ]


def _rows(start="2026-11-28T00:00:00Z"):
    return oddsapi.to_rows(_payload(start), "2026-11-27T18:00:00+00:00")


def test_to_rows_och_rattvist():
    r = _rows()
    assert set(r["bookmaker"]) == {"pinnacle", "unibet_se", "atg_se", "nordicbet"}
    f = D.fair_probs(r)
    g = f[(f.event_id == "e1") & (f.market == "h2h")]
    assert g["p_fair"].sum() == pytest.approx(1.0) and len(g) == 2


def test_compare_regler():
    model = {"e1": {"ml": {"Colorado Avalanche": 0.55, "Vegas Golden Knights": 0.45}},
             "e2": {"ml": {"Boston Bruins": 0.40, "Toronto Maple Leafs": 0.60}}}
    c = D.compare(_rows(), model)
    vgk = c[(c.event_id == "e1") & (c.outcome == "Vegas Golden Knights")].iloc[0]
    assert vgk.bookmaker == "unibet_se" and vgk.price == 2.60 and vgk.godkand
    over = c[(c.event_id == "e2") & (c.outcome == "Over")].iloc[0]
    assert over.bookmaker == "atg_se" and over.godkand and over.modell_ok      # ingen modellkontroll för totalmål
    assert "nordicbet" not in set(c.bookmaker)                                 # bara spelbara bolag
    # modellen säger emot (VGK 0,40 < rättvist ~0,46 - 0,03) -> inte godkänt
    c2 = D.compare(_rows(), {"e1": {"ml": {"Vegas Golden Knights": 0.40}}})
    assert not c2[(c2.event_id == "e1") & (c2.outcome == "Vegas Golden Knights")].iloc[0].godkand
    # utan modell kan vinnarmarknaden inte kontrolleras -> inte godkänt
    c3 = D.compare(_rows(), None)
    assert not c3[(c3.market == "h2h")]["godkand"].any()


@pytest.mark.usefixtures("utan_chanskrav")
def test_pick_regler():
    model = {"e1": {"ml": {"Vegas Golden Knights": 0.46}}}
    spel = D.pick(D.compare(_rows(), model))
    assert 1 <= len(spel) <= 3
    used = [(b["event_id"], b["market"], b["outcome"]) for s in spel for b in s["ben"]]
    assert len(used) == len(set(used))                                          # inget ben två gånger
    for s in spel:
        assert len({b["event_id"] for b in s["ben"]}) == len(s["ben"])         # aldrig samma match
        lo, hi = D.INTERVALL_SINGEL if s["typ"] == "singel" else D.INTERVALL_DUBBEL
        assert s["typ"] in ("singel", "dubbel") and lo <= s["odds"] <= hi
    assert D.INTERVALL_SINGEL == (1.20, 2.00) and D.INTERVALL_DUBBEL == (2.00, 2.75)   # användarens beslut, avsnitt 25
    assert D.pick(pd.DataFrame()) == []


def test_nyckeln_syns_aldrig(monkeypatch, tmp_path):
    hemlig = "HEMLIGNYCKEL1234567890"
    (tmp_path / ".env").write_text(f"ANNAT=1\nODDS_API_KEY={hemlig}\n")
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    assert oddsapi.load_key(tmp_path) == hemlig

    def boom(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))
    monkeypatch.setattr(oddsapi.urllib.request, "urlopen", boom)
    with pytest.raises(oddsapi.OddsApiFel) as e:
        oddsapi.fetch(hemlig)
    assert hemlig not in str(e.value) and e.value.__cause__ is None and "401" in str(e.value)
    p = oddsapi.save_raw([], {"kvar": 400}, tmp_path / "ut", "test")
    assert hemlig not in p.read_text()
    with pytest.raises(oddsapi.OddsApiFel):
        oddsapi.fetch(hemlig, bookmakers=tuple(f"b{i}" for i in range(11)))


RESULTS = pd.DataFrame([dict(game_id=1, date=pd.Timestamp("2026-11-27"), home="COL", away="VGK", hg=4, ag=3, hg_reg=3,
                             ag_reg=3, outcome="OT", home_win=True),
                        dict(game_id=2, date=pd.Timestamp("2026-11-27"), home="BOS", away="TOR", hg=3, ag=4, hg_reg=3,
                             ag_reg=4, outcome="REG", home_win=False)])
BAS = dict(start="2026-11-28T00:00:00Z")


def test_avgor_totalmal_och_kombo():
    col = dict(BAS, home="Colorado Avalanche", away="Vegas Golden Knights")
    bos = dict(BAS, home="Boston Bruins", away="Toronto Maple Leafs")
    assert settle(dict(col, familj="total_ot", utfallstyp="OT_OVER", linje=6.5), RESULTS)[0] == "vann"   # 7 mål
    assert settle(dict(col, familj="total_ot", utfallstyp="OT_UNDER", linje=7.0), RESULTS)[0] == "ogiltigt"
    ben = [dict(col, familj="reg_1x2", utfallstyp="OT_CROSS", odds=4.2, val="X"),
           dict(bos, familj="total_ot", utfallstyp="OT_OVER", linje=6.5, odds=1.9, val="Över")]
    st, odds, _ = settle_combo(dict(ben=ben), RESULTS)
    assert st == "vann" and odds == pytest.approx(4.2 * 1.9)
    ben[1]["linje"] = 7.0                                                       # push -> benet stryks
    st, odds, _ = settle_combo(dict(ben=ben), RESULTS)
    assert st == "vann" and odds == pytest.approx(4.2)
    ben[0]["utfallstyp"] = "OT_ONE"                                              # ett förlorat ben avgör
    assert settle_combo(dict(ben=ben), RESULTS)[0] == "forlorade"


@pytest.mark.usefixtures("utan_chanskrav")
def test_dagens_hela_flodet_fran_fil(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import dagens
    hamtad = datetime.now(timezone.utc).replace(microsecond=0)
    start = (hamtad + timedelta(hours=5)).isoformat().replace("+00:00", "Z")
    fil = tmp_path / "hamtning.json"
    fil.write_text(json.dumps(dict(hamtad=hamtad.isoformat(), syfte="analys", kvot={"kvar": 480, "anvant": 20,
                                                                                    "kostnad": 3},
                                   data=_payload(start))))
    ut = tmp_path / "ut"
    assert dagens.main(["--fran-fil", str(fil), "--utdata", str(ut)]) == 0
    from felodds import databas as DB
    con = DB.connect(ut / "data" / "felodds.db")
    spel = DB.alla_spel(con)
    assert len(spel) <= 3
    sb = json.loads((ut / "data" / "spelbok.json").read_text())["spel"]
    assert len(sb) == len(spel) and all(x["insats"] == 100 and x["kalla"] == "dagens-spel" for x in sb)
    html = (ut / "rapporter" / "dashboard.html").read_text()
    assert "Dagens spel" in html and "<b>480</b> anrop kvar" not in html and "Körlogg" in html   # anropen bara under Teknik
    # en andra körning samma dag lägger inte till dubbletter
    assert dagens.main(["--fran-fil", str(fil), "--utdata", str(ut)]) == 0
    assert len(DB.alla_spel(con)) == len(spel)
    # stängning: Pinnacle-odds från en senare (här samma) hämtning ger CLV per ben
    assert dagens.main(["--stangning", "--fran-fil", str(fil), "--utdata", str(ut)]) == 0
    assert len(DB.alla_clv(con)) == sum(len(s["ben"]) for s in spel)


@pytest.mark.usefixtures("utan_chanskrav")
def test_om_ersatter_dagens_spel(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import dagens
    from felodds import databas as DB
    hamtad = datetime.now(timezone.utc).replace(microsecond=0)
    start = (hamtad + timedelta(hours=5)).isoformat().replace("+00:00", "Z")
    fil = tmp_path / "h.json"
    fil.write_text(json.dumps(dict(hamtad=hamtad.isoformat(), syfte="analys", kvot={}, data=_payload(start))))
    ut = tmp_path / "ut"
    dagens.main(["--fran-fil", str(fil), "--utdata", str(ut)])
    n = len(DB.alla_spel(DB.connect(ut / "data" / "felodds.db")))
    dagens.main(["--fran-fil", str(fil), "--utdata", str(ut), "--om"])
    assert len(DB.alla_spel(DB.connect(ut / "data" / "felodds.db"))) == n
    sb = json.loads((ut / "data" / "spelbok.json").read_text())["spel"]
    assert len(sb) == n


def test_inaktuellt_pinnacle_pris_jamfors_inte():
    r = _rows()
    r.loc[(r.bookmaker == "pinnacle") & (r.event_id == "e1"), "last_update"] = "2026-11-27T15:00:00Z"  # 3 h gammalt
    c = D.compare(r, {"e1": {"ml": {"Vegas Golden Knights": 0.46}}})
    assert "e1" not in set(c["event_id"])                         # matchen hoppas över helt
    assert "e2" in set(c["event_id"])


def test_dashboard_flikar_och_spelkort(tmp_path):
    import re as _re
    sys.path.insert(0, str(ROOT / "scripts"))
    import dagens
    hamtad = datetime.now(timezone.utc).replace(microsecond=0)
    start = (hamtad + timedelta(hours=5)).isoformat().replace("+00:00", "Z")
    fil = tmp_path / "h.json"
    fil.write_text(json.dumps(dict(hamtad=hamtad.isoformat(), syfte="analys", kvot={}, data=_payload(start))))
    ut = tmp_path / "ut"
    dagens.main(["--fran-fil", str(fil), "--utdata", str(ut)])
    html = (ut / "rapporter" / "dashboard.html").read_text()
    assert "id='kassa'" not in html and "Min kassa" not in html     # Min kassa borttagen 2026-12-06
    for flik in ("idag", "historik", "matcher", "system"):
        assert f"class='flik' id='{flik}'" in html
    data = json.loads(_re.search(r"<script type='application/json' id='fdata'>(.*?)</script>", html, _re.S).group(1))
    from felodds import databas as DB
    spel = DB.alla_spel(DB.connect(ut / "data" / "felodds.db"))
    assert len(data["picks"]) == len(spel)
    assert html.count("<article class='pick'") == len(spel)
    if spel:
        assert data["picks"][0]["ben"][0]["bolag"] in ("Unibet", "ATG")


def test_bara_featured_markets_och_tydligt_fel(monkeypatch):
    assert "h2h_3_way" not in oddsapi.MARKNADER                       # tilläggsmarknad: kräver anrop per match
    hemlig = "NYCKEL123456789"

    def boom(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 422, "Unprocessable", {},
                                     io.BytesIO(b'{"message": "Markets not supported by this endpoint: h2h_3_way"}'))
    monkeypatch.setattr(oddsapi.urllib.request, "urlopen", boom)
    with pytest.raises(oddsapi.OddsApiFel) as e:
        oddsapi.fetch(hemlig)
    assert "Markets not supported" in str(e.value) and hemlig not in str(e.value)


def _natt_edm_sea():
    """Riktiga odds från första skarpa körningen (2026-11-28): svenska bolag ger 1X2 under nyckeln h2h."""
    edm, sea = "Edmonton Oilers", "Seattle Kraken"
    return [_event("e9", edm, sea, "2026-11-28T01:10:00Z", {
        "pinnacle": {"h2h": [(edm, 1.48, None), (sea, 2.86, None)]},
        "unibet_se": {"h2h": [(edm, 1.80, None), (sea, 3.95, None), ("Draw", 4.6, None)]},
        "atg_se": {"h2h": [(edm, 1.82, None), (sea, 3.95, None), ("Draw", 4.6, None)]},
        "nordicbet": {"h2h": [(edm, 1.47, None), (sea, 2.70, None)]}})]


def test_1x2_under_h2h_jamfors_aldrig_med_vinnarmarknaden():
    rows = oddsapi.to_rows(_natt_edm_sea(), "2026-11-28T00:11:52+00:00")
    k = D.klassa_marknader(rows)
    assert set(k[k.bookmaker.isin(["unibet_se", "atg_se"])]["market"]) == {"h2h_3_way"}
    assert set(k[k.bookmaker.isin(["pinnacle", "nordicbet"])]["market"]) == {"h2h"}
    # utan modell (ingen chans för oavgjort) finns inget att jämföra: inga falska +33 %
    assert D.compare(rows).empty


def test_harledd_1x2_ger_rimligt_vantevarde():
    rows = oddsapi.to_rows(_natt_edm_sea(), "2026-11-28T00:11:52+00:00")
    model = {"e9": {"ml": {"Edmonton Oilers": 0.66, "Seattle Kraken": 0.34},
                    "reg_1x2": {"Edmonton Oilers": 0.53, "Draw": 0.23, "Seattle Kraken": 0.24}}}
    c = D.compare(rows, model)
    assert set(c["market"]) == {"h2h_3_way"} and c["harledd"].all()
    assert "Draw" not in set(c["outcome"])                      # oavgjort jämförs aldrig
    sea = c[c.outcome == "Seattle Kraken"].iloc[0]
    assert 0.22 < sea.p_fair < 0.26 and sea.ev < 0              # 3,95 är inget värde i ordinarie tid
    assert not c["godkand"].any()
    assert (c["se"] == D.SE_HARLEDD).all()


def test_harled_1x2_summerar_till_ett():
    p1, p2, d = D.harled_1x2(0.62, 0.38, 0.40)
    assert d == D.OAVGJORT_GRANS[1] and abs(p1 + p2 + d - 1) < 1e-12
    assert p1 < 0.62 - d / 2 + 0.03 and p2 > 0.38 - d / 2 - 0.03


def test_budget_racker_hela_manaden():
    from datetime import datetime
    from felodds import budget as B
    now = datetime(2026, 12, 1, 23, 45)
    assert B.far_hamta("skanning", None, None, now)[0]                       # okänd kvot: hämta
    assert B.far_hamta("skanning", 480, "2026-11-30T23:00", now)[0]         # ny månad
    assert B.far_hamta("skanning", 434, "2026-12-01T22:00", now)[0]         # 11 per dag räcker
    # direkta 1X2 tas bara ur överskottet utöver månadsplanen på 13 anrop per dag (plan avsnitt 42)
    plan = B.RESERV + B.PLAN_PER_DAG * 31
    assert B.PLAN_PER_DAG == 13 and plan <= B.KVOT
    # 1 december ska minst 10 + 490 × 30/31 = 484,2 anrop finnas kvar när dagen är slut
    assert B.direkt_tillatet(500, now, 9) == B.MAX_DIREKT and B.direkt_tillatet(486, now, 3) == 1
    assert B.direkt_tillatet(484, now, 3) == 0 and B.direkt_tillatet(400, now, 9) == 0 and B.direkt_tillatet(None, now, 9) == 4
    # full kvot: åtta skanningar per dag (den minst viktiga, kl. 16:00, stryks), eftersom fotbollens del räknas bort
    assert B.far_hamta("skanning", 500, "2026-12-01T09:00", datetime(2026, 12, 1, 18, 0))[0]
    assert not B.far_hamta("skanning", 500, "2026-12-01T09:00", datetime(2026, 12, 1, 16, 0))[0]
    assert B.KORNINGAR_PER_DAG == 11
    # ont om anrop: morgonskanningen hoppas över men skanningen nära nedsläpp körs
    lite = 31 * 6 + 10
    assert not B.far_hamta("skanning", lite, "2026-12-01T09:00", datetime(2026, 12, 1, 16, 0))[0]
    assert B.far_hamta("skanning", lite, "2026-12-01T09:00", datetime(2026, 12, 1, 23, 45))[0]
    assert B.far_hamta("analys", 20, "2026-12-20T09:00", datetime(2026, 12, 20, 6, 30))[0]   # analys prioriteras
    assert not B.far_hamta("analys", 5, "2026-12-20T09:00", datetime(2026, 12, 20, 6, 30))[0]


def test_borsen_medelvardesbildas_och_oense_referenser_godkanns_inte():
    edm, sea = "Edmonton Oilers", "Seattle Kraken"
    ev = _natt_edm_sea()
    ev[0]["bookmakers"].append(dict(key="betfair_ex_eu", title="b", last_update=ev[0]["commence_time"], markets=[
        dict(key="h2h", outcomes=[dict(name=edm, price=1.85), dict(name=sea, price=4.00), dict(name="Draw", price=4.4)])]))
    rows = oddsapi.to_rows(ev, "2026-11-28T00:11:52+00:00")
    model = {"e9": {"ml": {edm: 0.66, sea: 0.34}, "reg_1x2": {edm: 0.53, "Draw": 0.23, sea: 0.24}}}
    r = D.rattvisa(D.klassa_marknader(rows), oavgjort={"e9": 0.23})
    x = r[(r.market == "h2h_3_way") & (r.outcome == sea)].iloc[0]
    assert x.n_ref == 2 and not x.harledd                                    # direkt 1X2 från börsen ingår
    c = D.compare(rows, model)
    assert (c[c.market == "h2h_3_way"]["se"] == D.SE_FAIR).all()
    # en börs med för stor marginal används inte
    ev[0]["bookmakers"][-1]["markets"][0]["outcomes"][0]["price"] = 1.50
    r2 = D.rattvisa(D.klassa_marknader(oddsapi.to_rows(ev, "2026-11-28T00:11:52+00:00")), oavgjort={"e9": 0.23})
    assert (r2["n_ref"] == 1).all()


def test_spelens_oddsintervall():
    def ben(eid, odds, ev=0.06):
        return dict(event_id=eid, market="h2h_3_way", outcome=eid, point=None, odds=odds, p_fair=(1 + ev) / odds,
                    se=0.015, match=eid, val="x", bolag="unibet_se")
    import itertools
    legs = [ben("a", 2.0), ben("b", 1.5), ben("c", 1.6), ben("d", 4.0)]
    comp = pd.DataFrame([dict(event_id=b["event_id"], match=b["event_id"], home=b["event_id"], away="z", start="2026-12-01T00:00:00Z",
                              familj="reg_1x2", market=b["market"], outcome=b["outcome"], point=np.nan,
                              val="x", bookmaker="unibet_se", price=b["odds"], p_fair=b["p_fair"], pinnacle_odds=b["odds"],
                              ev=0.06, harledd=False, se=0.015, p_modell=np.nan, godkand=True) for b in legs])
    spel = D.pick(comp)
    for s in spel:
        lo, hi = D.INTERVALL_SINGEL if s["typ"] == "singel" else D.INTERVALL_DUBBEL
        assert lo <= s["odds"] <= hi and len(s["ben"]) <= 2
    assert all(b["event_id"] != "d" for s in spel for b in s["ben"])        # 4,0 passar inget intervall


def test_spelartest_sammanfattar_bolag_och_marknader(monkeypatch, tmp_path, capsys):
    sys.path.insert(0, str(ROOT / "scripts"))
    import spelartest
    ev = dict(id="ev1", home_team="Boston Bruins", away_team="Toronto Maple Leafs",
              commence_time="2099-01-01T00:00:00Z", bookmakers=[
                  dict(key="unibet_se", markets=[dict(key="player_shots_on_goal", outcomes=[
                      dict(name="Over", description="David Pastrnak", price=1.8, point=3.5),
                      dict(name="Under", description="David Pastrnak", price=1.9, point=3.5)])]),
                  dict(key="pinnacle", markets=[dict(key="h2h_3_way", outcomes=[
                      dict(name="Boston Bruins", price=2.3), dict(name="Draw", price=4.2),
                      dict(name="Toronto Maple Leafs", price=2.8)])])])
    monkeypatch.setattr(oddsapi, "load_key", lambda root: "nyckel")
    monkeypatch.setattr(oddsapi, "events", lambda key: [ev])
    anrop = []
    monkeypatch.setattr(oddsapi, "fetch_event", lambda key, eid, m, bookmakers=None: (anrop.append((eid, m)) or ev,
                                                                       {"kvar": 400, "anvant": 100, "kostnad": 3}))
    assert spelartest.main(["--utdata", str(tmp_path)]) == 0
    ut = capsys.readouterr().out
    assert anrop == [("ev1", spelartest.MARKNADER)] and "Kostnad 3" in ut and "pinnacle" in spelartest.BOLAG
    assert "unibet_se" in ut and "player_shots_on_goal" in ut and "1 spelare" in ut and "h2h_3_way" in ut


def test_direkt_1x2_fran_pinnacle_jamfor_aven_oavgjort(monkeypatch, tmp_path):
    edm, sea = "Edmonton Oilers", "Seattle Kraken"
    ev = _natt_edm_sea()
    ev[0]["bookmakers"].append(dict(key="pinnacle", title="p", last_update=ev[0]["commence_time"], markets=[
        dict(key="h2h_3_way", outcomes=[dict(name=edm, price=1.90), dict(name=sea, price=4.10),
                                        dict(name="Draw", price=3.95)])]))
    rows = oddsapi.to_rows(ev, "2026-11-28T00:11:52+00:00")
    model = {"e9": {"ml": {edm: 0.66, sea: 0.34}, "reg_1x2": {edm: 0.50, "Draw": 0.25, sea: 0.25}}}
    c = D.compare(rows, model)
    x = c[c.market == "h2h_3_way"]
    assert "Draw" in set(x["outcome"]) and not x["harledd"].any()                # direkt pris: oavgjort jämförs
    assert (x["se"] == D.SE_FAIR).all()
    # hjälpfunktionen hämtar högst så många matcher som budgeten tillåter
    sys.path.insert(0, str(ROOT / "scripts"))
    import dagens as skript
    from felodds import databas as DB
    con = DB.connect(tmp_path / "data" / "felodds.db")
    monkeypatch.setattr(oddsapi, "load_key", lambda root: "nyckel")
    hamtade = []
    monkeypatch.setattr(oddsapi, "fetch_event", lambda key, eid, m: (hamtade.append((eid, tuple(m))) or ev[0],
                                                                       {"kvar": 300, "anvant": 200, "kostnad": 1}))
    from datetime import datetime as dt
    r = skript.direkt_1x2(con, tmp_path / "data", ["e9", "a", "b", "c", "d", "e"], "analys", dt(2026, 12, 1, 17, 0))
    assert len(hamtade) == 4 and hamtade[0] == ("e9", ("h2h_3_way",)) and not r.empty


def test_clv_for_alla_ben_ersatts_inte_dubbleras(tmp_path):
    from felodds import databas as DB
    con = DB.connect(tmp_path / "f.db")
    for p in (0.50, 0.48, 0.47):                       # tre skanningar före nedsläpp: bara den sista ska finnas kvar
        DB.spara_clv_alla(con, "2026-11-28", "e1", "h2h_3_way", "Boston Bruins", None, 2.2, p, 2.2 * p - 1)
    DB.spara_clv_alla(con, "2026-11-28", "e1", "totals", "Over", 6.5, 2.0, 0.5, 0.0)
    d = DB.alla_clv_alla(con)
    assert len(d) == 2 and abs(d[d.market == "h2h_3_way"]["p_stangning"].iloc[0] - 0.47) < 1e-9
    con.execute("INSERT INTO ben_clv_alla VALUES ('2026-11-28','e1','h2h_3_way','Boston Bruins',NULL,2.2,0.6,0.3)")
    assert len(DB.alla_clv_alla(con)) == 2             # gamla dubbletter städas bort vid läsning


@pytest.mark.usefixtures("utan_chanskrav")
def test_ny_analys_ror_inget_om_hamtningen_misslyckas_och_behaller_startade_spel(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import dagens as skript
    from felodds import databas as DB
    hamtad = datetime.now(timezone.utc).replace(microsecond=0)
    start = (hamtad + timedelta(hours=5)).isoformat().replace("+00:00", "Z")
    fil = tmp_path / "h.json"
    fil.write_text(json.dumps(dict(hamtad=hamtad.isoformat(), syfte="analys", kvot={"kvar": 480, "kostnad": 1},
                                   data=_payload(start))))
    ut = tmp_path / "ut"
    assert skript.main(["--fran-fil", str(fil), "--utdata", str(ut), "--utan-resultat"]) == 0
    con = DB.connect(ut / "data" / "felodds.db")
    fore = DB.alla_spel(con)
    assert fore
    # hämtningen misslyckas: dagens spel och övningsspelen ska vara orörda
    monkeypatch.setattr(oddsapi, "load_key", lambda root: "nyckel")
    def nere(*a, **k):
        raise oddsapi.OddsApiFel("tjänsten svarar inte")
    monkeypatch.setattr(oddsapi, "fetch", nere)
    assert skript.main(["--utdata", str(ut), "--utan-resultat", "--om"]) == 1
    assert [s["id"] for s in DB.alla_spel(con)] == [s["id"] for s in fore]
    assert len(json.loads((ut / "data" / "spelbok.json").read_text())["spel"]) == len(fore)
    # ny analys efter att matcherna startat: spelen behålls
    sen = (hamtad + timedelta(hours=6)).isoformat()
    assert DB.ta_bort_spel(con, fore[0]["datum"], nu=sen) == [] and len(DB.alla_spel(con)) == len(fore)
    assert len(DB.ta_bort_spel(con, fore[0]["datum"], nu=hamtad.isoformat())) == len(fore)


@pytest.mark.usefixtures("utan_chanskrav")
def test_en_match_i_hogst_ett_spel_och_ofullstandig_1x2():
    def rad(eid, utfall, odds):
        return dict(event_id=eid, match=eid, home="H" + eid, away="B" + eid, start="2026-12-01T00:00:00Z", familj="reg_1x2",
                    market="h2h_3_way", outcome=utfall, point=np.nan, val="x", bookmaker="unibet_se", price=odds,
                    p_fair=1.06 / odds, pinnacle_odds=odds, ev=0.06, harledd=False, se=0.015, p_modell=np.nan, godkand=True)
    comp = pd.DataFrame([rad("a", "Ha", 1.80), rad("a", "Ba", 1.90), rad("b", "Hb", 1.95)])
    spel = D.pick(comp)
    matcher = [b["event_id"] for s in spel for b in s["ben"]]
    assert len(matcher) == len(set(matcher))                                       # aldrig två spel i samma match
    assert D.pick(comp, max_spel=1, upptagna={"a"})[0]["ben"][0]["event_id"] == "b"
    # Unibets oavgjort saknas tillfälligt: två utfall med summa 1/odds långt under 1 är ingen vinnarmarknad
    ev = _natt_edm_sea()
    for b in ev[0]["bookmakers"]:
        if b["key"] == "unibet_se":
            b["markets"][0]["outcomes"] = [o for o in b["markets"][0]["outcomes"] if o["name"] != "Draw"]
    k = D.klassa_marknader(oddsapi.to_rows(ev, "2026-11-28T00:11:52+00:00"))
    assert set(k[k.bookmaker == "unibet_se"]["market"]) == {"h2h_3_way"}
    assert set(k[k.bookmaker == "pinnacle"]["market"]) == {"h2h"}


def test_malvaktsbesked_maste_galla_matchen():
    from felodds.dailyfaceoff import galler_match
    st = {"namn": "X", "datum": "2026-11-28T00:00:00.000Z"}                      # gårdagens match
    assert not galler_match(st, "2026-11-29T00:00:00Z")                           # i kväll: gäller inte
    assert galler_match(st, "2026-11-28T00:10:00Z") and galler_match({"namn": "X"}, None)
    assert not galler_match(None, "2026-11-29T00:00:00Z") and not galler_match(st, None)
    assert galler_match({"namn": "X", "datum": "2026-11-28T00:00:00"}, "2026-11-28T01:00:00Z")   # utan tidszon = UTC


def test_malmarknadsmodellen_ar_konsekvent_och_inga_malmarknader_flaggas():
    from felodds import malmarknad as M
    from felodds.flagging import VALIDATED
    m = M.malmodell(3.2, 2.7, 0.58, 1.01, 1.4)
    assert abs(m.moneyline()["1"] - 0.58) < 1e-3                              # vinstchansen matchar den kalibrerade
    d = pd.DataFrame([dict(hg_reg=3, ag_reg=3, home_win=1, outcome="OT"), dict(hg_reg=1, ag_reg=4, home_win=0, outcome="REG")])
    assert list(M.handelse(d, "total_ot>6.5")) == [True, False]             # 3–3 plus förlängningsmål = 7
    assert list(M.handelse(d, "team_total_ot:home>3.5")) == [True, False]
    assert list(M.handelse(d, "handicap:away-1.5")) == [False, True]
    assert list(M.handelse(d, "dc_reg:1X")) == [True, False]
    for namn in M.LINJER:
        assert 0 < M.sannolikhet(m, namn) < 1
    res = M.las(ROOT)
    assert res is not None and res["godkanda"] == []                         # testet 2026-11-28: ingen linje godkänd
    assert not {"total_reg", "total_ot", "handicap_reg", "team_total_reg"} & set(VALIDATED)


def test_tva_nivaer_mojliga_fynd_och_fynd():
    """Avsnitt 25: möjligt fynd = alla krav utom BH; fynd = även BH. Spel väljs bara bland fynden."""
    model = {"e1": {"ml": {"Colorado Avalanche": 0.55, "Vegas Golden Knights": 0.45}},
             "e2": {"ml": {"Boston Bruins": 0.40, "Toronto Maple Leafs": 0.60}}}
    c = D.compare(_rows(), model)
    assert (c["godkand"] <= c["mojlig"]).all()                                  # varje fynd är också ett möjligt fynd
    assert (c["mojlig"] == ((c["ev"] >= D.MIN_EV) & c["modell_ok"] & c["ref_ok"])).all()
    assert (c["godkand"] == (c["mojlig"] & c["bh_ok"])).all()
    # stoppad av modellen (avsnitt 29): allt klarat utom modellkontrollen
    c2 = D.compare(_rows(), {"e1": {"ml": {"Vegas Golden Knights": 0.40}}})
    vgk = c2[(c2.event_id == "e1") & (c2.outcome == "Vegas Golden Knights")].iloc[0]
    assert vgk.stoppad and not vgk.mojlig and not (c["stoppad"] & c["mojlig"]).any()
    bara_mojlig = c.assign(godkand=False)
    assert c["mojlig"].any() and D.pick(bara_mojlig) == []                     # möjliga fynd blir aldrig systemets spel
    assert set(oddsapi.SPELBARA) >= {"unibet_se", "atg_se", "betsson", "betmgm_se", "leovegas_se", "svenskaspel_se"}
    assert len(oddsapi.SKARPA + oddsapi.SPELBARA + oddsapi.VISAS) <= 10          # ett anrop per hämtning


def test_okant_bolag_ger_ny_hamtning_med_den_beprovade_listan():
    anrop = []

    def svar(bolag):
        anrop.append(tuple(bolag))
        if "leovegas_se" in bolag:
            raise oddsapi.OddsApiFel("The Odds API svarade 422: invalid bookmaker")
        return "data", {"kvar": 1}
    alla = oddsapi.SKARPA + oddsapi.SPELBARA
    assert oddsapi._med_reserv(svar, alla) == ("data", {"kvar": 1})
    assert anrop == [alla, tuple(b for b in alla if b in oddsapi.RESERVLISTA)] and "pinnacle" in anrop[1]

    def annat_fel(bolag):
        raise oddsapi.OddsApiFel("The Odds API svarade 401")
    with pytest.raises(oddsapi.OddsApiFel):
        oddsapi._med_reserv(annat_fel, alla)                                      # andra fel görs inte om
    with pytest.raises(oddsapi.OddsApiFel):
        oddsapi._med_reserv(svar, ("pinnacle", "leovegas_se", "svenskaspel_se")[1:])   # ingen beprövad lista kvar


def test_nhl_faktorbanken_anvander_bara_tidigare_matcher():
    """Plan avsnitt 28: faktorbankens mått får inte läcka matchens egna siffror."""
    from felodds import features as FE
    rng = np.random.default_rng(5)
    lag = ["BOS", "TOR", "VAN", "SEA"]
    rader, dag = [], pd.Timestamp("2026-10-01")
    for i in range(60):
        h, a = rng.choice(lag, 2, replace=False)
        hg, ag = int(rng.integers(0, 6)), int(rng.integers(0, 6))
        if hg == ag:
            hg += 1
        rad = dict(game_id=i, date=dag, season=20262027, home=h, away=a, hg=hg, ag=ag, hg_reg=hg, ag_reg=ag,
                   outcome="OT" if i % 7 == 0 else "REG", home_win=int(hg > ag), hxg=2.5, axg=2.2, hsog=30, asog=28)
        for k in FE.BANK_MATT:
            rad["h" + k], rad["a" + k] = float(rng.integers(1, 30)), float(rng.integers(1, 30))
        rader.append(rad)
        dag += pd.Timedelta(days=1)
    g1 = pd.DataFrame(rader)
    g2 = g1.copy()
    sista = g2.index[-1]
    for k in FE.BANK_MATT:
        g2.loc[sista, ["h" + k, "a" + k]] = [999.0, -999.0]
    g2.loc[sista, ["hg", "hg_reg", "ag", "ag_reg", "home_win", "outcome"]] = [0, 0, 9, 9, 0, "SO"]
    kol = [s + f for v in FE.BANK_GRUPPER.values() for f in v for s in ("h_", "a_")]
    F1, F2 = FE.build_features(g1), FE.build_features(g2)
    assert np.allclose(F1[kol].to_numpy(float), F2[kol].to_numpy(float), equal_nan=True)   # sista matchen påverkar inget
    assert len(FE.BANK_GRUPPER) == 14 and set(FE.BANK_GRUPPER) <= set(FE.FEATURE_GROUPS)
    assert (F1["h_f_svit"] >= 0).all() and (F1["a_f_svit"] <= 0).all()            # hemmasvit plus, bortaturné minus
    assert F1["h_f_stallning"].between(0, 1).all() and (F1[["h_f_tz_ost", "h_f_tz_vast"]] >= 0).all().all()
    X = FE.design_matrix(F1, ["vila", "puckinnehav", "tidszon"])
    assert {"d_f_caf", "d_f_caa", "d_f_tz_ost", "d_f_tz_vast"} <= set(X.columns)


def test_skottmodellen_och_dess_marknader():
    """Plan avsnitt 33: modellen ser bara tidigare matcher, och bara validerade linjer får flaggas."""
    from felodds import flagging
    from felodds import skottmodell as S
    from felodds.avgorande import settle
    from felodds.live import GameInput, evaluate_game
    rng = np.random.default_rng(7)
    lag = ["BOS", "TOR", "VAN", "SEA", "COL", "DAL"]
    styrka = dict(zip(lag, (1.15, 1.05, 1.0, 0.95, 0.9, 1.1)))
    rader, dag = [], pd.Timestamp("2025-10-01")
    for i in range(700):
        h, a = rng.choice(lag, 2, replace=False)
        rader.append(dict(date=dag + pd.Timedelta(days=i // 3), home=h, away=a, hsog=float(rng.poisson(29 * styrka[h])),
                          asog=float(rng.poisson(27.5 * styrka[a]))))
    g = pd.DataFrame(rader)
    w1 = S.walk_forward(g)
    g2 = g.copy()
    g2.loc[g2.index[-1], ["hsog", "asog"]] = [80.0, 5.0]
    w2 = S.walk_forward(g2)
    assert np.allclose(w1[["mu_h", "mu_a", "k", "rho"]].to_numpy(), w2[["mu_h", "mu_a", "k", "rho"]].to_numpy())   # ingen läckage
    T = S.tillstand_efter(g)
    assert T.vantat("BOS", "COL")[0] > T.vantat("COL", "BOS")[0] and T.n == 700          # starkare lag väntas skjuta mer
    k, rho = T.spridning()
    p = [S.p_over(29.0, k, x) for x in S.LINJER_LAG]
    assert all(a > b for a, b in zip(p, p[1:])) and 0.4 < S.p_over(29.0, k, 28.5) < 0.6  # avtar med linjen
    assert abs(S.p_over_total(29, 27, k, rho, 55.5) + (1 - S.p_over_total(29, 27, k, rho, 55.5)) - 1) < 1e-12
    # godkända linjer stämmer med valideringen (data/skott_nhl.json)
    res = json.loads((ROOT / "data" / "skott_nhl.json").read_text())
    namn = {"lag": "shots_team", "total": "shots_total"}
    assert {(namn[m], float(l)) for m, l in res["godkanda"]} == flagging.VALIDATED_SKOTT
    assert flagging.is_validated(dict(familj="shots_team", marknadslinje=27.5))
    assert not flagging.is_validated(dict(familj="shots_total", marknadslinje=54.5))     # föll på kalibreringen
    # marknaderna i en Unibet-fil: lagnamnet i den engelska rubriken kan skilja sig från matchens ("New York" mot "NY")
    off = pd.DataFrame([
        dict(offer_id=1, utfallstyp="OT_OVER", deltagare="", linje=27.5, event_id=9, start="2026-12-01T00:00:00Z", odds=1.9,
             kriterium="Antal skott på mål av NY Islanders - Inklusive förlängning", val_sv="Över",
             kriterium_en="Total Shots on Goal by New York Islanders - Including Overtime"),
        dict(offer_id=2, utfallstyp="OT_UNDER", deltagare="", linje=55.5, event_id=9, start="2026-12-01T00:00:00Z", odds=1.9,
             kriterium="Antal skott på mål - Inklusive förlängning", val_sv="Under",
             kriterium_en="Total Shots on Goal - Including Overtime")])
    gi = GameInput("Philadelphia Flyers", "NY Islanders", 3.0, 2.8, shots_h=29.0, shots_a=27.0, shots_k=k, shots_rho=rho)
    bets = evaluate_game(gi, off)
    assert len(bets) == 2 and bets[0].meta["lag"] == "away" and abs(bets[0].p - S.p_over(27.0, k, 27.5)) < 1e-12
    assert all(flagging.is_validated(b.meta) for b in bets) and bets[0].se == S.SE
    assert evaluate_game(GameInput("Philadelphia Flyers", "NY Islanders", 3.0, 2.8), off) == []   # utan modell: inget
    # rättning: lagens skott = summan av spelarnas
    resultat = pd.DataFrame([dict(game_id=5, date="2026-11-30", home="PHI", away="NYI", hg=3, ag=2, hg_reg=3, ag_reg=2,
                                  outcome="REG", home_win=1)])
    logg = pd.DataFrame([dict(gameId=5, namn="A", team="PHI", skott=20.0), dict(gameId=5, namn="B", team="PHI", skott=11.0),
                         dict(gameId=5, namn="C", team="NYI", skott=26.0)])
    spel = dict(familj="shots_team", home="Philadelphia Flyers", away="NY Islanders", start="2026-12-01T00:00:00Z",
                marknad="Antal skott på mål av NY Islanders - Inklusive förlängning", utfallstyp="OT_OVER", marknadslinje=27.5)
    assert settle(spel, resultat, logg)[0] == "forlorade"                                # 26 skott, över 27,5 förlorar
    assert settle({**spel, "familj": "shots_total", "utfallstyp": "OT_OVER", "marknadslinje": 55.5,
                   "marknad": "Antal skott på mål - Inklusive förlängning"}, resultat, logg)[0] == "vann"   # 57 skott


def test_harledd_1x2_kalibreras_mot_pinnacles_direkta_pris(tmp_path):
    """Plan avsnitt 36: med minst sex par används marknadens oavgjort och lutning i stället för modellens."""
    from felodds import dashboard
    from felodds import databas as DB
    from felodds.odds import devig
    par = pd.DataFrame([dict(ph=p, px=0.222 - 0.12 * abs(p - 0.5)) for p in (0.45, 0.55, 0.54, 0.53, 0.40, 0.67, 0.49)])
    par["p1"] = par["ph"] - par["px"] * (0.5 + 0.6 * (par["ph"] - 0.5))
    kal = D.kalibrera_1x2(par)
    assert kal["n"] == 7 and abs(kal["d0"] - 0.222) < 1e-6 and abs(kal["d1"] - 0.12) < 1e-6 and abs(kal["k"] - 0.6) < 1e-6
    assert D.kalibrera_1x2(par.head(5)) is None                                # för få par: avsnitt 14 gäller
    gammal = D.harled_1x2(0.60, 0.40, 0.24)
    ny = D.harled_1x2(0.60, 0.40, 0.24, kal)
    assert ny[2] == pytest.approx(0.21) and ny[0] > gammal[0] and ny[1] > gammal[1]   # lägre oavgjort: båda lagen upp
    assert abs(sum(ny) - 1) < 1e-12 and abs(sum(gammal) - 1) < 1e-12
    extrem = D.kalibrera_1x2(par.assign(px=0.30))                               # gränserna håller även med konstiga par
    assert D.harled_1x2(0.6, 0.4, 0.24, extrem)[2] == D.OAVGJORT_GRANS[1] and D.GRANS_K[0] <= extrem["k"] <= D.GRANS_K[1]
    # paren läses ur databasen: Pinnacles vinnarmarknad och direkta 1X2 för samma match, nära i tid
    con = DB.connect(tmp_path / "x.db")
    def spara(tid, eid, marknad, priser, home="Boston Bruins", away="Toronto Maple Leafs"):
        rows = pd.DataFrame([dict(event_id=eid, start="2026-12-02T00:00:00Z", home=home, away=away, bookmaker="pinnacle",
                                  market=marknad, outcome=u, point=np.nan, price=o, last_update=tid) for u, o in priser.items()])
        DB.save_fetch(con, tid, "analys", {"kvar": 400}, "x.json", rows)
    for i in range(7):
        spara(f"2026-12-01T18:0{i}:00+00:00", f"e{i}", "h2h", {"Boston Bruins": 1.80 + i * 0.03, "Toronto Maple Leafs": 2.10 - i * 0.03})
        spara(f"2026-12-01T18:1{i}:00+00:00", f"e{i}", "h2h_3_way", {"Boston Bruins": 2.25 + i * 0.04, "Toronto Maple Leafs": 2.75 - i * 0.04,
                                                                       "Draw": 4.30})
    spara("2026-12-01T10:00:00+00:00", "sen", "h2h", {"Boston Bruins": 1.9, "Toronto Maple Leafs": 1.95})
    spara("2026-12-01T18:00:00+00:00", "sen", "h2h_3_way", {"Boston Bruins": 2.4, "Toronto Maple Leafs": 2.5, "Draw": 4.3})   # 8 h isär
    mp = DB.marknadspar_1x2(con, nu="2026-12-02T00:00:00+00:00")
    assert len(mp) == 7 and "sen" not in set(mp["event_id"]) and mp["px"].between(0.19, 0.24).all()
    p2 = devig(np.array([1.80, 2.10]), "shin")
    assert abs(mp.loc[mp.event_id == "e0", "ph"].iloc[0] - p2[0]) < 1e-9
    assert D.kalibrera_1x2(mp) is not None and D.MARKNAD_1X2 is None            # inget globalt läge sätts av sig självt
    # 1X2-raderna markerar bara fynd och möjliga fynd inom användarens odds; plusvärde hos en underdog markeras inte
    rad = lambda utfall, odds, ev, godk, skal: dict(event_id="e", match="A - B", start="2026-12-02T00:00:00Z", outcome=utfall,
                                                    odds=odds, p_fair=(1 + ev) / odds, ev=ev, godkand=godk, skal=skal, p_modell=np.nan)
    from felodds.dashboard_matcher import oddsceller
    html = oddsceller(pd.DataFrame([rad("A", 1.90, 0.05, 0, dashboard.BARA_BH), rad("Draw", 4.3, -0.05, 0, "EV under 3%"),
                                              rad("B", 3.60, 0.06, 0, dashboard.BARA_BH)]), "A", "B")
    assert html.count("fo nara") == 1 and "fo nara'><i>1</i>" in html and "fo bra" not in html


def test_filboken_tar_mojliga_felodds_utan_att_rora_systemets_spel(tmp_path):
    """Plan avsnitt 30 (tillägget): allt utom BH läggs i en egen bok; den ordinarie boken får bara felodds."""
    from felodds.flagging import Bet, classify
    from felodds.spelbok import Spelbok
    def bet(i, odds, p, familj="shots_team", linje=27.5):
        return Bet("A - B", "Antal skott på mål av A", f"Över {linje}", odds, p, 0.05, [],
                   meta=dict(offer_id=i, utfallstyp="OT_OVER", deltagare="", linje=linje, event_id=1, start="2099-01-01T00:00:00Z",
                             familj=familj, marknadslinje=linje))
    # ett tydligt värde bland många marknader utan värde klarar inte BH, men uppfyller allt annat
    bets = [bet(0, 1.90, 0.62)] + [bet(i, 1.90, 0.50) for i in range(1, 400)]
    cl = classify(bets)
    assert cl["felodds"] == [] and [b.meta["offer_id"] for b in cl["mojliga"]] == [0]
    assert classify([bet(0, 1.90, 0.62, linje=54.5), bet(1, 1.9, 0.5)])["mojliga"] == []      # ej validerad linje: aldrig
    assert classify([bet(0, 1.90, 0.56)])["mojliga"] == [] and classify([])["mojliga"] == []  # nedre gränsen under noll
    ensam = classify([bet(0, 1.90, 0.66)])
    assert len(ensam["felodds"]) == 1 and ensam["mojliga"] == []                              # klarar BH: felodds, inte möjligt
    fb = Spelbok.load(tmp_path / "spelbok_mojliga.json")
    rad = lambda b, niva: dict(match=b.match, marknad=b.marknad, val=b.val, odds=b.odds, p=b.p, se=b.se, ev=b.ev, niva=niva, **b.meta)
    df = pd.DataFrame([rad(cl["mojliga"][0], "mojligt")]).assign(registrerad="2026-11-29")
    assert len(fb.lagg_till_fran_flaggor(df, 100)) == 1 and len(fb.lagg_till_fran_flaggor(df, 100)) == 0   # en gång per utfall
    s = Spelbok.load(tmp_path / "spelbok_mojliga.json")
    assert len(s.spel) == 1 and s.spel[0]["insats"] == 100 and s.spel[0]["niva"] == "mojligt" and s.spel[0]["familj"] == "shots_team"


@pytest.mark.usefixtures("utan_chanskrav")
def test_dubbel_med_ett_fynd_och_en_klar_favorit():
    """Plan avsnitt 37: fyllnadsbenet ska ligga nära rättvist pris, i en annan match, och dubbeln ska ha minst +3 %."""
    def rad(eid, utfall, odds, ev, godk, modell_ok=True, ref_ok=True):
        return dict(event_id=eid, match=eid, home="H" + eid, away="B" + eid, start="2026-12-01T00:00:00Z", familj="reg_1x2",
                    market="h2h_3_way", outcome=utfall, point=np.nan, val=utfall, bookmaker="unibet_se", price=odds,
                    p_fair=(1 + ev) / odds, pinnacle_odds=odds, ev=ev, harledd=False, se=0.015, p_modell=np.nan, godkand=godk,
                    modell_ok=modell_ok, ref_ok=ref_ok)
    fynd_ = rad("a", "Ha", 2.10, 0.07, True)                       # fynd över 2,00: ryms inte som singel
    comp = pd.DataFrame([fynd_, rad("b", "Hb", 1.25, -0.005, False),   # klar favorit nära rättvist pris
                         rad("c", "Hc", 1.30, -0.03, False),            # för långt under rättvist pris
                         rad("d", "Hd", 1.28, 0.0, False, modell_ok=False),   # modellen säger emot
                         rad("a", "Ba", 1.30, 0.0, False)])             # samma match som fyndet
    spel = D.pick(comp)
    assert len(spel) == 1 and spel[0]["typ"] == "dubbel" and spel[0].get("fyllnad")
    ben = spel[0]["ben"]
    assert [b["event_id"] for b in ben] == ["a", "b"] and ben[1]["fyllnad"] and "fyllnad" not in ben[0]
    assert D.INTERVALL_DUBBEL[0] <= spel[0]["odds"] <= D.INTERVALL_DUBBEL[1] and spel[0]["ev"] >= D.MIN_EV
    assert abs(spel[0]["ev"] - (1.07 * 0.995 - 1)) < 1e-9          # dubbelns värde = fyndets gånger fyllnadsbenets
    # ryms fyndet som singel väljs singeln: den har högre värde än dubbeln med ett ben under rättvist pris
    comp2 = pd.DataFrame([rad("a", "Ha", 1.90, 0.07, True), rad("b", "Hb", 1.25, -0.005, False)])
    s2 = D.pick(comp2)
    assert len(s2) == 1 and s2[0]["typ"] == "singel"
    # utan fynd blir det ingen dubbel, hur många favoriter som än finns
    assert D.pick(pd.DataFrame([rad("b", "Hb", 1.25, 0.0, False), rad("c", "Hc", 1.30, 0.0, False)])) == []
    # ett svagt fynd plus en favorit under rättvist pris når inte +3 % tillsammans
    assert D.pick(pd.DataFrame([rad("a", "Ha", 2.10, 0.035, True), rad("b", "Hb", 1.25, -0.01, False)])) == []


def test_speltips_kraver_varde_och_minst_60_procent():
    """Plan avsnitt 38 E: varje ben i systemets spel ska ha minst 60 % chans; hög chans utan värde räcker aldrig."""
    def rad(eid, odds, p, godk):
        return dict(event_id=eid, match=eid, home="H" + eid, away="B" + eid, start="2026-12-01T00:00:00Z", familj="ml",
                    market="h2h", outcome="H" + eid, point=np.nan, val="H" + eid, bookmaker="unibet_se", price=odds, p_fair=p,
                    pinnacle_odds=odds, ev=odds * p - 1, harledd=False, se=0.015, p_modell=np.nan, godkand=godk,
                    modell_ok=True, ref_ok=True)
    comp = pd.DataFrame([rad("a", 1.95, 0.56, True),      # värde men 56 %: inget speltips
                         rad("b", 1.70, 0.63, True),      # värde och 63 %: speltips
                         rad("c", 1.30, 0.75, False)])    # hög chans utan värde: aldrig ett eget spel
    spel = D.pick(comp)
    assert [b["event_id"] for s_ in spel for b in s_["ben"]] == ["b"] and spel[0]["typ"] == "singel"
    assert D.pick(comp[comp["event_id"] != "b"]) == []
    assert D.MIN_CHANS == 0.60
