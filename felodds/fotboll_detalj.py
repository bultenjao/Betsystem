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
