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
    cols.update({k: ("h" + k, "a" + k) for k in BANK_MATT})      # faktorbanken (plan avsnitt 28)
    g["_hw"] = g["home_win"].astype(float) if "home_win" in g.columns else np.nan
    g["_aw"] = 1.0 - g["_hw"]
    ot = g["outcome"].isin(["OT", "SO"]) if "outcome" in g.columns else False
    g["_hp"] = np.where(g["_hw"] == 1, 2.0, np.where(ot, 1.0, 0.0))
    g["_ap"] = np.where(g["_aw"] == 1, 2.0, np.where(ot, 1.0, 0.0))
    cols.update({"win": ("_hw", "_aw"), "pts": ("_hp", "_ap")})
    parts = []
    for side, (team_col, opp_col) in (("home", ("home", "away")), ("away", ("away", "home"))):
        d = pd.DataFrame({"game": g.index, "date": g["date"], "team": g[team_col], "opp": g[opp_col],
                          "is_home": side == "home",
                          "season": g["season"].to_numpy() if "season" in g.columns else 0})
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
        _bank(d, team, alpha, loc, prev_loc, gap)
        out.append(d)
    tl = pd.concat(out)
    feats = ["rest", "b2b", "g7", "travel_km", "f_gf", "f_ga", "f_xgf", "f_xga", "f_sf", "f_sa", "f_pp", "f_pk", "f_ppo", "n_prev"]
    feats += [f for g_ in BANK_GRUPPER.values() for f in g_]
    home = tl[tl["is_home"]].set_index("game")[feats].add_prefix("h_")
    away = tl[~tl["is_home"]].set_index("game")[feats].add_prefix("a_")
    F = home.join(away).reindex(games.index)
    for c in PREGAME_COLS:
        F[c] = games[c] if c in games.columns else np.nan
    return F


# Faktorbanken (plan avsnitt 28). Mått per match som hämtas ur games (kolumnerna h<namn> och a<namn>).
BANK_MATT = ("_x5f", "_x5a", "_hdf", "_hda", "_caf", "_caa", "_fow", "_fol", "_penf", "_pena", "_hitf", "_hita", "_tk", "_gv",
             "_gf_all", "_ga_all", "_xga_all", "_rbf", "_rba", "_blf", "_bla")
BANK_GRUPPER = {
    "xg_5v5": ["f_x5f", "f_x5a"], "farliga_lagen": ["f_hdf", "f_hda"], "puckinnehav": ["f_caf", "f_caa"],
    "tekningar": ["f_fo"], "utvisningar": ["f_penf", "f_pena"], "fysiskt": ["f_hitf", "f_hita"], "puckvard": ["f_tk", "f_gv"],
    "avslutstur": ["f_turf", "f_tura"], "returer": ["f_rbf", "f_rba"], "blockerade": ["f_blf", "f_bla"],
    "stallning": ["f_stallning"], "hemmaborta": ["f_plats"], "svit_plats": ["f_svit"], "tidszon": ["f_tz_ost", "f_tz_vast"],
}


def _bank(d: pd.DataFrame, team: str, alpha: float, loc: list, prev_loc: list, gap) -> None:
    """Lägger faktorbankens kolumner på lagets matchlogg (sorterad på datum). Den egna matchen ingår aldrig."""
    ew = lambda s: s.shift(1).ewm(alpha=alpha, ignore_na=True).mean()
    for k in ("x5f", "x5a", "hdf", "hda", "caf", "caa", "penf", "pena", "hitf", "hita", "tk", "gv", "rbf", "rba", "blf", "bla"):
        d[f"f_{k}"] = ew(d["_" + k])
    d["f_fo"] = ew(d["_fow"] / (d["_fow"] + d["_fol"]))
    d["f_turf"] = ew(d["_gf_all"] - d["xgf"])
    d["f_tura"] = ew(d["_ga_all"] - d["_xga_all"])
    # ställning: andel tagna poäng den här säsongen före matchen (0 innan fem matcher)
    grp = d.groupby("season")
    n_fore = grp.cumcount()
    pts_fore = grp["pts"].cumsum() - d["pts"]
    d["f_stallning"] = np.where(n_fore >= 5, pts_fore / (2.0 * n_fore.clip(lower=1)), 0.0)
    # hemma-/bortaform: lagets form i matcher på samma sorts plan som den här matchen
    hemma = d["win"].where(d["is_home"]).shift(1).ewm(alpha=alpha, ignore_na=True).mean()
    borta = d["win"].where(~d["is_home"]).shift(1).ewm(alpha=alpha, ignore_na=True).mean()
    d["f_plats"] = np.where(d["is_home"], hemma, borta)
    # svit: antal raka matcher på samma sorts plan före den här; bortalaget får minustecken, så att
    # skillnaden hemma minus borta blir hemmasvit plus bortaturné
    svit, forra, n = [], None, 0
    for h in d["is_home"]:
        n = n if h == forra else 0
        svit.append(n if h else -n)
        n, forra = n + 1, h
    d["f_svit"] = svit
    # tidszoner sedan förra matchen (15 längdgrader per zon); 0 efter ett längre uppehåll
    skift = [((c[1] - p[1]) / 15.0) if (p is not None and c is not None and gp < 5) else 0.0
             for p, c, gp in zip(prev_loc, loc, gap)]
    d["f_tz_ost"] = [max(s, 0.0) for s in skift]
    d["f_tz_vast"] = [max(-s, 0.0) for s in skift]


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
    **BANK_GRUPPER,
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
