"""Marknadskollen (plan avsnitt 72, varianterna 173–175): varje marknad för sig, med den modell som körs, mot årets matcher
och mot Unibets linjer.

  python3 scripts/marknadskoll.py ar_nhl
  python3 scripts/marknadskoll.py ar_fb <fotboll_historik>
  python3 scripts/marknadskoll.py linjer nhl|fb <mapp med data/odds*> <fotboll_historik> [del]     sparar /tmp/mk/ (fotbollen i fyra delar, 0–3)
  python3 scripts/marknadskoll.py prova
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
from felodds import kalibrering as KAL  # noqa: E402
from felodds.flagging import Z80  # noqa: E402

UT, TMP, SASONG = ROOT / "data" / "marknadskoll.json", Path("/tmp/mk"), "2627"
FB_LIGOR = ("E0", "E1", "D1", "F1", "SP1")
DELNING = "2026-12-15"


def spara(nyckel, v):
    alla = json.loads(UT.read_text(encoding="utf-8")) if UT.exists() else {}
    alla[nyckel] = v
    UT.write_text(json.dumps(alla, ensure_ascii=False, indent=1), encoding="utf-8")


def ki(x, kl, n=4000, seed=1):
    """Medel, 95 % intervall och tvåsidigt p-värde (bootstrap per match)."""
    g = pd.DataFrame(dict(x=np.asarray(x, float), k=np.asarray(kl))).groupby("k")["x"].agg(["sum", "size"]).to_numpy()
    q = g[np.random.default_rng(seed).integers(0, len(g), (n, len(g)))].sum(1)
    q = q[:, 0] / q[:, 1]
    m = float(g[:, 0].sum() / g[:, 1].sum())
    return dict(m=m, lo=float(np.quantile(q, .025)), hi=float(np.quantile(q, .975)), p=float(min(1, 2 * min((q <= 0).mean(), (q >= 0).mean()) + 1 / n)))


# ------------------------------------------------------------------ kontroll 1: årets matcher
def rad(namn, y, mu, kl, P=None, Y=None, K=None):
    r = dict(ki(np.asarray(y, float) - np.asarray(mu, float), kl), matcher=int(len(set(kl))), vantat=float(np.mean(mu)), utfall=float(np.mean(y)))
    if P is not None:
        r["linjer"] = dict(ki(Y - P, K), modell=float(P.mean()), utfall=float(Y.mean()), n=int(len(P)))
    spara(f"ar {namn}", r)
    L = r.get("linjer")
    print(f"{namn:24} {r['matcher']:4} m  väntat {r['vantat']:6.2f} utfall {r['utfall']:6.2f}  fel {r['m']:+.3f} [{r['lo']:+.3f}; {r['hi']:+.3f}] p={r['p']:.3f}"
          + (f"   över: modell {L['modell']:.3f} utfall {L['utfall']:.3f}  {L['m'] * 100:+.1f} pe [{L['lo'] * 100:+.1f}; {L['hi'] * 100:+.1f}]" if L else ""))


def ar_nhl():
    from matchdag import load_current_games
    from felodds import skottmodell as S
    from felodds.moneypuck import attach
    from felodds.spelarlogg import MARKETS, calibrate, calibrate_overdispersion, model_mean_shape, model_probs
    from kalibrering_v3 import pp_andel
    from oversyn_modeller import punkter, vila
    from spelare_nhl import MIN_PRIOR, TEST_START, load
    raw = ROOT / "data" / "raw"
    w = med_vila(S.walk_forward(attach(load_current_games(), raw).dropna(subset=["hsog", "asog"])), vila)
    w["yh"], w["ya"] = w["hsog"], w["asog"]
    w = w[pd.to_datetime(w["date"]) >= "2026-09-15"].reset_index(drop=True)
    n = np.arange(len(w))
    mh, ma = w["mu_h"].to_numpy(), w["mu_a"].to_numpy()
    P = punkter(w, mh, ma, {"lag": list(S.LINJER_LAG)})
    rad("nhl lagets skott", np.r_[w["yh"], w["ya"]], np.r_[mh, ma], np.r_[n, n], *P)
    P = punkter(w, mh, ma, {"total": [x for x in S.LINJER_TOTAL if x not in (51.5, 54.5)]})
    rad("nhl matchens skott", w["yh"] + w["ya"], mh + ma, n, *P)
    L = load(raw)
    L["x"] = pp_andel(L, raw)
    tr = L[L["date"] < TEST_START]
    par = calibrate_overdispersion(tr[tr["n_prior"] >= MIN_PRIOR], calibrate(tr))
    T = L[(L["date"] >= "2026-09-15") & (L["n_prior"] >= MIN_PRIOR)].reset_index(drop=True)
    Q = model_probs(T, par)
    kl = T["gameId"].to_numpy()
    for stat in ("skott", "poang", "assist", "mal"):
        ms = [(k, v) for k, v in MARKETS.items() if v[0] == stat]
        ps, ys, ks = [], [], []
        for k, (_, gr) in ms:
            p = Q[k].to_numpy(float)
            if stat == "skott":
                a, b, c = KAL.PP_SKOTT
                z = np.clip(p, 1e-6, 1 - 1e-6)
                p = 1 / (1 + np.exp(-(a + b * np.log(z / (1 - z)) + c * T["x"].fillna(0).to_numpy())))
            ps.append(p), ys.append((T[stat] >= gr).to_numpy(float)), ks.append(kl)
        rad(f"nhl spelarens {stat}", T[stat], model_mean_shape(T, stat, par)[0], kl, *(np.concatenate(z) for z in (ps, ys, ks)))


def med_vila(w, vila):
    vh, va = vila(w)
    b, c = KAL.NHL_BACK2BACK
    w = w.reset_index(drop=True)
    w["mu_h"], w["mu_a"] = w["mu_h"] * np.exp(b * (vh <= 1) + c * (va <= 1)), w["mu_a"] * np.exp(b * (va <= 1) + c * (vh <= 1))
    return w


def ar_fb(mapp: Path):
    import kalibrering_fotboll as KF
    from felodds import antalsmodell as A
    from felodds.fotbollsfiler import matchbild_parametrar
    hist = A.las_statistik(KF.M.las_historik(mapp, ligor=FB_LIGOR))
    odds, dom = KF.las_odds(mapp), KF.las_domare(mapp)
    valda = dict(A.las_resultat(ROOT)["statistik"])
    v4 = A.las_resultat_v4(ROOT)["statistik"]
    valda["raddn"] = v4["raddn_bas"]
    mb = matchbild_parametrar(ROOT)[0]
    for stat in ("hornor", "kort", "skott", "sot", "raddn"):
        A.LIGA_HALVERING = KAL.LIGA_HALV5.get(stat, 400.0)
        w = KF.matchtabell(hist, odds, stat, valda, mb)
        f = KF.domarfaktor(w, dom, KAL.DOMARE_K) if stat == "kort" else np.ones(len(w))
        w["mh"], w["ma"] = w["mu_h"] * f, w["mu_a"] * f
        w["dom"] = f != 1
        w = w[w["sasong"].astype(str) == SASONG].reset_index(drop=True)
        n = np.arange(len(w))
        mh, ma = w["mh"].to_numpy(), w["ma"].to_numpy()
        w["mu_h"], w["mu_a"] = mh, ma
        from fotboll_matchbild import godkanda_linjer
        for fam, linjer in godkanda_linjer(stat).items():
            P, Y, K = KF.punkter(w, fam, linjer)
            egen = np.tile(np.r_[w["dom"], w["dom"]] if fam.endswith("lag") else w["dom"].to_numpy(), len(linjer))
            ab0 = KAL.FOTBOLL5.get(fam) or KAL.FOTBOLL.get(fam) or (0.0, 1.0)
            ab1 = KAL.DOMARE.get(fam, ab0)
            P = np.where(egen, KF.kalibrera(P, *ab1), KF.kalibrera(P, *ab0))
            if fam.endswith("lag"):
                rad(fam, np.r_[w["yh"], w["ya"]], np.r_[mh, ma], np.r_[n, n], P, Y, K)
            else:
                rad(fam, w["yh"] + w["ya"], mh + ma, n, P, Y, K)
        linj = godkanda_linjer(stat)          # påslaget efter kalibreringen (173): antal per lag som nollar felet

        def fel(d):
            ut = []
            for fam, ll in linj.items():
                x = w.assign(mu_h=mh * (1 + d), mu_a=ma * (1 + d))
                P, Y, _ = KF.punkter(x, fam, ll)
                egen = np.tile(np.r_[w["dom"], w["dom"]] if fam.endswith("lag") else w["dom"].to_numpy(), len(ll))
                ab0 = KAL.FOTBOLL5.get(fam) or KAL.FOTBOLL.get(fam) or (0.0, 1.0)
                P = np.where(egen, KF.kalibrera(P, *KAL.DOMARE.get(fam, ab0)), KF.kalibrera(P, *ab0))
                ut.append(float((Y - P).mean()))
            return float(np.mean(ut))
        from scipy.optimize import brentq
        q = float(brentq(fel, -.3, .3)) * float(np.r_[mh, ma].mean())
        spara(f"173 {stat}", dict(paslag_per_lag=q))
        print(f"   påslag per lag efter kalibreringen: {q:+.3f}")
        for liga in FB_LIGOR:
            i = (w["liga"] == liga).to_numpy()
            r = ki((w["yh"] + w["ya"] - mh - ma)[i], n[i])
            print(f"      {liga:4} {i.sum():4} m  per match {r['m']:+.2f} [{r['lo']:+.2f}; {r['hi']:+.2f}]")


# ------------------------------------------------------------------ kontroll 2: Unibets linjer
def linjer(sport: str, mapp: Path, hist: Path, del_: int = 0):
    import marknadsprov as MP
    MP.ENSIDIGA, MP.FRAN = True, "2026-12-02"
    if sport == "nhl":
        from felodds import skottmodell as S
        from oversyn_modeller import vila
        org = S.walk_forward
        S.walk_forward = lambda g: med_vila(org(g), vila)
        d = MP.nhl_punkter(mapp)
    else:
        from felodds import fotbollsfiler as FF
        import kalibrering_fotboll as KF
        dom = KF.las_domare(hist)
        vem = {(r.liga, r.datum.strftime("%Y-%m-%d"), r.home, r.away): r.domare for r in dom.itertuples()}
        bas = FF.Modeller

        class Medd(bas):          # domaren som i drift, bara tidigare matcher i domarens snitt
            def __init__(self, root, h):
                super().__init__(root, h)
                sist = str(pd.to_datetime(h["datum"]).max())[:10]
                x = self.d[self.d["liga"].isin(KAL.DOMARLIGOR)].merge(dom, on=["liga", "datum", "home", "away"], how="left")
                x["tot"] = x["hy"] + x["ay"] + x["hr"] + x["ar"] if "hy" in x else x["kort_h"] + x["kort_a"]
                sn = x.groupby("liga")["tot"].mean()
                g = x.groupby(["liga", "domare"])["tot"].agg(["sum", "size"])

                class D:
                    def faktor(s, liga, home, away):
                        for dag in pd.date_range(pd.Timestamp(sist) + pd.Timedelta(days=0), periods=30):
                            namn = vem.get((liga, dag.strftime("%Y-%m-%d"), home, away))
                            if namn:
                                a, n = g.loc[(liga, namn)] if (liga, namn) in g.index else (0.0, 0)
                                return ((a + KAL.DOMARE_K * sn[liga]) / (n + KAL.DOMARE_K)) / sn[liga], namn
                        return None
                self.domare = D()
        FF.Modeller = Medd
        alla = MP.senaste_filer
        dagar = sorted({f.parent.name for f in alla(mapp, "odds_fotboll")})[del_::4]          # fyra delar som kan köras samtidigt
        MP.senaste_filer = lambda m, sp: [f for f in alla(m, sp) if f.parent.name in dagar]
        d = MP.fotboll_punkter(mapp, hist)
    TMP.mkdir(exist_ok=True)
    d.to_csv(TMP / f"{sport}{del_}.csv", index=False)
    print(sport, len(d), d.groupby("familj").size().to_dict())


def sidor() -> pd.DataFrame:
    """Alla linjer, en rad per håll, med chanserna för just det hållet (som januari_urval.sidor men utan nedre gräns)."""
    d = pd.concat([pd.read_csv(f) for f in sorted(TMP.glob("nhl*.csv")) + sorted(TMP.glob("fb*.csv"))], ignore_index=True)
    delar = []
    for s in ("over", "under"):
        x, ov = d[d["o_" + s].notna()].copy(), s == "over"
        x["hall"], x["o"] = s, x["o_" + s]
        x["p"], x["u"], x["yy"] = (x["pm"], x["pu"], x["y"]) if ov else (1 - x["pm"], 1 - x["pu"], 1 - x["y"])
        x["tr"] = (x["ov10"] if ov else x["n10"] - x["ov10"]) / x["n10"].where(x["n10"] >= 8)
        delar.append(x)
    b = pd.concat(delar, ignore_index=True)
    b["ensidig"] = b["u"].isna()
    b["u"] = b["u"].fillna(0.95 / b["o"])
    b["v"] = _s((_lo(b["p"]) + _lo(b["u"])) / 2)
    b["kr"] = np.where(b["yy"] == 1, b["o"] - 1, -1.0)
    se = np.where(b["familj"].str.startswith("player"), np.clip(.25 * np.sqrt((b["p"] * (1 - b["p"])).astype(float)), .02, .12), .05)
    b["vardlinje"] = ((b["p"] * b["o"] >= 1.05) & ((b["p"] - Z80 * se) * b["o"] > 1) & (b["p"] >= .6) & b["o"].between(1.2, 2.0)
                      & (b["tr"] >= .6) & (b["v"] * b["o"] >= 1.02))
    return b[b["o"].between(1.2, 2.29)].reset_index(drop=True)


def _lo(p):
    p = np.clip(np.asarray(p, float), .001, .999)
    return np.log(p / (1 - p))


def _s(x):
    return 1 / (1 + np.exp(-x))


def _ll(p, y):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def prova():
    b = sidor()
    print(f"{'marknad':24} {'linjer':>6} {'m':>4}  modell vägd  Unibet utfall | utfall−vägd [95 %]        logloss m/v/u          | klarar kraven")
    for (f, h), x in b.groupby(["familj", "hall"]):
        t = ki(x["yy"] - x["v"], x["match"])
        z = x[x["vardlinje"]]
        r = dict(n=len(x), matcher=int(x["match"].nunique()), ensidig=float(x["ensidig"].mean()), modell=float(x["p"].mean()), vagd=float(x["v"].mean()),
                 unibet=float(x["u"].mean()), utfall=float(x["yy"].mean()), skillnad=t, ll=[float(_ll(x[k], x["yy"]).mean()) for k in ("p", "v", "u")])
        if len(z):
            g = {n: q for n, q in (("fore", z[z["dag"] < DELNING]), ("fran", z[z["dag"] >= DELNING])) if len(q)}
            r["klarar"] = dict(n=len(z), matcher=int(z["match"].nunique()), modell=float(z["p"].mean()), vagd=float(z["v"].mean()), utfall=float(z["yy"].mean()),
                               avkastning=float(z["kr"].mean()), delar={n: dict(n=len(q), vagd=float(q["v"].mean()), utfall=float(q["yy"].mean())) for n, q in g.items()})
        spara(f"linjer {f} {h}", r)
        k = r.get("klarar")
        print(f"{f + ' ' + h:24} {r['n']:6} {r['matcher']:4}  {r['modell']:.3f}  {r['vagd']:.3f}  {r['unibet']:.3f}  {r['utfall']:.3f} | {t['m'] * 100:+5.1f} [{t['lo'] * 100:+5.1f}; {t['hi'] * 100:+5.1f}]  "
              + "/".join(f"{q:.4f}" for q in r["ll"]) + (f" | {k['n']:3} l {k['matcher']:3} m  mod {k['modell']:.2f} vägd {k['vagd']:.2f} in {k['utfall']:.2f} avk {k['avkastning']:+.2f} "
              + " ".join(f"{n}:{q['n']} {q['vagd']:.2f}→{q['utfall']:.2f}" for n, q in k["delar"].items()) if k else " | –"))
    e = b[(b["hall"] == "over") | b["ensidig"]]          # varje linje en gång
    for namn, x in (("hockey", e[e["grupp"] < 140]), ("fotboll", e[e["grupp"] >= 140]), ("båda", e)):
        for vad in ("p", "v"):
            r = ki(_ll(x["u"], x["yy"]) - _ll(x[vad], x["yy"]), x["match"])
            spara(f"mot Unibet {namn} {'modell' if vad == 'p' else 'vägd'}", r)
            print(f"mot Unibets pris utan marginal, {namn}, {'modellen' if vad == 'p' else 'sammanvägd'}: {r['m']:+.4f} [{r['lo']:+.4f}; {r['hi']:+.4f}] {len(x)} linjer {x['match'].nunique()} matcher")
    # 174: förskjutning per marknad och håll, bara tidigare dagar, krympt (spridning 0,15)
    b["nyckel"], b["l"] = b["familj"] + " " + b["hall"], _lo(b["v"])
    b["v174"] = b["v"]
    for dag in sorted(b["dag"].unique()):
        if dag < "2026-12-09":
            continue
        fore = b[b["dag"] < dag]
        for ny, x in fore.groupby("nyckel"):
            vikt = 1 / x.groupby("match")["yy"].transform("size").to_numpy() ** .5       # linjer i samma match är inte oberoende
            c = 0.0
            for _ in range(8):          # Newton på log-posteriorn
                p = _s(x["l"].to_numpy() + c)
                c += (np.sum(vikt * (x["yy"].to_numpy() - p)) - c / .15 ** 2) / (np.sum(vikt * p * (1 - p)) + 1 / .15 ** 2)
            i = (b["dag"] == dag) & (b["nyckel"] == ny)
            b.loc[i, "v174"] = _s(b.loc[i, "l"] + c)
    x = b[b["dag"] >= "2026-12-09"]
    r = ki(_ll(x["v"], x["yy"]) - _ll(x["v174"], x["yy"]), x["match"])
    r["klarar_krav"] = r["lo"] > 0
    spara("174", r)
    print("174 självrättande:", {k: round(v, 5) for k, v in r.items()}, len(x), "linjer")
    e = b[b["ensidig"] & b["vardlinje"]]
    r = {n: dict(n=len(q), matcher=int(q["match"].nunique()), vagd=float(q["v"].mean()), utfall=float(q["yy"].mean()), over=float(q["v"].mean() - q["yy"].mean()))
         for n, q in (("fore", e[e["dag"] < DELNING]), ("fran", e[e["dag"] >= DELNING])) if len(q)}
    a = b[b["ensidig"]]
    r["ll_modell"], r["ll_unibet"] = float(_ll(a["p"], a["yy"]).mean()), float(_ll(a["u"], a["yy"]).mean())
    r["stopp"] = bool(all(r.get(n, {}).get("over", 0) >= .05 for n in ("fore", "fran")) and r["ll_modell"] >= r["ll_unibet"])
    spara("175", r)
    print("175 bara över hos Unibet:", json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    a = sys.argv
    {"ar_nhl": ar_nhl, "ar_fb": lambda: ar_fb(Path(a[2])), "prova": prova, "linjer": lambda: linjer(a[2], Path(a[3]), Path(a[4]), int((a + ["0"] * 6)[5]))}[a[1]]()
