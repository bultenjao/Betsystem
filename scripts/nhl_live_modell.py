"""xG, farliga chanser, momentum och live-vinstchans ur NHL:s play-by-play (2026-12-07, användarens önskemål).

Tränas på grundserien 2025/26 och prövas på 2026/27 hittills (matcher modellen inte sett). Resultatet sparas i
data/nhl_live.json (koefficienter som sidan räknar med i webbläsaren, plus mätvärden) och redovisas i
docs/backtest-resultat.md (version 16). Varje provad variant loggas i data/varianter.json.

Delar:
1. xG per skott (skott på mål, utanför och mål; inte blockerade): logistisk regression på avstånd, vinkel, skottyp,
   retur, rusning, numerärt läge och övertalsspelare. Skott mot tom kasse ingår inte.
2. Farlig chans: xG över en tröskel vald på träningsdatan; målandelen redovisas på testdatan.
3. Momentum: väntad xG-skillnad de närmaste två minuterna, skattad ur de senaste minuternas händelser (xG, blockerade
   skott, vunna tekningar i anfallszonen, tacklingar och bollvinster i anfallszonen, puckförluster i egen zon och
   numerärt läge). Prövas mot en modell med bara xG.
4. Live-vinstchans: (A) ställning och tid kvar med ligasnittets måltakt, (B) A plus numerärt läge och tom kasse,
   (C) B plus takten i matchen (xG hittills). En variant behålls bara om den sänker log loss med ett
   konfidensintervall (bootstrap per match) helt under noll.

    python3 scripts/nhl_live_modell.py
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.stats import poisson
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import log_loss, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MAPP = ROOT / "data" / "raw" / "nhl_pbp"
UT = ROOT / "data" / "nhl_live.json"
TRAN, TEST = "20252026", "20262027"
SKOTT = ("shot-on-goal", "missed-shot", "goal")
TYPER = ("wrist", "snap", "slap", "backhand", "tip-in", "deflected", "wrap-around")
AVST = ((0, 8), (8, 12), (12, 16), (16, 20), (20, 25), (25, 35))
VINK = ((0, 15), (15, 30), (30, 45))
FEAT = (["dist", "logdist", "vinkel", "vinkel2", "bakom", "retur", "retur_vinkel", "rusning", "pp", "sh", "extra", "ot"]
        + [f"t_{t}" for t in TYPER[1:]] + ["t_ovrig"] + [f"d_{a}_{b}" for a, b in AVST] + [f"v_{a}_{b}" for a, b in VINK]
        + ["retur_15", "retur_25", "rus_20", "rus_30", "retur_v45"])
RNG = np.random.default_rng(7)


def las(sasong: str) -> list[dict]:
    with gzip.open(MAPP / f"{sasong}.jsonl.gz", "rt", encoding="utf-8") as f:
        ut = []
        for r in f:
            try:
                g = json.loads(r)
            except json.JSONDecodeError:
                continue
            if g.get("typ") == 2 and g.get("plays"):
                ut.append(g)
    return ut


def sek(t) -> int:
    try:
        a, b = str(t).split(":")
        return int(a) * 60 + int(b)
    except ValueError:
        return 0


def lage(sit, hemma: bool) -> dict:
    """situationCode: bortamålvakt, bortautespelare, hemmautespelare, hemmamålvakt."""
    s = str(sit or "1551")
    if len(s) != 4 or not s.isdigit():
        s = "1551"
    ag, ask, hsk, hg = (int(c) for c in s)
    egna, mot = (hsk, ask) if hemma else (ask, hsk)
    eg_mv, mot_mv = (hg, ag) if hemma else (ag, hg)
    return dict(egna=egna, mot=mot, eget_mv=eg_mv, mot_mv=mot_mv)


def handelser(g: dict) -> list[dict]:
    """Händelserna i speltidsordning med tid i sekunder, lag (hemma/borta) och läge relativt anfallsriktningen."""
    hid = g["h"]["id"]
    ut = []
    for x in sorted(g["plays"], key=lambda x: x.get("o") or 0):
        p = x.get("p") or 1
        if x.get("pt") == "SO" or p >= 5:
            continue
        t = (min(p, 4) - 1) * 1200 + sek(x.get("tid"))
        hem = x.get("lag") == hid
        xs = None
        if x.get("x") is not None:
            tecken_hem = 1 if x.get("sida") == "left" else -1 if x.get("sida") == "right" else None
            if tecken_hem is not None:
                xs = float(x["x"]) * (tecken_hem if hem else -tecken_hem)
            elif x.get("z") == "O":
                xs = abs(float(x["x"]))
        ut.append(dict(typ=x["t"], t=t, hem=hem, lag=x.get("lag"), xs=xs, y=x.get("y"), z=x.get("z"), st=x.get("st"),
                       sit=x.get("sit"), dur=x.get("dur"), typk=x.get("typk"), ot=p == 4))
    return ut


def skottrader(g: dict) -> list[dict]:
    """En rad per oblockerat skott med särdragen för xG."""
    ev = handelser(g)
    rader = []
    for i, e in enumerate(ev):
        if e["typ"] not in SKOTT or e["xs"] is None or e["y"] is None:
            continue
        l = lage(e["sit"], e["hem"])
        if l["mot_mv"] == 0:          # tom kasse: inte en målchans i vanlig mening
            continue
        dx = 89.0 - e["xs"]
        y = abs(float(e["y"]))
        dist = math.hypot(dx, y)
        vinkel = math.degrees(math.atan2(y, dx))
        fore = ev[i - 1] if i else None
        # blockerade skott ägs i NHL:s data av laget som blockerar: skyttens lag är det andra
        fore_skytt = fore and (fore["hem"] != e["hem"] if fore["typ"] == "blocked-shot" else fore["hem"] == e["hem"])
        retur = bool(fore and fore_skytt and fore["typ"] in ("shot-on-goal", "missed-shot", "blocked-shot")
                     and 0 <= e["t"] - fore["t"] <= 3)
        rusning = bool(fore and 0 <= e["t"] - fore["t"] <= 4 and fore["xs"] is not None
                       and (fore["xs"] if fore["hem"] == e["hem"] else -fore["xs"]) < 25)
        fv = 0.0
        if retur and fore["xs"] is not None and fore["y"] is not None:
            fx = fore["xs"] if fore["hem"] == e["hem"] else -fore["xs"]
            fv = math.degrees(math.atan2(abs(float(fore["y"])), 89.0 - fx))
        st = e["st"] if e["st"] in TYPER else "ovrig"
        r = dict(mal=int(e["typ"] == "goal"), dist=dist, logdist=math.log1p(dist), vinkel=vinkel, vinkel2=vinkel ** 2 / 100,
                 bakom=int(dx < 0), retur=int(retur), retur_vinkel=abs(vinkel - fv) if retur else 0.0,
                 rusning=int(rusning), pp=int(l["egna"] > l["mot"]), sh=int(l["egna"] < l["mot"]),
                 extra=int(l["eget_mv"] == 0), ot=int(e["ot"]), t=e["t"], hem=e["hem"], spel=g["id"])
        for t in TYPER[1:]:
            r[f"t_{t}"] = int(st == t)
        r["t_ovrig"] = int(st == "ovrig")
        for a, b in AVST:
            r[f"d_{a}_{b}"] = int(a <= dist < b)
        for a, b in VINK:
            r[f"v_{a}_{b}"] = int(a <= vinkel < b)
        r.update(retur_15=int(retur and dist < 15), retur_25=int(retur and dist < 25), rus_20=int(rusning and dist < 20),
                 rus_30=int(rusning and dist < 30), retur_v45=r["retur_vinkel"] / 45 if retur else 0.0)
        rader.append(r)
    return rader


def matris(rader):
    return np.array([[r[f] for f in FEAT] for r in rader], float), np.array([r["mal"] for r in rader])


def xg_modell(tran, test) -> tuple[dict, dict]:
    Xa, ya = matris([r for g in tran for r in skottrader(g)])
    Xb, yb = matris([r for g in test for r in skottrader(g)])
    m = LogisticRegression(C=10.0, max_iter=10000).fit(Xa, ya)
    pa, pb = m.predict_proba(Xa)[:, 1], m.predict_proba(Xb)[:, 1]
    bas = np.full_like(pb, ya.mean())
    # farlig chans: lägsta tröskel där minst vart fjärde skott blev mål på träningsdatan (minst 200 skott)
    trosk = next((t for t in np.arange(0.10, 0.60, 0.01) if (pa >= t).sum() >= 200 and ya[pa >= t].mean() >= 0.25), 0.30)
    n_tran, n_test = len(tran), len(test)
    dec = np.quantile(pb, np.linspace(0, 1, 11))
    kal = [dict(fran=float(dec[i]), till=float(dec[i + 1]), xg=float(pb[(pb >= dec[i]) & (pb <= dec[i + 1])].mean()),
                mal=float(yb[(pb >= dec[i]) & (pb <= dec[i + 1])].mean())) for i in range(10)]
    matt = dict(skott_tran=int(len(ya)), skott_test=int(len(yb)), log_loss_test=float(log_loss(yb, pb)),
                log_loss_bas=float(log_loss(yb, bas)), auc_test=float(roc_auc_score(yb, pb)),
                xg_summa_test=float(pb.sum()), mal_test=int(yb.sum()), kalibrering=kal,
                farlig_trosk=float(round(trosk, 2)), farlig_per_match_tran=float((pa >= trosk).sum() / n_tran),
                farlig_per_match_test=float((pb >= trosk).sum() / n_test),
                farlig_malandel_test=float(yb[pb >= trosk].mean()) if (pb >= trosk).any() else None,
                farlig_antal_test=int((pb >= trosk).sum()),
                trosklar_test=[dict(xg=t, per_match=float((pb >= t).sum() / n_test), malandel=float(yb[pb >= t].mean()),
                                    andel_av_malen=float(yb[pb >= t].sum() / yb.sum())) for t in (0.10, 0.15, 0.20, 0.25, 0.30, 0.35)],
                gammal_regel_per_match_test=None)
    koef = dict(intercept=float(m.intercept_[0]), w={f: float(c) for f, c in zip(FEAT, m.coef_[0])})
    return koef, matt


def xg_for(koef: dict, r: dict) -> float:
    z = koef["intercept"] + sum(koef["w"][f] * r[f] for f in FEAT)
    return 1 / (1 + math.exp(-z))


def gammal_regel(g: dict) -> int:
    """Den gamla regeln (avstånd ≤ 22 fot och |y| ≤ 15, eller retur inom 3 s) för jämförelse."""
    n = 0
    for r in skottrader(g):
        if (r["dist"] <= 22 and r["vinkel"] < 90 and r["dist"] * math.sin(math.radians(r["vinkel"])) <= 15) or r["retur"]:
            n += 1
    return n


# ---------------------------------------------------------------- momentum
MOM_FEAT = ("xg", "block", "ozfo", "ozhit", "oztake", "dzgive")


def momentum_data(spel: list[dict], koef: dict, tau: float, horisont: int = 120):
    """Per match och minut: avtagande summor (halveringstid tau sekunder) av händelserna, hemma minus borta, och
    numerärt läge; mål = hemmalagets xG minus bortalagets de närmaste `horisont` sekunderna."""
    X, y, ids = [], [], []
    for g in spel:
        ev = handelser(g)
        xg_ev = {}
        for r in skottrader(g):
            xg_ev[(r["t"], r["hem"], r["dist"])] = xg_for(koef, r)
        punkter = []      # (t, hemma?, typ, värde)
        for e in ev:
            v = None
            if e["typ"] in SKOTT and e["xs"] is not None and e["y"] is not None:
                dx = 89.0 - e["xs"]
                d = math.hypot(dx, abs(float(e["y"])))
                v = ("xg", xg_ev.get((e["t"], e["hem"], d), 0.0))
            elif e["typ"] == "blocked-shot":
                v = ("block", 1.0)           # lag = det blockerande laget i NHL:s data: räknas för motståndaren
                e = dict(e, hem=not e["hem"])
            elif e["typ"] == "faceoff" and e["z"] == "O":
                v = ("ozfo", 1.0)
            elif e["typ"] == "hit" and e["z"] == "O":
                v = ("ozhit", 1.0)
            elif e["typ"] == "takeaway" and e["z"] == "O":
                v = ("oztake", 1.0)
            elif e["typ"] == "giveaway" and e["z"] == "D":
                v = ("dzgive", 1.0)              # puckförlust i egen zon: räknas för motståndaren
                e = dict(e, hem=not e["hem"])
            if v:
                punkter.append((e["t"], e["hem"], v[0], v[1]))
        slut = max((e["t"] for e in ev), default=3600)
        sit_vid = [(e["t"], e["sit"]) for e in ev]
        for t in range(120, min(int(slut), 3600) - horisont + 1, 60):
            f = dict.fromkeys(MOM_FEAT, 0.0)
            fram = 0.0
            for (tt, hem, typ, val) in punkter:
                s = 1 if hem else -1
                if tt <= t:
                    f[typ] += s * val * 0.5 ** ((t - tt) / tau)
                elif tt <= t + horisont and typ == "xg":
                    fram += s * val
            sit = next((s for tt, s in reversed(sit_vid) if tt <= t), "1551")
            lh = lage(sit, True)
            pp = (lh["egna"] - lh["mot"]) + (1 if lh["mot_mv"] == 0 else 0) - (1 if lh["eget_mv"] == 0 else 0)
            X.append([f[k] for k in MOM_FEAT] + [pp])
            y.append(fram)
            ids.append(g["id"])
    return np.array(X), np.array(y), np.array(ids)


def r2(y, p):
    return 1 - ((y - p) ** 2).sum() / ((y - y.mean()) ** 2).sum()


def boot_ci(per_spel: dict, n: int = 1000) -> tuple[float, float, float]:
    ids = np.array(list(per_spel))
    v = np.array([per_spel[i] for i in ids])
    med = float(v[:, 0].sum() / v[:, 1].sum())
    bs = []
    for _ in range(n):
        val = v[RNG.integers(0, len(v), len(v))]
        bs.append(val[:, 0].sum() / val[:, 1].sum())
    return med, float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))


def momentum(tran, test, koef) -> tuple[dict, dict]:
    basta = None
    matt = {}
    for tau in (60, 120, 240):
        Xa, ya, _ = momentum_data(tran, koef, tau)
        m = LinearRegression(positive=True).fit(Xa, ya)
        r_full = r2(ya, m.predict(Xa))
        if basta is None or r_full > basta[1]:
            basta = (tau, r_full, m)
    tau, _, m = basta
    Xb, yb, ib = momentum_data(test, koef, tau)
    Xa, ya, _ = momentum_data(tran, koef, tau)
    bara_xg = LinearRegression().fit(Xa[:, [0]], ya)
    pb_full, pb_xg = m.predict(Xb), bara_xg.predict(Xb[:, [0]])
    # skillnad i kvadratfel per match (full minus bara xG), bootstrap per match
    per = {}
    for i, e_f, e_x in zip(ib, (yb - pb_full) ** 2, (yb - pb_xg) ** 2):
        a = per.setdefault(int(i), [0.0, 0])
        a[0] += e_f - e_x
        a[1] += 1
    d, lo, hi = boot_ci(per)
    matt = dict(tau=tau, r2_test=float(r2(yb, pb_full)), r2_test_bara_xg=float(r2(yb, pb_xg)),
                mse_skillnad=d, mse_skillnad_ki=[lo, hi], behall_alla=bool(hi < 0), punkter_test=int(len(yb)))
    if hi < 0:
        koef_m = dict(tau=tau, intercept=float(m.intercept_), w=dict(zip(list(MOM_FEAT) + ["pp"], map(float, m.coef_))))
    else:      # de övriga händelserna tillför inget mätbart: momentum = bara xG
        koef_m = dict(tau=tau, intercept=float(bara_xg.intercept_), w={"xg": float(bara_xg.coef_[0])})
    return koef_m, matt


# ---------------------------------------------------------------- live-vinstchans
def tillstand(ev, t):
    sit = "1551"
    for e in ev:
        if e["t"] > t:
            break
        sit = e["sit"] or sit
    return sit


def straffslut(ev, t) -> dict:
    """Ungefärlig återstående tid av utvisningar per lag (hemma/borta) vid tiden t (mindre straff slutar vid mål)."""
    aktiva = []
    for e in ev:
        if e["t"] > t:
            break
        if e["typ"] == "penalty" and e["dur"] in (2, 4, 5):
            aktiva.append([e["hem"], e["t"] + 60 * e["dur"], e["dur"]])
        elif e["typ"] == "goal":
            for a in aktiva:
                if a[2] in (2, 4) and a[0] != e["hem"] and a[1] > e["t"]:
                    a[1] = e["t"]
                    break
    ut = {True: 0, False: 0}
    for hem, slut, _ in aktiva:
        ut[hem] = max(ut[hem], max(0, slut - t))
    return ut


def styrka(spel: list[dict], K: float = 10.0) -> dict:
    """Lagens styrka före varje match ur tidigare matcher (inget läckage): mål framåt och bakåt i ordinarie tid per match,
    krympt mot ligasnittet med K matcher. Ger {match: (hemma-faktor, borta-faktor)} för måltakten."""
    gf, ga, n = {}, {}, {}
    tot, antal = 0.0, 0
    ut = {}
    for g in sorted(spel, key=lambda g: (g.get("datum") or "", g["id"])):
        ev = handelser(g)
        mh = sum(1 for e in ev if e["typ"] == "goal" and e["t"] < 3600 and e["hem"])
        ma = sum(1 for e in ev if e["typ"] == "goal" and e["t"] < 3600 and not e["hem"])
        snitt = tot / antal if antal else 2.9
        h, a = g["h"]["id"], g["a"]["id"]

        def f(d, lag):
            return (d.get(lag, 0.0) + K * snitt) / ((n.get(lag, 0) + K) * snitt)
        ut[g["id"]] = (f(gf, h) * f(ga, a), f(gf, a) * f(ga, h))
        for lag, fram, bak in ((h, mh, ma), (a, ma, mh)):
            gf[lag] = gf.get(lag, 0) + fram
            ga[lag] = ga.get(lag, 0) + bak
            n[lag] = n.get(lag, 0) + 1
        tot += mh + ma
        antal += 2
    return ut


def forbered(g: dict, koef: dict) -> dict:
    ev = handelser(g)
    skott = [(r["t"], r["hem"], xg_for(koef, r)) for r in skottrader(g)]
    return dict(id=g["id"], ev=ev, skott=skott, hem_vann=int((g["h"]["mal"] or 0) > (g["a"]["mal"] or 0)),
                mal=[(e["t"], e["hem"]) for e in ev if e["typ"] == "goal"])


def vinst_data(spel, rater, variant, k_xg, st):
    """Punkter varje minut i ordinarie tid: (match, p_hemma, utfall)."""
    ut = []
    for g in spel:
        mh_f, ma_f = st[g["id"]]
        ev = g["ev"]
        for t in range(0, 3600, 60):
            dh = sum(1 for tt, hem in g["mal"] if tt <= t and hem)
            da = sum(1 for tt, hem in g["mal"] if tt <= t and not hem)
            kvar = 3600 - t
            lh_r, la_r = rater["ev_h"] * mh_f, rater["ev_a"] * ma_f
            if variant == "C" and t > 0:
                xh = sum(x for tt, hem, x in g["skott"] if tt <= t and hem)
                xa = sum(x for tt, hem, x in g["skott"] if tt <= t and not hem)
                w = k_xg / (k_xg + t)
                lh_r = w * lh_r + (1 - w) * (xh / t) * rater["xg_till_mal"]
                la_r = w * la_r + (1 - w) * (xa / t) * rater["xg_till_mal"]
            muh, mua = lh_r * kvar, la_r * kvar
            if variant in ("B", "C"):
                l = lage(tillstand(ev, t), True)
                nyckel = f"{l['egna']}{l['mot']}{l['eget_mv']}{l['mot_mv']}"
                if nyckel != "5511" and nyckel in rater["lage"]:
                    s = straffslut(ev, t)
                    varar = max(s[True], s[False]) or 60
                    if l["eget_mv"] == 0 or l["mot_mv"] == 0:
                        varar = 60          # tom kasse: räknas som en minut i taget
                    varar = min(kvar, varar)
                    rh, ra = rater["lage"][nyckel]
                    muh += (rh * mh_f - lh_r) * varar
                    mua += (ra * ma_f - la_r) * varar
            ut.append((g["id"], p_vinst(dh - da, max(muh, 1e-6), max(mua, 1e-6), rater["q"]), g["hem_vann"]))
    return ut


def p_vinst(d, muh, mua, q):
    i = np.arange(0, 16)
    ph, pa = poisson.pmf(i, muh), poisson.pmf(i, mua)
    m = np.add.outer(i, -i) + d
    w = np.outer(ph, pa)
    return float(w[m > 0].sum() + q * w[m == 0].sum())


def rater_ur(spel):
    """Ligasnittets måltakt (mål per sekund) totalt och per numerärt läge, hemmalagets andel av förlängning/straffar och
    kvoten mål per xG."""
    tid, mal = {}, {}
    ot_h, ot_n = 0, 0
    for g in spel:
        ev = g["ev"]
        for a, b in zip(ev, ev[1:]):
            if a["t"] >= 3600:
                continue
            l = lage(a["sit"], True)
            k = f"{l['egna']}{l['mot']}{l['eget_mv']}{l['mot_mv']}"
            tid[k] = tid.get(k, 0) + max(0, min(b["t"], 3600) - a["t"])
        for e in ev:
            if e["typ"] == "goal" and e["t"] < 3600:
                l = lage(e["sit"], True)
                k = f"{l['egna']}{l['mot']}{l['eget_mv']}{l['mot_mv']}"
                mal.setdefault(k, [0, 0])[0 if e["hem"] else 1] += 1
        dh = sum(1 for t, h in g["mal"] if t < 3600 and h)
        da = sum(1 for t, h in g["mal"] if t < 3600 and not h)
        if dh == da:                    # oavgjort efter ordinarie tid: hemmalagets andel av förlängning och straffar
            ot_n += 1
            ot_h += g["hem_vann"]
    tot_t = sum(tid.values())
    xg_tot = sum(x for g in spel for t, h, x in g["skott"] if t < 3600)
    mal_tot = sum(1 for g in spel for t, h in g["mal"] if t < 3600)
    return dict(ev_h=sum(v[0] for v in mal.values()) / tot_t, ev_a=sum(v[1] for v in mal.values()) / tot_t,
                lage={k: (mal.get(k, [0, 0])[0] / tid[k], mal.get(k, [0, 0])[1] / tid[k]) for k in tid if tid[k] > 3 * 3600},
                q=ot_h / max(1, ot_n), xg_till_mal=mal_tot / max(xg_tot, 1e-9))


def vinstchans(tran, test, koef) -> tuple[dict, dict]:
    st = styrka(tran + test)
    tran_f = [forbered(g, koef) for g in tran]
    test_f = [forbered(g, koef) for g in test]
    rater = rater_ur(tran_f)
    bast_k, bast_ll = None, 9.0
    for k in (600, 1200, 2400, 4800, 9600):
        d = vinst_data(tran_f[::2], rater, "C", k, st)
        ll = log_loss([x[2] for x in d], np.clip([x[1] for x in d], 1e-6, 1 - 1e-6))
        if ll < bast_ll:
            bast_k, bast_ll = k, ll
    res = {v: vinst_data(test_f, rater, v, bast_k, st) for v in ("A", "B", "C")}

    def ll_per_spel(d):
        per = {}
        for i, p, y in d:
            p = min(max(p, 1e-6), 1 - 1e-6)
            a = per.setdefault(i, [0.0, 0])
            a[0] += -(y * math.log(p) + (1 - y) * math.log(1 - p))
            a[1] += 1
        return per

    ll = {v: ll_per_spel(d) for v, d in res.items()}

    def jamfor(a, b):
        return boot_ci({i: [ll[b][i][0] - ll[a][i][0], ll[a][i][1]] for i in ll[a]})
    totalt = {v: float(sum(x[0] for x in ll[v].values()) / sum(x[1] for x in ll[v].values())) for v in ll}
    b_a, c_b, c_a = jamfor("A", "B"), jamfor("B", "C"), jamfor("A", "C")
    valt = "A"
    if b_a[2] < 0:
        valt = "B"
        if c_b[2] < 0:
            valt = "C"
    elif c_a[2] < 0:
        valt = "C-utan-lage"
    # kalibrering för den valda varianten: tio lika stora grupper
    p = np.array([x[1] for x in res[valt[0]]])
    y = np.array([x[2] for x in res[valt[0]]])
    q = np.quantile(p, np.linspace(0, 1, 11))
    kal = [dict(p=float(p[(p >= q[i]) & (p <= q[i + 1])].mean()), utfall=float(y[(p >= q[i]) & (p <= q[i + 1])].mean()))
           for i in range(10)]
    matt = dict(log_loss=totalt, B_mot_A=list(b_a), C_mot_B=list(c_b), C_mot_A=list(c_a), k_xg=bast_k, valt=valt,
                punkter=len(res["A"]), matcher_test=len(test_f), kalibrering=kal)
    koef_v = dict(variant=valt, q=rater["q"], lage={k: [v[0] * 3600, v[1] * 3600] for k, v in rater["lage"].items()},
                  ev60=[rater["ev_h"] * 3600, rater["ev_a"] * 3600], k_xg=bast_k, xg_till_mal=rater["xg_till_mal"])
    return koef_v, matt


def main():
    from felodds import evaluate as Ev
    tran, test = las(TRAN), las(TEST)
    print(f"Matcher: träning {len(tran)}, test {len(test)}")
    koef, m_xg = xg_modell(tran, test)
    m_xg["gammal_regel_per_match_test"] = float(np.mean([gammal_regel(g) for g in test]))
    print("xG:", json.dumps({k: v for k, v in m_xg.items() if k != "kalibrering"}, ensure_ascii=False))
    koef_m, m_mom = momentum(tran, test, koef)
    print("Momentum:", json.dumps(m_mom, ensure_ascii=False))
    koef_v, m_vin = vinstchans(tran, test, koef)
    print("Vinstchans:", json.dumps(m_vin, ensure_ascii=False))
    UT.write_text(json.dumps(dict(xg=koef, typer=list(TYPER), avst=AVST, vink=VINK, farlig=m_xg["farlig_trosk"], momentum=koef_m,
                                  vinst=koef_v, matt=dict(xg=m_xg, momentum=m_mom, vinst=m_vin),
                                  tran=TRAN, test=TEST, matcher=[len(tran), len(test)]),
                             ensure_ascii=False, indent=1))
    log = Ev.VariantLog(ROOT / "data" / "varianter.json")
    log.add("nhl_live_momentum_alla_handelser", dict(avsnitt="57", nr=110), m_mom)
    log.add("nhl_live_vinst_numerart_lage", dict(avsnitt="57", nr=111), dict(B_mot_A=m_vin["B_mot_A"]))
    log.add("nhl_live_vinst_xg_i_matchen", dict(avsnitt="57", nr=112), dict(C_mot_B=m_vin["C_mot_B"], k=m_vin["k_xg"]))
    print(f"Sparat {UT.relative_to(ROOT)}")


# ---------------------------------------------------------------- vinstchans v2 (plan avsnitt 57, varianterna 113–115)
STEG = 10              # sekunder per steg i den bakåträknade tabellen
DMAX = 10              # målskillnad −10 … +10
KRYMP = 3600.0         # tänkt speltid som varje cell krymps mot lagets totala takt med (förregistrerat)
GRANSER = (1200, 2400, 3450, 3540, 3600)


def cell(t: float, d: int) -> str:
    """Period, målskillnad sedd från hemmalaget (±2 som tak) och slutfönster i period 3 (1 = sista minuten,
    2 = 60–150 s kvar) när ett lag ligger under med ett eller två mål."""
    p = min(3, int(t // 1200) + 1)
    dd = max(-2, min(2, d))
    e = 0
    if p == 3 and dd != 0:
        kvar = 3600 - t
        e = 1 if kvar <= 60 else 2 if kvar <= 150 else 0
    return f"{p}|{dd}|{e}"


def alla_celler() -> list[str]:
    ut = [f"{p}|{d}|0" for p in (1, 2, 3) for d in range(-2, 3)]
    return ut + [f"3|{d}|{e}" for d in (-2, -1, 1, 2) for e in (1, 2)]


def cellrater(spel: list[dict]) -> dict:
    """Måltakt (mål per sekund) per cell och lag, krympt mot lagets totala takt i ordinarie tid."""
    tid, gh, ga = {}, {}, {}
    for g in spel:
        ev = g["ev"]
        d = 0
        for a, b in zip(ev, ev[1:]):
            if a["typ"] == "goal" and a["t"] < 3600:
                d += 1 if a["hem"] else -1
            s, e = a["t"], min(b["t"], 3600)
            if s >= 3600 or e <= s:
                continue
            gr = [s] + [x for x in GRANSER if s < x < e] + [e]
            for u, v in zip(gr, gr[1:]):
                k = cell((u + v) / 2, d)
                tid[k] = tid.get(k, 0.0) + (v - u)
        d = 0
        for e in ev:
            if e["typ"] == "goal" and e["t"] < 3600:
                k = cell(e["t"] - 0.001, d)
                (gh if e["hem"] else ga)[k] = (gh if e["hem"] else ga).get(k, 0) + 1
                d += 1 if e["hem"] else -1
    tt = sum(tid.values())
    bh, ba = sum(gh.values()) / tt, sum(ga.values()) / tt
    celler = {k: [(gh.get(k, 0) + KRYMP * bh) / (tid.get(k, 0) + KRYMP), (ga.get(k, 0) + KRYMP * ba) / (tid.get(k, 0) + KRYMP),
                  tid.get(k, 0.0), gh.get(k, 0), ga.get(k, 0)] for k in alla_celler()}
    return dict(bas=[bh, ba], celler=celler)


def tabell(cr: dict, mh_f: float, ma_f: float, q: float) -> np.ndarray:
    """V[i, d+DMAX] = sannolikheten för hemmaseger med i*STEG sekunder spelade och målskillnaden d."""
    n = 3600 // STEG
    ds = np.arange(-DMAX, DMAX + 1)
    V = np.zeros((n + 1, len(ds)))
    V[n] = np.where(ds > 0, 1.0, np.where(ds < 0, 0.0, q))
    for i in range(n - 1, -1, -1):
        mitt = i * STEG + STEG / 2
        lh = np.array([cr["celler"][cell(mitt, int(d))][0] for d in ds]) * mh_f
        la = np.array([cr["celler"][cell(mitt, int(d))][1] for d in ds]) * ma_f
        ph, pa = 1 - np.exp(-lh * STEG), 1 - np.exp(-la * STEG)
        upp = np.append(V[i + 1][1:], V[i + 1][-1])
        ned = np.insert(V[i + 1][:-1], 0, V[i + 1][0])
        V[i] = (1 - ph) * (1 - pa) * V[i + 1] + ph * (1 - pa) * upp + pa * (1 - ph) * ned + ph * pa * V[i + 1]
    return V


def med_lage(V, t, d, rh, ra, varar):
    """E: ett pågående läge (powerplay, tom kasse) med takten rh/ra i `varar` sekunder, därefter tabellen."""
    n = max(1, int(round(varar / STEG)))
    i0 = t // STEG
    n = min(n, V.shape[0] - 1 - i0)
    dist = np.zeros(V.shape[1])
    dist[max(0, min(2 * DMAX, d + DMAX))] = 1.0
    ph, pa = 1 - math.exp(-rh * STEG), 1 - math.exp(-ra * STEG)
    for _ in range(n):
        upp = np.zeros_like(dist)
        upp[1:] = dist[:-1]
        upp[-1] += dist[-1]
        ned = np.zeros_like(dist)
        ned[:-1] = dist[1:]
        ned[0] += dist[0]
        dist = ((1 - ph) * (1 - pa) + ph * pa) * dist + ph * (1 - pa) * upp + pa * (1 - ph) * ned
    return float(dist @ V[i0 + n])


def vinst2_data(spel, cr, rater, st, variant):
    ut = []
    for g in spel:
        mh_f, ma_f = st[g["id"]]
        V = tabell(cr, mh_f, ma_f, rater["q"])
        ev = g["ev"]
        for t in range(0, 3600, 60):
            d = sum(1 if hem else -1 for tt, hem in g["mal"] if tt <= t and tt < 3600)
            p = float(V[t // STEG][max(0, min(2 * DMAX, d + DMAX))])
            if variant == "E":
                l = lage(tillstand(ev, t), True)
                nyckel = f"{l['egna']}{l['mot']}{l['eget_mv']}{l['mot_mv']}"
                if nyckel != "5511" and nyckel in rater["lage"]:
                    s = straffslut(ev, t)
                    varar = max(s[True], s[False]) or 60
                    if l["eget_mv"] == 0 or l["mot_mv"] == 0:
                        varar = 60
                    rh, ra = rater["lage"][nyckel]
                    p = med_lage(V, t, d, rh * mh_f, ra * ma_f, min(3600 - t, varar))
            ut.append((g["id"], p, g["hem_vann"], t))
    return ut


def _ll_per_spel(d):
    per = {}
    for i, p, y, *_ in d:
        p = min(max(p, 1e-6), 1 - 1e-6)
        a = per.setdefault(i, [0.0, 0])
        a[0] += -(y * math.log(p) + (1 - y) * math.log(1 - p))
        a[1] += 1
    return per


def _kal(d, n=10):
    p = np.array([x[1] for x in d])
    y = np.array([x[2] for x in d])
    q = np.quantile(p, np.linspace(0, 1, n + 1))
    ut = []
    for i in range(n):
        m = (p >= q[i]) & (p <= q[i + 1]) if i == n - 1 else (p >= q[i]) & (p < q[i + 1])
        if m.any():
            ut.append(dict(p=round(float(p[m].mean()), 4), utfall=round(float(y[m].mean()), 4), n=int(m.sum())))
    return ut


def _sent(d):
    """Kalibrering de sista fem minuterna, för punkter där matchen inte redan är avgjord (p mellan 2 och 98 %)."""
    s = [x for x in d if x[3] >= 3300 and 0.02 < x[1] < 0.98]
    if not s:
        return {}
    p = np.array([x[1] for x in s])
    y = np.array([x[2] for x in s])
    return dict(n=len(s), p=round(float(p.mean()), 4), utfall=round(float(y.mean()), 4),
                log_loss=round(float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6), labels=[0, 1])), 4), grupper=_kal(s, 5))


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def vinstchans_v2(tran, test, koef) -> tuple[dict, dict]:
    st = styrka(tran + test)
    tran_f = [forbered(g, koef) for g in tran]
    test_f = [forbered(g, koef) for g in test]
    rater = rater_ur(tran_f)
    cr = cellrater(tran_f)
    # A som förut, med tiden tillagd
    def med_t(d):
        return [(i, p, y, (k % 60) * 60) for k, (i, p, y) in enumerate(d)]
    A_test = med_t(vinst_data(test_f, rater, "A", 9600, st))
    A_tran = med_t(vinst_data(tran_f, rater, "A", 9600, st))
    D = vinst2_data(test_f, cr, rater, st, "D")
    E = vinst2_data(test_f, cr, rater, st, "E")
    # F: logistisk kalibrering av A de sista 20 minuterna, skattad på träningsdatan
    s_tr = [x for x in A_tran if x[3] >= 2400]
    lr = LogisticRegression(C=1e6, max_iter=1000).fit(logit(np.array([x[1] for x in s_tr]))[:, None], [x[2] for x in s_tr])
    a_f, b_f = float(lr.intercept_[0]), float(lr.coef_[0][0])
    F = [(i, (1 / (1 + math.exp(-(a_f + b_f * float(logit(np.array([p]))[0]))))) if t >= 2400 else p, y, t)
         for i, p, y, t in A_test]
    ll = {"A": _ll_per_spel(A_test), "D": _ll_per_spel(D), "E": _ll_per_spel(E), "F": _ll_per_spel(F)}

    def jamfor(a, b):
        return list(boot_ci({i: [ll[b][i][0] - ll[a][i][0], ll[a][i][1]] for i in ll[a]}))
    totalt = {v: float(sum(x[0] for x in ll[v].values()) / sum(x[1] for x in ll[v].values())) for v in ll}
    d_a, e_d, f_a = jamfor("A", "D"), jamfor("D", "E"), jamfor("A", "F")
    valt = "A"
    if d_a[2] < 0:
        valt = "E" if e_d[2] < 0 else "D"
    elif f_a[2] < 0:
        valt = "F"
    res = dict(A=A_test, D=D, E=E, F=F)
    matt = dict(log_loss=totalt, D_mot_A=d_a, E_mot_D=e_d, F_mot_A=f_a, valt=valt, matcher_test=len(test_f),
                punkter=len(A_test), F_koef=[a_f, b_f],
                kalibrering={v: _kal(res[v]) for v in res}, sista_fem={v: _sent(res[v]) for v in res},
                celler={k: dict(hemma60=round(v[0] * 3600, 3), borta60=round(v[1] * 3600, 3), timmar=round(v[2] / 3600, 1),
                                mal_h=v[3], mal_b=v[4]) for k, v in cr["celler"].items()})
    koef_v2 = dict(variant=valt, steg=STEG, dmax=DMAX, q=rater["q"], bas60=[cr["bas"][0] * 3600, cr["bas"][1] * 3600],
                   celler={k: [v[0] * 3600, v[1] * 3600] for k, v in cr["celler"].items()},
                   F=[a_f, b_f] if valt == "F" else None)
    return koef_v2, matt


def main_v2():
    from felodds import evaluate as Ev
    tran, test = las(TRAN), las(TEST)
    data = json.loads(UT.read_text(encoding="utf-8"))
    print(f"Matcher: träning {len(tran)}, test {len(test)}")
    koef_v2, m = vinstchans_v2(tran, test, data["xg"])
    print("Vinstchans v2:", json.dumps({k: v for k, v in m.items() if k not in ("kalibrering", "celler", "sista_fem")},
                                       ensure_ascii=False))
    print("Sista fem minuterna:", json.dumps(m["sista_fem"], ensure_ascii=False))
    data["vinst2"] = koef_v2
    data.setdefault("matt", {})["vinst2"] = m
    data["matcher_v2"] = [len(tran), len(test)]
    UT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    log = Ev.VariantLog(ROOT / "data" / "varianter.json")
    log.add("nhl_live_vinst_tillstand", dict(avsnitt="57", nr=113), dict(D_mot_A=m["D_mot_A"]))
    log.add("nhl_live_vinst_tillstand_lage", dict(avsnitt="57", nr=114), dict(E_mot_D=m["E_mot_D"]))
    log.add("nhl_live_vinst_kalibrering_sent", dict(avsnitt="57", nr=115), dict(F_mot_A=m["F_mot_A"], koef=m["F_koef"]))
    print(f"Valt: {m['valt']}. Sparat {UT.relative_to(ROOT)}")


if __name__ == "__main__":
    if "--vinst2" in sys.argv:
        main_v2()
    else:
        main()
