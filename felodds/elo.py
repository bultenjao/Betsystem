"""Elo för ishockey med marginal, hemmafördel och regression mot medel mellan säsonger.

Ger sannolikheten att hemmalaget vinner (inkl. förlängning) och används både
som egen basmodell och som faktor i ML-lagret.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Elo:
    k: float = 6.0
    home_adv: float = 35.0
    season_regress: float = 0.3
    base: float = 1500.0
    ratings: dict = field(default_factory=dict)
    _season: object = None

    def p_home(self, home: str, away: str) -> float:
        rh = self.ratings.get(home, self.base) + self.home_adv
        ra = self.ratings.get(away, self.base)
        return 1.0 / (1.0 + 10 ** ((ra - rh) / 400.0))

    def _new_season(self):
        for t in self.ratings:
            self.ratings[t] = self.base + (self.ratings[t] - self.base) * (1 - self.season_regress)

    def update(self, home: str, away: str, home_win: bool, goal_diff: int, season=None):
        if season is not None and season != self._season:
            if self._season is not None:
                self._new_season()
            self._season = season
        p = self.p_home(home, away)
        # marginalmultiplikator (FiveThirtyEight-liknande), dämpad för stora favoriter
        rh = self.ratings.get(home, self.base) + self.home_adv
        ra = self.ratings.get(away, self.base)
        winner_diff = (rh - ra) if home_win else (ra - rh)
        mult = math.log(abs(goal_diff) + 1) * (2.2 / (winner_diff * 0.001 + 2.2))
        delta = self.k * max(mult, 0.5) * ((1.0 if home_win else 0.0) - p)
        self.ratings[home] = self.ratings.get(home, self.base) + delta
        self.ratings[away] = self.ratings.get(away, self.base) - delta

    def run(self, games: pd.DataFrame) -> pd.Series:
        """Går igenom matcher i datumordning och returnerar sannolikheten FÖRE varje match.

        games: date, home, away, home_win (inkl. förlängning), hg, ag (slutresultat), season (valfritt).
        """
        g = games.sort_values("date")
        out = {}
        for idx, r in g.iterrows():
            season = r["season"] if "season" in g.columns else None
            if season is not None and season != self._season and self._season is not None:
                self._new_season()
                self._season = season
            elif self._season is None:
                self._season = season
            out[idx] = self.p_home(r["home"], r["away"])
            self.update(r["home"], r["away"], bool(r["home_win"]), int(r["hg"] - r["ag"]))
        return pd.Series(out).reindex(games.index)
