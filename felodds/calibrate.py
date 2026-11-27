"""Kalibrering av sannolikheter (Platt och isotonisk) och osäkerhetsintervall."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from .evaluate import log_loss, wilson

EPS = 1e-6
# Kalibrerade sannolikheter kapas här. Isotonisk regression ger annars 0 eller 1 i ändarna, där
# få observationer finns (en sådan match gav log loss 12,6 i backtestet). Ingen NHL-match ligger nära.
P_MIN, P_MAX = 0.02, 0.98


def _logit(p):
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    return np.log(p / (1 - p))


@dataclass
class Calibrator:
    """Väljer Platt eller isotonisk efter log loss på den senare delen av kalibreringsdatan."""
    method: str = "auto"
    chosen: str = "ingen"
    _platt: LogisticRegression | None = None
    _iso: IsotonicRegression | None = None
    _bins: list = field(default_factory=list)

    def fit(self, p, y) -> "Calibrator":
        p, y = np.asarray(p, float), np.asarray(y, int)
        if len(p) < 200 or len(set(y)) < 2:
            self.chosen = "ingen"  # för lite data: kalibrera inte hellre än att överanpassa
            self._fit_bins(p, y)
            return self
        cut = int(len(p) * 0.7)  # tidsordning antas: senare del används för val
        cands = {}
        if self.method in ("auto", "platt"):
            pl = LogisticRegression(C=1e3).fit(_logit(p[:cut]).reshape(-1, 1), y[:cut])
            cands["platt"] = log_loss(pl.predict_proba(_logit(p[cut:]).reshape(-1, 1))[:, 1], y[cut:])
        if self.method in ("auto", "isotonisk"):
            iso = IsotonicRegression(out_of_bounds="clip", y_min=P_MIN, y_max=P_MAX).fit(p[:cut], y[:cut])
            cands["isotonisk"] = log_loss(iso.predict(p[cut:]), y[cut:])
        cands["ingen"] = log_loss(p[cut:], y[cut:])
        self.chosen = min(cands, key=cands.get)
        if self.chosen == "platt":
            self._platt = LogisticRegression(C=1e3).fit(_logit(p).reshape(-1, 1), y)
        elif self.chosen == "isotonisk":
            self._iso = IsotonicRegression(out_of_bounds="clip", y_min=P_MIN, y_max=P_MAX).fit(p, y)
        self._fit_bins(self.transform(p), y)
        return self

    def transform(self, p) -> np.ndarray:
        p = np.asarray(p, float)
        if self.chosen == "platt":
            out = self._platt.predict_proba(_logit(p).reshape(-1, 1))[:, 1]
        elif self.chosen == "isotonisk":
            out = self._iso.predict(p)
        else:
            out = p
        return np.clip(out, P_MIN, P_MAX)

    def _fit_bins(self, p, y, bins: int = 10):
        edges = np.linspace(0, 1, bins + 1)
        b = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
        self._bins = [(int((b == k).sum()), float(y[b == k].mean()) if (b == k).any() else np.nan) for k in range(bins)]

    def interval(self, p: float, z: float = 1.2816, model_se: float = 0.0) -> tuple[float, float]:
        """Osäkerhetsintervall (standard 80 %) för en kalibrerad sannolikhet.

        Kombinerar hur väl kalibreringen är känd i närheten av p (antal observationer i facket)
        med modellens egen spridning (t.ex. mellan ensemblemedlemmar).
        """
        k = min(int(p * 10), 9)
        n = self._bins[k][0] if self._bins else 0
        se_cal = np.sqrt(p * (1 - p) / n) if n > 0 else 0.15
        se = float(np.sqrt(se_cal ** 2 + model_se ** 2))
        return max(0.0, p - z * se), min(1.0, p + z * se)

    def se(self, p: float, model_se: float = 0.0) -> float:
        lo, hi = self.interval(p, 1.0, model_se)
        return (hi - lo) / 2
