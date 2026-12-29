"""Plan avsnitt 69: högst två singlar av samma typ per dag, och "Spela inte" när för många ordinarie saknas."""
import json

import pytest
from datetime import datetime, timezone

from felodds import dashboard as D
from felodds import januari as JAN
from felodds import notiser as N
from felodds import startelva_live as SL
from felodds import tips as T
from tests.test_januari_2026_12_29 import _par, jan      # noqa: F401

NU = datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc)
START = "2026-12-30T20:00:00+00:00"


def _elva(startar, ute=True, lag="Lincoln"):
    return dict(lag=lag, ute=ute, ordinarie=10, startar=startar, saknas=["X"] * (10 - startar)) if ute else dict(lag=lag, ute=False)


def test_hogst_en_av_samma_typ(jan, monkeypatch):      # noqa: F811
    b = [_par(f"H{i} - B{i}", 0.80 - i / 100, 1.60, 2.40) for i in range(3)]
    annan = _par("K - L", 0.70, 1.70, 2.10, fam="player_points")
    assert [x.match for x in T.valj(b + [annan])] == ["H0 - B0", "K - L"]
    # dagens tidigare tips räknas; samma spel får ligga kvar
    bok = [dict(match=x.match, val=x.val, familj="shots_total", utfallstyp="OT_OVER", start=x.meta["start"], tips=True,
                tid="2026-12-30T09:00:00") for x in b[1:]]
    assert [x.match for x in T.valj(b, bok)] == ["H1 - B1", "H2 - B2"]
    assert len(T.valj(b, [dict(x, start="2026-12-29T18:00:00Z") for x in bok])) == 1          # en annan speldag
    monkeypatch.setattr(JAN, "PA", False)
    assert len(T.valj(b)) == 3


def test_speltyp():
    assert JAN.speltyp("shots_team", "OT_UNDER") == JAN.speltyp("shots_total", "OT_UNDER") != JAN.speltyp("shots_team", "OT_OVER")
    assert JAN.speltyp("fb_kort_lag", "OT_UNDER") == JAN.speltyp("fb_kort_total", "OT_UNDER") == ("fb_kort", "under")
    assert JAN.speltyp("fb_raddn_lag", "OT_OVER") == JAN.speltyp("fb_sot_total", "OT_OVER") == ("skott", "over")


def test_spela_inte_bara_for_laget_spelet_galler(jan, monkeypatch):      # noqa: F811
    bada = dict(lag=[_elva(6), _elva(9)], start=START, hemma="Burnley", borta="Lincoln City")
    assert SL.spela_inte(bada, "home") and not SL.spela_inte(bada, "away") and SL.spela_inte(bada, None)
    assert not SL.spela_inte(dict(lag=[_elva(7)]), "home") and not SL.spela_inte(dict(lag=[_elva(0, ute=False)]))
    ben = dict(id="b", match="Burnley - Lincoln City", start=START, sida="home")
    assert SL.stopp(dict(ben=[ben]), {"match|x": bada}) and not SL.stopp(dict(ben=[dict(ben, sida="away")]), {"match|x": bada})
    monkeypatch.setattr(JAN, "PA", False)
    assert not SL.stopp(ben, {"b": bada})


def test_kort_bok_och_notis(jan, tmp_path):      # noqa: F811
    x = dict(id="b", match="Burnley - Lincoln City", start=START, sida="home", liga="E1", familj="fb_hornor_lag", stat="hornor",
             marknad="M", val="Burnley över 4.5 hörnor", odds=1.7, p=0.7, ev=0.19, traff=9, matcher=10, oddschans=0.59, linje=4.5,
             utfallstyp="OT_OVER", over=True, grans=4.5, senaste=[6.0] * 9 + [3.0], niva="mojligt", tips=True, status="oppen",
             registrerad="2026-12-30T10:00:00+00:00")
    kort = D._tipskort(1, dict(x, stopp=True, startelva="Osäker: bara 6 av 10"))
    assert "<span class='dom rod'>Spela inte</span>" in kort and "För många ordinarie" in kort and "data-sida='home'" in kort
    assert "Spela inte" not in D._tipskort(1, x)
    assert "Spela inte" in D._kombokort(dict(ben=[x, x], odds=2.2, p=0.5, ev=0.1, stopp=True))
    (tmp_path / "fotboll_startelva.json").write_text(json.dumps(dict(spel={"b": dict(lag=[_elva(6)], start=START)})))
    (tmp_path / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[x], kombos=[])))
    (tmp_path / "spelbok_fotboll.json").write_text(json.dumps(dict(spel=[x])))
    assert any(h["titel"].startswith("Spela inte · ") for h in N.handelser(tmp_path, NU))
    assert SL.mark_bok(tmp_path, NU) == 1 and SL.mark_bok(tmp_path, NU) == 0
    assert json.loads((tmp_path / "spelbok_fotboll.json").read_text())["spel"][0]["elva_stopp"] is True
    assert "märkt Spela inte" in D._historik_fotboll(tmp_path, [])[0]["detalj"]
    from felodds import statistik as ST
    assert "Märkta Spela inte" in ST.uppdelning_html(ST.fotbollsrader(tmp_path, "alla"))


def test_rangordnas_efter_sammanvagt_varde(jan, monkeypatch):      # noqa: F811
    """Variant 161: modellens favorit med svagt stöd i Unibets pris hamnar efter ett spel med högre sammanvägt värde."""
    hog = _par("A - B", 0.70, 1.80, 1.75)          # modellen +26 %, Unibet cirka 49 %
    stod = _par("C - D", 0.68, 1.80, 2.60)         # modellen +22 %, Unibet cirka 59 %
    hog.meta["p_vagd"], stod.meta["p_vagd"] = 0.58, 0.64
    stod.meta["familj"] = "player_points"          # olika typ: högst en av varje typ per dag (avsnitt 70)
    assert hog.ev_lag > stod.ev_lag
    assert [b.match for b in T.valj([hog, stod])] == ["C - D", "A - B"]
    rader = [T.rad(hog), T.rad(stod)]
    assert [x["match"] for x in T.basta(rader, [])[0]] == ["C - D", "A - B"]
    assert T.rang(dict(odds=2.2, ben=[dict(p_vagd=0.6), dict(p_vagd=0.7)])) == pytest.approx(2.2 * 0.6 * 0.7 - 1)
    assert T.rang(dict(odds=2.0, ev_lag=0.5)) == float("-inf")
    monkeypatch.setattr(JAN, "PA", False)
    assert [b.match for b in T.valj([hog, stod])] == ["A - B", "C - D"]


def test_kortets_varde_ar_det_sammanvagda(jan, monkeypatch):      # noqa: F811
    x = dict(ev=0.20, odds=1.78, p=0.68, p_vagd=0.60)
    assert D._vardet(x) == pytest.approx(0.068) and "+7" in D._vardechip(D._vardet(x))
    assert D._vardet(dict(ev=0.20, odds=1.78)) == 0.20            # äldre rad utan sammanvägd chans
    monkeypatch.setattr(JAN, "PA", False)
    assert D._vardet(x) == 0.20
