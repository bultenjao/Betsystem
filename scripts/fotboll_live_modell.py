"""Vinstchans live i fotboll: skattning och prov (plan avsnitt 58, version 18, varianterna 116–118).

    python3 scripts/fotboll_live_modell.py data/fotboll_historik data/fotboll_lineups

Skriver `data/fotboll_live.json` (parametrarna som sidan läser och provets mått) och lägger varianterna i
`data/varianter.json`. Träning 2021/22–2024/25, prov 2025/26 och 2026/27 hittills.
"""
from __future__ import annotations

import gzip
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROT))
from felodds import fotboll_live as FL  # noqa: E402
from felodds import startelvor as SE  # noqa: E402

LIGOR = ("E1", "F1", "SP1")
EXTRA = ("E0", "I1", "D1")      # plan avsnitt 59: skattas och prövas var för sig
API_KOD = {**SE.LIGA_KOD, "premierleague": "E0", "seriea": "I1", "bundesliga": "D1"}
TRAN = ("2122", "2223", "2324", "2425")
PROV = ("2526", "2627")
UT = ROT / "data" / "fotboll_live.json"
VARIANTER = ROT / "data" / "varianter.json"


def _minut(s) -> int | None:
    s = str(s or "").strip()
    if "+" in s:
        s = s.split("+")[0]
    return int(s) if s.isdigit() else None


def las_fd(mapp: Path, ligor=LIGOR) -> pd.DataFrame:
    delar = []
    for f in sorted(mapp.glob("*_*.csv")):
        liga, sas = f.stem.split("_")[:2]
        if liga not in ligor or sas not in TRAN + PROV:
            continue
        d = pd.read_csv(f, encoding="latin-1", on_bad_lines="skip")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            d["datum"] = pd.to_datetime(d["Date"], dayfirst=True, errors="coerce")
        d = d.rename(columns={"HomeTeam": "home", "AwayTeam": "away", "FTHG": "hg", "FTAG": "ag"})

        def kol(*namn):
            for n in namn:
                if n in d.columns:
                    return pd.to_numeric(d[n], errors="coerce")
            return pd.Series(np.nan, index=d.index)
        x = pd.DataFrame(dict(liga=liga, sasong=sas, datum=d["datum"], home=d["home"], away=d["away"],
                              hg=pd.to_numeric(d["hg"], errors="coerce"), ag=pd.to_numeric(d["ag"], errors="coerce"),
                              oh=kol("PSCH"), od=kol("PSCD"), oa=kol("PSCA"), oo=kol("PC>2.5"), ou=kol("PC<2.5"),
                              bh=kol("B365CH"), bd=kol("B365CD"), ba=kol("B365CA"), bo=kol("B365C>2.5"), bu=kol("B365C<2.5")))
        delar.append(x)
    d = pd.concat(delar, ignore_index=True).dropna(subset=["datum", "home", "away", "hg", "ag"])
    return d.reset_index(drop=True)


def las_handelser(mapp: Path) -> pd.DataFrame:
    rader = []
    for f in sorted(mapp.glob("*_*.json.gz")):
        namn, ar = f.name.split(".")[0].rsplit("_", 1)
        if namn not in API_KOD:
            continue
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            matcher = json.load(fh)
        for e in matcher:
            hg, ag = SE._int(e.get("match_hometeam_ft_score")), SE._int(e.get("match_awayteam_ft_score"))
            steg = str(e.get("stage_name") or "").lower()
            if hg is None or ag is None or any(x in steg for x in ("play", "relegation", "final")):
                continue
            mh, ma = [], []
            for g in e.get("goalscorer") or []:
                m = _minut(g.get("time"))
                if m is None or m > 90:
                    continue
                if g.get("home_scorer"):
                    mh.append(max(1, m))
                elif g.get("away_scorer"):
                    ma.append(max(1, m))
            if len(mh) != hg or len(ma) != ag:            # målen stämmer inte med resultatet: hoppa över matchen
                continue
            rh, ra = [], []
            for k in e.get("cards") or []:
                if "red" not in str(k.get("card", "")).lower():
                    continue
                m = _minut(k.get("time"))
                if m is None:
                    continue
                (rh if k.get("home_fault") else ra).append(min(90, max(1, m)))
            rader.append(dict(liga=API_KOD[namn], sasong=f"{int(ar) % 100:02d}{(int(ar) + 1) % 100:02d}",
                              datum=pd.Timestamp(e["match_date"]), match_id=str(e.get("match_id")),
                              home_id=str(e.get("match_hometeam_id")), away_id=str(e.get("match_awayteam_id")),
                              hg=hg, ag=ag, mh=sorted(mh), ma=sorted(ma), rh=sorted(rh), ra=sorted(ra)))
    return pd.DataFrame(rader)


def koppla(fd: pd.DataFrame, ev: pd.DataFrame) -> pd.DataFrame:
    namn = SE.lagnamn(ev, fd)
    ev = ev.assign(home=[namn.get((l, i)) for l, i in zip(ev["liga"], ev["home_id"])],
                   away=[namn.get((l, i)) for l, i in zip(ev["liga"], ev["away_id"])]).dropna(subset=["home", "away"])
    m = fd.reset_index().merge(ev[["liga", "home", "away", "datum", "hg", "ag", "mh", "ma", "rh", "ra"]]
                               .rename(columns={"datum": "datum_ev", "hg": "hg_ev", "ag": "ag_ev"}),
                               on=["liga", "home", "away"])
    m = m[((m["datum_ev"] - m["datum"]).abs() <= pd.Timedelta(days=2)) & (m["hg"] == m["hg_ev"]) & (m["ag"] == m["ag_ev"])]
    return m.drop_duplicates("index").drop(columns=["index", "datum_ev", "hg_ev", "ag_ev"]).reset_index(drop=True)


def marknad(d: pd.DataFrame, total: dict, med_over: bool = True) -> pd.DataFrame:
    """Lagens väntade mål före matchen ur Pinnacles slutodds (annars Bet365)."""
    lh, la, kalla = [], [], []
    for r in d.itertuples():
        o = (r.oh, r.od, r.oa) if all(x == x and x > 1 for x in (r.oh, r.od, r.oa)) else (r.bh, r.bd, r.ba)
        if not all(x == x and x > 1 for x in o):
            lh.append(np.nan); la.append(np.nan); kalla.append(None)
            continue
        ph, _, pa = FL.utan_marginal(*o)
        ov = None
        if med_over:
            for a, b in ((r.oo, r.ou), (r.bo, r.bu)):
                if a == a and b == b and a > 1 and b > 1:
                    ov = FL.utan_marginal(a, b)[0]
                    break
        x, y = FL.lambdas(ph, pa, ov, total[r.liga])
        lh.append(x); la.append(y); kalla.append("1x2+ou" if ov is not None else "1x2")
    return d.assign(lh=lh, la=la, kalla=kalla).dropna(subset=["lh", "la"])


def tillstand(r, t: int) -> tuple[int, int, int, int]:
    h = sum(1 for m in r.mh if m <= t)
    a = sum(1 for m in r.ma if m <= t)
    return h, a, sum(1 for m in r.rh if m <= t), sum(1 for m in r.ra if m <= t)


# ---------- B: takt per kvart, ställning och röda kort (Poissonregression med A:s takt som utgångspunkt) ----------
FEAT = [f"kv{i}" for i in range(FL.SEGMENT)] + ["leder1", "leder2", "under1", "under2", "farre", "fler"]


def _x(seg: int, egen_minus_mot: int, roda_diff: int) -> np.ndarray:
    v = np.zeros(len(FEAT))
    v[seg] = 1
    d = egen_minus_mot
    if d == 1:
        v[6] = 1
    elif d >= 2:
        v[7] = 1
    elif d == -1:
        v[8] = 1
    elif d <= -2:
        v[9] = 1
    if roda_diff > 0:
        v[10] = 1
    elif roda_diff < 0:
        v[11] = 1
    return v


def skatta_b(tr: pd.DataFrame) -> np.ndarray:
    X, y, off = [], [], []
    for r in tr.itertuples():
        for m in range(1, FL.MINUTER + 1):
            h, a, rh, ra = tillstand(r, m - 1)
            s = FL.segment(m)
            X.append(_x(s, h - a, rh - ra)); y.append(r.mh.count(m)); off.append(np.log(r.lh / FL.MINUTER))
            X.append(_x(s, a - h, ra - rh)); y.append(r.ma.count(m)); off.append(np.log(r.la / FL.MINUTER))
    X, y, off = np.array(X), np.array(y, float), np.array(off)
    b = np.zeros(X.shape[1])
    for _ in range(30):                                  # Newton (IRLS) för Poisson med offset
        mu = np.exp(X @ b + off)
        g = X.T @ (y - mu)
        H = X.T @ (X * mu[:, None]) + 1e-6 * np.eye(X.shape[1])
        steg = np.linalg.solve(H, g)
        b += steg
        if np.abs(steg).max() < 1e-8:
            break
    return b


def takt_b(b: np.ndarray, lh: float, la: float, rd: int):
    n = FL.MAXMAL + 1
    hh, aa = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    d = hh - aa
    cache = {}

    def mult(seg, dd, rdiff):
        return np.exp(_x(seg, dd, rdiff) @ b)
    for seg in range(FL.SEGMENT):
        mh = np.vectorize(lambda x: mult(seg, int(x), rd))(d)
        ma = np.vectorize(lambda x: mult(seg, int(-x), -rd))(d)
        cache[seg] = (lh / FL.MINUTER * mh, la / FL.MINUTER * ma)
    return lambda m: cache[FL.segment(m)]


def takt_konstant(lh: float, la: float):
    n = FL.MAXMAL + 1
    rh, ra = np.full((n, n), lh / FL.MINUTER), np.full((n, n), la / FL.MINUTER)
    return lambda m: (rh, ra)


def prognoser(d: pd.DataFrame, typ: str, b=None, rho: float = 0.0, snitt=None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """P (n × 3), utfall (n) och match-index (n) för en punkt per minut 0–89."""
    P, Y, M = [], [], []
    for i, r in enumerate(d.itertuples()):
        lh, la = (snitt[r.liga] if typ == "bas" else (r.lh, r.la))
        y = 0 if r.hg > r.ag else (1 if r.hg == r.ag else 2)
        pkt = [(t, *tillstand(r, t)) for t in range(FL.MINUTER)]
        grupper: dict[int, list] = {}
        for p in pkt:
            grupper.setdefault(p[3] - p[4] if typ == "b" else 0, []).append(p)
        svar = {}
        for rd, lista in grupper.items():
            takt = takt_b(b, lh, la, rd) if typ == "b" else takt_konstant(lh, la)
            svar.update({(rd, k): v for k, v in FL.baklanges(takt, rho, lh, la, [(t, h, a) for t, h, a, _, _ in lista]).items()})
        for t, h, a, rh, ra in pkt:
            P.append(svar[(rh - ra if typ == "b" else 0, (t, h, a))]); Y.append(y); M.append(i)
    return np.array(P), np.array(Y), np.array(M)


def logloss(P, Y):
    return -np.log(np.clip(P[np.arange(len(Y)), Y], 1e-12, 1))


def bootstrap(diff_per_punkt, M, n=1000, seed=7):
    per = pd.Series(diff_per_punkt).groupby(M).agg(["sum", "count"])
    s, c = per["sum"].to_numpy(), per["count"].to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(s), size=(n, len(s)))
    v = s[idx].sum(1) / c[idx].sum(1)
    return float(s.sum() / c.sum()), float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))


def kalibrering(P, Y, k=0):
    p = P[:, k]
    y = (Y == k).astype(float)
    g = pd.qcut(p, 10, labels=False, duplicates="drop")
    return [[round(float(p[g == i].mean()), 4), round(float(y[g == i].mean()), 4), int((g == i).sum())] for i in np.unique(g)]


def main(argv):
    fd = las_fd(Path(argv[0]))
    ev = las_handelser(Path(argv[1]))
    d = koppla(fd, ev)
    tr0 = d[d["sasong"].isin(TRAN)]
    snitt = {l: (float(g["hg"].mean()), float(g["ag"].mean())) for l, g in tr0.groupby("liga")}
    total = {l: a + b for l, (a, b) in snitt.items()}
    d = marknad(d, total)
    tr, te = d[d["sasong"].isin(TRAN)].reset_index(drop=True), d[d["sasong"].isin(PROV)].reset_index(drop=True)
    print(f"kopplade matcher: träning {len(tr)}, prov {len(te)}; källa prov: {te['kalla'].value_counts().to_dict()}")

    b = skatta_b(tr)
    print("B:", dict(zip(FEAT, np.round(np.exp(b), 3))))

    res = {}
    for namn, typ in (("bas", "bas"), ("A", "a"), ("B", "b")):
        P, Y, M = prognoser(te, typ, b=b, snitt=snitt)
        res[namn] = (P, Y, M, logloss(P, Y))
        print(namn, round(float(res[namn][3].mean()), 4))
    M = res["A"][2]
    a_bas = bootstrap(res["A"][3] - res["bas"][3], M)
    b_a = bootstrap(res["B"][3] - res["A"][3], M)
    visas = "A" if a_bas[2] < 0 else None
    if visas and b_a[2] < 0:
        visas = "B"
    bast = visas or "A"

    # C: Dixon–Coles ρ på den som visas (annars A), skattad på träningsdatan (var tredje match, för tidens skull)
    sub = tr.iloc[::3].reset_index(drop=True)
    typ = "b" if bast == "B" else "a"
    rhos = np.round(np.arange(-0.20, 0.101, 0.04), 2)
    ll = {}
    for r_ in rhos:
        P, Y, _ = prognoser(sub, typ, b=b, rho=float(r_))
        ll[float(r_)] = float(logloss(P, Y).mean())
    rho = min(ll, key=ll.get)
    P, Y, _ = prognoser(te, typ, b=b, rho=rho)
    res["C"] = (P, Y, M, logloss(P, Y))
    c_bast = bootstrap(res["C"][3] - res[bast][3], M)
    print("rho", rho, ll)
    if visas and c_bast[2] < 0:
        visas = "C"

    # minut 0 mot marknadens eget pris och den del där bara 1X2 används
    t0 = (np.arange(len(M)) % FL.MINUTER) == 0
    mark = []
    for r in te.itertuples():
        o = (r.oh, r.od, r.oa) if all(x == x and x > 1 for x in (r.oh, r.od, r.oa)) else (r.bh, r.bd, r.ba)
        mark.append(FL.utan_marginal(*o))
    mark = np.array(mark)
    ll_mark = float(logloss(mark, res["A"][1][t0]).mean())
    te1 = marknad(te.drop(columns=["lh", "la", "kalla"]), total, med_over=False)
    P1, Y1, M1 = prognoser(te1, "a")
    a1 = float(logloss(P1, Y1).mean())

    matt = {
        "traning": int(len(tr)), "prov": int(len(te)), "punkter": int(len(M)),
        "log_loss": {k: round(float(v[3].mean()), 5) for k, v in res.items()},
        "A_mot_bas": a_bas, "B_mot_A": b_a, f"C_mot_{bast}": c_bast, "rho": rho,
        "minut0": {k: round(float(v[3][t0].mean()), 5) for k, v in res.items()} | {"marknaden": round(ll_mark, 5)},
        "A_bara_1x2": round(a1, 5),
        "kalibrering_hemma": {k: kalibrering(v[0], v[1], 0) for k, v in res.items() if k in ("A", "B")},
        "visas": visas,
    }
    print(json.dumps(matt, ensure_ascii=False, indent=1)[:3000])
    ut = {"version": 18, "visas": visas, "snitt": {l: [round(a, 4), round(b_, 4)] for l, (a, b_) in snitt.items()},
          "total": {l: round(v, 4) for l, v in total.items()}, "rho": rho if visas == "C" else 0.0,
          "b": dict(zip(FEAT, [round(float(x), 5) for x in b])) if visas in ("B", "C") and bast == "B" else None,
          "matt": matt}
    UT.write_text(json.dumps(ut, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    v = json.loads(VARIANTER.read_text(encoding="utf-8"))
    v = [x for x in v if x.get("parametrar", {}).get("nr") not in (116, 117, 118)]
    v += [{"namn": "fotboll_live_vinst_a", "parametrar": {"avsnitt": "58", "nr": 116}, "matt": {"A_mot_bas": a_bas}},
          {"namn": "fotboll_live_vinst_b", "parametrar": {"avsnitt": "58", "nr": 117}, "matt": {"B_mot_A": b_a}},
          {"namn": "fotboll_live_vinst_c", "parametrar": {"avsnitt": "58", "nr": 118}, "matt": {f"C_mot_{bast}": c_bast, "rho": rho}}]
    VARIANTER.write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main_extra(argv):
    """Plan avsnitt 59: Premier League, Serie A och Bundesliga, var för sig. A mot basnivån (varianterna 119–121) och
    B skattad på ligans egna träningssäsonger mot A (122–124). Resultatet sparas under "ligor" i fotboll_live.json."""
    fd = las_fd(Path(argv[0]), ligor=EXTRA)
    ev = las_handelser(Path(argv[1]))
    d0 = koppla(fd, ev)
    ut = json.loads(UT.read_text(encoding="utf-8"))
    ligor, varianter = {}, []
    for i, liga in enumerate(EXTRA):
        d = d0[d0["liga"] == liga]
        tr0 = d[d["sasong"].isin(TRAN)]
        snitt = {liga: (float(tr0["hg"].mean()), float(tr0["ag"].mean()))}
        total = {liga: sum(snitt[liga])}
        d = marknad(d, total)
        tr, te = d[d["sasong"].isin(TRAN)].reset_index(drop=True), d[d["sasong"].isin(PROV)].reset_index(drop=True)
        print(f"{liga}: träning {len(tr)}, prov {len(te)}; källa prov: {te['kalla'].value_counts().to_dict()}")
        b = skatta_b(tr)
        print(" B:", dict(zip(FEAT, np.round(np.exp(b), 3))))
        res = {}
        for namn, typ in (("bas", "bas"), ("A", "a"), ("B", "b")):
            P, Y, M = prognoser(te, typ, b=b, snitt=snitt)
            res[namn] = (P, Y, M, logloss(P, Y))
        M = res["A"][2]
        a_bas = bootstrap(res["A"][3] - res["bas"][3], M)
        b_a = bootstrap(res["B"][3] - res["A"][3], M)
        visas = "A" if a_bas[2] < 0 else None
        if visas and b_a[2] < 0:
            visas = "B"
        matt = {"traning": int(len(tr)), "prov": int(len(te)), "punkter": int(len(M)),
                "log_loss": {k: round(float(v[3].mean()), 5) for k, v in res.items()},
                "A_mot_bas": a_bas, "B_mot_A": b_a,
                "kalibrering_hemma": {k: kalibrering(v[0], v[1], 0) for k, v in res.items() if k in ("A", "B")}, "visas": visas}
        print(" ", json.dumps(matt, ensure_ascii=False)[:1500])
        ligor[liga] = {"visas": visas, "total": round(total[liga], 4), "snitt": [round(x, 4) for x in snitt[liga]],
                       "b": dict(zip(FEAT, [round(float(x), 5) for x in b])) if visas == "B" else None, "matt": matt}
        varianter += [{"namn": f"fotboll_live_vinst_a_{liga}", "parametrar": {"avsnitt": "59", "nr": 119 + i, "liga": liga},
                       "matt": {"A_mot_bas": a_bas}},
                      {"namn": f"fotboll_live_vinst_b_{liga}", "parametrar": {"avsnitt": "59", "nr": 122 + i, "liga": liga},
                       "matt": {"B_mot_A": b_a}}]
    ut["ligor"] = ligor
    UT.write_text(json.dumps(ut, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    v = json.loads(VARIANTER.read_text(encoding="utf-8"))
    v = [x for x in v if x.get("parametrar", {}).get("nr") not in range(119, 125)] + varianter
    VARIANTER.write_text(json.dumps(v, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--extra"]:
        main_extra(sys.argv[2:])
    else:
        main(sys.argv[1:])
