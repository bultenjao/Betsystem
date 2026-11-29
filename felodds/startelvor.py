"""Startelvor från apifootball.com som faktorer i fotbollsmodellen (plan avsnitt 35).

Allt om en spelare räknas bara från lagets tidigare matcher. Faktorerna beskriver matchens startelva, som är känd
ungefär en timme före avspark. Data: apifootball.com (startelvor) och football-data.co.uk (matcher och odds).
"""
from __future__ import annotations

import gzip
import json
from collections import Counter, deque
from pathlib import Path

import numpy as np
import pandas as pd

LIGA_KOD = {"championship": "E1", "ligue1": "F1", "laliga": "SP1"}
FONSTER = 10            # lagets senaste matcher
ORDINARIE_MIN = 6       # ordinarie = startat minst så många av de senaste FONSTER matcherna
MIN_HISTORIK = 5        # laget måste ha så många tidigare matcher med startelva, annars blir faktorn 0
FAKTORER = ("ordinarie", "rutin", "kontinuitet", "malvakt", "malskyttar")


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def las(mapp: str | Path) -> pd.DataFrame:
    """En rad per spelad match med startelva: liga, säsong, datum, lag-id, resultat, startspelare, målvakt, målskyttar."""
    rader = []
    for f in sorted(Path(mapp).glob("*_*.json.gz")):
        liga, ar = f.name.split(".")[0].rsplit("_", 1)
        if liga not in LIGA_KOD:
            continue
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            matcher = json.load(fh)
        for e in matcher:
            lu = e.get("lineup") or {}
            sh = [str(p.get("player_key")) for p in (lu.get("home") or {}).get("starting_lineups") or [] if p.get("player_key")]
            sa = [str(p.get("player_key")) for p in (lu.get("away") or {}).get("starting_lineups") or [] if p.get("player_key")]
            hg, ag = _int(e.get("match_hometeam_ft_score")), _int(e.get("match_awayteam_ft_score"))
            steg = str(e.get("stage_name") or "").lower()      # seriespelet heter "Current", "Regular Season" eller ligans namn
            if len(sh) != 11 or len(sa) != 11 or hg is None or ag is None or any(x in steg for x in ("play", "relegation", "final")):
                continue
            mv = lambda sida: next((str(p.get("player_key")) for p in (lu.get(sida) or {}).get("starting_lineups") or []
                                    if str(p.get("lineup_position")) == "1"), None)
            mal = e.get("goalscorer") or []
            rader.append(dict(
                liga=LIGA_KOD[liga], sasong=f"{int(ar) % 100:02d}{(int(ar) + 1) % 100:02d}", datum=pd.Timestamp(e["match_date"]),
                match_id=str(e.get("match_id")), home_id=str(e.get("match_hometeam_id")), away_id=str(e.get("match_awayteam_id")),
                home_namn=e.get("match_hometeam_name"), away_namn=e.get("match_awayteam_name"), hg=hg, ag=ag,
                start_h=sh, start_a=sa, mv_h=mv("home"), mv_a=mv("away"),
                mal_h=[str(g["home_scorer_id"]) for g in mal if g.get("home_scorer_id")],
                mal_a=[str(g["away_scorer_id"]) for g in mal if g.get("away_scorer_id")]))
    d = pd.DataFrame(rader)
    return d.sort_values(["datum", "liga", "match_id"]).reset_index(drop=True) if not d.empty else d


class _Lag:
    def __init__(self):
        self.elvor: deque = deque(maxlen=FONSTER)       # startelvor (mängder)
        self.malvakter: deque = deque(maxlen=FONSTER)
        self.mal: deque = deque(maxlen=FONSTER)          # målskyttar per match (listor)

    def fore(self, elva: list, malvakt) -> dict:
        """Lagets värden för dagens startelva, ur lagets tidigare matcher. Tomt om historiken är för kort."""
        if len(self.elvor) < MIN_HISTORIK:
            return {}
        starter = Counter(p for e in self.elvor for p in e)
        skala = FONSTER / len(self.elvor)                # ett lag med färre än tio matcher räknas upp till tio
        ordinarie = {p for p, n in starter.items() if n * skala >= ORDINARIE_MIN}
        mv = Counter(m for m in self.malvakter if m)
        mal = Counter(p for m in self.mal for p in m)
        tot = sum(mal.values())
        return dict(
            ordinarie=len(ordinarie & set(elva)) / len(ordinarie) if ordinarie else np.nan,
            rutin=float(np.mean([starter.get(p, 0) * skala for p in elva])),
            kontinuitet=float(len(set(elva) & self.elvor[-1])),
            malvakt=float(malvakt == mv.most_common(1)[0][0]) if mv and malvakt else np.nan,
            malskyttar=sum(n for p, n in mal.items() if p in set(elva)) / tot if tot else np.nan)

    def efter(self, elva: list, malvakt, mal: list):
        self.elvor.append(set(elva))
        self.malvakter.append(malvakt)
        self.mal.append(list(mal))


def faktorer(lu: pd.DataFrame) -> pd.DataFrame:
    """Lägger till f_<faktor> (hemma minus borta; 0 när något lag saknar underlag) och har_elva på varje match."""
    lag: dict[tuple, _Lag] = {}
    ut = {f"f_{k}": np.zeros(len(lu)) for k in FAKTORER}
    har = np.zeros(len(lu), dtype=bool)
    for i, r in enumerate(lu.itertuples()):
        H, A = lag.setdefault((r.liga, r.home_id), _Lag()), lag.setdefault((r.liga, r.away_id), _Lag())
        h, a = H.fore(r.start_h, r.mv_h), A.fore(r.start_a, r.mv_a)
        if h and a:
            har[i] = True
            for k in FAKTORER:
                if h[k] == h[k] and a[k] == a[k]:
                    ut[f"f_{k}"][i] = h[k] - a[k]
        H.efter(r.start_h, r.mv_h, r.mal_h)
        A.efter(r.start_a, r.mv_a, r.mal_a)
    return lu.assign(har_elva=har, **ut)


def lagnamn(lu: pd.DataFrame, fd: pd.DataFrame) -> dict:
    """{(liga, lag-id): football-datas lagnamn}, bestämt av matcher med samma datum och resultat (majoritet)."""
    nyckel = fd.groupby(["liga", "datum", "hg", "ag"])
    roster: dict[tuple, Counter] = {}
    for r in lu.itertuples():
        try:
            g = nyckel.get_group((r.liga, r.datum, float(r.hg), float(r.ag)))
        except KeyError:
            continue
        if len(g) != 1:                      # flera matcher samma dag med samma resultat: ingen säker röst
            continue
        roster.setdefault((r.liga, r.home_id), Counter())[g["home"].iloc[0]] += 1
        roster.setdefault((r.liga, r.away_id), Counter())[g["away"].iloc[0]] += 1
    return {k: v.most_common(1)[0][0] for k, v in roster.items() if v.most_common(1)[0][1] >= 3}


def koppla(fd: pd.DataFrame, lu: pd.DataFrame) -> pd.DataFrame:
    """football-datas matcher med startelvornas faktorer (har_elva = False där startelva saknas)."""
    namn = lagnamn(lu, fd)
    x = lu.assign(home=[namn.get((l, i)) for l, i in zip(lu["liga"], lu["home_id"])],
                  away=[namn.get((l, i)) for l, i in zip(lu["liga"], lu["away_id"])]).dropna(subset=["home", "away"])
    kol = ["har_elva"] + [f"f_{k}" for k in FAKTORER]
    x = x[["liga", "sasong", "home", "away", "datum"] + kol].rename(columns={"datum": "datum_elva"})
    # samma lagpar kan förekomma flera gånger (kval, omspel): välj matchen närmast i datum, högst två dagar ifrån
    m = fd[["liga", "sasong", "home", "away", "datum"]].reset_index().merge(x, on=["liga", "sasong", "home", "away"])
    m["avst"] = (m["datum_elva"] - m["datum"]).abs()
    m = m[m["avst"] <= pd.Timedelta(days=2)].sort_values("avst").drop_duplicates("index").set_index("index")
    ut = fd.copy()
    ut["har_elva"] = m["har_elva"].reindex(fd.index).fillna(False).astype(bool)
    for k in FAKTORER:
        ut[f"f_{k}"] = m[f"f_{k}"].reindex(fd.index).where(ut["har_elva"], 0.0).fillna(0.0)
    return ut
