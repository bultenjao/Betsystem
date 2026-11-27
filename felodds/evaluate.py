"""Utvärdering: Brier, log loss, kalibrering, bootstrap-intervall, ROI, CLV och multipla tester."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

EPS = 1e-12


# ----------------------------------------------------------------- poäng
def brier(p, y) -> float:
    p, y = np.asarray(p, float), np.asarray(y, float)
    return float(np.mean((p - y) ** 2))


def log_loss(p, y) -> float:
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def log_loss_multi(P, y_idx) -> float:
    """P: n×k sannolikheter, y_idx: utfallets index."""
    P = np.clip(np.asarray(P, float), EPS, 1)
    return float(-np.mean(np.log(P[np.arange(len(P)), np.asarray(y_idx)])))


def brier_multi(P, y_idx) -> float:
    P = np.asarray(P, float)
    Y = np.zeros_like(P)
    Y[np.arange(len(P)), np.asarray(y_idx)] = 1
    return float(np.mean(np.sum((P - Y) ** 2, axis=1)))


def calibration_table(p, y, bins: int = 10) -> pd.DataFrame:
    p, y = np.asarray(p, float), np.asarray(y, float)
    edges = np.linspace(0, 1, bins + 1)
    b = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    rows = []
    for k in range(bins):
        m = b == k
        if m.sum() == 0:
            continue
        n = int(m.sum())
        obs = float(y[m].mean())
        lo, hi = wilson(obs, n)
        rows.append(dict(bin=f"{edges[k]:.1f}–{edges[k+1]:.1f}", n=n, modell=float(p[m].mean()), utfall=obs, ki_lag=lo, ki_hog=hi))
    return pd.DataFrame(rows)


def ece(p, y, bins: int = 10) -> float:
    t = calibration_table(p, y, bins)
    return float((t["n"] * (t["modell"] - t["utfall"]).abs()).sum() / t["n"].sum())


def wilson(phat: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    d = 1 + z * z / n
    c = (phat + z * z / (2 * n)) / d
    h = z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


# --------------------------------------------------------------- bootstrap
def bootstrap_ci(values, stat=np.mean, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> tuple[float, float, float]:
    v = np.asarray(values, float)
    if len(v) == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    boots = np.array([stat(v[rng.integers(0, len(v), len(v))]) for _ in range(n_boot)])
    return float(stat(v)), float(np.quantile(boots, alpha / 2)), float(np.quantile(boots, 1 - alpha / 2))


def paired_diff_ci(loss_a, loss_b, **kw) -> tuple[float, float, float]:
    """KI för skillnaden i genomsnittlig förlust (a - b). Negativt = a är bättre."""
    return bootstrap_ci(np.asarray(loss_a) - np.asarray(loss_b), **kw)


def paired_diff_test(loss_a, loss_b, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> dict:
    """Som paired_diff_ci, plus ett ensidigt bootstrap-p-värde för H1: medel(a - b) > 0.

    Samma omsampling som bootstrap_ci (samma frö), så KI och p-värde hänger ihop.
    """
    v = np.asarray(loss_a, float) - np.asarray(loss_b, float)
    rng = np.random.default_rng(seed)
    boots = np.array([v[rng.integers(0, len(v), len(v))].mean() for _ in range(n_boot)])
    p = (np.sum(boots <= 0) + 1) / (n_boot + 1)
    return dict(diff=float(v.mean()), ki_lag=float(np.quantile(boots, alpha / 2)),
                ki_hog=float(np.quantile(boots, 1 - alpha / 2)), p=float(p), antal=len(v))


def paired_diff_test_cluster(loss_a, loss_b, clusters, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> dict:
    """Som paired_diff_test men drar hela kluster (t.ex. matcher) vid omsampling.

    Spelare i samma match beror av varandra; att dra enskilda rader ger då för smala intervall.
    Ensidigt p-värde för H1: medel(a - b) > 0.
    """
    v = np.asarray(loss_a, float) - np.asarray(loss_b, float)
    codes, inv = np.unique(np.asarray(clusters), return_inverse=True)
    sums = np.bincount(inv, weights=v)
    cnts = np.bincount(inv).astype(float)
    rng = np.random.default_rng(seed)
    k = len(codes)
    boots = np.empty(n_boot)
    for i in range(n_boot):
        idx = rng.integers(0, k, k)
        boots[i] = sums[idx].sum() / cnts[idx].sum()
    p = (np.sum(boots <= 0) + 1) / (n_boot + 1)
    return dict(diff=float(v.mean()), ki_lag=float(np.quantile(boots, alpha / 2)),
                ki_hog=float(np.quantile(boots, 1 - alpha / 2)), p=float(p), antal=len(v), kluster=int(k))


# ------------------------------------------------------------ spel, ROI, CLV
def bet_returns(odds, won, stake: float = 1.0) -> np.ndarray:
    o, w = np.asarray(odds, float), np.asarray(won, bool)
    return np.where(w, stake * (o - 1), -stake)


def roi_summary(odds, won, **kw) -> dict:
    r = bet_returns(odds, won)
    mean, lo, hi = bootstrap_ci(r, **kw)
    return dict(antal=len(r), roi=mean, ki_lag=lo, ki_hog=hi, vinst=float(r.sum()))


def clv_summary(taken_odds, closing_fair_prob, **kw) -> dict:
    c = np.asarray(taken_odds, float) * np.asarray(closing_fair_prob, float) - 1
    mean, lo, hi = bootstrap_ci(c, **kw)
    return dict(antal=len(c), clv=mean, ki_lag=lo, ki_hog=hi)


# ---------------------------------------------------------- multipla tester
def benjamini_hochberg(pvals, q: float = 0.1, m: int | None = None) -> np.ndarray:
    """Returnerar en boolesk vektor: vilka hypoteser som förkastas med FDR q.

    m = antal prövade hypoteser, om fler än de p-värden som skickas in (de övriga räknas som p = 1,
    vilket gör korrigeringen försiktigare än full BH).
    """
    p = np.asarray(pvals, float)
    n = len(p)
    if n == 0:
        return np.zeros(0, bool)
    m = n if m is None else max(int(m), n)
    order = np.argsort(p)
    thresh = q * (np.arange(1, n + 1) / m)
    passed = p[order] <= thresh
    k = np.max(np.nonzero(passed)[0]) + 1 if passed.any() else 0
    out = np.zeros(n, bool)
    out[order[:k]] = True
    return out


def reality_check(returns: np.ndarray, n_boot: int = 2000, seed: int = 0) -> dict:
    """Whites reality check (förenklad, iid-bootstrap).

    returns: n_spel × k_strategier (avkastning per spel, NaN där strategin inte spelade).
    Testar om den bästa strategin har positivt väntevärde även efter att man tagit hänsyn
    till att den valdes ut bland k varianter. Litet p = troligare äkta edge.
    """
    R = np.asarray(returns, float)
    means = np.nanmean(R, axis=0)
    best = np.nanmax(means)
    centered = R - means
    rng = np.random.default_rng(seed)
    n = R.shape[0]
    hits = 0
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if np.nanmax(np.nanmean(centered[idx], axis=0)) >= best:
            hits += 1
    return dict(basta_medel=float(best), basta_index=int(np.nanargmax(means)), p_varde=hits / n_boot, antal_varianter=R.shape[1])


def p_value_positive_ev(p: float, se: float, odds: float) -> float:
    """Ensidigt p-värde för H0: väntevärdet <= 0, givet modellens sannolikhet och dess standardfel."""
    breakeven = 1.0 / odds
    if se <= 0:
        return 0.0 if p > breakeven else 1.0
    return float(1 - norm.cdf((p - breakeven) / se))


# ------------------------------------------------------------ variantlogg
@dataclass
class VariantLog:
    """Räknar alla varianter som provats, så att multipla tester kan korrigeras ärligt."""
    path: Path

    def add(self, name: str, params: dict, metrics: dict):
        """Lägger till en variant. En omkörning av exakt samma variant (namn och parametrar) ersätter
        den gamla raden i stället för att räknas två gånger."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.load()
        norm = json.loads(json.dumps(params, default=float))
        rows = [r for r in rows if not (r["namn"] == name and r["parametrar"] == norm)]
        rows.append(dict(namn=name, parametrar=norm, matt=metrics))
        self.path.write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=float))

    def load(self) -> list:
        return json.loads(self.path.read_text()) if self.path.exists() else []

    def count(self) -> int:
        return len(self.load())
