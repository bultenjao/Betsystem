"""Walk-forward-backtest på riktig NHL-data (resultat från NHL:s statistik-API).

Utvärderar modellens sannolikheter mot utfall (Brier, log loss, kalibrering).
Historiska odds saknas i gratisdatan, så CLV och ROI kan inte mätas här.
Alla provade varianter loggas i data/varianter.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import evaluate as E  # noqa: E402
from felodds.backtest import ablation  # noqa: E402
from felodds.ensemble import run_ensemble  # noqa: E402
from felodds.ingest import nhl_stats_games  # noqa: E402

TEAMS = {1: "NJD", 2: "NYI", 3: "NYR", 4: "PHI", 5: "PIT", 6: "BOS", 7: "BUF", 8: "MTL", 9: "OTT", 10: "TOR", 12: "CAR",
         13: "FLA", 14: "TBL", 15: "WSH", 16: "CHI", 17: "DET", 18: "NSH", 19: "STL", 20: "CGY", 21: "COL", 22: "EDM",
         23: "VAN", 24: "ANA", 25: "DAL", 26: "LAK", 28: "SJS", 29: "CBJ", 30: "MIN", 52: "WPG", 53: "ARI", 54: "VGK",
         55: "SEA", 59: "UTA", 68: "UTA"}


def load_games() -> pd.DataFrame:
    rows = json.loads((ROOT / "data" / "raw" / "nhl_games_stats.json").read_text())
    teams = [{"id": k, "triCode": v} for k, v in TEAMS.items()]
    g = nhl_stats_games(rows, teams)
    return g.dropna(subset=["home", "away"]).reset_index(drop=True)


def main():
    games = load_games()
    start = "2025-10-01"
    log = E.VariantLog(ROOT / "data" / "varianter.json")
    results = {}
    variants = {
        # v1 (redan körda, loggade): bas_hl120, bas_hl240 med okapad vila och ML C=0.3
        "v2_mal_elo": dict(goal_kw=dict(half_life_days=120, ridge=4.0), groups=["vila", "resor", "form_mal"],
                           components=("p_goal", "p_elo")),
        "v2_mal_elo_ml": dict(goal_kw=dict(half_life_days=120, ridge=4.0), groups=["vila", "resor", "form_mal"],
                              components=("p_goal", "p_elo", "p_ml")),
    }
    out = {}
    for name, kw in variants.items():
        pr = run_ensemble(games, start, step_days=7, min_train=600, min_history=400, **kw)
        y = pr["home_win"].astype(int).to_numpy()
        m = {}
        for c in ("p_goal", "p_elo", "p_ml", "p_ens", "p_cal"):
            if c not in pr.columns:
                continue
            m[c] = dict(log_loss=E.log_loss(pr[c], y), brier=E.brier(pr[c], y))
        base = np.full(len(y), pr.join(games[["home_win"]], rsuffix="_g")["home_win"].mean())
        m["konstant_hemmaandel"] = dict(log_loss=E.log_loss(np.full(len(y), 0.535), y), brier=E.brier(np.full(len(y), 0.535), y))
        # 1X2 i ordinarie tid
        yi = np.where(pr["hg_reg"] > pr["ag_reg"], 0, np.where(pr["hg_reg"] == pr["ag_reg"], 1, 2))
        P = pr[["p_reg1", "p_regX", "p_reg2"]].to_numpy()
        m["reg_1x2"] = dict(log_loss=E.log_loss_multi(P, yi), brier=E.brier_multi(P, yi),
                            modell_oavgjort=float(P[:, 1].mean()), faktisk_oavgjort=float((yi == 1).mean()))
        m["antal"] = len(pr)
        m["ece_p_cal"] = E.ece(pr["p_cal"], y)
        log.add(name, kw, {k: v for k, v in m.items() if isinstance(v, dict)})
        out[name] = (pr, m)
        results[name] = m
        print(name, json.dumps(m, indent=1, default=float))
    best = min(results, key=lambda k: results[k]["p_cal"]["log_loss"])
    pr, m = out[best]
    pr.to_csv(ROOT / "data" / "backtest_prognoser.csv")
    cal = E.calibration_table(pr["p_cal"], pr["home_win"].astype(int))
    cal.to_csv(ROOT / "data" / "kalibrering.csv", index=False)
    # parvis jämförelse ensemble vs Elo ensam
    y = pr["home_win"].astype(int).to_numpy()
    ll = lambda p: -(y * np.log(np.clip(p, 1e-12, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-12, 1)))
    diff = E.paired_diff_ci(ll(pr["p_cal"].to_numpy()), ll(pr["p_elo"].to_numpy()))
    diff_base = E.paired_diff_ci(ll(pr["p_cal"].to_numpy()), ll(np.full(len(y), 0.535)))
    summary = dict(basta_variant=best, antal_varianter=log.count(), jamforelse_mot_elo=diff, jamforelse_mot_konstant=diff_base)
    print(json.dumps(summary, indent=1, default=float))
    print(cal.to_string(index=False))
    (ROOT / "data" / "backtest_sammanfattning.json").write_text(json.dumps(dict(resultat=results, **summary), indent=1, default=float))


if __name__ == "__main__":
    main()
