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
    na = M._norm(a)
    for b in kandidater:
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

    def har_ordinarie(t) -> bool:      # de ordinarie är redan hämtade för spelet: inget nytt anrop förrän matchen är nära
        return any("brukar" in lag or lag.get("ute") for lag in ((gammal.get("spel") or {}).get(t.get("id")) or {}).get("lag", []))
    aktuella = [t for t in tips if timedelta(0) < _tid(t["start"]) - now <= timedelta(minutes=FONSTER_MIN)
                or (timedelta(minutes=FONSTER_MIN) < _tid(t["start"]) - now <= timedelta(hours=FORVAG_H) and not har_ordinarie(t))]
    if not aktuella:
        return False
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
        ut["spel"][t["id"]] = dict(lag=[lagstatus(ev, dagens[-1], s) for s in sidor])
        if _tid(t["start"]) - now <= timedelta(minutes=FONSTER_MIN):
            matcher[str(dagens[-1].get("match_id"))] = dagens[-1]
    if matcher:      # startelvorna till fliken Matcher (Matchstatistik), ur samma svar
        from . import fotboll_detalj as FD
        FD.spara(data, list(matcher.values()), now)
    for k, v in (gammal.get("spel") or {}).items():       # behåll tidigare svar för spel som inte kontrollerades nu
        ut["spel"].setdefault(k, v)
    (data / FIL).write_text(json.dumps(ut, ensure_ascii=False, indent=1), encoding="utf-8")
    return ut["spel"] != (gammal.get("spel") or {})


def las(udata: Path) -> dict:
    try:
        return json.loads((Path(udata) / FIL).read_text(encoding="utf-8")).get("spel") or {}
    except (OSError, ValueError):
        return {}
