"""Modellen mot Unibets eget pris på alla linjer i provperiodens filer (plan avsnitt 63, varianterna 137–142).

Förregistrerat 2026-12-19 innan något räknats. Underlag: alla uppladdade Unibet-filer 2–19 december (grenen data och
säkerhetskopiorna, utpackade i en mapp med data/odds och data/odds_fotboll), bara tvåsidiga linjer, Unibets pris utan
marginal. Modellens chans ur samma walk-forward-räkning som valideringen (bara tidigare matcher).

  python3 scripts/hamta_nhl.py --forny
  python3 scripts/marknadsprov.py <mapp med data/odds*> <fotboll_historik>
"""
from __future__ import annotations

import json
import sys
import warnings
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import evaluate as EV  # noqa: E402
from felodds import kalibrering as KAL  # noqa: E402
from kalibrering_fotboll import _ll, _logit, jamfor  # noqa: E402

RESULTAT = "marknadsprov.json"
Q = 0.20
MIN_GRUPP, MAX_AVV = 200, 0.03
FRAN = "2026-12-02"
ENSIDIGA = False        # True: ta även med marknader som bara har över (pu blir tom), för avsnitt 67
GRUPPER = {137: "NHL lagets och matchens skott", 138: "NHL spelarens skott", 139: "NHL spelarens poäng och assist",
           140: "fotboll hörnor", 141: "fotboll kort", 142: "fotboll skott och skott på mål"}


def senaste_filer(mapp: Path, sport: str) -> list[Path]:
    """En fil per match: den senast uppladdade (senaste mappen)."""
    ut = {}
    for f in sorted(Path(mapp).glob(f"data/{sport}/*/*.json")):
        ut[f.stem] = f
    return list(ut.values())


def utan_marginal(o_over: float, o_under: float) -> float:
    a, b = 1 / o_over, 1 / o_under
    return a / (a + b)


# ------------------------------------------------------------------ NHL

def nhl_punkter(mapp: Path) -> pd.DataFrame:
    from backtest_nhl import TEAMS
    from felodds import skottmodell as S
    from felodds.ingest import nhl_stats_games, read_kambi
    from felodds.livemodel import FULLNAME_TO_ABBR
    from felodds.moneypuck import attach
    from felodds.spelarlogg import MARKETS, calibrate, calibrate_overdispersion, match_names_tva_lag, model_probs
    from kalibrering_fotboll import kalibrera
    from kalibrering_v3 import pp_andel
    from spelare_nhl import MIN_PRIOR, TEST_START, load

    raw = ROOT / "data" / "raw"
    rows = []
    for s in ("20242025", "20252026", "20262027"):
        rows += [r for r in json.loads((raw / f"nhl_games_{s}.json").read_text())
                 if r.get("gameType") == 2 and r.get("gameStateId") == 7]
    g = nhl_stats_games(rows, [{"id": k, "triCode": v} for k, v in TEAMS.items()]).dropna(subset=["home", "away"])
    g = attach(g, raw).dropna(subset=["hsog", "asog"])
    w = S.walk_forward(g).merge(g[["date", "home", "away", "game_id"]], on=["date", "home", "away"], how="left")
    w["date"] = pd.to_datetime(w["date"]).dt.strftime("%Y-%m-%d")
    wi = {(r.date, r.home, r.away): r for r in w.itertuples()}

    L = load(raw)
    L["x"] = pp_andel(L, raw)
    tr = L[L["date"] < TEST_START]
    params = calibrate_overdispersion(tr[tr["n_prior"] >= MIN_PRIOR], calibrate(tr))
    T = L[(L["date"] >= pd.Timestamp(FRAN)) & (L["n_prior"] >= MIN_PRIOR)].reset_index(drop=True)
    P = model_probs(T, params)
    T["datum"] = T["date"].dt.strftime("%Y-%m-%d")
    hist_sp = {k: x.sort_values("date") for k, x in L.groupby("playerId" if "playerId" in L else "namn")}
    pid = "playerId" if "playerId" in L else "namn"
    lagsk = pd.concat([w[["date", "home", "hsog"]].set_axis(["date", "lag", "s"], axis=1),
                       w[["date", "away", "asog"]].set_axis(["date", "lag", "s"], axis=1)]).sort_values("date")
    lagsk = {k: x for k, x in lagsk.groupby("lag")}
    totsk = pd.concat([w.assign(lag=w["home"]), w.assign(lag=w["away"])]).sort_values("date")
    totsk = {k: x.assign(s=x["hsog"] + x["asog"]) for k, x in totsk.groupby("lag")}

    def over10(x, linje, dat):            # (antal över linjen, antal matcher) i de 10 senaste före dagen
        v = x.loc[x["date"] < dat, "s"].tail(10)
        return int((v > linje).sum()), len(v)

    ut = []
    for f in senaste_filer(mapp, "odds"):
        d = read_kambi(f)
        if d.empty:
            continue
        start = pd.Timestamp(d["start"].iloc[0])
        datum = (start - pd.Timedelta(hours=6)).strftime("%Y-%m-%d")       # NHL:s speldag (Nordamerika)
        if datum < FRAN:
            continue
        hem, bor = FULLNAME_TO_ABBR.get(d["home"].iloc[0]), FULLNAME_TO_ABBR.get(d["away"].iloc[0])
        mid = f"nhl{d['event_id'].iloc[0]}"
        # lagets och matchens skott
        r = wi.get((datum, hem, bor))
        sk = d[d["kriterium_en"].str.match(r"^Total Shots on Goal( by .+)? - Including Overtime$")]
        for oid, x in sk.groupby("offer_id"):
            if r is None or set(x["utfallstyp"]) != {"OT_OVER", "OT_UNDER"} or len(x) != 2:
                continue
            linje = float(x["linje"].iloc[0])
            ov, un = (float(x.loc[x["utfallstyp"] == t, "odds"].iloc[0]) for t in ("OT_OVER", "OT_UNDER"))
            krit = x["kriterium_en"].iloc[0]
            if " by " in krit:
                lag = FULLNAME_TO_ABBR.get(krit.split(" by ", 1)[1].rsplit(" - ", 1)[0].strip())
                if lag not in (hem, bor):
                    continue
                mu, y = (r.mu_h, r.hsog) if lag == hem else (r.mu_a, r.asog)
                pm, fam = S.p_over(mu, r.k, linje), "nhl_skott_lag"
                ov10, n10 = over10(lagsk[lag], linje, datum)
            else:
                pm, y, fam = S.p_over_total(r.mu_h, r.mu_a, r.k, r.rho, linje), r.hsog + r.asog, "nhl_skott_total"
                (o1, n1), (o2, n2) = over10(totsk[hem], linje, datum), over10(totsk[bor], linje, datum)
                ov10, n10 = o1 + o2, n1 + n2
            ut.append(dict(grupp=137, familj=fam, dag=datum, match=mid, linje=linje, pm=pm, pu=utan_marginal(ov, un),
                           o_over=ov, o_under=un, y=float(y > linje), ov10=ov10, n10=n10, vem=krit))
        # spelarna
        sp = d[d["deltagare"].astype(str).str.len() > 0]
        sp = sp[sp["kriterium_en"].str.match(r"^(Player's shots on goal|Player to score at least \d points|"
                                             r"Player to record at least \d assists) - Including Overtime$")]
        if sp.empty:
            continue
        dag = T[(T["datum"] == datum) & (T["team"].isin([hem, bor]))]
        if dag.empty:
            continue
        namn = match_names_tva_lag(sp["deltagare"].unique(), dag.loc[dag["team"] == hem, "namn"].unique(),
                                   dag.loc[dag["team"] == bor, "namn"].unique())
        for oid, x in sp.groupby("offer_id"):
            typer = set(x["utfallstyp"])
            if len(x) != 2 or typer not in ({"OT_OVER", "OT_UNDER"}, {"OT_YES", "OT_NO"}):
                continue
            ja_t = "OT_OVER" if "OT_OVER" in typer else "OT_YES"
            nej_t = "OT_UNDER" if ja_t == "OT_OVER" else "OT_NO"
            krit, linje = x["kriterium_en"].iloc[0], float(x["linje"].iloc[0])
            fam = "player_shots" if "shots" in krit else "player_points" if "points" in krit else "player_assists"
            nyckel = (fam, linje if fam == "player_shots" else int(linje))
            if nyckel not in MARKETS or x["deltagare"].iloc[0] not in namn:
                continue
            mp = namn[x["deltagare"].iloc[0]][1]
            rad = dag[dag["namn"] == mp]
            if len(rad) != 1:
                continue
            i = rad.index[0]
            pm = float(P.loc[i, nyckel])
            if fam == "player_shots":       # som live (version 3)
                pm = KAL.kalibrera3(pm, float(T.loc[i, "x"]), KAL.PP_SKOTT)
            st, k = MARKETS[nyckel]
            hx = hist_sp[T.loc[i, pid]]
            hx = hx.loc[hx["date"] < T.loc[i, "date"], st].tail(10)
            ja, nej = (float(x.loc[x["utfallstyp"] == t, "odds"].iloc[0]) for t in (ja_t, nej_t))
            ut.append(dict(grupp=138 if fam == "player_shots" else 139, familj=fam, dag=datum, match=mid, linje=linje, pm=pm,
                           pu=utan_marginal(ja, nej), o_over=ja, o_under=nej, y=float(T.loc[i, st] >= k), ov10=int((hx >= k).sum()), n10=len(hx), vem=mp))
    return pd.DataFrame(ut)


# ------------------------------------------------------------------ fotboll

def fotboll_punkter(mapp: Path, historik: Path) -> pd.DataFrame:
    from felodds import antalsmodell as A
    from felodds import fotbollsfiler as FF
    from felodds import fotbollsmodell as M
    KAL.GAMLA = frozenset()          # dagens modell (version 2) för alla matcher; domaren ingår inte (ingen fixtures-fil bakåt)
    hist = M.las_historik(historik, ligor=FF.ALLA_LIGOR)
    stat = A.las_statistik(hist)
    stat["dag"] = pd.to_datetime(stat["datum"]).dt.strftime("%Y-%m-%d")
    utfall = {(r.liga, r.dag, r.home, r.away): r for r in stat.itertuples()}
    modeller = {}
    ut = []
    for f in senaste_filer(mapp, "odds_fotboll"):
        fil = FF.las_fil(f)
        if fil is None or fil["cup"]:
            continue
        dag = FF.svensk_dag(FF._tid(fil["start"]))
        if dag < FRAN:
            continue
        if dag not in modeller:
            modeller[dag] = FF.Modeller(ROOT, hist[pd.to_datetime(hist["datum"]) < pd.Timestamp(dag)])
        bets, _ = FF.granska(fil, modeller[dag])
        par = defaultdict(dict)
        for b in bets:
            m = b.meta
            if m["familj"] == "fb_mal_btts" or m["stat"] == "mal":
                continue
            par[m["offer_id"]][m["utfallstyp"]] = b
        for oid, x in par.items():
            if "OT_OVER" not in x or (set(x) != {"OT_OVER", "OT_UNDER"} and not ENSIDIGA):
                continue
            m = x["OT_OVER"].meta
            r = utfall.get((m["liga"], dag, m["home"], m["away"]))
            if r is None:
                continue
            kh, ka = A.STATISTIK[m["stat"]]
            yh, ya = getattr(r, kh), getattr(r, ka)
            if pd.isna(yh) or pd.isna(ya):
                continue
            v = yh + ya if m["sida"] is None else yh if m["sida"] == "home" else ya
            un = x["OT_UNDER"].odds if "OT_UNDER" in x else np.nan
            t10 = m.get("traff") or [0, 0]
            grupp = 140 if m["stat"] == "hornor" else 141 if m["stat"] == "kort" else 142
            ut.append(dict(grupp=grupp, familj=m["familj"], liga=m["liga"], dag=dag, match=f"fb{fil['id']}",
                           linje=m["marknadslinje"], pm=x["OT_OVER"].p, pu=utan_marginal(x["OT_OVER"].odds, un),
                           ov10=t10[0], n10=t10[1], vem=str(m["sida"]), o_over=x["OT_OVER"].odds, o_under=un, y=float(v > m["marknadslinje"])))
    return pd.DataFrame(ut)


# ------------------------------------------------------------------ prövning

def _fit(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    f = lambda v: float(np.mean(_ll(1 / (1 + np.exp(-(X @ v))), y)))
    x0 = np.zeros(X.shape[1])
    x0[1:] = 1.0 / max(X.shape[1] - 1, 1)
    return minimize(f, x0=x0, method="Nelder-Mead", options=dict(xatol=1e-7, fatol=1e-10, maxiter=20000)).x


def korsvalidera(d: pd.DataFrame, kol: list[str]) -> np.ndarray:
    """Prognos för varje dag med parametrar skattade på övriga dagar."""
    X = np.column_stack([np.ones(len(d))] + [_logit(d[c].to_numpy()) for c in kol])
    y = d["y"].to_numpy()
    ut = np.zeros(len(d))
    for dag in d["dag"].unique():
        m = (d["dag"] == dag).to_numpy()
        v = _fit(X[~m], y[~m])
        ut[m] = 1 / (1 + np.exp(-(X[m] @ v)))
    return ut


def grupper(p, y) -> list[dict]:
    ut = []
    for lo in np.arange(0, 1, 0.1):
        m = (p >= lo) & (p < lo + 0.1)
        if m.sum():
            ut.append(dict(grupp=f"{lo:.0%}–{lo + 0.1:.0%}", n=int(m.sum()), prognos=float(p[m].mean()), utfall=float(y[m].mean()),
                           avvikelse=float(abs(p[m].mean() - y[m].mean()))))
    return ut


def prova(nr: int, d: pd.DataFrame) -> dict:
    d = d.reset_index(drop=True)
    y, kl = d["y"].to_numpy(), d["match"].to_numpy()
    pm, pu = d["pm"].to_numpy(), d["pu"].to_numpy()
    pb = korsvalidera(d, ["pm", "pu"])
    pmu = korsvalidera(d, ["pu"])
    X = np.column_stack([np.ones(len(d)), _logit(pm), _logit(pu)])
    a, b, c = _fit(X, y)
    r = jamfor(pm, pb, y, kl)
    g = grupper(pb, y)
    # linjer med minst +5 % värde enligt modellen (båda sidorna)
    vard = []
    for sida in ("over", "under"):
        p_s = pm if sida == "over" else 1 - pm
        o = d["o_over" if sida == "over" else "o_under"].to_numpy()
        m = p_s * o - 1 >= 0.05
        ys = y if sida == "over" else 1 - y
        vard.append(dict(sida=sida, n=int(m.sum()), traff=float(ys[m].mean()) if m.any() else None,
                         modell=float(p_s[m].mean()) if m.any() else None,
                         blandning=float((pb if sida == "over" else 1 - pb)[m].mean()) if m.any() else None,
                         unibet=float((pu if sida == "over" else 1 - pu)[m].mean()) if m.any() else None))
    return dict(variant=nr, grupp=GRUPPER[nr], punkter=int(len(d)), matcher=int(d["match"].nunique()), dagar=int(d["dag"].nunique()),
                a=float(a), b=float(b), c=float(c), ll_modell=float(_ll(pm, y).mean()), ll_unibet=float(_ll(pu, y).mean()),
                ll_blandning=float(_ll(pb, y).mean()), ll_unibet_kal=float(_ll(pmu, y).mean()),
                mot_modell=r, p_varde=r["p_varde"], modell_tillfor=jamfor(pmu, pb, y, kl),
                grupper=g, kalibrering_ok=all(x["avvikelse"] <= MAX_AVV for x in g if x["n"] >= MIN_GRUPP),
                vardelinjer=vard, snitt=dict(utfall=float(y.mean()), modell=float(pm.mean()), unibet=float(pu.mean())))


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    argv = sys.argv[1:] if argv is None else argv
    mapp, historik = Path(argv[0]), Path(argv[1])
    cache = Path("/tmp/marknadsprov_punkter.csv")
    if cache.exists() and "--om" not in argv:
        alla = pd.read_csv(cache)
    else:
        alla = pd.concat([nhl_punkter(mapp), fotboll_punkter(mapp, historik)], ignore_index=True)
        alla.to_csv(cache, index=False)
    ut = [prova(nr, alla[alla["grupp"] == nr]) for nr in GRUPPER if (alla["grupp"] == nr).sum() >= 50]
    bh = EV.benjamini_hochberg(np.array([v["p_varde"] for v in ut]), q=Q)
    for v, ok in zip(ut, bh):
        v["bh"] = bool(ok)
        v["klarar_krav"] = bool(ok and v["mot_modell"]["ki"][0] > 0 and v["kalibrering_ok"])
    (ROOT / "data" / RESULTAT).write_text(json.dumps(dict(avsnitt="63", fran=FRAN, varianter=ut), ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    for v in ut:
        r, t = v["mot_modell"], v["modell_tillfor"]
        print(f"{v['variant']} {v['grupp']}: {v['punkter']} linjer, {v['matcher']} matcher, {v['dagar']} dagar")
        print(f"   log loss modell {v['ll_modell']:.4f}  Unibet {v['ll_unibet']:.4f}  blandning {v['ll_blandning']:.4f}  "
              f"Unibet kalibrerad {v['ll_unibet_kal']:.4f}   b (modell) {v['b']:+.2f}  c (Unibet) {v['c']:+.2f}")
        print(f"   blandning mot modell {r['forbattring']:+.4f} [{r['ki'][0]:+.4f}; {r['ki'][1]:+.4f}] p={r['p_varde']:.4f} BH={v['bh']} "
              f"kalib={v['kalibrering_ok']} {'KLARAR' if v['klarar_krav'] else 'klarar inte'}")
        print(f"   modellen tillför utöver Unibet: {t['forbattring']:+.4f} [{t['ki'][0]:+.4f}; {t['ki'][1]:+.4f}]")
        s = v["snitt"]
        print(f"   snitt utfall {s['utfall']:.3f} modell {s['modell']:.3f} Unibet {s['unibet']:.3f}")
        for x in v["vardelinjer"]:
            if x["n"]:
                print(f"   +5 % enligt modellen, {x['sida']}: {x['n']} linjer, gick in {x['traff']:.3f}, modellen {x['modell']:.3f}, "
                      f"blandningen {x['blandning']:.3f}, Unibet {x['unibet']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
