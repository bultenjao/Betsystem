import numpy as np
import pandas as pd
import pytest

from felodds import evaluate as E
from felodds.ensemble import fit_weights, pool, run_ensemble, scale_lambdas_to_ml
from felodds.features import build_features, design_matrix, haversine_km, ARENA
from felodds.goals import MatchProbs
from felodds.simulate import synthetic_league


@pytest.fixture(scope="module")
def games():
    g, _ = synthetic_league(n_teams=12, n_rounds=12, seed=5)
    names = list(ARENA)[:12]
    m = {f"T{i:02d}": names[i] for i in range(12)}
    g["home"] = g["home"].map(m)
    g["away"] = g["away"].map(m)
    return g


def test_haversine():
    assert haversine_km(ARENA["NYR"], ARENA["NYI"]) < 50
    assert 3500 < haversine_km(ARENA["BOS"], ARENA["LAK"]) < 4300


def test_features_exclude_own_game(games):
    F = build_features(games)
    # första matchen för varje lag har ingen historik
    first = games.sort_values("date").groupby("home").head(1).index
    assert F.loc[first, "h_f_gf"].isna().any()
    # att ändra en match utfall får inte ändra dess egna faktorer
    i = games.index[len(games) // 2]
    g2 = games.copy()
    g2.loc[i, "hg_reg"] = 12
    F2 = build_features(g2)
    pd.testing.assert_series_equal(F.loc[i], F2.loc[i], check_names=False)


def test_design_matrix_groups(games):
    F = build_features(games)
    X = design_matrix(F, ["vila", "form_mal"])
    assert {"d_rest", "d_b2b", "d_g7", "d_f_gf", "d_f_ga"} <= set(X.columns)


def test_fit_weights_prefers_good_component():
    rng = np.random.default_rng(0)
    true = rng.uniform(0.2, 0.8, 3000)
    y = (rng.random(3000) < true).astype(int)
    good = true
    noise = np.full(3000, 0.5)
    w = fit_weights(np.c_[good, noise], y)
    assert w[0] > w[1]
    assert pool(np.c_[good, noise], np.array([1.0, 0.0])) == pytest.approx(good, abs=1e-6)


def test_scale_lambdas_to_ml():
    lh, la = scale_lambdas_to_ml(3.0, 3.0, 0.6)
    assert MatchProbs(lh, la).moneyline()["1"] == pytest.approx(0.6, abs=1e-6)
    assert lh + la == pytest.approx(6.0, rel=0.05)


def test_run_ensemble_end_to_end(games):
    start = games["date"].iloc[int(len(games) * 0.45)]
    out = run_ensemble(games, start, step_days=14, min_train=300, min_history=300)
    assert len(out) > 200
    assert out["p_cal"].between(0, 1).all()
    assert (out["p_lag"] <= out["p_cal"]).all() and (out["p_cal"] <= out["p_hog"]).all()
    ll = E.log_loss(out["p_cal"], out["home_win"])
    assert ll < np.log(2)
