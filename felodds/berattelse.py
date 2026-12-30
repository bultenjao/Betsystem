"""Spelets berättelse efter matchen (2026-12-10, plan avsnitt 60; användarens önskemål; bara visning).

När ett tips (singel eller kombobén) är rättat sparas hur matchen gick för just det spelet, i fältet `berattelse` på
spelet i boken:

- Hockey: tiden för varje skott på mål (eller mål, poäng, assist för spelarspel) ur NHL:s play-by-play, ett gratis
  anrop per match. Sidan ritar en liten kurva mot linjen och skriver när linjen passerades ("28:e skottet, P3 12:40")
  eller hur nära ett spel kom. Stämmer play-by-playens antal inte med den officiella siffran som spelet rättades mot
  sägs inget om vilket skott som passerade linjen, bara perioderna och kurvan.
- Fotboll: halvtid mot slut ur apifootballs statistik per halvlek (`fotboll_matchdetalj.json`, inga extra anrop) och
  minuterna för kort och mål.

Ingenting här påverkar urval, rättning eller böckernas belopp.
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BAS = "https://api-web.nhle.com/v1"
FONSTER = timedelta(days=21)         # så länge efter start försöker vi (fotbollens detaljer sparas bara 3 dygn)
MAX_FORSOK = 3
HOCKEY_BOCKER = ("spelbok_mojliga.json", "spelbok.json")
HOCKEY_FAM = {"shots_team", "shots_total", "player_shots", "player_points", "player_assists"}
FB_STAT = {"hornor": "Corners", "skott": "Shots Total", "sot": "Shots On Goal"}


def _utc(x) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _hamta(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "felodds-privat-analys/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", s).strip()


def _over(b: dict) -> bool | None:
    if b.get("over") is not None:
        return bool(b["over"])
    u = str(b.get("utfallstyp") or "")
    return True if u.endswith("OVER") else False if u.endswith("UNDER") else None


def _ben(x: dict) -> list[dict]:
    return list(x.get("ben") or []) if x.get("niva") == "kombo" or x.get("ben") else [x]


def _klar(x: dict) -> bool:
    return str(x.get("status") or "") in ("vann", "forlorade")


def _behover(x: dict, b: dict, nu: datetime) -> bool:
    t = _utc(b.get("start"))
    return (_klar(x) and "berattelse" not in b and int(b.get("berattelse_forsok") or 0) < MAX_FORSOK
            and t is not None and nu - FONSTER <= t <= nu)


# ------------------------------------------------------------------ hockey
def _sek(p: dict) -> int | None:
    """Speltid i sekunder från nedsläpp (period n börjar vid 1200·(n−1)); None för straffläggning."""
    pd_ = p.get("periodDescriptor") or {}
    if pd_.get("periodType") == "SO":
        return None
    try:
        m, s = str(p.get("timeInPeriod", "")).split(":")
        nr = int(pd_.get("number"))
    except (TypeError, ValueError):
        return None
    return 1200 * (nr - 1) + min(1200, int(m) * 60 + int(s))


def _spelare(pbp: dict, namn: str) -> int | None:
    """Spelarens id ur matchens trupp: hela namnet, annars ett unikt efternamn med samma initial."""
    n = _norm(namn)
    if not n:
        return None
    spots = [r for r in pbp.get("rosterSpots") or [] if isinstance(r, dict)]

    def hel(r):
        return _norm(f"{(r.get('firstName') or {}).get('default', '')} {(r.get('lastName') or {}).get('default', '')}")
    traff = [r for r in spots if hel(r) == n]
    if not traff:
        delar = n.split()
        traff = [r for r in spots if _norm((r.get("lastName") or {}).get("default", "")) == delar[-1]
                 and hel(r)[:1] == n[:1]]
    return int(traff[0]["playerId"]) if len(traff) == 1 else None


def hockey_serie(pbp: dict, b: dict) -> dict | None:
    """Tiderna (sekunder från nedsläpp) för de händelser spelet räknade, perioderna och matchens längd."""
    fam = str(b.get("familj") or "")
    hid, aid = (pbp.get("homeTeam") or {}).get("id"), (pbp.get("awayTeam") or {}).get("id")
    if fam == "shots_team":
        lag = {hid} if b.get("lag") == "home" else {aid} if b.get("lag") == "away" else set()
    else:
        lag = {hid, aid}
    pid = _spelare(pbp, b.get("deltagare") or "") if fam.startswith("player_") else None
    if fam.startswith("player_") and pid is None:
        return None
    if not lag:
        return None
    tider, slut = [], 3600
    for p in pbp.get("plays") or []:
        typ, d = p.get("typeDescKey"), p.get("details") or {}
        t = _sek(p)
        if t is None:
            continue
        slut = max(slut, t)
        if fam in ("shots_team", "shots_total"):
            ok = typ in ("shot-on-goal", "goal") and d.get("eventOwnerTeamId") in lag
        elif fam == "player_shots":
            ok = (typ == "shot-on-goal" and d.get("shootingPlayerId") == pid) or (typ == "goal" and d.get("scoringPlayerId") == pid)
        elif fam == "player_assists":
            ok = typ == "goal" and pid in (d.get("assist1PlayerId"), d.get("assist2PlayerId"))
        else:      # poäng
            ok = typ == "goal" and pid in (d.get("scoringPlayerId"), d.get("assist1PlayerId"), d.get("assist2PlayerId"))
        if ok:
            tider.append(t)
    tider.sort()
    perioder = 3 if slut <= 3600 else 3 + -(-(slut - 3600) // 1200)
    per = [0] * perioder
    for t in tider:
        per[min(perioder - 1, max(0, t - 1) // 1200)] += 1
    return dict(k="nhl", t=tider, slut=slut, per=per)


def _hockey_game(score: dict, ha: str, aa: str, start: datetime) -> int | None:
    for g in (score or {}).get("games") or []:
        if (g.get("homeTeam") or {}).get("abbrev") == ha and (g.get("awayTeam") or {}).get("abbrev") == aa:
            t = _utc(g.get("startTimeUTC"))
            if t is None or abs((t - start).total_seconds()) <= 6 * 3600:
                return int(g["id"])
    return None


def hockey(lage: Path, nu: datetime | None = None, hamta=None) -> int:
    """Lägger berättelsen på rättade hockeytips. Returnerar antal ben som fick en berättelse."""
    from .livelage import beskrivning, hockey_faktiskt
    from .spelbok import Spelbok
    nu = nu or datetime.now(timezone.utc)
    hamta = hamta or _hamta
    data = Path(lage) / "data"
    n = 0
    score: dict[str, dict] = {}
    pbps: dict[int, dict | None] = {}
    for namn in HOCKEY_BOCKER:
        if not (data / namn).exists():
            continue
        sb = Spelbok.load(data / namn)
        andrat = False
        for x in sb.spel:
            if not (x.get("tips") or x.get("niva") == "kombo" or namn == "spelbok.json"):
                continue
            for b in _ben(x):
                if str(b.get("familj") or "") not in HOCKEY_FAM or not _behover(x, b, nu):
                    continue
                lv, start = beskrivning(b, "hockey"), _utc(b.get("start"))
                gid = None
                for dag in sorted({(start - timedelta(days=d)).strftime("%Y-%m-%d") for d in (0, 1)}):
                    if dag not in score:
                        try:
                            score[dag] = hamta(f"{BAS}/score/{dag}")
                        except Exception:
                            score[dag] = {}
                    gid = gid or (_hockey_game(score[dag], lv["ha"], lv["aa"], start) if lv else None)
                pbp = None
                if gid is not None:
                    if gid not in pbps:
                        try:
                            pbps[gid] = hamta(f"{BAS}/gamecenter/{gid}/play-by-play")
                        except Exception:
                            pbps[gid] = None
                    pbp = pbps[gid]
                ber = hockey_serie(pbp, b) if pbp and pbp.get("gameState") in ("OFF", "FINAL") else None
                if ber is None:
                    b["berattelse_forsok"] = int(b.get("berattelse_forsok") or 0) + 1
                else:
                    fakt = hockey_faktiskt(b.get("forklaring") if b is x else None)
                    if fakt is None and b.get("faktiskt") is not None:
                        fakt = float(b["faktiskt"])
                    ber["off"] = fakt
                    ber["ok"] = fakt is not None and int(fakt) == len(ber["t"])
                    b["berattelse"] = ber
                    b.pop("berattelse_forsok", None)
                    n += 1
                andrat = True
        if andrat:
            sb.save()
    return n


# ------------------------------------------------------------------ fotboll
def _minut(t) -> float | None:
    m = re.match(r"\s*(\d+)(?:\s*\+\s*(\d+))?", str(t or ""))
    if not m:
        return None
    return float(m.group(1)) + (min(9, int(m.group(2))) / 10 if m.group(2) else 0.0)


def _statvarde(stat, typ: str, sida: str | None) -> float | None:
    for rad in stat or []:
        if isinstance(rad, list) and len(rad) >= 3 and rad[0] == typ:
            try:
                h, a = float(str(rad[1]).replace("%", "")), float(str(rad[2]).replace("%", ""))
            except (TypeError, ValueError):
                return None
            return h if sida == "home" else a if sida == "away" else h + a
    return None


def fotboll_serie(m: dict, b: dict) -> dict | None:
    """Halvtid och slut för spelets statistik, och minuterna för kort och mål."""
    stat, sida = str(b.get("stat") or ""), b.get("sida") if b.get("sida") in ("home", "away") else None
    s = {"home": "h", "away": "a"}.get(sida)
    minuter = None
    if stat == "mal":
        try:
            hh, ha_, sh, sa = (float(m.get(k)) for k in ("hth", "hta", "hm", "am"))
        except (TypeError, ValueError):
            return None
        h1 = hh if sida == "home" else ha_ if sida == "away" else hh + ha_
        hel = sh if sida == "home" else sa if sida == "away" else sh + sa
        minuter = sorted(x for x in (_minut(g.get("t")) for g in m.get("mal") or [] if s is None or g.get("s") == s)
                         if x is not None)
    elif stat == "kort":
        kort = [k for k in m.get("kort") or [] if isinstance(k, dict) and (s is None or k.get("s") == s)]
        # som hos Unibet: gult 1, rött 2, och ett andra gult som ger rött räknas inte för sig (högst 3 per spelare)
        vikter, gula, roda = [], set(), {(k.get("s"), k.get("n")) for k in kort if "r" in str(k.get("k"))}
        for k in kort:
            vem = (k.get("s"), k.get("n"))
            if "r" in str(k.get("k")):
                vikter.append(2)
            else:
                vikter.append(0 if vem in gula and vem in roda else 1)
                gula.add(vem)
        minuter = sorted(x for k, v in zip(kort, vikter) for x in [_minut(k.get("t"))] * v if x is not None)
        def forsta(k) -> bool:
            h = str(k.get("h") or "")
            return "1st" in h if h else (_minut(k.get("t")) or 99.0) < 46
        h1 = float(sum(v for k, v in zip(kort, vikter) if forsta(k)))
        hel = float(sum(vikter))
    elif stat in FB_STAT:
        h1, hel = _statvarde(m.get("stat1"), FB_STAT[stat], sida), _statvarde(m.get("stat"), FB_STAT[stat], sida)
    else:
        return None
    if h1 is None or hel is None or h1 > hel:
        return None
    ut = dict(k="fb", h1=h1, slut=hel)
    if minuter is not None:
        ut["min"] = minuter
    return ut


def _fotbollsmatch(detalj: dict, snabb: list[dict], b: dict) -> dict | None:
    from .snabbrattning import _samma_lag
    dag = str(b.get("start") or "")[:10]
    for r in snabb:
        if (r.get("liga"), r.get("home"), r.get("away")) == (b.get("liga"), b.get("home"), b.get("away")) \
                and abs((datetime.fromisoformat(str(r.get("datum"))[:10]) - datetime.fromisoformat(dag)).days) <= 1:
            m = detalj.get(str(r.get("match_id")))
            if m:
                return m
    hemma, borta = (str(b.get("match", "")).split(" - ") + ["", ""])[:2]
    for m in detalj.values():
        if not isinstance(m, dict) or not str(m.get("datum", "")):
            continue
        try:
            nara = abs((datetime.fromisoformat(str(m["datum"])[:10]) - datetime.fromisoformat(dag)).days) <= 1
        except ValueError:
            continue
        if nara and _samma_lag(str(m.get("home")), hemma, b.get("home")) and _samma_lag(str(m.get("away")), borta, b.get("away")):
            return m
    return None


def fotboll(lage: Path, nu: datetime | None = None) -> int:
    """Lägger berättelsen på rättade fotbollstips ur sparad matchstatistik. Inga anrop."""
    from . import fotbollsfiler as FF
    from . import fotboll_detalj as FD
    nu = nu or datetime.now(timezone.utc)
    data = Path(lage) / "data"
    try:
        detalj = json.loads((data / FD.FIL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    try:
        snabb = json.loads((data / "fotboll_snabbresultat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        snabb = []
    if not isinstance(detalj, dict):
        return 0
    spel = FF.las_bok(data)
    n, andrat = 0, False
    for x in spel:
        if not (x.get("tips") or x.get("niva") == "kombo"):
            continue
        for b in _ben(x):
            if not _behover(x, b, nu) or b.get("familj") == "fb_mal_btts":
                continue
            m = _fotbollsmatch(detalj, snabb if isinstance(snabb, list) else [], b)
            if not m or str(m.get("status", "")).lower() != "finished":
                continue      # detaljen kommer senare; inget försök räknas
            ber = fotboll_serie(m, b)
            if ber is None:
                b["berattelse_forsok"] = int(b.get("berattelse_forsok") or 0) + 1
            else:
                fakt = b.get("faktiskt")
                ber["off"] = float(fakt) if fakt is not None else ber["slut"]
                b["berattelse"] = ber
                b.pop("berattelse_forsok", None)
                n += 1
            andrat = True
    if andrat:
        FF.spara_bok(data, spel)
    return n


def uppdatera(lage: Path, nu: datetime | None = None, hamta=None) -> int:
    """Båda sporterna. Kastar aldrig fel vidare för en sport."""
    n = 0
    for f in (lambda: hockey(lage, nu, hamta), lambda: fotboll(lage, nu)):
        try:
            n += f()
        except Exception as e:
            print(f"Berättelsen kunde inte sparas ({type(e).__name__}).")
    return n


# ------------------------------------------------------------------ text och kurva
def _tid(t: int) -> str:
    n = max(0, t - 1) // 1200
    r = t - 1200 * n
    return f"{'P' + str(n + 1) if n < 3 else 'förlängning'} {r // 60}:{r % 60:02d}"


def _antal(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}".replace(".", ",")


def _ordning(n: int) -> str:
    return f"{n}:{'a' if n % 10 in (1, 2) and n % 100 not in (11, 12) else 'e'}"


def text(ber: dict | None, linje, over: bool | None, enhet: str = "") -> str:
    """En mening om hur spelet avgjordes. Tom sträng om underlaget saknas."""
    if not ber or linje is None or over is None:
        return ""
    try:
        linje = float(linje)
    except (TypeError, ValueError):
        return ""
    grans = int(linje) + 1                      # så många behövs för över (linjerna är x,5)
    if ber.get("off") is not None:
        slut = float(ber["off"])
    else:
        slut = float(len(ber.get("t") or []) if ber.get("k") == "nhl" else ber.get("slut") or 0)
    enhet = enhet or "skott på mål"
    delar = []
    if ber.get("k") == "nhl":
        t = ber.get("t") or []
        tak = grans - 1
        ord_ = "skottet" if "skott" in enhet else {"mål": "målet", "poäng": "poängen", "assist": "assisten"}.get(enhet, enhet)
        if slut > linje and ber.get("ok") and len(t) >= grans:
            delar.append(f"Linjen passerades med {_ordning(grans)} {ord_}, {_tid(t[grans - 1])}.")
        elif slut == grans and over:
            delar.append(f"Slutade {_antal(slut)}, precis de {grans} som behövdes.")
        elif slut > linje and over:
            delar.append(f"Slutade {_antal(slut)}, {_antal(slut - grans)} fler än de {grans} som behövdes.")
        elif slut > linje:
            delar.append(f"Slutade {_antal(slut)}, {_antal(slut - tak)} över taket på {tak}.")
        elif over:
            delar.append(f"Slutade {_antal(slut)}, {_antal(grans - slut)} från de {grans} som behövdes.")
        elif slut == tak:
            delar.append(f"Slutade {_antal(slut)}, precis på taket.")
        else:
            delar.append(f"Slutade {_antal(slut)}, {_antal(tak - slut)} under taket på {tak}.")
        per = ber.get("per") or []
        if per and ber.get("ok"):      # stämmer inte play-by-play med den officiella siffran visas inga periodtal
            namn = ["P1", "P2", "P3"] + ["förl."] * max(0, len(per) - 3)
            delar.append("Per period: " + " · ".join(f"{namn[i]} {v}" for i, v in enumerate(per) if i < 3 or v) + ".")
    else:
        h1 = float(ber.get("h1") or 0)
        delar.append(f"Halvtid {_antal(h1)}, slut {_antal(slut)}.")
        mins = ber.get("min")
        if slut > linje:
            if mins and len(mins) == int(slut) and len(mins) >= grans:
                m = mins[grans - 1]
                mtxt = f"{int(m)}+{round((m - int(m)) * 10)}" if m != int(m) else str(int(m))
                delar.append(f"Linjen passerades i minut {mtxt}.")
            else:
                delar.append("Linjen passerades redan i första halvlek." if h1 > linje else "Linjen passerades i andra halvlek.")
        elif over:
            delar.append(f"{_antal(grans - slut)} från de {grans} som behövdes.")
        elif slut == grans - 1:
            delar.append("Precis på taket.")
        else:
            delar.append(f"{_antal(grans - 1 - slut)} under taket på {grans - 1}.")
    return " ".join(delar)


def svg(ber: dict | None, linje, over: bool | None, vann: bool | None = None) -> str:
    """Liten kurva: antalet över matchen mot linjen (streckad). Tom sträng utan underlag."""
    if not ber or linje is None:
        return ""
    try:
        linje = float(linje)
    except (TypeError, ValueError):
        return ""
    W, H, P = 240.0, 44.0, 3.0
    if ber.get("k") == "nhl":
        t, slut = list(ber.get("t") or []), max(3600, int(ber.get("slut") or 3600))
        topp = max(linje + 1, len(t) + 1)
        def x(s): return P + (W - 2 * P) * s / slut
        def y(v): return H - P - (H - 2 * P) * v / topp
        pkt, v = [f"{x(0):.1f},{y(0):.1f}"], 0
        for s in t:
            pkt.append(f"{x(s):.1f},{y(v):.1f}")
            v += 1
            pkt.append(f"{x(s):.1f},{y(v):.1f}")
        pkt.append(f"{x(slut):.1f},{y(v):.1f}")
        delare = [x(s) for s in (1200, 2400, 3600) if s < slut]
        grans = int(linje) + 1
        prick = (x(t[grans - 1]), y(grans)) if ber.get("ok") and len(t) >= grans else None
    else:
        h1, hel = float(ber.get("h1") or 0), float(ber.get("off") if ber.get("off") is not None else ber.get("slut") or 0)
        topp = max(linje + 1, hel + 1)
        def x(s): return P + (W - 2 * P) * s / 90.0
        def y(v): return H - P - (H - 2 * P) * v / topp
        mins = ber.get("min")
        if mins and len(mins) == int(hel):
            pkt, v = [f"{x(0):.1f},{y(0):.1f}"], 0
            for m in mins:
                mm = min(90.0, m)
                pkt.append(f"{x(mm):.1f},{y(v):.1f}")
                v += 1
                pkt.append(f"{x(mm):.1f},{y(v):.1f}")
            pkt.append(f"{x(90):.1f},{y(v):.1f}")
        else:
            pkt = [f"{x(0):.1f},{y(0):.1f}", f"{x(45):.1f},{y(h1):.1f}", f"{x(90):.1f},{y(hel):.1f}"]
        grans = int(linje) + 1
        prick = (x(min(90.0, mins[grans - 1])), y(grans)) if mins and len(mins) == int(hel) and len(mins) >= grans else None
        delare = [x(45)]
    klass = "" if vann is None else (" vann" if vann else " forl")
    ly = y(linje)
    return (f"<svg class='berk{klass}' viewBox='0 0 {W:.0f} {H:.0f}' aria-hidden='true'>"
            + "".join(f"<line class='berd' x1='{d:.1f}' x2='{d:.1f}' y1='{P}' y2='{H - P}'/>" for d in delare)
            + f"<line class='berl' x1='{P}' x2='{W - P}' y1='{ly:.1f}' y2='{ly:.1f}'/>"
            + f"<polyline class='berp' points='{' '.join(pkt)}'/>"
            + (f"<circle class='berc' cx='{prick[0]:.1f}' cy='{prick[1]:.1f}' r='2.6'/>" if prick else "") + "</svg>")
