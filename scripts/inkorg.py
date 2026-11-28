"""Inkorgen: Unibet-filer som DU har öppnat, sparat och laddat upp i mappen inkorg/ (plan avsnitt 18).

Verktyget hämtar aldrig något från Unibet. Två sorters filer känns igen:
- översikten (alla kvällens matcher): ger match-id, så att dashboarden kan visa en länk per match
- en matchfil (hela marknaden för en match): analyseras av scripts/matchdag.py

    python3 scripts/inkorg.py inkorg/ --utdata .      # lokalt
I molnet körs detta av scripts/moln.py inkorg när du laddar upp filer i inkorg/ på GitHub.
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

LISTLANK = "https://eu-offering-api.kambicdn.com/offering/v2018/ubse/listView/ice_hockey/nhl.json?lang=sv_SE&market=SE"
MATCHLANK = ("https://eu-offering-api.kambicdn.com/offering/v2018/ubse/betoffer/event/{id}.json"
             "?lang=sv_SE&market=SE&includeParticipants=false")
HOPPA = {"LÄS MIG.md", "README.md", ".gitkeep"}
MAX_BYTES = 20_000_000


def las(path: Path) -> tuple[str, dict | None]:
    """('lista' | 'match' | 'okand', innehåll)."""
    try:
        if path.stat().st_size > MAX_BYTES:
            return "okand", None
        d = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, ValueError):
        return "okand", None
    ev = d.get("events") if isinstance(d, dict) else None
    if not isinstance(ev, list) or not ev:
        return "okand", None
    if isinstance(ev[0], dict) and "event" in ev[0]:
        return "lista", d
    if isinstance(d.get("betOffers"), list) and isinstance(ev[0], dict) and "id" in ev[0]:
        return "match", d
    return "okand", None


def matcher_fran_lista(d: dict, now: datetime | None = None) -> list[dict]:
    """Kommande matcher (inom 36 timmar) ur översikten."""
    now = now or datetime.now(timezone.utc)
    ut = []
    for e in d.get("events", []):
        ev = e.get("event") or {}
        try:
            start = datetime.fromisoformat(str(ev.get("start", "")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if not ev.get("id") or not ev.get("homeName") or not ev.get("awayName"):
            continue   # t.ex. vinnarspel på hela säsongen
        if now - timedelta(hours=1) <= start <= now + timedelta(hours=36):
            ut.append(dict(id=int(ev["id"]), home=ev["homeName"], away=ev["awayName"], start=ev["start"]))
    return sorted(ut, key=lambda m: m["start"])


def behandla(inkorg: Path, lage: Path, today: str | None = None) -> dict:
    """Sorterar in filerna i lage/data. Returnerar vad som hittades."""
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    data = lage / "data"
    res = dict(listor=0, matchfiler=[], okanda=[], behandlade=[], datum=today)
    filer = sorted(p for p in inkorg.iterdir() if p.is_file() and p.name not in HOPPA) if inkorg.exists() else []
    for p in filer:
        typ, d = las(p)
        if typ == "lista":
            data.mkdir(parents=True, exist_ok=True)
            (data / "unibet_matcher.json").write_text(json.dumps(
                dict(datum=today, matcher=matcher_fran_lista(d)), ensure_ascii=False, indent=1), encoding="utf-8")
            res["listor"] += 1
        elif typ == "match":
            mal = data / "odds" / today
            mal.mkdir(parents=True, exist_ok=True)
            ut = mal / f"{int(d['events'][0]['id'])}.json"
            shutil.copyfile(p, ut)
            res["matchfiler"].append(ut)
        else:
            res["okanda"].append(p.name)
        res["behandlade"].append(p)
    return res


def dagens_matchfiler(lage: Path, today: str) -> list[Path]:
    return sorted((lage / "data" / "odds" / today).glob("*.json"))


def lag_i_filer(filer: list[Path]) -> set[str]:
    lag = set()
    for f in filer:
        typ, d = las(f)
        if typ == "match":
            e = d["events"][0]
            lag |= {e.get("homeName"), e.get("awayName")}
    return {x for x in lag if x}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inkorg")
    ap.add_argument("--utdata", default=str(ROOT))
    ap.add_argument("--utan-dfo", action="store_true", help="hämta inte DailyFaceoff (då granskas inga spelarspel)")
    a = ap.parse_args(argv)
    lage = Path(a.utdata)
    res = behandla(Path(a.inkorg), lage)
    print(f"Inkorg: {res['listor']} översikter, {len(res['matchfiler'])} matchfiler, {len(res['okanda'])} okända"
          + (f" ({', '.join(res['okanda'])})" if res["okanda"] else "") + ".")
    filer = dagens_matchfiler(lage, res["datum"])
    if not filer:
        return 0
    dfo = []
    if not a.utan_dfo:
        from felodds import dfo_hamta
        kat = lage / "data" / "dailyfaceoff" / res["datum"]
        finns = {p.name for p in kat.glob("*.html")} if kat.exists() else set()
        saknas = [u for u in dfo_hamta.urls(lag_i_filer(filer)) if u[0] not in finns]
        if saknas:   # hämta bara sidor som inte redan hämtats i dag
            dfo_hamta.hamta_urls(saknas, kat)
        dfo = [str(p) for p in sorted(kat.glob("*.html"))] if kat.exists() else []
    import matchdag
    argv2 = [str(f) for f in filer] + ["--utdata", str(lage), "--rollregel", "--ovningsinsats", "100"]
    if dfo:
        argv2 += ["--farska-malvakter", "--dailyfaceoff"] + dfo
    matchdag.main(argv2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
