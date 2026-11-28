"""Engångstest av API-Football (api-sports.io): vad ger gratisnivån? Högst 5 anrop.

    python3 scripts/apifotboll_test.py --utdata moln

Nyckeln läses från miljövariabeln API_FOOTBALL_KEY (hemlighet i GitHub). Den skrivs aldrig ut och sparas aldrig.
Resultatet (utan nyckel) sparas i data/apifotboll_test.json.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAS = "https://v3.football.api-sports.io"
LIGOR = {"Championship": 40, "Ligue 1": 61, "La Liga": 140}


def anropa(key: str, vag: str, **par) -> dict:
    url = f"{BAS}/{vag}" + ("?" + urllib.parse.urlencode(par) if par else "")
    req = urllib.request.Request(url, headers={"x-apisports-key": key, "User-Agent": "betsystem-privat-analys/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read())
            kvar = r.headers.get("x-ratelimit-requests-remaining")
    except urllib.error.HTTPError as e:
        return dict(fel=f"HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        return dict(fel=type(e).__name__)
    fel = d.get("errors")
    return dict(antal=d.get("results"), fel=json.dumps(fel, ensure_ascii=False).replace(key, "***")[:300] if fel else None,
                kvar_idag=kvar, svar=d.get("response"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--utdata", default=str(ROOT))
    a = ap.parse_args(argv)
    key = os.environ.get("API_FOOTBALL_KEY", "").strip()
    if not key:
        print("API_FOOTBALL_KEY saknas (lägg den som hemlighet i GitHub).")
        return 1
    nu = datetime.now(timezone.utc)
    sasong = nu.year if nu.month >= 7 else nu.year - 1
    ut = dict(tid=nu.isoformat(timespec="minutes"), sasong=sasong, steg=[])

    def logga(namn, r, extra=None):
        rad = dict(steg=namn, antal=r.get("antal"), fel=r.get("fel"), kvar_idag=r.get("kvar_idag"))
        rad.update(extra or {})
        ut["steg"].append(rad)
        print(json.dumps(rad, ensure_ascii=False))

    r = anropa(key, "status")   # räknas inte mot kvoten
    s = r.get("svar") or {}
    logga("status", r, dict(plan=(s.get("subscription") or {}).get("plan"), anrop=s.get("requests")) if isinstance(s, dict) else None)
    # 1. pågående säsong: kommande matcher i Championship
    r = anropa(key, "fixtures", league=LIGOR["Championship"], season=sasong, next=3)
    logga(f"kommande matcher säsong {sasong}", r)
    # 2. senaste spelade matcher (pågående säsong, annars en äldre som gratisnivån tillåter)
    r = anropa(key, "fixtures", league=LIGOR["Championship"], season=sasong, last=2)
    if not r.get("svar"):
        r = anropa(key, "fixtures", league=LIGOR["Championship"], season=2023, last=2)
        logga("senaste matcher säsong 2023", r)
    else:
        logga(f"senaste matcher säsong {sasong}", r)
    fid = None
    try:
        fid = r["svar"][0]["fixture"]["id"]
    except (KeyError, IndexError, TypeError):
        pass
    if fid:
        # 3. lagstatistik och 4. spelarstatistik för en spelad match
        r = anropa(key, "fixtures/statistics", fixture=fid)
        typer = sorted({x.get("type") for lag in (r.get("svar") or []) for x in lag.get("statistics", [])})
        logga("lagstatistik per match", r, dict(typer=typer))
        r = anropa(key, "fixtures/players", fixture=fid)
        falt = []
        try:
            falt = sorted(r["svar"][0]["players"][0]["statistics"][0].keys())
        except (KeyError, IndexError, TypeError):
            pass
        logga("spelarstatistik per match", r, dict(falt=falt, spelare=sum(len(l.get("players", [])) for l in (r.get("svar") or []))))
    p = Path(a.utdata) / "data"
    p.mkdir(parents=True, exist_ok=True)
    (p / "apifotboll_test.json").write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
