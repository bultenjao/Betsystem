"""Snabb rättning av fotbollsspelen ur de uppladdade filerna (plan avsnitt 54).

football-data publicerar matchstatistiken först dagen efter, så spelen i `spelbok_fotboll.json` rättades runt kl. 11
dagen efter matchen. apifootball.com har hörnor, kort, skott och skott på mål direkt efter slutsignalen. Varje
molnkörning (alla lägen) rättar därför spel vars match slutade för minst SLUT_MIN minuter sedan mot apifootball.com
(ett anrop per liga, bara när det finns något att rätta). Spelen märks `kalla="apifootball"`.

football-data är fortfarande facit: när dess statistik kommer kontrolleras varje snabbrättat spel
(`fotbollsfiler.avgor`), och skiljer sig utfallet rättas spelet om och märks `omrattad`. Antalet omrättade redovisas
vid uppföljningen. Ändrar aldrig vilka spel som väljs. Nyckeln APIFOOTBALL_KEY skrivs aldrig ut.

Anger källan att matchen är framflyttad, inställd eller avbruten sparas den i `fotboll_ogiltiga.json`, och spelen på
den blir "ogiltigt" med insatsen tillbaka (`fotbollsfiler.avgor`), som hos spelbolagen.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from . import antalsmodell as A
from . import fotbollsfiler as FF
from .startelva_live import _liga_id, _nara, _samma_lag, _tid

SLUT_MIN = 110              # så länge efter avspark är matchen normalt slut (90 minuter, paus och tillägg)
FONSTER_H = 48              # äldre matcher väntar på football-data
FIL = "fotboll_snabbresultat.json"
STAT = {"Corners": ("hc", "ac"), "Yellow Cards": ("hy", "ay"), "Red Cards": ("hr", "ar"), "Shots Total": ("hs", "as_"),
        "Shots On Goal": ("hst", "ast"), "Saves": ("rd_h", "rd_a")}
EJ_SPELAD = re.compile(r"postp|cancel|canc\.|abandon|aband\.|awarded", re.I)   # apifootball.coms match_status


def ej_spelad(e: dict) -> str | None:
    """Orsaken om källan anger att matchen inte spelas klart (framflyttad, inställd, avbruten), annars None."""
    st = str(e.get("match_status", "")).strip()
    return f"matchen spelades inte ({st})" if EJ_SPELAD.search(st) else None


def _ben(s: dict) -> list[dict]:
    return s.get("ben") or [s]


def att_ratta(spel: list[dict], now: datetime) -> list[dict]:
    """Öppna spel vars alla matcher har slutat (och inte är för gamla)."""
    ut = []
    for s in spel or []:
        if s.get("status", "oppen") != "oppen":
            continue
        try:
            starter = [_tid(b["start"]) for b in _ben(s)]
        except (KeyError, ValueError, TypeError):
            continue
        if all(now - timedelta(hours=FONSTER_H) <= t <= now - timedelta(minutes=SLUT_MIN) for t in starter):
            ut.append(s)
    return ut


def rad(e: dict, b: dict) -> dict | None:
    """En rad i football-datas form för spelets match, eller None om matchen inte är färdigspelad hos källan."""
    if str(e.get("match_status", "")).strip().lower() != "finished":
        return None
    varden = {}
    for x in e.get("statistics") or []:
        kol = STAT.get(x.get("type"))
        if kol and kol[0] not in varden:          # källan upprepar vissa rader (t.ex. Corners): den första gäller
            try:
                varden[kol[0]], varden[kol[1]] = float(x.get("home")), float(x.get("away"))
            except (TypeError, ValueError):
                pass
    if "hc" not in varden:                        # ingen statistik än: vänta
        return None
    kort = [k for k in e.get("cards") or [] if isinstance(k, dict)]
    # Gula kort saknas i statistiken i cirka 5 % av matcherna. Då räknas korten i kortlistan; är den tom har matchen
    # i de fall vi kontrollerat haft noll kort (Man City–Leeds 2026-12-02). football-data kontrollerar det i efterhand.
    def antal(sort, sida):
        return float(sum(1 for k in kort if sort in str(k.get("card", "")).lower() and k.get(f"{sida}_fault")))
    if "hy" not in varden:
        varden.update(hy=antal("yellow", "home"), ay=antal("yellow", "away"))
    if "hr" not in varden:                        # raden Red Cards saknas ibland fast någon fått rött
        varden.update(hr=antal("red", "home"), ar=antal("red", "away"))
    # två gula som ger rött är 3 kort, men summorna ger 4: laget räknas då spelare för spelare
    per_lag, dubbla = A.kort_ur_lista(kort)
    for i, kol in enumerate(("kr_h", "kr_a")):
        if dubbla[i]:
            varden[kol] = float(per_lag[i])
    try:
        hg, ag = float(e.get("match_hometeam_score")), float(e.get("match_awayteam_score"))
    except (TypeError, ValueError):
        hg = ag = float("nan")
    return dict(liga=b.get("liga"), home=b.get("home"), away=b.get("away"), datum=pd.Timestamp(str(e.get("match_date"))[:10]),
                hg=hg, ag=ag, match_id=str(e.get("match_id")), **varden)


def uppdatera(lage: Path, now: datetime | None = None, anropa=None, nyckel: str | None = None) -> int:
    """Rättar färdigspelade fotbollsspel mot apifootball.com. Returnerar antal rättade. Kastar aldrig fel vidare."""
    now = now or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    kandidater = att_ratta(FF.las_bok(data), now)
    if not kandidater:
        return 0
    nyckel = nyckel if nyckel is not None else os.environ.get("APIFOOTBALL_KEY", "").strip()
    if not nyckel:
        return 0
    if anropa is None:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from apifootball_com_test import anropa
    from .apifootball_ligor import har as api_har      # övriga ligor rättas mot football-data (2026-12-14)
    ben = {(b.get("liga"), b.get("home"), b.get("away"), str(b.get("start"))[:10]): b for s in kandidater for b in _ben(s)
           if api_har(b.get("liga"))}
    if not ben:
        return 0
    rader, per_liga, ogiltiga, klara = [], {}, [], []
    for (liga, _h, _a, dag), b in ben.items():
        if liga not in per_liga:
            dagar = [k[3] for k in ben if k[0] == liga]
            lid = _liga_id(data, liga, nyckel, anropa)
            fran = (datetime.fromisoformat(min(dagar)) - timedelta(days=1)).strftime("%Y-%m-%d")
            till = (datetime.fromisoformat(max(dagar)) + timedelta(days=1)).strftime("%Y-%m-%d")
            ev = anropa(nyckel, action="get_events", league_id=lid, **{"from": fran, "to": till}) if lid else None
            per_liga[liga] = ev if isinstance(ev, list) else []
        hemma, borta = (str(b.get("match", "")).split(" - ") + ["", ""])[:2]
        traff = [e for e in per_liga[liga] if isinstance(e, dict) and _nara(e.get("match_date"), dag)
                 and _samma_lag(str(e.get("match_hometeam_name")), hemma, b.get("home"))
                 and _samma_lag(str(e.get("match_awayteam_name")), borta, b.get("away"))]
        orsak = ej_spelad(traff[-1]) if traff else None
        if orsak:
            ogiltiga.append(dict(liga=liga, home=b.get("home"), away=b.get("away"), dag=dag, orsak=orsak,
                                 hamtad=now.isoformat(timespec="seconds")))
            continue
        r = rad(traff[-1], b) if traff else None
        if r:
            rader.append(r)
            klara.append(traff[-1])
    if klara:      # Matchstatistik för de färdigspelade tipsmatcherna, ur samma svar (inget extra anrop)
        from . import fotboll_detalj as FD
        FD.spara(data, klara, now)
    if ogiltiga:
        kanda = FF.las_ogiltiga(data)
        nycklar = {(o["liga"], o["home"], o["away"], o["dag"]) for o in ogiltiga}
        grans = (now - timedelta(days=30)).strftime("%Y-%m-%d")
        kanda = [o for o in kanda if (o.get("liga"), o.get("home"), o.get("away"), o.get("dag")) not in nycklar
                 and str(o.get("dag")) >= grans]
        (data / FF.OGILTIGA).write_text(json.dumps(kanda + ogiltiga, ensure_ascii=False, indent=1), encoding="utf-8")
    if not rader:
        tom = pd.DataFrame(columns=["liga", "home", "away", "datum", "hy", "ay", "hr", "ar"])
        return FF.avgor(data, tom, now, kalla="apifootball") if ogiltiga else 0
    n = FF.avgor(data, pd.DataFrame(rader), now, kalla="apifootball")
    try:      # sparas för uppföljningen (jämförelse med football-data), högst en vecka bakåt
        gamla = json.loads((data / FIL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gamla = []
    nya = {r["match_id"]: dict(r, datum=r["datum"].strftime("%Y-%m-%d"), hamtad=now.isoformat(timespec="seconds")) for r in rader}
    grans = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    alla = [g for g in gamla if isinstance(g, dict) and g.get("match_id") not in nya and str(g.get("datum")) >= grans]
    (data / FIL).write_text(json.dumps(alla + list(nya.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    return n
