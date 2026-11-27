"""Walk-forward-backtest utan läckage, och ablationstester av faktorer.

Varje testfönster förutsägs av en modell som bara har sett matcher som spelades
före fönstrets start. predict_fn får aldrig se testfönstrets utfall.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from .evaluate import bootstrap_ci, brier, log_loss, paired_diff_ci


def walk_forward(games: pd.DataFrame, predict_fn: Callable[[pd.DataFrame, pd.DataFrame], pd.DataFrame],
                 start: str | pd.Timestamp, step_days: int = 7, min_train: int = 200) -> pd.DataFrame:
    """predict_fn(train, test) -> DataFrame med samma index som test och sannolikhetskolumner.

    test skickas utan utfallskolumner, så att läckage blir omöjligt via argumenten.
    """
    g = games.sort_values("date").copy()
    g["date"] = pd.to_datetime(g["date"])
    outcome_cols = [c for c in g.columns if c in ("hg_reg", "ag_reg", "hg", "ag", "home_win", "outcome", "hxg", "axg")]
    t = pd.Timestamp(start)
    end = g["date"].max()
    parts = []
    while t <= end:
        t2 = t + pd.Timedelta(days=step_days)
        train = g[g["date"] < t]
        test = g[(g["date"] >= t) & (g["date"] < t2)]
        if len(train) >= min_train and len(test):
            pred = predict_fn(train, test.drop(columns=outcome_cols))
            parts.append(pred.join(test[outcome_cols]))
        t = t2
    return pd.concat(parts) if parts else pd.DataFrame()


def score_binary(preds: pd.DataFrame, pcol: str, ycol: str) -> dict:
    p, y = preds[pcol].to_numpy(float), preds[ycol].to_numpy(float)
    ll = -(y * np.log(np.clip(p, 1e-12, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-12, 1)))
    m, lo, hi = bootstrap_ci(ll)
    return dict(antal=len(p), log_loss=log_loss(p, y), ll_ki=(lo, hi), brier=brier(p, y))


def ablation(games: pd.DataFrame, make_predict: Callable[[list], Callable], features: list, start, pcol: str,
             ycol: str, **wf) -> pd.DataFrame:
    """Tar bort en faktor i taget och mäter förändringen i log loss på osedd data.

    En faktor behålls bara om den förbättrar log loss med ett KI som inte innehåller noll.
    """
    def losses(feats):
        pr = walk_forward(games, make_predict(feats), start, **wf)
        p, y = pr[pcol].to_numpy(float), pr[ycol].to_numpy(float)
        return pr.index, -(y * np.log(np.clip(p, 1e-12, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-12, 1)))

    idx_full, base = losses(features)
    rows = []
    for f in features:
        idx, l = losses([x for x in features if x != f])
        common = idx_full.intersection(idx)
        a = pd.Series(base, idx_full).loc[common].to_numpy()
        b = pd.Series(l, idx).loc[common].to_numpy()
        d, lo, hi = paired_diff_ci(b, a)  # positivt = sämre utan faktorn = faktorn hjälper
        rows.append(dict(faktor=f, forsamring_utan=d, ki_lag=lo, ki_hog=hi, behall=lo > 0))
    return pd.DataFrame(rows).sort_values("forsamring_utan", ascending=False)
