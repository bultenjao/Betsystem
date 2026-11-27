"""Faktorer per match, beräknade enbart från matcher som spelats tidigare (inget läckage).

Indata (kolumner i games): date, home, away, och för spelade matcher hg_reg, ag_reg, home_win.
Valfria kolumner som används om de finns:
  hxg, axg                      xG för respektive lag
  hsog, asog                    skott på mål
  hpp_opp, hpp_g, app_opp, app_g  power play-tillfällen och -mål
  home_goalie_gsax, away_goalie_gsax  startmålvaktens målvaktsvärde (GSAx/60 dragen mot snitt) före matchen
  home_goalie_rel, away_goalie_rel    starterns värde minus lagets vanliga målvakts värde före matchen
  home_missing, away_missing    summerat spelarvärde för frånvarande spelare (från skadeinmatning)
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

# Ungefärliga arenakoordinater (lat, lon) för resor. Källa: allmänt kända arenaplaceringar.
ARENA = {
    "ANA": (33.81, -117.88), "BOS": (42.37, -71.06), "BUF": (42.88, -78.88), "CAR": (35.80, -78.72),
    "CBJ": (39.97, -83.01), "CGY": (51.04, -114.05), "CHI": (41.88, -87.67), "COL": (39.75, -105.01),
    "DAL": (32.79, -96.81), "DET": (42.34, -83.06), "EDM": (53.55, -113.50), "FLA": (26.16, -80.33),
    "LAK": (34.04, -118.27), "MIN": (44.94, -93.10), "MTL": (45.50, -73.57), "NJD": (40.73, -74.17),
    "NSH": (36.16, -86.78), "NYI": (40.72, -73.59), "NYR": (40.75, -73.99), "OTT": (45.30, -75.93),
    "PHI": (39.90, -75.17), "PIT": (40.44, -79.99), "SEA": (47.62, -122.35), "SJS": (37.33, -121.90),
    "STL": (38.63, -90.20), "TBL": (27.94, -82.45), "TOR": (43.64, -79.38), "UTA": (40.77, -111.90),
    "VAN": (49.28, -123.11), "VGK": (36.10, -115.18), "WPG": (49.89, -97.14), "WSH": (38.90, -77.02),
}


PREGAME_FEATURES = ("goalie_gsax", "goalie_rel", "missing")
PREGAME_COLS = tuple(f"{s}_{f}" for f in PREGAME_FEATURES for s in ("home", "away"))


def haversine_km(a, b) -> float:
    if a is None or b is None:
        return 0.0
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def _team_log(games: pd.DataFrame) -> pd.DataFrame:
    """En rad per lag och match (lagets perspektiv)."""
    g = games.copy()
    g["date"] = pd.to_datetime(g["date"])
    cols = {"gf": ("hg_reg", "ag_reg"), "ga": ("ag_reg", "hg_reg"), "xgf": ("hxg", "axg"), "xga": ("axg", "hxg"),
            "sf": ("hsog", "asog"), "sa": ("asog", "hsog"), "ppo": ("hpp_opp", "app_opp"), "ppg": ("hpp_g", "app_g"),
            "pko": ("app_opp", "hpp_opp"), "pkga": ("app_g", "hpp_g")}
    parts = []
    for side, (team_col, opp_col) in (("home", ("home", "away")), ("away", ("away", "home"))):
        d = pd.DataFrame({"game": g.index, "date": g["date"], "team": g[team_col], "opp": g[opp_col],
                          "is_home": side == "home"})
        for k, (hc, ac) in cols.items():
            src = hc if side == "home" else ac
            d[k] = g[src].to_numpy(dtype=float) if src in g.columns else np.nan
        parts.append(d)
    return pd.concat(parts).sort_values(["team", "date"]).reset_index(drop=True)


def build_features(games: pd.DataFrame, half_life_games: float = 10.0) -> pd.DataFrame:
    """Returnerar faktorer med samma index som games. Alla rullande mått exkluderar den egna matchen."""
    tl = _team_log(games)
    alpha = 1 - 0.5 ** (1 / half_life_games)
    out = []
    for team, d in tl.groupby("team", sort=False):
        d = d.sort_values("date").copy()
        prev_date = d["date"].shift(1)
        # vila kapas vid 4 dygn (längre uppehåll, t.ex. sommaren, ger annars orimliga värden)
        d["rest"] = ((d["date"] - prev_date).dt.total_seconds() / 86400).clip(upper=4.0)
        d["b2b"] = (d["rest"] < 1.6).astype(float)
        d["g7"] = [((d["date"] < t) & (d["date"] >= t - pd.Timedelta(days=7))).sum() for t in d["date"]]
        loc = [ARENA.get(team if h else o) for h, o in zip(d["is_home"], d["opp"])]
        prev_loc = [None] + loc[:-1]
        gap = (d["date"] - prev_date).dt.days.fillna(99).to_numpy()
        d["travel_km"] = [min(haversine_km(p, c), 4500.0) if (p is not None and gp < 5) else 0.0
                          for p, c, gp in zip(prev_loc, loc, gap)]
        for k in ("gf", "ga", "xgf", "xga", "sf", "sa"):
            d[f"f_{k}"] = d[k].shift(1).ewm(alpha=alpha, ignore_na=True).mean()
        ppo = d["ppo"].shift(1).ewm(alpha=alpha / 2, ignore_na=True).mean()
        ppg = d["ppg"].shift(1).ewm(alpha=alpha / 2, ignore_na=True).mean()
        pko = d["pko"].shift(1).ewm(alpha=alpha / 2, ignore_na=True).mean()
        pkga = d["pkga"].shift(1).ewm(alpha=alpha / 2, ignore_na=True).mean()
        d["f_pp"] = ppg / ppo
        d["f_pk"] = 1 - pkga / pko
        d["f_ppo"] = ppo
        d["n_prev"] = np.arange(len(d))
        out.append(d)
    tl = pd.concat(out)
    feats = ["rest", "b2b", "g7", "travel_km", "f_gf", "f_ga", "f_xgf", "f_xga", "f_sf", "f_sa", "f_pp", "f_pk", "f_ppo", "n_prev"]
    home = tl[tl["is_home"]].set_index("game")[feats].add_prefix("h_")
    away = tl[~tl["is_home"]].set_index("game")[feats].add_prefix("a_")
    F = home.join(away).reindex(games.index)
    for c in PREGAME_COLS:
        F[c] = games[c] if c in games.columns else np.nan
    return F


# Grupper för ablation: varje grupp blir differenser (hemma minus borta) i ML-lagret.
FEATURE_GROUPS = {
    "vila": ["rest", "b2b", "g7"],
    "resor": ["travel_km"],
    "form_mal": ["f_gf", "f_ga"],
    "form_xg": ["f_xgf", "f_xga"],
    "skott": ["f_sf", "f_sa"],
    "pp_bp": ["f_pp", "f_pk", "f_ppo"],
    "malvakt": ["goalie_gsax", "goalie_rel"],
    "skador": ["missing"],
}


def design_matrix(F: pd.DataFrame, groups: list[str]) -> pd.DataFrame:
    cols = {}
    for gname in groups:
        for f in FEATURE_GROUPS[gname]:
            if f in PREGAME_FEATURES:
                h, a = F.get(f"home_{f}"), F.get(f"away_{f}")
            else:
                h, a = F.get(f"h_{f}"), F.get(f"a_{f}")
            if h is None or a is None:
                continue
            cols[f"d_{f}"] = h.astype(float) - a.astype(float)
    return pd.DataFrame(cols, index=F.index)
