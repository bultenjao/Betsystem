import numpy as np
import pandas as pd
import pytest

from felodds.clv import closing_fair_probs, ledger_clv, register_flags, summarize
from felodds.livemodel import LiveModel
from felodds.simulate import synthetic_league
from felodds.features import ARENA
from felodds.goals import MatchProbs


def test_closing_and_clv(tmp_path):
    snaps = pd.DataFrame([
        dict(offer_id=1, utfallstyp="OT_OVER", deltagare="", linje=5.5, odds=1.95, hamtad="2026-11-28T15:00:00+00:00", start="2026-11-28T20:00:00Z"),
        dict(offer_id=1, utfallstyp="OT_UNDER", deltagare="", linje=5.5, odds=1.85, hamtad="2026-11-28T15:00:00+00:00", start="2026-11-28T20:00:00Z"),
        dict(offer_id=1, utfallstyp="OT_OVER", deltagare="", linje=5.5, odds=1.80, hamtad="2026-11-28T19:55:00+00:00", start="2026-11-28T20:00:00Z"),
        dict(offer_id=1, utfallstyp="OT_UNDER", deltagare="", linje=5.5, odds=2.00, hamtad="2026-11-28T19:55:00+00:00", start="2026-11-28T20:00:00Z"),
        dict(offer_id=1, utfallstyp="OT_OVER", deltagare="", linje=5.5, odds=1.50, hamtad="2026-11-28T20:30:00+00:00", start="2026-11-28T20:00:00Z"),
    ])
    cl = closing_fair_probs(snaps)
    over = cl[cl["utfallstyp"] == "OT_OVER"].iloc[0]
    assert over["stangning_odds"] == 1.80  # senaste FÖRE start, inte live
    path = register_flags(tmp_path / "f.csv", [dict(offer_id=1, utfallstyp="OT_OVER", deltagare="", linje=5.5, odds=1.95,
                                                     p=0.55, se=0.03, ev=0.07)])
    L = pd.read_csv(path)
    m = ledger_clv(L, cl)
    assert len(m) == 1 and m["clv"].iloc[0] > 0  # tog 1.95, marknaden stängde lägre
    assert summarize(m)["antal_flaggor"] == 1


def test_livemodel_train_and_match():
    g, _ = synthetic_league(n_teams=12, n_rounds=8, seed=7)
    names = list(ARENA)[:12]
    mp = {f"T{i:02d}": names[i] for i in range(12)}
    g["home"] = g["home"].map(mp)
    g["away"] = g["away"].map(mp)
    lm = LiveModel.train(g, g["date"].max() + pd.Timedelta(days=1))
    r = lm.match(names[0], names[1], 0.92, 20, 0.88, 20, team_sv_home=0.90, team_sv_away=0.90)
    assert 1.5 < r["lh"] < 5 and 1.5 < r["la"] < 5
    assert MatchProbs(r["lh"], r["la"], r["rho"], tie_boost=r["tie_boost"]).moneyline()["1"] == pytest.approx(r["p_cal"], abs=1e-4)
    # bättre bortamålvakt -> lägre hemmachans
    r2 = lm.match(names[0], names[1], 0.92, 20, 0.93, 40, team_sv_home=0.90, team_sv_away=0.90)
    # utan lagets räddningsprocent: ingen justering (ingen dubbelräkning)
    r0 = lm.match(names[0], names[1], 0.95, 40, 0.80, 40)
    assert r0["p_goal"] == pytest.approx(lm.match(names[0], names[1])["p_goal"])
    assert r2["p_goal"] < r["p_goal"]
