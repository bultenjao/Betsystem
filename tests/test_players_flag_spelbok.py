import numpy as np
import pytest

from felodds.flagging import Bet, classify, find_combos, Combo
from felodds.players import PlayerInput, count_distribution, hit_rate, p_at_least, p_over
from felodds.spelbok import Spelbok, simulerad_kelly_insats


def player(**kw):
    base = dict(namn="X", position="F", season_count=60, season_toi_min=25 * 18, recent_counts=[3, 2, 4, 3, 1],
                recent_toi_min=[18, 19, 17, 18, 18])
    base.update(kw)
    return PlayerInput(**base)


def test_shot_distribution_mean_reasonable():
    dist, mean = count_distribution(player())
    assert 2.0 < mean < 3.0
    assert dist.var() > mean  # överspridning


def test_p_over_monotone_in_line_and_opponent():
    p = player()
    assert p_over(p, 1.5) > p_over(p, 2.5) > p_over(p, 3.5)
    assert p_over(player(opp_factor=1.15), 2.5) > p_over(p, 2.5)


def test_shrinkage_low_sample():
    rookie = player(season_count=8, season_toi_min=60, recent_counts=[4, 4], recent_toi_min=[15, 15])
    _, m = count_distribution(rookie)
    raw = 8 / 60 * 15
    assert m < raw  # dras mot priorn


def test_points_probability():
    p = player(season_count=25, recent_counts=[1, 0, 2, 1, 0])
    assert 0 < p_at_least(p, 1, "poang") < 1
    assert p_at_least(p, 2, "poang") < p_at_least(p, 1, "poang")


def test_hit_rate():
    assert hit_rate([3, 2, 4, 3, 1], 2.5) == (3, 5)
    assert hit_rate([0, 1, 2], 1.5, over=False) == (2, 3)


def test_classify_thresholds_and_bh():
    strong = Bet("A-B", "ml", "1", 2.2, 0.62, 0.03, meta={"familj": "ml"})
    weak = Bet("C-D", "mål", "över", 1.9, 0.545, 0.05)
    unvalidated = Bet("E-F", "totals", "under", 2.2, 0.62, 0.03, meta={"familj": "total_reg"})
    noise = [Bet(f"M{i}", "x", "y", 2.0, 0.5, 0.05) for i in range(50)]
    out = classify([strong, weak, unvalidated] + noise)
    assert strong in out["felodds"]
    assert unvalidated not in out["felodds"] and unvalidated in out["bevakning"]
    assert weak in out["bevakning"]
    assert out["antal_granskade"] == 53
    assert classify([])["felodds"] == []


def test_combos_only_cross_match():
    a = Bet("A-B", "x", "1", 2.0, 0.56, 0.02, meta={"familj": "ml"})
    b = Bet("A-B", "y", "1", 2.0, 0.56, 0.02, meta={"familj": "ml"})
    c = Bet("C-D", "z", "1", 2.0, 0.56, 0.02, meta={"familj": "ml"})
    combos = find_combos([a, b, c], max_legs=2)
    assert all(len({l.match for l in co.ben}) == len(co.ben) for co in combos)
    co = Combo((a, c))
    assert co.odds == pytest.approx(4.0)
    assert co.p == pytest.approx(0.3136)
    assert co.ev == pytest.approx(0.2544)
    assert co.ev_lag < co.ev


def test_spelbok_limits(tmp_path):
    # Förlustgränsen räknar med värsta utfallet, så den kan aldrig överskridas
    # (tidigare kunde förlusten bli 40 trots gränsen 30).
    sb = Spelbok(tmp_path / "sb.json", budget=100, forlustgrans=30)
    sb.lagg_till("test", 2.0, 20)
    sb.avgor(0, False)                      # förlorat 20
    with pytest.raises(ValueError):
        sb.lagg_till("test2", 2.0, 20)      # 20 + 20 > 30
    sb.lagg_till("test2", 2.0, 10)          # 20 + 10 = 30: tillåtet
    with pytest.raises(ValueError):
        sb.lagg_till("test3", 2.0, 1)       # öppen insats räknas: 20 + 10 + 1 > 30
    sb.avgor(1, False)
    with pytest.raises(ValueError):
        sb.lagg_till("test3", 2.0, 1)
    s = Spelbok.load(tmp_path / "sb.json").sammanfattning()
    assert s["resultat"] == -30 and "Spelpaus" in s["varning"]
    sb2 = Spelbok(tmp_path / "sb2.json", budget=25)
    sb2.lagg_till("a", 2.0, 20)
    with pytest.raises(ValueError):
        sb2.lagg_till("b", 2.0, 10)         # budget = max total insats
    ins, warn = simulerad_kelly_insats(1000, 0.6, 2.0)
    assert 0 < ins <= 50 and "Simulering" in warn


def test_combo_family_size_mot_upprakning():
    import itertools
    from felodds.flagging import combo_family_size
    bets = [Bet(f"M{i % 4}", "x", str(i), 2.0, 0.5, 0.05, meta={"familj": "ml"}) for i in range(11)]
    bets.append(Bet("M9", "x", "ej", 2.0, 0.5, 0.05, meta={"familj": "total_reg"}))   # ej validerad: räknas inte
    val = bets[:-1]
    brute = sum(1 for k in (2, 3) for c in itertools.combinations(val, k) if len({b.match for b in c}) == k)
    assert combo_family_size(bets, 3) == brute
    assert combo_family_size(bets, 2) == sum(1 for c in itertools.combinations(val, 2) if c[0].match != c[1].match)


def test_combos_bh_korrigering():
    # två starka ben: klarar kombonivån även efter korrigering när familjen är liten
    a = Bet("A-B", "x", "1", 2.0, 0.60, 0.01, meta={"familj": "ml"})
    c = Bet("C-D", "z", "1", 2.0, 0.60, 0.01, meta={"familj": "ml"})
    st = {}
    assert len(find_combos([a, c], max_legs=2, stats=st)) == 1
    assert st["antal_mojliga"] == 1 and st["antal_klarade_bh"] == 1
    # svagare ben (EV +6 %) bland många granskade marknader: klarar EV-kraven men inte BH
    w1 = Bet("E-F", "x", "1", 2.0, 0.53, 0.02, meta={"familj": "ml"})
    w2 = Bet("G-H", "x", "1", 2.0, 0.53, 0.02, meta={"familj": "ml"})
    w3 = Bet("I-J", "x", "1", 2.0, 0.53, 0.02, meta={"familj": "ml"})
    noise = [Bet(f"N{i}", "x", "1", 2.0, 0.48, 0.05, meta={"familj": "ml"}) for i in range(60)]
    st = {}
    out = find_combos([w1, w2, w3] + noise, max_legs=3, stats=st)
    assert st["antal_klarade_ev"] >= 1 and out == [] and st["antal_klarade_bh"] == 0
    assert st["antal_mojliga"] > 30000
