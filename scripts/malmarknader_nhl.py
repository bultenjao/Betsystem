"""Validering av målmarknaderna (totalmål, lagens mål, handikapp m.fl.) enligt plan avsnitt 19.

    python3 scripts/malmarknader_nhl.py

Läser data/backtest_prognoser.csv (walk-forward-prognoser), skattar nivåfaktor och oavgjortfaktor på de första
60 % av matcherna, testar 22 linjer på de sista 40 % och skriver data/malmarknader.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds.evaluate import benjamini_hochberg  # noqa: E402
from felodds.malmarknad import LINJER, handelse, malmodell, sannolikhet  # noqa: E402

KAL_ANDEL = 0.60
N_BOOT = 4000
FDR_Q = 0.20


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def ece(p, y, n=10):
    fack = np.minimum((p * n).astype(int), n - 1)
    return float(sum(abs(p[fack == b].mean() - y[fack == b].mean()) * (fack == b).mean() for b in range(n) if (fack == b).any()))


def skatta(kal: pd.DataFrame) -> tuple[float, float]:
    """Nivåfaktor k (träffar snittet av mål i ordinarie tid) och oavgjortfaktor (träffar andelen oavgjorda)."""
    k = float((kal["hg_reg"] + kal["ag_reg"]).sum() / (kal["lh"] + kal["la"]).sum())
    andel = float((kal["hg_reg"] == kal["ag_reg"]).mean())
    bast, basta_tb = 9.0, 1.0
    for tb in np.arange(1.00, 1.81, 0.01):
        p = np.mean([malmodell(r.lh, r.la, r.p_cal, k, tb).p_draw for r in kal.iloc[::4].itertuples()])
        if abs(p - andel) < bast:
            bast, basta_tb = abs(p - andel), float(tb)
    return k, round(basta_tb, 2)


FONSTER = 400   # variant 24: nivå och oavgjortfaktor ur de 400 närmast föregående matcherna
TB_RUTNAT = np.arange(1.00, 1.81, 0.02)


def rullande(d: pd.DataFrame, start: int) -> list:
    """Modell per match från index start, där k och oavgjortfaktor bara bygger på tidigare matcher.

    Faktorerna räknas om var 25:e match (de ändras långsamt), alltid på de FONSTER närmast föregående.
    """
    ut, k, tb = [], 1.0, 1.35
    for i in range(start, len(d)):
        if (i - start) % 25 == 0:
            f = d.iloc[max(0, i - FONSTER):i]
            k = float((f["hg_reg"] + f["ag_reg"]).sum() / (f["lh"] + f["la"]).sum())
            andel = float((f["hg_reg"] == f["ag_reg"]).mean())
            urval = f.iloc[::8]
            fel = [abs(np.mean([malmodell(r.lh, r.la, r.p_cal, k, t).p_draw for r in urval.itertuples()]) - andel)
                   for t in TB_RUTNAT]
            tb = float(TB_RUTNAT[int(np.argmin(fel))])
        r = d.iloc[i]
        ut.append((malmodell(r.lh, r.la, r.p_cal, k, tb), k, tb))
    return ut


def main() -> int:
    d = pd.read_csv(ROOT / "data" / "backtest_prognoser.csv").sort_values("date").reset_index(drop=True)
    n_kal = int(len(d) * KAL_ANDEL)
    kal, test = d.iloc[:n_kal], d.iloc[n_kal:].reset_index(drop=True)
    k, tb = skatta(kal)
    print(f"Kalibreringsdel {len(kal)} matcher (till {kal['date'].iloc[-1]}), testdel {len(test)} matcher. "
          f"Nivåfaktor k = {k:.4f}, oavgjortfaktor = {tb:.2f}.")
    modeller = [malmodell(r.lh, r.la, r.p_cal, k, tb) for r in test.itertuples()]
    rng = np.random.default_rng(20261128)
    idx = rng.integers(0, len(test), size=(N_BOOT, len(test)))
    rader = []
    for namn in LINJER:
        y = handelse(test, namn).to_numpy(float)
        p = np.array([sannolikhet(m, namn) for m in modeller])
        bas = float(handelse(kal, namn).mean())
        diff = ll(p, y) - ll(np.full(len(y), bas), y)          # negativt = modellen bättre
        boot = diff[idx].mean(axis=1)
        rader.append(dict(linje=namn, n=len(y), andel=float(y.mean()), snittprognos=float(p.mean()), basniva=bas,
                          ll_modell=float(ll(p, y).mean()), ll_bas=float(ll(np.full(len(y), bas), y).mean()),
                          diff=float(diff.mean()), ki_hog=float(np.quantile(boot, 0.975)),
                          p_varde=float((boot >= 0).mean()), avvikelse=float(abs(p.mean() - y.mean())), ece=ece(p, y)))
    for r_ in rader:
        r_["variant"] = "fast"
    rull = rullande(d, n_kal)
    modeller2 = [m for m, _, _ in rull]
    print(f"Variant 24 (rullande, {FONSTER} matcher): k {min(x[1] for x in rull):.3f}–{max(x[1] for x in rull):.3f}, "
          f"oavgjortfaktor {min(x[2] for x in rull):.2f}–{max(x[2] for x in rull):.2f}")
    for namn in LINJER:
        y = handelse(test, namn).to_numpy(float)
        p = np.array([sannolikhet(m, namn) for m in modeller2])
        # basnivå för varianten: händelsens andel i de föregående matcherna (kalibreringsdelen), som i första testet
        bas = float(handelse(kal, namn).mean())
        diff = ll(p, y) - ll(np.full(len(y), bas), y)
        boot = diff[idx].mean(axis=1)
        rader.append(dict(linje=namn, n=len(y), andel=float(y.mean()), snittprognos=float(p.mean()), basniva=bas,
                          ll_modell=float(ll(p, y).mean()), ll_bas=float(ll(np.full(len(y), bas), y).mean()),
                          diff=float(diff.mean()), ki_hog=float(np.quantile(boot, 0.975)),
                          p_varde=float((boot >= 0).mean()), avvikelse=float(abs(p.mean() - y.mean())), ece=ece(p, y),
                          variant="rullande"))
    r = pd.DataFrame(rader)
    r["bh_ok"] = benjamini_hochberg(r["p_varde"].to_numpy(), q=FDR_Q)   # över båda varianterna (40 tester)
    r["godkand"] = (r["ki_hog"] < 0) & r["bh_ok"] & (r["avvikelse"] <= 0.010) & (r["ece"] <= 0.02)
    pd.set_option("display.width", 200)
    print(r[["variant", "linje", "andel", "snittprognos", "ll_modell", "ll_bas", "ki_hog", "p_varde", "avvikelse", "ece", "bh_ok",
             "godkand"]].round(4).to_string(index=False))
    ut = dict(datum="2026-11-28", k=k, oavgjortfaktor=tb, kal_matcher=len(kal), test_matcher=len(test),
              fonster=FONSTER,
              godkanda_fast=sorted(r.loc[r["godkand"] & (r["variant"] == "fast"), "linje"]),
              godkanda=sorted(r.loc[r["godkand"] & (r["variant"] == "rullande"), "linje"]),
              resultat=r.round(5).to_dict("records"))
    (ROOT / "data" / "malmarknader.json").write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nGodkända, fast variant: {', '.join(ut['godkanda_fast']) or 'inga'}")
    print(f"Godkända, rullande variant: {', '.join(ut['godkanda']) or 'inga'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
