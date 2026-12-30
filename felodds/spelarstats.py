"""Spelarstatistik för hockeyns flik Lag (2026-12-15, användarens önskemål; bara visning, påverkar inga sannolikheter,
spel eller rättningar).

`hamta` körs i molnkörningen och hämtar säsongens siffror ur NHL:s öppna statistik-API (`api.nhle.com/stats/rest`):
alla utespelare (summary och realtime, 100 per sida), vilka som är rookies och alla målvakter. Svarar det inte
(sedan 2026-12-17: "Unsupported request") hämtas samma siffror lag för lag ur api-web (`bygg_klubb`, 32 anrop). Högst var tredje timme,
cirka 20 anrop mot NHL (inga anrop mot The Odds API). Resultatet sparas kompakt i `data/nhl_spelare.json` och bäddas in
på sidan; spelarsidan (bild, nummer, de tio senaste matcherna) hämtas i webbläsaren via Render-regeln `/nhl/*`.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIL = "nhl_spelare.json"
BAS = "https://api.nhle.com/stats/rest/en"
SIDA = 100
VANTA = timedelta(hours=3)
# kolumnerna i varje utespelarrad (samma ordning i webbläsaren, LAG_JS)
UT_KOL = ("id", "namn", "lag", "pos", "m", "mal", "ass", "p", "pm", "utv", "ppp", "ppm", "shp", "gwg", "skott", "skpct",
          "istid", "tekn", "tackl", "block", "tagna", "tappade", "rookie")
MV_KOL = ("id", "namn", "lag", "m", "start", "v", "f", "fl", "rpct", "gaa", "nollor", "radd", "skott_mot", "insl")


def _las(p: Path):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _hamta_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "felodds/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def _url(vad: str, sasong: str, start: int, extra: str = "", sort: str = "points") -> str:
    q = dict(isAggregate="false", isGame="false", start=start, limit=SIDA,
             sort=json.dumps([{"property": sort, "direction": "DESC"}, {"property": "playerId", "direction": "ASC"}]),
             cayenneExp=f"seasonId={sasong} and gameTypeId=2{extra}")
    return f"{BAS}/{vad}?{urllib.parse.urlencode(q)}"


def _alla(hamta, vad: str, sasong: str, extra: str = "", sort: str = "points") -> list[dict]:
    """Alla sidor (NHL ger högst 100 per anrop). Kastar fel om något anrop misslyckas."""
    ut, start = [], 0
    while True:
        d = hamta(_url(vad, sasong, start, extra, sort))
        rader = d.get("data") or []
        ut += rader
        start += SIDA
        if not rader or start >= int(d.get("total") or 0) or start > 3000:
            return ut


def _lag(x) -> str:
    """Spelare som bytt lag har "TOR,NYR": det sista är det nuvarande."""
    return str(x or "").split(",")[-1].strip()


def _r(x, n: int = 3):
    return None if x is None else round(float(x), n)


def bygg(summary: list, realtime: list, rookies: list, goalies: list) -> dict:
    rt = {r.get("playerId"): r for r in realtime}
    rk = {r.get("playerId") for r in rookies}
    ut = []
    for s in summary:
        pid = s.get("playerId")
        if not pid or not s.get("gamesPlayed"):
            continue
        r = rt.get(pid, {})
        ut.append([pid, s.get("skaterFullName") or "", _lag(s.get("teamAbbrevs")), s.get("positionCode") or "",
                   s.get("gamesPlayed") or 0, s.get("goals") or 0, s.get("assists") or 0, s.get("points") or 0,
                   s.get("plusMinus") or 0, s.get("penaltyMinutes") or 0, s.get("ppPoints") or 0, s.get("ppGoals") or 0,
                   s.get("shPoints") or 0, s.get("gameWinningGoals") or 0, s.get("shots") or 0, _r(s.get("shootingPct")),
                   round(float(s.get("timeOnIcePerGame") or 0)), _r(s.get("faceoffWinPct")), r.get("hits"),
                   r.get("blockedShots"), r.get("takeaways"), r.get("giveaways"), 1 if pid in rk else 0])
    mv = []
    for g in goalies:
        pid = g.get("playerId")
        if not pid or not g.get("gamesPlayed"):
            continue
        mv.append([pid, g.get("goalieFullName") or "", _lag(g.get("teamAbbrevs")), g.get("gamesPlayed") or 0,
                   g.get("gamesStarted") or 0, g.get("wins") or 0, g.get("losses") or 0, g.get("otLosses") or 0,
                   _r(g.get("savePct"), 4), _r(g.get("goalsAgainstAverage"), 3), g.get("shutouts") or 0,
                   g.get("saves") or 0, g.get("shotsAgainst") or 0, g.get("goalsAgainst") or 0])
    return dict(ut=ut, mv=mv)


WEB = "https://api-web.nhle.com/v1"


def _ppmal(data: Path, sasong: str) -> list[dict] | None:
    """Säsongens mål ur play-by-play (felodds.ppmodell), för PP-/SH-poäng och spelarens nuvarande lag."""
    from . import ppmodell as PPM
    for f in (Path(data) / f"nhl_ppmal_{sasong}.jsonl.gz", PPM.raw_fil(Path(__file__).resolve().parents[1] / "data" / "raw", sasong)):
        m = PPM._las_fil(f)
        if m:
            return m
    return None


def _ur_ppmal(matcher: list[dict] | None):
    """(PP-poäng, SH-poäng, nuvarande lag) per spelar-id. Laget = laget i spelarens senaste match."""
    from .ppmodell import ar_pp
    if not matcher:
        return None, None, {}
    pp, sh, lag = {}, {}, {}
    for g in sorted(matcher, key=lambda g: (str(g.get("datum")), g.get("id") or 0)):
        ab = {g["h"].get("id"): g["h"].get("ab"), g["a"].get("id"): g["a"].get("ab")}
        for r in g.get("trupp") or []:
            if r and r[0] and ab.get(r[1]):
                lag[r[0]] = ab[r[1]]
        for m in g.get("mal") or []:
            if m.get("pt") == "SO":
                continue
            hemma = m.get("lag") == g["h"].get("id")
            mal_ = pp if ar_pp(m.get("sit"), hemma) else sh if ar_pp(m.get("sit"), not hemma) else None
            if mal_ is None:
                continue
            for k in ("s", "a1", "a2"):
                if m.get(k):
                    mal_[m[k]] = mal_.get(m[k], 0) + 1
    return pp, sh, lag


def bygg_klubb(hamta, sasong: str, gammal: dict, data: Path) -> dict:
    """Samma kolumner ur api-web:s club-stats (ett anrop per lag). Tacklingar, block och puckvinster/-förluster finns
    inte där och blir tomma; PP- och SH-poäng räknas ur play-by-play; rookie behålls från senaste hela filen.
    Spelare som bytt lag summeras över lagen och får laget i sin senaste match."""
    from .dfo_hamta import SLUG
    pp, sh, senast = _ur_ppmal(_ppmal(data, sasong))
    rk_gammal = {}
    kol = list(gammal.get("ut_kol") or [])
    if "rookie" in kol:
        i = kol.index("rookie")
        rk_gammal = {r[0]: r[i] for r in gammal.get("ut") or []}
    ut_s, mv_s = {}, {}
    for lag in SLUG:
        d = hamta(f"{WEB}/club-stats/{lag}/{sasong}/2")
        for x in d.get("skaters") or []:
            ut_s.setdefault(x.get("playerId"), []).append((lag, x))
        for x in d.get("goalies") or []:
            mv_s.setdefault(x.get("playerId"), []).append((lag, x))
    namn = lambda x: f"{(x.get('firstName') or {}).get('default', '')} {(x.get('lastName') or {}).get('default', '')}".strip()
    def lag_for(pid, rader):
        return senast.get(pid) if senast.get(pid) in {l for l, _ in rader} else max(rader, key=lambda t: t[1].get("gamesPlayed") or 0)[0]
    sm = lambda rader, k: sum((x.get(k) or 0) for _, x in rader)
    ut = []
    for pid, rader in ut_s.items():
        m = sm(rader, "gamesPlayed")
        if not pid or not m:
            continue
        x0 = rader[0][1]
        skott, mal = sm(rader, "shots"), sm(rader, "goals")
        istid = sum((x.get("avgTimeOnIcePerGame") or 0) * (x.get("gamesPlayed") or 0) for _, x in rader) / m
        pos = x0.get("positionCode") or ""
        tekn = None
        if pos != "D":
            v = [(x.get("faceoffWinPctg"), x.get("gamesPlayed") or 0) for _, x in rader if x.get("faceoffWinPctg")]
            tekn = _r(sum(a * b for a, b in v) / sum(b for _, b in v)) if v and sum(b for _, b in v) else None
        ut.append([pid, namn(x0), lag_for(pid, rader), pos, m, mal, sm(rader, "assists"), sm(rader, "points"),
                   sm(rader, "plusMinus"), sm(rader, "penaltyMinutes"), None if pp is None else pp.get(pid, 0),
                   sm(rader, "powerPlayGoals"), None if sh is None else sh.get(pid, 0), sm(rader, "gameWinningGoals"),
                   skott, _r(mal / skott) if skott else None, round(istid), tekn, None, None, None, None,
                   1 if rk_gammal.get(pid) else 0])
    mv = []
    for pid, rader in mv_s.items():
        m = sm(rader, "gamesPlayed")
        if not pid or not m:
            continue
        sa, sv, ga, toi = sm(rader, "shotsAgainst"), sm(rader, "saves"), sm(rader, "goalsAgainst"), sm(rader, "timeOnIce")
        mv.append([pid, namn(rader[0][1]), lag_for(pid, rader), m, sm(rader, "gamesStarted"), sm(rader, "wins"),
                   sm(rader, "losses"), sm(rader, "overtimeLosses"), _r(sv / sa, 4) if sa else None,
                   _r(ga * 3600 / toi, 3) if toi else None, sm(rader, "shutouts"), sv, sa, ga])
    return dict(ut=ut, mv=mv)


def hamta(lage: Path, now: datetime | None = None, hamta_=None) -> bool:
    """Hämtar säsongens spelarstatistik (högst var tredje timme). True om filen skrevs. Kastar aldrig fel vidare."""
    from .lagsidor import nhl_dag, sasong as _sasong
    now = now or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    gammal = _las(data / FIL) or {}
    try:
        if now - datetime.fromisoformat(gammal["tid"]) < VANTA:
            return False
    except (KeyError, TypeError, ValueError):
        pass
    s = _sasong(nhl_dag(now))
    h = hamta_ or _hamta_json
    hel = lambda d: d is not None and len(d["ut"]) >= 300 and len(d["mv"]) >= 30   # ett halvt svar ersätter aldrig ett helt
    d, kalla = None, "stats"
    try:
        d = bygg(_alla(h, "skater/summary", s), _alla(h, "skater/realtime", s, sort="hits"),
                 _alla(h, "skater/summary", s, ' and isRookie="1"'), _alla(h, "goalie/summary", s, sort="wins"))
    except Exception:
        d = None
    if not hel(d):      # statistik-API:t svarar "Unsupported request" sedan 2026-12-17: lag för lag ur api-web
        try:
            d, kalla = bygg_klubb(h, s, gammal, data), "api-web"
        except Exception:
            d = None
    if not hel(d):
        return False
    data.mkdir(parents=True, exist_ok=True)
    (data / FIL).write_text(json.dumps(dict(tid=now.isoformat(timespec="minutes"), sasong=s, kalla=kalla, ut_kol=UT_KOL,
                                            mv_kol=MV_KOL, **d), ensure_ascii=False, separators=(",", ":")),
                            encoding="utf-8")
    return True


def sida(udata: Path) -> dict:
    """Det som bäddas in på sidan (tomt om filen saknas)."""
    d = _las(Path(udata) / FIL) or {}
    if list(d.get("ut_kol") or []) != list(UT_KOL) or list(d.get("mv_kol") or []) != list(MV_KOL):
        return dict(ut=[], mv=[])
    return dict(tid=d.get("tid"), sasong=d.get("sasong"), ut=d.get("ut") or [], mv=d.get("mv") or [])


# ---------------------------------------------------------------- våra spel per spelare

def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace(".", " ").replace("-", " ").split())


def _koppla(namn: str, kandidater: list[list]) -> int | None:
    """Spelbokens namn (Unibets stavning) -> NHL:s spelar-id bland lagens spelare: samma namn, annars samma efternamn
    och samma första bokstav i förnamnet, och bara om det är entydigt."""
    n = _norm(namn)
    if not n:
        return None
    lika = [r[0] for r in kandidater if _norm(r[1]) == n]
    if len(lika) == 1:
        return lika[0]
    ord_ = n.split()
    efter = [r for r in kandidater if _norm(r[1]).split()[-1:] == ord_[-1:]]
    if len(efter) == 1:
        return efter[0][0]
    samma = [r[0] for r in efter if _norm(r[1])[:1] == n[:1]]
    return samma[0] if len(samma) == 1 else None


def spel_per_spelare(udata: Path, data: dict) -> dict:
    """NHL:s spelar-id -> våra visade spelarspel (singlar och kombos med spelarben), nyast först, högst 10."""
    from .dashboard import _rubrik
    from .lagsidor import _nhl_nyckel
    from .pappersbok import dold
    alla = (data.get("ut") or []) + [[r[0], r[1], r[2]] for r in data.get("mv") or []]
    ut: dict = {}
    for namn in ("spelbok_mojliga.json", "spelbok.json"):
        bok = _las(Path(udata) / namn) or {}
        for x in (bok.get("spel") or []) if isinstance(bok, dict) else []:
            kombo = x.get("niva") == "kombo"
            if not (kombo or x.get("tips") or namn == "spelbok.json") or dold(x):
                continue
            for b in (x.get("ben") or []) if kombo else [x]:
                if not str(b.get("familj") or "").startswith("player") or not b.get("deltagare"):
                    continue
                lag = {_nhl_nyckel(b.get("home") or ""), _nhl_nyckel(b.get("away") or "")} - {None}
                pid = _koppla(b["deltagare"], [r for r in alla if r[2] in lag])
                if pid is None:
                    continue
                ut.setdefault(str(pid), []).append(dict(
                    rubrik=_rubrik(b), match=str(b.get("match") or ""), odds=float(x.get("odds") or 0),
                    status=str(x.get("status") or "oppen"), start=str(b.get("start") or ""), kombo=kombo))
    return {k: sorted(v, key=lambda r: r["start"], reverse=True)[:10] for k, v in ut.items()}
