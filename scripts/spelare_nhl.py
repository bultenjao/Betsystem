"""Steg 3: kalibrera spelarmarknaderna mot riktiga matchloggar och validera dem på osedda matcher.

    python3 scripts/hamta_nhl.py      # först: MoneyPucks filer
    python3 scripts/spelare_nhl.py

Förregistrerat i docs/utveckling-plan.md, avsnitt 10:
- Kalibrering bara på matcher före 2025-10-01 (ligasnitt per 60, priorns styrka, överspridning).
- Test: 2025-10-01 och framåt, utespelare med minst 10 tidigare matcher.
- 9 linjer: skott 1,5/2,5/3,5, poäng 1+/2+/3+, assist 1+/2+, mål 1+.
- Basnivå: träffandel senaste 20 matcher, krympt mot positionens andel (5 låtsasmatcher).
- Godkänd linje: (1) log loss lägre än basnivån, 95 % KI (bootstrap på hela matcher) under 0,
  (2) Benjamini–Hochberg FDR 0,20 över de 9 linjerna, (3) |snittprognos - utfall| <= 1,0 pe,
  (4) ECE <= 0,02.

Resultat: data/spelarvalidering.csv och data/spelarkalibrering.json (konstanter + godkända linjer).
Data: MoneyPuck.com (krediteras enligt villkoren).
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
from felodds.players import V1_PARAMS  # noqa: E402
from felodds.spelarlogg import (MARKETS, calibrate, calibrate_overdispersion, model_probs, opp_factors,  # noqa: E402
                                pregame_inputs, skater_logs)

TEST_START = pd.Timestamp("2025-10-01")
MIN_PRIOR = 10
BASE_PSEUDO = 5.0
Q = 0.20
MAX_BIAS = 0.010
MAX_ECE = 0.02
SK_COLS = ["playerId", "name", "gameId", "season", "playerTeam", "opposingTeam", "gameDate", "position", "situation",
           "icetime", "I_F_shotsOnGoal", "I_F_points", "I_F_primaryAssists", "I_F_secondaryAssists", "I_F_goals"]
TM_COLS = ["gameId", "situation", "playerTeam", "opposingTeam", "gameDate", "shotsOnGoalAgainst", "goalsAgainst"]


def load(raw: Path, years=(2024, 2025, 2026)) -> pd.DataFrame:
    sk = pd.concat([pd.read_csv(raw / "moneypuck" / f"skaters_{y}.zip", usecols=SK_COLS) for y in years])
    tm = pd.read_csv(raw / "moneypuck" / "all_teams.csv", usecols=TM_COLS)
    tm = tm[tm["gameId"] >= years[0] * 1_000_000]
    return pregame_inputs(skater_logs(sk), opp_factors(tm))


def ll(p, y):
    p = np.clip(np.asarray(p, float), 1e-12, 1 - 1e-12)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def main():
    L = load(ROOT / "data" / "raw")
    train = L[L["date"] < TEST_START]
    params = calibrate(train)
    params = calibrate_overdispersion(train[train["n_prior"] >= MIN_PRIOR], params)
    test = L[(L["date"] >= TEST_START) & (L["n_prior"] >= MIN_PRIOR)].reset_index(drop=True)
    print(f"Träning: {len(train)} spelarmatcher. Test: {len(test)} spelarmatcher i {test['gameId'].nunique()} matcher.")
    print("Kalibrerade konstanter:", json.dumps(params.to_dict(), ensure_ascii=False, default=float))

    P_v1, P_cal = model_probs(test, V1_PARAMS), model_probs(test, params)
    rows, log_v1, log_cal = [], {}, {}
    for (fam, line), (st, k) in MARKETS.items():
        y = (test[st] >= k).to_numpy(int)
        pos_rate = train.groupby("position")[st].apply(lambda x: (x >= k).mean())
        prior = test["position"].map(pos_rate).to_numpy(float)
        base = (test[f"hits20_{st}_{k}"].to_numpy() + BASE_PSEUDO * prior) / (test["n20"].to_numpy() + BASE_PSEUDO)
        pv1, pcal = P_v1[(fam, line)].to_numpy(), P_cal[(fam, line)].to_numpy()
        t = E.paired_diff_test_cluster(ll(base, y), ll(pcal, y), test["gameId"])   # > 0: kalibrerad bättre
        t1 = E.paired_diff_test_cluster(ll(base, y), ll(pv1, y), test["gameId"])
        rows.append(dict(
            marknad=fam, linje=line, antal=len(y), utfall=y.mean(),
            snitt_kalibrerad=pcal.mean(), snitt_v1=pv1.mean(), snitt_basniva=base.mean(),
            ll_kalibrerad=ll(pcal, y).mean(), ll_v1=ll(pv1, y).mean(), ll_basniva=ll(base, y).mean(),
            ece_kalibrerad=E.ece(pcal, y), ece_v1=E.ece(pv1, y),
            vinst_mot_basniva=t["diff"], ki_lag=t["ki_lag"], ki_hog=t["ki_hog"], p=t["p"],
            v1_vinst_mot_basniva=t1["diff"], v1_ki_lag=t1["ki_lag"], v1_ki_hog=t1["ki_hog"]))
        log_v1[f"{fam}_{line}"] = dict(log_loss=ll(pv1, y).mean(), ece=E.ece(pv1, y))
        log_cal[f"{fam}_{line}"] = dict(log_loss=ll(pcal, y).mean(), ece=E.ece(pcal, y))
    tab = pd.DataFrame(rows)
    tab["bias"] = tab["snitt_kalibrerad"] - tab["utfall"]
    tab["bh_ok"] = E.benjamini_hochberg(tab["p"].to_numpy(), q=Q)
    tab["godkand"] = ((tab["ki_lag"] > 0) & tab["bh_ok"] & (tab["bias"].abs() <= MAX_BIAS)
                      & (tab["ece_kalibrerad"] <= MAX_ECE))
    pd.set_option("display.width", 250)
    show = ["marknad", "linje", "antal", "utfall", "snitt_kalibrerad", "snitt_v1", "ll_kalibrerad", "ll_v1", "ll_basniva",
            "ece_kalibrerad", "vinst_mot_basniva", "ki_lag", "ki_hog", "p", "bh_ok", "godkand"]
    print(tab[show].round(4).to_string(index=False))
    tab.to_csv(ROOT / "data" / "spelarvalidering.csv", index=False)

    log = E.VariantLog(ROOT / "data" / "varianter.json")
    log.add("spelare_v1", dict(konstanter="v1", test_start=str(TEST_START.date()), min_prior=MIN_PRIOR), log_v1)
    log.add("spelare_kalibrerad", dict(konstanter="kalibrerade på matcher före test", test_start=str(TEST_START.date()),
                                       min_prior=MIN_PRIOR), log_cal)
    godkanda = [[r.marknad, float(r.linje)] for r in tab.itertuples() if r.godkand]
    out = dict(parametrar=params.to_dict(), godkanda_linjer=godkanda, testperiod=[str(TEST_START.date()), str(test["date"].max().date())],
               antal_spelarmatcher=len(test), antal_varianter_totalt=log.count(),
               kriterium="KI(log loss mot basnivå) > 0, BH FDR 0,20, |bias| <= 1,0 pe, ECE <= 0,02")
    (ROOT / "data" / "spelarkalibrering.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
    print("Godkända linjer:", godkanda)


if __name__ == "__main__":
    main()
