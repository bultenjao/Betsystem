import numpy as np
import pandas as pd
import pytest

from felodds import evaluate as E
from felodds.backtest import walk_forward
from felodds.calibrate import Calibrator
from felodds.goals import GoalModel, MatchProbs
from felodds.simulate import synthetic_league


def test_scores_basic():
    assert E.brier([1, 0], [1, 0]) == 0
    assert E.log_loss([0.5, 0.5], [1, 0]) == pytest.approx(np.log(2))
    P = np.array([[0.5, 0.3, 0.2], [0.2, 0.2, 0.6]])
    assert E.log_loss_multi(P, [0, 2]) == pytest.approx(-(np.log(0.5) + np.log(0.6)) / 2)
    assert E.brier_multi(P, [0, 2]) > 0


def test_wilson_and_calibration_table():
    lo, hi = E.wilson(0.5, 100)
    assert lo < 0.5 < hi
    rng = np.random.default_rng(0)
    p = rng.uniform(0.1, 0.9, 5000)
    y = rng.random(5000) < p
    assert E.ece(p, y) < 0.03


def test_roi_and_clv():
    s = E.roi_summary([2.0, 2.0, 2.0, 2.0], [1, 0, 1, 0])
    assert s["roi"] == pytest.approx(0.0)
    c = E.clv_summary([2.1, 2.1], [0.5, 0.5])
    assert c["clv"] == pytest.approx(0.05)


def test_benjamini_hochberg():
    out = E.benjamini_hochberg([0.001, 0.02, 0.04, 0.5], q=0.1)
    assert list(out) == [True, True, True, False]
    assert not E.benjamini_hochberg([0.5, 0.6], q=0.1).any()


def test_reality_check_no_edge_not_significant():
    rng = np.random.default_rng(1)
    R = rng.choice([1.0, -1.0], size=(400, 30))  # 30 strategier utan edge
    rc = E.reality_check(R, n_boot=500)
    assert rc["p_varde"] > 0.05  # bästa av 30 ska inte se signifikant ut


def test_p_value_positive_ev():
    assert E.p_value_positive_ev(0.6, 0.05, 2.0) < 0.05
    assert E.p_value_positive_ev(0.45, 0.05, 2.0) > 0.5


def test_calibrator_fixes_overconfidence():
    rng = np.random.default_rng(2)
    true = rng.uniform(0.2, 0.8, 4000)
    y = (rng.random(4000) < true).astype(int)
    over = np.clip(0.5 + (true - 0.5) * 1.8, 0.01, 0.99)  # överkonfident modell
    cal = Calibrator().fit(over, y)
    assert cal.chosen in ("platt", "isotonisk")
    assert E.log_loss(cal.transform(over), y) < E.log_loss(over, y)
    lo, hi = cal.interval(0.6)
    assert lo < 0.6 < hi


def test_calibrator_never_returns_extreme_probabilities():
    # Isotonisk regression gav 0,000001/0,999999 i ändarna (log loss 12,6 för en match i backtestet).
    rng = np.random.default_rng(5)
    p = rng.uniform(0.3, 0.75, 600)
    y = (rng.random(600) < p).astype(int)
    y[np.argsort(p)[-15:]] = 1   # alla de mest säkra blev hemmasegrar
    y[np.argsort(p)[:15]] = 0
    for method in ("isotonisk", "platt", "auto"):
        cal = Calibrator(method=method).fit(p, y)
        out = cal.transform(np.r_[p, 0.001, 0.999])
        assert out.min() >= 0.02 and out.max() <= 0.98


def test_calibrator_small_sample_does_nothing():
    cal = Calibrator().fit([0.3, 0.6, 0.7], [0, 1, 1])
    assert cal.chosen == "ingen"


def test_walk_forward_no_leakage_and_calibrated_on_synthetic():
    games, _ = synthetic_league(n_teams=12, n_rounds=10, seed=3)
    seen_max = []

    def predict(train, test):
        assert "hg_reg" not in test.columns  # utfall får inte skickas in
        seen_max.append((train["date"].max(), test["date"].min()))
        gm = GoalModel(half_life_days=200, ridge=2.0).fit(train)
        rows = []
        for i, r in test.iterrows():
            m = MatchProbs(*gm.lambdas(r["home"], r["away"]), gm.rho)
            rows.append(dict(index=i, p_ml_home=m.moneyline()["1"]))
        return pd.DataFrame(rows).set_index("index")

    start = games["date"].iloc[len(games) // 2]
    pr = walk_forward(games, predict, start, step_days=14)
    assert all(tr < te for tr, te in seen_max)
    ll = E.log_loss(pr["p_ml_home"], pr["home_win"])
    assert ll < np.log(2)  # bättre än slantsingling på data med verklig styrkeskillnad
