"""Spelarstatistik för hockeyns flik Lag (2026-12-15, användarens önskemål; bara visning, påverkar inga sannolikheter,
spel eller rättningar).

`hamta` körs i molnkörningen och hämtar säsongens siffror ur NHL:s öppna statistik-API (`api.nhle.com/stats/rest`):
alla utespelare (summary och realtime, 100 per sida), vilka som är rookies och alla målvakter. Högst var tredje timme,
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
    try:
        d = bygg(_alla(h, "skater/summary", s), _alla(h, "skater/realtime", s, sort="hits"),
                 _alla(h, "skater/summary", s, ' and isRookie="1"'), _alla(h, "goalie/summary", s, sort="wins"))
    except Exception:
        return False
    if len(d["ut"]) < 300 or len(d["mv"]) < 30:      # ett halvt svar ersätter aldrig ett helt
        return False
    data.mkdir(parents=True, exist_ok=True)
    (data / FIL).write_text(json.dumps(dict(tid=now.isoformat(timespec="minutes"), sasong=s, ut_kol=UT_KOL,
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
    alla = (data.get("ut") or []) + [[r[0], r[1], r[2]] for r in data.get("mv") or []]
    ut: dict = {}
    for namn in ("spelbok_mojliga.json", "spelbok.json"):
        bok = _las(Path(udata) / namn) or {}
        for x in (bok.get("spel") or []) if isinstance(bok, dict) else []:
            kombo = x.get("niva") == "kombo"
            if not (kombo or x.get("tips") or namn == "spelbok.json"):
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
