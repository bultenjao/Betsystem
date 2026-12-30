"""Motståndaren på singelkortets brickor (2026-12-09, användarens önskemål; bara visning).

Varje bricka bland de senaste matcherna får en ruta med motståndarens logga och förkortning, hemma eller borta och
datum när pekaren står på den (eller vid tryck på mobilen). Urval och sannolikheter ändras inte."""
import re

import pandas as pd

from felodds import dashboard as D
from felodds import spelarlogg as SL
from felodds import tips as T
from felodds.flagging import Bet
from csshjalp import DATOR, MOBIL, css  # noqa: F401


def test_spelarloggen_ger_motstandare_i_samma_ordning():
    h = pd.DataFrame(dict(namn=["A"] * 3, position=["F"] * 3, skott=[1.0, 4.0, 2.0], toi=[15.0] * 3,
                          opp=["NSH", "EDM", "CAR"], date=pd.to_datetime(["2026-12-01", "2026-12-03", "2026-12-05"])))
    p = SL.to_player_input(h)
    assert p.recent_counts == [2.0, 4.0, 1.0]                         # nyast först
    assert p.recent_opp == [["CAR", "", "2026-12-05"], ["EDM", "", "2026-12-03"], ["NSH", "", "2026-12-01"]]


def test_rad_haller_ihop_varde_och_motstandare_aven_nar_ett_varde_saknas():
    b = Bet("Carolina Hurricanes - New York Rangers", "Skott", "Över 31.5", 1.8, 0.62, 0.03, [],
            meta=dict(senaste=[33.0, float("nan"), 28.0], motst=[["NYR", "h", "2026-12-07"], ["BOS", "b", "2026-12-05"],
                                                                ["TOR", "b", "2026-12-03"]],
                      utfallstyp="OT_OVER", marknadslinje=31.5, traff=[6, 10]))
    r = T.rad(b)
    assert r["senaste"] == [33.0, 28.0] and r["motst"] == [["NYR", "h", "2026-12-07"], ["TOR", "b", "2026-12-03"]]
    # utan motståndare: tom lista, som förut
    b.meta.pop("motst")
    assert T.rad(b)["motst"] == []


def test_brickorna_far_ruta_med_logga_forkortning_och_datum():
    x = dict(senaste=[33.0, 28.0, 35.0], grans=31.5, over=True,
             motst=[["NYR", "h", "2026-12-07"], ["Toronto Maple Leafs", "b", "2026-12-03"], ["BOS", "", "2026-11-30"]])
    h = D._brickor(x)
    i = re.findall(r"<i tabindex='0' class='([^']*)'>", h)
    assert i == ["in harbt v", "ut harbt v", "in harbt v"]           # äldst till vänster (BOS, TOR, NYR)
    assert h.index("mot BOS") < h.index("mot TOR") < h.index("mot NYR")
    assert "assets.nhle.com/logos/nhl/svg/NYR_dark.svg" in h and "hemma · 7 dec" in h and "borta · 3 dec" in h
    assert "<small>30 nov</small>" in h                              # spelarloggarna säger inte hemma eller borta
    # utan motståndare: brickorna som förut, utan ruta
    h2 = D._brickor(dict(senaste=[33.0, 28.0], grans=31.5, over=True))
    assert "harbt" not in h2 and "<i class='in'>33</i>" in h2


def test_kanterna_far_rutan_inat_och_fotbollslag_far_kod():
    sen = [5.0] * 10
    mot = [[f"Lag {n}", "h", "2026-12-0{0}".format(n % 9 + 1)] for n in range(10)]
    h = D._brickor(dict(senaste=sen, grans=4.5, over=True, motst=mot))
    kl = re.findall(r"class='in harbt ?([vh]?)'", h)
    assert kl[:3] == ["v"] * 3 and kl[-3:] == ["h"] * 3 and set(kl[3:7]) == {""}
    assert D._bricktips(["Man United", "b", "2026-12-06"]).count("mot MUN") == 1
    assert D._bricktips(None) == "" and D._bricktips(["", "h", ""]) == ""


def test_matchens_total_far_tva_rader_en_per_lag():
    x = dict(match="Minnesota Wild - Edmonton Oilers", senaste=[], grans=55.5, over=False,
             senaste_lag=dict(h=[50.0, 60.0], a=[52.0, 58.0]),
             motst_lag=dict(h=[["DAL", "h", "2026-12-07"], ["CHI", "b", "2026-12-05"]],
                            a=[["VAN", "b", "2026-12-06"], ["CGY", "h", "2026-12-04"]]))
    h = D._brickor(x)
    assert h.count("<div class='brickor brlag") == 2
    assert h.index("MIN_dark.svg") < h.index("mot CHI") < h.index("EDM_dark.svg") < h.index("mot CGY")
    assert re.findall(r"class='(in|ut) harbt", h) == ["ut", "in", "ut", "in"]     # under 55,5: 60 och 58 emot
    # bara ett lag med underlag: inga brickor (hellre inget än halva bilden)
    assert D._brickor(dict(x, senaste_lag=dict(h=[50.0], a=[]))) == ""


def test_rad_for_matchens_total_ger_bada_lagen():
    b = Bet("Minnesota Wild - Edmonton Oilers", "Skott", "Under 55.5", 1.8, 0.62, 0.03, [],
            meta=dict(utfallstyp="OT_UNDER", marknadslinje=55.5, traff=[13, 20],
                      senaste_lag=dict(h=[50.0, 60.0], a=[52.0]), motst_lag=dict(h=[["DAL", "h", "2026-12-07"]], a=[])))
    r = T.rad(b)
    assert r["senaste"] == [] and r["senaste_lag"] == dict(h=[50.0, 60.0], a=[52.0])
    assert r["motst_lag"]["h"] == [["DAL", "h", "2026-12-07"]]


def test_veckans_kronor_far_plats_i_kortet():
    # "+307 kr (+77 %)" rann ut över kortets kant när kolumnen var låst till 84 px (2026-12-09)
    from felodds import dashboard
    assert css(".vrad", "", "grid-template-columns") == "84px 90px minmax(0,1fr) auto"
    assert css(".vkr", "", "white-space") == "nowrap"
    assert "minmax(0,1fr) 64px 80px 84px" not in dashboard.CSS
