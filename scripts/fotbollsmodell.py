"""Validering av den egna fotbollsmodellen mot basnivå och mot Pinnacles slutodds (plan avsnitt 22).

    python3 scripts/fotbollsmodell.py <mapp med football-data-filer>

Skriver data/fotbollsmodell.json. Data: football-data.co.uk.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import fotbollsmodell as M  # noqa: E402
from felodds.evaluate import benjamini_hochberg  # noqa: E402
from felodds.odds import devig  # noqa: E402

TEST = ("2122", "2223", "2324", "2425", "2526")
N_BOOT = 4000
U = M.UTFALL


def shin_kol(d: pd.DataFrame, prefix: str) -> np.ndarray:
    ut = np.full((len(d), 3), np.nan)
    kol = [f"{prefix}{u}" for u in U]
    if not all(c in d.columns for c in kol):
        return ut
    for i, o in enumerate(d[kol].to_numpy(float)):
        if np.all(np.isfinite(o)) and np.all(o > 1) and 1.0 <= (1 / o).sum() <= 1.5:
            try:
                ut[i] = devig(o, "shin")
            except ValueError:
                pass
    return ut


def ll(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Log loss per match; p har kolumnerna H, D, A och y är index 0–2."""
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-9, 1))


def ki(diff: np.ndarray, dagar: np.ndarray, rng) -> tuple[float, float, float]:
    """Medel, 95 % KI och ensidigt p-värde (andel bootstrap-medel >= 0) med omdragning av matchdagar."""
    grupper = pd.Series(diff).groupby(dagar)
    s, n = grupper.sum().to_numpy(), grupper.size().to_numpy()
    idx = rng.integers(0, len(s), size=(N_BOOT, len(s)))
    b = s[idx].sum(axis=1) / n[idx].sum(axis=1)
    return float(np.quantile(b, 0.025)), float(np.quantile(b, 0.975)), float((b >= 0).mean())


def ece(p: np.ndarray, y: np.ndarray, n: int = 10) -> float:
    pp, yy = p.ravel(), np.eye(3)[y].ravel()
    fack = np.minimum((pp * n).astype(int), n - 1)
    return float(sum(abs(pp[fack == b].mean() - yy[fack == b].mean()) * (fack == b).mean() for b in range(n) if (fack == b).any()))


def blanda(pm: np.ndarray, pmod: np.ndarray, w: float) -> np.ndarray:
    z = (1 - w) * np.log(np.clip(pm, 1e-9, 1)) + w * np.log(np.clip(pmod, 1e-9, 1))
    e = np.exp(z - z.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def main(argv=None) -> int:
    mapp = Path((argv or sys.argv[1:])[0])
    d = M.bygg_indata(M.las_historik(mapp))
    rng = np.random.default_rng(20261128)
    y_av = lambda x: x["res"].map({u: i for i, u in enumerate(U)}).to_numpy()
    pk = ["p_H", "p_D", "p_A"]

    # 4. ablation: Elo ensam mot Elo + en grupp
    elo = M.walk_forward(d, TEST, grupper=())
    y, dagar = y_av(elo), elo["datum"].to_numpy()
    ll_elo = ll(elo[pk].to_numpy(), y)
    abl = []
    for g in M.GRUPPER:
        w = M.walk_forward(d, TEST, grupper=(g,))
        diff = ll(w[pk].to_numpy(), y) - ll_elo                 # negativt = gruppen förbättrar
        lo, hi, p = ki(diff, dagar, rng)
        abl.append(dict(grupp=g, forbattring=float(-diff.mean()), ki=[-hi, -lo], p_varde=p))
    bh = benjamini_hochberg(np.array([a["p_varde"] for a in abl]), q=0.20)
    for a, ok in zip(abl, bh):
        a["behalls"] = bool(ok and a["ki"][0] > 0)
    behallna = tuple(a["grupp"] for a in abl if a["behalls"])

    # slutlig modell: Elo + grupper som klarade ablationen
    w = M.walk_forward(d, TEST, grupper=behallna)
    p = w[pk].to_numpy()
    bas = w[["bas_H", "bas_D", "bas_A"]].to_numpy()
    lo, hi, _ = ki(ll(p, y) - ll(bas, y), dagar, rng)
    avv = [float(abs(p[:, i].mean() - (y == i).mean())) for i in range(3)]
    res = dict(kalla="football-data.co.uk", testsasonger=list(TEST), matcher=int(len(w)), ablation=abl,
               behallna_grupper=list(behallna),
               mot_basniva=dict(ll_modell=float(ll(p, y).mean()), ll_bas=float(ll(bas, y).mean()), ki_hog=hi, ki_lag=lo,
                                avvikelse=avv, ece=ece(p, y),
                                godkand=bool(hi < 0 and max(avv) <= 0.010 and ece(p, y) <= 0.02)))

    # 2. mot Pinnacles slutpris och pris före match
    slut, fore = shin_kol(w, "PSC"), shin_kol(w, "PS")
    har = np.isfinite(slut).all(axis=1) & np.isfinite(fore).all(axis=1)
    lo, hi, _ = ki(ll(p[har], y[har]) - ll(slut[har], y[har]), dagar[har], rng)
    res["mot_marknaden"] = dict(matcher=int(har.sum()), ll_modell=float(ll(p[har], y[har]).mean()),
                                ll_pinnacle_slut=float(ll(slut[har], y[har]).mean()),
                                ll_pinnacle_fore=float(ll(fore[har], y[har]).mean()), skillnad_mot_slut_ki=[lo, hi])

    # 3. tillför modellen något utöver marknaden? vikten skattas på tidigare testsäsonger
    sas = w["sasong"].to_numpy()
    bl_diff, bl_dagar, vikter = [], [], {}
    for s in TEST[1:]:
        tidigare, nu = har & (sas < s), har & (sas == s)
        if not tidigare.any() or not nu.any():
            continue
        rutnat = np.arange(0.0, 0.51, 0.02)
        forlust = [ll(blanda(fore[tidigare], p[tidigare], x), y[tidigare]).mean() for x in rutnat]
        vikt = float(rutnat[int(np.argmin(forlust))])
        vikter[s] = vikt
        bl_diff.append(ll(blanda(fore[nu], p[nu], vikt), y[nu]) - ll(fore[nu], y[nu]))
        bl_dagar.append(dagar[nu])
    bl_diff, bl_dagar = np.concatenate(bl_diff), np.concatenate(bl_dagar)
    lo, hi, _ = ki(bl_diff, bl_dagar, rng)
    res["blandning"] = dict(matcher=int(len(bl_diff)), vikter=vikter, skillnad=float(bl_diff.mean()), ki=[lo, hi],
                            tillfor_nagot=bool(hi < 0))
    (ROOT / "data" / "fotbollsmodell.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"Testmatcher: {res['matcher']} (säsongerna {TEST[0]}–{TEST[-1]})")
    print("Ablation (Elo ensam mot Elo + grupp; positivt = bättre):")
    for a in abl:
        print(f"  {a['grupp']:7} {a['forbattring']:+.5f}  KI [{a['ki'][0]:+.5f}; {a['ki'][1]:+.5f}]  p={a['p_varde']:.3f}  "
              f"{'BEHÅLLS' if a['behalls'] else 'behålls inte'}")
    b = res["mot_basniva"]
    print(f"Slutlig modell: Elo + {list(behallna) or 'inget'}")
    print(f"  mot basnivå: log loss {b['ll_modell']:.4f} mot {b['ll_bas']:.4f}, KI för skillnaden [{b['ki_lag']:+.4f}; "
          f"{b['ki_hog']:+.4f}], största avvikelse {max(b['avvikelse']):.4f}, ECE {b['ece']:.4f} -> "
          f"{'GODKÄND som kontroll' if b['godkand'] else 'INTE godkänd'}")
    m = res["mot_marknaden"]
    print(f"  mot marknaden ({m['matcher']} matcher): modell {m['ll_modell']:.4f}, Pinnacle före {m['ll_pinnacle_fore']:.4f}, "
          f"Pinnacle slut {m['ll_pinnacle_slut']:.4f}; modell minus slut KI [{m['skillnad_mot_slut_ki'][0]:+.4f}; "
          f"{m['skillnad_mot_slut_ki'][1]:+.4f}]")
    bl = res["blandning"]
    print(f"  blandning marknad + modell ({bl['matcher']} matcher, vikter {bl['vikter']}): skillnad mot marknaden ensam "
          f"{bl['skillnad']:+.5f}, KI [{bl['ki'][0]:+.5f}; {bl['ki'][1]:+.5f}] -> "
          f"{'tillför något' if bl['tillfor_nagot'] else 'tillför inget utöver marknaden'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
