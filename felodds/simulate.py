"""Syntetiska säsonger med kända lagstyrkor, för tester och för att kontrollera att modellerna återfinner sanningen."""
from __future__ import annotations

import numpy as np
import pandas as pd


def synthetic_league(n_teams: int = 16, n_rounds: int = 6, seed: int = 0, home_adv: float = 0.06,
                     mu: float = np.log(2.95), spread: float = 0.15, start: str = "2024-10-01",
                     p_ot_decided: float = 0.6) -> tuple[pd.DataFrame, dict]:
    rng = np.random.default_rng(seed)
    teams = [f"T{i:02d}" for i in range(n_teams)]
    att = dict(zip(teams, rng.normal(0, spread, n_teams)))
    dfn = dict(zip(teams, rng.normal(0, spread, n_teams)))
    rows = []
    day = pd.Timestamp(start)
    for r in range(n_rounds):
        for h in teams:
            for a in teams:
                if h == a:
                    continue
                lh = np.exp(mu + home_adv + att[h] - dfn[a])
                la = np.exp(mu + att[a] - dfn[h])
                hg, ag = rng.poisson(lh), rng.poisson(la)
                hxg = max(0.2, rng.normal(lh, 0.6))
                axg = max(0.2, rng.normal(la, 0.6))
                if hg == ag:
                    otype = "OT" if rng.random() < p_ot_decided else "SO"
                    home_win = rng.random() < 0.5 + 0.25 * (lh - la) / (lh + la)
                else:
                    otype = "REG"
                    home_win = hg > ag
                rows.append(dict(date=day, home=h, away=a, hg_reg=hg, ag_reg=ag, hxg=hxg, axg=axg,
                                 outcome=otype, home_win=home_win,
                                 hg=hg + (1 if (otype != "REG" and home_win) else 0),
                                 ag=ag + (1 if (otype != "REG" and not home_win) else 0),
                                 season=2024))
                day += pd.Timedelta(hours=7)
    return pd.DataFrame(rows), {"att": att, "dfn": dfn, "home": home_adv, "mu": mu}
