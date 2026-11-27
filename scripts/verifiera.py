"""Steg 3: verifiering på riktig data.

1. Läckage: framtida utfall manipuleras; prognoser före brytpunkten måste vara identiska.
2. Kalibrering på osedd data: per säsong i testperioden (ECE och kalibreringslutning).
3. Reproducerbarhet: två körningar ska ge exakt samma siffror.
4. Nycklar: ingen API-nyckel i git-historiken.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from backtest_nhl import load_games  # noqa: E402
from felodds import evaluate as E  # noqa: E402
from felodds.ensemble import run_ensemble  # noqa: E402
from felodds.moneypuck import attach  # noqa: E402

KW = dict(goal_kw=dict(half_life_days=120, ridge=4.0), groups=["vila", "resor", "form_mal"],
          components=("p_goal", "p_elo", "p_ml"), step_days=7, min_train=600, min_history=400)


def main():
    g = load_games()
    ok = True

    # 1. läckage
    start, cut = "2026-01-05", pd.Timestamp("2026-02-02")
    a = run_ensemble(g, start, **KW)
    t = g.copy()
    m = pd.to_datetime(t["date"]) >= cut
    t.loc[m, ["hg_reg", "ag_reg"]] = t.loc[m, ["ag_reg", "hg_reg"]].to_numpy() + 3
    t.loc[m, "home_win"] = ~t.loc[m, "home_win"]
    b = run_ensemble(t, start, **KW)
    before = a[a["date"] < cut].index
    same = np.allclose(a.loc[before, "p_cal"], b.loc[before, "p_cal"]) and np.allclose(a.loc[before, "p_goal"], b.loc[before, "p_goal"])
    print(f"1. Läckagetest: {len(before)} prognoser före brytpunkten oförändrade = {same}")
    ok &= same

    # 1b. läckage med alla MoneyPuck-faktorer (xG, skott, PP/BP, målvakt, frånvaro, xG i målmodellen)
    mp_dir = ROOT / "data" / "raw" / "moneypuck"
    if mp_dir.exists():
        gm = attach(g, ROOT / "data" / "raw")
        kw_all = dict(KW, groups=["vila", "resor", "form_mal", "form_xg", "skott", "pp_bp", "malvakt", "skador"],
                      goal_kw=dict(half_life_days=120, ridge=4.0, xg_weight=0.5))
        a2 = run_ensemble(gm, start, **kw_all)
        t2 = gm.copy()
        m2 = pd.to_datetime(t2["date"]) >= cut
        t2.loc[m2, ["hg_reg", "ag_reg"]] = t2.loc[m2, ["ag_reg", "hg_reg"]].to_numpy() + 3
        t2.loc[m2, "home_win"] = ~t2.loc[m2, "home_win"]
        for c in ("hxg", "axg", "hsog", "asog", "hpp_opp", "hpp_g", "app_opp", "app_g", "home_goalie_gsax",
                  "away_goalie_gsax", "home_goalie_rel", "away_goalie_rel", "home_missing", "away_missing"):
            t2.loc[m2, c] = t2.loc[m2, c] * 3 + 1
        b2 = run_ensemble(t2, start, **kw_all)
        before2 = a2[a2["date"] < cut].index
        same2 = np.allclose(a2.loc[before2, "p_cal"], b2.loc[before2, "p_cal"])
        print(f"1b. Läckagetest med alla faktorer: {len(before2)} prognoser före brytpunkten oförändrade = {same2}")
        ok &= same2
    else:
        print("1b. Läckagetest med alla faktorer: hoppas över (kör scripts/hamta_nhl.py först)")

    # 2. kalibrering per säsong (osedd data)
    pr = pd.read_csv(ROOT / "data" / "backtest_prognoser.csv", parse_dates=["date"])
    for season, d in pr.groupby(np.where(pr["date"] < "2026-07-01", "2025/26", "2026/27")):
        y = d["home_win"].astype(int).to_numpy()
        p = np.clip(d["p_cal"].to_numpy(), 1e-6, 1 - 1e-6)
        slope = LogisticRegression(C=1e6).fit(np.log(p / (1 - p)).reshape(-1, 1), y).coef_[0][0]
        print(f"2. Kalibrering {season}: n={len(d)}, ECE={E.ece(p, y):.3f}, lutning={slope:.2f} (1.0 = perfekt), "
              f"log loss={E.log_loss(p, y):.4f}")

    # 3. reproducerbarhet
    c = run_ensemble(g, start, **KW)
    rep = np.array_equal(a["p_cal"].to_numpy(), c["p_cal"].to_numpy())
    print(f"3. Reproducerbarhet: identiska siffror vid omkörning = {rep}")
    ok &= rep

    # 4. nycklar i git-historiken
    hist = subprocess.run(["git", "log", "-p", "--all"], cwd=ROOT, capture_output=True, text=True).stdout
    import re
    leak = re.findall(r"(api[_-]?key\s*[=:]\s*['\"][A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{20,})", hist, re.I)
    print(f"4. Nycklar i git-historiken: {len(leak)} träffar")
    ok &= not leak
    print("VERIFIERING OK" if ok else "VERIFIERING MISSLYCKADES")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
