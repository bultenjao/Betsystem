"""Hämtar startelvor och matchstatistik från apifootball.com för de sex fotbollsligorna (plan avsnitt 35 och 59).

    python3 scripts/apifootball_historik.py --utdata moln

Säsongerna 2021/22 och framåt, en månad per anrop. Körningen går att återuppta: redan hämtade månader hoppas över
(utom innevarande och föregående månad), och en körning gör högst MAX_ANROP anrop (tjänstens gräns är 180 per timme).
Nyckeln läses från miljövariabeln APIFOOTBALL_KEY; den skrivs aldrig ut och sparas aldrig.
Filer: data/fotboll_lineups/<liga>_<startår>.json.gz och data/fotboll_lineups/index.json.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from apifootball_com_test import anropa  # noqa: E402

LIGOR = {"championship": ("England", "championship"), "laliga": ("Spain", "la liga"), "ligue1": ("France", "ligue 1"),
         # tillagda 2026-12-07 för vinstchansen live i fotboll (plan avsnitt 59)
         "premierleague": ("England", "premier league"), "seriea": ("Italy", "serie a"), "bundesliga": ("Germany", "bundesliga")}
FORSTA = (2021, 7)
MAX_ANROP = 150
PAUS = 1.0
BORT = ("logo", "badge", "statistics_1half")     # fält som inte behövs och bara tar plats


def manader(nu: datetime) -> list[tuple[int, int]]:
    ut, (y, m) = [], FORSTA
    while (y, m) <= (nu.year, nu.month):
        ut.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return ut


def sasongsar(y: int, m: int) -> int:
    """Säsongens startår: juli–december hör till samma år, januari–juni till året innan."""
    return y if m >= 7 else y - 1


def krymp(e: dict) -> dict:
    return {k: v for k, v in e.items() if not any(b in k for b in BORT)}


def _las(fil: Path) -> dict:
    if not fil.exists():
        return {}
    with gzip.open(fil, "rt", encoding="utf-8") as f:
        return {str(e.get("match_id")): e for e in json.load(f)}


def _skriv(fil: Path, matcher: dict):
    with gzip.open(fil, "wt", encoding="utf-8") as f:
        json.dump(sorted(matcher.values(), key=lambda e: (str(e.get("match_date")), str(e.get("match_id")))), f, ensure_ascii=False)


def main(argv=None, oppna=None, nu: datetime | None = None, paus: float = PAUS) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--utdata", default=str(ROOT))
    a = ap.parse_args(argv)
    key = os.environ.get("APIFOOTBALL_KEY", "").strip()
    if not key:
        print("APIFOOTBALL_KEY saknas (lägg den som hemlighet i GitHub).")
        return 1
    kw = {"oppna": oppna} if oppna else {}
    nu = nu or datetime.now(timezone.utc)
    mapp = Path(a.utdata) / "data" / "fotboll_lineups"
    mapp.mkdir(parents=True, exist_ok=True)
    idx_fil = mapp / "index.json"
    idx = json.loads(idx_fil.read_text(encoding="utf-8")) if idx_fil.exists() else {}
    ligor = anropa(key, action="get_leagues", **kw)
    n_anrop = 1
    if isinstance(ligor, dict):
        print(f"Ligorna kunde inte läsas ({ligor.get('fel')}).")
        return 1
    alla_man, farska = manader(nu), set(manader(nu)[-2:])
    for liga, (land, namn) in LIGOR.items():
        traff = [x for x in ligor if x.get("country_name") == land and str(x.get("league_name", "")).lower() == namn]
        if not traff:
            print(f"{liga}: hittades inte i tjänstens ligalista.")
            continue
        klara = idx.setdefault(liga, {})
        nya = 0
        for y, m in alla_man:
            nyckel = f"{y}-{m:02d}"
            if n_anrop >= MAX_ANROP:
                break
            if nyckel in klara and (y, m) not in farska:
                continue
            sista = 31 if m in (1, 3, 5, 7, 8, 10, 12) else 30 if m != 2 else (29 if y % 4 == 0 else 28)
            ev = anropa(key, action="get_events", league_id=traff[0]["league_id"],
                        **{"from": f"{y}-{m:02d}-01", "to": f"{y}-{m:02d}-{sista}"}, **kw)
            n_anrop += 1
            time.sleep(paus)
            if isinstance(ev, dict):
                if "no event" in str(ev.get("fel", "")).lower():      # tom månad (sommaruppehåll)
                    klara[nyckel] = 0
                else:
                    print(f"{liga} {nyckel}: {ev.get('fel')}")
                continue
            fil = mapp / f"{liga}_{sasongsar(y, m)}.json.gz"
            matcher = _las(fil)
            matcher.update({str(e.get("match_id")): krymp(e) for e in ev})
            _skriv(fil, matcher)
            klara[nyckel] = len(ev)
            nya += len(ev)
            idx_fil.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")   # efter varje månad
        print(f"{liga}: {nya} matcher hämtade i den här körningen, {sum(klara.values())} totalt i {len(klara)} månader.")
    idx_fil.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    kvar = sum(1 for liga in LIGOR for y, m in alla_man if f"{y}-{m:02d}" not in idx.get(liga, {}))
    print(f"Anrop i den här körningen: {n_anrop}. Månader kvar att hämta: {kvar}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
