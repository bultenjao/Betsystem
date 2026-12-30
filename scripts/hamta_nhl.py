"""Hämtar NHL-resultat och MoneyPucks nedladdningsfiler, försiktigt och med cache.

    python3 scripts/hamta_nhl.py                       # NHL 2023/24–2026/27 + MoneyPuck 2024–2026
    python3 scripts/hamta_nhl.py 20242025 20252026     # bara valda NHL-säsonger (+ MoneyPuck)
    python3 scripts/hamta_nhl.py --utan-moneypuck      # bara NHL
    python3 scripts/hamta_nhl.py --forny               # hämta om pågående säsong (cache ignoreras)

Sparar i data/raw/ (gitignorerad):
- nhl_games_<säsong>.json, nhl_teams.json            (NHL:s öppna statistik-API)
- nhl_goalie_starts_<säsong>.json                     (målvakt per match, vem som startade)
- nhl_team_games_<säsong>.json                        (lagstatistik per match: skott, PP, BP, blockeringar)
- moneypuck/all_teams.csv                             (lag per match, alla säsonger)
- moneypuck/goalies_<år>.zip, moneypuck/skaters_<år>.zip   (målvakter/utespelare per match;
  år = säsongens startår, 2026 = 2026/27). pandas läser zip-filerna direkt med pd.read_csv.

Max en förfrågan per sekund. Inget spelbolag kontaktas.

MoneyPuck: fritt för icke-kommersiellt bruk, MoneyPuck.com ska krediteras. Bara filerna som
listas på https://moneypuck.com/data.htm hämtas; någon annan skrapning av sajten görs inte.
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

BASE = "https://api.nhle.com/stats/rest/en/game"
TEAMS_URL = "https://api.nhle.com/stats/rest/en/team"
GOALIE_URL = "https://api.nhle.com/stats/rest/en/goalie/summary"
GOALIE_KEYS = ("gameId", "gameDate", "playerId", "goalieFullName", "teamAbbrev", "opponentTeamAbbrev", "homeRoad",
               "gamesStarted", "timeOnIce", "shotsAgainst", "goalsAgainst")
OUT = Path(__file__).resolve().parents[1] / "data" / "raw"
UA = {"User-Agent": "felodds-privat-analys/0.1"}

NHL_SEASONS = ["20232024", "20242025", "20252026", "20262027"]
MP_YEARS = ["2024", "2025", "2026"]
MP_TEAMS_URL = "https://moneypuck.com/moneypuck/playerData/careers/gameByGame/all_teams.csv"
MP_PLAYERS_URL = "https://peter-tanner.com/moneypuck/downloads/seasonPlayersSummary/{kind}/{year}.zip"


def moneypuck_files(years: list[str]) -> list[tuple[str, str]]:
    """(url, filnamn under data/raw/moneypuck/) för de filer som ska hämtas."""
    files = [(MP_TEAMS_URL, "all_teams.csv")]
    for kind in ("goalies", "skaters"):
        files += [(MP_PLAYERS_URL.format(kind=kind, year=y), f"{kind}_{y}.zip") for y in years]
    return files


def download(url: str, target: Path, timeout: int = 300) -> int:
    """Laddar ner till en temporär fil och byter namn först när allt kommit fram."""
    tmp = target.with_suffix(target.suffix + ".part")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    tmp.replace(target)
    return target.stat().st_size


def fetch_nhl(season: str) -> list:
    exp = f"season={season} and gameType=2"
    url = BASE + "?cayenneExp=" + urllib.parse.quote(exp)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["data"]


WEB_SCHEDULE = "https://api-web.nhle.com/v1/schedule/{datum}"
TILLSTAND = {"OFF": 7, "FINAL": 6, "LIVE": 3, "CRIT": 3, "PRE": 1, "FUT": 1}
PERIOD = {"REG": 3, "OT": 4, "SO": 5}


def fran_schema(vecka: dict) -> list[dict]:
    """Matcher ur api-web.nhle.com/v1/schedule i samma form som statistik-API:ts /stats/rest/en/game."""
    ut = []
    for dag in vecka.get("gameWeek") or []:
        for g in dag.get("games") or []:
            if g.get("gameType") != 2:
                continue
            hemma, borta = g.get("homeTeam") or {}, g.get("awayTeam") or {}
            tillstand = TILLSTAND.get(str(g.get("gameState")), 1)
            per = (g.get("periodDescriptor") or {}).get("number") or 1
            if tillstand in (6, 7):
                per = PERIOD.get((g.get("gameOutcome") or {}).get("lastPeriodType"), per)
            start = datetime.fromisoformat(str(g["startTimeUTC"]).replace("Z", "+00:00"))
            off = str(g.get("easternUTCOffset") or "-05:00")
            tim, mn = int(off[:3]), int(off[0] + off[4:6])
            ost = (start + timedelta(hours=tim, minutes=mn)).replace(tzinfo=None)
            ut.append(dict(id=g["id"], easternStartTime=ost.isoformat(timespec="seconds"), gameDate=dag.get("date"),
                           gameNumber=int(g["id"]) % 10000, gameScheduleStateId=1 if g.get("gameScheduleState") == "OK" else 2,
                           gameStateId=tillstand, gameType=2, homeScore=int(hemma.get("score") or 0),
                           homeTeamId=hemma.get("id"), period=int(per), season=g.get("season"),
                           visitingScore=int(borta.get("score") or 0), visitingTeamId=borta.get("id")))
    return ut


def fetch_nhl_web(season: str, hamta=None) -> list:
    """Hela grundserien vecka för vecka ur NHL:s öppna api-web (cirka 30 anrop per säsong).

    Används sedan statistik-API:ts /game slutade svara (HTTP 400 "Invalid filter", upptäckt 2026-12-02).
    """
    def _hamta(url):
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    hamta = hamta or _hamta
    datum, slut, alla, varv = f"{season[:4]}-09-20", None, {}, 0
    while datum and varv < 60:
        vecka = hamta(WEB_SCHEDULE.format(datum=datum))
        slut = slut or vecka.get("regularSeasonEndDate")
        for g in fran_schema(vecka):
            alla[g["id"]] = g
        datum, varv = vecka.get("nextStartDate"), varv + 1
        if not datum or (slut and datum > slut):
            break
        time.sleep(0.3)
    return sorted(alla.values(), key=lambda g: g["id"])


def hamta_matcher(seasons: list[str], forny: bool) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    current = max(seasons)
    for s in seasons:
        target = OUT / f"nhl_games_{s}.json"
        if target.exists() and not (forny and s == current):
            print(f"NHL {s}: finns redan i cache")
            continue
        try:
            data = fetch_nhl(s)
        except urllib.error.HTTPError as e:      # statistik-API:t svarar 400 sedan december 2026: läs schemat i stället
            print(f"NHL {s}: statistik-API:t svarade {e.code}; hämtar schemat från api-web i stället")
            data = fetch_nhl_web(s)
        target.write_text(json.dumps(data))
        klara = sum(1 for g in data if g.get("gameStateId") in (6, 7))
        print(f"NHL {s}: {len(data)} matcher sparade ({klara} färdigspelade)")
        time.sleep(1.0)
    teams = OUT / "nhl_teams.json"
    if not teams.exists():
        download(TEAMS_URL, teams, timeout=30)
        time.sleep(1.0)


def hamta_lagstatistik(seasons: list[str], forny: bool) -> None:
    current = max(seasons)
    target = OUT / f"nhl_team_games_{current}.json"   # lagstatistik per match, pågående säsong
    if not target.exists() or forny:
        rows = fetch_team_games(current)
        target.write_text(json.dumps(rows))
        print(f"NHL lagstatistik {current}: {len(rows)} lagmatcher")
    else:
        print(f"NHL lagstatistik {current}: finns redan i cache")


def hamta_malvakter(seasons: list[str], forny: bool) -> None:
    current = max(seasons)
    for s in seasons:
        target = OUT / f"nhl_goalie_starts_{s}.json"
        if target.exists() and not (forny and s == current):
            print(f"NHL målvakter {s}: finns redan i cache")
            continue
        rows = fetch_goalie_games(s)
        target.write_text(json.dumps(rows))
        print(f"NHL målvakter {s}: {len(rows)} målvaktsmatcher ({sum(r['gamesStarted'] for r in rows)} starter)")


def hamta_nhl(seasons: list[str], forny: bool) -> None:
    hamta_matcher(seasons, forny)
    hamta_lagstatistik(seasons, forny)
    hamta_malvakter(seasons, forny)


TEAM_REPORTS = {
    "summary": ("goalsFor", "goalsAgainst", "shotsForPerGame", "shotsAgainstPerGame", "faceoffWinPct", "wins",
                "losses", "otLosses", "points"),
    "powerplay": ("ppOpportunities", "powerPlayGoalsFor", "shGoalsAgainst"),
    "penaltykill": ("timesShorthanded", "ppGoalsAgainst", "shGoalsFor"),
    "realtime": ("blockedShots", "hits", "giveaways", "takeaways"),
}


def _fetch_report(path: str, season: str, page: int = 100) -> list:
    """Sidvis hämtning av en rapport per match från NHL:s statistik-API (max en förfrågan per sekund)."""
    sort = json.dumps([{"property": "gameId", "direction": "ASC"}, {"property": "teamId", "direction": "ASC"}])
    out, start, total = [], 0, None
    while total is None or start < total:
        q = urllib.parse.urlencode({"isAggregate": "false", "isGame": "true", "start": start, "limit": page,
                                    "sort": sort, "cayenneExp": f"seasonId={season} and gameTypeId=2"})
        req = urllib.request.Request(f"https://api.nhle.com/stats/rest/en/{path}?" + q, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read())
        total = d["total"]
        if not d["data"]:
            break
        out += d["data"]
        start += len(d["data"])
        time.sleep(1.0)
    return out


def fetch_team_games(season: str) -> list:
    """Lagstatistik per match: mål, skott, PP, BP, blockeringar m.m. (fyra rapporter ihopslagna)."""
    rows = {}
    for rep, keys in TEAM_REPORTS.items():
        for x in _fetch_report(f"team/{rep}", season):
            r = rows.setdefault((x["gameId"], x["teamId"]), dict(
                gameId=x["gameId"], gameDate=x.get("gameDate"), teamId=x["teamId"], team=x.get("teamFullName"),
                opp=x.get("opponentTeamAbbrev"), homeRoad=x.get("homeRoad")))
            r.update({k: x.get(k) for k in keys})
    return sorted(rows.values(), key=lambda r: (r["gameId"], r["teamId"]))


def fetch_goalie_games(season: str, page: int = 100) -> list:
    """Målvakt per match med gamesStarted (vem som faktiskt startade). Sidvis, max en förfrågan per sekund."""
    sort = json.dumps([{"property": "gameId", "direction": "ASC"}, {"property": "playerId", "direction": "ASC"}])
    out, start, total = [], 0, None
    while total is None or start < total:
        q = urllib.parse.urlencode({"isAggregate": "false", "isGame": "true", "start": start, "limit": page,
                                    "sort": sort, "cayenneExp": f"seasonId={season} and gameTypeId=2"})
        req = urllib.request.Request(GOALIE_URL + "?" + q, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read())
        total = d["total"]
        if not d["data"]:
            break
        out += [{k: x.get(k) for k in GOALIE_KEYS} for x in d["data"]]
        start += len(d["data"])
        time.sleep(1.0)
    return out


def hamta_moneypuck(years: list[str], forny: bool) -> None:
    d = OUT / "moneypuck"
    d.mkdir(parents=True, exist_ok=True)
    current, fel = max(years), None
    for url, name in moneypuck_files(years):
        target = d / name
        # all_teams.csv och pågående säsong växer under säsongen; övriga filer ändras inte.
        live = name == "all_teams.csv" or name.endswith(f"_{current}.zip")
        if target.exists() and not (forny and live):
            print(f"MoneyPuck {name}: finns redan i cache")
            continue
        try:        # en fil som inte går att hämta får inte stoppa de andra
            size = download(url, target)
            print(f"MoneyPuck {name}: {size / 1e6:.1f} MB sparad")
        except Exception as e:
            fel = e
            print(f"MoneyPuck {name}: kunde inte hämtas ({type(e).__name__} {getattr(e, 'code', '')}).")
        time.sleep(1.0)
    if fel is not None:
        raise fel
    print("Data: MoneyPuck.com (krediteras enligt villkoren, icke-kommersiellt bruk).")


STEG: dict = {}     # steg -> "ok" eller feltyp (HTTP-kod), läses av moln.nhl_status


def _steg(namn: str, f, *args) -> bool:
    """Kör ett steg för sig: ett fel i ett steg får inte stoppa de andra (2026-12-17: ett HTTP-fel i lagstatistiken
    gjorde att MoneyPuck aldrig hämtades efter 5 december och analysen körde på en gammal kopia)."""
    try:
        f(*args)
        STEG[namn] = "ok"
        return True
    except Exception as e:
        kod = getattr(e, "code", None)
        STEG[namn] = f"{type(e).__name__}{f' {kod}' if kod else ''}"
        print(f"{namn}: misslyckades ({STEG[namn]}); sparad fil används.")
        return False


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("seasons", nargs="*", default=NHL_SEASONS, help="NHL-säsonger, t.ex. 20252026")
    p.add_argument("--moneypuck-ar", nargs="*", default=MP_YEARS, help="MoneyPuck-säsonger (startår)")
    p.add_argument("--utan-moneypuck", action="store_true")
    p.add_argument("--forny", action="store_true", help="hämta om pågående säsong och all_teams.csv")
    a = p.parse_args(argv)
    STEG.clear()
    matcher_ok = _steg("matcher", hamta_matcher, a.seasons, a.forny)
    _steg("lagstatistik", hamta_lagstatistik, a.seasons, a.forny)
    _steg("malvakter", hamta_malvakter, a.seasons, a.forny)
    if not a.utan_moneypuck:
        _steg("moneypuck", hamta_moneypuck, a.moneypuck_ar, a.forny)
    # matcher som MoneyPucks fil saknar hämtas ur NHL:s matchstatistik (felodds.nhl_loggar)
    import sys
    sys.path.insert(0, str(OUT.parents[1]))
    from felodds import nhl_loggar
    _steg("nhl_loggar", nhl_loggar.hamta, OUT, max(a.seasons), datetime.now().strftime("%Y-%m-%d"))
    # lagstatistik och målvakter per match ur api-web när statistik-API:t inte ger dem (felodds.nhl_lagmatcher)
    from felodds import nhl_lagmatcher
    _steg("nhl_lagmatcher", nhl_lagmatcher.hamta, OUT, max(a.seasons), datetime.now().strftime("%Y-%m-%d"))
    # målen ur play-by-play för spelarens PP-poäng (plan avsnitt 64, felodds.ppmodell)
    from felodds import ppmodell
    _steg("nhl_ppmal", ppmodell.hamta, OUT, max(a.seasons), datetime.now().strftime("%Y-%m-%d"))
    if not matcher_ok:      # utan matchlistan går ingen analys att göra: molnkörningen använder då sparad data
        raise RuntimeError("NHL:s matchlista kunde inte hämtas")


if __name__ == "__main__":
    main()
