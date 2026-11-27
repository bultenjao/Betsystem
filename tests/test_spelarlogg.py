import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from felodds.flagging import VALIDATED_PLAYER, Bet, classify, is_validated
from felodds.players import V1_PARAMS, p_at_least, p_over
from felodds.spelarlogg import (calibrate, match_names, matchday_players, model_probs, pregame_inputs,
                                to_player_input)

ROOT = Path(__file__).resolve().parents[1]


def _logs(n_games=30, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for pid, pos, rate in ((1, "F", 0.12), (2, "D", 0.07), (3, "F", 0.05)):
        for g in range(n_games):
            toi = float(rng.uniform(12, 21))
            rows.append(dict(playerId=pid, namn=f"Spelare {pid}", gameId=1000 + g, season=2025,
                             date=pd.Timestamp("2025-10-01") + pd.Timedelta(days=2 * g), team="AAA", opp="BBB",
                             position=pos, toi=toi, skott=float(rng.poisson(rate * toi)),
                             poang=float(rng.poisson(0.03 * toi)), assist=float(rng.poisson(0.02 * toi)),
                             mal=float(rng.poisson(0.01 * toi))))
    return pd.DataFrame(rows).sort_values(["date", "gameId", "playerId"]).reset_index(drop=True)


def test_vektoriserad_modell_lika_med_skalar_och_utan_framtid():
    logs = _logs()
    L = pregame_inputs(logs)
    P = model_probs(L, V1_PARAMS)
    for i in L.index[L["n_prior"] >= 12][:6]:
        r = L.loc[i]
        hist = logs[(logs["playerId"] == r["playerId"]) & (logs["date"] < r["date"])]
        assert P.loc[i, ("player_shots", 2.5)] == pytest.approx(p_over(to_player_input(hist, 1.0, "skott"), 2.5, "skott"))
        assert P.loc[i, ("player_points", 1)] == pytest.approx(p_at_least(to_player_input(hist, 1.0, "poang"), 1, "poang"))
    # matchens eget utfall påverkar inte dess prognos
    logs2 = logs.copy()
    j = L.index[L["n_prior"] >= 12][0]
    logs2.loc[j, "skott"] = 25
    P2 = model_probs(pregame_inputs(logs2), V1_PARAMS)
    assert P2.loc[j, ("player_shots", 2.5)] == P.loc[j, ("player_shots", 2.5)]


def test_kalibrering_aterfinner_takt():
    logs = _logs(n_games=200, seed=3)
    p = calibrate(logs)
    f = logs[logs.position == "F"]
    assert p.prior_rate60["skott"]["F"] == pytest.approx(f.skott.sum() / f.toi.sum() * 60)
    assert 60 <= p.prior_minutes["skott"] <= 5000


def test_namnmatchning():
    mp = ["Alexis Lafrenire", "J.T. Compher", "Aliaksei Protas", "Ilya Protas", "Elias Pettersson",
          "Elias Pettersson", "Tim Sttzle", "Shea Theodore"]
    m = match_names(["Alexis Lafrenière", "JT Compher", "Alexei Protas", "Elias Pettersson (2004)", "Tim Stützle",
                     "Shea Théodore", "Okänd Spelare"], mp)
    assert m["Alexis Lafrenière"] == "Alexis Lafrenire"
    assert m["JT Compher"] == "J.T. Compher"
    assert m["Alexei Protas"] == "Aliaksei Protas"      # efternamn + initial, Ilya har annan initial
    assert m["Tim Stützle"] == "Tim Sttzle"
    assert m["Shea Théodore"] == "Shea Theodore"
    assert "Elias Pettersson (2004)" not in m            # två med samma namn: matchas aldrig
    assert "Okänd Spelare" not in m
    # matchdag.py skickar en dict {namn: indata}; den ska räknas på nycklarna
    d = {"Shea Theodore": ("indata", "roll"), "J.T. Compher": ("indata", "roll")}
    assert match_names(["Shea Théodore", "JT Compher"], d) == {"Shea Théodore": "Shea Theodore", "JT Compher": "J.T. Compher"}


def test_matchday_players_bara_tidigare_matcher_och_tvetydiga_bort():
    logs = _logs()
    as_of = logs["date"].iloc[len(logs) // 2]
    pl = matchday_players(logs, "AAA", "BBB", as_of, {"BBB": {"skott": 1.2, "mal": 0.9}})
    assert set(pl) == {"Spelare 1", "Spelare 2", "Spelare 3"}
    pins, roll = pl["Spelare 1"]
    hist = logs[(logs.playerId == 1) & (logs.date < as_of)]
    assert pins["skott"].season_count == hist.skott.sum()
    assert pins["skott"].opp_factor == 1.2 and pins["poang"].opp_factor == 0.9
    logs2 = logs.copy()
    logs2.loc[logs2.playerId == 3, "namn"] = "Spelare 1"
    assert set(matchday_players(logs2, "AAA", "BBB", as_of)) == {"Spelare 2"}


def test_grind_per_linje():
    ok = Bet("A - B", "skott", "över 1.5", 2.3, 0.55, 0.02, meta=dict(familj="player_shots", marknadslinje=1.5))
    ej = Bet("A - B", "skott", "över 4.5", 9.0, 0.20, 0.01, meta=dict(familj="player_shots", marknadslinje=4.5))
    assert is_validated(ok.meta) and not is_validated(ej.meta)
    cl = classify([ok, ej])
    assert ok in cl["felodds"] and ej not in cl["felodds"]


def test_godkanda_linjer_stammer_med_valideringsfilen():
    d = json.loads((ROOT / "data" / "spelarkalibrering.json").read_text())
    assert {(f, float(l)) for f, l in d["godkanda_linjer"]} == VALIDATED_PLAYER
