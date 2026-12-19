"""Manuell rättning av fotbollsspel (användarens beslut 2026-12-19).

apifootball ger ingenting efter provet, så fotbollsspelen väntar ett till tre dygn på football-data. Användaren kan
då själv läsa av statistiken (till exempel på en resultatsida) och skriva in den; Claude lägger värdena i
`kor/manuell_rattning.json` på `main`. Varje molnkörning rättar öppna spel som värdena räcker till och märker dem
`kalla="manuell"`. Spel vars statistik inte skrivits in väntar som förut.

football-data är facit: när dess statistik kommer kontrolleras varje manuellt rättat spel (`fotbollsfiler.avgor`), och
skiljer sig utfallet rättas spelet om och märks `omrattad`. Ändrar aldrig vilka spel som väljs eller reglerna.

Filens form: en lista med {"match": "West Bromwich - Sheffield United", "datum": "2026-12-18",
"sida": "home"|"away"|"total", "stat": "skott"|"sot"|"kort"|"hornor"|"mal"|"raddn", "varde": 17}.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import fotbollsfiler as FF

FIL = Path("kor") / "manuell_rattning.json"
SLUT_MIN = 110


def las(rot: Path) -> list[dict]:
    try:
        d = json.loads((Path(rot) / FIL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in d if isinstance(x, dict)] if isinstance(d, list) else []


def _varde(ben: dict, poster: list[dict]) -> float | None:
    sida = ben.get("sida") or "total"
    dag = str(ben.get("start", ""))[:10]
    for p in poster:
        if (str(p.get("match", "")).strip() == str(ben.get("match", "")).strip() and str(p.get("datum")) == dag
                and p.get("stat") == ben.get("stat") and (p.get("sida") or "total") == sida):
            try:
                return float(p["varde"])
            except (KeyError, TypeError, ValueError):
                return None
    return None


def _utfall(ben: dict, v: float) -> bool:
    over = v > float(ben["linje"])
    return over if ben.get("utfallstyp") in ("OT_OVER", "OT_YES") else not over


def uppdatera_med(rot: Path, lage: Path, nu: datetime | None = None) -> int:
    """Rättar öppna fotbollsspel i `lage/data` med värdena i `rot/kor`. Returnerar antal rättade. Kastar aldrig fel vidare."""
    try:
        return _uppdatera(las(Path(rot)), Path(lage) / "data", nu or datetime.now(timezone.utc))
    except Exception as e:  # noqa: BLE001 - en trasig fil får aldrig stoppa körningen
        print(f"Manuell rättning: {type(e).__name__}")
        return 0


def _slut(ben: dict, nu: datetime) -> bool:
    try:
        return FF._tid(ben["start"]) <= nu - timedelta(minutes=SLUT_MIN)
    except (KeyError, ValueError, TypeError):
        return False


def _uppdatera(poster: list[dict], data: Path, nu: datetime) -> int:
    if not poster:
        return 0
    spel = FF.las_bok(data)
    tid, n = nu.isoformat(timespec="seconds"), 0
    for s in spel:
        if s.get("status", "oppen") != "oppen" or s.get("familj") == "fb_mal_btts":
            continue
        ben = s.get("ben") or [s]
        if not all(_slut(b, nu) for b in ben):
            continue
        lagen = []
        for b in ben:
            if b.get("status") == "ogiltigt":
                continue
            v = _varde(b, poster)
            lagen.append(None if v is None else _utfall(b, v))
            if v is not None and s.get("ben"):
                b["faktiskt"] = v
            elif v is not None:
                s["faktiskt"] = v
        if not lagen or (all(x is not False for x in lagen) and any(x is None for x in lagen)):
            continue
        res = all(lagen)
        odds = float(s.get("odds_eff") or s["odds"])
        s.update(status="vann" if res else "forlorade", kalla="manuell", avgjord=tid,
                 vinst=s["insats"] * (odds - 1) if res else -s["insats"])
        n += 1
    if n:
        FF.spara_bok(data, spel)
    return n
