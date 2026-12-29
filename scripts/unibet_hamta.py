"""Hämtar Unibets matchfiler automatiskt kl. 10, 12 och 19 svensk tid (plan avsnitt 65, användarens beslut 2026-12-27).

Användaren har uppgett att Unibet har svarat att automatisk hämtning är tillåten. Hämtningen är varsam: samma öppna
adresser som länkarna på sidan, utan inloggning, en fil i taget med paus, högst en omgång per klockslag, bara matcher
som börjar snart, och ett namn som säger vad som hämtar. Svarar källan nej (401, 403, 429, 451) avbryts omgången direkt
och nästa försök görs först vid nästa klockslag. Spärrar kringgås aldrig. Verktyget loggar aldrig in och lägger aldrig spel.

Filerna går sedan samma väg som en uppladdning (scripts/inkorg.py). Läget sparas i data/unibet_hamtning.json.
Bara standardbiblioteket, så att bevakningarna kan fråga om en omgång ska köras:

    python3 scripts/unibet_hamta.py            # startar den vanliga körningen om en omgång är dags (GitHub Actions)
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

KLOCKSLAG = (10, 12, 19)              # svensk tid
FONSTER = timedelta(hours=3)          # GitHub kan starta sent; därefter hoppas klockslaget över
MIN_PAUS = timedelta(minutes=30)      # en omgång startad för hand kommer aldrig tätare än så
FORSOK = 2                            # vid nätfel provas samma klockslag en gång till av nästa körning
PAUS_S = 2.0
MAX_MATCHER = 70
FIL = "unibet_hamtning.json"
SVERIGE = ZoneInfo("Europe/Stockholm")
UA = {"User-Agent": "felodds-privat-analys/0.1", "Accept": "application/json"}
BAS = "https://eu-offering-api.kambicdn.com/offering/v2018/ubse/"
_FRAGA = ".json?lang=sv_SE&market=SE"
LISTOR = tuple((sport, f"{BAS}listView/{vag}{_FRAGA}") for sport, vag in (
    ("nhl", "ice_hockey/nhl"), ("fotboll", "football/england/premier_league"), ("fotboll", "football/england/the_championship"),
    ("fotboll", "football/spain/la_liga"), ("fotboll", "football/france/ligue_1"), ("fotboll", "football/germany/bundesliga")))
MATCH = BAS + "betoffer/event/{id}" + _FRAGA + "&includeParticipants=false"
NEJ = (401, 403, 429, 451)


class Nej(Exception):
    """Källan vill inte ha fler anrop."""


def _tid(x) -> datetime:
    d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def las_logg(data: Path) -> dict:
    try:
        d = json.loads((Path(data) / FIL).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def klockslag(now: datetime) -> str | None:
    """Det senaste klockslaget idag ("2026-12-27 12") om det är högst FONSTER sedan, annars None."""
    s = now.astimezone(SVERIGE)
    for h in reversed(KLOCKSLAG):
        t = s.replace(hour=h, minute=0, second=0, microsecond=0)
        if s >= t:
            return f"{t:%Y-%m-%d} {h}" if s - t <= FONSTER else None
    return None


def dags(logg: dict, now: datetime) -> str | None:
    """Klockslaget som ska köras nu, eller None om det är gjort, avvisat eller inte dags."""
    k = klockslag(now)
    if k is None:
        return None
    gjorda = [o for o in logg.get("omgangar") or [] if o.get("klockslag") == k]
    if any(o.get("status") in ("ok", "nej") for o in gjorda) or len(gjorda) >= FORSOK:
        return None
    return k


def nyss(logg: dict, now: datetime) -> bool:
    o = (logg.get("omgangar") or [{}])[-1]
    return bool(o.get("tid")) and now - _tid(o["tid"]) < MIN_PAUS


def problem(logg: dict, now: datetime, pa: bool = True) -> list[dict]:
    """Det senaste dygnets problem, för notiserna: [{nyckel, titel, text}]. Nekad = källan sade nej, misslyckad = alla
    försök gick fel, utebliven = ingen omgång inom fönstret (bara när hämtningen är på), delvis = någon översikt saknas."""
    omg = [o for o in logg.get("omgangar") or [] if o.get("tid")]
    if not omg:
        return []
    ut, sjalv = [], "Ladda upp filerna själv om du vill ha med matcherna."
    for o in omg:
        if now - _tid(o["tid"]) > timedelta(hours=24):
            continue
        kl = f"{_tid(o['tid']).astimezone(SVERIGE):%H:%M}"
        if o.get("status") == "nej":
            ut.append(dict(nyckel=f"unibet|nej|{o['tid']}", titel="Unibet nekade hämtningen",
                           text=f"Kl. {kl}, felkod {o.get('kod') or 'okänd'}. Omgången avbröts direkt, nästa försök är vid nästa klockslag. {sjalv}"))
        elif o.get("status") == "ok" and int(o.get("listor") or 0) < len(LISTOR):
            dag = f"{_tid(o['tid']).astimezone(SVERIGE):%Y-%m-%d}"
            ut.append(dict(nyckel=f"unibet|delvis|{dag}", titel="Unibet: allt kom inte med",
                           text=f"Kl. {kl} hämtades {int(o.get('listor') or 0)} av {len(LISTOR)} ligor. {sjalv}"))
    s = now.astimezone(SVERIGE)
    for dagar in (1, 0):
        for h in KLOCKSLAG:
            t = (s - timedelta(days=dagar)).replace(hour=h, minute=0, second=0, microsecond=0)
            if t > s or now - t > timedelta(hours=24) or t + FONSTER <= _tid(omg[0]["tid"]):
                continue
            k = f"{t:%Y-%m-%d} {h}"
            gjorda = [o for o in omg if o.get("klockslag") == k]
            if any(o.get("status") in ("ok", "nej") for o in gjorda) or (len(gjorda) < FORSOK and s - t <= FONSTER):
                continue            # klart, redan rapporterat eller fortfarande tid för ett försök
            if gjorda:
                ut.append(dict(nyckel=f"unibet|fel|{k}", titel=f"Hämtningen kl. {h} misslyckades",
                               text=f"Unibets filer gick inte att hämta. {sjalv}"))
            elif pa:
                ut.append(dict(nyckel=f"unibet|utebliven|{k}", titel=f"Hämtningen kl. {h} blev inte av",
                               text=f"Körningen startade inte i tid hos GitHub. {sjalv}"))
    return ut


def markera_fel(data: Path, tid: str) -> None:
    """Filerna hämtades men gick inte att ta emot: omgången räknas som misslyckad, så att den provas igen."""
    logg = las_logg(data)
    for o in logg.get("omgangar") or []:
        if o.get("tid") == tid:
            o["status"] = "fel"
    (Path(data) / FIL).write_text(json.dumps(logg, ensure_ascii=False, indent=1), encoding="utf-8")


def _hamta(url: str) -> bytes:
    if not url.startswith(BAS):
        raise ValueError("okänd adress")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in NEJ:
            raise Nej(str(e.code)) from None
        raise


def pa_matchdagen(sport: str, start: datetime, now: datetime) -> bool:
    """Bara dagens matcher (användaren 2026-12-29): fotboll med avspark samma svenska datum, NHL den kväll och natt som
    hör till dagens svenska datum (speldagen byter kl. 10 UTC, så nattens matcher hör till kvällen före)."""
    idag = now.astimezone(SVERIGE).date()
    if sport == "nhl":
        return (start.astimezone(timezone.utc) - timedelta(hours=10)).date() <= idag
    return start.astimezone(SVERIGE).date() == idag


def _kommande(d: dict, sport: str, now: datetime) -> list[tuple[datetime, int]]:
    ut = []
    for x in d.get("events") or []:
        e = (x or {}).get("event") or {}
        try:
            t, i = _tid(e["start"]), int(e["id"])
        except (KeyError, ValueError, TypeError):
            continue
        if e.get("homeName") and e.get("awayName") and now < t and pa_matchdagen(sport, t, now) \
                and str(e.get("state", "NOT_STARTED")).upper() == "NOT_STARTED":
            ut.append((t, i))
    return ut


def omgang(mapp: Path, data: Path, now: datetime | None = None, tvinga: bool = False, hamta=_hamta, sov=time.sleep) -> dict | None:
    """Hämtar översikterna och de närmaste matcherna till mapp/. None om inget ska köras nu. Kastar aldrig fel för en
    enskild fil. Omgången skrivs i loggen (tid, klockslag, status, antal), aldrig adresser."""
    now = now or datetime.now(timezone.utc)
    logg = las_logg(data)
    k = dags(logg, now)
    senaste = (logg.get("omgangar") or [{}])[-1]
    nekad = senaste.get("status") == "nej" and senaste.get("klockslag") == klockslag(now)
    if nekad or (k is None and not tvinga) or (nyss(logg, now) and senaste.get("status") != "fel"):
        return None
    mapp = Path(mapp)
    mapp.mkdir(parents=True, exist_ok=True)
    o = dict(tid=now.isoformat(timespec="seconds"), klockslag=k or "för hand", status="ok", listor=0, matcher=0, fel=0, id=[])
    matcher: list[tuple[datetime, int]] = []
    forsta = True

    def en(url: str, namn: str):
        nonlocal forsta
        if not forsta:
            sov(PAUS_S)
        forsta = False
        try:
            ra = hamta(url)
            d = json.loads(ra)
            if not isinstance(d, dict):
                raise ValueError("inte ett objekt")
        except Nej:
            raise
        except Exception as e:
            o["fel"] += 1
            print(f"Unibet: {namn} kunde inte hämtas ({type(e).__name__}).")
            return None
        (mapp / namn).write_bytes(ra)
        return d

    try:
        for n, (sport, url) in enumerate(LISTOR):
            d = en(url, f"lista_{n}.json")
            if d is not None:
                o["listor"] += 1
                matcher += _kommande(d, sport, now)
        for _, i in sorted(set(matcher))[:MAX_MATCHER]:
            if en(MATCH.format(id=i), f"{i}.json") is not None:
                o["matcher"] += 1
                o["id"].append(i)
    except Nej as e:
        o.update(status="nej", kod=str(e))
        print(f"Unibet svarade {e}: omgången avbryts och inga fler anrop görs.")
    if o["status"] == "ok" and (o["listor"] == 0 or (matcher and o["matcher"] == 0)):
        o["status"] = "fel"
    logg["omgangar"] = ((logg.get("omgangar") or []) + [o])[-120:]
    Path(data).mkdir(parents=True, exist_ok=True)
    (Path(data) / FIL).write_text(json.dumps(logg, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Unibet: {o['listor']} översikter och {o['matcher']} matcher hämtade ({o['klockslag']}, {o['status']}).")
    return o


def kolla(repo: str, token: str, now: datetime) -> str:
    """Startar den vanliga körningen (läget unibet) om ett klockslag är dags och ingen körning redan pågår."""
    from rattning_vakt import korningar
    from startelva_vakt import HUVUD, hamta_fil, starta
    if klockslag(now) is None:
        return "inget klockslag nu"
    try:
        logg = json.loads(hamta_fil(repo, FIL, token) or "{}")
    except ValueError:
        logg = {}
    k = dags(logg, now)
    if k is None:
        return "klockslaget är redan kört"
    if any(r.get("status") in ("queued", "in_progress", "waiting", "pending", "requested") for r in korningar(repo, token)):
        return "den vanliga körningen pågår och tar omgången"
    return f"{'startade' if starta(repo, token, HUVUD, dict(lage='unibet')) else 'kunde inte starta'} omgången {k}"


def main() -> int:
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GH_TOKEN", "")
    if not repo or not token:
        print("Ingen GitHub-token: inget att göra.")
        return 0
    print("Unibet-hämtningen: " + kolla(repo, token, datetime.now(timezone.utc)) + ".")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
