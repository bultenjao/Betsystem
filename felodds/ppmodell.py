"""NHL:s PP-mål och spelarens PP-poäng (plan avsnitt 64, varianterna 147–149).

Facit och underlag ur NHL:s play-by-play (målen med numerärt läge, målskytt och assist; scripts/nhl_ppmal_hamta.py).
PP-mål per lag: samma antalsmodell som fotbollens hörnor (felodds/antalsmodell.Tillstand). PP-poäng: spelarens
tidsviktade PP-poäng per match krympt mot positionens snitt, P(minst 1) = 1 − e^(−λ). Bara tidigare matcher används.
"""
from __future__ import annotations

import gzip
import json
import math
import time
from pathlib import Path

import pandas as pd

from . import antalsmodell as A

A.START.setdefault("ppmal", (0.62, 0.55))
STAT = "ppmal"
LIGA = "NHL"
RESULTATFIL = "nhl_pp_v4.json"


def ar_pp(sit, hemma: bool) -> bool:
    """Målet gjordes i powerplay: fler utespelare än motståndaren och egen målvakt i mål, eller minst två fler."""
    s = str(sit or "").zfill(4)
    if not s.isdigit() or len(s) != 4:
        return False
    ag, ask, hsk, hg = (int(c) for c in s)
    egen, mot, mv = (hsk, ask, hg) if hemma else (ask, hsk, ag)
    d = egen - mot
    return d > 0 and (mv == 1 or d >= 2)


def las_matcher(mapp: Path, sasonger) -> list[dict]:
    ut = []
    for s in sasonger:
        f = Path(mapp) / f"{s}.jsonl.gz"
        if f.exists():
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                ut += [json.loads(r) for r in fh if r.strip()]
    ut.sort(key=lambda g: (g.get("datum") or "", g.get("id") or 0))
    return ut


def _sasong(gid) -> str:
    s = str(gid)[:4]
    return s[2:] + str(int(s) + 1)[2:]


def lagmatcher(matcher: list[dict]) -> pd.DataFrame:
    """En rad per match: datum, liga, sasong, home, away, pp_h, pp_a (PP-mål, utan straffläggning)."""
    rad = []
    for g in matcher:
        n = {}
        for sida in ("h", "a"):
            tid = g[sida]["id"]
            n[sida] = sum(1 for m in g["mal"] if m.get("lag") == tid and m.get("pt") != "SO" and ar_pp(m.get("sit"), sida == "h"))
        rad.append((pd.Timestamp(g["datum"]), LIGA, _sasong(g["id"]), g["h"]["ab"], g["a"]["ab"], n["h"], n["a"], g["id"]))
    return pd.DataFrame(rad, columns=["datum", "liga", "sasong", "home", "away", "pp_h", "pp_a", "gameId"])


def spelarmatcher(matcher: list[dict]) -> pd.DataFrame:
    """En rad per utespelare och match: PP-poäng (mål eller assist på PP-mål)."""
    rad = []
    for g in matcher:
        poang: dict[int, int] = {}
        for m in g["mal"]:
            if m.get("pt") == "SO":
                continue
            hemma = m.get("lag") == g["h"]["id"]
            if not ar_pp(m.get("sit"), hemma):
                continue
            for k in ("s", "a1", "a2"):
                if m.get(k):
                    poang[m[k]] = poang.get(m[k], 0) + 1
        for pid, lag, fn, en, pos in g.get("trupp") or []:
            if pos == "G" or not pid:
                continue
            ab = g["h"]["ab"] if lag == g["h"]["id"] else g["a"]["ab"]
            rad.append((pd.Timestamp(g["datum"]), g["id"], _sasong(g["id"]), pid, f"{fn} {en}".strip(), ab,
                        "D" if pos == "D" else "F", poang.get(pid, 0)))
    return pd.DataFrame(rad, columns=["datum", "gameId", "sasong", "spelare", "namn", "lag", "pos", "ppp"])


class Spelarlage:
    """Löpande tidsviktad PP-poäng per match för varje spelare, krympt mot positionens snitt."""

    def __init__(self, halvering: float, prior: float):
        self.a = 0.5 ** (1 / halvering)
        self.prior = prior
        self.s: dict[int, list[float]] = {}        # spelare -> [viktad summa, viktsumma, matcher, matcher med poäng]
        self.pos = {"F": [0.0, 0.0], "D": [0.0, 0.0]}

    def snitt(self, pos: str) -> float:
        s, n = self.pos[pos]
        return s / n if n > 50 else (0.30 if pos == "F" else 0.20)

    def lam(self, pid: int, pos: str) -> float:
        s = self.s.get(pid, [0.0, 0.0, 0, 0])
        return (s[0] + self.prior * self.snitt(pos)) / (s[1] + self.prior)

    def p(self, pid: int, pos: str) -> float:
        return 1 - math.exp(-self.lam(pid, pos))

    def matcher(self, pid: int) -> int:
        return int(self.s.get(pid, [0, 0, 0, 0])[2])

    def bas(self, pid: int) -> float:
        s = self.s.get(pid, [0.0, 0.0, 0, 0])
        return (s[3] + 0.5) / (s[2] + 1)

    def uppdatera(self, pid: int, pos: str, y: int):
        s = self.s.setdefault(pid, [0.0, 0.0, 0, 0])
        s[0], s[1], s[2], s[3] = self.a * s[0] + y, self.a * s[1] + 1, s[2] + 1, s[3] + (y > 0)
        self.pos[pos][0] += y
        self.pos[pos][1] += 1


def spelare_walk_forward(d: pd.DataFrame, halvering: float, prior: float) -> pd.DataFrame:
    """Modellens och basnivåns chans för minst en PP-poäng före varje match (matchdagens matcher uppdateras efteråt)."""
    L = Spelarlage(halvering, prior)
    ut = []
    for _, dag in d.sort_values(["datum", "gameId"]).groupby("datum", sort=True):
        rader = list(dag.itertuples())
        for r in rader:
            ut.append((r.datum, r.gameId, r.sasong, r.spelare, r.pos, int(r.ppp > 0), L.p(r.spelare, r.pos), L.bas(r.spelare),
                       L.matcher(r.spelare)))
        for r in rader:
            L.uppdatera(r.spelare, r.pos, int(r.ppp))
    return pd.DataFrame(ut, columns=["datum", "gameId", "sasong", "spelare", "pos", "y", "p", "bas", "n_fore"])


# ------------------------------------------------------------------ i drift (variant 149, modellversion 4)
FAMILJ = "player_pppoints"          # Unibets "Player To score at least 1 Power Play Points - Including Overtime"
LINJE = 0.5                         # minst 1 PP-poäng = över 0,5
VERSION = "v4"
FAST_MAPP = Path(__file__).resolve().parents[1] / "data" / "nhl_ppmal"     # avslutade säsonger och startfil (i repot)
BAS_URL = "https://api-web.nhle.com/v1"
MAX_PER_KORNING = 250


def kompakt(d: dict) -> dict | None:
    """Målen (numerärt läge, lag, målskytt, assist) och truppen ur en färdig matchs play-by-play."""
    if str(d.get("gameState")) not in ("OFF", "FINAL"):
        return None
    mal = []
    for x in d.get("plays") or []:
        if x.get("typeDescKey") != "goal":
            continue
        de = x.get("details") or {}
        pd_ = x.get("periodDescriptor") or {}
        mal.append(dict(p=pd_.get("number"), pt=pd_.get("periodType"), sit=x.get("situationCode"),
                        lag=de.get("eventOwnerTeamId"), s=de.get("scoringPlayerId"),
                        a1=de.get("assist1PlayerId"), a2=de.get("assist2PlayerId")))
    trupp = [[r.get("playerId"), r.get("teamId"), ((r.get("firstName") or {}).get("default") or ""),
              ((r.get("lastName") or {}).get("default") or ""), r.get("positionCode")] for r in d.get("rosterSpots") or []]
    h, a = d.get("homeTeam") or {}, d.get("awayTeam") or {}
    return dict(id=d.get("id"), datum=d.get("gameDate"), h=dict(id=h.get("id"), ab=h.get("abbrev")),
                a=dict(id=a.get("id"), ab=a.get("abbrev")), mal=mal, trupp=trupp)


def ppp_per_spelare(g: dict) -> dict[int, int]:
    """PP-poäng per spelar-id i en match (kompakt form), utan straffläggning."""
    poang: dict[int, int] = {}
    for m in g.get("mal") or []:
        if m.get("pt") == "SO" or not ar_pp(m.get("sit"), m.get("lag") == g["h"]["id"]):
            continue
        for k in ("s", "a1", "a2"):
            if m.get(k):
                poang[m[k]] = poang.get(m[k], 0) + 1
    return poang


def raw_fil(raw: Path, sasong: str) -> Path:
    return Path(raw) / f"nhl_ppmal_{sasong}.jsonl.gz"


def _las_fil(f: Path) -> list[dict]:
    if not f.exists():
        return []
    with gzip.open(f, "rt", encoding="utf-8") as fh:
        return [json.loads(r) for r in fh if r.strip()]


def hamta(raw: Path, sasong: str, idag: str, hamta=None, paus: float = 0.2) -> int:
    """Lägger till pågående säsongs färdigspelade grundseriematcher (play-by-play, ett anrop per match).

    Filen i data/raw flyttas till och från grenen data (`moln.flytta_nhl_loggar`); finns den inte börjar den från
    startfilen i data/nhl_ppmal. Matcher som inte går att hämta prövas igen nästa körning."""
    from .nhl_loggar import _hamta
    hamta = hamta or _hamta
    raw = Path(raw)
    mfil = raw / f"nhl_games_{sasong}.json"
    if not mfil.exists():
        return 0
    f = raw_fil(raw, sasong)
    sparat = _las_fil(f) or _las_fil(FAST_MAPP / f"{sasong}.jsonl.gz")
    finns = {int(g["id"]) for g in sparat}
    klara = sorted((g for g in json.loads(mfil.read_text()) if g.get("gameType") == 2 and g.get("gameStateId") in (6, 7)
                    and str(g.get("gameDate")) < idag and int(g["id"]) not in finns),
                   key=lambda g: (str(g.get("gameDate")), int(g["id"])))
    nya = []
    for g in klara[:MAX_PER_KORNING]:
        try:
            k = kompakt(hamta(f"{BAS_URL}/gamecenter/{int(g['id'])}/play-by-play"))
        except Exception as e:
            print(f"PP-mål: match {g['id']} kunde inte hämtas ({type(e).__name__}).")
            continue
        if k:
            nya.append(k)
        if paus:
            time.sleep(paus)
    if nya or not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(f, "wt", encoding="utf-8") as ut:
            for g in sparat + nya:
                ut.write(json.dumps(g, ensure_ascii=False) + "\n")
    if nya:
        print(f"PP-mål {sasong}: {len(nya)} matcher hämtade ({len(sparat) + len(nya)} sparade).")
    return len(nya)


def parametrar(root: Path) -> dict | None:
    f = Path(root) / "data" / RESULTATFIL
    if not f.exists():
        return None
    d = json.loads(f.read_text())
    return d.get("pppoang")


def godkand(root: Path) -> bool:
    f = Path(root) / "data" / RESULTATFIL
    return f.exists() and ["nhl_pppoang", LINJE] in json.loads(f.read_text()).get("godkanda", [])


class Lage:
    """Modellens läge inför dagens matcher: Spelarlage över alla sparade matcher plus de senaste PP-poängen."""

    def __init__(self, matcher: list[dict], halvering: float, prior: float, fore: str | None = None):
        self.L = Spelarlage(halvering, prior)
        self.senaste: dict[int, list] = {}      # spelare -> [(datum, ppp, motståndare)], nyast först
        self.pos: dict[int, str] = {}
        d = spelarmatcher([g for g in matcher if fore is None or str(g.get("datum")) < fore])
        if d.empty:
            return
        mot = {}
        for g in matcher:
            mot[(g["id"], g["h"]["ab"])] = g["a"]["ab"]
            mot[(g["id"], g["a"]["ab"])] = g["h"]["ab"]
        for r in d.sort_values(["datum", "gameId"]).itertuples():
            self.L.uppdatera(r.spelare, r.pos, int(r.ppp))
            self.pos[r.spelare] = r.pos
            self.senaste.setdefault(r.spelare, []).insert(0, (str(r.datum)[:10], int(r.ppp), mot.get((r.gameId, r.lag), "")))

    def p(self, pid: int) -> float | None:
        if pid not in self.pos:
            return None
        return self.L.p(pid, self.pos[pid])

    def lam(self, pid: int) -> float | None:
        return self.L.lam(pid, self.pos[pid]) if pid in self.pos else None


def ladda_lage(root: Path, raw: Path, sasonger, fore: str | None = None) -> Lage | None:
    """Läget för spelarnas PP-poäng, eller None om modellen inte är godkänd eller data saknas."""
    par = parametrar(root)
    if not par or not godkand(root):
        return None
    matcher = []
    for s in sasonger:
        matcher += _las_fil(raw_fil(raw, s)) or _las_fil(FAST_MAPP / f"{s}.jsonl.gz")
    if not matcher:
        return None
    matcher.sort(key=lambda g: (g.get("datum") or "", g.get("id") or 0))
    return Lage(matcher, float(par["halvering"]), float(par["prior"]), fore)
