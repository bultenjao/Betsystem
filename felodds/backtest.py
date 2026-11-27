"""Walk-forward-backtest utan läckage, och ablationstester av faktorer.

Varje testfönster förutsägs av en modell som bara har sett matcher som spelades
före fönstrets start. predict_fn får aldrig se testfönstrets utfall.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from .evaluate import benjamini_hochberg, bootstrap_ci, brier, log_loss, paired_diff_ci, paired_diff_test

# Allt som bara är känt efter matchen. Tas bort ur testdata i walk_forward.
OUTCOME_COLS = ("hg_reg", "ag_reg", "hg", "ag", "home_win", "outcome", "hxg", "axg", "hsog", "asog",
                "hpp_opp", "hpp_g", "app_opp", "app_g", "hg_total", "ag_total")


def walk_forward(games: pd.DataFrame, predict_fn: Callable[[pd.DataFrame, pd.DataFrame], pd.DataFrame],
                 start: str | pd.Timestamp, step_days: int = 7, min_train: int = 200) -> pd.DataFrame:
    """predict_fn(train, test) -> DataFrame med samma index som test och sannolikhetskolumner.

    test skickas utan utfallskolumner, så att läckage blir omöjligt via argumenten.
    """
    g = games.sort_values("date").copy()
    g["date"] = pd.to_datetime(g["date"])
    outcome_cols = [c for c in g.columns if c in OUTCOME_COLS]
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


def _ll(p, y):
    p, y = np.asarray(p, float), np.asarray(y, float)
    return -(y * np.log(np.clip(p, 1e-12, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-12, 1)))


def ablation_runs(run: Callable[[list], pd.DataFrame], features: list, pcol: str, ycol: str,
                  q: float = 0.20, full: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    """Ablation med en godtycklig walk-forward-körning: run(faktorer) -> prognoser per match.

    Tar bort en faktor i taget ur hela modellen och jämför log loss parvis på samma osedda matcher.
    En faktor behålls bara om (1) nedre KI-gränsen för försämringen utan den är > 0 och
    (2) den klarar Benjamini–Hochberg med FDR q över alla prövade faktorer.
    Returnerar (tabell, {faktor: prognoser utan faktorn}); hela modellens prognoser under nyckeln None.
    """
    preds = {None: full if full is not None else run(list(features))}
    base = pd.Series(_ll(preds[None][pcol], preds[None][ycol]), preds[None].index)
    rows = []
    for f in features:
        pr = run([x for x in features if x != f])
        preds[f] = pr
        l = pd.Series(_ll(pr[pcol], pr[ycol]), pr.index)
        common = base.index.intersection(l.index)
        t = paired_diff_test(l.loc[common].to_numpy(), base.loc[common].to_numpy())  # positivt = faktorn hjälper
        rows.append(dict(faktor=f, forsamring_utan=t["diff"], ki_lag=t["ki_lag"], ki_hog=t["ki_hog"], p=t["p"],
                         antal=t["antal"]))
    tab = pd.DataFrame(rows)
    tab["bh_ok"] = benjamini_hochberg(tab["p"].to_numpy(), q=q)
    tab["behall"] = (tab["ki_lag"] > 0) & tab["bh_ok"]
    return tab.sort_values("forsamring_utan", ascending=False).reset_index(drop=True), preds


def ablation(games: pd.DataFrame, make_predict: Callable[[list], Callable], features: list, start, pcol: str,
             ycol: str, q: float = 0.20, **wf) -> pd.DataFrame:
    """Tar bort en faktor i taget och mäter förändringen i log loss på osedd data (walk_forward).

    En faktor behålls bara om den förbättrar log loss med ett KI som inte innehåller noll och
    klarar Benjamini–Hochberg (FDR q) över alla prövade faktorer.
    """
    tab, _ = ablation_runs(lambda feats: walk_forward(games, make_predict(feats), start, **wf), features, pcol, ycol, q=q)
    return tab
