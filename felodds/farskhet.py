"""Står någon datakälla still? (2026-12-17, användarens krav: "allt sånt som finns måste rättas".)

MoneyPucks spelarfil, lagstatistiken och målvaktsstarterna stod still i två veckor utan att det syntes, eftersom
kontrollerna såg på när filerna hämtades, inte vad de innehöll. Här jämförs innehållet: senaste matchdatum i varje
källa mot senaste färdigspelade NHL-match. En källa som ligger mer än en dag efter räknas som efter.
Resultatet skrivs i data/farskhet.json vid varje molnkörning och visas under Teknik.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

TOLERANS_DAGAR = 1


def _las(f: Path):
    try:
        return json.loads(Path(f).read_text())
    except (OSError, ValueError):
        return None


def _datum(v) -> str | None:
    s = str(v or "").replace("-", "")[:8]
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 and s.isdigit() else None


def kallor(raw: Path) -> dict[str, str | None]:
    """{källa: senaste matchdatum i innehållet} för NHL-underlaget i data/raw."""
    raw = Path(raw)
    ut: dict[str, str | None] = {}
    g = sorted(raw.glob("nhl_games_2*.json"))
    rows = _las(g[-1]) if g else None
    ut["NHL-resultat"] = max((str(r.get("gameDate")) for r in rows or [] if r.get("gameStateId") in (6, 7)),
                             default=None)
    for namn, mons in (("Lagstatistik per match", "nhl_team_games_*.json"),
                       ("Målvaktsstarter", "nhl_goalie_starts_*.json")):
        f = sorted(raw.glob(mons))
        d = _las(f[-1]) if f else None
        ut[namn] = max((_datum(r.get("gameDate")) or "" for r in d or []), default=None) or None
    spel = []
    for f in sorted((raw / "moneypuck").glob("skaters_*.zip"))[-1:]:
        try:
            import pandas as pd
            spel.append(_datum(pd.read_csv(f, usecols=["gameDate"])["gameDate"].max()))
        except Exception:
            pass
    for f in sorted(raw.glob("nhl_loggar_*.json"))[-1:]:
        m = (_las(f) or {}).get("matcher") or {}
        spel.append(max((v.get("datum") for v in m.values()), default=None))
    ut["Spelarloggar (skott, poäng)"] = max((x for x in spel if x), default=None)
    return ut


def kontroll(raw: Path, idag: date | None = None) -> dict:
    """{"kallor": {...}, "efter": [källor som ligger mer än en dag efter NHL-resultaten]}."""
    k = kallor(raw)
    ref = k.get("NHL-resultat")
    efter = []
    if ref:
        r = date.fromisoformat(ref)
        for namn, d in k.items():
            if namn == "NHL-resultat":
                continue
            if not d or (r - date.fromisoformat(d)).days > TOLERANS_DAGAR:
                efter.append(namn)
    return {"kallor": k, "efter": efter, "kontrollerad": (idag or date.today()).isoformat()}
