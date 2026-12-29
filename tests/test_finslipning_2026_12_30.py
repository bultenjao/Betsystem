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
