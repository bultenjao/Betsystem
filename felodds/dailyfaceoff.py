"""Läser sidor från DailyFaceoff: sparade i webbläsaren eller hämtade av felodds.dfo_hamta.

Sedan 2026-11-28 hämtas sidorna automatiskt två gånger per dag (användarens beslut; robots.txt tillåter dem,
villkoren har inte gått att hitta). Sparade sidor fungerar som förut.

Två sidtyper känns igen automatiskt:
- dailyfaceoff.com/starting-goalies            -> startmålvakter med status (Confirmed / Likely / okänd)
- dailyfaceoff.com/teams/<lag>/line-combinations -> kedjor, backpar, PP1/PP2, boxplay och skadelista

Data: DailyFaceoff.com (läst manuellt för privat bruk).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .livemodel import FULLNAME_TO_ABBR

_NEXT = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
UT = {"out", "ir", "ltir", "suspended"}      # spelar inte
OSAKER = {"dtd", "gtd"}                       # osäker till matchstart


def page_props(path: str | Path) -> dict:
    text = Path(path).read_text(encoding="utf-8", errors="ignore")
    m = _NEXT.search(text)
    if not m:
        raise ValueError(f"{Path(path).name}: hittar ingen sidinformation (__NEXT_DATA__). Spara sidan som "
                         "'Webbsida, endast HTML' eller 'Webbsida, fullständig'.")
    return json.loads(m.group(1))["props"]["pageProps"]


def _abbr(name: str | None) -> str | None:
    return FULLNAME_TO_ABBR.get(name or "", None)


@dataclass
class Uppstallning:
    malvakter: dict = field(default_factory=dict)   # lag -> {namn, status, datum, nyhet}
    lag: dict = field(default_factory=dict)         # lag -> {kalla, uppdaterad, spelare: {namn: {...}}}
    filer: list = field(default_factory=list)

    def starter(self, team: str) -> dict | None:
        return self.malvakter.get(team)

    def spelare(self, team: str) -> dict:
        return self.lag.get(team, {}).get("spelare", {})

    def har_lag(self, team: str) -> bool:
        return team in self.lag

    def roll(self, team: str, namn: str) -> str:
        p = self.spelare(team).get(namn)
        if not p:
            return ""
        delar = []
        if p.get("kedja"):
            delar.append(p["kedja"])
        if p.get("pp"):
            delar.append(p["pp"].upper())
        if p.get("status") in OSAKER:
            delar.append("osäker till matchstart")
        return ", ".join(delar)


def parse_starting_goalies(pp: dict) -> dict:
    out = {}
    for g in pp.get("data", []):
        for side in ("home", "away"):
            team = _abbr(g.get(f"{side}TeamName"))
            name = g.get(f"{side}GoalieName")
            if not team or not name:
                continue
            out[team] = dict(namn=name, status=(g.get(f"{side}NewsStrengthName") or "okänd"),
                             datum=g.get("dateGmt") or pp.get("date"), nyhet=g.get(f"{side}NewsDetails") or "")
    return out


def parse_line_combinations(pp: dict) -> tuple[str | None, dict]:
    c = pp.get("combinations") or {}
    team = _abbr(c.get("teamName"))
    spelare = {}
    for p in c.get("players", []):
        name = p.get("name")
        if not name:
            continue
        d = spelare.setdefault(name, dict(position=p.get("positionIdentifier"), kedja=None, pp=None, pk=None,
                                          status=None, malvakt=False))
        cat, grp = p.get("categoryIdentifier"), p.get("groupIdentifier") or ""
        if cat == "ev" and grp.startswith("f"):
            d["kedja"] = f"kedja {grp[1:]}"
        elif cat == "ev" and grp.startswith("d"):
            d["kedja"] = f"backpar {grp[1:]}"
        elif cat == "ev" and grp == "g":
            d["malvakt"] = True
        elif cat == "pp":
            d["pp"] = grp
        elif cat == "pk":
            d["pk"] = grp
        status = (p.get("injuryStatus") or "").lower() or None
        if p.get("gameTimeDecision"):
            status = status or "gtd"
        if cat == "oi" and not status:
            status = "out"
        if status:
            d["status"] = status
    return team, dict(kalla=c.get("sourceName") or "", uppdaterad=c.get("updatedAt") or "", spelare=spelare,
                      linjer=_linjer(c.get("players", []), spelare))


POS_ORDNING = {"lw": 0, "c": 1, "rw": 2, "ld": 0, "rd": 1}


def _linjer(players: list, spelare: dict) -> dict:
    """Kedjorna i ordning för startuppställningen (2026-12-07): f1–f4 (LW, C, RW), d1–d3 (LD, RD), målvakterna och
    PP1/PP2 (fem spelare, var och en märkt F eller D efter sin plats i fem mot fem)."""
    ut: dict = {}
    for p in players:
        name, cat, grp = p.get("name"), p.get("categoryIdentifier"), p.get("groupIdentifier") or ""
        if not name or cat not in ("ev", "pp"):
            continue
        pos = str(p.get("positionIdentifier") or "")
        rad = dict(namn=name, nr=p.get("jerseyNumber"), pos=pos)
        if cat == "pp":
            kedja = (spelare.get(name) or {}).get("kedja") or ""
            rad["roll"] = "D" if kedja.startswith("backpar") else "F"
        ut.setdefault(grp, []).append(rad)
    for grp, rader in ut.items():
        rader.sort(key=lambda r: (POS_ORDNING.get(r["pos"], 9), r["pos"]))
    return ut


def read_files(paths) -> Uppstallning:
    u = Uppstallning()
    for path in paths:
        try:
            pp = page_props(path)
        except (ValueError, KeyError, json.JSONDecodeError) as e:   # en trasig sida stoppar inte resten
            print(f"DailyFaceoff: {Path(path).name} hoppas över ({e}).")
            continue
        if "combinations" in pp:
            team, info = parse_line_combinations(pp)
            if team:
                u.lag[team] = info
        elif isinstance(pp.get("data"), list) and pp["data"] and "homeGoalieName" in pp["data"][0]:
            u.malvakter.update(parse_starting_goalies(pp))
        else:
            print(f"DailyFaceoff: {Path(path).name} känns inte igen (varken startmålvakter eller kedjor).")
            continue
        u.filer.append(str(path))
    return u


def spelar_ej(u: Uppstallning, team: str, namn: str) -> str | None:
    """Skäl att inte granska spelaren, eller None. Kräver att lagets kedjesida finns."""
    if not u.har_lag(team):
        return None
    p = u.spelare(team).get(namn)
    if p is None:
        return "inte med i DailyFaceoffs uppställning"
    if p.get("status") in UT:
        return f"skadad/borta ({p['status']})"
    if not p.get("kedja") and not p.get("malvakt"):
        return "utanför uppställningen"
    return None


def malvakts_indata(rows: list[dict], team: str, namn: str) -> list | None:
    """[räddnings-% för startern, antal matcher, lagets räddnings-%] för säsongen, ur NHL:s målvaktsdata
    (data/raw/nhl_goalie_starts_<säsong>.json). Samma format som --malvakter. None om startern saknas."""
    from .spelarlogg import match_names
    lag = [r for r in rows if r.get("teamAbbrev") == team and r.get("shotsAgainst")]
    if not lag:
        return None
    m = match_names([namn], sorted({r["goalieFullName"] for r in lag}))
    if namn not in m:
        return None
    egna = [r for r in lag if r["goalieFullName"] == m[namn]]
    sa, ga = sum(r["shotsAgainst"] for r in egna), sum(r["goalsAgainst"] for r in egna)
    tsa, tga = sum(r["shotsAgainst"] for r in lag), sum(r["goalsAgainst"] for r in lag)
    return [1 - ga / sa, len(egna), 1 - tga / tsa]


OFFENSIVA_KEDJOR = ("kedja 1", "kedja 2", "backpar 1")
OVER_TYPER = ("OT_OVER", "OT_YES")


def offensiv_roll(u: "Uppstallning", team: str, namn: str) -> bool | None:
    """True om spelaren står i powerplay, kedja 1–2 eller första backparet. None om laget/spelaren saknas."""
    if u is None or not u.har_lag(team):
        return None
    p = u.spelare(team).get(namn)
    if not p:
        return None
    return bool(p.get("pp")) or p.get("kedja") in OFFENSIVA_KEDJOR


def rollregel(familj: str, utfallstyp: str, offensiv: bool | None) -> str | None:
    """Skäl till att ett spelarspel inte granskas enligt rollregeln (avsnitt 18), annars None."""
    if not str(familj).startswith("player"):
        return None
    if offensiv is None:
        return "roll okänd (saknas hos DailyFaceoff)"
    under = utfallstyp in ("OT_UNDER", "OT_NO")   # "nej" (t.ex. gör inte mål) är ett under-spel
    if under and offensiv:
        return "under-spel på spelare med offensiv roll"
    if not under and not offensiv:
        return "över-spel på spelare utan offensiv roll"
    return None


def _tid(x):
    from datetime import datetime, timezone
    d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def galler_match(st: dict | None, start, timmar: float = 6) -> bool:
    """True om målvaktsbeskedet gäller matchen som startar `start` (beskedets matchtid ligger inom `timmar`).

    DailyFaceoffs sida kan visa gårdagens matcher, och ett lag kan spela två dagar i rad. Saknas matchtid i
    beskedet (äldre sparade sidor) godtas det; saknas matchens starttid godtas det inte.
    """
    if not st:
        return False
    if not st.get("datum"):
        return True
    if not start:
        return False
    try:
        return abs((_tid(st["datum"]) - _tid(start)).total_seconds()) <= timmar * 3600
    except (ValueError, TypeError):
        return False
