"""Spelarmodeller: skott på mål, poäng, assist och mål.

Takt per 60 minuter skattas med en gamma-Poisson-modell (Bayesiansk krympning mot en
positionsbaserad prior), viktad så att senare matcher väger tyngre. Väntad istid tas från
de senaste matcherna. Motståndarens tillåtna skott justerar takten. Fördelningen är negativ
binomial, där överspridningen kommer både från osäkerheten i takten och från matchvariation.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.stats import nbinom, poisson

# Ungefärliga ligasnitt per 60 minuter, alla spelsituationer (kalibreras på data när den finns).
PRIOR_RATE60 = {"skott": {"F": 6.6, "D": 4.2}, "poang": {"F": 1.9, "D": 1.2}, "assist": {"F": 1.15, "D": 1.0},
                "mal": {"F": 0.75, "D": 0.22}}
# Prior-styrka uttryckt i minuter istid (hur mycket "låtsasdata" priorn motsvarar).
PRIOR_MINUTES = {"skott": 240.0, "poang": 600.0, "assist": 600.0, "mal": 900.0}
GAME_OVERDISPERSION = 0.12  # extra variation mellan matcher utöver Poisson (skott)


@dataclass
class PlayerInput:
    namn: str
    position: str            # "F" eller "D"
    season_count: float      # t.ex. skott hela säsongen
    season_toi_min: float    # total istid i minuter hela säsongen
    recent_counts: list      # senaste matcher, nyast först
    recent_toi_min: list     # istid i minuter, nyast först
    opp_factor: float = 1.0  # motståndarens tillåtna (skott eller mål) / ligasnitt


def rate_posterior(p: PlayerInput, stat: str = "skott", recent_weight_half_life: float = 6.0) -> tuple[float, float]:
    """Returnerar (form, skala) för gammafördelningen av takten per minut."""
    prior = PRIOR_RATE60[stat][p.position] / 60.0
    m0 = PRIOR_MINUTES[stat]
    a = prior * m0
    b = m0
    # säsongen (exklusive de senaste matcherna för att inte dubbelräkna)
    rc, rt = np.asarray(p.recent_counts, float), np.asarray(p.recent_toi_min, float)
    s_cnt = max(p.season_count - rc.sum(), 0.0)
    s_toi = max(p.season_toi_min - rt.sum(), 0.0)
    a += s_cnt
    b += s_toi
    if len(rc):
        w = 0.5 ** (np.arange(len(rc)) / recent_weight_half_life)
        w = w / w.mean()  # de senaste väger mer, men totalvikten bevaras
        a += float((w * rc).sum())
        b += float((w * rt).sum())
    return a, 1.0 / b


def expected_toi(p: PlayerInput, n: int = 5) -> float:
    t = np.asarray(p.recent_toi_min[:n], float)
    if len(t) == 0:
        return p.season_toi_min / max(1, 1)
    w = 0.5 ** (np.arange(len(t)) / 3.0)
    return float((w * t).sum() / w.sum())


def count_distribution(p: PlayerInput, stat: str = "skott", toi: float | None = None):
    """Returnerar en scipy-fördelning för antalet (skott/poäng/...) i nästa match."""
    shape, scale = rate_posterior(p, stat)
    toi = expected_toi(p) if toi is None else toi
    mean = shape * scale * toi * p.opp_factor
    # takt-osäkerhet: gammafördelning -> negativ binomial med r = shape (+ matchöverspridning)
    od = GAME_OVERDISPERSION if stat == "skott" else 0.0
    var = mean + mean ** 2 / shape + od * mean ** 2
    if var <= mean * 1.0001:
        return poisson(mean), mean
    r = mean ** 2 / (var - mean)
    return nbinom(r, r / (r + mean)), mean


def p_over(p: PlayerInput, line: float, stat: str = "skott", toi: float | None = None) -> float:
    dist, _ = count_distribution(p, stat, toi)
    return float(dist.sf(np.floor(line)))  # P(X > line) för halvlinjer


def p_at_least(p: PlayerInput, k: int, stat: str = "poang", toi: float | None = None) -> float:
    dist, _ = count_distribution(p, stat, toi)
    return float(dist.sf(k - 1))


def hit_rate(recent_counts: list, line: float, over: bool = True, n: int | None = None) -> tuple[int, int]:
    c = recent_counts[:n] if n else recent_counts
    hits = sum((x > line) if over else (x < line) for x in c)
    return hits, len(c)
