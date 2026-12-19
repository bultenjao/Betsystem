"""Gratis källor (plan avsnitt 62, varianterna 134–136), förregistrerat 2026-12-19 innan något räknats.

134: domaren i NHL (utvisningar per match i domarens tidigare matcher) för lagets och matchens skott på mål och
     spelarens poäng och assist.
135: istid i powerplay (andel senaste fem matcherna minus andel i takt-underlaget) för spelarens skott, poäng och assist.
136: domaren i La Liga, Ligue 1 och Bundesliga (apifootballs sparade historik) för matchens och lagens kort.

Ny modell: logit(p') = a + b · logit(p) + c · x, skattad på träningen. Krav: bättre än det som används live i dag
och bättre än samma kalibrering utan x (båda med 95 % intervall helt på rätt sida, bootstrap per match), BH (FDR 0,20)
över avsnittets 9 prov med det större p-värdet, ingen chansgrupp (minst 500 punkter) mer än 2 pe fel.

  python3 scripts/hamta_nhl.py                  # MoneyPuck och NHL:s matchlista
  python3 scripts/kalibrering_v3.py <fotboll_historik> <fotboll_lineups> <nhl_domare.json>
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import evaluate as EV  # noqa: E402
from felodds import kalibrering as KAL  # noqa: E402
from kalibrering_fotboll import _ll, _logit, chansgrupper, jamfor, kalibrera, kalibrering_ok, skatta  # noqa: E402

Q = 0.20
K = 20
RESULTAT = "kalibrering_v3.json"


def kalibrera3(p, x, a: float, b: float, c: float):
    return 1 / (1 + np.exp(-(a + b * _logit(p) + c * np.asarray(x, float))))


def skatta3(p, x, y) -> tuple[float, float, float]:
    lp, x = _logit(p), np.asarray(x, float)
    f = lambda v: float(np.mean(_ll(1 / (1 + np.exp(-(v[0] + v[1] * lp + v[2] * x))), y)))
    r = minimize(f, x0=[0.0, 1.0, 0.0], method="Nelder-Mead", options=dict(xatol=1e-7, fatol=1e-10, maxiter=8000))
    return float(r.x[0]), float(r.x[1]), float(r.x[2])


def prova(variant: int, familj: str, tr: tuple, te: tuple, live=None) -> dict:
    """tr/te = (p, x, y, kluster). live(p) = det som används i dag (standard: p)."""
    p_tr, x_tr, y_tr, _ = tr
    p0, x, y, kl = te
    a2, b2 = skatta(p_tr, y_tr)
    a, b, c = skatta3(p_tr, x_tr, y_tr)
    p_live = p0 if live is None else live(p0)
    p_kal = kalibrera(p0, a2, b2)
    p_ny = kalibrera3(p0, x, a, b, c)
    r_live, r_kal = jamfor(p_live, p_ny, y, kl), jamfor(p_kal, p_ny, y, kl)
    g = chansgrupper(p_ny, y)
    return dict(variant=variant, familj=familj, a=a, b=b, c=c, a_utan=a2, b_utan=b2, traningspunkter=int(len(y_tr)),
                punkter=int(len(y)), andel_x=float(np.mean(np.asarray(x) != 0)), x_spridning=float(np.std(x)),
                mot_live=r_live, mot_kalibrering=r_kal, p_varde=max(r_live["p_varde"], r_kal["p_varde"]),
                grupper_ny=g, kalibrering_ok=kalibrering_ok(g))


# ---------------------------------------------------------------- 134: domaren i NHL

def nhl_domarfaktor(domare: dict, raw: Path) -> pd.DataFrame:
    """Per match: log av snittet av de två domarnas krympta faktor (bara matcher före matchdagen)."""
    tm = pd.read_csv(raw / "moneypuck" / "all_teams.csv", usecols=["gameId", "situation", "gameDate", "penaltiesFor"])
    tm = tm[(tm["situation"] == "all") & (tm["gameId"] >= 2023020001)]
    pen = tm.groupby("gameId").agg(utv=("penaltiesFor", "sum"), datum=("gameDate", "first"), n=("penaltiesFor", "size"))
    pen = pen[pen["n"] == 2].reset_index()
    pen["dom"] = pen["gameId"].astype(str).map(lambda g: (domare.get(g) or {}).get("domare") or [])
    pen = pen.sort_values(["datum", "gameId"]).reset_index(drop=True)
    summa, antal, lsum, ln = {}, {}, 0.0, 0
    ut = np.zeros(len(pen))
    for _, d in pen.groupby("datum", sort=True):
        snitt = lsum / ln if ln else None
        for i, r in d.iterrows():
            if snitt and r["dom"]:
                f = [((summa.get(n, 0.0) + K * snitt) / (antal.get(n, 0) + K)) / snitt for n in r["dom"]]
                ut[i] = float(np.log(np.mean(f)))
        for _, r in d.iterrows():
            lsum, ln = lsum + r["utv"], ln + 1
            for n in r["dom"]:
                summa[n] = summa.get(n, 0.0) + r["utv"]
                antal[n] = antal.get(n, 0) + 1
    pen["x"] = ut
    return pen[["gameId", "x", "dom"]]


def variant_134(domare: dict, start: str = "2025-10-01") -> list[dict]:
    from backtest_nhl import load_games
    from felodds import skottmodell as S
    from felodds.moneypuck import attach
    from kalibrering_nhl import punkter as nhl_punkter
    from kalibrering_spelare import FAMILJER  # noqa: F401
    from felodds.spelarlogg import MARKETS, calibrate, calibrate_overdispersion, model_probs
    from spelare_nhl import MIN_PRIOR, TEST_START, load

    raw = ROOT / "data" / "raw"
    fak = nhl_domarfaktor(domare, raw)
    xmap = dict(zip(fak["gameId"], fak["x"]))
    games = attach(load_games(), raw).dropna(subset=["hsog", "asog"])
    w = S.walk_forward(games)
    w = w.merge(games[["date", "home", "away", "game_id"]], on=["date", "home", "away"], how="left")
    w["date"] = pd.to_datetime(w["date"])
    w = w[w["n_fore"] >= S.MIN_MATCHER]
    w["x"] = w["game_id"].map(xmap).fillna(0.0)
    tran, test = w[w["date"] < start].reset_index(drop=True), w[w["date"] >= start].reset_index(drop=True)
    godk = json.loads((ROOT / "data" / "skott_nhl.json").read_text(encoding="utf-8"))["godkanda"]
    ut = []
    for familj in ("lag", "total"):
        linjer = sorted(float(l) for f, l in godk if f == familj)
        def med_x(t):
            p, y, k = nhl_punkter(t, familj, linjer)
            reps = len(p) // len(t)
            return p, np.tile(t["x"].to_numpy(), reps), y, k
        r = prova(134, f"nhl_skott_{familj}", med_x(tran), med_x(test))
        r.update(traningsmatcher=int(len(tran)), testmatcher=int(len(test)), andel_med_domare=float(np.mean(test["x"] != 0)))
        ut.append(r)
    # spelarens poäng och assist
    L = load(raw)
    L["x"] = L["gameId"].map(xmap).fillna(0.0)
    tr = L[L["date"] < TEST_START]
    params = calibrate_overdispersion(tr[tr["n_prior"] >= MIN_PRIOR], calibrate(tr))
    tran = tr[tr["n_prior"] >= MIN_PRIOR].reset_index(drop=True)
    test = L[(L["date"] >= TEST_START) & (L["n_prior"] >= MIN_PRIOR)].reset_index(drop=True)
    P_tr, P_te = model_probs(tran, params), model_probs(test, params)
    for fam in ("player_points", "player_assists"):
        ut.append(prova(134, fam, spelarpunkter(tran, P_tr, fam, MARKETS), spelarpunkter(test, P_te, fam, MARKETS)))
    return ut


def spelarpunkter(T: pd.DataFrame, P: pd.DataFrame, fam: str, markets: dict, xkol: str = "x"):
    linjer = [l for (ff, l) in markets if ff == fam]
    p = np.concatenate([P[(fam, l)].to_numpy() for l in linjer])
    y = np.concatenate([(T[markets[(fam, l)][0]] >= markets[(fam, l)][1]).to_numpy(float) for l in linjer])
    x = np.concatenate([T[xkol].to_numpy(float) for _ in linjer])
    return p, x, y, np.concatenate([T["gameId"].to_numpy() for _ in linjer])


# ---------------------------------------------------------------- 135: istid i powerplay

def pp_andel(L: pd.DataFrame, raw: Path, years=(2024, 2025, 2026)) -> pd.Series:
    """x = andel istid i 5 mot 4 de fem senaste (tidsviktat som väntad istid) minus andelen i säsongsfönstret."""
    from felodds.spelarlogg import SEASON_WINDOW, TOI_HALF_LIFE, TOI_N
    sk = pd.concat([pd.read_csv(raw / "moneypuck" / f"skaters_{y}.zip", usecols=["playerId", "gameId", "situation", "icetime"])
                    for y in years])
    pp = sk[sk["situation"] == "5on4"].drop_duplicates(["playerId", "gameId"]).set_index(["playerId", "gameId"])["icetime"] / 60.0
    L = L.copy()
    L["pp"] = L.merge(pp.rename("pp").reset_index(), on=["playerId", "gameId"], how="left")["pp"].fillna(0.0).to_numpy()
    x = np.zeros(len(L))
    pos = {ix: i for i, ix in enumerate(L.index)}
    for _, idx in L.sort_values(["date", "gameId"]).groupby("playerId", sort=False).groups.items():
        rows = [pos[i] for i in idx]
        toi, ppv = L["toi"].to_numpy()[rows], L["pp"].to_numpy()[rows]
        for j, row in enumerate(rows):
            if j == 0:
                continue
            lo = max(0, j - SEASON_WINDOW)
            tw = 0.5 ** (np.arange(min(TOI_N, j)) / TOI_HALF_LIFE)
            t_r, p_r = toi[j - len(tw):j][::-1], ppv[j - len(tw):j][::-1]
            sen = (tw * p_r).sum() / max((tw * t_r).sum(), 1e-9)
            fon = ppv[lo:j].sum() / max(toi[lo:j].sum(), 1e-9)
            x[row] = sen - fon
    return pd.Series(x, index=L.index)


def variant_135() -> list[dict]:
    from felodds.spelarlogg import MARKETS, calibrate, calibrate_overdispersion, model_probs
    from spelare_nhl import MIN_PRIOR, TEST_START, load
    raw = ROOT / "data" / "raw"
    L = load(raw)
    L["x"] = pp_andel(L, raw)
    tr = L[L["date"] < TEST_START]
    params = calibrate_overdispersion(tr[tr["n_prior"] >= MIN_PRIOR], calibrate(tr))
    tran = tr[tr["n_prior"] >= MIN_PRIOR].reset_index(drop=True)
    test = L[(L["date"] >= TEST_START) & (L["n_prior"] >= MIN_PRIOR)].reset_index(drop=True)
    P_tr, P_te = model_probs(tran, params), model_probs(test, params)
    ut = []
    for fam in ("player_shots", "player_points", "player_assists"):
        live = (lambda p: kalibrera(p, *KAL.SPELARE["player_shots"])) if fam == "player_shots" else None
        ut.append(prova(135, fam, spelarpunkter(tran, P_tr, fam, MARKETS), spelarpunkter(test, P_te, fam, MARKETS), live))
    return ut


# ---------------------------------------------------------------- 136: domaren i La Liga, Ligue 1 och Bundesliga

LU_LIGOR = {"laliga": "SP1", "ligue1": "F1", "bundesliga": "D1"}
TRAN136 = ("2122", "2223", "2324")
TEST136 = ("2425", "2526", "2627")


def las_apifootball_domare(lineups: Path) -> pd.DataFrame:
    rader = []
    for f in sorted(Path(lineups).glob("*_*.json.gz")):
        liga = LU_LIGOR.get(f.name.split("_")[0])
        if not liga:
            continue
        for m in json.loads(gzip.open(f).read()):
            dom = (m.get("match_referee") or "").strip()
            if dom and m.get("match_status") == "Finished":
                rader.append(dict(liga=liga, datum=pd.Timestamp(m["match_date"]), hemma=m["match_hometeam_name"],
                                  borta=m["match_awayteam_name"], domare=dom.split(",")[0].strip()))
    return pd.DataFrame(rader).drop_duplicates(["liga", "datum", "hemma", "borta"])


def koppla_domare(w: pd.DataFrame, api: pd.DataFrame) -> pd.Series:
    """Domare per rad i w (football-datas lag) via datum och lag (lagmärkesnyckel, annars ordlikhet)."""
    from felodds import lagmarken as LM
    def nyckel(n):
        k = LM._nyckel(str(n))
        return k if "|" in k else str(n).strip().lower()
    from felodds.fotbollsfiler import _lika
    ut = pd.Series([None] * len(w), index=w.index, dtype=object)
    per = {k: d for k, d in api.groupby(["liga", "datum"])}
    for i, r in w.iterrows():
        d = per.get((r["liga"], r["datum"]))
        if d is None:
            continue
        lik = lambda a, b: _lika(a, b) or nyckel(a) == nyckel(b)
        bada = [m["domare"] for _, m in d.iterrows() if lik(r["home"], m["hemma"]) and lik(r["away"], m["borta"])]
        en = [m["domare"] for _, m in d.iterrows() if lik(r["home"], m["hemma"]) or lik(r["away"], m["borta"])]
        if bada:
            ut[i] = bada[0]
        elif len(en) == 1:          # ett av lagen känt och bara en sådan match den dagen i ligan
            ut[i] = en[0]
    return ut


def variant_136(mapp: Path, lineups: Path) -> list[dict]:
    from felodds import antalsmodell as A
    from felodds import fotbollsmodell as M
    from felodds.fotbollsfiler import matchbild_parametrar
    from fotboll_matchbild import las_odds
    from kalibrering_fotboll import domarfaktor, godkanda_linjer, matchtabell, punkter
    ligor = tuple(LU_LIGOR.values())
    hist = A.las_statistik(M.las_historik(mapp, ligor=ligor))
    valda = A.las_resultat(ROOT)["statistik"]
    mbpar, _ = matchbild_parametrar(ROOT)
    w = matchtabell(hist, las_odds(mapp), "kort", valda, mbpar)
    w = w[w["liga"].isin(ligor) & w["sasong"].isin(TRAN136 + TEST136)].reset_index(drop=True)
    api = las_apifootball_domare(lineups)
    w["domare"] = koppla_domare(w, api)
    dom = w[["liga", "datum", "home", "away", "domare"]].dropna(subset=["domare"])
    f = domarfaktor(w.drop(columns=["domare"]), dom, K)
    w["x"] = np.log(f)
    tran, test = w[w["sasong"].isin(TRAN136)].reset_index(drop=True), w[w["sasong"].isin(TEST136)].reset_index(drop=True)
    ut = []
    for familj, ls in godkanda_linjer("kort").items():
        def med_x(t):
            p, y, k = punkter(t, familj, ls)
            return p, np.tile(t["x"].to_numpy(), len(p) // len(t)), y, k
        live = (lambda p: kalibrera(p, *KAL.FOTBOLL[familj])) if familj in KAL.FOTBOLL else None
        r = prova(136, familj, med_x(tran), med_x(test), live)
        r.update(testmatcher=int(len(test)), traningsmatcher=int(len(tran)), andel_med_domare=float(w["domare"].notna().mean()),
                 linjer=ls)
        ut.append(r)
    return ut


def main(argv=None) -> int:
    warnings.filterwarnings("ignore")
    argv = sys.argv[1:] if argv is None else argv
    mapp, lineups, domfil = Path(argv[0]), Path(argv[1]), Path(argv[2])
    domare = json.loads(domfil.read_text())
    varianter = variant_134(domare) + variant_135() + variant_136(mapp, lineups)
    bh = EV.benjamini_hochberg(np.array([v["p_varde"] for v in varianter]), q=Q)
    for v, ok in zip(varianter, bh):
        v["bh"] = bool(ok)
        v["klarar_krav"] = bool(ok and v["mot_live"]["ki"][0] > 0 and v["mot_kalibrering"]["ki"][0] > 0 and v["kalibrering_ok"])
    (ROOT / "data" / RESULTAT).write_text(json.dumps(dict(avsnitt="62", varianter=varianter), ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    for v in varianter:
        a, b = v["mot_live"], v["mot_kalibrering"]
        print(f"{v['variant']} {v['familj']:18} c={v['c']:+.3f} mot live {a['forbattring']:+.5f} [{a['ki'][0]:+.5f}; {a['ki'][1]:+.5f}] "
              f"mot kalib {b['forbattring']:+.5f} [{b['ki'][0]:+.5f}; {b['ki'][1]:+.5f}] p={v['p_varde']:.4f} BH={v['bh']} "
              f"kalib={v['kalibrering_ok']} {'KLARAR' if v['klarar_krav'] else 'klarar inte'}")
        for g in v["grupper_ny"]:
            if g["n"] >= 500 and g["avvikelse"] > 0.02:
                print(f"      {g['grupp']:8} n={g['n']:6} prognos {g['prognos']:.3f} utfall {g['utfall']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
