"""Validering av fotbollens antalsmodeller: hörnor, kort, skott, skott på mål och mål (plan avsnitt 38).

    python3 scripts/fotboll_antal.py [mapp med football-datas filer]

Skriver data/fotboll_antal.json: valda parametrar, test per linje, godkända linjer och provet mot riktiga odds
för över/under 2,5 mål. Data: football-data.co.uk.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import nbinom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import antalsmodell as A  # noqa: E402
from felodds import evaluate as E  # noqa: E402
from felodds import fotbollsmodell as M  # noqa: E402
from felodds.flagging import FELODDS_EV, Z80  # noqa: E402

TRAN = ("1516", "1617", "1718", "1819", "1920", "2021")
TEST = ("2122", "2223", "2324", "2425", "2526", "2627")
Q = 0.20
MAX_AVVIKELSE = 0.02
ANDEL = (0.15, 0.85)          # linjer där andelen över i träningssäsongerna ligger i intervallet
MIN_CHANS = 0.60              # speltips (plan avsnitt 38 E)
ODDS_TIPS, ODDS_BOK = (1.20, 2.00), (1.20, 2.75 / 1.20)
MIN_SPEL = 100


def _sf(mu, k, linje):
    return nbinom.sf(np.floor(linje), k, k / (k + mu))


def _sf_total(mu_h, mu_a, k, rho, linje):
    vh, va = mu_h + mu_h ** 2 / k, mu_a + mu_a ** 2 / k
    mu = mu_h + mu_a
    var = np.maximum(vh + va + 2 * rho * np.sqrt(vh * va), mu * 1.0001)
    kt = mu ** 2 / (var - mu)
    return nbinom.sf(np.floor(linje), kt, kt / (kt + mu))


def _ll(p, y):
    p = np.clip(np.asarray(p, float), 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def _nll(w: pd.DataFrame) -> float:
    """Negativ log-likelihood för antalen (båda lagen) under modellen."""
    lp = [nbinom.logpmf(w[y], w["k"], w["k"] / (w["k"] + w[m])) for y, m in (("yh", "mu_h"), ("ya", "mu_a"))]
    return float(-np.mean(np.concatenate(lp)))


def _bas(w: pd.DataFrame, varde: np.ndarray, linje: float) -> np.ndarray:
    """Basnivån: ligans andel över linjen i matcher före matchdagen."""
    ut = np.full(len(w), np.nan)
    for liga, idx in w.groupby("liga").indices.items():
        d = w.iloc[idx]
        o = np.argsort(d["datum"].to_numpy(), kind="stable")
        dat, y = d["datum"].to_numpy()[o], (varde[idx][o] > linje).astype(float)
        fore = np.searchsorted(dat, dat, side="left")           # antal matcher före dagen
        kum = np.concatenate([[0.0], np.cumsum(y)])
        ut[idx[o]] = np.where(fore > 0, kum[fore] / np.maximum(fore, 1), 0.5)
    return ut


def _linjer(varde: np.ndarray) -> list[float]:
    ut = []
    for x in range(0, int(np.nanmax(varde)) + 1):
        if ANDEL[0] <= float(np.mean(varde > x + 0.5)) <= ANDEL[1]:
            ut.append(x + 0.5)
    return ut


def linjetest(familj: str, linje: float, p, y, bas, kluster) -> dict:
    t = E.paired_diff_test_cluster(_ll(bas, y), _ll(p, y), kluster)     # positivt = modellen bättre än basnivån
    return dict(familj=familj, linje=linje, n=int(len(y)), andel_over=float(y.mean()), snittprognos=float(np.mean(p)),
                avvikelse=float(abs(np.mean(p) - y.mean())), ll_modell=float(_ll(p, y).mean()), ll_bas=float(_ll(bas, y).mean()),
                forbattring=float(t["diff"]), ki=[float(t["ki_lag"]), float(t["ki_hog"])], p_varde=float(t["p"]))


def valj_parametrar(d: pd.DataFrame, stat: str) -> tuple[float, float, list]:
    """Halveringstid och krympning med lägst log loss för antalet på träningssäsongerna."""
    tran = d[d["sasong"].isin(TRAN)]
    prov = []
    for h in A.HALVERINGAR:
        for pr in A.PRIORER:
            w = A.walk_forward(tran, stat, h, pr)
            w = w[w["n_fore"] >= A.MIN_MATCHER].dropna(subset=["yh", "ya"])
            prov.append(dict(halvering=h, prior=pr, nll=_nll(w)))
    b = min(prov, key=lambda x: x["nll"])
    return b["halvering"], b["prior"], prov


def testa_statistik(d: pd.DataFrame, stat: str, h: float, pr: float) -> tuple[list, dict, pd.DataFrame]:
    w = A.walk_forward(d, stat, h, pr).dropna(subset=["yh", "ya"]).reset_index(drop=True)
    tran = w[w["sasong"].isin(TRAN)]
    lag_linjer = _linjer(np.concatenate([tran["yh"].to_numpy(), tran["ya"].to_numpy()]))
    tot_linjer = _linjer((tran["yh"] + tran["ya"]).to_numpy())
    ar_test = (w["sasong"].isin(TEST) & (w["n_fore"] >= A.MIN_MATCHER)).to_numpy()
    t = w[ar_test].reset_index(drop=True)
    kl = np.arange(len(t))
    rader = []
    for linje in lag_linjer:
        p = np.concatenate([_sf(t["mu_h"], t["k"], linje), _sf(t["mu_a"], t["k"], linje)])
        y = (np.concatenate([t["yh"], t["ya"]]) > linje).astype(float)
        bas = np.concatenate([_bas(w, w["yh"].to_numpy(), linje)[ar_test], _bas(w, w["ya"].to_numpy(), linje)[ar_test]])
        rader.append(linjetest(f"fb_{stat}_lag", linje, p, y, bas, np.concatenate([kl, kl])))
    tot = (w["yh"] + w["ya"]).to_numpy()
    for linje in tot_linjer:
        p = _sf_total(t["mu_h"], t["mu_a"], t["k"], t["rho"], linje)
        rader.append(linjetest(f"fb_{stat}_total", linje, p, (tot[ar_test] > linje).astype(float), _bas(w, tot, linje)[ar_test], kl))
    if stat == "mal":
        bada = np.minimum(w["yh"], w["ya"]).to_numpy()            # båda gör mål <=> minsta antalet är minst 1
        p = _sf(t["mu_h"], t["k"], 0.5) * _sf(t["mu_a"], t["k"], 0.5)
        rader.append(linjetest("fb_mal_btts", 0.5, p, (bada[ar_test] > 0.5).astype(float), _bas(w, bada, 0.5)[ar_test], kl))
    info = dict(halvering=h, prior=pr, matcher=int(len(t)),
                snitt=dict(hemma=float(t["yh"].mean()), borta=float(t["ya"].mean()), modell_hemma=float(t["mu_h"].mean()),
                           modell_borta=float(t["mu_a"].mean())),
                spridning=dict(k=float(t["k"].iloc[-1]), rho=float(t["rho"].iloc[-1])),
                mae=dict(modell=float(np.mean(np.abs(np.concatenate([t["yh"] - t["mu_h"], t["ya"] - t["mu_a"]])))),
                         ligasnitt=float(np.mean(np.abs(np.concatenate([t["yh"] - t["yh"].mean(), t["ya"] - t["ya"].mean()]))))))
    return rader, info, t


def _roi(odds: np.ndarray, vann: np.ndarray, dagar: np.ndarray, seed: int = 0) -> dict:
    """Avkastning per satsad krona med bootstrap över matchdagar."""
    if len(odds) == 0:
        return dict(spel=0, roi=None, ki=None, traff=None, snittodds=None)
    v = np.where(vann, odds - 1, -1.0)
    s = pd.Series(v).groupby(dagar).agg(["sum", "count"])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(s), (2000, len(s)))
    b = s["sum"].to_numpy()[idx].sum(1) / s["count"].to_numpy()[idx].sum(1)
    return dict(spel=int(len(v)), roi=float(v.mean()), ki=[float(np.quantile(b, 0.025)), float(np.quantile(b, 0.975))],
                traff=float(np.mean(vann)), snittodds=float(np.mean(odds)))


def malprov(mapp: Path, t: pd.DataFrame) -> dict:
    """Över/under 2,5 mål mot riktiga odds: regeln i avsnitt 38 F simulerad mot Bet365 före match."""
    delar = []
    for f in sorted(mapp.glob("*_*.csv")):
        liga, sasong = f.stem.split("_")[:2]
        if liga not in M.LIGOR or sasong not in TEST:
            continue
        x = pd.read_csv(f, encoding="latin-1", on_bad_lines="skip")
        kol = [c for c in ("B365>2.5", "B365<2.5", "P>2.5", "P<2.5", "Avg>2.5", "Avg<2.5") if c in x.columns]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            x["datum"] = pd.to_datetime(x["Date"], dayfirst=True, errors="coerce")
        delar.append(x[["datum", "HomeTeam", "AwayTeam", *kol]].assign(liga=liga).rename(
            columns={"HomeTeam": "home", "AwayTeam": "away"}))
    o = t.merge(pd.concat(delar, ignore_index=True), on=["datum", "liga", "home", "away"], how="inner")
    o = o.dropna(subset=["B365>2.5", "B365<2.5"]).reset_index(drop=True)
    po = _sf_total(o["mu_h"], o["mu_a"], o["k"], o["rho"], 2.5)
    y = ((o["yh"] + o["ya"]) > 2.5).to_numpy()
    p = np.concatenate([po, 1 - po])
    odds = np.concatenate([o["B365>2.5"].to_numpy(), o["B365<2.5"].to_numpy()])
    vann = np.concatenate([y, ~y])
    dag = np.concatenate([o["datum"].to_numpy(), o["datum"].to_numpy()])
    varde = (p * odds - 1 >= FELODDS_EV) & ((p - Z80 * A.SE) * odds - 1 > 0)
    ar_tips = varde & (p >= MIN_CHANS) & (odds >= ODDS_TIPS[0]) & (odds <= ODDS_TIPS[1])
    ar_bok = varde & (odds >= ODDS_BOK[0]) & (odds <= ODDS_BOK[1])
    ut = dict(matcher=int(len(o)), tips=_roi(odds[ar_tips], vann[ar_tips], dag[ar_tips]),
              bok=_roi(odds[ar_bok], vann[ar_bok], dag[ar_bok]),
              alla_over=_roi(o["B365>2.5"].to_numpy(), y, o["datum"].to_numpy()))
    # modellen mot marknadens pris (Pinnacle där det finns, annars snittet), utan marginal
    ref_o = o["P>2.5"].where(o["P>2.5"].notna(), o["Avg>2.5"]) if "P>2.5" in o else o["Avg>2.5"]
    ref_u = o["P<2.5"].where(o["P<2.5"].notna(), o["Avg<2.5"]) if "P<2.5" in o else o["Avg<2.5"]
    ok = ((ref_o > 1) & (ref_u > 1)).to_numpy()        # saknade och trasiga priser (0) räknas inte
    pm = (1 / ref_o[ok]) / (1 / ref_o[ok] + 1 / ref_u[ok])
    yy = y[ok].astype(float)
    t2 = E.paired_diff_test(_ll(po[ok], yy), _ll(pm.to_numpy(), yy))      # positivt = marknaden bättre än modellen
    ut["log_loss"] = dict(n=int(ok.sum()), modell=float(_ll(po[ok], yy).mean()), marknad=float(_ll(pm.to_numpy(), yy).mean()),
                          marknad_battre=float(t2["diff"]), ki=[float(t2["ki_lag"]), float(t2["ki_hog"])])
    r = ut["tips"]
    ut["mal_far_ge_spel"] = bool(r["spel"] >= MIN_SPEL and r["ki"] and r["ki"][0] > 0)
    return ut


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    argv = sys.argv[1:] if argv is None else argv
    extra = "--extra" in argv            # Premier League, Serie A och Bundesliga med de redan valda parametrarna (avsnitt 41)
    argv = [x for x in argv if x != "--extra"]
    mapp = Path(argv[0]) if argv else ROOT / "data" / "fotboll_historik"
    d = A.las_statistik(M.las_historik(mapp, ligor=A.EXTRA_LIGOR if extra else M.LIGOR))
    valda = A.las_resultat(ROOT).get("statistik", {}) if extra else {}
    rader, per_stat, mal_t = [], {}, None
    for stat in A.STATISTIK:
        if extra:        # inget nytt val av parametrar: de som valdes för de tre första ligorna används
            h, pr, prov = float(valda[stat]["halvering"]), float(valda[stat]["prior"]), []
        else:
            h, pr, prov = valj_parametrar(d, stat)
        r, info, t = testa_statistik(d, stat, h, pr)
        info["parameterval"] = prov
        rader += r
        per_stat[stat] = info
        if stat == "mal":
            mal_t = t
    bh = E.benjamini_hochberg(np.array([r["p_varde"] for r in rader]), q=Q)
    for r, ok in zip(rader, bh):
        r["klarar_krav"] = bool(ok and r["ki"][0] > 0 and r["avvikelse"] <= MAX_AVVIKELSE)
    mp = dict(mal_far_ge_spel=False, kommentar="mål prövas inte på nytt: provet mot riktiga odds föll (avsnitt 38 D)") \
        if extra else malprov(mapp, mal_t)
    for r in rader:      # mållinjerna får ge spel bara om provet mot riktiga odds håller (avsnitt 38 D)
        r["godkand"] = bool(r["klarar_krav"] and (mp["mal_far_ge_spel"] or not r["familj"].startswith("fb_mal")))
    res = dict(kalla="football-data.co.uk", ligor=list(A.EXTRA_LIGOR if extra else M.LIGOR), traningssasonger=list(TRAN),
               testsasonger=list(TEST), statistik=per_stat, linjer=rader, malprov=mp,
               godkanda=[[r["familj"], r["linje"]] for r in rader if r["godkand"]])
    (ROOT / "data" / (A.RESULTATFIL_EXTRA if extra else A.RESULTATFIL)).write_text(json.dumps(res, ensure_ascii=False, indent=1),
                                                                                  encoding="utf-8")
    for stat, i in per_stat.items():
        s = i["snitt"]
        print(f"{A.NAMN[stat]}: halvering {i['halvering']:g}, krympning {i['prior']:g}, {i['matcher']} testmatcher. Hemma {s['hemma']:.2f} "
              f"(modell {s['modell_hemma']:.2f}), borta {s['borta']:.2f} (modell {s['modell_borta']:.2f}). k={i['spridning']['k']:.1f}, "
              f"rho={i['spridning']['rho']:+.2f}. Medelfel {i['mae']['modell']:.3f} mot {i['mae']['ligasnitt']:.3f} för ligasnittet.")
    for r in rader:
        print(f"  {r['familj']:16} över {r['linje']:4.1f}: utfall {r['andel_over']:.1%}, prognos {r['snittprognos']:.1%} "
              f"(avv {r['avvikelse']:.3f}), förbättring {r['forbattring']:+.4f} [{r['ki'][0]:+.4f}; {r['ki'][1]:+.4f}] p={r['p_varde']:.4f} "
              f"{'GODKÄND' if r['godkand'] else ('klarar kraven, men mål stoppas av provet mot odds' if r['klarar_krav'] else 'inte godkänd')}")
    print(f"Godkända linjer: {len(res['godkanda'])} av {len(rader)}")
    if extra:
        return 0
    for namn, r in (("speltips (minst 60 %, odds 1,20–2,00)", mp["tips"]), ("alla med värde (odds 1,20–2,29)", mp["bok"]),
                    ("över 2,5 i alla matcher", mp["alla_over"])):
        if r["spel"]:
            print(f"Målprov, {namn}: {r['spel']} spel, träff {r['traff']:.1%}, snittodds {r['snittodds']:.2f}, avkastning {r['roi']:+.1%} "
                  f"[{r['ki'][0]:+.1%}; {r['ki'][1]:+.1%}]")
        else:
            print(f"Målprov, {namn}: inga spel")
    ll = mp["log_loss"]
    print(f"Log loss över/under 2,5: modell {ll['modell']:.4f}, marknad {ll['marknad']:.4f} (marknaden bättre med {ll['marknad_battre']:+.4f} "
          f"[{ll['ki'][0]:+.4f}; {ll['ki'][1]:+.4f}], {ll['n']} matcher). Mål får ge spel: {'ja' if mp['mal_far_ge_spel'] else 'nej'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
