"""Faktorbanken för NHL-modellen (plan avsnitt 28): varje ny faktor prövas som tillägg till dagens modell v2.

    python3 scripts/hamta_nhl.py      # först: NHL-data och MoneyPucks filer
    python3 scripts/nhl_faktorer.py

Skriver data/nhl_faktorer.json. Data: MoneyPuck.com (krediteras enligt villkoren) och NHL.com.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import ablation_nhl as A  # noqa: E402
from backtest_nhl import load_games  # noqa: E402
from felodds import evaluate as E  # noqa: E402
from felodds.ensemble import run_ensemble  # noqa: E402
from felodds.features import BANK_GRUPPER  # noqa: E402
from felodds.moneypuck import attach  # noqa: E402


def _ll(p, y):
    p = np.clip(np.asarray(p, float), 1e-12, 1 - 1e-12)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def main() -> int:
    warnings.filterwarnings("ignore")
    games = attach(load_games(), ROOT / "data" / "raw")
    v2 = run_ensemble(games, A.START, **A.config(A.V2_FACTORS))
    y = v2["home_win"].astype(int).to_numpy()
    bas = _ll(v2["p_cal"], y)
    rader = []
    for g in BANK_GRUPPER:
        pr = run_ensemble(games, A.START, **A.config(A.V2_FACTORS + [g]))
        assert pr.index.equals(v2.index), "samma osedda matcher i alla körningar"
        t = E.paired_diff_test(bas, _ll(pr["p_cal"], y))   # positivt = faktorn förbättrar
        rader.append(dict(grupp=g, forbattring=float(t["diff"]), ki=[float(t["ki_lag"]), float(t["ki_hog"])],
                          p_varde=float(t["p"]), log_loss=float(_ll(pr["p_cal"], y).mean())))
    bh = E.benjamini_hochberg(np.array([r["p_varde"] for r in rader]), q=A.Q)
    for r, ok in zip(rader, bh):
        r["behalls"] = bool(ok and r["ki"][0] > 0)
    res = dict(kalla="MoneyPuck.com och NHL.com", start=A.START, matcher=int(len(v2)), dagens_modell=A.V2_FACTORS,
               log_loss_dagens=float(bas.mean()), faktorer=rader, kandidater=[r["grupp"] for r in rader if r["behalls"]])
    (ROOT / "data" / "nhl_faktorer.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Testmatcher: {res['matcher']} (från {A.START}). Dagens modell v2: log loss {res['log_loss_dagens']:.4f}")
    print("Faktor (tillägg till v2; positivt = bättre):")
    for r in rader:
        print(f"  {r['grupp']:14} {r['forbattring']:+.5f}  KI [{r['ki'][0]:+.5f}; {r['ki'][1]:+.5f}]  p={r['p_varde']:.3f}  "
              f"{'KANDIDAT' if r['behalls'] else 'behålls inte'}")
    print(f"Kandidater: {res['kandidater'] or 'inga'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
