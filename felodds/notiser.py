"""Notiser till telefonen via ntfy (plan avsnitt 53). Bara information; ändrar aldrig vilka spel som väljs.

Händelser: nya singlar och kombos efter en uppladdning, startelvan är ute för en fotbollssingel, ett tips är avgjort,
påminnelse att ladda upp NHL-filer kl. 19 svensk tid och en morgonsammanfattning efter kl. 10. Allt skickas bara under
användarens tider (`fynd.notistid`); det som uppstår utanför väntar till nästa körning inom tiderna. Ämnet ligger i
hemligheten NTFY_TOPIC och skrivs aldrig ut. Utan ämne bokförs händelserna som skickade, så att en senare inkoppling
inte skickar gamla händelser. Första gången (ingen fil) bokförs allt som redan finns, utan att något skickas.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from .fynd import _giltigt_amne, notistid, skicka

FIL = "notiser.json"
STHLM = ZoneInfo("Europe/Stockholm")
PAMINN_TIMME = 19          # påminnelse att ladda upp NHL-filer (svensk tid), om kvällens matcher inte är inne
MORGON_TIMME = 10          # morgonsammanfattningen skickas vid första körningen efter kl. 10 svensk tid
MAX_RADER = 8


def _json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _ts(x):
    try:
        t = pd.Timestamp(x)
        if pd.isna(t):
            return None
        return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    except (ValueError, TypeError):
        return None


def _tal(v) -> str:
    """Odds med två decimaler och decimalkomma, som på sidan."""
    return f"{float(v or 0):.2f}".replace(".", ",")


def _ben(b: dict) -> str:
    return f"{_rubrik(b)} ({b.get('match')})"


def _kr(v: float) -> str:
    return f"{v:+.0f} kr".replace("-", "−")


def _rubrik(x: dict) -> str:
    from .dashboard import _rubrik as r
    return r(x)


def _bocker(udata: Path) -> list[dict]:
    """Tips och kombos ur filböckerna (hockey och fotboll) som avgjorts: (id, titel, status, kr, avgjord)."""
    ut = []
    fot = (_json(udata / "spelbok_fotboll.json") or {}).get("spel") or []
    for x in fot:
        if (x.get("tips") or x.get("niva") == "kombo") and x.get("status") in ("vann", "forlorade"):
            titel = " + ".join(_rubrik(b) for b in x.get("ben") or []) if x.get("niva") == "kombo" else _rubrik(x)
            ut.append(dict(id=f"f|{x.get('id')}", titel=titel, vann=x["status"] == "vann", kr=float(x.get("vinst") or 0),
                           avgjord=x.get("avgjord"), start=x.get("start"), omrattad=x.get("omrattad")))
    hock = (_json(udata / "spelbok_mojliga.json") or {}).get("spel") or []
    for x in hock:
        if (x.get("tips") or x.get("niva") == "kombo") and x.get("status") in ("vann", "forlorade"):
            titel = " + ".join(_rubrik(b) for b in x.get("ben") or []) if x.get("niva") == "kombo" else _rubrik(x)
            ut.append(dict(id=f"h|{x.get('tid')}|{x.get('beskrivning')}", titel=titel, vann=x["status"] == "vann",
                           kr=float(x.get("utfall") or 0), avgjord=x.get("avgjord"), start=x.get("start")))
    return ut


def _att_ladda(udata: Path, now: datetime) -> tuple[int, int, dict]:
    """(NHL-matcher ikväll som inte är inne, alla NHL-matcher ikväll, {liga: kvar} för fotbollen det närmaste dygnet)."""
    from . import kommande as K
    d = K.las(udata)
    if not d:
        return 0, 0, {}
    nu = pd.Timestamp(now)
    ikvall = [m for m in d.get("nhl") or [] if (_ts(m["start"]) - pd.Timedelta(hours=10)).date() == nu.date() and _ts(m["start"]) > nu]
    fot = {}
    for kod, matcher in (d.get("fotboll") or {}).items():
        kvar = [m for m in matcher if not m["inne"] and nu < _ts(m["start"]) <= nu + pd.Timedelta(hours=24)]
        if kvar:
            fot[K.FOTBOLL[kod][1]] = len(kvar)
    return sum(not m["inne"] for m in ikvall), len(ikvall), fot


def handelser(udata: Path, now: datetime | None = None) -> list[dict]:
    """Alla händelser som kan bli notiser just nu: [{nyckel, titel, text}]."""
    from . import startelva_live
    now = now or datetime.now(timezone.utc)
    nu = pd.Timestamp(now)
    lokal = nu.tz_convert(STHLM)
    dag = lokal.strftime("%Y-%m-%d")
    ut = []
    # nya singlar och kombos ur de uppladdade filerna (bara matcher som inte har startat)
    for sport, fil, kombonyckel in (("Hockey", "senaste_matchdag.json", "tipskombos"), ("Fotboll", "fotboll_marknad.json", "kombos")):
        d = _json(udata / fil) or {}
        for x in d.get("tips") or []:
            t = _ts(x.get("start"))
            if t is not None and t > nu:
                ut.append(dict(nyckel=f"singel|{x.get('match')}|{x.get('val')}", titel=f"Ny singel ({sport})",
                               text=f"{_rubrik(x)} till {_tal(x.get('odds'))}. {x.get('match')}, {'nedsläpp' if sport == 'Hockey' else 'avspark'} "
                                    f"{t.tz_convert(STHLM):%H:%M}. Ta ned till {_tal(x.get('lagsta_odds'))}."))
        for c in d.get(kombonyckel) or []:
            ben = c.get("ben") or []
            if ben and all((_ts(b.get("start")) or nu) > nu for b in ben):
                ut.append(dict(nyckel="kombo|" + "|".join(f"{b.get('match')}|{b.get('val')}" for b in ben), titel=f"Ny kombo ({sport})",
                               text=f"{' + '.join(_ben(b) for b in ben)} till {_tal(c.get('odds'))}."))
    # startelvan är ute för en fotbollssingel
    fm = {x.get("id"): x for x in (_json(udata / "fotboll_marknad.json") or {}).get("tips") or []}
    for nyckel, st in startelva_live.las(udata).items():
        lag = (st or {}).get("lag") or []
        x = fm.get(nyckel)
        if x and lag and all(y.get("ute") for y in lag) and (_ts(x.get("start")) or nu) > nu:
            ut.append(dict(nyckel=f"elva|{nyckel}", titel="Startelvan är ute",
                           text=f"{_rubrik(x)}. {startelva_live.text(st).replace('Startelva ', '')}"))
    # avgjorda tips
    for b in _bocker(udata):
        ut.append(dict(nyckel=f"avgjord|{b['id']}", titel="Gick in" if b["vann"] else "Gick inte in",
                       text=f"{b['titel']}: {'gick in' if b['vann'] else 'gick inte in'} ({_kr(b['kr'])}, papperspengar)."))
    # football-data (facit) gav ett annat utfall än den snabba rättningen (plan avsnitt 54)
    for b in _bocker(udata):
        if b.get("omrattad"):
            ut.append(dict(nyckel=f"omrattad|{b['id']}", titel="Rättat i efterhand",
                           text=f"{b['titel']}: {'gick in' if b['vann'] else 'gick inte in'} enligt football-data "
                                f"({_kr(b['kr'])}, papperspengar)."))
    # påminnelse att ladda upp kvällens NHL-filer
    kvar, alla, fot = _att_ladda(udata, now)
    if lokal.hour >= PAMINN_TIMME and kvar:
        ut.append(dict(nyckel=f"paminn|{dag}", titel="Dags att ladda upp",
                       text=f"{kvar} av kvällens {alla} NHL-matcher är inte uppladdade än."))
    # morgonsammanfattning
    if lokal.hour >= MORGON_TIMME:
        igar = (lokal - pd.Timedelta(days=1)).date()
        gar = [b for b in _bocker(udata) if _ts(b.get("start")) is not None and _ts(b["start"]).tz_convert(STHLM).date() == igar]
        delar = []
        if gar:
            delar.append(f"I går: {sum(b['vann'] for b in gar)} av {len(gar)} tips gick in ({_kr(sum(b['kr'] for b in gar))}).")
        if alla:
            delar.append(f"I kväll: {alla} NHL-matcher, {kvar} kvar att ladda upp.")
        if fot:
            delar.append("Fotboll att ladda upp: " + ", ".join(f"{liga} {n}" for liga, n in fot.items()) + ".")
        if delar:
            ut.append(dict(nyckel=f"morgon|{dag}", titel="God morgon", text=" ".join(delar)))
    return ut


def kor(udata: Path, now: datetime | None = None, amne: str | None = None, oppna=urllib.request.urlopen) -> int:
    """Skickar nya händelser. Returnerar antal skickade (eller bokförda utan ämne). Kastar aldrig fel vidare."""
    now = now or datetime.now(timezone.utc)
    udata = Path(udata)
    amne = amne if amne is not None else os.environ.get("NTFY_TOPIC", "").strip()
    try:
        alla = handelser(udata, now)
    except Exception as e:      # en trasig fil får aldrig stoppa körningen
        print(f"Notiserna kunde inte räknas fram ({type(e).__name__}).")
        return 0
    fil = udata / FIL
    st = _json(fil)
    if st is None:              # första gången: bokför det som redan finns, skicka inget gammalt
        udata.mkdir(parents=True, exist_ok=True)
        fil.write_text(json.dumps(dict(skickat=[h["nyckel"] for h in alla if not h["nyckel"].startswith(("morgon|", "paminn|"))]),
                                  ensure_ascii=False), encoding="utf-8")
        return 0
    skickat = list(st.get("skickat") or [])
    nya = [h for h in alla if h["nyckel"] not in set(skickat)]
    if not nya:
        return 0
    if _giltigt_amne(amne):
        if not notistid(now):
            return 0            # väntar till användarens tider
        if len(nya) == 1:
            titel, text = nya[0]["titel"], nya[0]["text"]
        else:
            titel = f"Betsystem: {len(nya)} nyheter"
            text = "\n".join(f"{h['titel']}: {h['text']}" for h in nya[:MAX_RADER])
        if not skicka(amne, titel, text, oppna):
            return 0            # försöks igen vid nästa körning
    skickat += [h["nyckel"] for h in nya]
    fil.write_text(json.dumps(dict(skickat=skickat[-600:]), ensure_ascii=False), encoding="utf-8")
    return len(nya)


def exempel(now: datetime | None = None) -> list[tuple[str, str]]:
    """Ett exempel på varje sorts notis, byggt med samma kod som de riktiga ur påhittade spel (märks "Exempel")."""
    import tempfile
    from types import SimpleNamespace
    from .fynd import notisrad
    now = now or datetime(2026, 12, 2, 18, 30, tzinfo=timezone.utc)        # onsdag 19:30 svensk tid
    iso = lambda t: t.isoformat().replace("+00:00", "Z")                    # noqa: E731
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        fot = dict(id="ex1", match="Coventry City - Ipswich Town", val="Ipswich Town under 4.5 hörnor", odds=1.68,
                   lagsta_odds=1.49, start=iso(now + timedelta(hours=2)))
        hock = dict(match="Anaheim Ducks - Minnesota Wild", val="Under 27.5", odds=1.77, lagsta_odds=1.59,
                    marknad="Antal skott på mål av Minnesota Wild - Inklusive förlängning", start=iso(now + timedelta(hours=8)))
        ben2 = dict(match="Edmonton Oilers - Buffalo Sabres", val="Över 58.5", odds=1.45,
                    marknad="Antal skott på mål - Inklusive förlängning", start=iso(now + timedelta(hours=7)))
        (d / "senaste_matchdag.json").write_text(json.dumps(dict(tips=[hock], tipskombos=[dict(odds=2.57, ben=[hock, ben2])])),
                                                 encoding="utf-8")
        (d / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[fot], kombos=[])), encoding="utf-8")
        (d / "fotboll_startelva.json").write_text(json.dumps(dict(spel={"ex1": dict(lag=[
            dict(lag="Ipswich Town", ute=True, ordinarie=10, startar=9, saknas=["Leif Davis"]),
            dict(lag="Coventry City", ute=True, ordinarie=11, startar=11, saknas=[])])})), encoding="utf-8")
        igar = now - timedelta(hours=20)
        (d / "spelbok_fotboll.json").write_text(json.dumps(dict(spel=[
            dict(id="1", tips=True, val="AC Milan under 5.5 hörnor", status="forlorade", vinst=-100.0, start=iso(igar)),
            dict(id="2", tips=True, val="Atalanta under 5.5 hörnor", status="vann", vinst=66.0, start=iso(igar))])),
            encoding="utf-8")
        (d / "kommande.json").write_text(json.dumps(dict(tid=iso(now), fotboll={}, nhl=[
            dict(home="Anaheim Ducks", away="Minnesota Wild", start=iso(now + timedelta(hours=8))),
            dict(home="Edmonton Oilers", away="Buffalo Sabres", start=iso(now + timedelta(hours=7)))])), encoding="utf-8")
        alla = handelser(d, now)
    ut = [(h["titel"], h["text"]) for h in alla]
    rad = SimpleNamespace(godkand=False, price=1.62, p_fair=0.648, match="Leeds - Derby", val="Leeds vinner",
                          bookmaker="leovegas_se", ev=0.05, p_modell=0.66)
    ut.append(("Betsystem: 1 fynd (fotboll)", notisrad(rad)))
    ut.append((f"Betsystem: {len(alla)} nyheter", "\n".join(f"{h['titel']}: {h['text']}" for h in alla[:MAX_RADER])))
    return ut
