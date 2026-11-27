"""Målmodell för ishockey.

Ordinarie tid: tidsviktad Poisson med Dixon-Coles-korrektion för låga resultat.
  log λ_hemma = μ + h + a_hemma - d_borta
  log λ_borta = μ     + a_borta - d_hemma
Ridge-straff (L2) på a och d drar lagen mot ligasnittet, vilket motsvarar
"regression mot medel" och skyddar mot överanpassning på få matcher.

Målet kan vara riktiga mål, xG eller en blandning (quasi-Poisson-likelihood).

Förlängning (3 mot 3, 5 min) och straffar modelleras separat, så att både
marknader för ordinarie tid och "inklusive förlängning och straffläggning" blir rätt.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson

MAX_GOALS = 14

# Andel av målen per period i NHL (period 2 har längst byte och flest mål). Kalibreras på data.
PERIOD_SHARE = (0.31, 0.355, 0.335)
# Förlängning: andel av oavgjorda matcher som avgörs i förlängningen (övriga går till straffar).
P_OT_DECIDED = 0.60
# Hockey har fler oavgjorda resultat i ordinarie tid än ren Poisson ger (lag spelar för förlängningspoängen).
# Standardvärdet ersätts av en faktor som anpassas mot träningsdatan i GoalModel.fit.
TIE_BOOST = 1.35


def dc_tau(x: int, y: int, lh: float, la: float, rho: float) -> float:
    if x == 0 and y == 0:
        return 1 - lh * la * rho
    if x == 0 and y == 1:
        return 1 + lh * rho
    if x == 1 and y == 0:
        return 1 + la * rho
    if x == 1 and y == 1:
        return 1 - rho
    return 1.0


@dataclass
class GoalModel:
    half_life_days: float = 120.0
    ridge: float = 4.0
    xg_weight: float = 0.0  # 0 = bara mål, 1 = bara xG
    teams: list = field(default_factory=list)
    mu: float = 0.0
    home: float = 0.0
    rho: float = 0.0
    att: dict = field(default_factory=dict)
    dfn: dict = field(default_factory=dict)
    fitted_until: pd.Timestamp | None = None
    tie_boost: float = TIE_BOOST

    # ------------------------------------------------------------------ fit
    def fit(self, games: pd.DataFrame, as_of: pd.Timestamp | None = None) -> "GoalModel":
        """games: kolumner date, home, away, hg_reg, ag_reg och valfritt hxg, axg.

        Bara matcher före as_of används (skydd mot läckage).
        """
        g = games.copy()
        g["date"] = pd.to_datetime(g["date"])
        if as_of is not None:
            g = g[g["date"] < pd.Timestamp(as_of)]
        if len(g) < 20:
            raise ValueError("för få matcher för att anpassa modellen")
        ref = pd.Timestamp(as_of) if as_of is not None else g["date"].max() + pd.Timedelta(days=1)
        age = (ref - g["date"]).dt.days.to_numpy(dtype=float)
        w = 0.5 ** (age / self.half_life_days)

        yh = g["hg_reg"].to_numpy(dtype=float)
        ya = g["ag_reg"].to_numpy(dtype=float)
        if self.xg_weight > 0 and {"hxg", "axg"} <= set(g.columns):
            yh = (1 - self.xg_weight) * yh + self.xg_weight * g["hxg"].to_numpy(dtype=float)
            ya = (1 - self.xg_weight) * ya + self.xg_weight * g["axg"].to_numpy(dtype=float)

        self.teams = sorted(set(g["home"]) | set(g["away"]))
        idx = {t: i for i, t in enumerate(self.teams)}
        hi = g["home"].map(idx).to_numpy()
        ai = g["away"].map(idx).to_numpy()
        n = len(self.teams)
        low = (g["hg_reg"].to_numpy() <= 1) & (g["ag_reg"].to_numpy() <= 1)
        hg_i = g["hg_reg"].to_numpy().astype(int)
        ag_i = g["ag_reg"].to_numpy().astype(int)

        def unpack(th):
            return th[0], th[1], th[2], th[3:3 + n], th[3 + n:3 + 2 * n]

        def nll(th):
            mu, h, rho, a, d = unpack(th)
            lh = np.exp(mu + h + a[hi] - d[ai])
            la = np.exp(mu + a[ai] - d[hi])
            ll = w * (yh * np.log(lh) - lh + ya * np.log(la) - la)
            # Dixon-Coles-korrektion för låga resultat
            tau = np.ones_like(lh)
            m00 = low & (hg_i == 0) & (ag_i == 0)
            m01 = low & (hg_i == 0) & (ag_i == 1)
            m10 = low & (hg_i == 1) & (ag_i == 0)
            m11 = low & (hg_i == 1) & (ag_i == 1)
            tau[m00] = 1 - lh[m00] * la[m00] * rho
            tau[m01] = 1 + lh[m01] * rho
            tau[m10] = 1 + la[m10] * rho
            tau[m11] = 1 - rho
            ll = ll + w * np.log(np.clip(tau, 1e-9, None))
            return -ll.sum() + self.ridge * (np.sum(a ** 2) + np.sum(d ** 2))

        x0 = np.zeros(3 + 2 * n)
        x0[0] = np.log(max(np.average(np.r_[yh, ya], weights=np.r_[w, w]), 0.5))
        bounds = [(None, None), (-0.5, 0.5), (-0.2, 0.2)] + [(-1.5, 1.5)] * (2 * n)
        res = minimize(nll, x0, method="L-BFGS-B", bounds=bounds)
        mu, h, rho, a, d = unpack(res.x)
        self.mu, self.home, self.rho = float(mu), float(h), float(rho)
        self.att = {t: float(a[i]) for t, i in idx.items()}
        self.dfn = {t: float(d[i]) for t, i in idx.items()}
        self.fitted_until = ref
        # anpassa oavgjort-faktorn så att modellens oavgjort-andel matchar den observerade (viktad)
        lh_all = np.exp(mu + h + a[hi] - d[ai])
        la_all = np.exp(mu + a[ai] - d[hi])
        pred_draw = np.array([np.trace(score_matrix(x, y, self.rho)) for x, y in zip(lh_all, la_all)])
        obs_draw = (g["hg_reg"].to_numpy() == g["ag_reg"].to_numpy()).astype(float)
        pd_ = np.average(pred_draw, weights=w)
        od_ = np.average(obs_draw, weights=w)
        # b löses ur od = b*pd / (b*pd + 1 - pd)
        b = od_ * (1 - pd_) / max(pd_ * (1 - od_), 1e-9)
        self.tie_boost = float(np.clip(b, 0.8, 1.8))
        return self

    # -------------------------------------------------------------- predict
    def lambdas(self, home: str, away: str, adj_home: float = 1.0, adj_away: float = 1.0) -> tuple[float, float]:
        """Väntade mål i ordinarie tid. adj_* är multiplikativa justeringar (målvakt, skador, vila)."""
        ah, dh = self.att.get(home, 0.0), self.dfn.get(home, 0.0)
        aa, da = self.att.get(away, 0.0), self.dfn.get(away, 0.0)
        lh = np.exp(self.mu + self.home + ah - da) * adj_home
        la = np.exp(self.mu + aa - dh) * adj_away
        return float(lh), float(la)


def score_matrix(lh: float, la: float, rho: float = 0.0, max_goals: int = MAX_GOALS, tie_boost: float = 1.0) -> np.ndarray:
    """Sannolikhet för varje resultat i ordinarie tid, M[i, j] = P(hemma i, borta j).

    tie_boost multiplicerar diagonalen (oavgjort) innan normering."""
    gh = poisson.pmf(np.arange(max_goals + 1), lh)
    ga = poisson.pmf(np.arange(max_goals + 1), la)
    M = np.outer(gh, ga)
    if rho:
        for x in (0, 1):
            for y in (0, 1):
                M[x, y] *= dc_tau(x, y, lh, la, rho)
    if tie_boost != 1.0:
        M[np.diag_indices_from(M)] *= tie_boost
    return M / M.sum()


def ot_home_share(lh: float, la: float, shrink: float = 0.5) -> float:
    """Hemmalagets chans att vinna förlängning/straffar, dragen mot 50 %."""
    s = lh / (lh + la)
    return 0.5 + (s - 0.5) * shrink


@dataclass
class MatchProbs:
    """Alla matchmarknader härledda ur väntade mål i ordinarie tid."""
    lh: float
    la: float
    rho: float = 0.0
    period_share: tuple = PERIOD_SHARE
    p_ot_decided: float = P_OT_DECIDED
    tie_boost: float = TIE_BOOST

    def __post_init__(self):
        self.M = score_matrix(self.lh, self.la, self.rho, tie_boost=self.tie_boost)
        n = self.M.shape[0]
        self.i, self.j = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        self.p_draw = float(np.trace(self.M))
        self.ot_home = ot_home_share(self.lh, self.la)

    # --- ordinarie tid
    def reg_1x2(self) -> dict:
        return {"1": float(self.M[self.i > self.j].sum()), "X": self.p_draw, "2": float(self.M[self.i < self.j].sum())}

    def moneyline(self) -> dict:
        r = self.reg_1x2()
        h = r["1"] + r["X"] * self.ot_home
        return {"1": h, "2": 1 - h}

    def draw_no_bet_reg(self) -> dict:
        r = self.reg_1x2()
        s = r["1"] + r["2"]
        return {"1": r["1"] / s, "2": r["2"] / s}

    def double_chance_reg(self) -> dict:
        r = self.reg_1x2()
        return {"1X": r["1"] + r["X"], "12": r["1"] + r["2"], "X2": r["X"] + r["2"]}

    def total_reg(self, line: float) -> dict:
        over = float(self.M[(self.i + self.j) > line].sum())
        return {"over": over, "under": 1 - over}

    def total_incl_ot(self, line: float) -> dict:
        """Förlängning/straffar räknas som ett mål för vinnande lag (standard hos spelbolag)."""
        tot = self.i + self.j + (self.i == self.j)
        over = float(self.M[tot > line].sum())
        return {"over": over, "under": 1 - over}

    def team_total_reg(self, side: str, line: float) -> dict:
        g = self.i if side == "home" else self.j
        over = float(self.M[g > line].sum())
        return {"over": over, "under": 1 - over}

    def team_total_incl_ot(self, side: str, line: float) -> dict:
        g = (self.i if side == "home" else self.j).astype(float)
        share = self.ot_home if side == "home" else 1 - self.ot_home
        tie = self.i == self.j
        # vid oavgjort: +1 mål med sannolikhet 'share' (förlängningsmål eller straffmål)
        p_over_no = self.M[(~tie) & (g > line)].sum()
        p_tie = self.M[tie]
        g_tie = g[tie]
        p_over_tie = (p_tie * ((g_tie > line) + ((g_tie + 1 > line) & ~(g_tie > line)) * share)).sum()
        over = float(p_over_no + p_over_tie)
        return {"over": over, "under": 1 - over}

    def handicap_reg(self, line: float) -> dict:
        """Hemmalaget med handikapp 'line' (t.ex. -1.5) i ordinarie tid."""
        home = float(self.M[(self.i - self.j + line) > 0].sum())
        return {"1": home, "2": 1 - home}

    def handicap_incl_ot(self, line: float) -> dict:
        """Puck line inkl. förlängning: avgörs matchen i förlängning/straffar vinner vinnaren med 1."""
        diff = self.i - self.j
        tie = diff == 0
        p_home = self.M[(~tie) & (diff + line > 0)].sum()
        p_home += self.M[tie].sum() * (self.ot_home * (1 + line > 0) + (1 - self.ot_home) * (-1 + line > 0))
        return {"1": float(p_home), "2": float(1 - p_home)}

    def btts_reg(self) -> dict:
        y = float(self.M[(self.i > 0) & (self.j > 0)].sum())
        return {"ja": y, "nej": 1 - y}

    def goes_to_ot(self) -> dict:
        return {"ja": self.p_draw, "nej": 1 - self.p_draw}

    def goes_to_shootout(self) -> float:
        return self.p_draw * (1 - self.p_ot_decided)

    # --- perioder
    def period(self, k: int) -> "MatchProbs":
        s = self.period_share[k - 1]
        return MatchProbs(self.lh * s, self.la * s, 0.0, self.period_share, self.p_ot_decided, tie_boost=1.0)

    def correct_score_reg(self, h: int, a: int) -> float:
        return float(self.M[h, a])
