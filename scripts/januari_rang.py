"""Variant 161 (plan avsnitt 69): dagens tre singlar valda efter sammanvägt värde i stället för modellens nedre gräns.

  python3 scripts/januari_rang.py      läser /tmp/alla_*.csv från scripts/januari_urval.py bygg
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import januari_urval as U  # noqa: E402
from felodds.flagging import Z80  # noqa: E402


def main():
    x = U.bas(U.sidor())
    x = x[(x["evd"] >= .02) & (x["fs"] != "nhl_spelare_skott under") & ~x["fs"].str.contains("player_shots under")].copy()
    se = np.where(x["familj"].str.startswith("player"), np.clip(.25 * np.sqrt(x["p"] * (1 - x["p"])), .02, .12), .05)
    x["ev_lag"] = (x["p"] - Z80 * se) * x["o"] - 1
    x["sport"] = np.where(x["grupp"] < 140, "nhl", "fb")
    val = {}
    for namn, kol in (("nu", "ev_lag"), ("161", "evd")):
        s = x.sort_values(kol, ascending=False).drop_duplicates(["sport", "dag", "match"])
        val[namn] = s.groupby(["sport", "dag"]).head(3)
    ut = {n: {p: dict(n=len(d), traff=round(d["yy"].mean(), 3), modell=round(d["p"].mean(), 3), vagd=round(d["pd"].mean(), 3),
                      avkastning=round(d["kr"].mean(), 3))
              for p, d in (("A", v[v["per"] == "A"]), ("B", v[v["per"] == "B"]), ("alla", v))} for n, v in val.items()}
    ut["olika_spel"] = len(set(val["161"].index) - set(val["nu"].index))
    ut["familjer"] = sorted(x["fs"].unique())
    (ROOT / "data" / "januari_rang.json").write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(ut, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
