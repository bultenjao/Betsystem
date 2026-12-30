"""Pågår och avgjort: dagens tips under och efter matchen (2026-12-06, användarens önskemål; bara visning).

Tipsen ligger kvar på Dagens spel när matchen har startat, i delen "Pågår och avgjort", med:
- en levande räknare mot linjen under matchen (lagets eller matchens skott på mål, mål, spelarens skott/poäng/assist i
  NHL; hörnor, kort, skott, skott på mål och mål i fotboll),
- grönt eller rött med det faktiska antalet mot linjen när spelet är rättat i pappersboken.

Källorna är gratis. NHL: det öppna API:et (api-web.nhle.com) via en vidarekoppling på samma adress som sidan (en
omskrivningsregel i Render, /nhl/* -> https://api-web.nhle.com/v1/*), eller via den egna Cloudflare-tjänsten
(live/worker.js). Fotboll: apifootball.com via Cloudflare-tjänsten, så att nyckeln aldrig når webbläsaren. Utan någon
av dem visar sidan ögonblicksbilden från senaste molnkörningen (`data/live.json`, `hamta`).

Räknaren är bara information: rättningen sker som förut i pappersböckerna, och urvalet ändras inte.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

FONSTER_H = 20                  # pågående och avgjorda tips visas så länge efter start
PAGAR_H = {"hockey": 4.0, "fotboll": 2.5}     # så länge efter start kan matchen pågå
MATCH_H = {"hockey": 2.75, "fotboll": 2.0}    # så länge en match brukar vara: då är spelet klart
AVGJORT_H = 12.0                               # ett rättat spel ligger under Avgjort så länge efter att det är klart (2026-12-30)
LIVEFIL = "live.json"
FRAMAT_H = 14.0                                # kommande tips som ligger dolda på sidan tills nedsläpp
NHL_BAS = "https://api-web.nhle.com/v1"

HOCKEYTYP = {"shots_team": "sog", "shots_total": "sog", "total_ot": "mal", "player_shots": "p_sog",
             "player_points": "p_points", "player_assists": "p_assists", "player_goal": "p_goals",
             "ml": "res", "reg_1x2": "res", "dnb_reg": "res"}
ENHET = {"sog": "skott på mål", "mal": "mål", "p_sog": "skott på mål", "p_points": "poäng", "p_assists": "assist",
         "p_goals": "mål", "hornor": "hörnor", "kort": "kort", "skott": "skott", "sot": "skott på mål",
         "raddn": "räddningar"}


def _utc(x) -> pd.Timestamp | None:
    try:
        t = pd.Timestamp(x)
    except (TypeError, ValueError):
        return None
    if pd.isna(t):
        return None
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _sida(x: dict) -> bool | None:
    from .statistik import _sida as s
    if x.get("over") is not None:
        return bool(x["over"])
    return s(x.get("val"), x.get("utfallstyp"))


def _las(p: Path) -> list[dict]:
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    s = d.get("spel") if isinstance(d, dict) else d
    return [x for x in s or [] if isinstance(x, dict)]


def hockey_faktiskt(forklaring) -> float | None:
    """Det faktiska antalet ur rättningens förklaring ("29 skott på mål (...)", "...; 5 mål", "C. McDavid: 4 skott")."""
    f = str(forklaring or "")
    for rx in (r"^(\d+) skott på mål", r"; (\d+) mål\b", r"^[^:(;]+: (\d+) "):
        m = re.search(rx, f)
        if m:
            return float(m.group(1))
    return None


def _livenamn(*namn) -> list[str]:
    from .lagmarken import livenamn
    return livenamn(*namn)


def _norm(namn: str) -> str:
    from .fotbollsmodell import _norm as n
    return n(str(namn or ""))


def beskrivning(x: dict, sport: str) -> dict | None:
    """Vad räknaren ska läsa för ett ben, som JSON till webbläsaren; None om marknaden inte går att följa live."""
    start = _utc(x.get("start"))
    if start is None:
        return None
    hemma, _, borta = str(x.get("match", "")).partition(" - ")
    hemma, borta = hemma.strip() or str(x.get("home", "")), borta.strip() or str(x.get("away", ""))
    d = dict(s="nhl" if sport == "hockey" else "fb", start=start.isoformat(), over=_sida(x))
    try:
        d["linje"] = float(x["linje"]) if x.get("linje") is not None else None
    except (TypeError, ValueError):
        d["linje"] = None
    if sport == "hockey":
        from .livemodel import FULLNAME_TO_ABBR as A
        typ = HOCKEYTYP.get(str(x.get("familj") or ""))
        if not typ:
            return None
        h, a = str(x.get("home") or hemma), str(x.get("away") or borta)
        d.update(typ=typ, ha=A.get(h, ""), aa=A.get(a, ""))
        if not (d["ha"] and d["aa"]):
            return None
        if typ == "sog" and x.get("familj") == "shots_team":
            d["sida"] = x.get("lag") if x.get("lag") in ("home", "away") else None
            if d["sida"] is None:
                return None
        if typ.startswith("p_"):
            d["namn"] = str(x.get("deltagare") or "").strip()
            if not d["namn"]:
                return None
    else:
        stat = str(x.get("stat") or "")
        if stat not in ("hornor", "kort", "skott", "sot", "mal", "raddn") or str(x.get("familj")) == "fb_mal_btts":
            return None
        from .lagmarken import skilj
        d.update(typ=stat, sida=x.get("sida") if x.get("sida") in ("home", "away") else None,
                 hn=_livenamn(hemma, x.get("home")), an=_livenamn(borta, x.get("away")),
                 hs=skilj(hemma, x.get("home")), as_=skilj(borta, x.get("away")), liga=str(x.get("liga") or ""))
    d["enhet"] = ENHET.get(d["typ"], "")
    return d


def _status(x: dict) -> str:
    return {"vann": "vann", "forlorade": "forlorade", "ogiltigt": "ogiltigt"}.get(str(x.get("status") or ""), "oppen")


def _benstatus(b: dict, fakt, kombostatus: str) -> str:
    """Ett kombobens läge: ur det faktiska antalet om det finns, annars vann om hela kombon vann."""
    try:
        if fakt is not None and b.get("linje") is not None and _sida(b) is not None:
            return "vann" if (float(fakt) > float(b["linje"])) == _sida(b) else "forlorade"
    except (TypeError, ValueError):
        pass
    return "vann" if kombostatus == "vann" else "oppen"


def poster(udata: Path, sport: str, nu: datetime | None = None, framat_h: float = 0) -> list[dict]:
    """Tips (singlar som visats och kombos) vars match startat de senaste FONSTER_H timmarna, nyast först.

    framat_h: tar också med tips vars match börjar inom så många timmar, märkta vantar=True. Sidan är statisk, så
    de ligger dolda och visas av webbläsaren vid nedsläpp (annars saknades matcher som började efter senaste bygget).

    Varje post: typ, titel, match, start, odds, status, kr, faktiskt, linje, over, live (beskrivning eller None), ben
    (kombo). Bara de singlar som visats som tips tas med, som i Historiken.
    """
    from .dashboard import _rubrik
    from .apifootball_ligor import har as api_har      # live bara i ligor som apifootball ger oss (2026-12-14)
    nu = pd.Timestamp(nu or datetime.now(timezone.utc))
    nu = nu.tz_localize("UTC") if nu.tzinfo is None else nu.tz_convert("UTC")
    if sport == "hockey":
        bok = _las(Path(udata) / "spelbok_mojliga.json")
    else:
        from . import fotbollsfiler as FF
        bok = FF.las_bok(udata)
    kanda = {}                       # faktiskt antal per match och statistik (ett ben i en kombo saknar det ibland)
    for x in bok:
        for b in x.get("ben") or [x]:
            if b.get("faktiskt") is not None:
                kanda[(b.get("home"), b.get("away"), b.get("stat"), b.get("sida"), str(b.get("start"))[:10])] = b["faktiskt"]
    kanda_h = {}                     # hockey: antal ur rättningen av samma spel som singel (kombons ben saknar egen förklaring)
    if sport == "hockey":
        for x in bok:
            if x.get("niva") != "kombo" and x.get("status") in ("vann", "forlorade"):
                f = hockey_faktiskt(x.get("forklaring"))
                if f is not None:
                    kanda_h[(str(x.get("match")), str(x.get("val")), str(x.get("start"))[:10])] = (f, x["status"])
    from .pappersbok import dold
    from .tips import raknas_ej, tackta_singlar
    singlar = tackta_singlar(bok)
    ut = []
    for x in bok:
        kombo = x.get("niva") == "kombo"
        if not (kombo or x.get("tips")) or dold(x):
            continue
        ben = list(x.get("ben") or []) if kombo else [x]
        starter = [t for t in (_utc(b.get("start")) for b in ben) if t is not None]
        if not starter:
            continue
        forst = min(starter)
        if not (nu - pd.Timedelta(hours=FONSTER_H) <= max(starter) and forst <= nu + pd.Timedelta(hours=framat_h)):
            continue
        kr = x.get("utfall") if sport == "hockey" else x.get("vinst")

        def benpost(b, sjalv: bool) -> dict:
            if sport == "hockey":
                fakt = hockey_faktiskt(b.get("forklaring")) if sjalv else None
                singel = None if sjalv else kanda_h.get((str(b.get("match")), str(b.get("val")), str(b.get("start"))[:10]))
                if singel:
                    fakt = singel[0]
            else:
                fakt = b.get("faktiskt")
                if fakt is None:
                    fakt = kanda.get((b.get("home"), b.get("away"), b.get("stat"), b.get("sida"), str(b.get("start"))[:10]))
            st = _status(x) if sjalv else (singel[1] if sport == "hockey" and singel else _benstatus(b, fakt, _status(x)))
            t = _utc(b.get("start"))
            return dict(titel=_rubrik(b), match=str(b.get("match", "")), start=t.isoformat() if t is not None else "",
                        odds=float(b.get("odds") or 0), linje=b.get("linje"), over=_sida(b),
                        faktiskt=float(fakt) if fakt is not None else None, enhet=ENHET.get(
                            HOCKEYTYP.get(str(b.get("familj") or ""), "") if sport == "hockey" else str(b.get("stat") or ""), ""),
                        status=st, live=beskrivning(b, sport) if sport == "hockey" or api_har(b.get("liga")) else None,
                        berattelse=b.get("berattelse"))
        if kombo:
            post = dict(typ="kombo", odds=float(x.get("odds") or 0), status=_status(x), ben=[benpost(b, False) for b in ben])
        else:
            post = dict(typ="singel", **benpost(x, True), dubbel=raknas_ej(x, singlar))
        post.update(vantar=bool(forst > nu and post["status"] == "oppen"),
                    kr=float(kr) if kr is not None and post["status"] != "oppen" else None, forst=forst.isoformat(),
                    sport=sport, id=str(x.get("id") or f"{x.get('tid')}|{x.get('beskrivning') or x.get('val')}"))
        ut.append(post)
    return sorted(ut, key=lambda p: p["forst"], reverse=True)


# ---------------------------------------------------------------- ögonblicksbild från molnkörningen
def nhl_norm(score: dict) -> list[dict]:
    """NHL:s /score/{datum} i sidans form (samma som webbläsaren gör av svaret)."""
    ut = []
    for g in (score or {}).get("games") or []:
        try:
            h, a = g["homeTeam"], g["awayTeam"]
            ut.append(dict(id=int(g["id"]), state=str(g.get("gameState", "")), period=int(g.get("period") or 0),
                           ptyp=str((g.get("periodDescriptor") or {}).get("periodType", "")),
                           klocka=str((g.get("clock") or {}).get("timeRemaining", "")),
                           paus=bool((g.get("clock") or {}).get("inIntermission")), start=str(g.get("startTimeUTC", "")),
                           ha=str(h.get("abbrev", "")), aa=str(a.get("abbrev", "")),
                           hm=h.get("score"), am=a.get("score"), hs=h.get("sog"), as_=a.get("sog")))
        except (KeyError, TypeError, ValueError):
            continue
    return ut


def nhl_spelare(box: dict) -> list[dict]:
    """Spelarnas skott, mål, assist och poäng ur /gamecenter/{id}/boxscore."""
    ut = []
    stats = (box or {}).get("playerByGameStats") or {}
    for sida, nyckel in (("home", "homeTeam"), ("away", "awayTeam")):
        for grupp in ("forwards", "defense"):
            for p in (stats.get(nyckel) or {}).get(grupp) or []:
                namn = (p.get("name") or {}).get("default", "")
                ut.append(dict(namn=str(namn), sida=sida, sog=p.get("sog"), goals=p.get("goals"),
                               assists=p.get("assists"), points=p.get("points")))
    return ut


def fotboll_norm(events) -> list[dict]:
    """apifootball.coms get_events i sidans form (samma som Cloudflare-tjänsten ger)."""
    from .antalsmodell import kort_ur_lista
    from .snabbrattning import STAT
    namn = {"hc": "hornor", "hy": "gula", "hr": "roda", "hs": "skott", "hst": "sot", "rd_h": "raddn"}
    ut = []
    for e in events if isinstance(events, list) else []:
        if not isinstance(e, dict):
            continue
        s = {}
        for x in e.get("statistics") or []:
            kol = STAT.get(x.get("type"))
            if kol and kol[0] in namn and namn[kol[0]] not in s:
                try:
                    s[namn[kol[0]]] = [float(x.get("home")), float(x.get("away"))]
                except (TypeError, ValueError):
                    pass
        # korten ur händelselistan (gula, röda) per lag: statistiken uppdateras i omgångar och saknas ibland helt
        gk, rk = [0, 0], [0, 0]
        for k in e.get("cards") or []:
            if not isinstance(k, dict):
                continue
            i = 0 if str(k.get("home_fault") or "").strip() else 1 if str(k.get("away_fault") or "").strip() else None
            if i is None:
                continue
            typ = str(k.get("card") or "").lower()
            if "red" in typ:
                rk[i] += 1
            elif "yellow" in typ:
                gk[i] += 1
        ut.append(dict(id=str(e.get("match_id", "")), status=str(e.get("match_status", "")),
                       home=str(e.get("match_hometeam_name", "")), away=str(e.get("match_awayteam_name", "")),
                       hm=e.get("match_hometeam_score"), am=e.get("match_awayteam_score"), stat=s,
                       datum=str(e.get("match_date", "")), tid=str(e.get("match_time", "")),
                       liga=str(e.get("league_id", "") or ""), gk=gk, rk=rk,
                       dg=kort_ur_lista(e.get("cards"))[1]))      # spelare med två gula och rött: 3 kort, inte 4
    return ut


def kallans_start(datum, tid) -> pd.Timestamp | None:
    """Avsparken i livekällan i UTC. apifootball.com anger datum och tid i Europe/Berlin (samma som svensk tid)."""
    try:
        t = pd.Timestamp(f"{str(datum).strip()} {str(tid or '').strip() or '12:00'}")
        return t.tz_localize("Europe/Berlin").tz_convert("UTC")
    except (ValueError, TypeError):
        return None


def passar(m: dict, d: dict) -> bool:
    """Är posten m i livekällan (fotboll_norm-form) samma match som d (hn/an, hs/as_, start, liga)?

    Livelistan omfattar alla pågående matcher i världen, så det krävs (granskningen 2026-12-08): samma namn,
    inga dam-, ungdoms- eller reservlag, inga skiljande ord som laget inte har ("Bristol Rovers" mot "Bristol City"),
    samma liga när båda är kända och avspark inom tre timmar."""
    from .fotboll_detalj import LIGA_ID
    from .lagmarken import skilj_ok, ungdom
    from .startelva_live import _samma_lag
    h, a = str(m.get("home") or ""), str(m.get("away") or "")
    if not (h and a) or ungdom(h) or ungdom(a):
        return False
    hn, an = d.get("hn") or [], d.get("an") or []
    nh, na = _norm(h), _norm(a)
    if not ((nh in hn or any(_samma_lag(h, x) for x in hn)) and (na in an or any(_samma_lag(a, x) for x in an))):
        return False
    if d.get("hs") is not None and not skilj_ok(h, d.get("hs") or []):
        return False
    if d.get("as_") is not None and not skilj_ok(a, d.get("as_") or []):
        return False
    lid = LIGA_ID.get(str(d.get("liga") or ""))
    if lid and str(m.get("liga") or "") and str(m.get("liga")) != lid:
        return False
    t, st = kallans_start(m.get("datum"), m.get("tid")), _utc(d.get("start"))
    if t is not None and st is not None and abs(t - st) > pd.Timedelta(hours=3):
        return False
    return True


def pagaende(udata: Path, nu: datetime) -> dict[str, list[dict]]:
    """Livebeskrivningar för ben vars match kan pågå just nu, per sport."""
    nu = pd.Timestamp(nu)
    ut = {}
    for sport in ("hockey", "fotboll"):
        lista = []
        for p in poster(udata, sport, nu):
            for b in p.get("ben") or [p]:
                t = _utc(b["live"]["start"]) if b.get("live") else None
                if t is not None and t <= nu <= t + pd.Timedelta(hours=PAGAR_H[sport]) and b.get("status") == "oppen":
                    lista.append(b["live"])
        ut[sport] = lista
    return ut


def _hamta_json(url: str):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "felodds-privat-analys/0.1"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def hamta(lage: Path, nu: datetime | None = None, hamta_json=None, anropa=None, nyckel: str | None = None) -> bool:
    """Molnkörningen: sparar läget i pågående matcher med tips i data/live.json. Inga anrop när inget pågår.

    NHL kostar inget (öppet API). Fotboll kostar ett anrop mot apifootball.com (bara när ett fotbollstips pågår).
    Kastar aldrig fel vidare. Returnerar True om filen skrevs.
    """
    import os
    nu = nu or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    hamta_json = hamta_json or _hamta_json
    try:
        pag = pagaende(data, nu)
    except Exception as e:          # noqa: BLE001  (sidan ska byggas ändå)
        print(f"Live: kunde inte läsa böckerna ({type(e).__name__}).")
        return False
    if not (pag["hockey"] or pag["fotboll"]):
        return False
    ut = dict(hamtad=nu.isoformat(timespec="seconds"), nhl=[], nhlspelare={}, fotboll=[])
    if pag["hockey"]:
        dagar = sorted({(_utc(d["start"]) - timedelta(hours=h)).strftime("%Y-%m-%d") for d in pag["hockey"] for h in (0, 10)})
        for dag in dagar:
            try:
                ut["nhl"] += nhl_norm(hamta_json(f"{NHL_BAS}/score/{dag}"))
            except Exception as e:  # noqa: BLE001
                print(f"Live: NHL {dag} svarade inte ({type(e).__name__}).")
        behov = {(d["ha"], d["aa"]) for d in pag["hockey"] if d["typ"].startswith("p_")}
        for g in ut["nhl"]:
            if (g["ha"], g["aa"]) in behov and g["state"] not in ("FUT", "PRE"):
                try:
                    ut["nhlspelare"][str(g["id"])] = nhl_spelare(hamta_json(f"{NHL_BAS}/gamecenter/{g['id']}/boxscore"))
                except Exception as e:  # noqa: BLE001
                    print(f"Live: NHL-matchen {g['id']} svarade inte ({type(e).__name__}).")
    if pag["fotboll"]:
        nyckel = nyckel if nyckel is not None else os.environ.get("APIFOOTBALL_KEY", "").strip()
        if nyckel:
            if anropa is None:
                import sys
                sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
                from apifootball_com_test import anropa
            dag = nu.strftime("%Y-%m-%d")
            igar = (nu - timedelta(days=1)).strftime("%Y-%m-%d")
            try:
                ra = anropa(nyckel, action="get_events", match_live="1", **{"from": igar, "to": dag})
                ut["fotboll"] = fotboll_norm(ra)
                # Matchstatistik för tipsmatcherna (händelser, lagstatistik, startelvor), ur samma svar
                from . import fotboll_detalj as FD
                egna = [e for e in (ra if isinstance(ra, list) else []) if isinstance(e, dict) and any(
                    passar(fotboll_norm([e])[0], d) for d in pag["fotboll"])]
                if egna:
                    FD.spara(data, egna, nu)
            except Exception as e:  # noqa: BLE001  (felet kan innehålla adressen: skriv bara typen)
                print(f"Live: fotbollen svarade inte ({type(e).__name__}).")
    (data / LIVEFIL).write_text(json.dumps(ut, ensure_ascii=False), encoding="utf-8")
    return True


def las(udata: Path, nu: datetime | None = None) -> dict:
    """Ögonblicksbilden om den är högst sex timmar gammal, annars tom."""
    try:
        d = json.loads((Path(udata) / LIVEFIL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    t = _utc(d.get("hamtad")) if isinstance(d, dict) else None
    nu = pd.Timestamp(nu or datetime.now(timezone.utc))
    nu = nu.tz_localize("UTC") if nu.tzinfo is None else nu
    return d if t is not None and nu - t <= pd.Timedelta(hours=6) else {}
