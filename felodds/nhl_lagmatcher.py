"""Lagstatistik och målvakter per match ur NHL:s api-web för matcher som statistik-API:t inte längre ger (2026-12-17).

NHL:s statistik-API svarar HTTP 400 på rapporterna team/* och goalie/summary sedan omkring 5 december 2026, så
data/raw/nhl_team_games_<säsong>.json och nhl_goalie_starts_<säsong>.json stod still. Matchrapportens lagstatistik
(form, PP, BP, skott), målvakternas senaste starter och modellens målvaktsindata byggs på dem. Här hämtas boxscore
och right-rail från api-web.nhle.com för varje färdigspelad grundseriematch som filerna saknar (två anrop per match,
en gång per match, inga mot The Odds API), raderna sparas i nhl_lagmatcher_<år>.json (flyttas till grenen data som
nhl_loggar) och läggs in i de två filerna i samma form som statistik-API:ts rader (`sla_ihop`). Statistik-API:ts
egna rader går före vid samma match.
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

BAS = "https://api-web.nhle.com/v1"
UA = {"User-Agent": "felodds-privat-analys/0.1"}
MAX_PER_KORNING = 250


def _hamta(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def fil(raw: Path, ar: str) -> Path:
    return Path(raw) / f"nhl_lagmatcher_{ar}.json"


def _sek(toi) -> int:
    try:
        m, s = str(toi).split(":")
        return int(m) * 60 + int(s)
    except (ValueError, AttributeError):
        return 0


def _pp(v) -> tuple[int, int]:
    try:
        m, t = str(v).split("/")
        return int(m), int(t)
    except (ValueError, AttributeError):
        return 0, 0


def _fullt_namn(abbr: str) -> str:
    from .livemodel import FULLNAME_TO_ABBR
    for namn, a in FULLNAME_TO_ABBR.items():
        if a == abbr:
            return namn
    return abbr


def rader_ur_match(g: dict, box: dict, rr: dict, namn: dict[int, str]) -> tuple[list[dict], list[dict]]:
    """(lagrader, målvaktsrader) för en match. g = matchen ur nhl_games (statistik-API:ts form, ger förlängning).
    namn = playerId -> fullständigt namn för målvakter (saknas namnet används boxscorens kortform)."""
    ts = {x.get("category"): (x.get("homeValue"), x.get("awayValue")) for x in (rr or {}).get("teamGameStats") or []}
    per = box.get("playerByGameStats") or {}
    sidor = {"homeTeam": 0, "awayTeam": 1}
    lag = {s: box[s] for s in sidor}
    datum = str(box.get("gameDate") or g.get("gameDate"))[:10]
    gid = int(box["id"])
    forl = int(g.get("period") or 3) > 3
    mal = {s: int(lag[s].get("score") or 0) for s in sidor}
    ppg = {s: sum(int(x.get("powerPlayGoals") or 0) for grp in ("forwards", "defense")
                  for x in (per.get(s) or {}).get(grp) or []) for s in sidor}
    mv = {s: [x for x in (per.get(s) or {}).get("goalies") or [] if _sek(x.get("toi")) > 0] for s in sidor}
    shga = {s: sum(int(x.get("shorthandedGoalsAgainst") or 0) for x in mv[s]) for s in sidor}

    def v(k, s, ut=float):
        p = ts.get(k)
        if p is None or p[sidor[s]] is None:
            return None
        return ut(p[sidor[s]])

    lagrader, mvrader = [], []
    for s, mot in (("homeTeam", "awayTeam"), ("awayTeam", "homeTeam")):
        ab, mab = lag[s].get("abbrev"), lag[mot].get("abbrev")
        vann = mal[s] > mal[mot]
        _, ppt = _pp(v("powerPlay", s, str))
        _, ppt_mot = _pp(v("powerPlay", mot, str))
        sog = lag[s].get("sog")
        sog = sog if sog is not None else v("sog", s)
        sog_mot = lag[mot].get("sog")
        sog_mot = sog_mot if sog_mot is not None else v("sog", mot)
        lagrader.append(dict(
            gameId=gid, gameDate=datum, teamId=lag[s].get("id"), team=_fullt_namn(ab), opp=mab,
            homeRoad="H" if s == "homeTeam" else "R", goalsFor=mal[s], goalsAgainst=mal[mot],
            shotsForPerGame=float(sog or 0), shotsAgainstPerGame=float(sog_mot or 0),
            faceoffWinPct=v("faceoffWinningPctg", s), wins=int(vann), losses=int(not vann and not forl),
            otLosses=int(not vann and forl), points=2 if vann else (1 if forl else 0),
            ppOpportunities=ppt, powerPlayGoalsFor=ppg[s], shGoalsAgainst=shga[s],
            timesShorthanded=ppt_mot, ppGoalsAgainst=ppg[mot], shGoalsFor=shga[mot],
            blockedShots=v("blockedShots", s), hits=v("hits", s), giveaways=v("giveaways", s),
            takeaways=v("takeaways", s), kalla="api-web"))
        malvakter = mv[s]
        startare = [x for x in malvakter if x.get("starter")]
        if not startare and malvakter:      # fältet saknas: den med mest istid räknas som startare
            startare = [max(malvakter, key=lambda x: _sek(x.get("toi")))]
        for x in malvakter:
            pid = int(x["playerId"])
            mvrader.append(dict(
                gameId=gid, gameDate=datum, playerId=pid,
                goalieFullName=namn.get(pid) or (x.get("name") or {}).get("default", ""),
                teamAbbrev=ab, opponentTeamAbbrev=mab, homeRoad="H" if s == "homeTeam" else "R",
                gamesStarted=int(x in startare), timeOnIce=_sek(x.get("toi")),
                shotsAgainst=int(x.get("shotsAgainst") or 0), goalsAgainst=int(x.get("goalsAgainst") or 0)))
    return lagrader, mvrader


def _las(f: Path, tom):
    try:
        return json.loads(Path(f).read_text())
    except (OSError, ValueError):
        return tom


def hamta(raw: Path, sasong: str, idag: str, hamta=None, paus: float = 0.3) -> int:
    """Hämtar saknade matcher och lägger in dem i lag- och målvaktsfilerna. Ger antalet nya matcher."""
    hamta = hamta or _hamta
    raw = Path(raw)
    ar = sasong[:4]
    matcher = _las(raw / f"nhl_games_{sasong}.json", [])
    lagfil, mvfil = raw / f"nhl_team_games_{sasong}.json", raw / f"nhl_goalie_starts_{sasong}.json"
    finns = {int(r["gameId"]) for r in _las(lagfil, []) if r.get("kalla") != "api-web"}
    f = fil(raw, ar)
    sparat = _las(f, {"matcher": {}})
    namn = {int(r["playerId"]): r["goalieFullName"] for r in _las(mvfil, []) if r.get("goalieFullName")
            and " " in r["goalieFullName"] and "." not in r["goalieFullName"].split()[0]}
    saknas = sorted((g for g in matcher if g.get("gameType") == 2 and g.get("gameStateId") in (6, 7)
                     and str(g.get("gameDate")) < idag and int(g["id"]) not in finns
                     and str(int(g["id"])) not in sparat["matcher"]),
                    key=lambda g: (str(g.get("gameDate")), int(g["id"])))
    nya = 0
    for g in saknas[:MAX_PER_KORNING]:
        gid = int(g["id"])
        try:
            box = hamta(f"{BAS}/gamecenter/{gid}/boxscore")
            if str(box.get("gameState")) not in ("OFF", "FINAL"):
                continue
            rr = hamta(f"{BAS}/gamecenter/{gid}/right-rail")
            okanda = [int(x["playerId"]) for s in ("homeTeam", "awayTeam")
                      for x in ((box.get("playerByGameStats") or {}).get(s) or {}).get("goalies") or []
                      if int(x["playerId"]) not in namn]
            if okanda:      # ny målvakt: fullständigt namn ur play-by-playens trupplista
                pbp = hamta(f"{BAS}/gamecenter/{gid}/play-by-play")
                for r in pbp.get("rosterSpots") or []:
                    namn[int(r["playerId"])] = (f"{(r.get('firstName') or {}).get('default', '')} "
                                                f"{(r.get('lastName') or {}).get('default', '')}").strip()
            lagr, mvr = rader_ur_match(g, box, rr, namn)
        except Exception as e:      # NHL svarar inte för en match: nästa körning försöker igen
            print(f"NHL-lagmatcher: match {gid} kunde inte hämtas ({type(e).__name__}).")
            continue
        sparat["matcher"][str(gid)] = dict(lag=lagr, mv=mvr)
        f.write_text(json.dumps(sparat, ensure_ascii=False, separators=(",", ":")))
        nya += 1
        if paus:
            time.sleep(paus)
    if nya:
        print(f"NHL-lagmatcher {ar}: {nya} matcher hämtade ur api-web ({len(sparat['matcher'])} sparade).")
    sla_ihop(raw, sasong)
    return nya


def sla_ihop(raw: Path, sasong: str) -> int:
    """Lägger sparade api-web-rader i nhl_team_games/nhl_goalie_starts för matcher som filerna saknar. Ger antal."""
    raw = Path(raw)
    sparat = _las(fil(raw, sasong[:4]), {"matcher": {}})["matcher"]
    if not sparat:
        return 0
    lagfil, mvfil = raw / f"nhl_team_games_{sasong}.json", raw / f"nhl_goalie_starts_{sasong}.json"
    lag = [r for r in _las(lagfil, []) if r.get("kalla") != "api-web"]
    mv = [r for r in _las(mvfil, []) if r.get("kalla") != "api-web"]
    har_lag, har_mv = {int(r["gameId"]) for r in lag}, {int(r["gameId"]) for r in mv}
    n = 0
    for gid, m in sparat.items():
        if int(gid) not in har_lag:
            lag += m["lag"]
            n += 1
        if int(gid) not in har_mv:
            mv += [dict(r, kalla="api-web") for r in m["mv"]]
    lag.sort(key=lambda r: (int(r["gameId"]), int(r.get("teamId") or 0)))
    mv.sort(key=lambda r: (int(r["gameId"]), int(r["playerId"])))
    lagfil.write_text(json.dumps(lag))
    mvfil.write_text(json.dumps(mv))
    return n
