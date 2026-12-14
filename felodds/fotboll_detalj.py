"""Matchstatistik för fotbollens tipsmatcher (2026-12-07, användarens önskemål; bara visning).

apifootball.coms get_events har händelser (mål med assist, kort, byten), lagstatistik per match och halvlek och
startelvor. Vi hämtar redan sådana svar på tre ställen: bevakningen av startelvan (före avspark), ögonblicksbilden
under matchen (`livelage.hamta`) och snabbrättningen (efter slutsignalen). Här sparas matchen i sidans form i
`data/fotboll_matchdetalj.json`, så att sidan kan visa Översikt, Lag och Startelvor utan ett enda extra anrop.
Samma form ger Cloudflare-tjänsten under matchen (`live/worker.js`, vägen /fotboll/<id>). Nyckeln sparas aldrig.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIL = "fotboll_matchdetalj.json"
BEHALL_DAGAR = 3


def _txt(x) -> str:
    return str(x if x is not None else "").strip()


def _tal(x):
    try:
        return float(str(x).replace("%", "").strip())
    except (TypeError, ValueError):
        return None


def statistik(lista) -> list[list]:
    """[[typ, hemma, borta], ...] i källans ordning. Källan upprepar vissa rader (t.ex. Corners, Ball Possession):
    den senare raden gäller om den första är tom (bollinnehav 0 % mot 0 %), annars den första.

    Undantag: bollinnehavet tas från den sista icke-tomma raden. Källan har två bollinnehav; det första (i blocket med
    hörnor och anfall) avviker i 21 % av 11 769 avslutade matcher och kan visa 10 % mot 90 % (West Ham–Middlesbrough
    2026-12-08), medan det sista ligger inom 2 procentenheter från passningsandelen i 99 % av matcherna."""
    ut: dict[str, list] = {}
    for x in lista or []:
        if not isinstance(x, dict):
            continue
        typ, h, a = _txt(x.get("type")), _txt(x.get("home")), _txt(x.get("away"))
        if not typ:
            continue
        tom = (_tal(h) or 0) + (_tal(a) or 0) == 0
        if typ not in ut or (ut[typ][3] and not tom) or (typ == "Ball Possession" and not tom):
            ut[typ] = [typ, h, a, tom]
    return [v[:3] for v in ut.values()]


def _spelare(lista) -> list[list]:
    return [[_txt(p.get("lineup_number")), _txt(p.get("lineup_player")), _txt(p.get("lineup_position"))]
            for p in lista or [] if isinstance(p, dict) and _txt(p.get("lineup_player"))]


def detalj(e: dict) -> dict:
    """En match från get_events i sidans form (samma som Cloudflare-tjänsten ger)."""
    mal, kort, byten = [], [], []
    for g in e.get("goalscorer") or []:
        if not isinstance(g, dict):
            continue
        sida = "h" if _txt(g.get("home_scorer")) else "a" if _txt(g.get("away_scorer")) else ""
        if not sida:
            continue
        pre = "home" if sida == "h" else "away"
        mal.append(dict(t=_txt(g.get("time")), s=sida, n=_txt(g.get(f"{pre}_scorer")), a=_txt(g.get(f"{pre}_assist")),
                        sc=_txt(g.get("score")), i=_txt(g.get("info")), h=_txt(g.get("score_info_time"))))
    for k in e.get("cards") or []:
        if not isinstance(k, dict):
            continue
        sida = "h" if _txt(k.get("home_fault")) else "a" if _txt(k.get("away_fault")) else ""
        typ = _txt(k.get("card")).lower()
        if not sida or not typ:
            continue
        kort.append(dict(t=_txt(k.get("time")), s=sida, n=_txt(k.get("home_fault" if sida == "h" else "away_fault")),
                         k="r" if "red" in typ and "yellow" not in typ else "yr" if "red" in typ else "y",
                         h=_txt(k.get("score_info_time"))))
    sub = e.get("substitutions") or {}
    for sida, nyckel in (("h", "home"), ("a", "away")):
        for b in (sub.get(nyckel) if isinstance(sub, dict) else None) or []:
            if not isinstance(b, dict):
                continue
            ut_, _, in_ = _txt(b.get("substitution")).partition("|")
            if ut_.strip() or in_.strip():
                byten.append(dict(t=_txt(b.get("time")), s=sida, ut=ut_.strip(), inn=in_.strip()))
    lu = e.get("lineup") or {}
    elva = {}
    for sida, nyckel in (("h", "home"), ("a", "away")):
        x = (lu.get(nyckel) if isinstance(lu, dict) else None) or {}
        tr = x.get("coach") or []
        elva[sida] = dict(start=_spelare(x.get("starting_lineups")), byten=_spelare(x.get("substitutes")),
                          tranare=_txt(tr[0].get("lineup_player")) if tr and isinstance(tr[0], dict) else "")
    return dict(id=_txt(e.get("match_id")), status=_txt(e.get("match_status")), datum=_txt(e.get("match_date")),
                tid=_txt(e.get("match_time")), home=_txt(e.get("match_hometeam_name")), away=_txt(e.get("match_awayteam_name")),
                hm=_txt(e.get("match_hometeam_score")), am=_txt(e.get("match_awayteam_score")),
                hth=_txt(e.get("match_hometeam_halftime_score")), hta=_txt(e.get("match_awayteam_halftime_score")),
                sys=[_txt(e.get("match_hometeam_system")), _txt(e.get("match_awayteam_system"))],
                domare=_txt(e.get("match_referee")), arena=_txt(e.get("match_stadium")),
                mal=mal, kort=kort, byten=byten, stat=statistik(e.get("statistics")),
                stat1=statistik(e.get("statistics_1half")), elva=elva)


# apifootball.coms liga-id för de sex ligorna (samma som data/fotboll_startelva_ligor.json, kontrollerat 2026-12-08)
LIGA_ID = {"E1": "153", "SP1": "302", "F1": "168", "E0": "152", "I1": "207", "D1": "175"}
STATUS = "fotboll_dag_status.json"     # hur senaste hämtningen av slutlägen gick (bara antal och feltyp)
SLUT_STATUS = ("finished", "after et", "after pen", "postp", "canc", "aband", "award")


def las(udata: Path) -> dict:
    try:
        d = json.loads((Path(udata) / FIL).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def spara(data: Path, handelser, now: datetime | None = None) -> int:
    """Lägger in matcherna (råa get_events-poster) i filen, nyast vinner. Gamla matcher rensas. Returnerar antal.
    Kastar aldrig fel vidare: sidan och rättningen ska fungera ändå."""
    try:
        now = now or datetime.now(timezone.utc)
        alla = las(data)
        n = 0
        for e in handelser or []:
            if not isinstance(e, dict) or not _txt(e.get("match_id")):
                continue
            d = detalj(e)
            gammal = alla.get(d["id"]) or {}
            # en senare hämtning utan startelva (t.ex. under matchen) ska inte radera en känd elva
            for s in ("h", "a"):
                if not d["elva"][s]["start"] and ((gammal.get("elva") or {}).get(s) or {}).get("start"):
                    d["elva"][s] = gammal["elva"][s]
            d["sparad"] = now.isoformat(timespec="seconds")
            alla[d["id"]] = d
            n += 1
        grans = (now - timedelta(days=BEHALL_DAGAR)).strftime("%Y-%m-%d")
        alla = {k: v for k, v in alla.items() if str(v.get("datum") or "9999") >= grans}
        (Path(data) / FIL).write_text(json.dumps(alla, ensure_ascii=False), encoding="utf-8")
        return n
    except Exception as fel:        # noqa: BLE001
        print(f"Matchstatistik för fotboll: kunde inte spara ({type(fel).__name__}).")
        return 0


def uppdatera_dag(udata: Path, nu: datetime | None = None, nyckel: str | None = None, anropa=None) -> int:
    """Slutresultat och slutstatistik för alla startade matcher i de sex ligorna (2026-12-08, granskningen): livelistan
    tappar en match en stund efter slutsignalen, och utan tips följdes matchen inte av molnkörningarna, så sidan kunde
    visa en spelad match som kommande. Ett anrop per liga (get_events med league_id för matchernas datum) och bara för
    ligor där någon startad match saknar slutläge i filen. Utan liga gav anropet alla matcher i världen för två dagar,
    vilket inte hann komma fram (Blackburn–Norwich saknade händelser efter slutsignalen). Hur det gick sparas i
    STATUS (aldrig nyckeln). Returnerar antal sparade matcher."""
    import os
    import pandas as pd
    from . import lagmarken as LM
    from .apifootball_ligor import har as api_har      # bara ligor som apifootball ger oss (2026-12-14)
    from .livelage import _norm, fotboll_norm, passar
    try:
        nu = pd.Timestamp(nu or datetime.now(timezone.utc))
        nu = nu.tz_localize("UTC") if nu.tzinfo is None else nu
        k = json.loads((Path(udata) / "kommande.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    behov = []
    for del_ in ("fotboll_startade", "fotboll"):
        for kod, lista in ((k.get(del_) or {}) if isinstance(k, dict) else {}).items():
            for m in lista or []:
                try:
                    st = pd.Timestamp(m["start"])
                except (KeyError, ValueError, TypeError):
                    continue
                st = st.tz_localize("UTC") if st.tzinfo is None else st
                if nu - pd.Timedelta(hours=12) <= st <= nu - pd.Timedelta(minutes=105) and api_har(kod):
                    behov.append(dict(hn=LM.livenamn(m.get("home")), an=LM.livenamn(m.get("away")), hs=LM.skilj(m.get("home")),
                                      as_=LM.skilj(m.get("away")), liga=kod, start=st.isoformat()))
    if not behov:
        return 0
    sparade = [dict(home=v.get("home"), away=v.get("away"), datum=v.get("datum"), tid=v.get("tid"), status=v.get("status"))
               for v in las(udata).values()]
    behov = [d for d in behov if not any(passar(m, d) and str(m.get("status") or "").strip().lower().startswith(SLUT_STATUS)
                                         for m in sparade)]
    if not behov:
        return 0
    nyckel = nyckel if nyckel is not None else os.environ.get("APIFOOTBALL_KEY", "").strip()
    if not nyckel:
        return 0
    if anropa is None:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from apifootball_com_test import anropa
    egna, logg = [], []
    for kod in sorted({d["liga"] for d in behov if d["liga"] in LIGA_ID}):
        dagar = sorted({pd.Timestamp(d["start"]).tz_convert("Europe/Berlin").strftime("%Y-%m-%d") for d in behov if d["liga"] == kod})
        try:
            ra = anropa(nyckel, action="get_events", league_id=LIGA_ID[kod], **{"from": dagar[0], "to": dagar[-1]})
        except Exception as fel:        # noqa: BLE001  (felet kan innehålla adressen: skriv bara typen)
            ra = {"fel": type(fel).__name__}
        if not isinstance(ra, list):
            logg.append(dict(liga=kod, fel=str((ra or {}).get("fel") if isinstance(ra, dict) else type(ra).__name__)[:80]))
            continue
        tr = [e for e in ra if isinstance(e, dict) and any(passar(fotboll_norm([e])[0], d) for d in behov if d["liga"] == kod)]
        logg.append(dict(liga=kod, svar=len(ra), traffar=len(tr)))
        egna += tr
    try:
        (Path(udata) / STATUS).write_text(json.dumps(dict(tid=nu.isoformat(), behov=len(behov), ligor=logg),
                                                     ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return spara(udata, egna, nu.to_pydatetime()) if egna else 0
