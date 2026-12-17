"""Spelarloggar ur NHL:s egen matchstatistik för matcher som MoneyPucks fil saknar (2026-12-17, fel som rättats).

MoneyPucks fil med utespelarnas matcher (skaters_<år>.zip) slutade växa efter 2026-12-03, så lagens och spelarnas
senaste matcher stod still på det datumet. Här hämtas boxscore och trupplista (för fullständiga namn) från
api-web.nhle.com för varje färdigspelad grundseriematch i pågående säsong som saknas i MoneyPucks fil. Varje match
hämtas en gång och sparas kompakt i data/raw/nhl_loggar_<år>.json (två anrop per match, inga mot The Odds API);
molnkörningen flyttar filen till och från grenen data (`moln.hamta_nhl_data`), så att den inte hämtas om.
Raderna har samma kolumner som `spelarlogg.skater_logs`, och `komplettera` lägger dem till MoneyPucks loggar.
Siffrorna är NHL:s officiella, samma källa som snabbrättningen (`nhl_snabb`).
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

import pandas as pd

BAS = "https://api-web.nhle.com/v1"
UA = {"User-Agent": "felodds-privat-analys/0.1"}
MAX_PER_KORNING = 250     # första körningen fyller hela luckan; därefter bara nya matcher
KOLUMNER = ["playerId", "namn", "gameId", "season", "date", "team", "opp", "position", "toi", "skott", "poang",
            "assist", "mal"]


def _hamta(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


KOMPAKT = ["playerId", "namn", "team", "opp", "position", "toi", "skott", "poang", "assist", "mal"]


def _packa(rader: list[dict]) -> dict:
    r0 = rader[0]
    return dict(datum=r0["date"], ar=r0["season"], r=[[x[k] for k in KOMPAKT] for x in rader])


def _packa_upp(gid: str, m: dict) -> list[dict]:
    return [dict(zip(KOMPAKT, v), gameId=int(gid), season=m["ar"], date=m["datum"]) for v in m["r"]]


def fil(raw: Path, ar: str) -> Path:
    return Path(raw) / f"nhl_loggar_{ar}.json"


def _min(toi) -> float:
    try:
        m, s = str(toi).split(":")
        return int(m) + int(s) / 60.0
    except (ValueError, AttributeError):
        return 0.0


def rader_ur_match(box: dict, pbp: dict) -> list[dict]:
    """En rad per utespelare som spelade matchen (boxscore), med fullständigt namn ur play-by-playens trupplista."""
    namn = {r.get("playerId"): f"{(r.get('firstName') or {}).get('default', '')} "
                               f"{(r.get('lastName') or {}).get('default', '')}".strip()
            for r in pbp.get("rosterSpots") or []}
    hemma, borta = box["homeTeam"].get("abbrev"), box["awayTeam"].get("abbrev")
    datum = str(box.get("gameDate"))[:10]
    ar = int(str(box.get("season"))[:4])
    per = box.get("playerByGameStats") or {}
    ut = []
    for sida, lag, mot in (("homeTeam", hemma, borta), ("awayTeam", borta, hemma)):
        for grupp in ("forwards", "defense"):
            for x in (per.get(sida) or {}).get(grupp) or []:
                fullt = namn.get(x.get("playerId"))
                if not fullt or _min(x.get("toi")) <= 0:
                    continue
                ut.append(dict(playerId=int(x["playerId"]), namn=fullt, gameId=int(box["id"]), season=ar, date=datum,
                               team=lag, opp=mot, position="D" if grupp == "defense" else "F",
                               toi=round(_min(x.get("toi")), 3), skott=float(x.get("sog") or 0),
                               poang=float(x.get("points") or 0), assist=float(x.get("assists") or 0),
                               mal=float(x.get("goals") or 0)))
    return ut


def saknade_matcher(matcher: list[dict], mp_ids: set[int], sparade: set[int], idag: str) -> list[dict]:
    """Färdigspelade grundseriematcher (statistik-API:ts form) före idag som varken MoneyPuck eller cachen har."""
    ut = [g for g in matcher if g.get("gameType") == 2 and g.get("gameStateId") in (6, 7)
          and str(g.get("gameDate")) < idag and int(g["id"]) not in mp_ids and int(g["id"]) not in sparade]
    return sorted(ut, key=lambda g: (str(g.get("gameDate")), int(g["id"])))


def hamta(raw: Path, sasong: str, idag: str, hamta=None, paus: float = 0.3) -> int:
    """Hämtar saknade matcher för pågående säsong och sparar dem. Ger antalet nya matcher.

    En match som inte går att hämta hoppas över och prövas igen nästa körning; filen skrivs efter varje lyckad
    match så att ett avbrott inte förlorar det som redan hämtats."""
    hamta = hamta or _hamta
    raw = Path(raw)
    ar = sasong[:4]
    mfil = raw / f"nhl_games_{sasong}.json"
    if not mfil.exists():
        return 0
    matcher = json.loads(mfil.read_text())
    mp = raw / "moneypuck" / f"skaters_{ar}.zip"
    mp_ids = set(pd.read_csv(mp, usecols=["gameId"])["gameId"].astype(int)) if mp.exists() else set()
    f = fil(raw, ar)
    sparat = json.loads(f.read_text()) if f.exists() else {"matcher": {}}
    nya = 0
    for g in saknade_matcher(matcher, mp_ids, {int(k) for k in sparat["matcher"]}, idag)[:MAX_PER_KORNING]:
        gid = int(g["id"])
        try:
            box = hamta(f"{BAS}/gamecenter/{gid}/boxscore")
            if str(box.get("gameState")) not in ("OFF", "FINAL"):
                continue
            pbp = hamta(f"{BAS}/gamecenter/{gid}/play-by-play")
            rader = rader_ur_match(box, pbp)
        except Exception as e:      # NHL svarar inte för en match: nästa körning försöker igen
            print(f"NHL-loggar: match {gid} kunde inte hämtas ({type(e).__name__}).")
            continue
        if not rader:
            continue
        sparat["matcher"][str(gid)] = _packa(rader)
        f.write_text(json.dumps(sparat, ensure_ascii=False, separators=(",", ":")))
        nya += 1
        if paus:
            time.sleep(paus)
    if nya:
        print(f"NHL-loggar {ar}: {nya} matcher hämtade ur NHL:s matchstatistik "
              f"({len(sparat['matcher'])} sparade, utöver MoneyPucks fil).")
    return nya


def ladda(raw: Path) -> pd.DataFrame:
    """Alla sparade NHL-rader som DataFrame i samma form som `skater_logs`."""
    rader = []
    for f in sorted(Path(raw).glob("nhl_loggar_*.json")):
        try:
            rader += [r for k, m in json.loads(f.read_text())["matcher"].items() for r in _packa_upp(k, m)]
        except (ValueError, KeyError):
            print(f"{f.name} gick inte att läsa; den hoppas över.")
    df = pd.DataFrame(rader, columns=KOLUMNER)
    df["date"] = pd.to_datetime(df["date"])
    return df


def komplettera(logs: pd.DataFrame, raw: Path) -> pd.DataFrame:
    """MoneyPucks loggar plus NHL:s rader för matcher som MoneyPuck saknar (MoneyPuck går före vid samma match)."""
    nhl = ladda(raw)
    if nhl.empty:
        return logs
    if logs is not None and not logs.empty:
        nhl = nhl[~nhl["gameId"].isin(set(logs["gameId"]))]
        if nhl.empty:
            return logs
        nhl = nhl[[c for c in logs.columns if c in nhl.columns]]
        ut = pd.concat([logs, nhl], ignore_index=True)
    else:
        ut = nhl
    return ut.sort_values(["date", "gameId", "playerId"]).reset_index(drop=True)
