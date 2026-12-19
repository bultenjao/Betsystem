import pandas as pd

from felodds import dashboard as D
from felodds import pappersbok as PB
from felodds import tips as TIPS

T0 = pd.Timestamp(PB.TESTPERIOD_START)
FORE, EFTER = (T0 - pd.Timedelta(hours=1)).isoformat(), (T0 + pd.Timedelta(hours=1)).isoformat()


def test_spel_fran_fore_start_registreras_pa_nytt_med_suffix():
    r = {"id": "123|fb_kort_total|4.5||OT_UNDER"}
    assert PB.test_id(r, FORE, EFTER) == r["id"] + "#t"
    assert PB.test_id(r, EFTER, EFTER) == r["id"]          # redan i testperioden
    assert PB.test_id(r, None, EFTER) == r["id"]           # nytt spel
    assert PB.test_id(r, FORE, FORE) == r["id"]            # före start ändras inget


def test_tips_fran_analyser_fore_start_doljs():
    d = {"granskad": FORE, "tips": [{"match": "A - B"}], "tipskombos": [{"ben": []}]}
    ut = D._utan_gamla_tips(d, "granskad", EFTER)
    assert ut["tips"] == [] and ut["tipskombos"] == []
    d2 = dict(d, granskad=EFTER)
    assert D._utan_gamla_tips(d2, "granskad", EFTER)["tips"] == [{"match": "A - B"}]


def test_gamla_tips_bars_inte_vidare_efter_start():
    gammal = {"granskad": FORE, "tips": [{"match": "A - B", "val": "Under", "start": EFTER}], "datum": "2026-12-19"}
    ny = {"datum": "2026-12-19", "tips": [], "tipskombos": []}
    assert TIPS.behall_tidigare(gammal, ny, nu=EFTER)["tips"] == []
