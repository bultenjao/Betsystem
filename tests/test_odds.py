import math

import numpy as np
import pytest

from felodds import odds as O


def test_american_decimal_roundtrip():
    assert O.american_to_decimal(150) == pytest.approx(2.5)
    assert O.american_to_decimal(-200) == pytest.approx(1.5)
    for d in (1.25, 1.91, 2.0, 3.4):
        assert O.american_to_decimal(O.decimal_to_american(d)) == pytest.approx(d)


def test_overround():
    assert O.overround([1.91, 1.91]) == pytest.approx(2 / 1.91 - 1)


@pytest.mark.parametrize("method", list(O.METHODS))
def test_devig_sums_to_one(method):
    for book in ([1.91, 1.91], [2.6, 4.2, 2.45], [1.15, 5.5], [1.66, 4.9, 4.5]):
        p = O.devig(book, method)
        assert p.sum() == pytest.approx(1.0, abs=1e-9)
        assert np.all(p > 0)


@pytest.mark.parametrize("method", list(O.METHODS))
def test_devig_fair_book_unchanged(method):
    book = [2.0, 4.0, 4.0]
    assert O.devig(book, method) == pytest.approx([0.5, 0.25, 0.25])


def test_devig_symmetric_book_equal():
    for m in O.METHODS:
        assert O.devig([1.9, 1.9], m) == pytest.approx([0.5, 0.5])


def test_shin_and_power_favour_favourite_vs_proportional():
    # Favorit-longshot-bias: Shin och power lägger mer av marginalen på longshoten.
    book = [1.20, 4.80]
    prop = O.devig_proportional(book)
    assert O.devig_shin(book)[0] > prop[0]
    assert O.devig_power(book)[0] > prop[0]


def test_devig_unknown_method():
    with pytest.raises(ValueError):
        O.devig([2, 2], "magi")


def test_invalid_odds():
    with pytest.raises(ValueError):
        O.implied([1.0, 2.0])


def test_ev_and_fair_odds():
    assert O.expected_value(0.5, 2.2) == pytest.approx(0.1)
    assert O.fair_odds(0.25) == pytest.approx(4.0)


def test_clv():
    # Tog 2.10, stängningen avmarginaliserad 0.50 -> CLV +5 %
    assert O.clv(2.10, 0.50) == pytest.approx(0.05)
    assert O.clv_log(2.10, 2.0) == pytest.approx(math.log(1.05))


def test_combo_independent():
    assert O.combo_odds([1.5, 1.6]) == pytest.approx(2.4)
    assert O.combo_prob_independent([0.6, 0.5]) == pytest.approx(0.3)


def test_combo_correlated_identity_equals_independent():
    assert O.combo_prob_correlated([0.6, 0.5], np.eye(2)) == pytest.approx(0.3)


def test_combo_correlated_positive_raises_joint_prob():
    p_ind = O.combo_prob_independent([0.6, 0.5])
    p_pos = O.combo_prob_correlated([0.6, 0.5], [[1, 0.5], [0.5, 1]])
    p_neg = O.combo_prob_correlated([0.6, 0.5], [[1, -0.5], [-0.5, 1]])
    assert p_neg < p_ind < p_pos
    # perfekt korrelation -> min(p)
    assert O.combo_prob_correlated([0.6, 0.5], [[1, 1], [1, 1]]) == pytest.approx(0.5, abs=1e-3)


def test_combo_three_legs():
    p = O.combo_prob_correlated([0.7, 0.6, 0.8], np.eye(3))
    assert p == pytest.approx(0.336)


def test_kelly_capped_and_nonnegative():
    assert O.kelly_fraction(0.4, 2.0) == 0.0
    assert 0 < O.kelly_fraction(0.6, 2.0) <= 0.05
