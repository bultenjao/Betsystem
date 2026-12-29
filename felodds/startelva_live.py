"""Startelvan som information bredvid fotbollens singlar (plan avsnitt 44).

Hämtas från apifootball.com när en singels match börjar inom två timmar. Ändrar aldrig vilka spel som väljs och
aldrig modellens sannolikhet: raden är ett underlag för användarens eget beslut. Nyckeln (APIFOOTBALL_KEY) ligger i
adressen och får aldrig skrivas ut eller sparas.

Källan har elvan först 25–30 minuter före avspark (två avläsningar 2026-11-30), medan klubbarna släpper den ungefär en
timme före. Därför hämtas lagets ordinarie spelare en gång i förväg (FORVAG_H) och visas på kortet ("Brukar starta: …"),
så att användaren själv kan jämföra med elvan där han ser den först.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import fotbollsmodell as M
from . import januari as JAN

LIGOR = {"E1": ("England", "championship"), "SP1": ("Spain", "la liga"), "F1": ("France", "ligue 1"),
         "E0": ("England", "premier league"), "I1": ("Italy", "serie a"), "D1": ("Germany", "bundesliga")}
FIL = "fotboll_startelva.json"
LIGAFIL = "fotboll_startelva_ligor.json"
FONSTER_MIN = 120           # kontrollera matcher som börjar inom så många minuter
FORVAG_H = 36               # så långt före avspark hämtas lagets ordinarie spelare (en gång per spel)
SENASTE = 8                 # lagets senaste ligamatcher med känd startelva
MIN_MATCHER = 4
ORDINARIE_ANDEL = 0.6       # ordinarie = startat i minst så stor andel av de senaste matcherna
OSAKER_ANDEL = 0.7          # färre än så stor andel av de ordinarie i startelvan: osäker


def _tid(x) -> datetime:
    d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _nara(datum, dag: str) -> bool:
    try:
        return abs((datetime.fromisoformat(str(datum)[:10]) - datetime.fromisoformat(dag)).days) <= 1
    except ValueError:
        return False


def _elva(e: dict, sida: str) -> list[tuple[str, str]]:
    lu = (e.get("lineup") or {}).get(sida) or {}
    return [(str(p.get("player_key")), str(p.get("lineup_player") or "")) for p in lu.get("starting_lineups") or []
            if p.get("player_key")]


def _samma_lag(a: str, *kandidater: str) -> bool:
    from .lagmarken import _nyckel      # kända lag jämförs på sin nyckel (2026-12-08): "West Brom" = "West Bromwich
    ka = _nyckel(a or "")               # Albion", men "Manchester City" är inte "Manchester United"
    na = M._norm(a)
    for b in kandidater:
        kb = _nyckel(b or "")
        if "|" in ka and "|" in kb:
            if ka == kb:
                return True
            continue
        nb = M._norm(b or "")
        if na and nb and (na == nb or na in nb.split() or nb in na.split() or na.startswith(nb + " ") or nb.startswith(na + " ")):
            return True
    return False


def ordinarie(events: list, lag_id: str, fore: str) -> dict[str, str]:
    """{spelar-id: namn} för dem som startat i minst ORDINARIE_ANDEL av lagets SENASTE matcher före datumet `fore`."""
    elvor = []
    for e in sorted((e for e in events if isinstance(e, dict)), key=lambda e: str(e.get("match_date")), reverse=True):
        if str(e.get("match_date")) >= fore:
            continue
        sida = "home" if str(e.get("match_hometeam_id")) == lag_id else "away" if str(e.get("match_awayteam_id")) == lag_id else None
        if sida and len(_elva(e, sida)) == 11:
            elvor.append(_elva(e, sida))
        if len(elvor) >= SENASTE:
            break
    if len(elvor) < MIN_MATCHER:
        return {}
    antal, namn = Counter(k for elva in elvor for k, _ in elva), {k: n for elva in elvor for k, n in elva}
    return {k: namn[k] for k, n in antal.items() if n / len(elvor) >= ORDINARIE_ANDEL}


def lagstatus(events: list, dagens: dict, sida: str) -> dict:
    """Läget för ett lag i dagens match: är elvan ute, hur många ordinarie startar, vilka saknas."""
    lag_id = str(dagens.get(f"match_{'home' if sida == 'home' else 'away'}team_id"))
    lag = str(dagens.get(f"match_{'home' if sida == 'home' else 'away'}team_name") or "")
    elva = _elva(dagens, sida)
    ord_ = ordinarie(events, lag_id, str(dagens.get("match_date")))
    if len(elva) != 11:
        return dict(lag=lag, ute=False, brukar=sorted(ord_.values()))
    if not ord_:
        return dict(lag=lag, ute=True, ordinarie=0, startar=0, saknas=[])
    startar = {k for k, _ in elva}
    saknas = sorted(n for k, n in ord_.items() if k not in startar)
    return dict(lag=lag, ute=True, ordinarie=len(ord_), startar=len(ord_) - len(saknas), saknas=saknas)


def text(st: dict | None) -> str:
    """Raden som visas bredvid singeln."""
    if not st:
        return ""
    if st.get("fel"):
        return f"Startelva: {st['fel']}"
    delar = []
    for lag in st.get("lag", []):
        if not lag.get("ute"):
            brukar = f". Brukar starta: {', '.join(lag['brukar'])}" if lag.get("brukar") else ""
            delar.append(f"{lag.get('lag')}: startelvan inte ute än{brukar}")
        elif not lag.get("ordinarie"):
            delar.append(f"{lag.get('lag')}: startelvan är ute, men för få tidigare matcher att jämföra med")
        else:
            n, k = int(lag["ordinarie"]), int(lag["startar"])
            saknas = f" (saknas: {', '.join(lag['saknas'][:5])})" if lag.get("saknas") else ""
            if k / n < OSAKER_ANDEL:
                delar.append(f"Osäker: bara {k} av {n} ordinarie startar för {lag.get('lag')}{saknas}")
            else:
                delar.append(f"Startelva {lag.get('lag')}: {k} av {n} ordinarie startar{saknas}")
    return " · ".join(delar)


def spela_inte(st: dict | None, sida: str | None = None) -> bool:
    """Elvan är ute och färre än OSAKER_ANDEL av de ordinarie startar i laget spelet gäller (plan avsnitt 69)."""
    lag = list((st or {}).get("lag") or [])
    if len(lag) == 2 and sida in ("home", "away"):
        lag = [lag[0 if sida == "home" else 1]]
    return any(x.get("ute") and x.get("ordinarie") and x["startar"] / x["ordinarie"] < OSAKER_ANDEL for x in lag)


def status_for(x: dict, elvor: dict) -> dict | None:
    """Startelvans läge för ett spel eller ett kombonben: spelets eget svar, annars matchens (samma lag och avspark)."""
    if x.get("id") in elvor:
        return elvor[x["id"]]
    hemma, _, borta = str(x.get("match") or "").partition(" - ")
    for st in elvor.values():
        try:
            nara = abs((_tid(st["start"]) - _tid(x["start"])).total_seconds()) < 3 * 3600
        except (KeyError, TypeError, ValueError):
            continue
        if nara and len(st.get("lag") or []) == 2 and _samma_lag(str(st.get("hemma")), hemma) and _samma_lag(str(st.get("borta")), borta):
            return st
    return None


def stopp(x: dict, elvor: dict) -> bool:
    """True när spelet (eller något av kombons ben) ska märkas "Spela inte". Från januari."""
    if not JAN.PA:
        return False
    return any(spela_inte(status_for(b, elvor), b.get("sida")) for b in x.get("ben") or [x])


def mark_bok(data: Path, now: datetime | None = None) -> int:
    """Märker öppna visade spel i fotbollsboken med elva_stopp före avspark, för redovisningen. Antal ändrade."""
    from . import fotbollsfiler as FF
    now = now or datetime.now(timezone.utc)
    if not JAN.PA:
        return 0
    elvor, spel, n = las(data), FF.las_bok(data), 0
    for x in spel:
        if x.get("status") != "oppen" or not (x.get("tips") or x.get("niva") == "kombo"):
            continue
        try:
            if any(_tid(b["start"]) <= now for b in x.get("ben") or [x]) or x.get("elva_stopp") == stopp(x, elvor):
                continue
        except (KeyError, TypeError, ValueError):
            continue
        if x.get("elva_stopp") is None and not stopp(x, elvor):
            continue
        x["elva_stopp"] = stopp(x, elvor)
        n += 1
    if n:
        FF.spara_bok(data, spel)
    return n


def _liga_id(data: Path, liga: str, nyckel: str, anropa) -> str | None:
    """Ligans id hos apifootball.com (sparas, så att listan bara hämtas en gång)."""
    try:
        kanda = json.loads((data / LIGAFIL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kanda = {}
    if liga not in kanda:
        alla = anropa(nyckel, action="get_leagues")
        if not isinstance(alla, list):
            return None
        for kod, (land, namn) in LIGOR.items():
            traff = [x for x in alla if x.get("country_name") == land and str(x.get("league_name", "")).lower() == namn]
            kanda[kod] = str(traff[0]["league_id"]) if traff else ""
        (data / LIGAFIL).write_text(json.dumps(kanda), encoding="utf-8")
    return kanda.get(liga) or None


def uppdatera(lage: Path, now: datetime | None = None, anropa=None, nyckel: str | None = None) -> bool:
    """Hämtar startelvor för singlar vars match börjar snart. True om filen ändrades. Kastar aldrig fel vidare."""
    now = now or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    try:
        tips = json.loads((data / "fotboll_marknad.json").read_text(encoding="utf-8")).get("tips") or []
    except (OSError, ValueError):
        return False
    try:
        gammal = json.loads((data / FIL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gammal = {}

    def lagen(t) -> list:
        return ((gammal.get("spel") or {}).get(t.get("id")) or {}).get("lag", [])

    def har_ordinarie(t) -> bool:      # de ordinarie är redan hämtade för spelet: inget nytt anrop förrän matchen är nära
        return any("brukar" in lag or lag.get("ute") for lag in lagen(t))
    tips = [t for t in tips if t.get("start") and t.get("id")]
    # alla kommande matcher på fliken Matcher, inte bara tipsmatcherna (2026-12-08, användaren: "varför är inte allt
    # uppdaterat"). Samma ligasvar ger alla lagen, så det kostar bara ett anrop per liga och körning när något väntar.
    tips = tips + [t for t in kommande_matcher(data) if not any(
        x.get("liga") == t["liga"] and x.get("sida") not in ("home", "away") and _samma_lag(str(x.get("home") or x.get("match", "").split(" - ")[0]), t["home"])
        and abs((_tid(x["start"]) - _tid(t["start"])).total_seconds()) < 3 * 3600 for x in tips)]
    from .apifootball_ligor import har as api_har      # bara ligor som apifootball ger oss (2026-12-14)
    aktuella = [t for t in tips if api_har(t.get("liga")) and timedelta(0) < _tid(t["start"]) - now <= timedelta(minutes=FONSTER_MIN)
                or (api_har(t.get("liga")) and timedelta(minutes=FONSTER_MIN) < _tid(t["start"]) - now <= timedelta(hours=FORVAG_H)
                    and not har_ordinarie(t))]
    if not aktuella:
        return _rensa(data, gammal, tips, now)
    nyckel = nyckel if nyckel is not None else os.environ.get("APIFOOTBALL_KEY", "").strip()
    if not nyckel:
        return False
    if anropa is None:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from apifootball_com_test import anropa
    ut, per_liga, matcher = dict(tid=now.isoformat(timespec="minutes"), spel={}), {}, {}
    till = max(_tid(t["start"]) for t in aktuella).strftime("%Y-%m-%d")      # matchen kan ligga efter midnatt eller i morgon
    for t in aktuella:
        liga = t.get("liga")
        if liga not in per_liga:
            lid = _liga_id(data, liga, nyckel, anropa)
            sasongsstart = f"{now.year if now.month >= 7 else now.year - 1}-07-01"
            ev = anropa(nyckel, action="get_events", league_id=lid, **{"from": sasongsstart, "to": max(till, now.strftime("%Y-%m-%d"))}) \
                if lid else None
            per_liga[liga] = ev if isinstance(ev, list) else None
        ev = per_liga[liga]
        if ev is None:
            ut["spel"][t["id"]] = dict(fel="källan har inte ligan eller svarade inte")
            continue
        hemma, borta = (str(t.get("match", "")).split(" - ") + ["", ""])[:2]
        dag = _tid(t["start"]).strftime("%Y-%m-%d")
        dagens = [e for e in ev if isinstance(e, dict) and _nara(e.get("match_date"), dag)
                  and _samma_lag(str(e.get("match_hometeam_name")), hemma, t.get("home"))
                  and _samma_lag(str(e.get("match_awayteam_name")), borta, t.get("away"))]
        if not dagens:
            ut["spel"][t["id"]] = dict(fel="matchen hittades inte hos källan")
            continue
        sidor = [t["sida"]] if t.get("sida") in ("home", "away") else ["home", "away"]
        ut["spel"][t["id"]] = dict(lag=[lagstatus(ev, dagens[-1], s) for s in sidor], start=t["start"],
                                   hemma=hemma or t.get("home", ""), borta=borta or t.get("away", ""))
        if _tid(t["start"]) - now <= timedelta(minutes=FONSTER_MIN):
            matcher[str(dagens[-1].get("match_id"))] = dagens[-1]
    if matcher:      # startelvorna till fliken Matcher (Matchstatistik), ur samma svar
        from . import fotboll_detalj as FD
        FD.spara(data, list(matcher.values()), now)
    for k, v in _behall(gammal, tips, now).items():       # behåll tidigare svar för spel som inte kontrollerades nu
        ut["spel"].setdefault(k, v)
    (data / FIL).write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")
    return ut["spel"] != (gammal.get("spel") or {})


BEHALL_H = 12               # svar för matcher som startade för längre sedan än så tas bort


def _behall(gammal: dict, tips: list, now: datetime) -> dict:
    """Tidigare svar som ska stå kvar: matcher med känd avspark högst BEHALL_H timmar bakåt. Äldre svar saknade
    avsparkstid och stod kvar för alltid, så ett lags gamla startelva kunde visas vid lagets nästa match (2026-12-08)."""
    start = {t.get("id"): t.get("start") for t in tips}
    ut = {}
    for k, v in (gammal.get("spel") or {}).items():
        st = (v or {}).get("start") or start.get(k)
        try:
            ok = st and _tid(st) > now - timedelta(hours=BEHALL_H)
        except ValueError:
            ok = False
        if ok:
            ut[k] = dict(v, start=st)
    return ut


def _rensa(data: Path, gammal: dict, tips: list, now: datetime) -> bool:
    """Tar bort gamla svar utan att fråga källan. True om filen ändrades."""
    kvar = _behall(gammal, tips, now)
    if not gammal or kvar == (gammal.get("spel") or {}):
        return False
    (data / FIL).write_text(json.dumps(dict(gammal, spel=kvar), ensure_ascii=False, indent=1), encoding="utf-8")
    return True


def kommande_matcher(data: Path) -> list[dict]:
    """Fotbollsmatcherna i listan över kommande matcher (kommande.json), i samma form som tipsen."""
    try:
        ko = json.loads((Path(data) / "kommande.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    ut = []
    for liga, lista in (ko.get("fotboll") or {}).items():
        if liga not in LIGOR:
            continue
        for m in lista or []:
            if m.get("home") and m.get("away") and m.get("start"):
                ut.append(dict(id=f"match|{liga}|{m['start']}|{m['home']}|{m['away']}", liga=liga, start=m["start"],
                               home=m["home"], away=m["away"], match=f"{m['home']} - {m['away']}"))
    return ut


def las(udata: Path) -> dict:
    try:
        return json.loads((Path(udata) / FIL).read_text(encoding="utf-8")).get("spel") or {}
    except (OSError, ValueError):
        return {}
