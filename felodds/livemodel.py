"""Livemodell: den tränade målmodellen + Elo + kalibrering från backtestet, för dagens matcher.

Väntade mål tas från målmodellen (tränad på alla matcher före idag), justeras för startmålvakt och
skador, och skalas så att moneyline matchar den kalibrerade ensemblen. Så blir alla marknader konsistenta.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .calibrate import Calibrator
from .elo import Elo
from .ensemble import pool, scale_lambdas_to_ml
from .goals import GoalModel, MatchProbs

FULLNAME_TO_ABBR = {
    "Anaheim Ducks": "ANA", "Boston Bruins": "BOS", "Buffalo Sabres": "BUF", "Calgary Flames": "CGY",
    "Carolina Hurricanes": "CAR", "Chicago Blackhawks": "CHI", "Colorado Avalanche": "COL", "Columbus Blue Jackets": "CBJ",
    "Dallas Stars": "DAL", "Detroit Red Wings": "DET", "Edmonton Oilers": "EDM", "Florida Panthers": "FLA",
    "Los Angeles Kings": "LAK", "Minnesota Wild": "MIN", "Montreal Canadiens": "MTL", "Montréal Canadiens": "MTL",
    "Nashville Predators": "NSH", "New Jersey Devils": "NJD", "NY Islanders": "NYI", "New York Islanders": "NYI",
    "NY Rangers": "NYR", "New York Rangers": "NYR", "Ottawa Senators": "OTT", "Philadelphia Flyers": "PHI",
    "Pittsburgh Penguins": "PIT", "San Jose Sharks": "SJS", "San José Sharks": "SJS", "Seattle Kraken": "SEA",
    "St Louis Blues": "STL", "St. Louis Blues": "STL", "Tampa Bay Lightning": "TBL", "Toronto Maple Leafs": "TOR",
    "Utah Mammoth": "UTA", "Utah Hockey Club": "UTA", "Vancouver Canucks": "VAN", "Vegas Golden Knights": "VGK",
    "Washington Capitals": "WSH", "Winnipeg Jets": "WPG",
}
GOALIE_SV = 0.897


@dataclass
class LiveModel:
    goal: GoalModel
    elo: Elo
    weights: np.ndarray        # vikter för (p_goal, p_elo) i logit-poolen
    calibrator: Calibrator
    lam_rel_se: float = 0.08

    @classmethod
    def train(cls, games: pd.DataFrame, as_of, backtest_preds: pd.DataFrame | None = None,
              half_life_days: float = 120.0, ridge: float = 4.0) -> "LiveModel":
        g = games[pd.to_datetime(games["date"]) < pd.Timestamp(as_of)]
        gm = GoalModel(half_life_days=half_life_days, ridge=ridge).fit(g, as_of=as_of)
        elo = Elo()
        elo.run(g)
        w = np.array([0.5, 0.5])
        cal = Calibrator()
        if backtest_preds is not None and len(backtest_preds) >= 400:
            from .ensemble import fit_weights
            bp = backtest_preds[pd.to_datetime(backtest_preds["date"]) < pd.Timestamp(as_of)]
            y = bp["home_win"].astype(int).to_numpy()
            w = fit_weights(bp[["p_goal", "p_elo"]].to_numpy(), y)
            cal = Calibrator().fit(pool(bp[["p_goal", "p_elo"]].to_numpy(), w), y)
            # relativ osäkerhet i väntade mål från hur mycket komponenterna skiljer sig
        return cls(gm, elo, w, cal)

    def match(self, home: str, away: str, goalie_sv_home: float | None = None, goalie_gp_home: int = 0,
              goalie_sv_away: float | None = None, goalie_gp_away: int = 0, inj_home: float = 1.0,
              inj_away: float = 1.0, team_sv_home: float | None = None, team_sv_away: float | None = None) -> dict:
        """Målvaktsjusteringen görs RELATIVT lagets egen räddningsprocent (som redan ingår i lagets
        försvarsvärde). Utan lagets räddningsprocent görs ingen justering, för att undvika dubbelräkning."""
        h = FULLNAME_TO_ABBR.get(home, home)
        a = FULLNAME_TO_ABBR.get(away, away)

        def gfac(sv, gp, team_sv):
            if sv is None or team_sv is None:
                return 1.0
            w = gp / (gp + 20)
            s = team_sv + (sv - team_sv) * w
            return float(np.clip((1 - s) / (1 - team_sv), 0.8, 1.25))

        # bortalagets målvakt påverkar hemmalagets mål och vice versa
        lh, la = self.goal.lambdas(h, a, adj_home=gfac(goalie_sv_away, goalie_gp_away, team_sv_away) * inj_home,
                                   adj_away=gfac(goalie_sv_home, goalie_gp_home, team_sv_home) * inj_away)
        p_goal = MatchProbs(lh, la, self.goal.rho, tie_boost=self.goal.tie_boost).moneyline()["1"]
        p_elo = self.elo.p_home(h, a)
        p_ens = float(pool(np.array([[p_goal, p_elo]]), self.weights)[0])
        p_cal = float(self.calibrator.transform([p_ens])[0])
        lh2, la2 = scale_lambdas_to_ml(lh, la, p_cal, self.goal.rho, self.goal.tie_boost)
        return dict(home=home, away=away, lh=lh2, la=la2, p_goal=p_goal, p_elo=p_elo, p_cal=p_cal,
                    tie_boost=self.goal.tie_boost, rho=self.goal.rho, spread=abs(p_goal - p_elo))
