"""Ett spel utan linje gjorde spelbokens linje-kolumn till object och kraschade mätningen mot slutpriset, så att
kvällens uppladdning aldrig sparades (fel som rättats 2026-12-13)."""
import pandas as pd

from felodds.clv import ledger_clv


def test_linje_med_none_kraschar_inte():
    L = pd.DataFrame(dict(offer_id=[1, 2], utfallstyp=["OT_OVER", "OT_YES"], deltagare=[None, "X"], linje=[27.5, None], odds=[1.9, 1.5]))
    L["linje"] = L["linje"].astype(object)
    C = pd.DataFrame(dict(offer_id=[1], utfallstyp=["OT_OVER"], deltagare=[None], linje=[27.5],
                          stangning_odds=[1.8], stangning_p=[0.55], hamtad=["x"]))
    m = ledger_clv(L, C)
    assert len(m) == 1 and abs(m["clv"].iloc[0] - 0.045) < 1e-9
