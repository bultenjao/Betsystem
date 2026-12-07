"""Hämtar NHL:s play-by-play för hela grundserier till data/raw/nhl_pbp/ (för xG, momentum och live-vinstchans).

Bara de fält som behövs sparas, en rad per match (jsonl, gzip). Matcher som redan finns hämtas inte igen, och
pågående eller ej spelade matcher hoppas över. Hämtningen är varsam: en kort paus mellan anropen.

    python3 scripts/nhl_pbp_hamta.py 20252026 20262027
"""
from __future__ import annotations

import gzip
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAPP = ROOT / "data" / "raw" / "nhl_pbp"
BAS = "https://api-web.nhle.com/v1/gamecenter/{id}/play-by-play"
TYPER = {"shot-on-goal", "missed-shot", "blocked-shot", "goal", "faceoff", "hit", "giveaway", "takeaway", "penalty",
         "period-start", "period-end", "stoppage", "delayed-penalty"}


def kompakt(d: dict) -> dict | None:
    if str(d.get("gameState")) not in ("OFF", "FINAL"):
        return None
    pl = []
    for x in d.get("plays") or []:
        typ = x.get("typeDescKey")
        if typ not in TYPER:
            continue
        de = x.get("details") or {}
        pd_ = x.get("periodDescriptor") or {}
        pl.append(dict(t=typ, p=pd_.get("number"), pt=pd_.get("periodType"), tid=x.get("timeInPeriod"),
                       sit=x.get("situationCode"), sida=x.get("homeTeamDefendingSide"), o=x.get("sortOrder"),
                       lag=de.get("eventOwnerTeamId"), x=de.get("xCoord"), y=de.get("yCoord"), z=de.get("zoneCode"),
                       st=de.get("shotType"), r=de.get("reason"), dur=de.get("duration"), typk=de.get("typeCode")))
    h, a = d.get("homeTeam") or {}, d.get("awayTeam") or {}
    return dict(id=d.get("id"), datum=d.get("gameDate"), typ=d.get("gameType"),
                h=dict(id=h.get("id"), ab=h.get("abbrev"), mal=h.get("score")),
                a=dict(id=a.get("id"), ab=a.get("abbrev"), mal=a.get("score")),
                sista=(d.get("gameOutcome") or {}).get("lastPeriodType"), plays=pl)


def hamta_sasong(sasong: str, paus: float = 0.15, max_n: int = 1312) -> Path:
    MAPP.mkdir(parents=True, exist_ok=True)
    fil = MAPP / f"{sasong}.jsonl.gz"
    finns = set()
    if fil.exists():
        with gzip.open(fil, "rt", encoding="utf-8") as f:
            finns = {json.loads(r)["id"] for r in f if r.strip()}
    nya, miss = 0, 0
    with gzip.open(fil, "at", encoding="utf-8") as ut:
        for n in range(1, max_n + 1):
            gid = int(f"{sasong[:4]}02{n:04d}")
            if gid in finns:
                continue
            try:
                with urllib.request.urlopen(urllib.request.Request(BAS.format(id=gid), headers={"User-Agent": "felodds"}),
                                            timeout=20) as r:
                    d = json.load(r)
            except (urllib.error.URLError, TimeoutError, ValueError):
                miss += 1
                if miss >= 25:          # många missar i rad: säsongen är slut eller inte spelad än
                    break
                continue
            k = kompakt(d)
            if k is None:
                miss += 1
                if miss >= 25:
                    break
                continue
            miss = 0
            ut.write(json.dumps(k, separators=(",", ":")) + "\n")
            nya += 1
            time.sleep(paus)
    print(f"{sasong}: {nya} nya matcher, {len(finns) + nya} totalt i {fil.relative_to(ROOT)}")
    return fil


if __name__ == "__main__":
    for s in sys.argv[1:] or ["20252026", "20262027"]:
        hamta_sasong(s)
