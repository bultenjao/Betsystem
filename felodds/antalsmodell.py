"""Antalsmodeller för fotboll: hörnor, kort, skott, skott på mål och mål (plan avsnitt 38).

Lagets väntade antal = ligans snitt (hemma eller borta) × lagets styrka framåt × motståndarens styrka bakåt.
Styrkorna är tidsviktade snitt av tidigare matcher, krympta mot 1. Antalet antas negativt binomialfördelat.
Samma uppbyggnad som hockeyns skottmodell (felodds/skottmodell.py), en uppsättning per liga och statistik.
Allt bygger bara på tidigare matcher. Data: football-data.co.uk.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .skottmodell import ligans_niva, p_over, p_over_total  # noqa: F401  (samma fördelningar som för hockeyns skott)

# statistik -> (kolumn hemma, kolumn borta) efter las_statistik
STATISTIK = {"hornor": ("hc", "ac"), "kort": ("kort_h", "kort_a"), "skott": ("hs", "as_"), "sot": ("hst", "ast"),
             "mal": ("hg", "ag"), "fouls": ("hf", "af"), "raddn": ("rd_h", "rd_a")}
NAMN = {"hornor": "hörnor", "kort": "kort", "skott": "skott", "sot": "skott på mål", "mal": "mål", "fouls": "fouls",
        "raddn": "räddningar"}
START = {"hornor": (5.5, 4.5), "kort": (1.9, 2.2), "skott": (13.0, 10.5), "sot": (4.6, 3.7), "mal": (1.45, 1.15),
         "fouls": (11.5, 12.0), "raddn": (2.6, 3.2)}
# Modellversion 4 (plan avsnitt 64): fouls och målvaktsräddningar, med egen resultatfil
V4 = ("fouls", "raddn")
RESULTATFIL_V4 = "fotboll_antal_v4.json"
HALVERINGAR, PRIORER = (8.0, 15.0, 30.0), (5.0, 10.0)       # väljs på träningssäsongerna (scripts/fotboll_antal.py)
LIGA_HALVERING = 400.0      # ligans snitt följer med långsamt (ungefär en säsong)
MIN_MATCHER = 300           # så många matcher i ligan krävs innan spridningen skattas
SE = 0.05                   # osäkerhet per spel i sannolikheten (tumregel, som för hockeyns skott)
RESULTATFIL = "fotboll_antal.json"
RESULTATFIL_EXTRA = "fotboll_antal_extra.json"      # Premier League, Serie A och Bundesliga (plan avsnitt 41)
EXTRA_LIGOR = ("E0", "I1", "D1")
KORT_ROTT = 2                # ett rött kort räknas som två kort i kortmarknaderna (Unibets regel)
KORTREGEL = 2                # spel rättade med den regeln märks kortregel=2 (äldre kontrolleras om en gång)


def kort_ur_lista(kort) -> tuple[list[int], list[int]]:
    """Kort per lag (hemma, borta) ur apifootballs kortlista, spelare för spelare, och antalet spelare per lag som
    fått två gula och sedan rött.

    Ett gult är 1 kort och ett rött 2. Två gula som ger rött är 3 kort: det andra gula räknas inte för sig, så en
    spelare kan aldrig ge mer än 3 (användaren 2026-12-30). Källans lagsummor räknar då 2 gula + 1 rött = 4, och
    football-data 4 (England oftast bara det röda = 2).
    """
    per: dict = {}
    for k in kort or []:
        if not isinstance(k, dict):
            continue
        for i, sida in enumerate(("home", "away")):
            namn = str(k.get(f"{sida}_fault") or "").strip()
            typ = str(k.get("card") or "").lower()
            if not namn or not ("yellow" in typ or "red" in typ):
                continue
            p = per.setdefault((i, namn), [0, 0])
            p[1 if "red" in typ else 0] += 1
            break
    antal, dubbla = [0, 0], [0, 0]
    for (i, _), (gula, roda) in per.items():
        antal[i] += min(gula, 1) + KORT_ROTT * min(roda, 1)
        dubbla[i] += 1 if gula >= 2 and roda else 0
    return antal, dubbla


def las_statistik(d: pd.DataFrame) -> pd.DataFrame:
    """Lägger till kort per lag på historiken från fotbollsmodell.las_historik.

    Ett rött kort räknas som 2 kort, som hos Unibet (användaren 2026-12-19); ett gult som 1. Finns `kr_h`/`kr_a`
    (lag med en spelare som fått två gula och rött, räknat spelare för spelare) gäller de.
    """
    d = d.copy()
    d["kort_h"], d["kort_a"] = d["hy"] + KORT_ROTT * d["hr"], d["ay"] + KORT_ROTT * d["ar"]
    for kol, ratt in (("kort_h", "kr_h"), ("kort_a", "kr_a")):
        if ratt in d.columns:
            d[kol] = d[ratt].astype(float).fillna(d[kol])
    # målvaktens räddningar ≈ motståndarens skott på mål minus motståndarens mål (football-data saknar räddningar)
    if {"ast", "ag", "hst", "hg"} <= set(d.columns):
        egna = {"rd_h", "rd_a"} <= set(d.columns)        # källans egna räddningar (snabbrättningen) går före uträkningen
        for kol, skott, mal in (("rd_h", "ast", "ag"), ("rd_a", "hst", "hg")):
            raknat = (d[skott] - d[mal]).clip(lower=0)
            d[kol] = d[kol].astype(float).fillna(raknat) if egna else raknat
    return d


class Tillstand:
    """Löpande tillstånd för en liga och en statistik."""

    def __init__(self, stat: str, halvering: float, prior: float, liga_halvering: float | None = None, norm: bool = False):
        self.norm, self.sedd = norm, {}              # dela med ligans snittstyrka (plan avsnitt 70, variant 172)
        self.stat, self.prior = stat, prior
        self.a = 0.5 ** (1 / halvering)
        self.b = 0.5 ** (1 / (liga_halvering or LIGA_HALVERING))
        self.lag: dict[str, list[float]] = {}        # lag -> [summa framåt, summa bakåt, viktsumma]
        self.n = 0
        self.w = self.sh = self.sa = 0.0             # ligans viktade summor
        self.s_over = self.s_mu2 = 0.0               # för spridningen k
        self.s_rr = self.s_r1 = self.s_r2 = self.s_r11 = self.s_r22 = 0.0   # för korrelationen mellan lagen

    def snitt(self) -> tuple[float, float]:
        return (self.sh / self.w, self.sa / self.w) if self.n >= 30 else START[self.stat]

    def styrka(self, lag: str) -> tuple[float, float]:
        s = self.lag.get(lag, (0.0, 0.0, 0.0, 0))
        return (s[0] + self.prior) / (s[2] + self.prior), (s[1] + self.prior) / (s[2] + self.prior)

    def matcher(self, lag: str) -> int:
        return int(self.lag[lag][3]) if lag in self.lag else 0

    def vantat(self, home: str, away: str) -> tuple[float, float]:
        lh, la = self.snitt()
        fh, bh = self.styrka(home)
        fa, ba = self.styrka(away)
        r = ligans_niva(self.styrka, self.sedd, self.n) if self.norm else 1.0
        return lh * fh * ba / r, la * fa * bh / r

    def spridning(self) -> tuple[float, float]:
        """(k, rho): varians = mu + mu²/k, och korrelationen mellan lagens avvikelser."""
        if self.n < MIN_MATCHER:
            return 30.0, 0.0
        over = self.s_over / (2 * self.n)
        k = (self.s_mu2 / (2 * self.n)) / over if over > 1e-9 else 1e6
        n = self.n
        cov = self.s_rr / n - (self.s_r1 / n) * (self.s_r2 / n)
        v1, v2 = self.s_r11 / n - (self.s_r1 / n) ** 2, self.s_r22 / n - (self.s_r2 / n) ** 2
        rho = cov / np.sqrt(v1 * v2) if v1 > 0 and v2 > 0 else 0.0
        return float(max(k, 2.0)), float(np.clip(rho, -0.5, 0.5))

    def uppdatera(self, home: str, away: str, yh: float, ya: float):
        if not (yh == yh and ya == ya):
            return
        mu_h, mu_a = self.vantat(home, away)
        self.s_over += (yh - mu_h) ** 2 - mu_h + (ya - mu_a) ** 2 - mu_a
        self.s_mu2 += mu_h ** 2 + mu_a ** 2
        r1, r2 = yh - mu_h, ya - mu_a
        self.s_rr += r1 * r2
        self.s_r1 += r1
        self.s_r2 += r2
        self.s_r11 += r1 * r1
        self.s_r22 += r2 * r2
        lh, la = self.snitt()
        for lag, fram, bak in ((home, yh / lh, ya / la), (away, ya / la, yh / lh)):
            s = self.lag.setdefault(lag, [0.0, 0.0, 0.0, 0])
            s[0], s[1], s[2], s[3] = self.a * s[0] + fram, self.a * s[1] + bak, self.a * s[2] + 1.0, s[3] + 1
            self.sedd[lag] = self.n
        self.n += 1
        self.w = self.b * self.w + 1.0
        self.sh = self.b * self.sh + yh
        self.sa = self.b * self.sa + ya


def walk_forward(d: pd.DataFrame, stat: str, halvering: float, prior: float, norm: bool = False) -> pd.DataFrame:
    """En rad per match med modellens väntevärden och spridning FÖRE matchen. d: från las_statistik."""
    kh, ka = STATISTIK[stat]
    T: dict[str, Tillstand] = {}
    rader = []
    lage: dict[str, tuple] = {}          # liga -> (dag, k, rho): spridningen skattas om en gång per dag
    for r in d.sort_values(["datum", "liga", "home"]).itertuples():
        L = T.setdefault(r.liga, Tillstand(stat, halvering, prior, norm=norm))
        dag = r.datum.normalize()
        if lage.get(r.liga, (None,))[0] != dag:
            lage[r.liga] = (dag, *L.spridning())
        _, k, rho = lage[r.liga]
        mu_h, mu_a = L.vantat(r.home, r.away)
        yh, ya = getattr(r, kh), getattr(r, ka)
        rader.append((r.datum, r.liga, r.sasong, r.home, r.away, yh, ya, mu_h, mu_a, k, rho, L.n))
        L.uppdatera(r.home, r.away, yh, ya)
    return pd.DataFrame(rader, columns=["datum", "liga", "sasong", "home", "away", "yh", "ya", "mu_h", "mu_a", "k", "rho",
                                        "n_fore"])


def tillstand_efter(d: pd.DataFrame, stat: str, halvering: float, prior: float,
                    liga_halvering: float | None = None, norm: bool = False) -> dict[str, Tillstand]:
    """Tillståndet per liga efter alla matcher i d (för kommande matcher)."""
    kh, ka = STATISTIK[stat]
    T: dict[str, Tillstand] = {}
    for r in d.sort_values(["datum", "liga", "home"]).itertuples():
        T.setdefault(r.liga, Tillstand(stat, halvering, prior, liga_halvering, norm)).uppdatera(r.home, r.away, getattr(r, kh), getattr(r, ka))
    return T


def p_bada_gor_mal(mu_h: float, mu_a: float, k: float) -> float:
    """P(båda lagen gör minst ett mål), lagen antas oberoende (plan avsnitt 38 B)."""
    return float(p_over(mu_h, k, 0.5) * p_over(mu_a, k, 0.5))


def las_resultat(root: str | Path, extra: bool = False) -> dict:
    """Valideringens resultat: valda parametrar och godkända linjer. extra=True: de tre nya ligorna. Tom dict om filen saknas."""
    try:
        return json.loads((Path(root) / "data" / (RESULTATFIL_EXTRA if extra else RESULTATFIL)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def las_resultat_v4(root: str | Path) -> dict:
    """Avsnitt 64 (fouls och räddningar): parametrar och godkända linjer per grupp ("bas", "extra"). Tom dict om filen saknas."""
    try:
        return json.loads((Path(root) / "data" / RESULTATFIL_V4).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def godkanda_linjer(root: str | Path, extra: bool = False) -> set[tuple[str, float]]:
    """{(familj, linje)}: familj är t.ex. "fb_hornor_total", "fb_kort_lag" eller "fb_mal_btts" (linje 0,5)."""
    v4 = (las_resultat_v4(root).get("godkanda") or {}).get("extra" if extra else "bas") or []
    return {(str(f), float(x)) for f, x in [*las_resultat(root, extra).get("godkanda", []), *v4]}
