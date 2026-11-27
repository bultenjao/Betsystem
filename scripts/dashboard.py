"""Bygger om dashboarden (rapporter/dashboard.html) från filerna i data/, utan att köra en matchdag.

    python3 scripts/dashboard.py [--utdata MAPP]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import dashboard  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--utdata", help="mapp med data/ (oddsbilder, register, spelbok); standard: repot")
    ap.add_argument("--publicera", action="store_true", help="ladda upp till grenen dashboard (privat länk)")
    a = ap.parse_args(argv)
    out_root = Path(a.utdata) if a.utdata else ROOT
    p = dashboard.write(out_root / "rapporter" / "dashboard.html", dashboard.build(ROOT, user_dir=out_root))
    print(f"Dashboard: {p}")
    if a.publicera:
        from felodds.publicera import publicera
        print(publicera(ROOT, p))


if __name__ == "__main__":
    main()
