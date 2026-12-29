"""Kommande matcher att ladda upp Unibets filer för (plan avsnitt 50). Bara visning.

Listan hämtas från The Odds API:s lista över kommande matcher, som inte kostar några anrop ur kvoten (kontrollerat
2026-11-30: kostnaden var 0). NHL och fotbollens sex ligor. Vilka matcher som redan är uppladdade avgörs av filerna i
data/odds/ (NHL) och data/odds_fotboll/ (fotboll): samma två lag samma dag. Ingenting hämtas från spelbolagen.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import fotbollsmodell as M

FIL = "kommande.json"
BEHALL_STARTADE_H = 9   # timmar en startad fotbollsmatch står kvar på fliken Matcher
NHL = "icehockey_nhl"
FOTBOLL = {"E0": ("soccer_epl", "Premier League"), "E1": ("soccer_efl_champ", "Championship"),
           "SP1": ("soccer_spain_la_liga", "La Liga"), "F1": ("soccer_france_ligue_one", "Ligue 1"),
           "D1": ("soccer_germany_bundesliga", "Bundesliga")}       # Serie A borttagen 2026-12-19 (användarens beslut)
HORISONT_H = 36             # så långt fram visas matcherna
PAUS_H = 2                  # listan hämtas högst så här ofta (den är gratis, men körningen ska gå fort)


def _tid(x) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _namn(x: str) -> set[str]:
    """Lagnamnet som en mängd ord, efter alias (Unibet och The Odds API skriver ibland olika)."""
    return set(M._norm(M.ALIAS.get(str(x).strip(), str(x).strip())).split())


def samma_lag(a: str, b: str) -> bool:
    """Samma fotbollslag? Kända lag jämförs på lagmärkets nyckel, så att Unibets "Nottingham" är "Nottingham Forest" men
    "Manchester City" inte är "Manchester United" (2026-12-27: Manchester United–Nottingham stod som saknad)."""
    from .lagmarken import _nyckel
    ka, kb = _nyckel(str(a or "")), _nyckel(str(b or ""))
    if "|" in ka and "|" in kb:
        return ka == kb
    na, nb = _namn(a), _namn(b)
    return bool(na and nb) and (na == nb or na <= nb or nb <= na)


def samma_nhl_lag(a: str, b: str) -> bool:
    """NHL: jämför lagens förkortningar (Unibet skriver t.ex. "NY Rangers", The Odds API "New York Rangers")."""
    from .avgorande import FULLNAME_TO_ABBR
    fa, fb = FULLNAME_TO_ABBR.get(str(a).strip()), FULLNAME_TO_ABBR.get(str(b).strip())
    return fa == fb if fa and fb else samma_lag(a, b)


def hamta(key: str, now: datetime, events=None) -> dict:
    """{tid, nhl: [...], fotboll: {liga: [...]}} med matcher inom HORISONT_H timmar. En liga som inte svarar hoppas över."""
    if events is None:
        from .oddsapi import events
    slut = now + timedelta(hours=HORISONT_H)

    nasta = []        # fotbollens närmaste avspark, även bortom HORISONT_H (raden "Nästa matchdag", 2026-12-15)

    def lista(sport):
        ut = []
        for e in events(key, sport) or []:
            t = _tid(e.get("commence_time"))
            if t is not None and t > now and sport != NHL:
                nasta.append(t)
            if t is not None and now < t <= slut and e.get("home_team") and e.get("away_team"):
                ut.append(dict(home=str(e["home_team"]), away=str(e["away_team"]), start=t.isoformat().replace("+00:00", "Z")))
        return sorted(ut, key=lambda m: m["start"])
    ut = dict(tid=now.isoformat(timespec="minutes"), nhl=[], fotboll={})
    for namn, sport in [("nhl", NHL)] + [(k, s) for k, (s, _) in FOTBOLL.items()]:
        try:
            matcher = lista(sport)
        except Exception as e:          # en liga som inte svarar får aldrig stoppa de andra
            print(f"Kommande matcher, {sport}: {type(e).__name__}")
            continue
        if namn == "nhl":
            ut["nhl"] = matcher
        elif matcher:
            ut["fotboll"][namn] = matcher
    if nasta:
        ut["fotboll_nasta"] = min(nasta).isoformat().replace("+00:00", "Z")
    return ut


def startade(gammal: dict, ny: dict, now: datetime) -> dict:
    """Fotbollsmatcher som har startat de senaste BEHALL_STARTADE_H timmarna och därför saknas i den nya listan.

    The Odds API listar bara matcher som inte har börjat, så utan det här försvann en match från fliken Matcher vid
    första ombyggnaden efter avspark (Serie A 2026-12-07). Används bara av fliken Matcher, aldrig för uppladdning.
    """
    ut: dict = {}
    for d in (gammal.get("fotboll") or {}, gammal.get("fotboll_startade") or {}):
        for liga, lista in d.items():
            for m in lista or []:
                t = _tid(m.get("start"))
                if t is None or not (now - timedelta(hours=BEHALL_STARTADE_H) < t <= now):
                    continue
                if any(x["home"] == m["home"] and x["start"] == m["start"] for x in (ny.get("fotboll") or {}).get(liga, []) + ut.get(liga, [])):
                    continue
                ut.setdefault(liga, []).append(dict(home=m["home"], away=m["away"], start=m["start"]))
    return ut


def uppdatera(lage: Path, now: datetime | None = None, events=None, key: str | None = None) -> bool:
    """Hämtar listan om den är äldre än PAUS_H timmar. True om matcherna ändrades (sidan behöver byggas om)."""
    now = now or datetime.now(timezone.utc)
    key = key if key is not None else os.environ.get("ODDS_API_KEY", "").strip()
    data = Path(lage) / "data"
    try:
        gammal = json.loads((data / FIL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gammal = {}
    t = _tid(gammal.get("tid"))
    if not key or (t is not None and now - t < timedelta(hours=PAUS_H)):
        return False
    ny = hamta(key, now, events)
    ny["fotboll_startade"] = startade(gammal, ny, now)
    data.mkdir(parents=True, exist_ok=True)
    (data / FIL).write_text(json.dumps(ny, ensure_ascii=False, indent=1), encoding="utf-8")
    nyckel = lambda d: sorted((m["home"], m["away"], m["start"]) for m in d.get("nhl", []) + [   # noqa: E731
        x for v in (d.get("fotboll") or {}).values() for x in v])
    return nyckel(ny) != nyckel(gammal)


def _har_skott(d: dict) -> bool:
    """Har filen Unibets marknader för skott på mål? Tidigt på dagen finns bara mål, handikapp och vinnare."""
    return any("skott på mål" in str(((o or {}).get("criterion") or {}).get("label", "")).lower()
               for o in d.get("betOffers") or [])


def uppladdade(mapp: Path, krav_skott: bool = False) -> list[tuple[str, str, datetime]]:
    """(hemmalag, bortalag, start) för varje uppladdad Unibet-fil i mappen (en undermapp per dag).

    krav_skott=True (NHL): bara filer med skott på mål. En fil sparad innan Unibet lagt ut skott- och spelarlinjerna
    ger inga tips, så matchen ska laddas upp igen (användaren 2026-12-13: "Allt är inne" fast filerna saknade dem).
    """
    ut = []
    if not Path(mapp).exists():
        return ut
    for f in sorted(Path(mapp).glob("20*/*.json"))[-400:]:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            e = (d.get("events") or [{}])[0]
        except (OSError, ValueError, AttributeError, IndexError):
            continue
        if krav_skott and not _har_skott(d):
            continue
        t = _tid(e.get("start"))
        if e.get("homeName") and e.get("awayName") and t is not None:
            ut.append((str(e["homeName"]).strip(), str(e["awayName"]).strip(), t, f.parent.name))
    return ut


def svensk_dag(t: datetime) -> str:
    """Datumet i svensk tid (ÅÅÅÅ-MM-DD)."""
    from zoneinfo import ZoneInfo
    return t.astimezone(ZoneInfo("Europe/Stockholm")).strftime("%Y-%m-%d")


def pa_matchdagen(start, sport: str, now: datetime | None = None) -> bool:
    """Granskas matchen idag? Samma regel som scripts/unibet_hamta.py: fotboll samma svenska datum, NHL kvällen och
    natten som hör till dagens svenska datum (speldagen byter kl. 10 UTC). Användaren 2026-12-29."""
    t, idag = _tid(start), svensk_dag(now or datetime.now(timezone.utc))
    if t is None:
        return False
    return (t.astimezone(timezone.utc) - timedelta(hours=10)).strftime("%Y-%m-%d") <= idag if sport == "nhl" else svensk_dag(t) == idag


def granskade_fotboll(udata: Path) -> list[tuple[str, str, datetime, str]]:
    """Matcher i den senaste fotbollsgranskningen (fotboll_marknad.json), med granskningens svenska datum.

    En match som granskats på sin matchdag är inne även om filen ligger i en mapp med annat datum (filer från före
    2026-12-13 har mappar i UTC, så en uppladdning strax efter midnatt hamnade under gårdagen).
    """
    try:
        d = json.loads((Path(udata) / "fotboll_marknad.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    g = _tid(d.get("tid"))
    if g is None:
        return []
    ut = []
    for m in d.get("matcher") or []:
        t, delar = _tid(m.get("start")), str(m.get("match") or "").split(" - ")
        if t is not None and len(delar) == 2:
            ut.append((delar[0].strip(), delar[1].strip(), t, svensk_dag(g)))
    return ut


def ar_inne(m: dict, filer: list, lika=samma_lag, matchdag: bool = False) -> bool:
    """Är matchen uppladdad? Samma två lag och start inom en dag.

    matchdag=True (fotboll): filen ska ha laddats upp på matchdagen i svensk tid (mappen har uppladdningens svenska
    datum), eftersom en match bara granskas på sin matchdag (användaren 2026-12-12).
    """
    t = _tid(m.get("start"))
    return t is not None and any(abs((s - t).total_seconds()) <= 86400 and lika(x[0], m["home"]) and lika(x[1], m["away"])
                                 and (not matchdag or len(x) < 4 or x[3] == svensk_dag(t))
                                 for x in filer for s in [x[2]])


def las(udata: Path) -> dict:
    """Listan med fältet inne satt på varje match. Tom dict om listan saknas."""
    try:
        d = json.loads((Path(udata) / FIL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    nhl_filer, fot_filer = uppladdade(Path(udata) / "odds"), uppladdade(Path(udata) / "odds_fotboll")
    nhl_skott = uppladdade(Path(udata) / "odds", krav_skott=True)
    d["nhl"] = [dict(m, inne=(inne := ar_inne(m, nhl_skott, samma_nhl_lag)),
                     tidig=not inne and ar_inne(m, nhl_filer, samma_nhl_lag)) for m in d.get("nhl") or []]
    granskade = granskade_fotboll(udata)
    for del_ in ("fotboll", "fotboll_startade"):     # en äldre lista kan ha ligor som inte längre används
        if isinstance(d.get(del_), dict):
            d[del_] = {k: v for k, v in d[del_].items() if k in FOTBOLL}
    # fotboll granskas bara på matchdagen, så filen ska vara från den dagen (användaren 2026-12-29)
    d["fotboll"] = {k: [dict(m, inne=ar_inne(m, fot_filer, matchdag=True) or ar_inne(m, granskade, matchdag=True))
                        for m in v] for k, v in (d.get("fotboll") or {}).items()}
    return d
