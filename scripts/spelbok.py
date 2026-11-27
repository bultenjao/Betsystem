"""Spelbok i övningsläge från kommandoraden. Inga riktiga pengar, inga riktiga spel.

    python3 scripts/spelbok.py visa
    python3 scripts/spelbok.py granser --budget 1000 --forlustgrans 300
    python3 scripts/spelbok.py lagg-till "Colorado vinner (inkl. förl.)" 1.85 50 --p 0.57
    python3 scripts/spelbok.py fran-flaggor --insats 50 [--datum 2026-11-28]
    python3 scripts/spelbok.py avgor                      # automatiskt mot NHL och MoneyPuck
    python3 scripts/spelbok.py avgor-manuellt 3 vann|forlorade|ogiltigt
    python3 scripts/spelbok.py kelly 3                    # SIMULERING: kvarts-Kelly-insats för spel 3

Dashboarden (rapporter/dashboard.html) uppdateras efter varje ändring.
18+. Spelpaus.se. Stödlinjen 020-81 91 00.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import dashboard  # noqa: E402
from felodds.spelbok import VARNING, Spelbok, simulerad_kelly_insats  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--utdata", help="mapp med data/spelbok.json m.m. (standard: repot)")
    ap.add_argument("--publicera", action="store_true", help="ladda upp dashboarden (privat länk som fungerar överallt)")
    sub = ap.add_subparsers(dest="kommando", required=True)
    sub.add_parser("visa")
    g = sub.add_parser("granser")
    g.add_argument("--budget", type=float)
    g.add_argument("--forlustgrans", type=float)
    g.add_argument("--ta-bort", action="store_true", help="ta bort båda gränserna")
    g.add_argument("--startkassa", type=float, help="hypotetisk startkassa för papperskassan (standard 10 000)")
    lt = sub.add_parser("lagg-till")
    lt.add_argument("beskrivning")
    lt.add_argument("odds", type=float)
    lt.add_argument("insats", type=float)
    lt.add_argument("--p", type=float, help="modellens sannolikhet (frivillig)")
    ff = sub.add_parser("fran-flaggor")
    ff.add_argument("--insats", type=float, required=True)
    ff.add_argument("--datum", help="bara flaggor registrerade detta datum (ÅÅÅÅ-MM-DD)")
    sub.add_parser("avgor")
    am = sub.add_parser("avgor-manuellt")
    am.add_argument("index", type=int)
    am.add_argument("status", choices=["vann", "forlorade", "ogiltigt"])
    ke = sub.add_parser("kelly")
    ke.add_argument("index", type=int)
    ke.add_argument("--bank", type=float, default=1000.0)
    a = ap.parse_args(argv)

    out_root = Path(a.utdata) if a.utdata else ROOT
    udata = out_root / "data"
    sb = Spelbok.load(udata / "spelbok.json")
    print(VARNING, "\n")
    try:
        if a.kommando == "granser":
            if a.ta_bort:
                sb.budget = sb.forlustgrans = None
            if a.budget is not None:
                sb.budget = a.budget
            if a.forlustgrans is not None:
                sb.forlustgrans = a.forlustgrans
            if a.startkassa is not None:
                sb.startkassa = a.startkassa
            sb.save()
            print(f"Budget: {sb.budget}, förlustgräns: {sb.forlustgrans}, startkassa: {sb.startkassa:g}")
        elif a.kommando == "lagg-till":
            sb.lagg_till(a.beskrivning, a.odds, a.insats, a.p, kalla="manuell")
            print(f"Tillagt som spel {len(sb.spel) - 1} (hypotetiskt).")
        elif a.kommando == "fran-flaggor":
            path = udata / "flaggor.csv"
            ledger = pd.read_csv(path) if path.exists() else pd.DataFrame()
            added = sb.lagg_till_fran_flaggor(ledger, a.insats, a.datum)
            print(f"{len(added)} flaggor tillagda som övningsspel.")
        elif a.kommando == "avgor":
            from matchdag import settle_open
            done = settle_open(sb)
            for i, status, why in done:
                print(f"  {i}: {status} – {why}")
            print(f"{len(done)} spel avgjorda, {len(sb.oppna())} fortfarande öppna.")
        elif a.kommando == "avgor-manuellt":
            sb.avgor(a.index, a.status == "vann", status=a.status, forklaring="avgjort för hand")
            print(f"Spel {a.index}: {a.status}.")
        elif a.kommando == "kelly":
            s = sb.spel[a.index]
            if not s.get("p_modell"):
                print("Spelet saknar modellens sannolikhet; ingen simulering.")
            else:
                ins, warn = simulerad_kelly_insats(a.bank, s["p_modell"], s["odds"])
                print(f"SIMULERING: kvarts-Kelly med bank {a.bank:g} ger insatsen {ins:.1f}. {warn}")
    except (ValueError, IndexError) as e:
        print(f"Avbröts: {e}")
        return 1

    s = sb.sammanfattning()
    ki = s.get("roi_ki")
    print(f"\nSpel: {s['antal']} ({s['oppna']} öppna, {s['avgjorda']} avgjorda, {s['ogiltiga']} ogiltiga). "
          f"Resultat {s['resultat']:+.0f}, ROI {s['roi']:+.1%}" + (f" (95 % KI {ki[0]:+.0%} till {ki[1]:+.0%})" if ki else "")
          + ". Hypotetiskt.")
    if s.get("forlustgrans"):
        print(f"Värsta möjliga förlust just nu: {s['varsta_forlust']:.0f} av gränsen {s['forlustgrans']:.0f}.")
    dash = dashboard.write(out_root / "rapporter" / "dashboard.html", dashboard.build(ROOT, user_dir=out_root))
    print(f"Dashboard: {dash}")
    if a.publicera:
        from felodds.publicera import publicera
        try:
            print(publicera(ROOT, dash))
        except RuntimeError as e:
            print(f"Uppladdningen misslyckades: {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
