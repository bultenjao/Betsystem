"""Januarimodellens urval prövat på alla linjer i Unibets filer 2–28 december (plan avsnitt 67, varianterna 155–160).

  python3 scripts/januari_urval.py bygg nhl|fb <mapp med data/odds* och data/fotboll_historik>    (kan köras samtidigt)
  python3 scripts/januari_urval.py prova                                                            läser /tmp/alla_*.csv
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from felodds.flagging import Z80  # noqa: E402

UT = ROOT / "data" / "januari_urval.json"


def bygg(sport: str, mapp: Path) -> None:
    import marknadsprov as MP
    MP.ENSIDIGA = True
    d = MP.nhl_punkter(mapp) if sport == "nhl" else MP.fotboll_punkter(mapp, mapp / "data" / "fotboll_historik")
    d.to_csv(f"/tmp/alla_{sport}.csv", index=False)


def sidor() -> pd.DataFrame:
    d = pd.concat([pd.read_csv(f"/tmp/alla_{s}.csv") for s in ("nhl", "fb")], ignore_index=True)
    d["per"] = np.where(d["dag"] <= np.where(d["grupp"] < 140, "2026-12-18", "2026-12-14"), "A", "B")
    delar = []
    for s in ("over", "under"):
        x = d[d["o_" + s].notna()].copy()
        ov = s == "over"
        x["fs"], x["o"] = x["familj"] + " " + s, x["o_" + s]
        x["p"], x["u"], x["yy"] = (x["pm"], x["pu"], x["y"]) if ov else (1 - x["pm"], 1 - x["pu"], 1 - x["y"])
        x["tr"] = (x["ov10"] if ov else x["n10"] - x["ov10"]) / x["n10"].where(x["n10"] >= 8)
        delar.append(x)
    b = pd.concat(delar, ignore_index=True)
    b["u"] = b["u"].fillna(0.95 / b["o"])            # bara över hos Unibet: antagen marginal 5 %
    lo = lambda p: np.log(p.clip(.001, .999) / (1 - p.clip(.001, .999)))      # noqa: E731
    b["pd"] = 1 / (1 + np.exp(-(lo(b["p"]) + lo(b["u"])) / 2))
    b["ev"], b["evd"], b["gap"] = b["p"] * b["o"] - 1, b["pd"] * b["o"] - 1, b["p"] - b["u"]
    b["kr"] = np.where(b["yy"] == 1, b["o"] - 1, -1.0)
    se = np.where(b["familj"].str.startswith("player"), np.clip(.25 * np.sqrt(b["p"] * (1 - b["p"])), .02, .12), .05)
    return b[(b["p"] - Z80 * se) * b["o"] - 1 > 0]


def bas(x, ev=.05, ch=.6, lo=1.2, hi=2.0, tr=.6):
    return x[(x["ev"] >= ev) & (x["p"] >= ch) & x["o"].between(lo, hi) & ((x["tr"] >= tr) if tr else True)]


VARIANTER = {"bas": bas,
             **{f"155 värde {e:.0%}": lambda x, e=e: bas(x, ev=e) for e in (.08, .10, .15)},
             **{f"156 gap {g:.0%}": lambda x, g=g: bas(x)[lambda z: z["gap"] <= g] for g in (.08, .12, .15)},
             **{f"157 odds {a}-{c}": lambda x, a=a, c=c: bas(x, lo=a, hi=c) for a, c in ((1.2, 1.5), (1.5, 2.0), (1.4, 2.0))},
             "157 odds 1.5-2.29, chans 50 %": lambda x: bas(x, lo=1.5, hi=2.29, ch=.5),
             **{f"158 dämpat värde {e:.0%}": lambda x, e=e: bas(x)[lambda z: z["evd"] >= e] for e in (0, .02, .05)},
             "159 inget träffkrav": lambda x: bas(x, tr=0),
             **{f"159 träff {t:.0%}": lambda x, t=t: bas(x, tr=t) for t in (.7, .8)}}


def prova() -> None:
    b, rng, ut = sidor(), np.random.default_rng(1), {}
    for namn, f in VARIANTER.items():
        ut[namn] = {}
        for per in ("A", "B"):
            x = f(b[b["per"] == per])
            if x.empty:
                continue
            g = x.groupby("match")["kr"].agg(["sum", "size"]).to_numpy()
            q = g[rng.integers(0, len(g), (2000, len(g)))].sum(1)
            r = dict(n=len(x), matcher=int(x["match"].nunique()), traff=x["yy"].mean(), modell=x["p"].mean(), dampad=x["pd"].mean(),
                     avkastning=x["kr"].mean(), ki_lag=np.quantile(q[:, 0] / q[:, 1], .025), ki_hog=np.quantile(q[:, 0] / q[:, 1], .975))
            ut[namn][per] = {k: v if isinstance(v, int) else round(float(v), 4) for k, v in r.items()}
            print(f"{namn:32} {per} {ut[namn][per]}")
    UT.write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    bygg(sys.argv[2], Path(sys.argv[3])) if sys.argv[1] == "bygg" else prova()
