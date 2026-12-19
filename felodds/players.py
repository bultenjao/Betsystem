"""Spelarmodeller: skott på mål, poäng, assist och mål.

Takt per 60 minuter skattas med en gamma-Poisson-modell (Bayesiansk krympning mot en
positionsbaserad prior), viktad så att senare matcher väger tyngre. Väntad istid tas från
de senaste matcherna. Motståndarens tillåtna skott justerar takten. Fördelningen är negativ
binomial, där överspridningen kommer både från osäkerheten i takten och från matchvariation.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.stats import nbinom, poisson

# Ungefärliga ligasnitt per 60 minuter, alla spelsituationer (kalibreras på data när den finns).
PRIOR_RATE60 = {"skott": {"F": 6.6, "D": 4.2}, "poang": {"F": 1.9, "D": 1.2}, "assist": {"F": 1.15, "D": 1.0},
                "mal": {"F": 0.75, "D": 0.22}}
# Prior-styrka uttryckt i minuter istid (hur mycket "låtsasdata" priorn motsvarar).
PRIOR_MINUTES = {"skott": 240.0, "poang": 600.0, "assist": 600.0, "mal": 900.0}
GAME_OVERDISPERSION = 0.12  # extra variation mellan matcher utöver Poisson (skott)


@dataclass
class PlayerParams:
    """Modellens konstanter. Standard = v1 (ungefärliga värden). Kalibrerade värden läses med load_params."""
    prior_rate60: dict = field(default_factory=lambda: {k: dict(v) for k, v in PRIOR_RATE60.items()})
    prior_minutes: dict = field(default_factory=lambda: dict(PRIOR_MINUTES))
    overdispersion: dict = field(default_factory=lambda: {"skott": GAME_OVERDISPERSION, "poang": 0.0, "assist": 0.0, "mal": 0.0})
    kalla: str = "v1 (okalibrerade standardvärden)"

    def to_dict(self) -> dict:
        return dict(prior_rate60=self.prior_rate60, prior_minutes=self.prior_minutes,
                    overdispersion=self.overdispersion, kalla=self.kalla)


V1_PARAMS = PlayerParams()


def load_params(path) -> PlayerParams:
    """Läser kalibrerade konstanter (data/spelarkalibrering.json). Saknas filen används v1."""
    import json
    from pathlib import Path
    p = Path(path)
    if not p.exists():
        return PlayerParams()
    d = json.loads(p.read_text())["parametrar"]
    return PlayerParams(d["prior_rate60"], d["prior_minutes"], d["overdispersion"], d.get("kalla", str(p)))


@dataclass
class PlayerInput:
    namn: str
    position: str            # "F" eller "D"
    season_count: float      # t.ex. skott hela säsongen
    season_toi_min: float    # total istid i minuter hela säsongen
    recent_counts: list      # senaste matcher, nyast först
    recent_toi_min: list     # istid i minuter, nyast först
    opp_factor: float = 1.0  # motståndarens tillåtna (skott eller mål) / ligasnitt
    recent_opp: list = field(default_factory=list)   # [motståndare, "", datum] per senaste match, nyast först (bara visning)
    pp_x: float = 0.0        # andel istid i powerplay senaste fem minus i fönstret (variant 135, modellversion 3)


def rate_posterior(p: PlayerInput, stat: str = "skott", recent_weight_half_life: float = 6.0,
                   params: PlayerParams | None = None) -> tuple[float, float]:
    """Returnerar (form, skala) för gammafördelningen av takten per minut."""
    params = params or V1_PARAMS
    prior = params.prior_rate60[stat][p.position] / 60.0
    m0 = params.prior_minutes[stat]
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


def nb_sf(mean, shape, od, k_minus_1):
    """P(X > k_minus_1) för negativ binomial med takt-osäkerhet (shape) och matchöverspridning (od).

    Vektoriserad: alla argument kan vara arrayer. Faller tillbaka på Poisson när variansen ~ medel.
    """
    mean = np.asarray(mean, float)
    var = mean + mean ** 2 / np.asarray(shape, float) + od * mean ** 2
    pois = var <= mean * 1.0001
    r = np.where(pois, 1.0, mean ** 2 / np.where(pois, 1.0, var - mean))
    out = nbinom.sf(k_minus_1, r, r / (r + mean))
    return np.where(pois, poisson.sf(k_minus_1, mean), out)


def count_distribution(p: PlayerInput, stat: str = "skott", toi: float | None = None, params: PlayerParams | None = None):
    """Returnerar en scipy-fördelning för antalet (skott/poäng/...) i nästa match."""
    params = params or V1_PARAMS
    shape, scale = rate_posterior(p, stat, params=params)
    toi = expected_toi(p) if toi is None else toi
    mean = shape * scale * toi * p.opp_factor
    # takt-osäkerhet: gammafördelning -> negativ binomial med r = shape (+ matchöverspridning)
    od = params.overdispersion.get(stat, 0.0)
    var = mean + mean ** 2 / shape + od * mean ** 2
    if var <= mean * 1.0001:
        return poisson(mean), mean
    r = mean ** 2 / (var - mean)
    return nbinom(r, r / (r + mean)), mean


def p_over(p: PlayerInput, line: float, stat: str = "skott", toi: float | None = None,
           params: PlayerParams | None = None) -> float:
    dist, _ = count_distribution(p, stat, toi, params)
    return float(dist.sf(np.floor(line)))  # P(X > line) för halvlinjer


def p_at_least(p: PlayerInput, k: int, stat: str = "poang", toi: float | None = None,
               params: PlayerParams | None = None) -> float:
    dist, _ = count_distribution(p, stat, toi, params)
    return float(dist.sf(k - 1))


def hit_rate(recent_counts: list, line: float, over: bool = True, n: int | None = None) -> tuple[int, int]:
    c = recent_counts[:n] if n else recent_counts
    hits = sum((x > line) if over else (x < line) for x in c)
    return hits, len(c)
