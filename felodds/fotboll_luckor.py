"""Spelade matcher som football-datas filer saknar (2027-01-01; fel som rättats).

football-data ligger ett till tre dygn efter. På nyårsdagen saknades hela omgången 29–30 december: Sheffield Uniteds
match mot Derby fanns varken på brickorna eller i modellen, fast vi hade dess statistik från apifootball.com. Kollen
larmade först efter fyra dygn. NHL fick samma rättelse 2026-12-17 (`nhl_loggar`, `nhl_lagmatcher`).

`hamta` jämför filerna med apifootballs lista över spelade matcher, liga för liga (ett anrop per liga, högst var tredje
timme), och sparar matcherna som saknas i `fotboll_historik/egna_matcher.json`. `fotbollsmodell.las_historik(...,
egna=True)` lägger till dem i underlaget. football-data går alltid före, och rättningen av spel använder bara
football-data som facit, så det här ändrar inget avgjort spel. Nyckeln skrivs aldrig ut och sparas aldrig.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

FIL = "egna_matcher.json"
LIGOR = ("E0", "E1", "SP1", "D1", "F1")
PAUS_H = 3                  # så ofta frågas källan om samma liga (direkt igen om det gick fel)
BAK_D = 10                  # så långt före filens sista match jämförs listorna (uppskjutna matcher, luckor mitt i)
MAX_BAK_D = 60
# apifootballs skrivsätt som varken fd_namn eller lagmärkena kopplar (prövat på alla 100 lag säsongen 2026/27)
ALIAS = {"Manchester Utd": "Man United", "Atl. Madrid": "Ath Madrid", "Dep. A Coruna": "La Coruna"}
KOL = ("hg", "ag", "hs", "as_", "hst", "ast", "hc", "ac", "hy", "ay", "hr", "ar")


def las(mapp: str | Path) -> dict:
    try:
        d = json.loads((Path(mapp) / FIL).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def lagnamn(api_namn: str, lag) -> str | None:
    """football-datas namn för apifootballs, eller None om det inte går att avgöra entydigt."""
    from . import lagmarken as LM
    from .fotbollsmodell import fd_namn
    n = ALIAS.get(api_namn) if ALIAS.get(api_namn) in lag else fd_namn(api_namn, lag)
    if n:
        return n
    traff = [x for x in lag if LM._nyckel(x) == LM._nyckel(api_namn)]
    return traff[0] if len(traff) == 1 else None


def _domare(namn) -> str:
    """"Ruebyn Ricardo, England" -> "R Ricardo", som football-data skriver."""
    d = str(namn or "").split(",")[0].split()
    return f"{d[0][0]} {d[-1]}" if len(d) > 1 else ""


def komplettera(d: pd.DataFrame, mapp: str | Path, ligor) -> pd.DataFrame:
    """Historiken plus de egna matcherna som football-data ännu saknar (samma lag och säsong räknas en gång)."""
    rader = [r for r in las(mapp).get("rader") or [] if r.get("liga") in ligor]
    if not rader:
        return d
    finns = set(zip(d["liga"], d["sasong"].astype(str), d["home"], d["away"]))
    nya = [r for r in rader if (r["liga"], str(r["sasong"]), r["home"], r["away"]) not in finns]
    if not nya:
        return d
    n = pd.DataFrame(nya)
    n[list(KOL)] = n[list(KOL)].apply(pd.to_numeric)
    n["datum"] = pd.to_datetime(n["datum"])
    n["res"] = ["H" if h > a else "A" if h < a else "D" for h, a in zip(n["hg"], n["ag"])]
    n = n[[c for c in n.columns if c in d.columns]]
    return pd.concat([d, n], ignore_index=True).sort_values(["datum", "liga", "home"]).reset_index(drop=True)


def csv_rader(mapp: str | Path, liga: str, sasong: str, finns: set) -> list[dict]:
    """De egna matcherna i football-datas kolumner, till tabellen på fliken Lag. finns: {(hemma, borta)} i filen."""
    namn = dict(hg="FTHG", ag="FTAG", hs="HS", as_="AS", hst="HST", ast="AST", hc="HC", ac="AC", hy="HY", ay="AY", hr="HR", ar="AR")
    return [dict(HomeTeam=r["home"], AwayTeam=r["away"], Date=pd.Timestamp(r["datum"]).strftime("%d/%m/%Y"),
                 **{v: str(r.get(k)) for k, v in namn.items() if r.get(k) is not None})
            for r in las(mapp).get("rader") or []
            if r.get("liga") == liga and str(r.get("sasong")) == sasong and (r["home"], r["away"]) not in finns]


def hamta(data: str | Path, now: datetime | None = None, anropa=None, nyckel: str | None = None, ligor=LIGOR) -> dict:
    """Fyller på de egna matcherna och returnerar läget per liga. Kastar aldrig fel vidare: det står i läget i stället.

    Läget per liga: tid, spelade (färdigspelade matcher i källan under perioden), egna (fyllda härifrån), saknas
    (spelade matcher som varken football-data eller vi har) och fel.
    """
    now = now or datetime.now(timezone.utc)
    mapp = Path(data) / "fotboll_historik"
    gammal = las(mapp)
    lage, rader = dict(gammal.get("ligor") or {}), list(gammal.get("rader") or [])
    from . import fotbollsmodell as M
    from . import snabbrattning as SR
    from .apifootball_ligor import har
    from .fotboll_detalj import LIGA_ID
    nyckel = nyckel if nyckel is not None else os.environ.get("APIFOOTBALL_KEY", "").strip()
    if anropa is None:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from apifootball_com_test import anropa
    kod = M.sasongskod(now)
    try:
        hist = M.las_historik(mapp, ligor=ligor)
    except (OSError, ValueError, KeyError) as e:
        return {x: dict(fel=f"filerna gick inte att läsa ({type(e).__name__})") for x in ligor}
    hist = hist[hist["sasong"].astype(str) == kod]
    for liga in ligor:
        g = lage.get(liga) or {}
        try:
            if not g.get("fel") and now - datetime.fromisoformat(g["tid"]) < timedelta(hours=PAUS_H):
                continue
        except (KeyError, ValueError, TypeError):
            pass
        ny = dict(tid=now.isoformat(timespec="seconds"))
        h = hist[hist["liga"] == liga]
        if not nyckel or not har(liga) or h.empty:
            lage[liga] = dict(ny, fel="ingen nyckel" if not nyckel else "ligan ingår inte" if not har(liga) else "filen saknas")
            continue
        sist = h["datum"].max().to_pydatetime().replace(tzinfo=timezone.utc)
        fran = max(sist - timedelta(days=BAK_D), now - timedelta(days=MAX_BAK_D))
        try:
            ev = anropa(nyckel, action="get_events", league_id=LIGA_ID[liga], **{"from": fran.strftime("%Y-%m-%d"),
                                                                                "to": now.strftime("%Y-%m-%d")})
        except Exception as e:        # noqa: BLE001  (felet kan innehålla adressen: bara typen)
            ev = {"fel": type(e).__name__}
        if not isinstance(ev, list):
            lage[liga] = dict(ny, fel=str((ev or {}).get("fel") if isinstance(ev, dict) else type(ev).__name__)[:80])
            continue
        lag = set(h["home"]) | set(h["away"])
        finns = set(zip(h["home"], h["away"]))
        klara = [e for e in ev if isinstance(e, dict) and str(e.get("match_status", "")).strip().lower() == "finished"]
        egna, saknas = [], []
        for e in klara:
            namn = f"{e.get('match_hometeam_name')} - {e.get('match_awayteam_name')}"
            hl, al = lagnamn(str(e.get("match_hometeam_name")), lag), lagnamn(str(e.get("match_awayteam_name")), lag)
            if hl and al and (hl, al) in finns:
                continue
            r = SR.rad(e, dict(liga=liga, home=hl, away=al)) if hl and al else None
            r = {k: v for k, v in (r or {}).items() if v == v}
            if r.get("hg") is None or r.get("ag") is None:
                saknas.append(namn)          # okänt lagnamn eller ingen statistik: sägs till, gissas aldrig
                continue
            if any(r.get(k) is None for k in KOL):       # t.ex. hörnor men inga skott: det som finns räknas in
                saknas.append(f"{namn} (delar av statistiken)")
            egna.append(dict(liga=liga, sasong=kod, home=hl, away=al, datum=r["datum"].strftime("%Y-%m-%d"),
                             domare=_domare(e.get("match_referee")), **{k: r.get(k) for k in KOL}))
        rader = [x for x in rader if x.get("liga") != liga] + egna
        lage[liga] = dict(ny, spelade=len(klara), egna=len(egna), saknas=saknas)
    try:
        mapp.mkdir(parents=True, exist_ok=True)
        (mapp / FIL).write_text(json.dumps(dict(tid=now.isoformat(timespec="seconds"), ligor=lage, rader=rader),
                                           ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as e:
        print(f"De egna matcherna kunde inte sparas ({type(e).__name__}).")
    return lage


def brister(mapp: str | Path, ligor) -> list[str]:
    """Det som gör att underlaget inte säkert är komplett i de här ligorna. Tom lista = varje spelad match finns med."""
    lage, ut = las(mapp).get("ligor") or {}, []
    for liga in sorted(set(ligor)):
        x = lage.get(liga)
        if not x or x.get("fel"):
            ut.append(f"{liga} kunde inte kontrolleras ({(x or {}).get('fel') or 'inte hämtad'})")
        else:
            ut += x.get("saknas") or []
    return ut
