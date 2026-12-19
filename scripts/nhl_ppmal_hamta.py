"""Hämtar målen ur NHL:s play-by-play för hela grundserier (plan avsnitt 64: PP-mål och PP-poäng).

Bara det som behövs sparas: för varje mål numerärt läge (situationCode), laget, målskytt och assist, och matchens
trupp (spelar-id, namn, lag). En rad per match i data/raw/nhl_ppmal/<säsong>.jsonl.gz (gitignorerat). Matcher som
redan finns hämtas inte igen; hämtningen är varsam med en kort paus mellan anropen.

    python3 scripts/nhl_ppmal_hamta.py 20232024 20242025 20252026 20262027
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
MAPP = ROOT / "data" / "raw" / "nhl_ppmal"
BAS = "https://api-web.nhle.com/v1/gamecenter/{id}/play-by-play"


def kompakt(d: dict) -> dict | None:
    if str(d.get("gameState")) not in ("OFF", "FINAL"):
        return None
    mal = []
    for x in d.get("plays") or []:
        if x.get("typeDescKey") != "goal":
            continue
        de = x.get("details") or {}
        mal.append(dict(p=(x.get("periodDescriptor") or {}).get("number"), pt=(x.get("periodDescriptor") or {}).get("periodType"),
                        sit=x.get("situationCode"), lag=de.get("eventOwnerTeamId"), s=de.get("scoringPlayerId"),
                        a1=de.get("assist1PlayerId"), a2=de.get("assist2PlayerId")))
    trupp = [[r.get("playerId"), r.get("teamId"), ((r.get("firstName") or {}).get("default") or ""),
              ((r.get("lastName") or {}).get("default") or ""), r.get("positionCode")] for r in d.get("rosterSpots") or []]
    h, a = d.get("homeTeam") or {}, d.get("awayTeam") or {}
    return dict(id=d.get("id"), datum=d.get("gameDate"), h=dict(id=h.get("id"), ab=h.get("abbrev")),
                a=dict(id=a.get("id"), ab=a.get("abbrev")), mal=mal, trupp=trupp)


def hamta_sasong(sasong: str, paus: float = 0.12, max_n: int = 1312) -> int:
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
                req = urllib.request.Request(BAS.format(id=gid), headers={"User-Agent": "felodds-privat-analys/0.1"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    k = kompakt(json.loads(r.read()))
            except (urllib.error.URLError, TimeoutError, ValueError):
                miss += 1
                if miss > 20:
                    break
                continue
            time.sleep(paus)
            if k is None:
                miss += 1
                if miss > 20:
                    break
                continue
            miss = 0
            ut.write(json.dumps(k, ensure_ascii=False) + "\n")
            nya += 1
    return nya


def las(sasong: str) -> list[dict]:
    fil = MAPP / f"{sasong}.jsonl.gz"
    if not fil.exists():
        return []
    with gzip.open(fil, "rt", encoding="utf-8") as f:
        return [json.loads(r) for r in f if r.strip()]


if __name__ == "__main__":
    for s in sys.argv[1:]:
        print(s, hamta_sasong(s), flush=True)
