"""Genomgången av hela sidan 2026-12-21: småfel på hockeyn och fotbollen."""
from datetime import datetime, timedelta, timezone

import pandas as pd

from felodds import dashboard as D
from felodds import statistik as ST
from felodds import vecka as VK
from felodds.dashboard_matcher import _kort_dag, _malvakt_i_linje


def test_ingen_lagestid_pa_tipskorten():
    assert "· läge '" not in D.KASSA_JS and "Senaste läge" not in D.KASSA_JS


def test_rubriken_raknar_tips_vars_match_borjat():
    nu = datetime.now(timezone.utc)
    p = dict(typ="singel", status="oppen", forst=nu.isoformat(), vantar=False)
    assert D._startade_idag([p, dict(p, typ="kombo")], "hockey") == (1, 1)
    assert D._startade_idag([p], "fotboll") == (1, 0)
    # väntande tips räknas redan bland dagens singlar, och gårdagens hör inte till idag
    assert D._startade_idag([dict(p, vantar=True)], "fotboll") == (0, 0)
    assert D._startade_idag([dict(p, forst=(nu - timedelta(days=2)).isoformat())], "hockey") == (0, 0)
    assert D._pagar_nu([p]) and not D._pagar_nu([dict(p, status="vann")]) and not D._pagar_nu([dict(p, vantar=True)])


def test_minustecken_och_en_match():
    assert D._fmt_kr(-100) == "−100" and D._fmt_kr(85) == "+85"
    assert D._antal_matcher(1) == "1 match" and D._antal_matcher(5) == "5 matcher"


def test_raddningar_har_eget_namn_i_statistiken():
    assert ST.FOTBOLLSTAT["raddn"] == "Räddningar"


def test_narmast_bara_nar_det_var_nara():
    t = pd.Timestamp("2026-12-21T18:00Z")
    r = dict(sport="hockey", kombo=False, tips=True, p=.6, odds=1.8, status="forlorade", kr=-100.0, start=t, marknad="Skott",
             titel="Anaheim under 27,5", linje=27.5, enhet="skott")
    fran, till = t - pd.Timedelta(days=1), t + pd.Timedelta(days=1)
    assert VK.sammanfatta([dict(r, faktiskt=36.0)], fran, till)["narmast_miss"] is None
    assert VK.sammanfatta([dict(r, faktiskt=29.0)], fran, till)["narmast_miss"] is not None
    assert VK.sammanfatta([dict(r, linje=4.5, faktiskt=6.0)], fran, till)["narmast_miss"] is not None


def test_datum_och_okand_malvakt():
    assert _kort_dag("2026-11-14") == "14 nov"
    start = datetime.now(timezone.utc).isoformat()
    t = dict(linjer={"g": [dict(namn="A B", nr=30)]}, startmalvakt=dict(namn="A B", status="unknown", datum=start[:10]))
    assert _malvakt_i_linje(t, start)[1] == ""
