"""Egen fotbollsmodell för 1X2 (plan avsnitt 22): Elo och form ur mål, skott på mål, skott och hörnor.

All indata för en match bygger bara på tidigare matcher. Data: football-data.co.uk.
"""
from __future__ import annotations

import json
import time
import unicodedata
import urllib.error
import urllib.request
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

LIGOR = ("E1", "F1", "SP1")
ANTAL_EXTRA = ("E0", "I1", "D1")   # Premier League, Serie A, Bundesliga: bara antalsmodellerna för uppladdade filer (plan avsnitt 41)
GRUPPER = ("mal", "sot", "skott", "hornor")
# Faktorbanken (plan avsnitt 27). Varje grupp är en eller flera kolumner i indatan.
NYA_GRUPPER = ("kort", "fouls", "vila", "tabell", "hemmaborta", "kortform", "effektivitet", "anfall_forsvar", "nykomling",
               "inbordes", "jamnhet", "oavgjort", "malsnitt")
KOLUMNER = {g: (f"f_{g}",) for g in GRUPPER + NYA_GRUPPER}
KOLUMNER["anfall_forsvar"] = ("f_sotf", "f_sota")
KOLUMNER["jamnhet"] = ("f_jamn", "f_jamn2")
ALLA_KOLUMNER = tuple(dict.fromkeys(k for g in GRUPPER + NYA_GRUPPER for k in KOLUMNER[g]))
EXTRA_FORM = {"kort": 8.0, "fouls": 8.0, "pts_h": 8.0, "pts_a": 8.0, "pts3": 3.0, "eff": 8.0, "sotf": 8.0, "sota": 8.0,
              "draw": 8.0, "goals": 8.0}   # namn -> halveringstid i matcher
MAX_VILA = 14.0
ELO_K, ELO_HEMMA, ELO_START = 20.0, 60.0, 1500.0
HALVERING = 8.0            # formens halveringstid i matcher
MIN_MATCHER = 5            # båda lagen måste ha spelat så många matcher i datan
KOL = dict(HomeTeam="home", AwayTeam="away", FTHG="hg", FTAG="ag", FTR="res", HS="hs", AS="as_", HST="hst", AST="ast",
           HC="hc", AC="ac", HF="hf", AF="af", HY="hy", AY="ay", HR="hr", AR="ar")
UTFALL = ("H", "D", "A")


def las_historik(mapp: str | Path, ligor=LIGOR, egna: bool = False) -> pd.DataFrame:
    """Läser football-data-filer som heter <liga>_<säsong>.csv, t.ex. E1_2425.csv.

    egna=True: även spelade matcher som filerna ännu saknar (`fotboll_luckor`). Används för underlaget till spel och
    prognoser, aldrig för rättningen eller prövningar av modellen.
    """
    delar = []
    for f in sorted(Path(mapp).glob("*_*.csv")):
        liga, sasong = f.stem.split("_")[:2]
        if liga not in ligor:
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
    d = d.sort_values(["datum", "liga", "home"]).reset_index(drop=True)
    if egna:
        from .fotboll_luckor import komplettera
        d = komplettera(d, mapp, ligor)
    return d


class _Liga:
    """Löpande tillstånd för en liga: Elo, antal matcher och tidsviktad form per lag."""

    def __init__(self):
        self.elo, self.n, self.form = {}, {}, {}
        self.a = 0.5 ** (1 / HALVERING)
        # faktorbanken (avsnitt 27)
        self.extra, self.senast, self.sasong = {}, {}, {}       # form per lag, senaste matchdatum, (säsong, poäng, matcher)
        self.lag_per_sasong, self.moten = {}, {}                 # säsong -> lag, lagpar -> [(hemmalag, hemmalagets resultat)]
        self.mal_sum, self.sot_sum = 0.0, 0.0                    # ligans löpande utdelning per skott på mål

    def ny(self, lag):
        if lag not in self.elo:   # nytt lag i ligan: börjar på nivån för ligans svagaste lag
            self.elo[lag] = min(self.elo.values()) if self.elo else ELO_START
            self.n[lag] = 0
            self.form[lag] = {g: [0.0, 0.0] for g in GRUPPER}     # [viktad summa, viktsumma]
            self.extra[lag] = {k: [0.0, 0.0] for k in EXTRA_FORM}

    def varde(self, lag, g):
        s, w = self.form[lag][g]
        return s / w if w > 0 else 0.0

    def ex(self, lag, k):
        s, w = self.extra[lag][k]
        return s / w if w > 0 else 0.0

    def _uppdatera(self, lag, k, x):
        if x == x:   # inte NaN
            a = 0.5 ** (1 / EXTRA_FORM[k])
            self.extra[lag][k][0] = a * self.extra[lag][k][0] + (1 - a) * float(x)
            self.extra[lag][k][1] = a * self.extra[lag][k][1] + (1 - a)

    def _vila(self, lag, datum) -> float:
        t = self.senast.get(lag)
        if t is None or datum is None:
            return MAX_VILA
        return float(min(max((datum - t).days, 0), MAX_VILA))

    def _ppg(self, lag, sasong) -> float:
        s, pts, n = self.sasong.get(lag, (None, 0.0, 0))
        return pts / n if s == sasong and n >= 3 else 0.0

    def _nykomling(self, lag, sasong) -> float:
        tidigare = [s for s in self.lag_per_sasong if sasong is not None and s < sasong]
        return float(bool(tidigare) and lag not in self.lag_per_sasong[max(tidigare)])

    def _inbordes(self, home, away) -> float:
        m = self.moten.get(frozenset((home, away)), [])
        return sum((s if h == home else 1.0 - s) - 0.5 for h, s in m) / (len(m) + 4.0)

    def fore_match(self, home, away, datum=None, sasong=None) -> dict:
        """Indata för en match mellan lagen, ur det som hänt hittills."""
        self.ny(home), self.ny(away)
        ut = dict(elo_diff=self.elo[home] + ELO_HEMMA - self.elo[away], n_h=self.n[home], n_a=self.n[away])
        for g in GRUPPER:
            ut[f"f_{g}"] = self.varde(home, g) - self.varde(away, g)
        e = ut["elo_diff"] / 400.0
        ut.update(
            f_kort=self.ex(home, "kort") - self.ex(away, "kort"), f_fouls=self.ex(home, "fouls") - self.ex(away, "fouls"),
            f_vila=self._vila(home, datum) - self._vila(away, datum),
            f_tabell=self._ppg(home, sasong) - self._ppg(away, sasong),
            f_hemmaborta=self.ex(home, "pts_h") - self.ex(away, "pts_a"),
            f_kortform=self.ex(home, "pts3") - self.ex(away, "pts3"),
            f_effektivitet=self.ex(home, "eff") - self.ex(away, "eff"),
            f_sotf=self.ex(home, "sotf") - self.ex(away, "sotf"), f_sota=self.ex(home, "sota") - self.ex(away, "sota"),
            f_nykomling=self._nykomling(home, sasong) - self._nykomling(away, sasong),
            f_inbordes=self._inbordes(home, away), f_jamn=abs(e), f_jamn2=e * e,
            f_oavgjort=self.ex(home, "draw") + self.ex(away, "draw"),
            f_malsnitt=self.ex(home, "goals") + self.ex(away, "goals"))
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
        self._efter_match_extra(r, hg, ag, s)

    def _efter_match_extra(self, r, hg, ag, s):
        """Uppdaterar faktorbankens tillstånd (avsnitt 27)."""
        nan = float("nan")
        v = lambda k: float(getattr(r, k, nan))
        kort = (v("hy") + 2 * v("hr")) - (v("ay") + 2 * v("ar"))
        fouls = v("hf") - v("af")
        c = self.mal_sum / self.sot_sum if self.sot_sum >= 50 else 0.30    # utdelning per skott på mål före matchen
        hst, ast = v("hst"), v("ast")
        eff = (hg - c * hst) - (ag - c * ast)
        pts_h, pts_a = (3.0, 0.0) if s == 1.0 else (1.0, 1.0) if s == 0.5 else (0.0, 3.0)
        datum, sasong = getattr(r, "datum", None), getattr(r, "sasong", None)
        for lag, t, pts, plats, sf, sa in ((r.home, 1.0, pts_h, "pts_h", hst, ast), (r.away, -1.0, pts_a, "pts_a", ast, hst)):
            self._uppdatera(lag, "kort", t * kort)
            self._uppdatera(lag, "fouls", t * fouls)
            self._uppdatera(lag, plats, pts)
            self._uppdatera(lag, "pts3", pts)
            self._uppdatera(lag, "eff", t * eff)
            self._uppdatera(lag, "sotf", sf)
            self._uppdatera(lag, "sota", sa)
            self._uppdatera(lag, "draw", 1.0 if s == 0.5 else 0.0)
            self._uppdatera(lag, "goals", hg + ag)
            if datum is not None and datum == datum:
                self.senast[lag] = datum
            if sasong is not None:
                gs, gp, gn = self.sasong.get(lag, (None, 0.0, 0))
                self.sasong[lag] = (sasong, gp + pts, gn + 1) if gs == sasong else (sasong, pts, 1)
                self.lag_per_sasong.setdefault(sasong, set()).add(lag)
        self.moten.setdefault(frozenset((r.home, r.away)), []).append((r.home, s))
        if hst == hst and ast == ast:
            self.mal_sum += hg + ag
            self.sot_sum += hst + ast


def bygg_indata(d: pd.DataFrame, tillstand: dict | None = None) -> pd.DataFrame:
    """Lägger till elo_diff, f_<grupp> (hemma minus borta) och n_h/n_a. Varje rad använder bara tidigare matcher.

    tillstand (valfri dict) fylls med ligornas tillstånd efter sista matchen, för prognoser på kommande matcher.
    """
    ut = {c: np.full(len(d), np.nan) for c in ["elo_diff", "n_h", "n_a", *ALLA_KOLUMNER]}
    for liga, grupp in d.groupby("liga", sort=False):
        L = _Liga()
        for i, r in zip(grupp.index, grupp.itertuples()):
            f = L.fore_match(r.home, r.away, getattr(r, "datum", None), getattr(r, "sasong", None))
            for k, v in f.items():
                ut[k][i] = v
            L.efter_match(r, f["elo_diff"])
        if tillstand is not None:
            tillstand[liga] = L
    return d.assign(**ut)


def _x(d: pd.DataFrame, grupper) -> np.ndarray:
    kol = [d["elo_diff"].to_numpy() / 400.0] + [d[k].to_numpy() for g in grupper for k in KOLUMNER[g]]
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
    # namn som Unibets filer kan använda (plan avsnitt 38 F; inte kontrollerade mot en riktig fil)
    "West Bromwich": "West Brom", "Paris Saint-Germain": "Paris SG", "PSG": "Paris SG", "Athletic Club": "Ath Bilbao",
    "Stade Rennais": "Rennes", "Olympique Marseille": "Marseille", "Olympique de Marseille": "Marseille",
    "Olympique Lyonnais": "Lyon", "Olympique Lyon": "Lyon", "Deportivo Alavés": "Alaves", "RCD Espanyol": "Espanol",
    "Celta de Vigo": "Celta", "Saint-Étienne": "St Etienne", "LOSC Lille": "Lille", "Stade Brestois": "Brest",
    "Stade Brestois 29": "Brest", "Deportivo de La Coruña": "La Coruna", "Deportivo La Coruna": "La Coruna",
    "ESTAC Troyes": "Troyes", "Stade de Reims": "Reims", "Sheffield Utd": "Sheffield United",
    # Premier League, Serie A och Bundesliga (plan avsnitt 41; inte kontrollerade mot en riktig fil)
    "Tottenham Hotspur": "Tottenham", "Newcastle United": "Newcastle", "Brighton & Hove Albion": "Brighton",
    "Brighton and Hove Albion": "Brighton", "West Ham United": "West Ham", "Leeds United": "Leeds", "Leicester City": "Leicester",
    "Ipswich Town": "Ipswich", "AC Milan": "Milan", "AS Roma": "Roma", "Hellas Verona": "Verona", "Internazionale": "Inter",
    "Inter Milan": "Inter", "FC Internazionale": "Inter", "SSC Napoli": "Napoli", "SS Lazio": "Lazio",
    "Bayern München": "Bayern Munich", "FC Bayern München": "Bayern Munich", "Borussia Dortmund": "Dortmund",
    "Borussia Mönchengladbach": "M'gladbach", "Borussia Monchengladbach": "M'gladbach", "Mönchengladbach": "M'gladbach",
    "Eintracht Frankfurt": "Ein Frankfurt", "Bayer Leverkusen": "Leverkusen", "Bayer 04 Leverkusen": "Leverkusen",
    "1. FC Köln": "FC Koln", "FC Köln": "FC Koln", "Köln": "FC Koln", "FSV Mainz 05": "Mainz", "1. FSV Mainz 05": "Mainz",
    "Mainz 05": "Mainz", "VfB Stuttgart": "Stuttgart", "VfL Wolfsburg": "Wolfsburg", "SC Freiburg": "Freiburg",
    "FC Augsburg": "Augsburg", "TSG Hoffenheim": "Hoffenheim", "TSG 1899 Hoffenheim": "Hoffenheim", "1899 Hoffenheim": "Hoffenheim",
    "1. FC Union Berlin": "Union Berlin", "FC St. Pauli": "St Pauli", "St. Pauli": "St Pauli", "1. FC Heidenheim": "Heidenheim",
    "1. FC Heidenheim 1846": "Heidenheim", "Hamburger SV": "Hamburg", "SV Werder Bremen": "Werder Bremen",
    "RasenBallsport Leipzig": "RB Leipzig", "Holstein Kiel": "Holstein Kiel", "VfL Bochum": "Bochum",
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
        for liga in (*LIGA_KOD.values(), *ANTAL_EXTRA):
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


RATTNING_VANTA_H = 2.5    # timmar efter avspark innan resultatet efterfrågas
RATTNING_MAX_D = 6        # äldre öppna spel väntar inte längre på football-data (de blir ogiltiga efter fem dygn)
RATTNING_PAUS_H = 3       # den pågående säsongens filer hämtas högst så här ofta för rättningen
RATTNING_STATUS = "rattning_hamtad.json"


def hamta_for_rattning(mapp: str | Path, now: datetime, starter, paus: float = 1.0,
                       oppna=urllib.request.urlopen) -> int:
    """Hämtar den pågående säsongens filer när ett öppet spel väntar på resultat (fel som rättats 2026-12-15).

    Förut hämtades filerna bara när någon liga hade match inom 36 timmar, så måndagens spel rättades först vid
    nästa omgång. starter: avsparkstider (ISO) för öppna spel. Högst en hämtning per RATTNING_PAUS_H timmar;
    tiden sparas i mappen (filernas ändringstid säger inget, mappen checkas ut på nytt i varje körning).
    """
    mapp = Path(mapp)
    vantar = False
    for x in starter:
        try:
            t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
        except ValueError:
            continue
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        if now - timedelta(days=RATTNING_MAX_D) <= t <= now - timedelta(hours=RATTNING_VANTA_H):
            vantar = True
            break
    if not vantar:
        return 0
    status = mapp / RATTNING_STATUS
    try:
        senast = datetime.fromisoformat(json.loads(status.read_text(encoding="utf-8"))["tid"])
        if now - senast < timedelta(hours=RATTNING_PAUS_H):
            return 0
    except (OSError, ValueError, KeyError, TypeError):
        pass
    mapp.mkdir(parents=True, exist_ok=True)
    kod, n = sasongskod(now), 0
    for liga in (*LIGA_KOD.values(), *ANTAL_EXTRA):
        try:
            with oppna(urllib.request.Request(f"{BAS_URL}/{kod}/{liga}.csv", headers=UA), timeout=30) as r:
                data = r.read()
            if data[:200].lstrip(b"\xef\xbb\xbf").startswith(b"Div"):
                (mapp / f"{liga}_{kod}.csv").write_bytes(data)
                n += 1
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print(f"football-data: {liga} {kod} kunde inte hämtas ({getattr(e, 'reason', e)}).")
        time.sleep(paus)
    status.write_text(json.dumps(dict(tid=now.isoformat(timespec="seconds"), filer=n)), encoding="utf-8")
    return n


def live_prognoser(mapp: str | Path, matcher: list[dict]) -> dict:
    """Modellens 1X2 för kommande matcher: {event_id: {"1": p, "X": p, "2": p}}.

    matcher: dictar med event_id, liga (championship/ligue1/laliga), home och away (The Odds API:s namn).
    Matcher där ett lag inte går att hitta eller har spelat för få matcher får ingen prognos.
    """
    tillstand: dict = {}
    d = bygg_indata(las_historik(mapp, egna=True), tillstand)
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
        start = pd.Timestamp(m["start"]).tz_convert(None).normalize() if m.get("start") else None
        rader.append(dict(liga=kod, **L.fore_match(h, a, start, sasongskod(start) if start is not None else None)))
        ids.append(m["event_id"])
    if not rader:
        return {}
    p = prognos(par, pd.DataFrame(rader))
    return {e: {"1": float(x[0]), "X": float(x[1]), "2": float(x[2])} for e, x in zip(ids, p)}
