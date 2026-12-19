"""Omkalibrering per sida i fotbollens antalsmodeller och domaren i kortmodellen (plan avsnitt 61, varianterna 129 och 131).

Förregistrerat 2026-12-19 före körningen:
  129: för varje familj (hörnor, kort, skott, skott på mål; lag och match) skattas logit(p') = a + b · logit(p_över) på
       träningssäsongerna, med matchbilden där Bet365:s 1X2 och över/under 2,5 finns (som live). Krav: lägre log loss än
       dagens modell med 95 % intervall helt på rätt sida (bootstrap per match), Benjamini–Hochberg (FDR 0,20) över
       avsnittets varianter, och ingen chansgrupp med minst 500 punkter avviker mer än 2 procentenheter.
  131: domarens kort per match i tidigare matcher, krympt mot ligasnittet med k matcher (k väljs på träningen bland 5,
       10, 20), som faktor på båda lagens väntade kort. Premier League och Championship (football-datas kolumn Referee).
       Prövas mot 129-versionen om den godkänts för korten, annars mot dagens modell.

Ligor: de fem som granskas (Championship, La Liga, Ligue 1, Premier League, Bundesliga); Serie A är borttagen.

  python3 scripts/kalibrering_fotboll.py [mapp med football-data]
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import antalsmodell as A  # noqa: E402
from felodds import evaluate as EV  # noqa: E402
from felodds import fotbollsmodell as M  # noqa: E402
from fotboll_antal import TEST, TRAN, _sf, _sf_total  # noqa: E402
from fotboll_matchbild import godkanda_linjer, las_odds  # noqa: E402

LIGOR = ("E1", "SP1", "F1", "E0", "D1")
DOMARLIGOR = ("E0", "E1")
STAT = ("hornor", "kort", "skott", "sot")
K_DOMARE = (5, 10, 20)
MAX_AVV, MIN_GRUPP, Q = 0.02, 500, 0.20
RESULTAT = "kalibrering_fotboll.json"
EPS = 1e-6


def _logit(p):
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    return np.log(p / (1 - p))


def _ll(p, y):
    p = np.clip(np.asarray(p, float), EPS, 1 - EPS)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def kalibrera(p, a: float, b: float):
    return 1 / (1 + np.exp(-(a + b * _logit(p))))


def skatta(p, y) -> tuple[float, float]:
    x = _logit(p)
    f = lambda v: float(np.mean(_ll(1 / (1 + np.exp(-(v[0] + v[1] * x))), y)))
    r = minimize(f, x0=[0.0, 1.0], method="Nelder-Mead", options=dict(xatol=1e-6, fatol=1e-9, maxiter=4000))
    return float(r.x[0]), float(r.x[1])


def chansgrupper(p, y) -> list[dict]:
    """Avvikelse per chansgrupp om 10 procentenheter (över och under ingår båda: grupperna täcker 0–100 %)."""
    ut = []
    for lo in np.arange(0, 1, 0.1):
        m = (p >= lo) & (p < lo + 0.1)
        if m.sum():
            ut.append(dict(grupp=f"{lo:.0%}–{lo + 0.1:.0%}", n=int(m.sum()), prognos=float(p[m].mean()), utfall=float(y[m].mean()),
                           avvikelse=float(abs(p[m].mean() - y[m].mean()))))
    return ut


def kalibrering_ok(grupper: list[dict]) -> bool:
    return all(g["avvikelse"] <= MAX_AVV for g in grupper if g["n"] >= MIN_GRUPP)


def las_domare(mapp: Path) -> pd.DataFrame:
    delar = []
    for f in sorted(Path(mapp).glob("*_*.csv")):
        liga = f.stem.split("_")[0]
        if liga not in DOMARLIGOR:
            continue
        x = pd.read_csv(f, encoding="latin-1", on_bad_lines="skip")
        x.columns = [c.lstrip("﻿").replace("ï»¿", "") for c in x.columns]
        if "Referee" not in x.columns:
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            datum = pd.to_datetime(x["Date"], dayfirst=True, errors="coerce")
        delar.append(pd.DataFrame(dict(liga=liga, datum=datum, home=x["HomeTeam"], away=x["AwayTeam"],
                                       domare=x["Referee"].astype(str).str.strip())))
    d = pd.concat(delar, ignore_index=True).dropna(subset=["datum"])
    return d[d["domare"].str.len() > 1].drop_duplicates(["liga", "datum", "home", "away"])


def matchtabell(hist: pd.DataFrame, odds: pd.DataFrame, stat: str, valda: dict, mbpar: dict) -> pd.DataFrame:
    """Walk-forward-prognoser för alla matcher, med matchbilden där oddsen finns (som live)."""
    w = A.walk_forward(hist, stat, float(valda[stat]["halvering"]), float(valda[stat]["prior"])).dropna(subset=["yh", "ya"])
    w = w[w["n_fore"] >= A.MIN_MATCHER].merge(odds, on=["liga", "datum", "home", "away"], how="left").reset_index(drop=True)
    if stat in mbpar:
        bh, bb, g = mbpar[stat]
        har = w["d"].notna() & w["o"].notna()
        d, o = w["d"].fillna(0).to_numpy(), w["o"].fillna(0).to_numpy()
        w.loc[har, "mu_h"] = (w["mu_h"] * np.exp(bh * d + g * o))[har]
        w.loc[har, "mu_a"] = (w["mu_a"] * np.exp(-bb * d + g * o))[har]
    return w


def punkter(t: pd.DataFrame, familj: str, linjer: list[float], fak_h=None, fak_a=None):
    """(p_över, y, matchindex) för familjens linjer."""
    mh = t["mu_h"].to_numpy() * (1 if fak_h is None else fak_h)
    ma = t["mu_a"].to_numpy() * (1 if fak_a is None else fak_a)
    m = np.arange(len(t))
    P, Y, K = [], [], []
    for linje in linjer:
        if familj.endswith("_lag"):
            P.append(np.concatenate([_sf(mh, t["k"], linje), _sf(ma, t["k"], linje)]))
            Y.append((np.concatenate([t["yh"], t["ya"]]) > linje).astype(float))
            K.append(np.concatenate([m, m]))
        else:
            P.append(_sf_total(mh, ma, t["k"], t["rho"], linje))
            Y.append(((t["yh"] + t["ya"]).to_numpy() > linje).astype(float))
            K.append(m)
    return np.concatenate(P), np.concatenate(Y), np.concatenate(K)


def jamfor(p0, p1, y, kl) -> dict:
    r = EV.paired_diff_test_cluster(_ll(p0, y), _ll(p1, y), kl)        # positivt = den nya bättre
    return dict(punkter=int(len(y)), ll_gammal=float(_ll(p0, y).mean()), ll_ny=float(_ll(p1, y).mean()),
                forbattring=float(r["diff"]), ki=[float(r["ki_lag"]), float(r["ki_hog"])], p_varde=float(r["p"]))


def domarfaktor(t: pd.DataFrame, dom: pd.DataFrame, k: int) -> np.ndarray:
    """Domarens kort per match före matchdagen, krympt mot ligans snitt med k matcher, delat med ligans snitt."""
    x = t[["liga", "datum", "home", "away", "yh", "ya"]].merge(dom, on=["liga", "datum", "home", "away"], how="left")
    x["tot"] = x["yh"] + x["ya"]
    ut = np.ones(len(x))
    for liga, idx in x.groupby("liga").indices.items():
        d = x.iloc[idx].sort_values("datum", kind="stable")
        summa, antal = {}, {}
        lsum, ln = 0.0, 0
        dagar = d["datum"].to_numpy()
        rader = list(d.itertuples())
        i = 0
        while i < len(rader):
            j = i
            while j < len(rader) and dagar[j] == dagar[i]:
                j += 1
            snitt = lsum / ln if ln else None
            for r in rader[i:j]:              # bara matcher före dagen
                if snitt and isinstance(r.domare, str):
                    s, n = summa.get(r.domare, 0.0), antal.get(r.domare, 0)
                    ut[r.Index] = ((s + k * snitt) / (n + k)) / snitt
            for r in rader[i:j]:
                lsum, ln = lsum + r.tot, ln + 1
                if isinstance(r.domare, str):
                    summa[r.domare] = summa.get(r.domare, 0.0) + r.tot
                    antal[r.domare] = antal.get(r.domare, 0) + 1
            i = j
    return ut


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    argv = sys.argv[1:] if argv is None else argv
    mapp = Path(argv[0]) if argv else ROOT / "data" / "fotboll_historik"
    hist = A.las_statistik(M.las_historik(mapp, ligor=LIGOR))
    valda = A.las_resultat(ROOT)["statistik"]
    from felodds.fotbollsfiler import matchbild_parametrar
    mbpar, _ = matchbild_parametrar(ROOT)
    odds = las_odds(mapp)
    varianter, tabeller = [], {}
    for stat in STAT:
        w = matchtabell(hist, odds, stat, valda, mbpar)
        tabeller[stat] = w
        tran, test = w[w["sasong"].isin(TRAN)].reset_index(drop=True), w[w["sasong"].isin(TEST)].reset_index(drop=True)
        for familj, linjer in godkanda_linjer(stat).items():
            p_tr, y_tr, _ = punkter(tran, familj, linjer)
            a, b = skatta(p_tr, y_tr)
            p0, y, kl = punkter(test, familj, linjer)
            p1 = kalibrera(p0, a, b)
            r = jamfor(p0, p1, y, kl)
            g0, g1 = chansgrupper(p0, y), chansgrupper(p1, y)
            sida = {}
            for namn, m in (("over", p0 >= 0.5), ("under", p0 < 0.5)):     # spelets sida enligt dagens modell
                sida[namn] = dict(punkter=int(m.sum()), utfall_over=float(y[m].mean()), gammal=float(p0[m].mean()),
                                  ny=float(p1[m].mean()))
            r.update(variant=129, familj=familj, statistik=stat, linjer=linjer, a=a, b=b, traningspunkter=int(len(y_tr)),
                     grupper_gammal=g0, grupper_ny=g1, kalibrering_ok=kalibrering_ok(g1), per_sida=sida,
                     testmatcher=int(len(test)))
            varianter.append(r)
    # 131: domaren i kortmodellen, Premier League och Championship
    dom = las_domare(mapp)
    w = tabeller["kort"]
    w = w[w["liga"].isin(DOMARLIGOR)].reset_index(drop=True)
    tran, test = w[w["sasong"].isin(TRAN)].reset_index(drop=True), w[w["sasong"].isin(TEST)].reset_index(drop=True)
    linjer = godkanda_linjer("kort")
    kal = {r["familj"]: (r["a"], r["b"]) for r in varianter if r["statistik"] == "kort"}
    prov_k = []
    for k in K_DOMARE:
        f = domarfaktor(tran, dom, k)
        nll = 0.0
        for familj, ls in linjer.items():
            p, y, _ = punkter(tran, familj, ls, f, f)
            nll += float(_ll(p, y).sum())
        prov_k.append(dict(k=k, nll=nll))
    k_bast = min(prov_k, key=lambda x: x["nll"])["k"]
    f_test = domarfaktor(test, dom, k_bast)
    domarvar = []
    for familj, ls in linjer.items():
        p0, y, kl = punkter(test, familj, ls)
        p1, _, _ = punkter(test, familj, ls, f_test, f_test)
        domarvar.append(dict(familj=familj, p0=p0, p1=p1, y=y, kl=kl))
    p0 = np.concatenate([x["p0"] for x in domarvar]); p1 = np.concatenate([x["p1"] for x in domarvar])
    y = np.concatenate([x["y"] for x in domarvar])
    kl = np.concatenate([x["kl"] for x in domarvar])
    r = jamfor(p0, p1, y, kl)
    r.update(variant=131, familj="fb_kort (E0, E1)", statistik="kort", k=k_bast, prov_k=prov_k, testmatcher=int(len(test)),
             andel_med_domare=float(np.mean(f_test != 1.0)), grupper_ny=chansgrupper(p1, y),
             kalibrering_ok=kalibrering_ok(chansgrupper(p1, y)), mot="dagens modell")
    varianter.append(r)
    bh = EV.benjamini_hochberg(np.array([v["p_varde"] for v in varianter]), q=Q)
    for v, ok in zip(varianter, bh):
        v["bh"] = bool(ok)
        v["klarar_krav"] = bool(ok and v["ki"][0] > 0 and v["kalibrering_ok"])
    # 131 mot 129-versionen om korten godkändes (förregistrerat): räknas om med kalibreringen på båda sidor
    if any(v["variant"] == 129 and v["statistik"] == "kort" and v["klarar_krav"] for v in varianter):
        q0, q1 = [], []
        for x in domarvar:
            a_, b_ = kal[x["familj"]]
            godk = next(v["klarar_krav"] for v in varianter if v["variant"] == 129 and v["familj"] == x["familj"])
            q0.append(kalibrera(x["p0"], a_, b_) if godk else x["p0"])
            q1.append(kalibrera(x["p1"], a_, b_) if godk else x["p1"])
        r2 = jamfor(np.concatenate(q0), np.concatenate(q1), y, kl)
        v131 = varianter[-1]
        v131.update(mot="129-versionen", mot_129=r2,
                    klarar_krav=bool(v131["bh"] and r2["ki"][0] > 0 and kalibrering_ok(chansgrupper(np.concatenate(q1), y))))
    for v in varianter:
        for nyckel in ("grupper_gammal", "grupper_ny"):
            v.setdefault(nyckel, [])
    (ROOT / "data" / RESULTAT).write_text(json.dumps(dict(avsnitt="61", ligor=list(LIGOR), traningssasonger=list(TRAN),
                                                          testsasonger=list(TEST), varianter=varianter), ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    for v in varianter:
        print(f"{v['variant']} {v['familj']:22} ll {v['ll_gammal']:.5f} -> {v['ll_ny']:.5f} förbättring {v['forbattring']:+.5f} "
              f"[{v['ki'][0]:+.5f}; {v['ki'][1]:+.5f}] p={v['p_varde']:.4f} BH={v['bh']} kalib={v['kalibrering_ok']} "
              f"{'KLARAR' if v['klarar_krav'] else 'klarar inte'}"
              + (f"  a={v['a']:+.3f} b={v['b']:.3f}" if v["variant"] == 129 else f"  k={v['k']}"))
        if v["variant"] == 129:
            for s, x in v["per_sida"].items():
                print(f"      {s:5}: {x['punkter']} punkter, utfall över {x['utfall_over']:.3f}, gammal {x['gammal']:.3f}, ny {x['ny']:.3f}")
            for g in v["grupper_ny"]:
                if g["n"] >= MIN_GRUPP:
                    print(f"      {g['grupp']:8} n={g['n']:6} prognos {g['prognos']:.3f} utfall {g['utfall']:.3f}")
        if v.get("mot_129"):
            m = v["mot_129"]
            print(f"      mot 129: {m['forbattring']:+.5f} [{m['ki'][0]:+.5f}; {m['ki'][1]:+.5f}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


def variant_133(mapp: Path) -> dict:
    """133 (registrerad 2026-12-19 efter att 131 fallit på kalibreringen, före körningen): domarfaktorn från 131 (k=20)
    plus omkalibrering a + b · logit(p) per familj, båda skattade på träningen; mot dagens modell på E0/E1:s kortlinjer.
    Samma krav. Testsäsongerna har använts av 131, vilket räknas in i Benjamini–Hochberg."""
    hist = A.las_statistik(M.las_historik(mapp, ligor=LIGOR))
    valda = A.las_resultat(ROOT)["statistik"]
    from felodds.fotbollsfiler import matchbild_parametrar
    mbpar, _ = matchbild_parametrar(ROOT)
    w = matchtabell(hist, las_odds(mapp), "kort", valda, mbpar)
    w = w[w["liga"].isin(DOMARLIGOR)].reset_index(drop=True)
    dom = las_domare(mapp)
    tran, test = w[w["sasong"].isin(TRAN)].reset_index(drop=True), w[w["sasong"].isin(TEST)].reset_index(drop=True)
    f_tr, f_te = domarfaktor(tran, dom, 20), domarfaktor(test, dom, 20)
    P0, P1, Y, KL, kal = [], [], [], [], {}
    for familj, ls in godkanda_linjer("kort").items():
        p, y, _ = punkter(tran, familj, ls, f_tr, f_tr)
        a, b = skatta(p, y)
        kal[familj] = dict(a=a, b=b)
        p0, y, kl = punkter(test, familj, ls)
        p1, _, _ = punkter(test, familj, ls, f_te, f_te)
        P0.append(p0); P1.append(kalibrera(p1, a, b)); Y.append(y); KL.append(kl)
    p0, p1, y, kl = (np.concatenate(x) for x in (P0, P1, Y, KL))
    r = jamfor(p0, p1, y, kl)
    g = chansgrupper(p1, y)
    r.update(variant=133, familj="fb_kort (E0, E1)", k=20, kalibrering=kal, grupper_ny=g, kalibrering_ok=kalibrering_ok(g),
             testmatcher=int(len(test)))
    return r


if __name__ == "__main__" and "--133" in sys.argv:
    pass
