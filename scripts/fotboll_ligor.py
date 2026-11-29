"""Fler fotbollsligor, prövade liga för liga på historiska odds (plan avsnitt 32).

    python3 scripts/fotboll_ligor.py <mapp med football-data-filer>

Filerna ska heta <liga>_<säsong>.csv (t.ex. E0_2425.csv), säsongerna 2019/20–2024/25.
Skriver data/fotboll_ligor.json. Data: football-data.co.uk.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import fotboll_princip as P  # noqa: E402
from felodds.dagens import MIN_EV  # noqa: E402
from felodds.fynd import HOGSTA_BEN, ODDS_SINGEL  # noqa: E402

DAGENS = {"E1": "Championship", "F1": "Ligue 1", "SP1": "La Liga"}
KANDIDATER = {"E0": "Premier League", "D1": "Bundesliga", "I1": "Serie A", "N1": "Eredivisie", "P1": "Primeira Liga",
              "SP2": "La Liga 2", "D2": "2. Bundesliga", "I2": "Serie B", "F2": "Ligue 2", "E2": "League One",
              "SC0": "Skotska Premiership", "B1": "Belgien", "T1": "Turkiet", "G1": "Grekland"}


def main(argv=None) -> int:
    mapp = Path((argv or sys.argv[1:])[0])
    P.LIGOR = {**DAGENS, **KANDIDATER}
    d = P.las(mapp)
    k = P.kandidater(d, "max")
    rng = np.random.default_rng(20261128)
    urval = k[(k["ev"] >= MIN_EV) & (k["odds"] >= ODDS_SINGEL[0]) & (k["odds"] <= HOGSTA_BEN)]
    dagens = P.matt(urval[urval["liga"].isin(DAGENS)], rng)
    rader = []
    for kod, namn in P.LIGOR.items():
        m = P.matt(urval[urval["liga"] == kod], rng)
        utfall = int((k["liga"] == kod).sum())
        m.update(liga=namn, kod=kod, dagens=kod in DAGENS, utfall=utfall, andel=(m.get("n", 0) / utfall) if utfall else 0.0)
        m["minst_lika_bra"] = bool(m.get("n") and m["clv_ki"][0] > 0 and m["clv"] >= dagens["clv"])
        rader.append(m)
    rader.sort(key=lambda m: -m.get("clv", -9))
    res = dict(kalla="football-data.co.uk", sasonger=sorted(d["sasong"].unique().tolist()), matcher=int(len(d)),
               odds=[ODDS_SINGEL[0], HOGSTA_BEN], dagens_tre=dagens, ligor=rader,
               klarar=[m["liga"] for m in rader if m["minst_lika_bra"] and not m["dagens"]])
    (ROOT / "data" / "fotboll_ligor.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{res['matcher']} matcher, säsonger {res['sasonger'][0]}–{res['sasonger'][-1]}. Utfall med minst +3 % mot Pinnacle "
          f"till marknadens högsta odds, odds {ODDS_SINGEL[0]:.2f}–{HOGSTA_BEN:.2f}.")
    print(f"Dagens tre ligor: n={dagens['n']}, CLV {dagens['clv']:+.2%} [{dagens['clv_ki'][0]:+.2%}; {dagens['clv_ki'][1]:+.2%}], "
          f"ROI {dagens['roi']:+.2%} [{dagens['roi_ki'][0]:+.2%}; {dagens['roi_ki'][1]:+.2%}]")
    for m in rader:
        if not m.get("n"):
            print(f"  {m['liga']:22} inga utfall")
            continue
        print(f"  {m['liga']:22} n={m['n']:4} ({m['andel']:.1%})  CLV {m['clv']:+.2%} [{m['clv_ki'][0]:+.2%}; {m['clv_ki'][1]:+.2%}]  "
              f"ROI {m['roi']:+.1%} [{m['roi_ki'][0]:+.1%}; {m['roi_ki'][1]:+.1%}]  "
              f"{'(dagens)' if m['dagens'] else 'KLARAR' if m['minst_lika_bra'] else 'klarar inte'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
