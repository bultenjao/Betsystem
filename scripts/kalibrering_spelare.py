"""Spelarmodellens överskattning (plan avsnitt 61, variant 132), förregistrerat 2026-12-19.

logit(p') = a + b · logit(p) per marknad (skott, poäng, assist), linjerna tillsammans, skattad på matcher före 2025-10-01
med samma konstanter som i dag och prövad från 2025-10-01 (utespelare med minst 10 tidigare matcher). Krav som variant 129
(log loss, bootstrap per match, BH, chansgrupper om minst 500 inom 2 pe).

  python3 scripts/hamta_nhl.py && python3 scripts/kalibrering_spelare.py
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds.spelarlogg import MARKETS, calibrate, calibrate_overdispersion, model_probs  # noqa: E402
from kalibrering_fotboll import chansgrupper, jamfor, kalibrera, kalibrering_ok, skatta  # noqa: E402
from spelare_nhl import MIN_PRIOR, TEST_START, load  # noqa: E402

FAMILJER = ("player_shots", "player_points", "player_assists")
RESULTAT = "kalibrering_spelare.json"


def main() -> int:
    warnings.filterwarnings("ignore")
    L = load(ROOT / "data" / "raw")
    train = L[L["date"] < TEST_START]
    params = calibrate_overdispersion(train[train["n_prior"] >= MIN_PRIOR], calibrate(train))
    tran = train[train["n_prior"] >= MIN_PRIOR].reset_index(drop=True)
    test = L[(L["date"] >= TEST_START) & (L["n_prior"] >= MIN_PRIOR)].reset_index(drop=True)
    P_tr, P_te = model_probs(tran, params), model_probs(test, params)
    ut = []
    for fam in FAMILJER:
        linjer = [(f, l) for f in [fam] for (ff, l) in MARKETS if ff == fam]
        def pts(T, P):
            p = np.concatenate([P[(fam, l)].to_numpy() for _, l in linjer])
            y = np.concatenate([(T[MARKETS[(fam, l)][0]] >= MARKETS[(fam, l)][1]).to_numpy(float) for _, l in linjer])
            return p, y, np.concatenate([T["gameId"].to_numpy() for _ in linjer])
        p_tr, y_tr, _ = pts(tran, P_tr)
        a, b = skatta(p_tr, y_tr)
        p0, y, kl = pts(test, P_te)
        p1 = kalibrera(p0, a, b)
        r = jamfor(p0, p1, y, kl)
        g0, g1 = chansgrupper(p0, y), chansgrupper(p1, y)
        r.update(variant=132, familj=fam, linjer=[l for _, l in linjer], a=a, b=b, traningspunkter=int(len(y_tr)),
                 testspelarmatcher=int(len(test)), snitt=dict(utfall=float(y.mean()), gammal=float(p0.mean()), ny=float(p1.mean())),
                 grupper_gammal=g0, grupper_ny=g1, kalibrering_ok=kalibrering_ok(g1))
        ut.append(r)
    (ROOT / "data" / RESULTAT).write_text(json.dumps(dict(avsnitt="61", varianter=ut), ensure_ascii=False, indent=1), encoding="utf-8")
    for v in ut:
        s = v["snitt"]
        print(f"{v['familj']}: ll {v['ll_gammal']:.5f} -> {v['ll_ny']:.5f} förbättring {v['forbattring']:+.5f} "
              f"[{v['ki'][0]:+.5f}; {v['ki'][1]:+.5f}] p={v['p_varde']:.4f} kalib={v['kalibrering_ok']} a={v['a']:+.3f} b={v['b']:.3f} "
              f"snitt utfall {s['utfall']:.3f} gammal {s['gammal']:.3f} ny {s['ny']:.3f}")
        for g0, g1 in zip(v["grupper_gammal"], v["grupper_ny"]):
            pass
        for g in v["grupper_ny"]:
            if g["n"] >= 500:
                print(f"   {g['grupp']:8} n={g['n']:6} prognos {g['prognos']:.3f} utfall {g['utfall']:.3f}")
        print("   gammal:", [(g["grupp"], round(g["prognos"] - g["utfall"], 3)) for g in v["grupper_gammal"] if g["n"] >= 500 and g["avvikelse"] > 0.02])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
