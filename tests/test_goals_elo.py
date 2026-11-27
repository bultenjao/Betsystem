import numpy as np
import pandas as pd
import pytest

from felodds.elo import Elo
from felodds.goals import GoalModel, MatchProbs, score_matrix
from felodds.simulate import synthetic_league


@pytest.fixture(scope="module")
def league():
    return synthetic_league(n_teams=12, n_rounds=8, seed=1)


def test_score_matrix_sums_to_one():
    for rho in (0.0, -0.05, 0.05):
        assert score_matrix(3.1, 2.8, rho).sum() == pytest.approx(1.0)


def test_markets_consistent():
    m = MatchProbs(3.2, 2.7, -0.02)
    r = m.reg_1x2()
    assert sum(r.values()) == pytest.approx(1)
    assert sum(m.moneyline().values()) == pytest.approx(1)
    assert m.moneyline()["1"] > r["1"]  # förlängning ger hemmalaget extra chans
    assert m.total_reg(5.5)["over"] + m.total_reg(5.5)["under"] == pytest.approx(1)
    # inkl. förlängning har alltid minst lika hög över-sannolikhet
    for line in (4.5, 5.5, 6.5):
        assert m.total_incl_ot(line)["over"] >= m.total_reg(line)["over"] - 1e-12
    # puck line: -1.5 i ordinarie tid = vinst med minst två mål
    p = m.handicap_reg(-1.5)["1"]
    assert p == pytest.approx(float(m.M[(m.i - m.j) >= 2].sum()))
    # -1.5 inkl. förlängning är samma som i ordinarie tid (förlängning ger bara 1 mål)
    assert m.handicap_incl_ot(-1.5)["1"] == pytest.approx(p)
    # +1.5 inkl. förlängning: borta förlorar bara om hemma vinner med 2+
    assert m.handicap_incl_ot(1.5)["1"] == pytest.approx(1 - float(m.M[(m.j - m.i) >= 2].sum()))
    assert 0 < m.goes_to_shootout() < m.p_draw


def test_team_total_incl_ot_ge_reg():
    m = MatchProbs(3.0, 3.0)
    for line in (1.5, 2.5, 3.5):
        assert m.team_total_incl_ot("home", line)["over"] >= m.team_total_reg("home", line)["over"]


def test_periods_sum_roughly_to_game():
    m = MatchProbs(3.2, 2.8)
    lam = sum(m.period(k).lh + m.period(k).la for k in (1, 2, 3))
    assert lam == pytest.approx(6.0, rel=1e-6)


def test_goal_model_recovers_strengths(league):
    games, truth = league
    gm = GoalModel(half_life_days=10_000, ridge=0.5).fit(games)
    est = np.array([gm.att[t] for t in sorted(truth["att"])])
    tru = np.array([truth["att"][t] for t in sorted(truth["att"])])
    assert np.corrcoef(est, tru)[0, 1] > 0.6
    assert gm.home == pytest.approx(truth["home"], abs=0.06)
    lh, la = gm.lambdas("T00", "T01")
    assert 1.5 < lh < 5 and 1.5 < la < 5


def test_goal_model_no_leakage(league):
    games, _ = league
    cut = games["date"].iloc[len(games) // 2]
    a = GoalModel().fit(games, as_of=cut)
    tampered = games.copy()
    tampered.loc[tampered["date"] >= cut, "hg_reg"] = 15  # framtida data ändras
    b = GoalModel().fit(tampered, as_of=cut)
    assert a.att == pytest.approx(b.att)


def test_elo_learns(league):
    games, truth = league
    p = Elo(k=8).run(games)
    assert p.between(0, 1).all()
    strength = {t: truth["att"][t] + truth["dfn"][t] for t in truth["att"]}
    best = max(strength, key=strength.get)
    worst = min(strength, key=strength.get)
    e = Elo(k=8)
    e.run(games)
    assert e.ratings[best] > e.ratings[worst]


def test_tie_boost_fitted_to_observed_draws(league):
    games, _ = league
    g = games.copy()
    # gör fler oavgjorda än Poisson ger: sätt var femte match till lika
    idx = g.index[::5]
    g.loc[idx, "ag_reg"] = g.loc[idx, "hg_reg"]
    gm = GoalModel(half_life_days=10_000).fit(g)
    assert gm.tie_boost > 1.05
    m = MatchProbs(3.3, 3.45, tie_boost=1.35)
    assert m.p_draw > MatchProbs(3.3, 3.45, tie_boost=1.0).p_draw
    assert sum(m.reg_1x2().values()) == pytest.approx(1)
