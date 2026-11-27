"""Oddsmatematik: konvertering, marginalborttagning, väntevärde, CLV och kombinationer.

Alla odds är decimala (europeiska) om inget annat anges.
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np
from scipy.optimize import brentq
from scipy.stats import multivariate_normal, norm


# ---------------------------------------------------------------- konvertering
def american_to_decimal(a: float) -> float:
    """Amerikanska odds (+150 / -120) till decimala."""
    if a == 0:
        raise ValueError("amerikanska odds kan inte vara 0")
    return 1 + (a / 100 if a > 0 else 100 / -a)


def decimal_to_american(d: float) -> float:
    if d <= 1:
        raise ValueError("decimalodds måste vara > 1")
    return (d - 1) * 100 if d >= 2 else -100 / (d - 1)


def implied(odds: Sequence[float]) -> np.ndarray:
    o = np.asarray(odds, dtype=float)
    if np.any(o <= 1):
        raise ValueError("alla odds måste vara > 1")
    return 1.0 / o


def overround(odds: Sequence[float]) -> float:
    """Bokens summa av implicita sannolikheter minus 1 (marginalen)."""
    return float(implied(odds).sum() - 1.0)


# ------------------------------------------------------- marginalborttagning
def devig_proportional(odds: Sequence[float]) -> np.ndarray:
    q = implied(odds)
    return q / q.sum()


def devig_power(odds: Sequence[float]) -> np.ndarray:
    """Power-metoden: p_i = q_i^k där k väljs så att summan blir 1."""
    q = implied(odds)
    if abs(q.sum() - 1) < 1e-12:
        return q.copy()
    f = lambda k: float(np.sum(q ** k) - 1.0)
    lo, hi = (1.0, 20.0) if q.sum() > 1 else (0.05, 1.0)
    k = brentq(f, lo, hi)
    p = q ** k
    return p / p.sum()


def devig_shin(odds: Sequence[float]) -> np.ndarray:
    """Shins metod (1993): marginalen antas komma från insiderhandel.

    p_i = (sqrt(z^2 + 4(1-z) q_i^2 / S) - z) / (2(1-z)), S = sum(q), z löses så att sum(p)=1.
    """
    q = implied(odds)
    S = q.sum()
    if abs(S - 1) < 1e-12:
        return q.copy()
    if S < 1:  # "negativ marginal" (arbitrage mellan bolag): fall tillbaka på proportionell
        return q / S

    def probs(z: float) -> np.ndarray:
        return (np.sqrt(z * z + 4 * (1 - z) * q * q / S) - z) / (2 * (1 - z))

    z = brentq(lambda z: float(probs(z).sum() - 1.0), 0.0, 0.4)
    p = probs(z)
    return p / p.sum()


METHODS = {"proportionell": devig_proportional, "power": devig_power, "shin": devig_shin}


def devig(odds: Sequence[float], method: str = "shin") -> np.ndarray:
    try:
        return METHODS[method](odds)
    except KeyError:
        raise ValueError(f"okänd metod {method!r}, välj bland {list(METHODS)}")


# ---------------------------------------------------- värde och stängningslinje
def expected_value(p: float, odds: float) -> float:
    """Väntevärde per insatt krona: p*odds - 1."""
    return p * odds - 1.0


def fair_odds(p: float) -> float:
    if not 0 < p < 1:
        raise ValueError("sannolikheten måste ligga mellan 0 och 1")
    return 1.0 / p


def clv(taken_odds: float, closing_fair_prob: float) -> float:
    """Closing line value: väntevärdet av spelet om stängningslinjen (avmarginaliserad) är sann.

    Positivt värde betyder att du fick bättre odds än marknadens slutliga bedömning.
    """
    return taken_odds * closing_fair_prob - 1.0


def clv_log(taken_odds: float, closing_fair_odds: float) -> float:
    """CLV som logaritmisk kvot, symmetrisk och additiv över många spel."""
    return math.log(taken_odds / closing_fair_odds)


# ------------------------------------------------------------- kombinationer
def combo_odds(odds: Sequence[float]) -> float:
    """Kombinationsodds hos spelbolaget = produkten av benens odds."""
    return float(np.prod(np.asarray(odds, dtype=float)))


def combo_prob_independent(probs: Sequence[float]) -> float:
    return float(np.prod(np.asarray(probs, dtype=float)))


def combo_prob_correlated(probs: Sequence[float], corr: np.ndarray | Sequence[Sequence[float]]) -> float:
    """Sannolikheten att alla ben går in, med korrelation via en Gaussisk copula.

    corr är korrelationsmatrisen för de underliggande latenta variablerna (inte för utfallen).
    Med corr = identitet blir resultatet produkten av sannolikheterna.
    """
    p = np.asarray(probs, dtype=float)
    C = np.asarray(corr, dtype=float)
    n = len(p)
    if C.shape != (n, n):
        raise ValueError("korrelationsmatrisen har fel storlek")
    if np.allclose(C, np.eye(n)):
        return combo_prob_independent(p)
    thresholds = norm.ppf(p)  # ben går in om latent variabel < tröskel
    return float(multivariate_normal(mean=np.zeros(n), cov=C, allow_singular=True).cdf(thresholds))


def combo_ev(probs: Sequence[float], odds: Sequence[float], corr=None) -> float:
    p = combo_prob_independent(probs) if corr is None else combo_prob_correlated(probs, corr)
    return expected_value(p, combo_odds(odds))


# ------------------------------------------------------------------- Kelly
def kelly_fraction(p: float, odds: float, fraction: float = 0.25) -> float:
    """Fraktionell Kelly. ENDAST för simulering i övningsläge.

    Varning: Kelly förutsätter att sannolikheten är exakt rätt. Med osäkra
    sannolikheter leder full Kelly till stora förluster; därför fraktion och tak.
    """
    b = odds - 1.0
    f = (p * b - (1 - p)) / b
    return max(0.0, min(f * fraction, 0.05))
