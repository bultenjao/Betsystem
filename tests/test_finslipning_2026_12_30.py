"""Rättade fel inför januaristarten (plan avsnitt 71)."""
import json
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from felodds import fotbollsfiler as FF
from felodds import januari as JAN
from felodds import pappersbok as PB
from felodds import tips as TIPS
from felodds.spelbok import Spelbok

START = "2026-12-30T07:00:00+00:00"


@pytest.fixture
def jan(monkeypatch):
    monkeypatch.setattr(JAN, "PA", True)
    monkeypatch.setattr(JAN, "START", START)
    monkeypatch.setattr(PB, "AKTIV", "jan")
    monkeypatch.setitem(PB.PERIODER, "jan", ("Januari", START, "2100-01-01T00:00:00+00:00"))
    monkeypatch.setitem(PB.PERIODER, "test", ("Testperioden", PB.TESTPERIOD_START, START))


RAD = dict(match="A - B", marknad="m", val="Under 27.5", odds=1.70, p=.65, se=.05, ev=.105, niva="mojligt", tips=False,
           familj="shots_team", utfallstyp="OT_UNDER", event_id=1, offer_id=7, linje=27.5, start="2026-12-31T00:00:00Z",
           p_unibet=.55, p_vagd=.60)


@pytest.mark.parametrize("pkey", ["p", "p_modell"])
def test_boken_far_kortets_odds_nar_spelet_blir_tips(jan, pkey):
    bok = dict(RAD, registrerad="2026-12-30T08:10:00+00:00", status="oppen", p_unibet_sist=.56, odds_sist=1.72)
    bok[pkey] = bok.pop("p")
    assert TIPS.synka_bokflagga([bok], [dict(RAD, odds=1.85, p=.66, p_vagd=.61, p_unibet=.54)], "2026-12-30T11:10:00Z")
    assert (bok["tips"], bok["odds"], bok[pkey], bok["p_vagd"], bok["p_unibet"]) == (True, 1.85, .66, .61, .54)
    assert (bok["odds_forst"], bok["p_forst"]) == (1.70, .65) and "p_unibet_sist" not in bok
    bet = NS(match="A - B", marknad="m", val="Under 27.5", odds=1.80, meta=dict(p_unibet=.57))
    assert not JAN.folj_pris([bok], [bet], "2026-12-30T11:20:00Z")      # mätningen börjar vid tipset, inte vid registreringen
    assert JAN.folj_pris([bok], [bet], "2026-12-30T18:00:00Z")
    TIPS.synka_bokflagga([bok], [dict(RAD, odds=1.95)], "2026-12-30T18:00:00Z")
    assert bok["odds"] == 1.85                                          # ett tips byter aldrig odds


def test_hockeyspel_fran_fore_starten_registreras_igen_en_gang(jan, tmp_path):
    sb = Spelbok.load(tmp_path / "b.json")
    lagg = lambda **k: sb.lagg_till_fran_flaggor(pd.DataFrame([dict(RAD, **k)]).assign(registrerad="2026-12-30"), 100,
                                                 fran=START, alla=True)      # noqa: E731
    lagg()
    sb.spel[0]["tid"] = "2026-12-30T05:00:00+00:00"
    assert len(lagg(odds=1.85, tips=True)) == 1
    sb.spel[1]["tid"] = "2026-12-30T09:00:00+00:00"
    assert not lagg() and [x["odds"] for x in sb.spel] == [1.70, 1.85]


def test_kombo_visas_bara_om_den_finns_i_boken(jan):
    k = NS(ben=[NS(match="A - B", val="x"), NS(match="C - D", val="y")])
    ben = [dict(match="C - D", val="y"), dict(match="A - B", val="x")]
    assert JAN.i_boken([k], [dict(niva="kombo", tid="2026-12-30T09:00:00+00:00", ben=ben)]) == [k]
    assert JAN.i_boken([k], [dict(niva="kombo", tid="2026-12-30T05:00:00+00:00", ben=ben)]) == []
    assert JAN.i_boken([k], []) == []


def test_ombyggnad_visar_inga_tips_som_inte_finns_i_boken(jan, monkeypatch, tmp_path):
    from datetime import datetime, timezone
    now = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)
    bet = NS(match="A - B", marknad="m", val="v", odds=1.8, p=.7, ev=.26, ev_lag=.1, skal=[],
             meta=dict(event_id=1, familj="fb_sot_lag", marknadslinje=2.5, sida="home", utfallstyp="OT_OVER", liga="E0", stat="sot",
                       home="A", away="B", start="2026-12-30T20:00:00Z", traff=[8, 10], p_unibet=.55, p_vagd=.63, offer_id=1))
    monkeypatch.setattr(FF, "Modeller", lambda *a: NS())
    monkeypatch.setattr(FF, "las_fil", lambda f: dict(state="NOT_STARTED", start="2026-12-30T20:00:00Z", hemma="A", borta="B"))
    monkeypatch.setattr(FF, "granska", lambda *a: ([bet], None))
    monkeypatch.setattr(FF, "matchbild", lambda f: None)
    monkeypatch.setattr(FF, "classify", lambda b: dict(felodds=[], mojliga=list(b), bevakning=[]))
    assert not FF.analysera(tmp_path, tmp_path, [tmp_path / "1.json"], None, now, lagg_i_bok=False)["tips"]
    assert len(FF.analysera(tmp_path, tmp_path, [tmp_path / "1.json"], None, now, lagg_i_bok=True)["tips"]) == 1
    assert len(FF.analysera(tmp_path, tmp_path, [tmp_path / "1.json"], None, now, lagg_i_bok=False)["tips"]) == 1
    assert [x["tips"] for x in json.loads((tmp_path / FF.BOK).read_text())["spel"]] == [True]


# ---- användarens beslut 2026-12-30: skott under ska tåla nivåfelet, och bakgrunden räknas mot låset
def _bet(p_hojd, odds=1.85, utfall="OT_UNDER", familj="shots_team", p=.66):
    from felodds.flagging import Bet
    m = dict(familj=familj, utfallstyp=utfall, p_unibet=.52, traff=[8, 10], event_id=1, start="2026-12-31T00:00:00Z")
    m["p_vagd"] = JAN.vag(p, .52)
    if p_hojd is not None:
        m["p_hojd"] = p_hojd
    return Bet("A - B", "m", "Under 27.5", odds, p, .05, meta=m)


def test_hockeyns_skott_under_maste_tala_att_modellen_hojs(jan):
    assert TIPS.ar_tips(_bet(.635))
    assert not TIPS.ar_tips(_bet(.59))                       # under 60 % med höjd modell
    assert not TIPS.ar_tips(_bet(None))                      # saknas räkningen: inget tips
    assert TIPS.ar_tips(_bet(None, utfall="OT_OVER"))        # över-spel påverkas inte
    assert TIPS.ar_tips(_bet(None, familj="fb_hornor_lag"))  # inte heller fotbollens hörnor
    for f in ("fb_kort_lag", "fb_kort_total"):               # korten har samma krav sedan variant 173
        assert TIPS.ar_tips(_bet(.635, familj=f)) and not TIPS.ar_tips(_bet(.59, familj=f)) and not TIPS.ar_tips(_bet(None, familj=f))
        assert TIPS.ar_tips(_bet(None, familj=f, utfall="OT_OVER"))
    assert not JAN.far_bli_komboben(_bet(.635)) and JAN.far_bli_komboben(_bet(.70, p=.72))
    r = TIPS.rad(_bet(.635))
    assert r["p"] == .66 and r["lagsta_odds"] == pytest.approx(max(1.05 / .635, 1.02 / JAN.vag(.635, .52)))


def test_utan_januari_galler_inte_kravet(monkeypatch):
    monkeypatch.setattr(JAN, "PA", False)
    assert TIPS.ar_tips(_bet(None))


def test_p_hojd_raknas_med_hojd_modell():
    from felodds import skottmodell as SM
    from felodds.live import GameInput, evaluate_game
    rader = [dict(offer_id=1, utfallstyp=u, deltagare="", linje=27.5, event_id=9, start="2026-12-31T00:00:00Z", val=v, val_sv=v,
                  kriterium="k", kriterium_en="Total Shots on Goal by Boston Bruins - Including Overtime", odds=1.85)
             for u, v in (("OT_OVER", "Över"), ("OT_UNDER", "Under"))]
    g = GameInput("Boston Bruins", "Detroit Red Wings", 3.0, 2.8, shots_h=27.0, shots_a=26.0)
    ut = {b.meta["utfallstyp"]: b for b in evaluate_game(g, pd.DataFrame(rader))}
    b = ut["OT_UNDER"]
    assert b.meta["p_hojd"] == pytest.approx(1 - SM.p_over(27.0 + JAN.SKOTTLYFT / 2, 60.0, 27.5), abs=1e-3) and b.meta["p_hojd"] < b.p
    assert "p_hojd" not in ut["OT_OVER"].meta


def test_bakgrunden_marks_och_raknas_mot_laset(jan, tmp_path):
    from felodds import statistik as ST
    reg = "2026-12-30T09:00:00+00:00"
    bok = [dict(RAD, registrerad=reg, status="oppen"), dict(RAD, match="C - D", tips=True, registrerad=reg, status="oppen"),
           dict(RAD, match="E - F", registrerad="2026-12-29T09:00:00+00:00", status="oppen")]
    rader = [dict(RAD, odds=1.9), dict(RAD, match="C - D"), dict(RAD, match="E - F")]
    assert TIPS.marka_kvalade(bok, rader, "2026-12-30T11:00:00Z") and not TIPS.marka_kvalade(bok, rader, "2026-12-30T12:00:00Z")
    assert [bool(x.get("kvalad")) for x in bok] == [True, True, False] and bok[0]["odds"] == 1.9 and not bok[0]["tips"]
    for x in bok:
        x["status"], x["vinst"] = "vann", 90.0
    bok.append(dict(bok[0], val="Under 28.5"))                                  # samma match räknas en gång
    bok.append(dict(bok[0], val="Under 28.5", match="C - D"))                   # matchen har redan ett visat tips
    bok.append(dict(match="K", niva="kombo", status="forlorade", registrerad=reg, ben=[], start=RAD["start"]))
    FF.spara_bok(tmp_path, bok)
    r = ST.lasraknare(tmp_path)
    assert (r["singlar"], r["kombos"], r["bakgrund"], r["totalt"]) == (1, 1, 1, 3)
    assert "<b>3</b> av 300 avgjorda" in ST.las_html(tmp_path)
