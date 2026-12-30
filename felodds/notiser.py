"""Notiser till telefonen via ntfy (plan avsnitt 53). Bara information; ändrar aldrig vilka spel som väljs.

Händelser: nya singlar och kombos efter en uppladdning, linjen eller oddset har flyttat för ett visat tips (en ny
uppladdning visar Unibets pris nu), startelvan är ute för en fotbollssingel, ett tips är avgjort (med utfallet och hur
det avgjordes), påminnelse att ladda upp NHL-filer kl. 19 svensk tid, den
automatiska Unibet-hämtningen nekades, misslyckades eller blev inte av, och en morgonsammanfattning efter kl. 10. Varje
notis har en kort rubrik, en rad text och en ikon (ntfy-taggar, 2026-12-10). Allt skickas bara under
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

from . import januari as JAN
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
    """Odds med två decimaler och punkt, som på sidan och hos spelbolagen."""
    return f"{float(v or 0):.2f}"


def _ben(b: dict) -> str:
    return _rubrik(b)


def _kr(v: float) -> str:
    return f"{v:+.0f} kr".replace("-", "−")


def _rubrik(x: dict) -> str:
    from .dashboard import _rubrik as r
    return r(x)


def _matchkort(match) -> str:
    """"Anaheim Ducks–Minnesota Wild": matchen med tankstreck, som på sidan."""
    delar = [d.strip() for d in str(match or "").split(" - ")]
    return "–".join(delar) if len(delar) == 2 else str(match or "")


def _utfall(x: dict, sport: str) -> str:
    """"31 skott på mål" ur rättningen, för en avgjord singel."""
    from .livelage import ENHET, HOCKEYTYP, hockey_faktiskt
    from .tips import _tal as tal
    if sport == "hockey":
        fakt, enhet = hockey_faktiskt(x.get("forklaring")), ENHET.get(HOCKEYTYP.get(str(x.get("familj") or ""), ""), "")
    else:
        fakt, enhet = x.get("faktiskt"), ENHET.get(str(x.get("stat") or ""), "")
    return f"{tal(float(fakt))} {enhet}".strip() if fakt is not None else ""


def _historia(x: dict, sport: str) -> str:
    """Det viktigaste i spelets berättelse ("Linjen passerades med 28:e skottet, P3 12:40")."""
    from . import berattelse as BR
    from .livelage import ENHET, HOCKEYTYP, _sida
    if not x.get("berattelse"):
        return ""
    typ = HOCKEYTYP.get(str(x.get("familj") or ""), "") if sport == "hockey" else str(x.get("stat") or "")
    meningar = [m.rstrip(".") for m in BR.text(x["berattelse"], x.get("linje"), _sida(x), ENHET.get(typ, "")).split(". ") if m]
    if x["berattelse"].get("k") == "fb":          # fotbollens första mening (halvtid och slut) upprepar bara antalet
        meningar = meningar[1:]
    return meningar[0] if meningar else ""


def _bocker(udata: Path) -> list[dict]:
    """Tips och kombos ur filböckerna (hockey och fotboll) som avgjorts: (id, titel, status, kr, avgjord, detalj)."""
    from .pappersbok import dold
    ut = []
    for sport, fil, krfalt in (("fotboll", "spelbok_fotboll.json", "vinst"), ("hockey", "spelbok_mojliga.json", "utfall")):
        for x in (_json(udata / fil) or {}).get("spel") or []:
            if x.get("aterstalld") or dold(x):        # återställda i efterhand och dolda från en tidigare period: ingen notis
                continue
            if not ((x.get("tips") or x.get("niva") == "kombo") and x.get("status") in ("vann", "forlorade")):
                continue
            kombo = x.get("niva") == "kombo"
            titel = " + ".join(_rubrik(b) for b in x.get("ben") or []) if kombo else _rubrik(x)
            id_ = f"f|{x.get('id')}" if sport == "fotboll" else f"h|{x.get('tid')}|{x.get('beskrivning')}"
            detalj = "" if kombo else " · ".join(t for t in (_utfall(x, sport), _historia(x, sport)) if t)
            ut.append(dict(id=id_, titel=titel, vann=x["status"] == "vann", kr=float(x.get(krfalt) or 0),
                           avgjord=x.get("avgjord"), start=x.get("start"), omrattad=x.get("omrattad"), sport=sport,
                           kombo=kombo, detalj=detalj))
    return ut


def _att_ladda(udata: Path, now: datetime) -> tuple[int, int, dict]:
    """(NHL-matcher ikväll som inte är inne, alla NHL-matcher ikväll, {liga: kvar} för dagens fotboll)."""
    from . import kommande as K
    d = K.las(udata)
    if not d:
        return 0, 0, {}
    nu = pd.Timestamp(now)
    ikvall = [m for m in d.get("nhl") or [] if (_ts(m["start"]) - pd.Timedelta(hours=10)).date() == nu.date() and _ts(m["start"]) > nu]
    fot = {}
    for kod, matcher in (d.get("fotboll") or {}).items():
        kvar = [m for m in matcher if not m["inne"] and nu < _ts(m["start"]) and K.pa_matchdagen(m["start"], "fotboll", now)]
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
    # den automatiska hämtningen från Unibet nekades, misslyckades eller blev inte av (plan avsnitt 65); står först
    from scripts import unibet_hamta
    pa = os.environ.get("UNIBET_HAMTNING", "").strip().lower() != "nej"
    ut = [dict(x, taggar="warning") for x in unibet_hamta.problem(unibet_hamta.las_logg(udata), now, pa)]
    from . import modellkoll       # modellen räknade utan något av det den är prövad med (2026-12-30)
    ut += modellkoll.handelser(udata, now)
    # nya singlar och kombos ur de uppladdade filerna (bara matcher som inte har startat)
    for sport, fil, kombonyckel in (("Hockey", "senaste_matchdag.json", "tipskombos"), ("Fotboll", "fotboll_marknad.json", "kombos")):
        d = _json(udata / fil) or {}
        ikon = "ice_hockey" if sport == "Hockey" else "soccer"
        for x in d.get("tips") or []:
            t = _ts(x.get("start"))
            if t is not None and t > nu:
                ut.append(dict(nyckel=f"singel|{x.get('match')}|{x.get('val')}", titel=f"Ny singel · {_rubrik(x)}",
                               text=f"{_tal(x.get('odds'))} · {_matchkort(x.get('match'))} · "
                                    f"{'nedsläpp' if sport == 'Hockey' else 'avspark'} {t.tz_convert(STHLM):%H:%M} · "
                                    f"ta inte under {_tal(x.get('lagsta_odds'))}", taggar=f"dart,{ikon}"))
            nuet = x.get("nu") or {}
            if t is not None and t > nu and nuet.get("hall") in ("vart", "mot"):
                try:
                    nl, no, linje, odds = float(nuet["linje"]), float(nuet["odds"]), float(x["linje"]), float(x["odds"])
                except (KeyError, TypeError, ValueError):
                    continue
                from .tips import FLYTT_ODDS, _tal as tal
                flyttad = abs(nl - linje) > 1e-9
                if flyttad or abs(no - odds) >= FLYTT_ODDS:
                    vart = nuet["hall"] == "vart"
                    under = (not flyttad and x.get("lagsta_odds") and no < float(x["lagsta_odds"]) - 1e-9)
                    # en notis per ny linje, och för oddset på samma linje en per riktning (annars blir det tjatigt)
                    ut.append(dict(nyckel=(f"linje|{x.get('match')}|{x.get('val')}|{nl:g}" if flyttad
                                           else f"odds|{x.get('match')}|{x.get('val')}|{nuet['hall']}"),
                                   titel=f"{'Linjen har flyttat' if flyttad else 'Oddset har ändrats'} · {_rubrik(x)}",
                                   text=f"Unibet nu {tal(nl)} till {_tal(no)} · {'åt vårt håll' if vart else 'mot oss'}"
                                        + (f" · under {_tal(x.get('lagsta_odds'))}, inget värde kvar" if under else
                                           f" · tipset gavs på {tal(linje)} till {_tal(odds)}"),
                                   taggar=("chart_with_upwards_trend" if vart else "chart_with_downwards_trend") + f",{ikon}"))
        for c in d.get(kombonyckel) or []:
            ben = c.get("ben") or []
            if ben and all((_ts(b.get("start")) or nu) > nu for b in ben):
                ut.append(dict(nyckel="kombo|" + "|".join(f"{b.get('match')}|{b.get('val')}" for b in ben),
                               titel=f"Ny kombo · {_tal(c.get('odds'))}",
                               text=" + ".join(_ben(b) for b in ben), taggar=f"dart,{ikon}"))
    # startelvan är ute för en fotbollssingel
    fm = {x.get("id"): x for x in (_json(udata / "fotboll_marknad.json") or {}).get("tips") or []}
    for nyckel, st in startelva_live.las(udata).items():
        lag = (st or {}).get("lag") or []
        x = fm.get(nyckel)
        if x and lag and all(y.get("ute") for y in lag) and (_ts(x.get("start")) or nu) > nu:
            nej = startelva_live.stopp(x, startelva_live.las(udata))       # plan avsnitt 69
            ut.append(dict(nyckel=f"elva|{nyckel}", titel=f"{'Spela inte' if nej else 'Startelvan är ute'} · {_rubrik(x)}",
                           text=startelva_live.text(st).replace("Startelva ", ""),
                           taggar="no_entry,soccer" if nej else "clipboard,soccer"))
    for c in (_json(udata / "fotboll_marknad.json") or {}).get("kombos") or []:
        if all((_ts(b.get("start")) or nu) > nu for b in c.get("ben") or []) and startelva_live.stopp(c, startelva_live.las(udata)):
            ut.append(dict(nyckel=f"elvakombo|{c.get('id')}", titel=f"Spela inte · kombon {_tal(c.get('odds'))}",
                           text="För många ordinarie saknas i ett av lagen.", taggar="no_entry,soccer"))
    # avgjorda tips, med utfallet och hur det avgjordes
    for b in _bocker(udata):
        ut.append(dict(nyckel=f"avgjord|{b['id']}", titel=f"{'Gick in' if b['vann'] else 'Gick inte in'} · {b['titel']}",
                       text=" · ".join(t for t in (b["detalj"], _kr(b["kr"]) + (" (kombo)" if b["kombo"] else "")) if t),
                       taggar="white_check_mark" if b["vann"] else "x"))
    # football-data (facit) gav ett annat utfall än den snabba rättningen (plan avsnitt 54)
    for b in _bocker(udata):
        if b.get("omrattad"):
            ut.append(dict(nyckel=f"omrattad|{b['id']}", titel=f"Rättat i efterhand · {b['titel']}",
                           text=f"{'Gick in' if b['vann'] else 'Gick inte in'} enligt football-data · {_kr(b['kr'])}",
                           taggar="warning"))
    # påminnelse att ladda upp kvällens NHL-filer
    kvar, alla, fot = _att_ladda(udata, now)
    if lokal.hour >= PAMINN_TIMME and kvar:
        ut.append(dict(nyckel=f"paminn|{dag}", titel="Dags att ladda upp",
                       text=f"{kvar} av kvällens {alla} NHL-matcher är inte uppladdade än.", taggar="inbox_tray"))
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
            ut.append(dict(nyckel=f"morgon|{dag}", titel="God morgon", text=" ".join(delar), taggar="sunrise"))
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
            titel, text, taggar = nya[0]["titel"], nya[0]["text"], nya[0].get("taggar") or "bell"
        else:
            titel, taggar = f"Betsystem · {len(nya)} nyheter", "bell"
            text = "\n".join(f"{h['titel']}: {h['text']}" for h in nya[:MAX_RADER])
        if not skicka(amne, titel, text, oppna, taggar=taggar):
            return 0            # försöks igen vid nästa körning
    skickat += [h["nyckel"] for h in nya]
    fil.write_text(json.dumps(dict(st, skickat=skickat[-600:]), ensure_ascii=False), encoding="utf-8")
    return len(nya)


def januari_vantar(udata: Path) -> bool:
    """Om Januarimodellen har startat men notisen om det inte är skickad än: då byggs sidan om även när inget annat hänt."""
    return JAN.PA and not (_json(Path(udata) / FIL) or {}).get("januari_live")


def januari_live(udata: Path, now: datetime | None = None, amne: str | None = None, oppna=urllib.request.urlopen) -> bool:
    """En enda notis när Januarimodellen är igång (användaren 2026-12-29). Anropas när sidan just byggts med den nya
    modellen och skickas direkt, även före kl. 10. Går den inte fram provas den igen vid nästa körning."""
    if not januari_vantar(udata):
        return False
    amne = amne if amne is not None else os.environ.get("NTFY_TOPIC", "").strip()
    if _giltigt_amne(amne) and not skicka(amne, "Januarimodellen är live", "De nya kraven gäller från och med nu. Nya tips "
                                          "kommer efter dagens hämtningar.", oppna, taggar="rocket"):
        return False
    fil = Path(udata) / FIL
    st = _json(fil) or dict(skickat=[])
    st["januari_live"] = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    fil.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return True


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
        hock = dict(match="Anaheim Ducks - Minnesota Wild", val="Under 27.5", odds=1.77, lagsta_odds=1.59, linje=27.5,
                    over=False, marknad="Antal skott på mål av Minnesota Wild - Inklusive förlängning",
                    start=iso(now + timedelta(hours=8)), nu=dict(linje=26.5, odds=1.85, hall="vart"))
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
            dict(id="2", tips=True, val="Atalanta under 5.5 hörnor", status="vann", vinst=66.0, start=iso(igar), stat="hornor",
                 faktiskt=4.0, linje=5.5, over=False, berattelse=dict(k="fb", h1=1.0, slut=4.0, off=4.0))])),
            encoding="utf-8")
        (d / "kommande.json").write_text(json.dumps(dict(tid=iso(now), fotboll={}, nhl=[
            dict(home="Anaheim Ducks", away="Minnesota Wild", start=iso(now + timedelta(hours=8))),
            dict(home="Edmonton Oilers", away="Buffalo Sabres", start=iso(now + timedelta(hours=7)))])), encoding="utf-8")
        alla = handelser(d, now)
    ut = [(h["titel"], h["text"]) for h in alla]
    rad = SimpleNamespace(godkand=False, price=1.62, p_fair=0.648, match="Leeds - Derby", val="Leeds vinner",
                          bookmaker="leovegas_se", ev=0.05, p_modell=0.66)
    ut.append(("Betsystem: 1 fynd (fotboll)", notisrad(rad)))
    ut.append((f"Betsystem · {len(alla)} nyheter", "\n".join(f"{h['titel']}: {h['text']}" for h in alla[:MAX_RADER])))
    return ut
