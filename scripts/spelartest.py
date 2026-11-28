"""Engångstest (plan avsnitt 31): vilka bolag har spelarspel för NHL i The Odds API? Kostar 4 anrop.

    python3 scripts/spelartest.py --utdata moln

Det första testet (2026-11-28) visade att inget av de svenska bolagen har spelarspel i tjänsten. Det här testet
hämtar en kommande match med fyra spelarmarknader hos Pinnacle och nio amerikanska bolag, för att se om det finns
ett skarpt jämförpris för Unibets spelarodds. Inga spel skapas.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import databas as DB  # noqa: E402
from felodds import oddsapi  # noqa: E402

MARKNADER = ("player_shots_on_goal", "player_points", "player_goals", "player_assists")
BOLAG = ("pinnacle", "fanduel", "draftkings", "betmgm", "williamhill_us", "betrivers", "espnbet", "fanatics", "bovada",
         "betonlineag")


def sammanfatta(ev: dict) -> list[str]:
    rader = []
    for b in ev.get("bookmakers", []):
        for m in b.get("markets", []):
            spelare = {o.get("description") for o in m.get("outcomes", []) if o.get("description")}
            rader.append(f"  {b['key']:14} {m['key']:22} {len(m.get('outcomes', [])):4} utfall"
                         + (f", {len(spelare)} spelare" if spelare else ""))
    return rader or ["  (inga bolag svarade med de här marknaderna)"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--utdata", default=str(ROOT))
    a = ap.parse_args(argv)
    udata = Path(a.utdata) / "data"
    key = oddsapi.load_key(ROOT)
    try:
        kommande = [e for e in oddsapi.events(key)
                    if datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00")) > datetime.now(timezone.utc)]
        if not kommande:
            print("Inga kommande matcher just nu; inga anrop gjorda.")
            return 0
        ev = kommande[0]
        data, kvot = oddsapi.fetch_event(key, ev["id"], MARKNADER, bookmakers=BOLAG)
    except oddsapi.OddsApiFel as e:
        print(f"Avbröts: {e}")
        return 1
    f = oddsapi.save_raw([data], kvot, udata / "odds_api", "spelartest")
    con = DB.connect(udata / "felodds.db")
    DB.save_fetch(con, json.loads(f.read_text())["hamtad"], "spelartest", kvot, str(f), oddsapi.to_rows([data], ""))
    print(f"Spelartest: {ev['home_team']} - {ev['away_team']} ({ev['commence_time']}). Kostnad {kvot.get('kostnad')}, "
          f"kvar {kvot.get('kvar')}.")
    print("\n".join(sammanfatta(data)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
