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
from felodds.livemodel import FULLNAME_TO_ABBR, LiveModel  # noqa: E402
from felodds.players import load_params  # noqa: E402
from felodds.spelarlogg import latest_opp_factors, match_names, matchday_players, skater_logs  # noqa: E402
from felodds.spelbok import Spelbok  # noqa: E402
from spelare_nhl import SK_COLS, TM_COLS  # noqa: E402


def load_player_logs(today: str):
    """Spelarloggar och motståndarfaktorer ur MoneyPuck (data/raw/moneypuck). Saknas filerna: (None, {})."""
    mp = ROOT / "data" / "raw" / "moneypuck"
    files = sorted(mp.glob("skaters_*.zip"))
    if not files or not (mp / "all_teams.csv").exists():
        print("Inga MoneyPuck-filer: spelarmarknader granskas inte (kör scripts/hamta_nhl.py).")
        return None, {}
    sk = pd.concat([pd.read_csv(f, usecols=SK_COLS) for f in files])
    tm = pd.read_csv(mp / "all_teams.csv", usecols=TM_COLS)
    return skater_logs(sk), latest_opp_factors(tm[tm["gameId"] >= 2024_000_000], today)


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
    logs, opp_latest = load_player_logs(today)
    player_params = load_params(ROOT / "data" / "spelarkalibrering.json")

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
        players = {}
        if logs is not None:
            h_ab, a_ab = FULLNAME_TO_ABBR.get(home, home), FULLNAME_TO_ABBR.get(away, away)
            mp_players = {**matchday_players(logs, h_ab, a_ab, today, opp_latest),
                          **matchday_players(logs, a_ab, h_ab, today, opp_latest)}
            odds_names = offers["deltagare"].dropna().unique()
            players = {o: mp_players[m] for o, m in match_names(odds_names, mp_players).items()}
        g = GameInput(home, away, m["lh"], m["la"], rho=m["rho"], tie_boost=m["tie_boost"], provisorisk=False,
                      players=players, player_params=player_params)
        bets = evaluate_game(g, offers)
        for b in bets:
            b.skal.append(f"Elo {m['p_elo']:.1%}, målmodell {m['p_goal']:.1%}, kalibrerad {m['p_cal']:.1%}")
        all_bets += bets
        meta[f"{home} - {away}"] = (offers, m)

    cl = classify(all_bets)
    combo_stats = {}
    combos = find_combos(all_bets, stats=combo_stats)
    out = report.write(ROOT / "rapporter" / f"{today}.html", report.render(cl, combos, today, combo_stats=combo_stats))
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
