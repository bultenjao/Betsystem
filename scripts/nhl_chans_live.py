"""Chans live för hockeyns lagskott och matchskott på mål (plan avsnitt 60, version 20, varianterna 125–127).

Förregistrerat i docs/utveckling-plan.md avsnitt 60 innan någon siffra räknades. Träning: grundserien 2025/26,
prov: grundserien 2026/27 hittills. Data: NHL:s play-by-play (data/raw/nhl_pbp/) och skottmodellen före matchen.

    python3 scripts/nhl_chans_live.py

Skriver data/nhl_chans_live.json (parametrarna sidan använder och provets resultat) och loggar varianterna.
"""
from __future__ import annotations

import gzip
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson

ROT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROT))
sys.path.insert(0, str(ROT / "scripts"))

from felodds import evaluate as E  # noqa: E402
from felodds import skottmodell as S  # noqa: E402

PBP = ROT / "data" / "raw" / "nhl_pbp"
UT = ROT / "data" / "nhl_chans_live.json"
VARIANTER = ROT / "data" / "varianter.json"
TRAN, PROV = "20252026", "20262027"
MAXN = 130                              # högsta antal skott som räknas i fördelningarna
DIFFS = (-2, -1, 0, 1, 2)
N_BOOT = 1000
MAX_KAL = 0.03
MIN_GRUPP = 500


def sek(tid: str) -> int:
    m, s = str(tid or "0:0").split(":")
    return int(m) * 60 + int(s)


def las_pbp(sasong: str) -> list[dict]:
    """En post per grundseriematch: skott på mål och mål med tid (sekunder från start, förlängning efter 3600)."""
    ut = []
    with gzip.open(PBP / f"{sasong}.jsonl.gz", "rt") as f:
        for rad in f:
            d = json.loads(rad)
            if d.get("typ") != 2:
                continue
            hid, aid = d["h"]["id"], d["a"]["id"]
            skott, mal = [], []
            for p in d["plays"]:
                if p.get("pt") == "SO" or p.get("t") not in ("shot-on-goal", "goal"):
                    continue
                if p.get("lag") not in (hid, aid):
                    continue
                t = (int(p["p"]) - 1) * 1200 + sek(p.get("tid"))
                sida = 0 if p["lag"] == hid else 1
                skott.append((t, sida))
                if p["t"] == "goal":
                    mal.append((t, sida))
            ut.append(dict(id=int(d["id"]), datum=d["datum"], h=d["h"]["ab"], a=d["a"]["ab"], skott=sorted(skott),
                           mal=sorted(mal), ot=d.get("sista") in ("OT", "SO")))
    return ut


def forvantan(matcher: list[dict]) -> dict[int, tuple[float, float, float]]:
    """Skottmodellens väntade skott före varje match (mu_h, mu_a, k), med äldre säsonger som uppvärmning."""
    from backtest_nhl import load_games
    from felodds.moneypuck import attach
    g = attach(load_games(), ROT / "data" / "raw").dropna(subset=["hsog", "asog"])
    forst = min(m["datum"] for m in matcher)
    g = g[pd.to_datetime(g["date"]) < pd.Timestamp(forst)][["date", "home", "away", "hsog", "asog"]].copy()
    g["id"] = -1
    pbp = pd.DataFrame([dict(date=pd.Timestamp(m["datum"]), home=m["h"], away=m["a"], id=m["id"],
                             hsog=float(sum(1 for _, s in m["skott"] if s == 0)),
                             asog=float(sum(1 for _, s in m["skott"] if s == 1))) for m in matcher])
    alla = pd.concat([g.assign(date=pd.to_datetime(g["date"])), pbp], ignore_index=True).sort_values(["date", "id"])
    w = S.walk_forward(alla[["date", "home", "away", "hsog", "asog"]].reset_index(drop=True))
    w["id"] = alla["id"].to_numpy()
    return {int(r.id): (float(r.mu_h), float(r.mu_a), float(r.k)) for r in w.itertuples() if r.id > 0}


def lage(m: dict, t: int) -> tuple[list[int], int]:
    """Skott per lag och målskillnad (hemma − borta) efter t sekunder."""
    n = [0, 0]
    for tt, s in m["skott"]:
        if tt < t:
            n[s] += 1
    d = sum(1 if s == 0 else -1 for tt, s in m["mal"] if tt < t)
    return n, d


def tid_kvar_per_period(t: int) -> list[tuple[int, float]]:
    """[(period, sekunder kvar i perioden)] för ordinarie tid efter t sekunder."""
    ut = []
    for p in (1, 2, 3):
        a, b = (p - 1) * 1200, p * 1200
        kvar = max(0, b - max(a, t))
        if kvar:
            ut.append((p, float(kvar)))
    return ut


def tid_gangen_per_period(t: int) -> list[tuple[int, float]]:
    return [(p, float(min(1200, max(0, t - (p - 1) * 1200)))) for p in (1, 2, 3) if t > (p - 1) * 1200]


# ---------- skattning på träningen ----------

def skatta(tran: list[dict], fv: dict) -> dict:
    # förlängning: skott per lag i förlängning, och chansen att nå förlängning per |målskillnad| och femminutersfönster
    ot_skott, ot_n = 0, 0
    tab = np.zeros((4, 12, 2))          # |diff| 0..3+, fönster 0..11, [antal, till förlängning]
    for m in tran:
        if m["ot"]:
            ot_n += 1
            ot_skott += sum(1 for t, _ in m["skott"] if t >= 3600)
        for minut in range(1, 60):
            _, d = lage(m, minut * 60)
            tab[min(abs(d), 3), (minut - 1) // 5] += (1, 1 if m["ot"] else 0)
    m_ot = ot_skott / ot_n / 2 if ot_n else 2.0
    # utjämnat (en tänkt match på ligans andel per cell)
    snitt = tab[:, :, 1].sum() / tab[:, :, 0].sum()
    p_ot = ((tab[:, :, 1] + snitt * 5) / (tab[:, :, 0] + 5)).round(4)
    # I: faktor per period och ställning sedd från laget, takt = mu/3600 per sekund
    obs = np.zeros((3, 5))
    exp = np.zeros((3, 5))
    for m in tran:
        if m["id"] not in fv:
            continue
        mu = fv[m["id"]][:2]
        handelser = sorted(set([0, 1200, 2400, 3600] + [t for t, _ in m["mal"] if t < 3600]))
        for a, b in zip(handelser[:-1], handelser[1:]):
            if b <= a:
                continue
            p = min(3, a // 1200 + 1)
            _, d = lage(m, a + 1 if a else 0)
            for sida in (0, 1):
                dd = int(np.clip(d if sida == 0 else -d, -2, 2)) + 2
                exp[p - 1, dd] += mu[sida] / 3600 * (b - a)
                obs[p - 1, dd] += sum(1 for t, s in m["skott"] if a <= t < b and s == sida)
    faktor = ((obs + 50) / (exp + 50)).round(4)           # krympt mot 1 med 50 tänkta skott
    return dict(m_ot=round(float(m_ot), 4), p_ot=p_ot.tolist(), faktor=faktor.tolist())


def p_till_ot(par: dict, t: int, d: int) -> float:
    if t >= 3600:
        return 1.0 if d == 0 else 0.0
    return float(par["p_ot"][min(abs(d), 3)][min(11, max(0, (t // 60 - 1) // 5))])


# ---------- modellerna ----------

def pmf_nb(r: float, medel: float) -> np.ndarray:
    x = np.arange(MAXN)
    if medel <= 1e-9:
        v = np.zeros(MAXN)
        v[0] = 1.0
        return v
    return nbinom.pmf(x, r, r / (r + medel))


def kvar_lag(modell: str, par: dict, mu: float, k: float, n: int, t: int, d_lag: int) -> np.ndarray:
    """Fördelning för lagets återstående skott i ordinarie tid efter t sekunder."""
    if t >= 3600:
        v = np.zeros(MAXN)
        v[0] = 1.0
        return v
    f_kvar, f_gangen = (3600 - t) / 3600, t / 3600
    if modell == "G":
        return pmf_nb(max(k * f_kvar, 1e-6), mu * f_kvar)
    if modell == "H":
        e0, er = mu * f_gangen, mu * f_kvar
    else:   # I: förväntan viktad med faktorn per period och ställning (ställningen antas bestå)
        dd = int(np.clip(d_lag, -2, 2)) + 2
        e0 = sum(mu / 3600 * s * par["faktor"][p - 1][dd] for p, s in tid_gangen_per_period(t))
        er = sum(mu / 3600 * s * par["faktor"][p - 1][dd] for p, s in tid_kvar_per_period(t))
    r = k + n
    return pmf_nb(r, r / (k + e0) * er)


def med_ot(pmf: np.ndarray, p_ot: float, m_ot: float) -> np.ndarray:
    if p_ot <= 0:
        return pmf
    ot = (1 - p_ot) * np.eye(1, MAXN)[0] + p_ot * poisson.pmf(np.arange(MAXN), m_ot)
    return np.convolve(pmf, ot)[:MAXN]


def svans(pmf: np.ndarray, n: int, linjer) -> np.ndarray:
    """P(n + återstående > linje) för varje linje."""
    cdf = np.cumsum(pmf)
    ut = []
    for L in linjer:
        behov = int(np.floor(L)) + 1 - n            # minst så många till
        ut.append(1.0 if behov <= 0 else float(max(0.0, 1 - cdf[min(behov - 1, MAXN - 1)])))
    return np.clip(np.array(ut), 1e-6, 1 - 1e-6)


def prognoser(m: dict, fv: tuple, par: dict, t: int) -> dict:
    """{(modell, mal): array över linjerna}, mal = 'h', 'a' eller 'tot'."""
    mu_h, mu_a, k = fv
    n, d = lage(m, t)
    pot = p_till_ot(par, t, d)
    ut = {}
    for modell in ("G", "H", "I"):
        rh = kvar_lag(modell, par, mu_h, k, n[0], t, d)
        ra = kvar_lag(modell, par, mu_a, k, n[1], t, -d)
        ut[(modell, "h")] = svans(med_ot(rh, pot, par["m_ot"]), n[0], S.LINJER_LAG)
        ut[(modell, "a")] = svans(med_ot(ra, pot, par["m_ot"]), n[1], S.LINJER_LAG)
        tot = np.convolve(rh, ra)[:MAXN]
        ut[(modell, "tot")] = svans(med_ot(tot, pot, 2 * par["m_ot"]), n[0] + n[1], S.LINJER_TOTAL)
    return ut


def fore(fv: tuple) -> dict:
    mu_h, mu_a, k = fv
    return {"h": np.array([S.p_over(mu_h, k, L) for L in S.LINJER_LAG]),
            "a": np.array([S.p_over(mu_a, k, L) for L in S.LINJER_LAG]),
            "tot": np.array([S.p_over_total(mu_h, mu_a, k, 0.0, L) for L in S.LINJER_TOTAL])}


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def kalibrering(p: np.ndarray, y: np.ndarray) -> list[dict]:
    g = np.minimum((p * 10).astype(int), 9)
    return [dict(grupp=f"{i * 10}-{i * 10 + 10} %", n=int((g == i).sum()), prognos=float(p[g == i].mean()),
                 utfall=float(y[g == i].mean())) for i in range(10) if (g == i).sum()]


def main() -> int:
    warnings.filterwarnings("ignore")
    tran, prov = las_pbp(TRAN), las_pbp(PROV)
    # kontroll mot NHL:s lagstatistik per match
    tg = json.loads((ROT / "data" / "raw" / "nhl_team_games_20262027.json").read_text())
    officiell = {(r["gameId"], r["homeRoad"]): r["shotsForPerGame"] for r in tg}
    jmf = [(sum(1 for _, s in m["skott"] if s == i), officiell.get((m["id"], hr)))
           for m in prov for i, hr in ((0, "H"), (1, "R")) if (m["id"], hr) in officiell]
    lika = sum(1 for a, b in jmf if b is not None and a == round(b))
    print(f"Kontroll mot NHL:s lagstatistik: {lika} av {len(jmf)} lag-matcher har samma antal skott på mål.")
    fv = forvantan(tran + prov)
    par = skatta(tran, fv)
    print(f"Träning: {len(tran)} matcher. Skott i förlängning per lag {par['m_ot']:.2f}.")
    rader = []
    for m in prov:
        if m["id"] not in fv:
            continue
        f0 = fore(fv[m["id"]])
        tot_slut = len(m["skott"])
        slut = [sum(1 for _, s in m["skott"] if s == 0), sum(1 for _, s in m["skott"] if s == 1)]
        for minut in range(1, 61):
            pr = prognoser(m, fv[m["id"]], par, minut * 60)
            for mal, linjer, y_n in (("h", S.LINJER_LAG, slut[0]), ("a", S.LINJER_LAG, slut[1]), ("tot", S.LINJER_TOTAL, tot_slut)):
                y = (y_n > np.array(linjer)).astype(float)
                for j in range(len(linjer)):
                    rader.append((m["id"], minut, mal, f0[mal][j], pr[("G", mal)][j], pr[("H", mal)][j], pr[("I", mal)][j], y[j]))
    df = pd.DataFrame(rader, columns=["id", "minut", "mal", "fore", "G", "H", "I", "y"])
    y = df["y"].to_numpy()
    L = {c: ll(df[c].to_numpy(), y) for c in ("fore", "G", "H", "I")}

    def jmf_(a, b, mask=None):
        mk = np.ones(len(df), bool) if mask is None else mask
        r = E.paired_diff_test_cluster(L[b][mk], L[a][mk], df["id"].to_numpy()[mk], n_boot=N_BOOT)
        return [float(-r["diff"]), float(-r["ki_hog"]), float(-r["ki_lag"])]    # a − b, negativt = a bättre
    res = dict(matcher_prov=int(df["id"].nunique()), punkter=int(len(df)),
               log_loss={c: float(L[c].mean()) for c in L},
               G_mot_fore=jmf_("G", "fore"), H_mot_G=jmf_("H", "G"), I_mot_H=jmf_("I", "H"), I_mot_G=jmf_("I", "G"),
               H_mot_fore=jmf_("H", "fore"), I_mot_fore=jmf_("I", "fore"))
    vald = "G"
    if res["H_mot_G"][2] < 0:
        vald = "H"
    if res[f"I_mot_{vald}"][2] < 0:
        vald = "I"
    kal = kalibrering(df[vald].to_numpy(), y)
    kal_ok = all(abs(g["prognos"] - g["utfall"]) <= MAX_KAL for g in kal if g["n"] >= MIN_GRUPP)
    mot_fore = res[f"{vald}_mot_fore"]
    godkand = bool(mot_fore[2] < 0 and kal_ok)
    sent = df["minut"].to_numpy() >= 50
    res.update(vald=vald, godkand=godkand, kalibrering=kal, kalibrering_ok=kal_ok,
               sista_tio=dict(log_loss={c: float(L[c][sent].mean()) for c in L}, vald_mot_fore=jmf_(vald, "fore", sent),
                              kalibrering=kalibrering(df[vald].to_numpy()[sent], y[sent])),
               per_mal={mal: {c: float(L[c][df["mal"].to_numpy() == mal].mean()) for c in L} for mal in ("h", "a", "tot")})
    ut = dict(version=20, avsnitt="60", kalla="NHL.com (play-by-play) och MoneyPuck.com", modell=vald if godkand else None,
              parametrar=par, maxn=MAXN, prov=res)
    UT.write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")
    v = json.loads(VARIANTER.read_text(encoding="utf-8"))
    namn = {"nhl_chans_live_G": 125, "nhl_chans_live_H": 126, "nhl_chans_live_I": 127}
    v = [x for x in v if x.get("namn") not in namn]
    v += [dict(namn="nhl_chans_live_G", parametrar=dict(avsnitt="60", nr=125), matt=dict(G_mot_fore=res["G_mot_fore"])),
          dict(namn="nhl_chans_live_H", parametrar=dict(avsnitt="60", nr=126), matt=dict(H_mot_G=res["H_mot_G"])),
          dict(namn="nhl_chans_live_I", parametrar=dict(avsnitt="60", nr=127), matt=dict(I_mot_H=res["I_mot_H"], I_mot_G=res["I_mot_G"]))]
    VARIANTER.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Prov: {res['matcher_prov']} matcher, {res['punkter']} punkter. Log loss: " +
          ", ".join(f"{c} {x:.4f}" for c, x in res["log_loss"].items()))
    for k_ in ("G_mot_fore", "H_mot_G", "I_mot_H", "I_mot_G"):
        d, a, b = res[k_]
        print(f"  {k_}: {d:+.4f} [{a:+.4f}; {b:+.4f}]")
    print(f"Vald: {vald}. Kalibrering ok: {kal_ok}. Godkänd: {godkand}.")
    for g in kal:
        print(f"  {g['grupp']:>9}: n={g['n']:6d} prognos {g['prognos']:.3f} utfall {g['utfall']:.3f}")
    print(f"Sista tio minuterna: {res['sista_tio']['log_loss']}, vald mot före {res['sista_tio']['vald_mot_fore']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
