"""Matchbild och rikare matchdata i fotbollens antalsmodeller (plan avsnitt 51, varianterna 102–109).

A (matchbild): lagens väntade antal justeras med dominansen ur 1X2-oddsen och öppenheten ur över/under 2,5 mål, båda
Bet365 före matchen ur football-datas filer, utan marginal. Parametrarna skattas på 2015/16–2020/21, prövas 2021/22–.
B (rikare data): lagens andel farliga anfall ur apifootball.coms matchstatistik (tre ligor, 2021/22–). Skattas
2021/22–2023/24, prövas 2024/25–.

Mått: medel av log loss över statistikens godkända linjer, ny mot dagens modell, bootstrap per match. Krav enligt
förregistreringen: nedre gränsen över noll, Benjamini–Hochberg (FDR 0,20) över alla varianter i avsnittet, och
högst 2 procentenheters avvikelse per linje. Bara tidigare matcher används: oddsen är satta före avspark och
lagens andel farliga anfall räknas ur matcher före dagen.

  python3 scripts/fotboll_matchbild.py [mapp med football-data] [mapp med apifootball-historik]
"""
from __future__ import annotations

import gzip
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import nbinom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import antalsmodell as A  # noqa: E402
from felodds import evaluate as EV  # noqa: E402
from felodds import fotbollsmodell as M  # noqa: E402
from fotboll_antal import TEST, TRAN, _sf, _sf_total  # noqa: E402

LIGOR6 = ("E1", "SP1", "F1", "E0", "I1", "D1")
STAT_A = ("hornor", "skott", "sot", "kort")
STAT_B = ("hornor", "skott", "sot")
Q, MAX_AVV = 0.20, 0.02
B_TRAN, B_TEST = ("2122", "2223", "2324"), ("2425", "2526", "2627")
API_LIGOR = {"championship": "E1", "laliga": "SP1", "ligue1": "F1"}
HALV_DA, MIN_DA = 8.0, 4
RESULTAT = "fotboll_matchbild.json"


def _utan_marginal(*odds):
    inv = np.column_stack([1 / np.asarray(o, float) for o in odds])
    return inv / inv.sum(axis=1, keepdims=True)


def las_odds(mapp: Path) -> pd.DataFrame:
    """(liga, datum, home, away, d, o): dominans och öppenhet ur Bet365 före matchen, utan marginal."""
    delar = []
    for f in sorted(Path(mapp).glob("*_*.csv")):
        liga = f.stem.split("_")[0]
        if liga not in LIGOR6:
            continue
        x = pd.read_csv(f, encoding="latin-1", on_bad_lines="skip")
        x.columns = [c.lstrip("﻿").replace("ï»¿", "") for c in x.columns]
        over = x["B365>2.5"] if "B365>2.5" in x.columns else x.get("BbAv>2.5")
        under = x["B365<2.5"] if "B365<2.5" in x.columns else x.get("BbAv<2.5")
        if over is None or under is None or "B365H" not in x.columns:
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            datum = pd.to_datetime(x["Date"], dayfirst=True, errors="coerce")
        p = _utan_marginal(x["B365H"], x["B365D"], x["B365A"])
        po = _utan_marginal(over, under)[:, 0]
        delar.append(pd.DataFrame(dict(liga=liga, datum=datum, home=x["HomeTeam"], away=x["AwayTeam"],
                                       d=p[:, 0] - p[:, 2], o=po - 0.5)))
    o = pd.concat(delar, ignore_index=True).dropna()
    return o[np.isfinite(o["d"]) & np.isfinite(o["o"])].drop_duplicates(["liga", "datum", "home", "away"])


def _nll_justerad(par, w, x1, x2, med_o=True):
    """Negativ log-likelihood för båda lagens antal med justeringen exp(par · faktorer)."""
    bh, bb = par[0], par[1]
    g = par[2] if med_o else 0.0
    mh = w["mu_h"].to_numpy() * np.exp(bh * x1 + g * x2)
    ma = w["mu_a"].to_numpy() * np.exp(-bb * x1 + g * x2)
    k = w["k"].to_numpy()
    return -float(np.mean(np.concatenate([nbinom.logpmf(w["yh"], k, k / (k + mh)), nbinom.logpmf(w["ya"], k, k / (k + ma))])))


def _ll(p, y):
    p = np.clip(np.asarray(p, float), 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def jamfor(t: pd.DataFrame, mh_ny, ma_ny, linjer: dict) -> dict:
    """Log loss över godkända linjer, gammal mot ny modell, per match; och avvikelsen per linje för den nya."""
    fore, efter, kluster, per_linje = [], [], [], []
    m = np.arange(len(t))
    for familj, lista in linjer.items():
        for linje in lista:
            if familj.endswith("_lag"):
                y = (np.concatenate([t["yh"], t["ya"]]) > linje).astype(float)
                p0 = np.concatenate([_sf(t["mu_h"], t["k"], linje), _sf(t["mu_a"], t["k"], linje)])
                p1 = np.concatenate([_sf(mh_ny, t["k"], linje), _sf(ma_ny, t["k"], linje)])
                kl = np.concatenate([m, m])
            else:
                y = ((t["yh"] + t["ya"]).to_numpy() > linje).astype(float)
                p0 = _sf_total(t["mu_h"], t["mu_a"], t["k"], t["rho"], linje)
                p1 = _sf_total(mh_ny, ma_ny, t["k"], t["rho"], linje)
                kl = m
            fore.append(_ll(p0, y))
            efter.append(_ll(p1, y))
            kluster.append(kl)
            per_linje.append(dict(familj=familj, linje=linje, utfall=float(y.mean()), gammal=float(np.mean(p0)),
                                  ny=float(np.mean(p1)), avvikelse_ny=float(abs(np.mean(p1) - y.mean())),
                                  forbattring=float(np.mean(_ll(p0, y) - _ll(p1, y)))))
    if not fore:
        return dict(n=0)
    r = EV.paired_diff_test_cluster(np.concatenate(fore), np.concatenate(efter), np.concatenate(kluster))
    return dict(matcher=int(len(t)), forbattring=float(r["diff"]), ki=[float(r["ki_lag"]), float(r["ki_hog"])], p_varde=float(r["p"]),
                ll_gammal=float(np.concatenate(fore).mean()), ll_ny=float(np.concatenate(efter).mean()), linjer=per_linje)


def godkanda_linjer(stat: str) -> dict:
    """Statistikens godkända linjer i dag (båda listorna), per familj."""
    ut: dict = {}
    for extra in (False, True):
        for familj, linje in A.godkanda_linjer(ROOT, extra):
            if familj.startswith(f"fb_{stat}_"):
                ut.setdefault(familj, set()).add(float(linje))
    return {f: sorted(v) for f, v in ut.items()}


def del_a(hist: pd.DataFrame, odds: pd.DataFrame, valda: dict) -> list[dict]:
    ut = []
    for stat in STAT_A:
        h, pr = float(valda[stat]["halvering"]), float(valda[stat]["prior"])
        w = A.walk_forward(hist, stat, h, pr).dropna(subset=["yh", "ya"])
        w = w[w["n_fore"] >= A.MIN_MATCHER].merge(odds, on=["liga", "datum", "home", "away"], how="inner")
        tran, test = w[w["sasong"].isin(TRAN)], w[w["sasong"].isin(TEST)].reset_index(drop=True)
        fit = minimize(_nll_justerad, x0=[0.0, 0.0, 0.0], args=(tran, tran["d"].to_numpy(), tran["o"].to_numpy()), method="Nelder-Mead",
                       options=dict(xatol=1e-4, fatol=1e-7, maxiter=2000))
        bh, bb, g = (float(x) for x in fit.x)
        mh = test["mu_h"].to_numpy() * np.exp(bh * test["d"].to_numpy() + g * test["o"].to_numpy())
        ma = test["mu_a"].to_numpy() * np.exp(-bb * test["d"].to_numpy() + g * test["o"].to_numpy())
        r = jamfor(test, mh, ma, godkanda_linjer(stat))
        r.update(variant=f"matchbild_{stat}", del_="A", statistik=stat, parametrar=dict(beta_hemma=bh, beta_borta=bb, gamma=g),
                 traningsmatcher=int(len(tran)))
        ut.append(r)
    return ut


# ---------------------------------------------------------------- B: farliga anfall ur apifootball.com

def _stat(e: dict, typ: str):
    """Hela matchens värde för en statistiktyp (första förekomsten är hela matchen i apifootball.coms svar)."""
    for s in e.get("statistics") or []:
        if s.get("type") == typ:
            try:
                return float(str(s.get("home")).rstrip("%")), float(str(s.get("away")).rstrip("%"))
            except ValueError:
                return None
    return None


def las_api(mapp: Path, hist: pd.DataFrame) -> pd.DataFrame:
    """(liga, datum, home, away, da_h, da_a) med football-datas lagnamn: farliga anfall per lag i spelade matcher."""
    rader = []
    lag_per_liga = {liga: set(hist.loc[hist["liga"] == liga, "home"]) for liga in API_LIGOR.values()}
    for f in sorted(Path(mapp).glob("*_20*.json.gz")):
        liga = API_LIGOR.get(f.name.split("_")[0])
        if liga is None:
            continue
        for e in json.load(gzip.open(f)):
            da = _stat(e, "Dangerous Attacks")
            if not da or str(e.get("match_status")) != "Finished":
                continue
            h, a = M.fd_namn(str(e.get("match_hometeam_name")), lag_per_liga[liga]), M.fd_namn(str(e.get("match_awayteam_name")), lag_per_liga[liga])
            if h and a:
                rader.append(dict(liga=liga, datum=pd.Timestamp(e["match_date"]), home=h, away=a, da_h=da[0], da_a=da[1]))
    return pd.DataFrame(rader).drop_duplicates(["liga", "datum", "home", "away"])


def andel_farliga(api: pd.DataFrame) -> pd.DataFrame:
    """Varje lags tidsviktade andel farliga anfall FÖRE varje match (bara tidigare matcher)."""
    a = 0.5 ** (1 / HALV_DA)
    st: dict = {}
    ut = []
    for r in api.sort_values(["datum", "liga", "home"]).itertuples():
        def nu(lag):
            s = st.get((r.liga, lag))
            return (s[0] / s[1], s[2]) if s and s[1] > 0 else (np.nan, 0)
        (ah, nh), (aa, na) = nu(r.home), nu(r.away)
        ut.append(dict(liga=r.liga, datum=r.datum, home=r.home, away=r.away, dah=ah, daa=aa, n=min(nh, na)))
        tot = r.da_h + r.da_a
        if tot > 0:
            for lag, andel in ((r.home, r.da_h / tot), (r.away, r.da_a / tot)):
                s = st.setdefault((r.liga, lag), [0.0, 0.0, 0])
                s[0], s[1], s[2] = a * s[0] + andel, a * s[1] + 1.0, s[2] + 1
    return pd.DataFrame(ut)


def del_b(hist: pd.DataFrame, faktor: pd.DataFrame, valda: dict) -> list[dict]:
    ut = []
    for stat in STAT_B:
        h, pr = float(valda[stat]["halvering"]), float(valda[stat]["prior"])
        w = A.walk_forward(hist, stat, h, pr).dropna(subset=["yh", "ya"])
        w = w[w["n_fore"] >= A.MIN_MATCHER].merge(faktor, on=["liga", "datum", "home", "away"], how="inner")
        w = w[(w["n"] >= MIN_DA) & w["dah"].notna() & w["daa"].notna()]
        x = (w["dah"] - w["daa"]).to_numpy()
        w = w.assign(x=x)
        tran, test = w[w["sasong"].isin(B_TRAN)], w[w["sasong"].isin(B_TEST)].reset_index(drop=True)
        fit = minimize(lambda p: _nll_justerad([p[0], p[0]], tran, tran["x"].to_numpy(), 0.0, med_o=False), x0=[0.0],
                       method="Nelder-Mead", options=dict(xatol=1e-4, fatol=1e-7))
        dl = float(fit.x[0])
        mh, ma = test["mu_h"].to_numpy() * np.exp(dl * test["x"].to_numpy()), test["mu_a"].to_numpy() * np.exp(-dl * test["x"].to_numpy())
        r = jamfor(test, mh, ma, godkanda_linjer(stat))
        r.update(variant=f"farliga_anfall_{stat}", del_="B", statistik=stat, parametrar=dict(delta=dl), traningsmatcher=int(len(tran)))
        ut.append(r)
    return ut


def del_kombination(hist: pd.DataFrame, odds: pd.DataFrame, faktor: pd.DataFrame, valda: dict, a_res: list, b_res: list) -> list[dict]:
    """Variant 109: A och B tillsammans på B:s testsäsonger, mot dagens modell (förregistrerat) och mot A ensam (extra krav)."""
    ut = []
    par_a = {r["statistik"]: r["parametrar"] for r in a_res}
    par_b = {r["statistik"]: r["parametrar"] for r in b_res}
    for stat in STAT_B:
        h, pr = float(valda[stat]["halvering"]), float(valda[stat]["prior"])
        w = A.walk_forward(hist, stat, h, pr).dropna(subset=["yh", "ya"])
        w = w[w["n_fore"] >= A.MIN_MATCHER].merge(odds, on=["liga", "datum", "home", "away"], how="inner")
        w = w.merge(faktor, on=["liga", "datum", "home", "away"], how="inner")
        w = w[(w["n"] >= MIN_DA) & w["dah"].notna() & w["daa"].notna()]
        t = w[w["sasong"].isin(B_TEST)].reset_index(drop=True)
        pa, dl = par_a[stat], par_b[stat]["delta"]
        d, o, x = t["d"].to_numpy(), t["o"].to_numpy(), (t["dah"] - t["daa"]).to_numpy()
        mh_a = t["mu_h"].to_numpy() * np.exp(pa["beta_hemma"] * d + pa["gamma"] * o)
        ma_a = t["mu_a"].to_numpy() * np.exp(-pa["beta_borta"] * d + pa["gamma"] * o)
        mh, ma = mh_a * np.exp(dl * x), ma_a * np.exp(-dl * x)
        r = jamfor(t, mh, ma, godkanda_linjer(stat))
        mot_a = jamfor(t.assign(mu_h=mh_a, mu_a=ma_a), mh, ma, godkanda_linjer(stat))
        r.update(variant=f"kombination_{stat}", del_="A+B", statistik=stat, parametrar=dict(**pa, delta=dl),
                 mot_a=dict(forbattring=mot_a["forbattring"], ki=mot_a["ki"], p_varde=mot_a["p_varde"]))
        ut.append(r)
    return ut


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    argv = sys.argv[1:] if argv is None else argv
    fd = Path(argv[0]) if argv else ROOT / "data" / "fotboll_historik"
    api_mapp = Path(argv[1]) if len(argv) > 1 else ROOT / "data" / "fotboll_lineups"
    hist = A.las_statistik(M.las_historik(fd, ligor=LIGOR6))
    valda = A.las_resultat(ROOT)["statistik"]
    odds = las_odds(fd)
    res = del_a(hist, odds, valda)
    if api_mapp.exists() and any(api_mapp.glob("*.json.gz")):
        faktor = andel_farliga(las_api(api_mapp, hist))
        b = del_b(hist, faktor, valda)
        res += b
        res += del_kombination(hist, odds, faktor, valda, res[:len(STAT_A)], b)
    bh = EV.benjamini_hochberg(np.array([r["p_varde"] for r in res]), q=Q)
    for r, ok in zip(res, bh):
        linjer_ok = [x for x in r["linjer"] if x["avvikelse_ny"] <= MAX_AVV]
        r["bh"] = bool(ok)
        r["klarar_krav"] = bool(ok and r["ki"][0] > 0 and (r.get("mot_a") is None or r["mot_a"]["ki"][0] > 0))
        r["linjer_som_behalls"] = [[x["familj"], x["linje"]] for x in linjer_ok] if r["klarar_krav"] else []
    (ROOT / "data" / RESULTAT).write_text(json.dumps(dict(avsnitt="51", varianter=res), ensure_ascii=False, indent=1), encoding="utf-8")
    for r in res:
        print(f"{r['variant']:26} {r['matcher']:5} testmatcher, log loss {r['ll_gammal']:.4f} -> {r['ll_ny']:.4f}, förbättring "
              f"{r['forbattring']:+.5f} [{r['ki'][0]:+.5f}; {r['ki'][1]:+.5f}] p={r['p_varde']:.4f} "
              f"{'KLARAR KRAVEN' if r['klarar_krav'] else 'klarar inte kraven'}  {json.dumps(r['parametrar'])}")
        if r.get("mot_a"):
            m = r["mot_a"]
            print(f"    mot matchbilden ensam: {m['forbattring']:+.5f} [{m['ki'][0]:+.5f}; {m['ki'][1]:+.5f}] p={m['p_varde']:.4f}")
        for x in r["linjer"]:
            print(f"    {x['familj']:16} {x['linje']:4.1f}: utfall {x['utfall']:.3f}, gammal {x['gammal']:.3f}, ny {x['ny']:.3f}, "
                  f"förbättring {x['forbattring']:+.5f}{'' if x['avvikelse_ny'] <= MAX_AVV else '  (avvikelse för stor)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
