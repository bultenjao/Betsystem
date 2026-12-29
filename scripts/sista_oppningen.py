"""Modellen öppnas en sista gång före 2027-01-01 (plan avsnitt 66, varianterna 150–154, förregistrerat 2026-12-29).

  python3 scripts/hamta_nhl.py --forny
  python3 scripts/sista_oppningen.py linjer <mapp med data/odds*> <fotboll_historik>     150–152 på nya matcher
  python3 scripts/sista_oppningen.py ligasnitt                                            153
  python3 scripts/sista_oppningen.py kort <fotboll_historik>                              154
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

import marknadsprov as MP  # noqa: E402
from felodds import kalibrering as KAL  # noqa: E402
from kalibrering_fotboll import (_ll, _logit, chansgrupper, jamfor, kalibrera, kalibrering_ok, punkter, skatta)  # noqa: E402

NYA = {137: "2026-12-19", 138: "2026-12-19", 139: "2026-12-19", 140: "2026-12-15", 141: "2026-12-15"}
SLUT = "2026-12-28"
ODDS = (1.20, 2.29)
UT = ROOT / "data" / "sista_oppningen.json"


def spara(del_: str, d) -> None:
    alla = json.loads(UT.read_text(encoding="utf-8")) if UT.exists() else {}
    alla[del_] = d
    UT.write_text(json.dumps(alla, ensure_ascii=False, indent=1), encoding="utf-8")


def vardelinjer(d: pd.DataFrame, sida: str) -> dict:
    p = d["pm"] if sida == "over" else 1 - d["pm"]
    pu = d["pu"] if sida == "over" else 1 - d["pu"]
    o, y = d["o_" + sida], d["y"] if sida == "over" else 1 - d["y"]
    m = (p * o - 1 >= 0.05) & o.between(*ODDS)
    if not m.any():
        return dict(n=0)
    kr = np.where(y[m] == 1, o[m] - 1, -1.0)
    return dict(n=int(m.sum()), matcher=int(d.loc[m, "match"].nunique()), traff=float(y[m].mean()), modell=float(p[m].mean()),
                unibet=float(pu[m].mean()), avkastning=float(kr.mean()))


def linjer(mapp: Path, historik: Path) -> None:
    cache = Path("/tmp/sista_punkter.csv")
    if not cache.exists():
        MP.FRAN = min(NYA.values())
        pd.concat([MP.nhl_punkter(mapp), MP.fotboll_punkter(mapp, historik)], ignore_index=True).to_csv(cache, index=False)
    ny = pd.read_csv(cache).dropna(subset=["pu"])
    ny = ny[[NYA.get(g, "9") <= d <= SLUT for g, d in zip(ny["grupp"], ny["dag"])]].reset_index(drop=True)
    gammal = pd.read_csv("/tmp/marknadsprov_punkter.csv")
    for d in (ny, gammal):
        d["pd"] = 1 / (1 + np.exp(-(0.5 * _logit(d["pm"]) + 0.5 * _logit(d["pu"]))))

    def mat(d):
        y, kl = d["y"].to_numpy(), d["match"].to_numpy()
        return dict(linjer=len(d), matcher=int(d["match"].nunique()), ll_modell=float(_ll(d["pm"], y).mean()),
                    ll_unibet=float(_ll(d["pu"], y).mean()), ll_dampad=float(_ll(d["pd"], y).mean()),
                    dampning=jamfor(d["pm"].to_numpy(), d["pd"].to_numpy(), y, kl),
                    mot_unibet=jamfor(d["pu"].to_numpy(), d["pm"].to_numpy(), y, kl))
    ut = dict(alla_nya=mat(ny), grupper={}, vardelinjer={})
    for g in NYA:
        ut["grupper"][str(g)] = dict(namn=MP.GRUPPER[g], ny=mat(ny[ny["grupp"] == g]), gammal=mat(gammal[gammal["grupp"] == g]))
    for namn, d in (("ny", ny), ("gammal", gammal)):
        for (g, f), x in d.groupby(["grupp", "familj"]):
            for s in ("over", "under"):
                ut["vardelinjer"].setdefault(f"{f} {s}", {})[namn] = vardelinjer(x, s)
    spara("linjer", ut)
    a = ut["alla_nya"]
    print("150 alla nya:", a)
    for g, x in ut["grupper"].items():
        for n in ("ny", "gammal"):
            v = x[n]
            print(f"{g} {x['namn']:32} {n:6} {v['linjer']:5} linjer {v['matcher']:4} m  modell {v['ll_modell']:.4f} unibet {v['ll_unibet']:.4f} "
                  f"dämpad {v['ll_dampad']:.4f}  dämpning {v['dampning']['forbattring']:+.4f} [{v['dampning']['ki'][0]:+.4f};{v['dampning']['ki'][1]:+.4f}]")
    for k, v in ut["vardelinjer"].items():
        for n, x in v.items():
            if x["n"]:
                print(f"{k:28} {n:6} n={x['n']:4} m={x['matcher']:3} träff {x['traff']:.3f} modell {x['modell']:.3f} unibet {x['unibet']:.3f} avk {x['avkastning']:+.3f}")


def ligasnitt() -> None:
    from backtest_nhl import load_games
    from felodds import skottmodell as S
    from felodds.moneypuck import attach
    from kalibrering_nhl import START, punkter as pkt
    games = attach(load_games(), ROOT / "data" / "raw").dropna(subset=["hsog", "asog"])
    godk = json.loads((ROOT / "data" / "skott_nhl.json").read_text(encoding="utf-8"))["godkanda"]
    fam = {f: sorted(float(x) for g, x in godk if g == f) for f in ("lag", "total")}

    def tabell(hl):
        class T(S.Tillstand):
            wn = wh = wa = 0.0

            def snitt(self):
                return (self.wh / self.wn, self.wa / self.wn) if self.wn else (30.0, 28.5)

            def uppdatera(self, home, away, sh, sa):
                super().uppdatera(home, away, sh, sa)
                if sh == sh and sa == sa:
                    a = 0.5 ** (1 / hl)
                    self.wn, self.wh, self.wa = a * self.wn + 1, a * self.wh + sh, a * self.wa + sa
        org = S.Tillstand
        try:
            if hl:
                S.Tillstand = T
            w = S.walk_forward(games)
        finally:
            S.Tillstand = org
        w["date"] = pd.to_datetime(w["date"])
        w = w[w["n_fore"] >= S.MIN_MATCHER]
        return w[w["date"] < START].reset_index(drop=True), w[w["date"] >= START].reset_index(drop=True)
    tab = {hl: tabell(hl) for hl in (None, 150, 300, 600)}

    def p(t):
        delar = [pkt(t, f, l) for f, l in fam.items()]
        return tuple(np.concatenate([d[i] for d in delar]) for i in range(3))
    tran = {hl: float(_ll(*p(t[0])[:2]).mean()) for hl, t in tab.items()}
    hl = min((150, 300, 600), key=tran.get)
    p0, y, kl = p(tab[None][1])
    p1 = p(tab[hl][1])[0]
    r = jamfor(p0, p1, y, kl)
    g = chansgrupper(p1, y)
    r.update(variant=153, halvering=hl, traning={str(k): v for k, v in tran.items()}, kalibrering_ok=kalibrering_ok(g), grupper=g,
             matcher=len(tab[hl][1]))
    spara("ligasnitt", r)
    print({k: v for k, v in r.items() if k != "grupper"})


def kort(mapp: Path) -> None:
    import kalibrering_fotboll as KF
    from felodds import antalsmodell as A
    from felodds.fotbollsfiler import matchbild_parametrar
    hist = A.las_statistik(KF.M.las_historik(mapp, ligor=KF.LIGOR))
    w = KF.matchtabell(hist, KF.las_odds(mapp), "kort", A.las_resultat(ROOT)["statistik"], matchbild_parametrar(ROOT)[0])
    dom = KF.las_domare(mapp)
    linj = KF.godkanda_linjer("kort")
    ut = []
    for namn, familjer, d in (("129 matchens kort", ("fb_kort_total",), w),
                              ("133 kort med domare", tuple(linj), w[w["liga"].isin(KF.DOMARLIGOR)].reset_index(drop=True))):
        tr, te = (d[d["sasong"].isin(s)].reset_index(drop=True) for s in (KF.TRAN, KF.TEST))
        ft, fe = (KF.domarfaktor(x, dom, KAL.DOMARE_K) for x in (tr, te)) if namn.startswith("133") else (None, None)
        nu = KAL.DOMARE if namn.startswith("133") else KAL.FOTBOLL
        P0, P1, Y, K, tal = [], [], [], [], {}
        for f in familjer:
            pt, yt, _ = punkter(tr, f, linj[f], ft, ft)
            a, b = skatta(pt, yt)
            tal[f] = (round(a, 5), round(b, 5))
            q, y, kl = punkter(te, f, linj[f], fe, fe)
            P0.append(kalibrera(q, *nu[f])); P1.append(kalibrera(q, a, b)); Y.append(y); K.append(kl)
        p0, p1, y, kl = (np.concatenate(x) for x in (P0, P1, Y, K))
        r = jamfor(p0, p1, y, kl)
        g = chansgrupper(p1, y)
        r.update(variant=154, del_=namn, tal=tal, nu={f: nu[f] for f in familjer}, kalibrering_ok=kalibrering_ok(g), grupper=g,
                 snitt=dict(utfall=float(y.mean()), nu=float(p0.mean()), ny=float(p1.mean())), matcher=len(te))
        ut.append(r)
        print({k: v for k, v in r.items() if k != "grupper"})
    spara("kort", ut)


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    if sys.argv[1] == "linjer":
        linjer(Path(sys.argv[2]), Path(sys.argv[3]))
    elif sys.argv[1] == "ligasnitt":
        ligasnitt()
    else:
        kort(Path(sys.argv[2]))
