"""Omkalibrering per sida i hockeyns skottmodell (plan avsnitt 61, variant 130), förregistrerat 2026-12-19.

logit(p') = a + b · logit(p_över) per familj (lagets skott, matchens skott) skattad på matcher före 2025-10-01 och
prövad från 2025-10-01 (samma uppdelning som version 10, med fler matcher nu). Krav som variant 129: lägre log loss med
95 % intervall helt på rätt sida (bootstrap per match), BH (FDR 0,20) över avsnittets varianter, ingen chansgrupp med minst
500 punkter som avviker mer än 2 procentenheter.

  python3 scripts/hamta_nhl.py && python3 scripts/kalibrering_nhl.py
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
from felodds import skottmodell as S  # noqa: E402
from felodds.moneypuck import attach  # noqa: E402
from kalibrering_fotboll import chansgrupper, jamfor, kalibrera, kalibrering_ok, skatta  # noqa: E402

START = "2025-10-01"
RESULTAT = "kalibrering_nhl.json"


def punkter(t: pd.DataFrame, familj: str, linjer: list[float]):
    m = np.arange(len(t))
    P, Y, K = [], [], []
    for linje in linjer:
        if familj == "lag":
            P.append(np.concatenate([[S.p_over(x, k, linje) for x, k in zip(t["mu_h"], t["k"])],
                                     [S.p_over(x, k, linje) for x, k in zip(t["mu_a"], t["k"])]]))
            Y.append((np.concatenate([t["hsog"], t["asog"]]) > linje).astype(float))
            K.append(np.concatenate([m, m]))
        else:
            P.append(np.array([S.p_over_total(a, b, k, r, linje) for a, b, k, r in zip(t["mu_h"], t["mu_a"], t["k"], t["rho"])]))
            Y.append(((t["hsog"] + t["asog"]).to_numpy() > linje).astype(float))
            K.append(m)
    return np.concatenate(P), np.concatenate(Y), np.concatenate(K)


def main() -> int:
    warnings.filterwarnings("ignore")
    games = attach(load_games(), ROOT / "data" / "raw").dropna(subset=["hsog", "asog"])
    w = S.walk_forward(games)
    w["date"] = pd.to_datetime(w["date"])
    w = w[w["n_fore"] >= S.MIN_MATCHER]
    tran, test = w[w["date"] < START].reset_index(drop=True), w[w["date"] >= START].reset_index(drop=True)
    godk = json.loads((ROOT / "data" / "skott_nhl.json").read_text(encoding="utf-8"))["godkanda"]
    ut = []
    for familj in ("lag", "total"):
        linjer = sorted(float(l) for f, l in godk if f == familj)
        p_tr, y_tr, _ = punkter(tran, familj, linjer)
        a, b = skatta(p_tr, y_tr)
        p0, y, kl = punkter(test, familj, linjer)
        p1 = kalibrera(p0, a, b)
        r = jamfor(p0, p1, y, kl)
        sida = {n: dict(punkter=int(m.sum()), utfall_over=float(y[m].mean()), gammal=float(p0[m].mean()), ny=float(p1[m].mean()))
                for n, m in (("over", p0 >= 0.5), ("under", p0 < 0.5))}
        g0, g1 = chansgrupper(p0, y), chansgrupper(p1, y)
        r.update(variant=130, familj=f"nhl_skott_{familj}", linjer=linjer, a=a, b=b, traningsmatcher=int(len(tran)),
                 testmatcher=int(len(test)), per_sida=sida, grupper_gammal=g0, grupper_ny=g1, kalibrering_ok=kalibrering_ok(g1))
        ut.append(r)
    (ROOT / "data" / RESULTAT).write_text(json.dumps(dict(avsnitt="61", start=START, varianter=ut), ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    for v in ut:
        print(f"{v['familj']}: {v['traningsmatcher']} träning, {v['testmatcher']} test, ll {v['ll_gammal']:.5f} -> {v['ll_ny']:.5f} "
              f"förbättring {v['forbattring']:+.5f} [{v['ki'][0]:+.5f}; {v['ki'][1]:+.5f}] p={v['p_varde']:.4f} kalib={v['kalibrering_ok']} "
              f"a={v['a']:+.3f} b={v['b']:.3f}")
        for s, x in v["per_sida"].items():
            print(f"   {s}: {x['punkter']} utfall över {x['utfall_over']:.3f} gammal {x['gammal']:.3f} ny {x['ny']:.3f}")
        for g in v["grupper_ny"]:
            print(f"   {g['grupp']:8} n={g['n']:6} prognos {g['prognos']:.3f} utfall {g['utfall']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
