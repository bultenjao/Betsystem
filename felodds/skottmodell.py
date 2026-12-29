"""Skott på mål per lag och i matchen, NHL (plan avsnitt 33). Inklusive förlängning, som Unibets marknader.

Förväntade skott för ett lag = ligasnitt × lagets skottstyrka framåt × motståndarens skottstyrka bakåt.
Styrkorna är tidsviktade snitt av tidigare matcher, krympta mot 1. Antalet skott antas negativt binomialfördelat.
Allt bygger bara på tidigare matcher. Data: MoneyPuck.com och NHL.com.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import nbinom

HALVERING = 15.0        # matcher
PRIOR = 5.0             # krympning mot ligasnittet, i matcher
MIN_MATCHER = 300       # så många matcher krävs innan ligans tal och spridning skattas
LINJER_LAG = tuple(x + 0.5 for x in range(22, 33))      # 22,5–32,5
LINJER_TOTAL = tuple(x + 0.5 for x in range(50, 61))    # 50,5–60,5
SE = 0.05               # osäkerhet per spel i sannolikheten (tumregel, som för spelarspelen)


NIVA_MATCHER = 60       # lag som spelat någon av ligans senaste så många matcher räknas i snittstyrkan


def ligans_niva(styrka, sedd: dict, n: int) -> float:
    """Medelvärdet av de aktiva lagens styrkor framåt och bakåt. Hela ligans drift ligger annars i båda och räknas två gånger."""
    v = [x for lag, i in sedd.items() if n - i <= NIVA_MATCHER for x in styrka(lag)]
    return sum(v) / len(v) if len(v) >= 20 else 1.0


class Tillstand:
    """Löpande tillstånd: lagens styrkor och ligans tal, uppdaterat match för match."""

    def __init__(self, norm: bool = False):
        self.norm = norm                             # dela med ligans snittstyrka (plan avsnitt 70, variant 171)
        self.sedd: dict[str, int] = {}               # lag -> matchnumret när laget senast spelade
        self.a = 0.5 ** (1 / HALVERING)
        self.lag: dict[str, list[float]] = {}        # lag -> [summa framåt, summa bakåt, viktsumma]
        self.n = 0
        self.sum_h = self.sum_a = 0.0                # ligans skott hemma och borta
        self.res: list[tuple[float, float, float, float]] = []   # (mu_h, mu_a, skott_h, skott_a) för spridningen

    def styrka(self, lag: str) -> tuple[float, float]:
        s = self.lag.get(lag, [0.0, 0.0, 0.0])
        return (s[0] + PRIOR) / (s[2] + PRIOR), (s[1] + PRIOR) / (s[2] + PRIOR)

    def snitt(self) -> tuple[float, float]:
        return (self.sum_h / self.n, self.sum_a / self.n) if self.n else (30.0, 28.5)

    def vantat(self, home: str, away: str) -> tuple[float, float]:
        lh, la = self.snitt()
        fh, bh = self.styrka(home)
        fa, ba = self.styrka(away)
        r = self.niva() if self.norm else 1.0
        return lh * fh * ba / r, la * fa * bh / r

    def niva(self) -> float:
        return ligans_niva(self.styrka, self.sedd, self.n)

    def spridning(self) -> tuple[float, float]:
        """(k, rho): negativ binomial-parametern (varians = mu + mu²/k) och korrelationen mellan lagens skott."""
        if len(self.res) < MIN_MATCHER:
            return 60.0, 0.0
        r = np.array(self.res)
        mu = np.concatenate([r[:, 0], r[:, 1]])
        y = np.concatenate([r[:, 2], r[:, 3]])
        over = float(np.mean((y - mu) ** 2 - mu))                 # varians utöver Poisson
        k = float(np.mean(mu ** 2) / over) if over > 1e-9 else 1e6
        rho = float(np.corrcoef(r[:, 2] - r[:, 0], r[:, 3] - r[:, 1])[0, 1])
        return max(k, 5.0), float(np.clip(rho, -0.5, 0.5))

    def uppdatera(self, home: str, away: str, sh: float, sa: float):
        if not (sh == sh and sa == sa):
            return
        mu_h, mu_a = self.vantat(home, away)
        self.res.append((mu_h, mu_a, sh, sa))
        lh, la = self.snitt() if self.n >= 50 else (30.0, 28.5)
        for lag, fram, bak in ((home, sh / lh, sa / la), (away, sa / la, sh / lh)):
            s = self.lag.setdefault(lag, [0.0, 0.0, 0.0])
            s[0], s[1], s[2] = self.a * s[0] + fram, self.a * s[1] + bak, self.a * s[2] + 1.0
            self.sedd[lag] = self.n
        self.n += 1
        self.sum_h += sh
        self.sum_a += sa


def p_over(mu: float, k: float, linje: float) -> float:
    """P(antal > linje) för en negativ binomial med medel mu och varians mu + mu²/k."""
    return float(nbinom.sf(np.floor(linje), k, k / (k + mu)))


def p_over_total(mu_h: float, mu_a: float, k: float, rho: float, linje: float) -> float:
    """Matchens total: negativ binomial med summans medel och varians (inklusive korrelationen)."""
    vh, va = mu_h + mu_h ** 2 / k, mu_a + mu_a ** 2 / k
    mu, var = mu_h + mu_a, vh + va + 2 * rho * np.sqrt(vh * va)
    if var <= mu * 1.0001:
        var = mu * 1.0001
    kt = mu ** 2 / (var - mu)
    return float(nbinom.sf(np.floor(linje), kt, kt / (kt + mu)))


def walk_forward(games: pd.DataFrame, norm: bool = False) -> pd.DataFrame:
    """En rad per match med modellens väntevärden och spridning FÖRE matchen. games: date, home, away, hsog, asog."""
    g = games.sort_values("date").reset_index(drop=True)
    T, rader, k, rho, dag = Tillstand(norm), [], 60.0, 0.0, None
    for r in g.itertuples():
        d = pd.Timestamp(r.date).normalize()
        if d != dag:                       # spridningen skattas om en gång per dag, ur matcher före dagen
            k, rho, dag = *T.spridning(), d
        mu_h, mu_a = T.vantat(r.home, r.away)
        rader.append(dict(date=r.date, home=r.home, away=r.away, hsog=r.hsog, asog=r.asog, mu_h=mu_h, mu_a=mu_a, k=k,
                          rho=rho, n_fore=T.n))
        T.uppdatera(r.home, r.away, r.hsog, r.asog)
    return pd.DataFrame(rader)


def skottmatcher(games: pd.DataFrame, logs: pd.DataFrame) -> pd.DataFrame:
    """Lagens skott på mål per match ur spelarloggarna (summan av spelarnas skott). games: game_id, date, home, away."""
    from .ingest import MONEYPUCK_TEAM_CODES
    s = logs.assign(team=logs["team"].replace(MONEYPUCK_TEAM_CODES)).groupby(["gameId", "team"])["skott"].sum()
    g = games[["game_id", "date", "home", "away"]].copy()
    g["hsog"] = [s.get((i, h), np.nan) for i, h in zip(g["game_id"], g["home"])]
    g["asog"] = [s.get((i, a), np.nan) for i, a in zip(g["game_id"], g["away"])]
    return g.dropna(subset=["hsog", "asog"])


def tillstand_efter(games: pd.DataFrame, norm: bool = False) -> Tillstand:
    T = Tillstand(norm)
    for r in games.sort_values("date").itertuples():
        T.uppdatera(r.home, r.away, r.hsog, r.asog)
    return T
