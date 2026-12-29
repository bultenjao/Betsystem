"""Översynen 2026-12-29 (plan avsnitt 70, varianterna 166–169): matchbild och vila i antalsmodellerna, på matcher utan odds.

  python3 scripts/oversyn_modeller.py nhl                        166–167 (kräver scripts/hamta_nhl.py)
  python3 scripts/oversyn_modeller.py fotboll <historik>         168–169
  python3 scripts/oversyn_modeller.py dom                        BH över alla och raden KLARAR/klarar inte
"""
from __future__ import annotations

import json
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import nbinom

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from felodds import antalsmodell as A  # noqa: E402
from felodds import evaluate as EV  # noqa: E402
from felodds import skottmodell as S  # noqa: E402
from kalibrering_fotboll import chansgrupper, kalibrera, kalibrering_ok  # noqa: E402
from kalibrering_fotboll import skatta as kal_skatta  # noqa: E402

UT = Path(os.environ.get("OVERSYN_UT") or ROOT / "data" / "oversyn_modeller.json")


def spara(nyckel: str, v) -> None:          # kör delarna i egna filer via OVERSYN_UT om de körs samtidigt
    alla = json.loads(UT.read_text(encoding="utf-8")) if UT.exists() else {}
    alla[nyckel] = v
    UT.write_text(json.dumps(alla, ensure_ascii=False, indent=1), encoding="utf-8")


def _ll(p, y):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def _sf(mu, k, linje):
    return nbinom.sf(np.floor(linje), k, k / (k + mu))


def _sf_total(mh, ma, k, rho, linje):
    vh, va = mh + mh ** 2 / k, ma + ma ** 2 / k
    mu, var = mh + ma, vh + va + 2 * rho * np.sqrt(vh * va)
    kt = mu ** 2 / (np.maximum(var, mu * 1.0001) - mu)
    return nbinom.sf(np.floor(linje), kt, kt / (kt + mu))


def punkter(t, mh, ma, linjer: dict, k="k", rho="rho"):
    m, P, Y, K = np.arange(len(t)), [], [], []
    for fam, ll in linjer.items():
        for linje in ll:
            if fam.endswith("lag"):
                P.append(np.concatenate([_sf(mh, t[k].to_numpy(), linje), _sf(ma, t[k].to_numpy(), linje)]))
                Y.append(np.concatenate([t["yh"], t["ya"]]) > linje)
                K.append(np.concatenate([m, m]))
            else:
                P.append(_sf_total(mh, ma, t[k].to_numpy(), t[rho].to_numpy(), linje))
                Y.append((t["yh"] + t["ya"]).to_numpy() > linje)
                K.append(m)
    return np.concatenate(P), np.concatenate(Y).astype(float), np.concatenate(K)


def jamfor(t, gammal, ny, linjer, nya_kol=("k", "rho")) -> dict:
    p0, y, kl = punkter(t, *gammal, linjer)
    p1, _, _ = punkter(t, *ny, linjer, *nya_kol)
    r = EV.paired_diff_test_cluster(_ll(p0, y), _ll(p1, y), kl)
    g = chansgrupper(p1, y)
    return dict(matcher=int(len(t)), forbattring=float(r["diff"]), ki=[float(r["ki_lag"]), float(r["ki_hog"])], p_varde=float(r["p"]),
                ll_gammal=float(_ll(p0, y).mean()), kalibrering_ok=bool(kalibrering_ok(g)),
                avvikelser=[[x["grupp"], x["n"], round(x["prognos"], 3), round(x["utfall"], 3)] for x in g])


def skatta(t, Xh, Xa, mu=("mu_h", "mu_a")) -> np.ndarray:
    """Parametrar b i mu · exp(X·b), samma b för båda lagen (Xh, Xa ger varje lags faktorer)."""
    k, m0, m1 = t["k"].to_numpy(), t[mu[0]].to_numpy(), t[mu[1]].to_numpy()

    def f(b):
        mh, ma = m0 * np.exp(Xh @ b), m1 * np.exp(Xa @ b)
        return -float(np.mean(np.concatenate([nbinom.logpmf(t["yh"], k, k / (k + mh)), nbinom.logpmf(t["ya"], k, k / (k + ma))])))
    return minimize(f, np.zeros(Xh.shape[1]), method="Nelder-Mead", options=dict(xatol=1e-4, fatol=1e-8, maxiter=3000)).x


def vila(t: pd.DataFrame, grupp=lambda r: "") -> tuple[np.ndarray, np.ndarray]:
    """Dygn sedan lagets förra match i underlaget (99 om okänt), hemma och borta. t sorterad på datum."""
    forra, h, a = {}, [], []
    for r in t.itertuples():
        d = pd.Timestamp(r.date).normalize()
        for lag, ut in ((r.home, h), (r.away, a)):
            f = forra.get((grupp(r), lag))
            ut.append((d - f).days if f is not None else 99)
        forra[(grupp(r), r.home)] = forra[(grupp(r), r.away)] = d
    return np.array(h), np.array(a)


def elo(t: pd.DataFrame, k=6.0, hemma=35.0) -> np.ndarray:
    """Hemmalagets vinstchans före matchen ur en enkel Elo på målen (bara tidigare matcher; reglerad mot 1500 per säsong)."""
    R, sas, ut = {}, None, []
    for r in t.itertuples():
        s = pd.Timestamp(r.date)
        s = s.year if s.month >= 8 else s.year - 1
        if s != sas:
            R, sas = {x: 1500 + (v - 1500) * .7 for x, v in R.items()}, s
        rh, ra = R.get(r.home, 1500.0), R.get(r.away, 1500.0)
        p = 1 / (1 + 10 ** (-(rh + hemma - ra) / 400))
        ut.append(p)
        y = float(r.home_goals > r.away_goals)
        steg = k * np.log1p(abs(r.home_goals - r.away_goals)) * 1.4 * (y - p)
        R[r.home], R[r.away] = rh + steg, ra - steg
    return np.array(ut)


def nhl() -> None:
    from backtest_nhl import load_games
    from felodds.moneypuck import attach
    g = attach(load_games(), ROOT / "data" / "raw").dropna(subset=["hsog", "asog"]).sort_values("date").reset_index(drop=True)
    w = S.walk_forward(g)
    g = w[["date", "home", "away"]].merge(g, on=["date", "home", "away"], how="left", validate="1:1")
    malh = "home_goals" if "home_goals" in g else "hg"
    g = g.rename(columns={malh: "home_goals", "ag" if malh == "hg" else "away_goals": "away_goals"})
    w["yh"], w["ya"] = w["hsog"], w["asog"]
    w["pv"] = elo(g)
    vh, va = vila(g)
    w["bh"], w["ba"] = (vh <= 1).astype(float), (va <= 1).astype(float)
    w = w[w["n_fore"] >= S.MIN_MATCHER]
    tr, te = (w[w["date"] < "2025-10-01"].reset_index(drop=True), w[w["date"] >= "2025-10-01"].reset_index(drop=True))
    linjer = {"lag": list(S.LINJER_LAG), "total": [x for x in S.LINJER_TOTAL if x not in (51.5, 54.5)]}

    def X(t, v):
        if v == 166:
            return (t["pv"].to_numpy() - .5)[:, None], (.5 - t["pv"].to_numpy())[:, None]
        b, c = t["bh"].to_numpy(), t["ba"].to_numpy()
        return np.column_stack([b, c]), np.column_stack([c, b])          # (egen vila, motståndarens)
    for v in (166, 167):
        b = skatta(tr, *X(tr, v))
        xh, xa = X(te, v)
        r = jamfor(te, (te["mu_h"].to_numpy(), te["mu_a"].to_numpy()), (te["mu_h"].to_numpy() * np.exp(xh @ b), te["mu_a"].to_numpy() * np.exp(xa @ b)), linjer)
        r.update(variant=v, namn="NHL skott", b=[float(x) for x in b], traning=int(len(tr)))
        spara(f"{v}", r)
        print(v, b, {k: r[k] for k in ("matcher", "forbattring", "ki", "p_varde", "kalibrering_ok")})


def fotboll(mapp: Path, stat: str) -> None:
    from felodds import fotbollsfiler as FF
    from felodds import fotbollsmodell as M
    from fotboll_antal import TEST, TRAN
    from fotboll_matchbild import godkanda_linjer, las_odds
    hist = A.las_statistik(M.las_historik(mapp, ligor=[x for x in FF.ALLA_LIGOR if x not in FF.BORTTAGNA]))       # utan Serie A (rättelsen i avsnitt 70)
    odds = las_odds(mapp)
    mbp = {r["statistik"]: r["parametrar"] for r in json.loads((ROOT / "data" / "fotboll_matchbild.json").read_text())["varianter"]
           if r.get("del_") == "A"}
    valda = json.loads((ROOT / "data" / "fotboll_antal.json").read_text())["statistik"]
    v4 = A.las_resultat_v4(ROOT).get("statistik") or {}
    par = valda.get(stat) or v4[f"{stat}_bas"]
    h, pr = float(par["halvering"]), float(par["prior"])

    def bygg(halv):
        A.LIGA_HALVERING = halv
        w = A.walk_forward(hist, stat, h, pr).dropna(subset=["yh", "ya"])
        w["date"] = w["datum"]
        w = w.sort_values(["datum", "liga", "home"])
        a, b = vila(w, lambda r: r.liga)
        w["kh"], w["ka"] = (a <= 3).astype(float), (b <= 3).astype(float)
        w = w[w["n_fore"] >= A.MIN_MATCHER].merge(odds, on=["liga", "datum", "home", "away"], how="inner")
        q = mbp.get(stat, dict(beta_hemma=0.0, beta_borta=0.0, gamma=0.0))
        w["mh"] = w["mu_h"] * np.exp(q["beta_hemma"] * w["d"] + q["gamma"] * w["o"])
        w["ma"] = w["mu_a"] * np.exp(-q["beta_borta"] * w["d"] + q["gamma"] * w["o"])
        return w
    w = bygg(400.0)
    tr, te = w[w["sasong"].isin(TRAN)].reset_index(drop=True), w[w["sasong"].isin(TEST)].reset_index(drop=True)
    linjer = godkanda_linjer(stat)
    X = lambda t: (np.column_stack([t["kh"], t["ka"]]), np.column_stack([t["ka"], t["kh"]]))      # noqa: E731
    b = skatta(tr, *X(tr), mu=("mh", "ma"))
    xh, xa = X(te)
    mh, ma = te["mh"].to_numpy(), te["ma"].to_numpy()
    r = jamfor(te, (mh, ma), (mh * np.exp(xh @ b), ma * np.exp(xa @ b)), linjer)
    r.update(variant=168, namn=stat, b=[float(x) for x in b], traning=int(len(tr)), andel_kort_vila=float(te["kh"].mean()))
    spara(f"168 {stat}", r)
    print(168, stat, b, {k: r[k] for k in ("matcher", "forbattring", "ki", "p_varde", "kalibrering_ok")})
    from scipy.stats import nbinom as nb

    def nll(t):
        k = t["k"].to_numpy()
        return -float(np.mean(np.concatenate([nb.logpmf(t["yh"], k, k / (k + t["mh"])), nb.logpmf(t["ya"], k, k / (k + t["ma"]))])))
    kand = {400.0: (nll(tr), w)}
    for hv in (100.0, 200.0):
        w2 = bygg(hv)
        kand[hv] = (nll(w2[w2["sasong"].isin(TRAN)]), w2)
    basta = min((x for x in kand if x != 400.0), key=lambda x: kand[x][0])
    t2 = kand[basta][1]
    t2 = t2[t2["sasong"].isin(TEST)].reset_index(drop=True)
    assert (t2["home"].to_numpy() == te["home"].to_numpy()).all()
    te["k2"], te["rho2"] = t2["k"], t2["rho"]
    r = jamfor(te, (mh, ma), (t2["mh"].to_numpy(), t2["ma"].to_numpy()), linjer, ("k2", "rho2"))
    r.update(variant=169, namn=stat, halvering=basta, traning_nll={str(x): v[0] for x, v in kand.items()})
    spara(f"169 {stat}", r)
    if stat in ("skott", "sot", "raddn"):
        from felodds.kalibrering import FOTBOLL
        w3 = kand[basta][1]
        t3 = w3[w3["sasong"].isin(TRAN)].reset_index(drop=True)
        P0, P1, Y, K, ab = [], [], [], [], {}
        for fam, ll in linjer.items():
            pt, yt, _ = punkter(t3, t3["mh"].to_numpy(), t3["ma"].to_numpy(), {fam: ll})
            a, b1 = kal_skatta(pt, yt)
            ab[fam] = [float(a), float(b1)]
            p0, y, kl = punkter(te, mh, ma, {fam: ll})
            p1, _, _ = punkter(t2, t2["mh"].to_numpy(), t2["ma"].to_numpy(), {fam: ll})
            P0.append(kalibrera(p0, *FOTBOLL[fam]) if fam in FOTBOLL else p0)      # dagens skarpa modell
            P1.append(kalibrera(p1, a, b1))
            Y.append(y)
            K.append(kl)
        P0, P1, Y, K = (np.concatenate(z) for z in (P0, P1, Y, K))
        q = EV.paired_diff_test_cluster(_ll(P0, Y), _ll(P1, Y), K)
        g = chansgrupper(P1, Y)
        r2 = dict(variant=170, namn=stat, halvering=basta, ab=ab, matcher=int(len(te)), forbattring=float(q["diff"]), ki=[float(q["ki_lag"]), float(q["ki_hog"])],
                  p_varde=float(q["p"]), kalibrering_ok=bool(kalibrering_ok(g)), kalibrering_ok_gammal=bool(kalibrering_ok(chansgrupper(P0, Y))),
                  avvikelser=[[x["grupp"], x["n"], round(x["prognos"], 3), round(x["utfall"], 3)] for x in g],
                  avvikelser_gammal=[[x["grupp"], x["n"], round(x["prognos"], 3), round(x["utfall"], 3)] for x in chansgrupper(P0, Y)])
        spara(f"170 {stat}", r2)
        print(170, stat, ab, {k: r2[k] for k in ("forbattring", "ki", "kalibrering_ok", "kalibrering_ok_gammal")})
        for s_ in TEST:
            m = np.flatnonzero((te["sasong"] == s_).to_numpy())
            i = np.isin(K, m)          # bara den säsongens matcher
            print("  ", s_, round(float((_ll(P0, Y) - _ll(P1, Y))[i].mean()), 5))
        nu = te["sasong"] == "2627"
        for namn, t in (("nu", te), ("ny", t2)):
            print("   2026/27", namn, "väntat", round(float((t["mh"] + t["ma"])[nu.to_numpy()].mean()), 2), "utfall", round(float((te["yh"] + te["ya"])[nu].mean()), 2))
    print(169, stat, basta, {k: r[k] for k in ("matcher", "forbattring", "ki", "p_varde", "kalibrering_ok")})


def nhl_niva() -> None:
    """171 ovanpå 167 (som gäller i båda leden)."""
    from felodds import kalibrering as KAL
    from felodds.moneypuck import attach
    from matchdag import load_current_games
    g = attach(load_current_games(), ROOT / "data" / "raw").dropna(subset=["hsog", "asog"])
    w0, w1 = S.walk_forward(g), S.walk_forward(g, norm=True)
    vh, va = vila(w0)
    b, c = KAL.NHL_BACK2BACK
    for w in (w0, w1):
        w["yh"], w["ya"] = w["hsog"], w["asog"]
        w["mh"], w["ma"] = w["mu_h"] * np.exp(b * (vh <= 1) + c * (va <= 1)), w["mu_a"] * np.exp(b * (va <= 1) + c * (vh <= 1))
    m = (w0["date"] >= "2025-10-01").to_numpy() & (w0["n_fore"] >= S.MIN_MATCHER).to_numpy()
    a, d = w0[m].reset_index(drop=True), w1[m].reset_index(drop=True)
    a["k2"], a["rho2"] = d["k"], d["rho"]
    linjer = {"lag": list(S.LINJER_LAG), "total": [x for x in S.LINJER_TOTAL if x not in (51.5, 54.5)]}
    r = jamfor(a, (a["mh"].to_numpy(), a["ma"].to_numpy()), (d["mh"].to_numpy(), d["ma"].to_numpy()), linjer, ("k2", "rho2"))
    r.update(variant=171, namn="NHL skott")
    for namn, x in (("nu", a), ("ny", d)):
        s = pd.to_datetime(x["date"]) >= "2026-09-01"
        r["avvikelse_" + namn] = {n: round(float((x["yh"] + x["ya"] - x["mh"] - x["ma"])[q].mean()), 2) for n, q in (("2025/26", ~s), ("2026/27", s))}
    spara("171", r)
    print(171, {k: v for k, v in r.items() if k != "avvikelser"}, r["avvikelser"])


def fotboll_niva(mapp: Path, stat: str) -> None:
    """172 ovanpå dagens modell (hörnor, kort) eller 170 (skott, skott på mål, räddningar)."""
    from felodds import fotbollsfiler as FF
    from felodds import fotbollsmodell as M
    from felodds import kalibrering as KAL
    from fotboll_antal import TEST, TRAN
    from fotboll_matchbild import godkanda_linjer, las_odds
    hist = A.las_statistik(M.las_historik(mapp, ligor=[x for x in FF.ALLA_LIGOR if x not in FF.BORTTAGNA]))
    odds = las_odds(mapp)
    q = {r["statistik"]: r["parametrar"] for r in json.loads((ROOT / "data" / "fotboll_matchbild.json").read_text())["varianter"]
         if r.get("del_") == "A"}.get(stat, dict(beta_hemma=0.0, beta_borta=0.0, gamma=0.0))
    par = json.loads((ROOT / "data" / "fotboll_antal.json").read_text())["statistik"].get(stat) or A.las_resultat_v4(ROOT)["statistik"][f"{stat}_bas"]
    A.LIGA_HALVERING = KAL.LIGA_HALV5.get(stat, 400.0)

    def bygg(norm):
        w = A.walk_forward(hist, stat, float(par["halvering"]), float(par["prior"]), norm).dropna(subset=["yh", "ya"])
        w = w[w["n_fore"] >= A.MIN_MATCHER].merge(odds, on=["liga", "datum", "home", "away"], how="inner")
        w["mh"] = w["mu_h"] * np.exp(q["beta_hemma"] * w["d"] + q["gamma"] * w["o"])
        w["ma"] = w["mu_a"] * np.exp(-q["beta_borta"] * w["d"] + q["gamma"] * w["o"])
        return w
    gam, ny, linjer = bygg(False), bygg(True), godkanda_linjer(stat)
    P0, P1, Y, K, ab, m = [], [], [], [], {}, gam["sasong"].isin(TEST).to_numpy()
    t = ny["sasong"].isin(TRAN).to_numpy()
    te0, te1, tr1 = gam[m].reset_index(drop=True), ny[m].reset_index(drop=True), ny[t].reset_index(drop=True)
    for fam, ll in linjer.items():
        p0, y, kl = punkter(te0, te0["mh"].to_numpy(), te0["ma"].to_numpy(), {fam: ll})
        p1, _, _ = punkter(te1, te1["mh"].to_numpy(), te1["ma"].to_numpy(), {fam: ll})
        gab = KAL.FOTBOLL5.get(fam) or KAL.FOTBOLL.get(fam)
        if gab:            # familjer som redan har en omkalibrering får en ny ur träningssäsongerna
            pt, yt, _ = punkter(tr1, tr1["mh"].to_numpy(), tr1["ma"].to_numpy(), {fam: ll})
            ab[fam] = [float(x) for x in kal_skatta(pt, yt)]
            p0, p1 = kalibrera(p0, *gab), kalibrera(p1, *ab[fam])
        P0.append(p0)
        P1.append(p1)
        Y.append(y)
        K.append(kl)
    P0, P1, Y, K = (np.concatenate(z) for z in (P0, P1, Y, K))
    d = EV.paired_diff_test_cluster(_ll(P0, Y), _ll(P1, Y), K)
    g = chansgrupper(P1, Y)
    r = dict(variant=172, namn=stat, ab=ab, matcher=int(len(te0)), forbattring=float(d["diff"]), ki=[float(d["ki_lag"]), float(d["ki_hog"])],
             p_varde=float(d["p"]), kalibrering_ok=bool(kalibrering_ok(g)), kalibrering_ok_gammal=bool(kalibrering_ok(chansgrupper(P0, Y))),
             per_sasong={s: round(float((_ll(P0, Y) - _ll(P1, Y))[np.isin(K, np.flatnonzero((te0["sasong"] == s).to_numpy()))].mean()), 5) for s in TEST},
             avvikelse_2627={n: round(float((x["yh"] + x["ya"] - x["mh"] - x["ma"])[x["sasong"] == "2627"].mean()), 2) for n, x in (("nu", te0), ("ny", te1))})
    spara(f"172 {stat}", r)
    print(172, r)


def dom() -> None:
    alla = json.loads(UT.read_text(encoding="utf-8"))
    ok = EV.benjamini_hochberg(np.array([v["p_varde"] for v in alla.values()]), q=.20)
    for (n, v), o in zip(alla.items(), ok):
        v["bh"], v["klarar_krav"] = bool(o), bool(o and v["ki"][0] > 0 and v["kalibrering_ok"])
        print(f"{n:12} {v['forbattring']:+.5f} [{v['ki'][0]:+.5f}; {v['ki'][1]:+.5f}] kalibrering {v['kalibrering_ok']} "
              f"{'KLARAR' if v['klarar_krav'] else 'klarar inte'}")
    UT.write_text(json.dumps(alla, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    {"nhl": nhl, "fotboll": lambda: fotboll(Path(sys.argv[2]), sys.argv[3]), "dom": dom, "nhl_niva": nhl_niva,
     "fotboll_niva": lambda: fotboll_niva(Path(sys.argv[2]), sys.argv[3])}[sys.argv[1]]()
