"""Ett rött kort räknas som 2 kort i kortmarknaderna, som hos Unibet (användaren 2026-12-19)."""
import json
from datetime import datetime, timezone

import pandas as pd

from felodds import antalsmodell as A
from felodds import fotbollsfiler as FF


def _hist():
    return pd.DataFrame([dict(liga="SP1", home="Getafe", away="Valencia", datum=pd.Timestamp("2026-12-13"),
                              hy=3.0, ay=1.0, hr=0.0, ar=1.0, hc=4.0, ac=5.0, hg=1.0, ag=0.0)])


def test_rott_kort_ar_tva():
    d = A.las_statistik(_hist())
    assert d["kort_a"].iloc[0] == 3 and d["kort_h"].iloc[0] == 3


def _spel(status="vann", **x):
    s = dict(id="x|fb_kort_lag|2.5|away|OT_UNDER", liga="SP1", home="Getafe", away="Valencia",
             start="2026-12-13T20:00:00+00:00", familj="fb_kort_lag", stat="kort", sida="away", linje=2.5,
             utfallstyp="OT_UNDER", odds=1.8, insats=100.0, status=status, vinst=80.0, kalla="apifootball",
             kontrollerad=True)
    s.update(x)
    return s


def test_rattat_kortspel_rattas_om_en_gang(tmp_path):
    (tmp_path / "spelbok_fotboll.json").write_text(json.dumps(dict(spel=[_spel()])), encoding="utf-8")
    nu = datetime(2026, 12, 19, 18, tzinfo=timezone.utc)
    FF.avgor(tmp_path, _hist(), nu=nu)
    s = FF.las_bok(tmp_path)[0]
    assert s["status"] == "forlorade" and s["vinst"] == -100 and s["omrattad"] and s["kortregel"] == A.KORTREGEL
    assert s["faktiskt"] == 3
    FF.avgor(tmp_path, _hist(), nu=nu)                 # andra gången händer inget
    assert FF.las_bok(tmp_path)[0]["omrattad"] == s["omrattad"]


def test_oforandrat_kortspel_markeras_utan_omrattning(tmp_path):
    (tmp_path / "spelbok_fotboll.json").write_text(json.dumps(dict(spel=[_spel(sida="home", linje=3.5)])), encoding="utf-8")
    FF.avgor(tmp_path, _hist(), nu=datetime(2026, 12, 19, 18, tzinfo=timezone.utc))
    s = FF.las_bok(tmp_path)[0]
    assert s["status"] == "vann" and "omrattad" not in s and s["kortregel"] == A.KORTREGEL
