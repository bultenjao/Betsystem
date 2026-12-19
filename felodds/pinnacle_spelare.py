"""Pinnacles pris på våra NHL-spelartips (användarens beslut 2026-12-19: bara matcher med spelartips, visa och mäta).

För varje NHL-match där ett visat tips (singel eller kombons ben) är ett spelarspel hämtas Pinnacles skott på mål,
poäng och assist (3 anrop per hämtning) två gånger: första gången när matchen börjar inom 8 timmar och igen den sista
timmen före nedsläpp (stängningen). Pinnacles chans utan marginal (proportionellt) sparas på tipset och i filboken
(`p_pinnacle`, `p_pinnacle_slut`), så att vi efteråt ser om tipsen slog Pinnacle. Urvalet ändras inte.

Anropen tas bara när förbrukningen ligger före den raka linjen ned till reserven (`budget.direkt_tillatet`).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

TILLSTAND = "pinnacle_spelare.json"
MARKNADER = ("player_shots_on_goal", "player_points", "player_assists")
FAMILJ = {"player_shots": "player_shots_on_goal", "player_points": "player_points", "player_assists": "player_assists"}
FORSTA_H = 8.0           # första hämtningen när nedsläppet är högst så här många timmar bort
SLUT_MIN = 60            # stängningen: den sista timmen före nedsläpp
MIN_MELLAN = timedelta(minutes=45)


def _tid(x) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def nyckel(x: dict) -> str:
    return f"{str(x.get('match') or '').strip()}|{str(x.get('val') or '').strip()}"


def spelartips(senaste: dict) -> list[dict]:
    """Visade singlar och kombons ben som är spelarspel (skott, poäng, assist)."""
    ut = [x for x in senaste.get("tips") or [] if x.get("familj") in FAMILJ]
    for c in senaste.get("tipskombos") or []:
        ut += [b for b in c.get("ben") or [] if b.get("familj") in FAMILJ]
    sett, unika = set(), []
    for x in ut:
        if nyckel(x) not in sett:
            sett.add(nyckel(x))
            unika.append(x)
    return unika


def behov(state: dict, match: str, start: datetime, nu: datetime) -> str | None:
    """"forsta", "slut" eller None för en match."""
    kvar = start - nu
    if kvar <= timedelta(0) or kvar > timedelta(hours=FORSTA_H):
        return None
    m = (state.get("matcher") or {}).get(match) or {}
    if not m.get("forsta"):
        return "forsta"
    if kvar <= timedelta(minutes=SLUT_MIN) and not m.get("slut"):
        senast = _tid(m.get("forsta"))
        if senast is None or nu - senast >= MIN_MELLAN:
            return "slut"
    return None


def pinnacle_punkt(familj: str, linje: float) -> float:
    """Unibets linje som Pinnacles: skott 1,5 är 1,5; "minst 1 poäng" är över 0,5."""
    linje = float(linje)
    return linje if abs(linje % 1 - 0.5) < 1e-9 else linje - 0.5


def chans(rows: list[dict], tips: dict) -> dict | None:
    """Pinnacles chans utan marginal för tipsets sida, eller None om spelaren eller linjen saknas."""
    from .spelarlogg import match_names
    marknad = FAMILJ.get(tips.get("familj"))
    linje = tips.get("linje", tips.get("marknadslinje"))
    if marknad is None or linje is None:
        return None
    punkt = pinnacle_punkt(tips["familj"], linje)
    r = [x for x in rows if x["market"] == marknad and x.get("point") is not None and abs(float(x["point"]) - punkt) < 1e-9]
    namn = match_names([str(tips.get("deltagare") or "")], sorted({x["description"] for x in r if x.get("description")}))
    pn = namn.get(str(tips.get("deltagare") or ""))
    if not pn:
        return None
    pris = {x["outcome"]: float(x["price"]) for x in r if x.get("description") == pn}
    if not {"Over", "Under"} <= set(pris):
        return None
    po = (1 / pris["Over"]) / (1 / pris["Over"] + 1 / pris["Under"])
    over = tips.get("over") if tips.get("over") is not None else tips.get("utfallstyp") in ("OT_OVER", "OT_YES")
    return dict(p=round(po if over else 1 - po, 4), over=pris["Over"], under=pris["Under"], punkt=punkt, spelare=pn)


def rader(event: dict) -> list[dict]:
    """Pinnacles utfall i ett svar från /events/{id}/odds."""
    ut = []
    for bk in event.get("bookmakers", []):
        if bk.get("key") != "pinnacle":
            continue
        for mk in bk.get("markets", []):
            for o in mk.get("outcomes", []):
                if o.get("price"):
                    ut.append(dict(market=mk["key"], outcome=o.get("name"), description=o.get("description"),
                                   point=o.get("point"), price=float(o["price"])))
    return ut


def _hitta_event(events: list, hemma: str, borta: str, start: datetime) -> str | None:
    for e in events:
        t = _tid(e.get("commence_time"))
        if e.get("home_team") == hemma and e.get("away_team") == borta and t and abs(t - start) <= timedelta(hours=3):
            return e["id"]
    return None


def bokfor(udata: Path, state: dict) -> int:
    """Sparar Pinnacles chans på filbokens spel (singlar och kombons ben). Returnerar antal ändrade spel."""
    p = Path(udata) / "spelbok_mojliga.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    spel = d.get("spel") if isinstance(d, dict) else d
    tips = state.get("tips") or {}
    n = 0

    def satt(x):
        nonlocal n
        t = tips.get(nyckel(x))
        if not t:
            return
        for falt, k in (("p_pinnacle", "forsta"), ("p_pinnacle_slut", "slut")):
            v = (t.get(k) or {}).get("p")
            if v is not None and x.get(falt) != v:
                x[falt] = v
                n += 1
    for x in spel or []:
        if x.get("niva") == "kombo":
            for b in x.get("ben") or []:
                satt(b)
        elif x.get("familj") in FAMILJ:
            satt(x)
    if n:
        p.write_text(json.dumps(d, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    return n


def hamta(lage: Path, root: Path, nu: datetime | None = None) -> dict:
    """Hämtar Pinnacles spelarpris för matcher med spelartips som behöver det. Gör inget utan kandidater."""
    from . import databas as DB
    from . import oddsapi
    from .budget import direkt_tillatet
    nu = nu or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    try:
        state = json.loads((data / TILLSTAND).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state.setdefault("matcher", {})
    state.setdefault("tips", {})
    try:
        senaste = json.loads((data / "senaste_matchdag.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(hamtade=0, skal="ingen analys")
    per_match: dict[str, list] = {}
    for x in spelartips(senaste):
        per_match.setdefault(str(x.get("match") or ""), []).append(x)
    vill = []
    for match, lista in per_match.items():
        start = _tid(lista[0].get("start"))
        steg = behov(state, match, start, nu) if start else None
        if steg:
            vill.append((match, start, steg, lista))
    if not vill:
        return dict(hamtade=0, skal="inget att hämta")
    try:
        key = oddsapi.load_key(root)
    except oddsapi.OddsApiFel:
        return dict(hamtade=0, skal="nyckel saknas")
    con = DB.connect(data / "felodds.db")
    kvar, _ = DB.senaste_hamtning(con)
    try:
        events = oddsapi.events(key)
    except oddsapi.OddsApiFel as e:
        return dict(hamtade=0, skal=f"matchlistan: {e}")
    hamtade = 0
    for match, start, steg, lista in sorted(vill, key=lambda v: v[1]):
        if direkt_tillatet(kvar, nu, len(MARKNADER)) < len(MARKNADER):
            state["senast_skal"] = "anropen sparas till dagens analyser"
            break
        hemma, _, borta = match.partition(" - ")
        eid = _hitta_event(events, hemma, borta, start)
        if not eid:
            state["matcher"].setdefault(match, {})[steg] = nu.isoformat(timespec="seconds")
            state["matcher"][match][f"{steg}_skal"] = "matchen finns inte i tjänsten"
            continue
        try:
            svar, kvot = oddsapi.fetch_event(key, eid, MARKNADER, bookmakers=("pinnacle",))
        except oddsapi.OddsApiFel as e:
            state["senast_skal"] = str(e)
            break
        f = oddsapi.save_raw([svar], kvot, data / "odds_api", "pinnacle_spelare")
        hamtad = json.loads(f.read_text(encoding="utf-8"))["hamtad"]
        DB.save_fetch(con, hamtad, "pinnacle_spelare", kvot, str(f), oddsapi.to_rows([svar], hamtad))
        kvar = kvot.get("kvar", kvar)
        hamtade += 1
        rr = rader(svar)
        state["matcher"].setdefault(match, {})[steg] = hamtad
        for x in lista:
            c = chans(rr, x)
            t = state["tips"].setdefault(nyckel(x), {})
            t[steg] = dict(c, tid=hamtad) if c else dict(p=None, tid=hamtad, skal="spelaren eller linjen saknas hos Pinnacle")
    (data / TILLSTAND).write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    bokfor(data, state)
    return dict(hamtade=hamtade, skal=state.get("senast_skal", ""))


def for_tips(udata: Path, x: dict) -> dict | None:
    """Pinnacles senaste chans för ett tips (för visningen): {"p", "slut"} eller None."""
    try:
        state = json.loads((Path(udata) / TILLSTAND).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    t = (state.get("tips") or {}).get(nyckel(x)) or {}
    p = (t.get("slut") or {}).get("p")
    p = p if p is not None else (t.get("forsta") or {}).get("p")
    return None if p is None else dict(p=p, slut=(t.get("slut") or {}).get("p") is not None)
