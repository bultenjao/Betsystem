"""Januarimodellen (plan avsnitt 68): kraven, en kombo per dag, perioden, prisets rörelse."""
import json

import pandas as pd
import pytest

from felodds import dashboard as D
from felodds import januari as JAN
from felodds import pappersbok as PB
from felodds import statistik as ST
from felodds import tips as T
from felodds.flagging import Bet

S0 = "2026-12-30T07:00:00+00:00"


@pytest.fixture
def jan(monkeypatch):
    monkeypatch.setattr(JAN, "START", S0)
    monkeypatch.setattr(JAN, "PA", True)
    monkeypatch.setattr(PB, "AKTIV", "jan")
    monkeypatch.setitem(PB.PERIODER, "jan", ("Januari", S0, "2100-01-01T00:00:00+00:00"))
    monkeypatch.setitem(PB.PERIODER, "test", ("Testperioden", PB.TESTPERIOD_START, S0))


def _par(match, p_over, o_over, o_under=None, fam="shots_team", start="2026-12-30T18:00:00+00:00", sida="OT_OVER"):
    ut = []
    for typ, p, o in (("OT_OVER", p_over, o_over), ("OT_UNDER", 1 - p_over, o_under)):
        if o:
            ut.append(Bet(match, "M", f"{typ} 27.5", o, p, 0.03, meta=dict(familj=fam, utfallstyp=typ, marknadslinje=27.5,
                          offer_id=match, event_id=match, start=start, traff=[8, 10])))
    JAN.satt_pris(ut)
    return next(b for b in ut if b.meta["utfallstyp"] == sida)


def test_sammanvagd_chans():
    b = _par("A - B", 0.70, 1.80, 2.00)
    u = (1 / 1.8) / (1 / 1.8 + 1 / 2)
    assert b.meta["p_unibet"] == pytest.approx(u, abs=1e-4) and u < b.meta["p_vagd"] < 0.70
    ensam = _par("A - B", 0.70, 1.80)
    assert ensam.meta["p_unibet"] == pytest.approx(0.95 / 1.8, abs=1e-4)
    assert JAN.vag(0.6, 0.6) == pytest.approx(0.6)


def test_kraven_galler_bara_januari(jan, monkeypatch):
    bra, tunn = _par("A - B", 0.72, 1.80, 2.00), _par("C - D", 0.62, 1.72, 2.20)
    under = _par("E - F", 0.25, 2.30, 1.60, fam="player_shots", sida="OT_UNDER")
    assert bra.meta["p_vagd"] * 1.80 - 1 >= 0.02 > tunn.meta["p_vagd"] * 1.72 - 1 and tunn.ev > 0.05
    assert T.ar_tips(bra) and not T.ar_tips(tunn) and not T.ar_tips(under)
    monkeypatch.setattr(JAN, "PA", False)
    assert T.ar_tips(tunn) and T.ar_tips(under)


def test_utan_unibets_pris_blir_det_inget_tips(jan):
    b = _par("A - B", 0.72, 1.80, 2.00)
    del b.meta["p_vagd"]
    assert not T.ar_tips(b)


def test_hogst_en_kombo_per_dag(jan):
    bets = [_par(f"H{i} - B{i}", 0.80, 1.50, 2.60) for i in range(4)]
    k = T.kombos(bets)
    assert len(k) == 1 and all(b.meta["p_vagd"] >= 0.60 for b in k[0].ben)
    ben = lambda c: [dict(match=b.match, val=b.val, start=b.meta["start"]) for b in c.ben]      # noqa: E731
    annan = [dict(niva="kombo", tid="2026-12-30T09:00:00", ben=[dict(match="X - Y", val="v", start="2026-12-31T00:00:00+00:00")])]
    assert JAN.nya_kombos(k, annan, ben) == []                                  # nattens match hör till samma kväll
    assert JAN.nya_kombos(k, [dict(annan[0], ben=ben(k[0]))], ben) == k         # samma kombo ligger kvar
    assert JAN.nya_kombos(k, [dict(annan[0], tid="2026-12-29T09:00:00")], ben) == k


def test_lagsta_odds_klarar_bada_kraven(jan):
    assert JAN.lagsta_odds(0.70, 0.60) == pytest.approx(1.70)
    assert JAN.lagsta_odds(0.62, 0.61) == pytest.approx(1.05 / 0.62)


def test_perioderna_delas_vid_starten(jan, monkeypatch):
    monkeypatch.setattr(D, "VISA_TIDIGARE", True)       # dolda för användaren sedan 2026-12-30, men koden finns kvar
    assert PB.period_av({"event_id": "1"}, "2026-12-30T06:59:00+00:00") == "test"
    assert PB.period_av({"event_id": "1"}, "2026-12-30T07:00:00+00:00") == "jan"
    assert PB.period_av({"event_id": "1"}, "2026-12-10T07:00:00+00:00") == "prov"
    assert PB.fore_test("2026-12-30T06:00:00+00:00") and not PB.fore_test("2026-12-30T08:00:00+00:00")
    assert PB.test_id({"id": "a"}, "2026-12-29T12:00:00+00:00", "2026-12-30T08:00:00+00:00") == "a#j"
    h = D._historik_perioder([D._historikrad("singel", n, "A - B", 1.8, "vann", 80.0, "2026-12-30T19:00:00Z", period=n)
                              for n in ("prov", "test", "jan")])
    assert h.count("class='pdel'") == 3 and "class='vald' data-pv='jan'" in h


def test_priset_foljs_till_start(jan):
    b = _par("A - B", 0.72, 1.80, 2.00)
    x = dict(match=b.match, marknad=b.marknad, val=b.val, p_unibet=0.50, tid="2026-12-30T09:00:00", start=b.meta["start"], status=None)
    assert not JAN.folj_pris([x], [b], "2026-12-30T09:10:00+00:00")             # samma hämtning
    assert not JAN.folj_pris([x], [b], "2026-12-30T18:30:00+00:00")             # matchen har startat
    assert JAN.folj_pris([x], [b], "2026-12-30T17:00:00+00:00") and x["p_unibet_sist"] == b.meta["p_unibet"]
    r = ST.prisrorelse([dict(pu=x["p_unibet"], pu_sist=x["p_unibet_sist"])])
    assert r["n"] == 1 and r["vart"] == 1 and r["snitt"] == pytest.approx(100 * (b.meta["p_unibet"] - 0.5))


def test_kortet_visar_sammanvagd_chans():
    h = D._gapstapel(dict(oddschans=0.55, p=0.70, p_vagd=0.62))
    # kortet visar oddset och modellen; den sammanvägda chansen står under "Varför" (2026-12-30, enklare kort)
    assert "Modellen <b>70 %</b>" in h and "Sammanvägd" not in h
    kort = D._tipskort(1, dict(match="A - B", val="Över 2.5", odds=1.9, oddschans=0.55, p=0.70, p_vagd=0.62))
    assert "<dt>Sammanvägd</dt><dd>62 %, mitt emellan modellen och Unibets pris." in kort.split("Varför det här spelet")[1]
