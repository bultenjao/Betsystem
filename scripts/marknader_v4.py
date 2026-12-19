"""Plan avsnitt 64: nya marknader med gratis historik (varianterna 143–149).

    python3 scripts/marknader_v4.py fotboll [mapp med football-datas filer]
    python3 scripts/marknader_v4.py nhl

Fotboll: fouls och målvaktsräddningar per lag och i matchen, samma antalsmodell och krav som hörnor och kort
(scripts/fotboll_antal.py). Resultatet skrivs till data/fotboll_antal_v4.json. NHL: PP-mål per lag och i matchen
och spelarens PP-poäng, resultatet till data/nhl_pp_v4.json. BH räknas över alla linjer i avsnittet när båda delarna finns.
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

from felodds import antalsmodell as A  # noqa: E402
from felodds import evaluate as E  # noqa: E402
from felodds import fotbollsmodell as M  # noqa: E402
import fotboll_antal as FA  # noqa: E402

FOTBOLL_FIL = ROOT / "data" / A.RESULTATFIL_V4
NHL_FIL = ROOT / "data" / "nhl_pp_v4.json"
EXTRA = ("E0", "D1")                    # Premier League och Bundesliga med parametrarna från de tre första ligorna
# Kontroll mot Unibets linjer i provperiodens filer (efter provet, 2026-12-19): Opta räknar fler fouls än football-data
# (linjen vid odds 1,90 mot football-datas snitt i år: Bundesliga 28,5 mot 21,6, Ligue 1 31,5 mot 24,9, Premier League
# 27,5 mot 23,5). Facit mäter alltså inte det Unibet avgör efter, och fouls kopplas inte in trots godkännandet mot basnivån.
STOPP = {"fb_fouls_lag": "Opta räknar fler fouls än football-data: facit mäter inte det Unibet avgör efter",
         "fb_fouls_total": "Opta räknar fler fouls än football-data: facit mäter inte det Unibet avgör efter"}
NR = {"fb_fouls_lag": 143, "fb_fouls_total": 144, "fb_raddn_lag": 145, "fb_raddn_total": 146,
      "nhl_ppmal_lag": 147, "nhl_ppmal_total": 148, "nhl_pppoang": 149}


def fotboll(mapp: Path) -> dict:
    d3 = A.las_statistik(M.las_historik(mapp, ligor=M.LIGOR))
    d2 = A.las_statistik(M.las_historik(mapp, ligor=EXTRA))
    rader, per_stat = [], {}
    for stat in A.V4:
        kh, ka = A.STATISTIK[stat]
        x3 = d3.dropna(subset=[kh, ka])
        h, pr, prov = FA.valj_parametrar(x3, stat)
        for grupp, d in (("bas", x3), ("extra", d2.dropna(subset=[kh, ka]))):
            r, info, _ = FA.testa_statistik(d, stat, h, pr)
            for x in r:
                x["grupp"] = grupp
            info["parameterval"] = prov if grupp == "bas" else []
            rader += r
            per_stat[f"{stat}_{grupp}"] = info
    return dict(kalla="football-data.co.uk", ligor=dict(bas=list(M.LIGOR), extra=list(EXTRA)),
                traningssasonger=list(FA.TRAN), testsasonger=list(FA.TEST), statistik=per_stat, linjer=rader)


def skriv_fotboll(res: dict, godkanda_rader: list[dict]):
    res = dict(res)
    res["godkanda"] = {g: [[r["familj"], r["linje"]] for r in godkanda_rader if r["grupp"] == g] for g in ("bas", "extra")}
    res["statistik"] = {k: v for k, v in res["statistik"].items()}
    FOTBOLL_FIL.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- NHL (varianterna 147–149)
NHL_TRAN, NHL_TEST = ("2324",), ("2425", "2526", "2627")
SP_HALV, SP_PRIOR = (10.0, 20.0, 40.0), (5.0, 10.0, 20.0)


def nhl(mapp: Path) -> dict:
    from felodds import ppmodell as P
    matcher = P.las_matcher(mapp, ("20232024", "20242025", "20252026", "20262027"))
    d = P.lagmatcher(matcher)
    A.STATISTIK[P.STAT] = ("pp_h", "pp_a")          # bara i provet: samma walk-forward som fotbollens antal
    FA.TRAN, FA.TEST = NHL_TRAN, NHL_TEST
    mm, A.MIN_MATCHER = A.MIN_MATCHER, 300
    h, pr, prov = FA.valj_parametrar(d, P.STAT)
    r, info, _ = FA.testa_statistik(d, P.STAT, h, pr)
    for x in r:
        x["familj"] = x["familj"].replace("fb_ppmal", "nhl_ppmal")
        x["grupp"] = "nhl"
    info["parameterval"] = prov
    A.MIN_MATCHER = mm
    # spelarens PP-poäng
    s = P.spelarmatcher(matcher)
    val = []
    for hv in SP_HALV:
        for p_ in SP_PRIOR:
            w = P.spelare_walk_forward(s, hv, p_)
            t = w[w["sasong"].isin(NHL_TRAN) & (w["n_fore"] >= 10)]
            val.append(dict(halvering=hv, prior=p_, ll=float(FA._ll(t["p"], t["y"]).mean())))
    b = min(val, key=lambda x: x["ll"])
    w = P.spelare_walk_forward(s, b["halvering"], b["prior"])
    t = w[w["sasong"].isin(NHL_TEST) & (w["n_fore"] >= 10)].reset_index(drop=True)
    sp = FA.linjetest("nhl_pppoang", 0.5, t["p"].to_numpy(), t["y"].to_numpy().astype(float), t["bas"].to_numpy(),
                      t["gameId"].to_numpy())
    sp["grupp"] = "nhl"
    kal = []
    for lo in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6):
        k = t[(t["p"] >= lo) & (t["p"] < lo + 0.1)]
        if len(k):
            kal.append(dict(fran=lo, n=int(len(k)), prognos=float(k["p"].mean()), utfall=float(k["y"].mean())))
    return dict(kalla="NHL play-by-play (api-web.nhle.com)", traningssasonger=list(NHL_TRAN), testsasonger=list(NHL_TEST),
                ppmal=info, pppoang=dict(halvering=b["halvering"], prior=b["prior"], parameterval=val, kalibrering=kal,
                                         spelarmatcher=int(len(t))), linjer=r + [sp])


def samla(fb: dict, nh: dict) -> dict:
    """BH över alla linjer i avsnittet, krav per linje, skriver resultatfilerna och loggar varianterna."""
    rader = fb["linjer"] + nh["linjer"]
    bh = E.benjamini_hochberg(np.array([r["p_varde"] for r in rader]), q=FA.Q)
    for r, ok in zip(rader, bh):
        r["bh"] = bool(ok)
        r["klarar_krav"] = bool(ok and r["ki"][0] > 0 and r["avvikelse"] <= FA.MAX_AVVIKELSE)
        r["godkand"] = r["klarar_krav"] and r["familj"] not in STOPP
        if r["klarar_krav"] and r["familj"] in STOPP:
            r["stoppad"] = STOPP[r["familj"]]
    skriv_fotboll(fb, [r for r in fb["linjer"] if r["godkand"]])
    nh = dict(nh, godkanda=[[r["familj"], r["linje"]] for r in nh["linjer"] if r["godkand"]])
    NHL_FIL.write_text(json.dumps(nh, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    vf = ROOT / "data" / "varianter.json"
    v = json.loads(vf.read_text(encoding="utf-8"))
    v = [x for x in v if (x.get("parametrar") or {}).get("avsnitt") != "64"]
    for fam, nr in NR.items():
        rr = [r for r in rader if r["familj"] == fam]
        v.append(dict(namn=f"ny_marknad_{fam}_{nr}", parametrar=dict(avsnitt="64", nr=nr, familj=fam),
                      matt=dict(linjer=len(rr), klarar_krav=sum(r["klarar_krav"] for r in rr), stoppad=STOPP.get(fam),
                                godkanda=[[r.get("grupp"), r["linje"]] for r in rr if r["godkand"]],
                                godkand=any(r["godkand"] for r in rr))))
    vf.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    return dict(rader=rader)


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    mapp = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "fotboll_historik"
    fb = fotboll(mapp)
    nh = nhl(ROOT / "data" / "raw" / "nhl_ppmal")
    ut = samla(fb, nh)
    for k, i in fb["statistik"].items():
        s = i["snitt"]
        print(f"{k}: halvering {i['halvering']:g}, krympning {i['prior']:g}, {i['matcher']} testmatcher, hemma {s['hemma']:.2f} "
              f"(modell {s['modell_hemma']:.2f}), borta {s['borta']:.2f} (modell {s['modell_borta']:.2f})")
    i = nh["ppmal"]
    print(f"NHL PP-mål: halvering {i['halvering']:g}, krympning {i['prior']:g}, {i['matcher']} testmatcher, hemma {i['snitt']['hemma']:.2f} "
          f"(modell {i['snitt']['modell_hemma']:.2f}), borta {i['snitt']['borta']:.2f} (modell {i['snitt']['modell_borta']:.2f})")
    print(f"PP-poäng: halvering {nh['pppoang']['halvering']:g}, krympning {nh['pppoang']['prior']:g}, "
          f"{nh['pppoang']['spelarmatcher']} spelarmatcher; kalibrering {nh['pppoang']['kalibrering']}")
    for r in ut["rader"]:
        print(f"  {r.get('grupp', ''):5} {r['familj']:15} över {r['linje']:4.1f}: utfall {r['andel_over']:.1%}, prognos {r['snittprognos']:.1%}, "
              f"förb {r['forbattring']:+.4f} [{r['ki'][0]:+.4f}; {r['ki'][1]:+.4f}] p={r['p_varde']:.4f} "
              f"{'GODKÄND' if r['godkand'] else ('klarar kraven men stoppad' if r.get('stoppad') else 'inte godkänd')}")
