"""Hämtar NHL-resultat från NHL:s öppna statistik-API, försiktigt och med cache.

Körs på din egen dator (arbetsytan i chatten blockerar API:et):
    python3 scripts/hamta_nhl.py 20232024 20242025 20252026

Sparar data/raw/nhl_games_<säsong>.json. Max en förfrågan per sekund. Inget spelbolag kontaktas.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://api.nhle.com/stats/rest/en/game"
OUT = Path(__file__).resolve().parents[1] / "data" / "raw"


def fetch(season: str) -> list:
    exp = f"season={season} and gameType=2"
    url = BASE + "?cayenneExp=" + urllib.parse.quote(exp)
    req = urllib.request.Request(url, headers={"User-Agent": "felodds-privat-analys/0.1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["data"]


def main(seasons: list[str]):
    OUT.mkdir(parents=True, exist_ok=True)
    for s in seasons:
        target = OUT / f"nhl_games_{s}.json"
        if target.exists():
            print(f"{s}: finns redan i cache")
            continue
        data = fetch(s)
        target.write_text(json.dumps(data))
        print(f"{s}: {len(data)} matcher sparade")
        time.sleep(1.0)
    teams = OUT / "nhl_teams.json"
    if not teams.exists():
        req = urllib.request.Request("https://api.nhle.com/stats/rest/en/team", headers={"User-Agent": "felodds-privat-analys/0.1"})
        with urllib.request.urlopen(req, timeout=30) as r:
            teams.write_text(r.read().decode())


if __name__ == "__main__":
    main(sys.argv[1:] or ["20232024", "20242025", "20252026"])
