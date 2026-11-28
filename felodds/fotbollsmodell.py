"""Egen fotbollsmodell för 1X2 (plan avsnitt 22): Elo och form ur mål, skott på mål, skott och hörnor.

All indata för en match bygger bara på tidigare matcher. Data: football-data.co.uk.
"""
from __future__ import annotations

import time
import unicodedata
import urllib.error
import urllib.request
import warnings
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

LIGOR = ("E1", "F1", "SP1")
GRUPPER = ("mal", "sot", "skott", "hornor")
ELO_K, ELO_HEMMA, ELO_START = 20.0, 60.0, 1500.0
HALVERING = 8.0            # formens halveringstid i matcher
MIN_MATCHER = 5            # båda lagen måste ha spelat så många matcher i datan
KOL = dict(HomeTeam="home", AwayTeam="away", FTHG="hg", FTAG="ag", FTR="res", HS="hs", AS="as_", HST="hst", AST="ast",
           HC="hc", AC="ac")
UTFALL = ("H", "D", "A")


def las_historik(mapp: str | Path) -> pd.DataFrame:
    """Läser football-data-filer som heter <liga>_<säsong>.csv, t.ex. E1_2425.csv."""
    delar = []
    for f in sorted(Path(mapp).glob("*_*.csv")):
        liga, sasong = f.stem.split("_")[:2]
        if liga not in LIGOR:
            continue
        d = pd.read_csv(f, encoding="latin-1", on_bad_lines="skip")
        odds = [c for c in d.columns if c in ("PSH", "PSD", "PSA", "PSCH", "PSCD", "PSCA")]
        d = d[[c for c in ["Date", *KOL, *odds] if c in d.columns]].rename(columns=KOL)
        with warnings.catch_warnings():   # datumformatet skiljer sig mellan säsonger (dd/mm/yy och dd/mm/yyyy)
            warnings.simplefilter("ignore")
            datum = pd.to_datetime(d["Date"], dayfirst=True, errors="coerce")
        d = d.assign(liga=liga, sasong=sasong, datum=datum)
        delar.append(d.drop(columns=["Date"]))
    d = pd.concat(delar, ignore_index=True)
    d = d.dropna(subset=["datum", "home", "away", "hg", "ag", "res"])
    return d.sort_values(["datum", "liga", "home"]).reset_index(drop=True)


class _Liga:
    """Löpande tillstånd för en liga: Elo, antal matcher och tidsviktad form per lag."""

    def __init__(self):
        self.elo, self.n, self.form = {}, {}, {}
        self.a = 0.5 ** (1 / HALVERING)

    def ny(self, lag):
        if lag not in self.elo:   # nytt lag i ligan: börjar på nivån för ligans svagaste lag
            self.elo[lag] = min(self.elo.values()) if self.elo else ELO_START
            self.n[lag] = 0
            self.form[lag] = {g: [0.0, 0.0] for g in GRUPPER}     # [viktad summa, viktsumma]

    def varde(self, lag, g):
        s, w = self.form[lag][g]
        return s / w if w > 0 else 0.0

    def fore_match(self, home, away) -> dict:
        """Indata för en match mellan lagen, ur det som hänt hittills."""
        self.ny(home), self.ny(away)
        ut = dict(elo_diff=self.elo[home] + ELO_HEMMA - self.elo[away], n_h=self.n[home], n_a=self.n[away])
        for g in GRUPPER:
            ut[f"f_{g}"] = self.varde(home, g) - self.varde(away, g)
        return ut

    def efter_match(self, r, elo_diff):
        hg, ag = float(r.hg), float(r.ag)
        e = 1 / (1 + 10 ** (-elo_diff / 400))
        s = 1.0 if hg > ag else 0.5 if hg == ag else 0.0
        delta = ELO_K * max(1.0, abs(hg - ag)) ** 0.5 * (s - e)
        self.elo[r.home] += delta
        self.elo[r.away] -= delta
        netto = {"mal": hg - ag, "sot": r.hst - r.ast, "skott": r.hs - r.as_, "hornor": r.hc - r.ac}
        for lag, tecken in ((r.home, 1.0), (r.away, -1.0)):
            self.n[lag] += 1
            for g in GRUPPER:
                x = netto[g]
                if x == x:   # inte NaN
                    self.form[lag][g][0] = self.a * self.form[lag][g][0] + (1 - self.a) * tecken * float(x)
                    self.form[lag][g][1] = self.a * self.form[lag][g][1] + (1 - self.a)


def bygg_indata(d: pd.DataFrame, tillstand: dict | None = None) -> pd.DataFrame:
    """Lägger till elo_diff, f_<grupp> (hemma minus borta) och n_h/n_a. Varje rad använder bara tidigare matcher.

    tillstand (valfri dict) fylls med ligornas tillstånd efter sista matchen, för prognoser på kommande matcher.
    """
    ut = {c: np.full(len(d), np.nan) for c in ["elo_diff", "n_h", "n_a"] + [f"f_{g}" for g in GRUPPER]}
    for liga, grupp in d.groupby("liga", sort=False):
        L = _Liga()
        for i, r in zip(grupp.index, grupp.itertuples()):
            f = L.fore_match(r.home, r.away)
            for k, v in f.items():
                ut[k][i] = v
            L.efter_match(r, f["elo_diff"])
        if tillstand is not None:
            tillstand[liga] = L
    return d.assign(**ut)


def _x(d: pd.DataFrame, grupper) -> np.ndarray:
    kol = [d["elo_diff"].to_numpy() / 400.0] + [d[f"f_{g}"].to_numpy() for g in grupper]
    kol += [(d["liga"] == l).to_numpy(float) for l in LIGOR[1:]]
    return np.column_stack(kol)


def anvandbara(d: pd.DataFrame) -> pd.Series:
    return (d["n_h"] >= MIN_MATCHER) & (d["n_a"] >= MIN_MATCHER)


def trana(tran: pd.DataFrame, grupper) -> dict:
    """Multinomial logistisk regression på standardiserad indata. Returnerar allt som behövs för prognoser."""
    x = _x(tran, grupper)
    mu, sd = x.mean(axis=0), x.std(axis=0)
    sd[sd == 0] = 1.0
    m = LogisticRegression(C=1.0, max_iter=500).fit((x - mu) / sd, tran["res"].to_numpy())
    return dict(modell=m, mu=mu, sd=sd, grupper=tuple(grupper))


def prognos(par: dict, d: pd.DataFrame) -> np.ndarray:
    """Sannolikheter i ordningen H, D, A."""
    p = par["modell"].predict_proba((_x(d, par["grupper"]) - par["mu"]) / par["sd"])
    ordning = [list(par["modell"].classes_).index(u) for u in UTFALL]
    return p[:, ordning]


def walk_forward(d: pd.DataFrame, testsasonger, grupper=GRUPPER) -> pd.DataFrame:
    """Prognoser för testsäsongerna; modellen för en säsong tränas bara på tidigare säsonger."""
    ok = anvandbara(d)
    delar = []
    for s in testsasonger:
        tran, test = d[ok & (d["sasong"] < s)], d[ok & (d["sasong"] == s)]
        if tran.empty or test.empty:
            continue
        p = prognos(trana(tran, grupper), test)
        bas = np.array([(tran["res"] == u).mean() for u in UTFALL])
        delar.append(test.assign(p_H=p[:, 0], p_D=p[:, 1], p_A=p[:, 2], bas_H=bas[0], bas_D=bas[1], bas_A=bas[2]))
    return pd.concat(delar) if delar else pd.DataFrame()


# ------------------------------------------------------------------ på matchdagen
BEHALLNA = ("sot", "skott")       # grupper som klarade ablationen 2026-11-28 (data/fotbollsmodell.json)
FORSTA_SASONG = 2015
BAS_URL = "https://www.football-data.co.uk/mmz4281"
UA = {"User-Agent": "betsystem-privat-analys/1.0"}
LIGA_KOD = {"championship": "E1", "ligue1": "F1", "laliga": "SP1"}
# The Odds API:s lagnamn -> football-datas namn, där en enkel normalisering inte räcker
ALIAS = {
    "Queens Park Rangers": "QPR", "Wolverhampton Wanderers": "Wolves", "Preston North End": "Preston",
    "West Bromwich Albion": "West Brom", "Sheffield Wednesday": "Sheffield Weds", "Nottingham Forest": "Nott'm Forest",
    "Peterborough United": "Peterboro", "Manchester United": "Man United", "Manchester City": "Man City",
    "Paris Saint Germain": "Paris SG", "Saint Etienne": "St Etienne", "Saint-Etienne": "St Etienne",
    "Athletic Bilbao": "Ath Bilbao", "Atlético Madrid": "Ath Madrid", "Atletico Madrid": "Ath Madrid",
    "Celta Vigo": "Celta", "Deportivo La Coruña": "La Coruna", "Espanyol": "Espanol", "Rayo Vallecano": "Vallecano",
    "Real Betis": "Betis", "Real Racing Club de Santander": "Santander", "Racing Santander": "Santander",
    "Real Sociedad": "Sociedad", "Sporting Gijón": "Sp Gijon", "Real Valladolid": "Valladolid", "Real Oviedo": "Oviedo",
    "Real Zaragoza": "Zaragoza",
}
_ORD = {"fc", "afc", "cf", "ca", "as", "rc", "ogc", "sc", "ac", "sd", "ud", "cd", "city", "united", "town", "county", "athletic",
        "rovers", "wanderers", "albion", "argyle", "stade", "de", "foot", "club"}


def _norm(namn: str) -> str:
    s = unicodedata.normalize("NFKD", namn).encode("ascii", "ignore").decode().lower()
    return " ".join(o for o in "".join(c if c.isalnum() else " " for c in s).split() if o not in _ORD)


def fd_namn(api_namn: str, lag_i_ligan) -> str | None:
    """football-datas namn för ett lag från The Odds API, eller None om det inte går att avgöra entydigt."""
    lag = set(lag_i_ligan)
    if ALIAS.get(api_namn) in lag:
        return ALIAS[api_namn]
    if api_namn in lag:
        return api_namn
    n = _norm(api_namn)
    traffar = [x for x in lag if _norm(x) == n]
    if len(traffar) != 1:
        return None
    # två lag från samma ort (t.ex. Sheffield United och Sheffield Weds): gissa aldrig, kräv exakt namn eller alias
    if any(x != traffar[0] and (_norm(x).startswith(n + " ") or n.startswith(_norm(x) + " ")) for x in lag):
        return None
    return traffar[0]


def sasongskod(now: datetime) -> str:
    y = now.year if now.month >= 7 else now.year - 1
    return f"{y % 100:02d}{(y + 1) % 100:02d}"


def hamta_historik(mapp: str | Path, now: datetime, paus: float = 1.0, oppna=urllib.request.urlopen) -> int:
    """Hämtar säsongsfilerna från football-data.co.uk till mapp/. Gamla säsonger hämtas en gång, den pågående varje gång.

    Returnerar antal hämtade filer. Fel på en fil stoppar inte resten.
    """
    mapp = Path(mapp)
    mapp.mkdir(parents=True, exist_ok=True)
    nu_kod, n = sasongskod(now), 0
    y_slut = now.year if now.month >= 7 else now.year - 1
    for y in range(FORSTA_SASONG, y_slut + 1):
        kod = f"{y % 100:02d}{(y + 1) % 100:02d}"
        for liga in LIGA_KOD.values():
            fil = mapp / f"{liga}_{kod}.csv"
            if fil.exists() and kod != nu_kod:
                continue
            try:
                with oppna(urllib.request.Request(f"{BAS_URL}/{kod}/{liga}.csv", headers=UA), timeout=30) as r:
                    data = r.read()
                if data[:200].lstrip(b"\xef\xbb\xbf").startswith(b"Div"):
                    fil.write_bytes(data)
                    n += 1
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                print(f"football-data: {liga} {kod} kunde inte hämtas ({getattr(e, 'reason', e)}).")
            time.sleep(paus)
    return n


def live_prognoser(mapp: str | Path, matcher: list[dict]) -> dict:
    """Modellens 1X2 för kommande matcher: {event_id: {"1": p, "X": p, "2": p}}.

    matcher: dictar med event_id, liga (championship/ligue1/laliga), home och away (The Odds API:s namn).
    Matcher där ett lag inte går att hitta eller har spelat för få matcher får ingen prognos.
    """
    tillstand: dict = {}
    d = bygg_indata(las_historik(mapp), tillstand)
    tran = d[anvandbara(d)]
    if tran.empty:
        return {}
    par = trana(tran, BEHALLNA)
    rader, ids = [], []
    for m in matcher:
        kod = LIGA_KOD.get(m.get("liga"))
        L = tillstand.get(kod)
        if L is None:
            continue
        h, a = fd_namn(m["home"], L.elo), fd_namn(m["away"], L.elo)
        if h is None or a is None or L.n[h] < MIN_MATCHER or L.n[a] < MIN_MATCHER:
            continue
        rader.append(dict(liga=kod, **L.fore_match(h, a)))
        ids.append(m["event_id"])
    if not rader:
        return {}
    p = prognos(par, pd.DataFrame(rader))
    return {e: {"1": float(x[0]), "X": float(x[1]), "2": float(x[2])} for e, x in zip(ids, p)}
