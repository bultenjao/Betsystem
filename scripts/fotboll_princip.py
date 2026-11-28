"""Prövning av principen på historiska fotbollsodds (plan avsnitt 21).

    python3 scripts/fotboll_princip.py <mapp med football-data-filer>

Filerna hämtas från football-data.co.uk (E1, F1, SP1, säsongerna 2019/20–2025/26) och ska heta t.ex. E1_2425.csv.
Skriver data/fotboll_princip.json. Data: football-data.co.uk.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds.dagens import FDR_Q, MIN_EV, SE_FAIR  # noqa: E402
from felodds.evaluate import benjamini_hochberg, p_value_positive_ev  # noqa: E402
from felodds.odds import devig  # noqa: E402

LIGOR = {"E1": "Championship", "F1": "Ligue 1", "SP1": "La Liga"}
UTFALL = ("H", "D", "A")
N_BOOT = 4000


def las(mapp: Path) -> pd.DataFrame:
    delar = []
    for f in sorted(mapp.glob("*_*.csv")):
        liga = f.stem.split("_")[0]
        if liga not in LIGOR:
            continue
        d = pd.read_csv(f, encoding="latin-1", on_bad_lines="skip")
        d = d.assign(liga=liga, sasong=f.stem.split("_")[1])
        delar.append(d)
    d = pd.concat(delar, ignore_index=True)
    d = d.assign(datum=pd.to_datetime(d["Date"], dayfirst=True, errors="coerce"))
    kol = [f"{b}{u}" for b in ("PS", "PSC", "B365", "BW") for u in UTFALL]
    return d.dropna(subset=["datum", "FTR"] + [c for c in kol if c in d.columns and not c.startswith("BW")])


def shin(rad, prefix) -> np.ndarray | None:
    o = np.array([rad[f"{prefix}{u}"] for u in UTFALL], float)
    if not np.all(np.isfinite(o)) or np.any(o <= 1) or not 1.0 <= (1 / o).sum() <= 1.5:
        return None
    try:
        return np.asarray(devig(o, "shin"), float)
    except ValueError:
        return None


def kandidater(d: pd.DataFrame, bolag: str = "tva") -> pd.DataFrame:
    rader = []
    for r in d.to_dict("records"):
        p0, p1 = shin(r, "PS"), shin(r, "PSC")
        if p0 is None or p1 is None:
            continue
        for i, u in enumerate(UTFALL):
            if bolag == "max":      # marknadens högsta odds bland alla bolag källan följer (tillägget i avsnitt 21)
                odds = r.get(f"Max{u}", np.nan)
            else:
                odds = np.nanmax([r.get(f"B365{u}", np.nan), r.get(f"BW{u}", np.nan)])
            if not np.isfinite(odds) or odds <= 1:
                continue
            rader.append(dict(datum=r["datum"], liga=r["liga"], sasong=r["sasong"], utfall=u, odds=float(odds),
                              p=float(p0[i]), p_slut=float(p1[i]), vann=r["FTR"] == u))
    k = pd.DataFrame(rader)
    k["ev"] = k["odds"] * k["p"] - 1
    k["p_varde"] = [p_value_positive_ev(p, SE_FAIR, o) for p, o in zip(k["p"], k["odds"])]
    k["bh_ok"] = False
    for _, g in k.groupby("datum"):                       # BH över matchdagens alla utfall i de tre ligorna
        k.loc[g.index, "bh_ok"] = benjamini_hochberg(g["p_varde"].to_numpy(), q=FDR_Q)
    k["godkand"] = (k["ev"] >= MIN_EV) & k["bh_ok"]
    k["clv"] = k["odds"] * k["p_slut"] - 1
    k["vinst"] = np.where(k["vann"], k["odds"] - 1, -1.0)
    return k


def matt(s: pd.DataFrame, rng) -> dict:
    """Medel och 95 % KI med bootstrap över matchdagar."""
    if s.empty:
        return dict(n=0)
    dagar = s.groupby("datum").agg(n=("clv", "size"), clv=("clv", "sum"), vinst=("vinst", "sum")).to_numpy()
    idx = rng.integers(0, len(dagar), size=(N_BOOT, len(dagar)))
    tot = dagar[idx].sum(axis=1)                       # (boot, 3): n, clv, vinst
    clv_b, roi_b = tot[:, 1] / tot[:, 0], tot[:, 2] / tot[:, 0]
    return dict(n=int(len(s)), matchdagar=int(len(dagar)), snittodds=float(s["odds"].mean()),
                traff=float(s["vann"].mean()), clv=float(s["clv"].mean()),
                clv_ki=[float(np.quantile(clv_b, 0.025)), float(np.quantile(clv_b, 0.975))],
                roi=float(s["vinst"].mean()), roi_ki=[float(np.quantile(roi_b, 0.025)), float(np.quantile(roi_b, 0.975))])


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    mapp = Path(argv[0])
    bolag = "max" if "--max" in argv else "tva"
    d = las(mapp)
    k = kandidater(d, bolag)
    rng = np.random.default_rng(20261128)
    g = k[k["godkand"]]
    ut = dict(kalla="football-data.co.uk", matcher=int(len(d)), utfall=int(len(k)),
              sasonger=sorted(d["sasong"].unique().tolist()),
              alla_utfall=matt(k, rng), godkanda=matt(g, rng),
              godkanda_odds_175_250=matt(g[(g["odds"] >= 1.75) & (g["odds"] <= 2.50)], rng),
              per_liga={LIGOR[l]: matt(g[g["liga"] == l], rng) for l in LIGOR},
              per_utfall={u: matt(g[g["utfall"] == u], rng) for u in UTFALL},
              bara_ev_krav=matt(k[k["ev"] >= MIN_EV], rng))
    ut["bolag"] = "marknadens högsta odds" if bolag == "max" else "Bet365 och Bwin"
    (ROOT / "data" / ("fotboll_princip_max.json" if bolag == "max" else "fotboll_princip.json")).write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")

    def rad(namn, m):
        if not m.get("n"):
            return f"{namn:34} inga spel"
        return (f"{namn:34} n={m['n']:5}  odds {m['snittodds']:.2f}  träff {m['traff']:.1%}  CLV {m['clv']:+.2%} "
                f"[{m['clv_ki'][0]:+.2%}; {m['clv_ki'][1]:+.2%}]  ROI {m['roi']:+.2%} [{m['roi_ki'][0]:+.2%}; {m['roi_ki'][1]:+.2%}]")
    print(f"{ut['matcher']} matcher, {ut['utfall']} utfall, säsonger {ut['sasonger'][0]}–{ut['sasonger'][-1]}")
    print(rad("Alla utfall (ingen regel)", ut["alla_utfall"]))
    print(rad("Bara EV >= 3 % (utan BH)", ut["bara_ev_krav"]))
    print(rad("GODKÄNDA (EV >= 3 % och BH)", ut["godkanda"]))
    print(rad("  varav odds 1,75–2,50", ut["godkanda_odds_175_250"]))
    for namn, m in ut["per_liga"].items():
        print(rad(f"  {namn}", m))
    for u, m in ut["per_utfall"].items():
        print(rad(f"  utfall {u}", m))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
