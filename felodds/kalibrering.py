"""Modellversion 2 efter provperioden (plan avsnitt 61): de omkalibreringar som klarade de förregistrerade kraven.

Godkänt 2026-12-19 (data/kalibrering_fotboll.json, kalibrering_nhl.json, kalibrering_spelare.json):
  129 fotboll, matchens kort (alla fem ligorna) och lagens skott: logit(p') = a + b · logit(p_över).
  133 fotboll, kort i Premier League och Championship när domaren är känd: domarens kort per match krympt mot ligans snitt
      med 20 matcher som faktor på båda lagens väntade kort, sedan omkalibrering per familj.
  132 hockey, spelarens skott på mål: omkalibrering.
Inte godkänt (används inte): hörnor, skott på mål och matchens skott i fotboll, lagens kort utan domare, domaren utan
kalibrering (131), hockeyns lag- och matchskott (130), spelarens poäng och assist.

Användarens beslut 2026-12-19: den nya modellen gäller bara filer för matcher som inte redan laddats upp. Matcher vars
filer fanns när versionen infördes (GAMLA) räknas med den gamla modellen, även vid ombyggnad, tills filen laddas upp på nytt efter testperiodens start
(användarens beslut samma kväll, OMLADDADE).
"""
from __future__ import annotations

import math
import urllib.request
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import modellkoll as MK

VERSION = "v2"
INFORD = "2026-12-19"
FOTBOLL = {'fb_kort_total': (0.07487, 0.99506), 'fb_skott_lag': (0.00975, 0.95955)}
DOMARE_K = 20
DOMARLIGOR = ("E0", "E1")
DOMARE = {'fb_kort_total': (0.06486, 0.97869), 'fb_kort_lag': (0.02788, 0.93306)}
SPELARE = {'player_shots': (-0.03728, 0.99302)}
FIXTURES = "https://www.football-data.co.uk/fixtures.csv"
FIXTURES_FIL = "fixtures.csv"
FIXTURES_H = 3          # hämtas högst var tredje timme

# Kambis matchid för filer som var uppladdade när version 2 infördes (grenen data, mapparna 2026-12-18 och framåt)
GAMLA = frozenset((
    "1027911526", "1027911527", "1027911627", "1027911630", "1027911633", "1028072746",
    "1028072747", "1028072748", "1028072800", "1028072853", "1028142810", "1028142811",
    "1028142812", "1028142815", "1028142825", "1028142877", "1028142880", "1028142891",
    "1028142892", "1028142893", "1028142895", "1028142901", "1028209133", "1028209134",
    "1028209135", "1028209138", "1028230583", "1028230585", "1028230590", "1028230597",
    "1028230599", "1028230603", "1028410670", "1028410691", "1028410696", "1028410699",
    "1028410700", "1028410705", "1028410707", "1028410711", "1028410715", "1028410718",
    "1028449326",
))


# Användarens beslut 2026-12-19 kväll: en match som laddas upp på nytt efter testperiodens start räknas med den nya
# modellen och i testperioden, som en ny match. Kambis matchid sparas i data/omladdade.json av inkorgen (OMLADDADE_FIL).
OMLADDADE_FIL = "omladdade.json"
OMLADDADE: set[str] = set()


def las_omladdade(udata) -> set[str]:
    """Läser in matcherna som laddats upp på nytt efter testperiodens start (anropas av analyserna och sidan)."""
    import json
    try:
        d = json.loads((Path(udata) / OMLADDADE_FIL).read_text(encoding="utf-8"))
        OMLADDADE.clear()
        OMLADDADE.update(str(x) for x in (d.get("matcher") or {}))
    except (OSError, ValueError, AttributeError):
        pass
    return OMLADDADE


def spara_omladdade(udata, event_ids, nu: datetime) -> int:
    """Bokför gamla matcher (GAMLA, GAMLA_V3) vars filer laddats upp på nytt efter testperiodens start."""
    import json
    from .pappersbok import fore_test
    if fore_test(nu):
        return 0
    nya = [str(e) for e in event_ids if str(e) in GAMLA_V3]
    if not nya:
        return 0
    f = Path(udata) / OMLADDADE_FIL
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    m = d.get("matcher") or {}
    for e in nya:
        m.setdefault(e, nu.isoformat(timespec="minutes"))
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(dict(matcher=m), ensure_ascii=False, indent=1), encoding="utf-8")
    OMLADDADE.update(nya)
    return len(nya)


def ny_modell(event_id) -> bool:
    """Sant om matchen ska räknas med version 2 (den laddades inte upp före införandet, eller laddades upp på nytt)."""
    return str(event_id) not in GAMLA or str(event_id) in OMLADDADE


# Modellversion 3 (plan avsnitt 62, variant 135, godkänd 2026-12-19): spelarens skott på mål med istiden i powerplay,
# logit(p') = a + b · logit(p) + c · x, x = andel istid i powerplay senaste fem minus andelen i fönstret (spelarlogg.pp_andel_x).
# Gäller matcher vars filer inte var uppladdade när versionen infördes (GAMLA_V3 = alla NHL-filer på grenen data då).
VERSION3 = "v3"
VERSION4 = "v4"         # nya marknader (plan avsnitt 64): fouls, räddningar, PP-mål och PP-poäng
INFORD3 = "2026-12-19"
PP_SKOTT = (-0.03605, 0.99314, 0.23907)
GAMLA_V3 = GAMLA | frozenset((
    "1028410721", "1028410722", "1028410723", "1028410724", "1028410728", "1028410731", "1028410732", "1028410734",
    "1028410741", "1028410744", "1028410779", "1028410780",
))


# Modellversion 5 (plan avsnitt 70, varianterna 167 och 170, godkända 2026-12-29), gäller från januaristarten (januari.PA):
# fotbollens skott, skott på mål och räddningar med snabbare ligasnitt (halveringstid i matcher) och omkalibrering per familj,
# och NHL-lagens skott med match dagen efter match: väntade skott × exp(eget b · egen + motståndarens b · motståndarens).
VERSION5 = "v5"
LIGA_HALV5 = {"skott": 100.0, "sot": 200.0, "raddn": 200.0}
FOTBOLL5 = {"fb_skott_lag": (0.01592, 0.96414), "fb_skott_total": (-0.00611, 0.95898), "fb_sot_lag": (-0.02058, 0.96968),
            "fb_sot_total": (-0.03828, 0.98525), "fb_raddn_lag": (0.00792, 0.97989), "fb_raddn_total": (-0.00466, 0.96467)}
NIVA5 = ()          # variant 172 (ligans drift räknas en gång) klarade inte kravet på Unibets linjer i december; används inte
NHL_BACK2BACK = (-0.02277, 0.02922)


def back2back(egen: bool, motst: bool) -> float:
    return math.exp(NHL_BACK2BACK[0] * bool(egen) + NHL_BACK2BACK[1] * bool(motst))


def spelade_dagen_fore(schema, datum: str) -> set:
    """Lagens id med en grundseriematch dagen före datum (NHL:s matchdatum), ur matchlistan nhl_games_<säsong>.json."""
    d = (datetime.fromisoformat(datum) - timedelta(days=1)).strftime("%Y-%m-%d")
    return {x[k] for x in schema or [] if str(x.get("gameDate")) == d and x.get("gameType") == 2 for k in ("homeTeamId", "visitingTeamId")}


def ny_modell3(event_id) -> bool:
    """Sant om spelarens skott ska räknas med version 3 (filen laddades inte upp före införandet)."""
    return str(event_id) not in GAMLA_V3 or str(event_id) in OMLADDADE


def kalibrera3(p: float, x: float, abc: tuple[float, float, float]) -> float:
    p = min(max(float(p), 1e-6), 1 - 1e-6)
    a, b, c = abc
    return 1 / (1 + math.exp(-(a + b * math.log(p / (1 - p)) + c * float(x or 0.0))))


def kalibrera(p: float, ab: tuple[float, float]) -> float:
    p = min(max(float(p), 1e-6), 1 - 1e-6)
    a, b = ab
    return 1 / (1 + math.exp(-(a + b * math.log(p / (1 - p)))))


def hamta_fixtures(mapp: Path, now: datetime | None = None, oppna=urllib.request.urlopen) -> bool:
    """football-datas lista över kommande matcher (med domare i England), högst var tredje timme. Fel stoppar inget men
    skrivs ut (2026-12-30: paketet requests fanns inte i molnet, felet syntes inte och domaren användes aldrig)."""
    now = now or datetime.now(timezone.utc)
    f = Path(mapp) / FIXTURES_FIL
    try:
        if f.exists() and now.timestamp() - f.stat().st_mtime < FIXTURES_H * 3600:
            return True
        with oppna(urllib.request.Request(FIXTURES, headers={"User-Agent": "felodds-privat-analys/0.1"}), timeout=30) as r:
            data = r.read()
        if not data.lstrip(b"\xef\xbb\xbf").startswith(b"Div"):
            raise ValueError("oväntat innehåll")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        return True
    except Exception as e:
        print(f"Domarlistan kunde inte hämtas ({type(e).__name__}): korten räknas utan domare.")
        return False


class Domare:
    """Domarens kort per match i tidigare matcher och kvällens domare ur fixtures.csv (Premier League och Championship)."""

    def __init__(self, mapp: Path):
        import pandas as pd
        self.kommande: dict = {}
        self.summa: dict = {}
        self.antal: dict = {}
        self.snitt: dict = {}
        mapp = Path(mapp)
        for liga in DOMARLIGOR:
            tot, n = 0.0, 0
            for fil in sorted(mapp.glob(f"{liga}_*.csv")):
                try:
                    x = pd.read_csv(fil, encoding="latin-1", on_bad_lines="skip")
                    x.columns = [c.lstrip("\ufeff").replace("ï»¿", "") for c in x.columns]
                    if "Referee" not in x.columns:
                        continue
                    kort = x["HY"] + x["HR"] + x["AY"] + x["AR"]
                except Exception as e:
                    MK.fel(f"domarens historik {fil.name}", e)
                    continue
                for dom, k in zip(x["Referee"].astype(str).str.strip(), kort):
                    if k != k:
                        continue
                    tot, n = tot + float(k), n + 1
                    if len(dom) > 1 and dom != "nan":
                        self.summa[(liga, dom)] = self.summa.get((liga, dom), 0.0) + float(k)
                        self.antal[(liga, dom)] = self.antal.get((liga, dom), 0) + 1
            for r in self._egna(mapp, liga):
                k = sum(float(r.get(x) or 0) for x in ("hy", "hr", "ay", "ar"))
                tot, n = tot + k, n + 1
                if r.get("domare"):
                    self.summa[(liga, r["domare"])] = self.summa.get((liga, r["domare"]), 0.0) + k
                    self.antal[(liga, r["domare"])] = self.antal.get((liga, r["domare"]), 0) + 1
            if n:
                self.snitt[liga] = tot / n
        try:
            fx = pd.read_csv(mapp / FIXTURES_FIL, encoding="utf-8-sig")
            for r in fx.itertuples():
                if r.Div in DOMARLIGOR and isinstance(r.Referee, str) and len(r.Referee.strip()) > 1:
                    self.kommande[(r.Div, str(r.HomeTeam).strip(), str(r.AwayTeam).strip())] = r.Referee.strip()
        except Exception as e:
            MK.fel("domarlistan", e)

    @staticmethod
    def _egna(mapp: Path, liga: str) -> list[dict]:
        """Spelade matcher som football-datas fil ännu saknar (`fotboll_luckor`; 2027-01-01)."""
        from . import fotboll_luckor as LU
        ut = []
        for r in LU.las(mapp).get("rader") or []:
            if r.get("liga") != liga:
                continue
            try:
                rubrik, *rader = (Path(mapp) / f"{liga}_{r['sasong']}.csv").read_text(encoding="latin-1").splitlines()
            except (OSError, ValueError):
                continue
            if not any(f",{r['home']},{r['away']}," in x for x in rader):
                ut.append(r)
        return ut

    def faktor(self, liga: str, home: str, away: str) -> tuple[float, str] | None:
        """(faktor, domare) eller None om domaren inte är känd."""
        dom = self.kommande.get((liga, home, away))
        snitt = self.snitt.get(liga)
        if not dom or not snitt:
            return None
        s, n = self.summa.get((liga, dom), 0.0), self.antal.get((liga, dom), 0)
        return ((s + DOMARE_K * snitt) / (n + DOMARE_K)) / snitt, dom
