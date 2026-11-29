"""Validering av modellen för skott på mål per lag och i matchen (plan avsnitt 33).

    python3 scripts/hamta_nhl.py
    python3 scripts/skott_nhl.py

Skriver data/skott_nhl.json. Data: MoneyPuck.com (krediteras enligt villkoren) och NHL.com.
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
from felodds import skottmodell as S  # noqa: E402
from felodds.moneypuck import attach  # noqa: E402

START = "2025-10-01"
Q = 0.20
MAX_AVVIKELSE = 0.02


def _ll(p, y):
    p = np.clip(np.asarray(p, float), 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def linjetest(namn: str, linje: float, p: np.ndarray, y: np.ndarray, bas: np.ndarray) -> dict:
    t = E.paired_diff_test(_ll(bas, y), _ll(p, y))          # positivt = modellen bättre än basnivån
    return dict(marknad=namn, linje=linje, n=int(len(y)), andel_over=float(y.mean()), snittprognos=float(p.mean()),
                avvikelse=float(abs(p.mean() - y.mean())), ll_modell=float(_ll(p, y).mean()), ll_bas=float(_ll(bas, y).mean()),
                forbattring=float(t["diff"]), ki=[float(t["ki_lag"]), float(t["ki_hog"])], p_varde=float(t["p"]))


def main() -> int:
    warnings.filterwarnings("ignore")
    games = attach(load_games(), ROOT / "data" / "raw").dropna(subset=["hsog", "asog"])
    w = S.walk_forward(games)
    w["date"] = pd.to_datetime(w["date"])
    test = w[(w["date"] >= START) & (w["n_fore"] >= S.MIN_MATCHER)].reset_index(drop=True)
    tran_fore = lambda kol, linje: np.array([(w.loc[w["date"] < d, kol] > linje).mean() for d in test["date"]])   # basnivå
    rader = []
    lag_y = np.concatenate([test["hsog"].to_numpy(), test["asog"].to_numpy()])
    for linje in S.LINJER_LAG:
        p = np.concatenate([[S.p_over(m, k, linje) for m, k in zip(test["mu_h"], test["k"])],
                            [S.p_over(m, k, linje) for m, k in zip(test["mu_a"], test["k"])]])
        bas = np.concatenate([tran_fore("hsog", linje), tran_fore("asog", linje)])
        rader.append(linjetest("lag", linje, p, (lag_y > linje).astype(float), bas))
    w["tot"] = w["hsog"] + w["asog"]
    tot_y = (test["hsog"] + test["asog"]).to_numpy()
    for linje in S.LINJER_TOTAL:
        p = np.array([S.p_over_total(a, b, k, rho, linje) for a, b, k, rho in zip(test["mu_h"], test["mu_a"], test["k"], test["rho"])])
        rader.append(linjetest("total", linje, p, (tot_y > linje).astype(float), tran_fore("tot", linje)))
    bh = E.benjamini_hochberg(np.array([r["p_varde"] for r in rader]), q=Q)
    for r, ok in zip(rader, bh):
        r["godkand"] = bool(ok and r["ki"][0] > 0 and r["avvikelse"] <= MAX_AVVIKELSE)
    res = dict(kalla="MoneyPuck.com och NHL.com", start=START, matcher=int(len(test)),
               snitt=dict(hemma=float(test["hsog"].mean()), borta=float(test["asog"].mean()),
                          modell_hemma=float(test["mu_h"].mean()), modell_borta=float(test["mu_a"].mean())),
               spridning=dict(k=float(test["k"].iloc[-1]), rho=float(test["rho"].iloc[-1])),
               mae=dict(modell=float(np.mean(np.abs(np.concatenate([test["hsog"] - test["mu_h"], test["asog"] - test["mu_a"]])))),
                        ligasnitt=float(np.mean(np.abs(np.concatenate([test["hsog"] - test["hsog"].mean(),
                                                                       test["asog"] - test["asog"].mean()]))))),
               linjer=rader, godkanda=[[r["marknad"], r["linje"]] for r in rader if r["godkand"]])
    (ROOT / "data" / "skott_nhl.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    s = res["snitt"]
    print(f"Testmatcher: {res['matcher']} (från {START}). Skott hemma {s['hemma']:.1f} (modell {s['modell_hemma']:.1f}), borta "
          f"{s['borta']:.1f} (modell {s['modell_borta']:.1f}). k={res['spridning']['k']:.1f}, rho={res['spridning']['rho']:+.2f}. "
          f"Medelfel {res['mae']['modell']:.2f} mot {res['mae']['ligasnitt']:.2f} för ligasnittet.")
    for r in rader:
        print(f"  {r['marknad']:5} över {r['linje']:4.1f}: utfall {r['andel_over']:.1%}, prognos {r['snittprognos']:.1%} "
              f"(avv {r['avvikelse']:.3f}), log loss {r['ll_modell']:.4f} mot {r['ll_bas']:.4f}, förbättring {r['forbattring']:+.4f} "
              f"[{r['ki'][0]:+.4f}; {r['ki'][1]:+.4f}]  {'GODKÄND' if r['godkand'] else 'inte godkänd'}")
    print(f"Godkända linjer: {len(res['godkanda'])} av {len(rader)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
