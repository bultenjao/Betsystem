"""Steg 2: alla faktorer in, var och en prövad med ablation på osedd data.

    python3 scripts/hamta_nhl.py      # först: NHL-data, målvaktsstarter och MoneyPuck-filer
    python3 scripts/ablation_nhl.py

Upplägg (bestämt innan körningen):
- Samma matcher och testperiod som backtest v1 (2025-10-01 och framåt), samma walk-forward.
- Hela modellen = basmodellen v2 (målmodell + Elo + ML-lager) med ALLA faktorer nedan.
- En faktor i taget tas bort. Mått: log loss för den slutliga sannolikheten p_cal, parvis på
  samma matcher, bootstrap-KI och ensidigt p-värde.
- En faktor behålls bara om nedre KI-gränsen > 0 OCH den klarar Benjamini–Hochberg, FDR 0,20,
  över alla prövade faktorer.
- Varje körning loggas i data/varianter.json.

Faktorer:
  ML-lagret:  vila, resor, form_mal, form_xg (xG), skott, pp_bp (PP/BP), malvakt, skador
  Målmodell:  xg_malmodell  (målmodellen anpassas mot 50 % mål + 50 % xG)
  Kalibrering: kalibrering  (utan den: p_cal = okalibrerad ensemble)

Data: MoneyPuck.com (krediteras enligt villkoren) och NHL.com.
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

from backtest_nhl import load_games  # noqa: E402
from felodds import evaluate as E  # noqa: E402
from felodds.backtest import ablation_runs  # noqa: E402
from felodds.ensemble import run_ensemble  # noqa: E402
from felodds.features import FEATURE_GROUPS  # noqa: E402
from felodds.moneypuck import attach  # noqa: E402

START = "2025-10-01"
FACTORS = ["vila", "resor", "form_mal", "form_xg", "skott", "pp_bp", "malvakt", "skador", "xg_malmodell", "kalibrering"]
BASE = dict(step_days=7, min_train=600, min_history=400, components=("p_goal", "p_elo", "p_ml"))
Q = 0.20
HOME_RATE = 0.535  # samma konstanta basnivå som i backtest v1
V2_FACTORS = ["vila", "resor", "form_mal", "kalibrering"]  # nuvarande modell (v2_mal_elo_ml)


def config(factors: list[str]) -> dict:
    return dict(goal_kw=dict(half_life_days=120, ridge=4.0, xg_weight=0.5 if "xg_malmodell" in factors else 0.0),
                groups=[f for f in FEATURE_GROUPS if f in factors], **BASE)


def metrics(pr: pd.DataFrame) -> dict:
    y = pr["home_win"].astype(int).to_numpy()
    m = {c: dict(log_loss=E.log_loss(pr[c], y), brier=E.brier(pr[c], y))
         for c in ("p_goal", "p_elo", "p_ml", "p_ens", "p_cal")}
    yi = np.where(pr["hg_reg"] > pr["ag_reg"], 0, np.where(pr["hg_reg"] == pr["ag_reg"], 1, 2))
    P = pr[["p_reg1", "p_regX", "p_reg2"]].to_numpy()
    m["reg_1x2"] = dict(log_loss=E.log_loss_multi(P, yi), brier=E.brier_multi(P, yi))
    m["antal"] = dict(matcher=len(pr))
    return m


def main():
    warnings.filterwarnings("ignore")
    games = attach(load_games(), ROOT / "data" / "raw")
    print(f"{len(games)} matcher; med xG: {games['hxg'].notna().sum()}, med målvaktsvärde: "
          f"{games['home_goalie_gsax'].notna().sum()}, med frånvaro: {games['home_missing'].notna().sum()}")
    log = E.VariantLog(ROOT / "data" / "varianter.json")
    cache: dict[frozenset, pd.DataFrame] = {}

    def run(factors: list[str], name: str | None = None) -> pd.DataFrame:
        key = frozenset(factors)
        if key not in cache:
            kw = config(factors)
            pr = run_ensemble(games, START, **kw)
            if "kalibrering" not in factors:
                pr["p_cal"] = pr["p_ens"]
            name = name or ("v3_alla" if key == set(FACTORS) else "v3_utan_" + "_".join(sorted(set(FACTORS) - key)))
            m = metrics(pr)
            log.add(name, dict(faktorer=sorted(factors), **{k: v for k, v in kw.items() if k != "components"}), m)
            print(f"  {name}: log loss p_cal {m['p_cal']['log_loss']:.4f}, p_ens {m['p_ens']['log_loss']:.4f}")
            cache[key] = pr
        return cache[key]

    tab, preds = ablation_runs(run, FACTORS, "p_cal", "home_win", q=Q)
    print(tab.to_string(index=False))
    tab.to_csv(ROOT / "data" / "ablation.csv", index=False)
    passed = [f for f in FACTORS if f in set(tab.loc[tab["behall"], "faktor"])]

    # Slutmodell: v2 plus de NYA faktorer som klarat kriteriet. v2:s egna faktorer prövades bara
    # en i taget här; att ta bort alla samtidigt är inte vad som testats (redovisas som "strikt").
    v2 = run_ensemble(games, START, **config(V2_FACTORS))  # samma modell som v2_mal_elo_ml (redan loggad)
    new_kept = [f for f in passed if f not in V2_FACTORS]
    final_factors = V2_FACTORS + new_kept
    final = v2 if not new_kept else run(final_factors, name="v3_slutmodell")
    strict = run(passed, name="v3_strikt")

    y = final["home_win"].astype(int).to_numpy()
    ll = lambda p: -(y * np.log(np.clip(p, 1e-12, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-12, 1)))
    for other in (v2, preds[None], strict):
        assert other.index.equals(final.index), "alla modeller ska ha samma osedda matcher"
    cmp = lambda a, b: E.paired_diff_test(ll(a.to_numpy()), ll(b.to_numpy()))  # positivt = b bättre än a
    summary = dict(
        faktorer_provade=FACTORS, fdr=Q, klarade_kriteriet=passed, nya_faktorer_som_laggs_till=new_kept,
        slutmodell_faktorer=final_factors, antal_varianter_totalt=log.count(),
        slutmodell=metrics(final), hela_modellen=metrics(preds[None]), strikt_modell=metrics(strict),
        slutmodell_mot_elo=cmp(final["p_elo"], final["p_cal"]),
        slutmodell_mot_konstant=cmp(pd.Series(np.full(len(y), HOME_RATE)), final["p_cal"]),
        hela_modellen_mot_v2=cmp(v2["p_cal"], preds[None]["p_cal"]),
        strikt_mot_v2=cmp(v2["p_cal"], strict["p_cal"]),
        not_om_jamforelser="diff > 0 betyder att den andra modellen (efter 'mot') är sämre. Jämförelser mot "
                           "modeller valda på samma testperiod är optimistiska.",
    )
    print(json.dumps({k: v for k, v in summary.items() if k.endswith(("_v2", "_elo", "_konstant", "kriteriet", "till"))},
                     indent=1, default=float))
    (ROOT / "data" / "ablation_sammanfattning.json").write_text(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    main()
