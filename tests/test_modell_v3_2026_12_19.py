"""Modellversion 3 (plan avsnitt 62, variant 135): istid i powerplay för spelarens skott, bara nya matcher."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import kalibrering as KAL
from felodds import spelarlogg as SL


def _historik(n=12, seed=1):
    rng = np.random.default_rng(seed)
    toi = rng.uniform(14, 20, n)
    pp = np.r_[rng.uniform(0, 1, n - 5), rng.uniform(2.5, 4, 5)]       # flyttad till powerplay de fem senaste
    return pd.DataFrame(dict(playerId=1, gameId=np.arange(n), namn="A B", position="F", toi=toi, pp_toi=pp,
                             date=pd.date_range("2025-10-01", periods=n), skott=2.0, poang=0.0, assist=0.0, mal=0.0,
                             opp="BOS"))


def test_pp_x_samma_som_i_valideringen():
    import kalibrering_v3 as V
    h = _historik()
    x_lib = SL.pp_andel_x(h)
    # valideringens räkning (kalibrering_v3.pp_andel) på samma matcher plus en ny match: x för den nya raden
    L = pd.concat([h, h.tail(1).assign(gameId=999, date=h["date"].max() + pd.Timedelta(days=2))], ignore_index=True)
    from felodds.spelarlogg import SEASON_WINDOW, TOI_HALF_LIFE, TOI_N  # noqa: F401
    toi, ppv = L["toi"].to_numpy(), L["pp_toi"].to_numpy()
    j = len(L) - 1
    tw = 0.5 ** (np.arange(min(TOI_N, j)) / TOI_HALF_LIFE)
    sen = (tw * ppv[j - len(tw):j][::-1]).sum() / (tw * toi[j - len(tw):j][::-1]).sum()
    fon = ppv[max(0, j - SEASON_WINDOW):j].sum() / toi[max(0, j - SEASON_WINDOW):j].sum()
    assert abs(x_lib - (sen - fon)) < 1e-12
    assert x_lib > 0.05
    assert hasattr(V, "pp_andel")


def test_pp_x_utan_kand_powerplay_ar_noll():
    h = _historik().assign(pp_toi=np.nan)
    assert SL.pp_andel_x(h) == 0.0
    assert SL.pp_andel_x(_historik().drop(columns=["pp_toi"])) == 0.0
    assert SL.to_player_input(_historik()).pp_x > 0.05


def test_bara_nya_matcher_far_version_3():
    gammal = next(iter(KAL.GAMLA_V3 - KAL.GAMLA))
    assert not KAL.ny_modell3(gammal) and KAL.ny_modell(gammal)          # uppladdad efter v2: stannar på v2
    assert not KAL.ny_modell3(next(iter(KAL.GAMLA)))
    assert KAL.ny_modell3("1099999999")
    p = 0.55
    assert abs(KAL.kalibrera3(p, 0.0, KAL.PP_SKOTT) - KAL.kalibrera3(p, 0, (KAL.PP_SKOTT[0], KAL.PP_SKOTT[1], 0))) < 1e-12
    assert KAL.kalibrera3(p, 0.1, KAL.PP_SKOTT) > KAL.kalibrera3(p, 0.0, KAL.PP_SKOTT)


def test_med_pp_lagger_till_kolumnen():
    logs = pd.DataFrame(dict(playerId=[1, 1], gameId=[10, 11]))
    sk = pd.DataFrame(dict(playerId=[1, 1, 1], gameId=[10, 10, 11], situation=["5on4", "all", "all"], icetime=[120.0, 900.0, 800.0]))
    ut = SL.med_pp(logs, sk)
    assert ut["pp_toi"].iloc[0] == 2.0 and np.isnan(ut["pp_toi"].iloc[1])
