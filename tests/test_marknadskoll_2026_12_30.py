"""Variant 173 (plan avsnitt 72): fotbollens kort under ska klara kraven även när modellen höjs med årets uppmätta fel."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from felodds import antalsmodell as A  # noqa: E402
from felodds import januari as JAN  # noqa: E402
from felodds import kalibrering as KAL  # noqa: E402
from felodds import modellkoll as MK  # noqa: E402
from test_modell_v2_2026_12_19 import FalskDomare, _bets  # noqa: E402


@pytest.mark.parametrize("domare,ab,faktor", [(None, KAL.FOTBOLL, 1.0), (FalskDomare(), KAL.DOMARE, 1.3)])
def test_kort_under_far_chansen_med_hojd_modell(monkeypatch, tmp_path, domare, ab, faktor):
    from felodds import fotbollsfiler as FF
    v = {}
    org = FF.Modeller.vantat
    monkeypatch.setattr(FF.Modeller, "vantat", lambda s, stat, *a: v.setdefault(stat, org(s, stat, *a)))
    b = _bets(monkeypatch, tmp_path, False, domare)
    under, over = b[("fb_kort_total", 4.5, "OT_UNDER")], b[("fb_kort_total", 4.5, "OT_OVER")]
    h, a, k, rho = v["kort"]
    ratt = 1 - KAL.kalibrera(A.p_over_total(h * faktor + JAN.KORTLYFT, a * faktor + JAN.KORTLYFT, k, rho, 4.5), ab["fb_kort_total"])
    assert under.meta["p_hojd"] == pytest.approx(ratt, abs=1e-4)
    assert 0.005 < under.p - under.meta["p_hojd"] < 0.06          # ett litet avdrag, chansen på kortet är oförändrad
    assert "p_hojd" not in over.meta
    assert all("p_hojd" not in x.meta for n, x in b.items() if not n[0].startswith("fb_kort"))
    lag = b[("fb_kort_lag", 1.5, "OT_UNDER")]
    assert lag.meta["p_hojd"] < lag.p


def test_modellkollen_larmar_om_hojningen_saknas():
    from types import SimpleNamespace as N
    bet = lambda **m: N(match="A - B", meta=dict(familj="fb_kort_lag", utfallstyp="OT_UNDER", p_unibet=.5, **m))      # noqa: E731
    ok = lambda b: next(p["ok"] for p in MK.fotboll([], 0, 0, [], "", b, []) if p["namn"] == "Kort under med höjt antal")      # noqa: E731
    assert ok([bet(p_hojd=.5)]) and not ok([bet(p_hojd=.5), bet()])
