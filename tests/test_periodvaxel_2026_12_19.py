import pandas as pd

from felodds import dashboard as D
from felodds import pappersbok


def _rad(period, titel):
    return D._historikrad("singel", titel, "A - B", 1.8, "vann", 80.0, "2026-12-10T19:00:00Z", period=period)


def test_historiken_delas_i_test_och_prov():
    h = D._historik_perioder([_rad("prov", "Gammalt spel"), _rad("test", "Nytt spel")])
    assert h.count("class='pdel'") == 2 and "Provperioden" in h and "Testperioden" in h
    prov = h.split("data-pv='prov' hidden>")[1].split("<div class='pdel' data-pv='test'>")[0]
    test = h.split("<div class='pdel' data-pv='test'>")[1]
    assert "Gammalt spel" in prov and "Nytt spel" not in prov
    assert "Nytt spel" in test and "Gammalt spel" not in test


def test_tom_testperiod_visar_text():
    h = D._historik_perioder([_rad("prov", "Gammalt spel")])
    assert "Inga tips i testperioden än" in h


def test_perioden_avgors_av_registreringen():
    t0, _ = pappersbok.granser("test")
    assert D._hperiod({"event_id": "nytt-1"}, (t0 + pd.Timedelta(hours=1)).isoformat()) == "test"
    assert D._hperiod({"event_id": "nytt-1"}, (t0 - pd.Timedelta(hours=1)).isoformat()) == "prov"
