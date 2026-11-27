"""Komponenter (målmodell, Elo, ML), ensemble viktad efter faktisk prestanda och kalibrering.

run_ensemble kör walk-forward. I varje fönster:
  1. Komponenterna tränas på matcher före fönstret och förutsäger fönstret.
  2. Ensemblens vikter skattas på komponenternas TIDIGARE osedda prognoser.
  3. Kalibreringen anpassas på ensemblens TIDIGARE osedda prognoser.
Ingenting i ett fönster påverkas av fönstrets egna utfall.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer

from .calibrate import Calibrator
from .elo import Elo
from .features import build_features, design_matrix
from .goals import GoalModel, MatchProbs

OUTCOMES = ("hg_reg", "ag_reg", "hg", "ag", "home_win", "outcome", "hxg", "axg", "hsog", "asog",
            "hpp_opp", "hpp_g", "app_opp", "app_g")


def _logit(p):
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def fit_weights(P: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Vikter på simplex som minimerar log loss för en logit-pool av komponenterna."""
    L = _logit(P)
    k = P.shape[1]

    def nll(z):
        w = np.exp(z) / np.exp(z).sum()
        p = 1 / (1 + np.exp(-(L @ w)))
        p = np.clip(p, 1e-9, 1 - 1e-9)
        return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))

    res = minimize(nll, np.zeros(k), method="Nelder-Mead", options={"maxiter": 2000})
    return np.exp(res.x) / np.exp(res.x).sum()


def pool(P: np.ndarray, w: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-(_logit(P) @ w)))


def run_ensemble(games: pd.DataFrame, start, step_days: int = 7, groups: list[str] | None = None,
                 goal_kw: dict | None = None, elo_kw: dict | None = None, ml_kind: str = "logreg",
                 components: tuple = ("p_goal", "p_elo", "p_ml"), ml_C: float = 0.05,
                 min_train: int = 300, min_history: int = 400) -> pd.DataFrame:
    """Returnerar en rad per testmatch med komponenternas, ensemblens och den kalibrerade sannolikheten
    för att hemmalaget vinner (inkl. förlängning), samt 1X2 i ordinarie tid och väntade mål."""
    groups = groups if groups is not None else ["vila", "resor", "form_mal", "form_xg", "skott", "pp_bp", "malvakt", "skador"]
    goal_kw = goal_kw or {}
    elo_kw = elo_kw or {}
    g = games.sort_values("date").copy()
    g["date"] = pd.to_datetime(g["date"])
    F_all = build_features(g)  # rullande, exkluderar egna matchen -> inget läckage
    X_all = design_matrix(F_all, groups)

    # Elo körs sekventiellt; sannolikheten före varje match är osedd per konstruktion.
    elo_p = Elo(**elo_kw).run(g)

    hist = []  # tidigare osedda prognoser (för vikter och kalibrering)
    rows = []
    t = pd.Timestamp(start)
    end = g["date"].max()
    while t <= end:
        t2 = t + pd.Timedelta(days=step_days)
        tr = g[g["date"] < t]
        te = g[(g["date"] >= t) & (g["date"] < t2)]
        if len(tr) < min_train or te.empty:
            t = t2
            continue
        gm = GoalModel(**goal_kw).fit(tr.drop(columns=[c for c in ("home_win",) if c in tr.columns]), as_of=t)
        comp = pd.DataFrame(index=te.index)
        lam = [gm.lambdas(r.home, r.away) for r in te.itertuples()]
        mp = [MatchProbs(lh, la, gm.rho, tie_boost=gm.tie_boost) for lh, la in lam]
        comp["p_goal"] = [m.moneyline()["1"] for m in mp]
        comp["p_elo"] = elo_p.loc[te.index].to_numpy()
        # ML: tränas på tidigare matcher (faktorer + Elo före matchen) mot utfallet
        Xtr = X_all.loc[tr.index].assign(elo=_logit(elo_p.loc[tr.index]))
        Xte = X_all.loc[te.index].assign(elo=_logit(elo_p.loc[te.index]))
        ytr = tr["home_win"].astype(int).to_numpy()
        if ml_kind == "gbm":
            ml = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=150, l2_regularization=1.0,
                                                min_samples_leaf=40)
        else:
            ml = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=ml_C, max_iter=500))
        Xtr_f = Xtr.dropna(axis=1, how="all")
        ml.fit(Xtr_f, ytr)
        comp["p_ml"] = np.clip(ml.predict_proba(Xte[Xtr_f.columns])[:, 1], 0.05, 0.95)

        # vikter och kalibrering från tidigare osedda prognoser
        H = pd.concat(hist) if hist else pd.DataFrame()
        cols = list(components)
        if len(H) >= min_history:
            w = fit_weights(H[cols].to_numpy(), H["home_win"].to_numpy(int))
        else:
            w = np.ones(len(cols)) / len(cols)
        comp["p_ens"] = pool(comp[cols].to_numpy(), w)
        cal = Calibrator().fit(H["p_ens"].to_numpy(), H["home_win"].to_numpy(int)) if len(H) >= min_history else Calibrator()
        if len(H) < min_history:
            cal.chosen = "ingen"
        comp["p_cal"] = cal.transform(comp["p_ens"].to_numpy())
        spread = comp[cols].std(axis=1).to_numpy()
        iv = [cal.interval(p, model_se=s) for p, s in zip(comp["p_cal"], spread)]
        comp["p_lag"] = [a for a, _ in iv]
        comp["p_hog"] = [b for _, b in iv]
        comp["vikter"] = [dict(zip(cols, np.round(w, 3)))] * len(comp)
        comp["kalibrering"] = cal.chosen
        comp["lh"] = [l[0] for l in lam]
        comp["la"] = [l[1] for l in lam]
        reg = [m.reg_1x2() for m in mp]
        comp["p_reg1"] = [r["1"] for r in reg]
        comp["p_regX"] = [r["X"] for r in reg]
        comp["p_reg2"] = [r["2"] for r in reg]
        comp = comp.join(te[[c for c in ("date", "home", "away", "home_win", "hg_reg", "ag_reg", "outcome") if c in te.columns]])
        rows.append(comp)
        hist.append(comp[cols + ["p_ens", "home_win"]])
        t = t2
    return pd.concat(rows) if rows else pd.DataFrame()


def scale_lambdas_to_ml(lh: float, la: float, p_target: float, rho: float = 0.0, tie_boost: float = 1.35) -> tuple[float, float]:
    """Justerar förhållandet mellan väntade mål (totalen behålls) så att moneyline matchar ensemblen.

    Så blir alla marknader (1X2, totals, puck line) konsistenta med den kalibrerade sannolikheten.
    """
    from scipy.optimize import brentq

    def f(s):
        return MatchProbs(lh * s, la / s, rho, tie_boost=tie_boost).moneyline()["1"] - p_target

    try:
        s = brentq(f, 0.3, 3.0)
    except ValueError:
        return lh, la
    return lh * s, la / s
