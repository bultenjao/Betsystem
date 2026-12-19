"""Nattbevakning: startar rättningen av hockeyns spel när matchen blivit officiell (2026-12-14, användarens önskemål).

Användaren vill ha spelen rättade 15–20 minuter efter matchen, så att NHL hunnit göra sina korrigeringar. De vanliga
körningarna går bara till 02:45 svensk tid, men de flesta NHL-matcher slutar 02:30–07:30. Den här körningen startar
därför var 20:e minut på natten, läser spelböckerna på grenen data och tittar i NHL:s resultatlista om någon match med
ett öppet spel har blivit officiell (gameState OFF). I så fall startar den den vanliga körningen (läget inkorg), som
rättar spelen (`felodds/nhl_snabb.py`) och bygger om sidan. Annars avslutas den på några sekunder.

Bara standardbiblioteket. Skriver ingenting till grenarna data och dashboard och lägger aldrig några spel.
GitHubs token skrivs aldrig ut.

  python3 scripts/rattning_vakt.py            # kollar och startar vid behov
"""
from __future__ import annotations

import json
import os
import sys
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from startelva_vakt import _api, hamta_fil, starta  # noqa: E402

BOCKER = ("spelbok.json", "spelbok_mojliga.json")
FAMILJER = {"ml", "total_ot", "reg_1x2", "dnb_reg", "shots_team", "shots_total",
            "player_shots", "player_points", "player_assists", "player_goal", "player_pppoints"}
FRAN = timedelta(hours=2, minutes=15)     # ingen NHL-match är slut tidigare
TILL = timedelta(hours=7)                 # GitHubs schema kan gå 1–2 timmar sent (natten till 2026-12-15)
MAX_FORSOK = 2                            # så många startade rättningar efter matchen; sedan tar morgonanalysen över
SAMMA_START = timedelta(minutes=40)       # The Odds API listar NHL-matcher cirka 10 minuter efter NHL:s schema
NYLIGEN = timedelta(minutes=15)           # har den vanliga körningen startat så nyligen väntar vi till nästa varv
HUVUD = "dagens.yml"
NHL = "https://api-web.nhle.com/v1"


def _tid(x) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace(".", " ").split())


def oppna_ben(bocker: list[list[dict]], now: datetime) -> list[dict]:
    """Ben i öppna hockeyspel vars match började för 2 h 15 min till 7 h sedan."""
    ut = []
    for spel in bocker:
        for s in spel or []:
            if s.get("utfall") is not None:
                continue
            for b in s.get("ben") or [s]:
                t = _tid(b.get("start"))
                if b.get("familj") in FAMILJER and t is not None and FRAN <= now - t <= TILL:
                    ut.append(b)
    return ut


def _lag(g: dict, sida: str) -> str:
    t = g.get(sida) or {}
    return _norm((t.get("name") or {}).get("default", ""))


def officiella(ben: list[dict], score: list[dict]) -> list[dict]:
    """Ben vars match är officiell (OFF) i NHL:s resultatlista: samma lag och nedsläpp inom 40 minuter."""
    ut = []
    for b in ben:
        t = _tid(b.get("start"))
        for g in score:
            if g.get("gameState") != "OFF":
                continue
            gt = _tid(g.get("startTimeUTC"))
            if gt is None or t is None or abs(gt - t) > SAMMA_START:
                continue
            hemma, borta = _lag(g, "homeTeam"), _lag(g, "awayTeam")
            if hemma and borta and _norm(b.get("home")).endswith(hemma) and _norm(b.get("away")).endswith(borta):
                ut.append(b)
                break
    return ut


def _nhl(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "felodds-privat-analys/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def resultatlista(ben: list[dict], hamta=_nhl) -> list[dict]:
    """NHL:s matcher för benens datum (NHL:s datum är lokal tid i Nordamerika: även dagen före)."""
    dagar = sorted({(t - timedelta(days=d)).strftime("%Y-%m-%d") for b in ben for t in [_tid(b.get("start"))]
                    if t is not None for d in (0, 1)})
    ut = []
    for dag in dagar:
        try:
            ut += hamta(f"{NHL}/score/{dag}").get("games") or []
        except Exception as e:
            print(f"NHL: resultaten för {dag} kunde inte hämtas ({type(e).__name__}).")
    return ut


def korningar(repo: str, token: str, api=_api) -> list[dict]:
    kod, text = api("GET", f"{repo}/actions/workflows/{HUVUD}/runs?per_page=10", token)
    if kod != 200:
        return []
    try:
        return json.loads(text).get("workflow_runs") or []
    except ValueError:
        return []


def redan_forsokt(korn: list[dict], efter: datetime) -> int:
    """Startade rättningar (workflow_dispatch) som blivit klara efter tidpunkten. Ett spel som ändå är öppet
    (t.ex. en spelare som inte går att känna igen) rättas av morgonanalysen; då startar vakten inte om och om igen."""
    n = 0
    for r in korn:
        t = _tid(r.get("created_at"))
        if r.get("event") == "workflow_dispatch" and r.get("status") == "completed" and t is not None and t >= efter:
            n += 1
    return n


def huvud_nyligen(repo: str, token: str, now: datetime, api=_api, korn: list[dict] | None = None) -> bool:
    """Pågår den vanliga körningen, eller startade den nyss? Då behövs ingen ny."""
    for r in (korningar(repo, token, api) if korn is None else korn):
        if r.get("status") in ("queued", "in_progress", "waiting", "pending", "requested"):
            return True
        t = _tid(r.get("created_at"))
        if t is not None and now - t < NYLIGEN:
            return True
    return False


def kolla(repo: str, token: str, now: datetime, hamta_fil_=hamta_fil, hamta_nhl=_nhl, api=_api, starta_=starta) -> str:
    bocker = []
    for namn in BOCKER:
        text = hamta_fil_(repo, namn, token)
        if text:
            try:
                d = json.loads(text)
            except ValueError:
                continue
            bocker.append(d if isinstance(d, list) else d.get("spel") or [])
    ben = oppna_ben(bocker, now)
    if not ben:
        return "inget öppet spel med en match som bör vara slut"
    klara = officiella(ben, resultatlista(ben, hamta_nhl))
    if not klara:
        return f"{len(ben)} ben väntar, ingen match officiell än"
    korn = korningar(repo, token, api)
    if huvud_nyligen(repo, token, now, api, korn):
        return "den vanliga körningen pågår eller startade nyss"
    senast = max(t for b in klara for t in [_tid(b.get("start"))] if t is not None)
    if redan_forsokt(korn, senast + FRAN) >= MAX_FORSOK:
        return "rättningen har redan startats två gånger efter matchen; morgonanalysen tar över"
    ok = starta_(repo, token, HUVUD, dict(lage="inkorg"))
    matcher = ", ".join(sorted({str(b.get("match") or f"{b.get('home')} - {b.get('away')}") for b in klara}))
    return f"{'startade' if ok else 'kunde inte starta'} rättningen ({matcher})"


def main() -> int:
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GH_TOKEN", "")
    if not repo or not token:
        print("Ingen GitHub-token: inget att göra.")
        return 0
    print(kolla(repo, token, datetime.now(timezone.utc)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
