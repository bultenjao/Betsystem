"""Matchdag: oddsfiler in -> ögonblicksbild, analys, flaggor (förregistrerade), rapport och dashboard.

    python3 scripts/matchdag.py data/odds/2026-11-28/*.json [--malvakter malvakter.json] [--skador skador.json]

malvakter.json: {"Washington Capitals": [0.878, 14, 0.872], ...}  (startmålvaktens räddnings-%, matcher, lagets räddnings-%)
skador.json:    {"Colorado Avalanche": 0.93, ...}           (anfallsmultiplikator för frånvaro)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from backtest_nhl import load_games  # noqa: E402
from felodds import dashboard, report  # noqa: E402
from felodds.clv import closing_fair_probs, ledger_clv, register_flags, summarize  # noqa: E402
from felodds.flagging import classify, find_combos  # noqa: E402
from felodds.ingest import read_kambi, save_snapshot  # noqa: E402
from felodds.live import GameInput, evaluate_game  # noqa: E402
from felodds.livemodel import LiveModel  # noqa: E402
from felodds.spelbok import Spelbok  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("oddsfiler", nargs="+")
    ap.add_argument("--malvakter")
    ap.add_argument("--skador")
    ap.add_argument("--ingen-registrering", action="store_true", help="registrera inte flaggor (t.ex. efter nedsläpp)")
    a = ap.parse_args(argv)
    goalies = json.loads(Path(a.malvakter).read_text()) if a.malvakter else {}
    inj = json.loads(Path(a.skador).read_text()) if a.skador else {}
    today = datetime.now().strftime("%Y-%m-%d")

    games = load_games()
    bp_path = ROOT / "data" / "backtest_prognoser.csv"
    bp = pd.read_csv(bp_path) if bp_path.exists() else None
    model = LiveModel.train(games, today, bp)

    all_bets, meta = [], {}
    for f in a.oddsfiler:
        offers = read_kambi(f)
        if offers.empty:
            continue
        save_snapshot(offers, ROOT / "data", "manuell-oddsfil")
        home, away = offers["home"].iloc[0], offers["away"].iloc[0]
        gh, ga = goalies.get(home, [None, 0, None]), goalies.get(away, [None, 0, None])
        gh, ga = (list(gh) + [None])[:3], (list(ga) + [None])[:3]
        m = model.match(home, away, gh[0], gh[1], ga[0], ga[1], inj.get(home, 1.0), inj.get(away, 1.0), gh[2], ga[2])
        g = GameInput(home, away, m["lh"], m["la"], rho=m["rho"], tie_boost=m["tie_boost"], provisorisk=False)
        bets = evaluate_game(g, offers)
        for b in bets:
            b.skal.append(f"Elo {m['p_elo']:.1%}, målmodell {m['p_goal']:.1%}, kalibrerad {m['p_cal']:.1%}")
        all_bets += bets
        meta[f"{home} - {away}"] = (offers, m)

    cl = classify(all_bets)
    combos = find_combos(all_bets)
    out = report.write(ROOT / "rapporter" / f"{today}.html", report.render(cl, combos, today))
    if not a.ingen_registrering and cl["felodds"]:
        register_flags(ROOT / "data" / "flaggor.csv", [dict(match=b.match, marknad=b.marknad, val=b.val, odds=b.odds,
                                                            p=b.p, se=b.se, ev=b.ev, niva="felodds", **b.meta)
                                                       for b in cl["felodds"]])
    snaps = pd.read_csv(ROOT / "data" / "odds_snapshots.csv")
    ledger = pd.read_csv(ROOT / "data" / "flaggor.csv") if (ROOT / "data" / "flaggor.csv").exists() else pd.DataFrame()
    summ = summarize(ledger_clv(ledger, closing_fair_probs(snaps))) if not ledger.empty else {"antal_flaggor": 0}
    sb = Spelbok.load(ROOT / "data" / "spelbok.json").sammanfattning()
    ft = pd.DataFrame([dict(match=b.match, marknad=b.marknad, val=b.val, odds=b.odds, modell=b.p, ev=b.ev, ev_nedre=b.ev_lag)
                       for b in cl["felodds"]])
    dashboard.write(ROOT / "rapporter" / "dashboard.html", dashboard.render(ft, summ, sb))
    print(f"Granskade {cl['antal_granskade']} marknader; felodds {len(cl['felodds'])}, bevakning {len(cl['bevakning'])}, "
          f"kombos {len(combos)}. Rapport: {out}")


if __name__ == "__main__":
    main()
