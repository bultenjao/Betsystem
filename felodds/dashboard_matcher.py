"""Matchkort för dashboarden: resultattavla, sannolikheter, form, signaler och utfällbar matchrapport.

Hemmalaget har alltid färgen --series-1 och bortalaget --series-2, så att lagets identitet följer med
genom alla staplar. All text från filer escapas.
"""
from __future__ import annotations

import html
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from . import lagmarken as LM

E = html.escape
STHLM = ZoneInfo("Europe/Stockholm")
DAGAR = ["mån", "tis", "ons", "tor", "fre", "lör", "sön"]
MAN = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
MARKNAD = {"h2h": "Vinnare inkl. förl.", "h2h_3_way": "1X2 ordinarie tid", "totals": "Totalmål inkl. förl."}
STATUS_SV = {"out": "borta", "ir": "skadad (IR)", "ltir": "långtidsskadad", "dtd": "osäker", "gtd": "osäker",
             "suspended": "avstängd"}

# (nyckel, etikett, format, högre är bättre)
JAMFOR = [("poang_pct", "Poäng %", "pct", True), ("gm", "Gjorda mål / match", "f2", True),
          ("im", "Insläppta mål / match", "f2", False), ("xg_pct", "xG-andel", "pct", True),
          ("skott", "Skott / match", "f1", True), ("skott_mot", "Skott mot / match", "f1", False),
          ("pp", "Powerplay %", "pct", True), ("bp", "Boxplay %", "pct", True),
          ("utvisningar", "Boxplay / match", "f1", False), ("block", "Blockeringar / match", "f1", True),
          ("tekning", "Tekningar %", "pct", True)]


def _tid(start: str) -> tuple[str, str]:
    try:      # tider utan zon är sparade i UTC: allt visas i svensk tid
        t = pd.Timestamp(start)
        t = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert(STHLM)
    except (ValueError, TypeError):
        return "", ""
    return t.strftime("%H:%M"), f"{DAGAR[t.weekday()]} {t.day} {MAN[t.month - 1]}"


def _v(x, fmt: str) -> str:
    if x is None:
        return "–"
    if fmt == "pct":
        return f"{x * 100:.1f} %".replace(".", ",")
    return f"{x:.{fmt[1]}f}".replace(".", ",")


def _form(form: list[dict]) -> str:
    cells = []
    for f in form:
        cls = {"V": "fv", "F": "ff", "FO": "ffo"}[f["res"]]
        tip = f"{f['datum']}: {'hemma' if f['hemma'] else 'borta'} mot {f['mot']} {f['gm']}–{f['im']}"
        cells.append(f"<span class='fr {cls}' data-tip='{E(f['res'])} {f['gm']}–{f['im']}|{E(tip)}'>{E(f['res'])}</span>")
    return "".join(cells)


def _pct(p: float) -> str:
    """Procent med decimalkomma, som i rutan vid muspekaren: 39,4 %."""
    return f"{p * 100:.1f} %".replace(".", ",")


def _vvrad(namn: str, ph: float, h: str, a: str, vem: str) -> str:
    return (f"<div class='vvrad'><span class='vvn'>{E(namn)}</span><span class='vvp'>{ph * 100:.0f} %</span>"
            f"<div class='vvbar'><i class='h' style='width:{ph * 100:.1f}%' data-tip='{_pct(ph)}|{E(vem)}: {E(h)} vinner'></i>"
            f"<i class='a' style='width:{(1 - ph) * 100:.1f}%' data-tip='{_pct(1 - ph)}|{E(vem)}: {E(a)} vinner'></i></div>"
            f"<span class='vvp b'>{(1 - ph) * 100:.0f} %</span></div>")


def _sannolikhet(m: dict, pin_hem: float | None, h: str, a: str) -> str:
    """Vem vinner (inkl. förlängning): vår modell och marknaden som två staplar under varandra, och skillnaden i ord."""
    ph = m["p_cal"]
    rader = _vvrad("Vår modell", ph, h, a, "Vår modell")
    if pin_hem is None:
        dom = "Marknadens pris saknas."
    else:
        rader += _vvrad("Marknaden", pin_hem, h, a, "Marknaden (Pinnacle utan marginal)")
        dom = ""      # meningen om skillnaden är borttagen på användarens begäran (2026-12-06)
    dom = f"<div class='vvdom'>{dom}</div>" if dom else ""
    return (f"<div class='vv'><div class='vvt'><span class='h'>{E(h)}</span><span>Vem vinner? Inklusive förlängning</span>"
            f"<span class='a'>{E(a)}</span></div>{rader}{dom}</div>")


MALVAKT_STATUS = {"confirmed": ("bekräftad", "ok"), "likely": ("trolig", "kanske"), "expected": ("trolig", "kanske"),
                  "projected": ("trolig", "kanske"), "probable": ("trolig", "kanske"), "unconfirmed": ("obekräftad", "")}


def _om_malvakt(signal: str) -> bool:
    return "målvakt" in signal.lower()


def _procent1(x) -> str:
    return "" if x is None or pd.isna(x) else f"{x * 100:.1f} %".replace(".", ",")


def _lagruta(t: dict, abbr: str, sida: str, mv: dict | None) -> str:
    """Lagets läge inför matchen på en rad: form (5 senaste, nyast till höger), vila och målvakt (2026-12-06, förenklat
    på användarens begäran). Back-to-back står i vilan; målvaktens historik finns i Matchrapport → Målvakter."""
    delar = []
    form = (t.get("form") or [])[-5:]
    delar.append(f"<div class='lrf formchips'>{_form(form)}</div>" if form else "<div class='lrf'></div>")
    dagar = t.get("vila_dagar")
    if t.get("back_to_back"):
        vila, vkl = "Spelade igår", " varn"
    elif dagar is not None:
        vila, vkl = f"{dagar} {'dags' if dagar == 1 else 'dagars'} vila", ""
    else:
        vila, vkl = "", ""
    delar.append(f"<div class='lrv{vkl}'>{E(vila)}</div>")
    start = mv or t.get("trolig_start") or {}
    if start.get("namn"):
        text, klass = MALVAKT_STATUS.get(str(start.get("status", "")).lower(), (str(start.get("status", "")).lower(), ""))
        rp = f" <small>{_procent1(mv['raddning'])}</small>" if (mv or {}).get("raddning") is not None else ""
        delar.append(f"<div class='lrm'><span class='lrml'>Målvakt</span> <b>{E(start['namn'])}</b>"
                     + (f" <span class='mvs {klass}'>{E(text)}</span>" if text and text not in ("okänd", "unknown") else "")
                     + f"{rp}</div>")
    else:
        delar.append("<div class='lrm'><span class='lrml'>Målvakt</span> <span class='lkl'>inte känd än</span></div>")
    namn = next((n for n, k in LM.FULLNAME_TO_ABBR.items() if k == abbr), abbr)
    return f"<div class='lrad'><div class='lrl'>{LM.marke(namn)}<b>{E(abbr)}</b></div>{''.join(delar)}</div>"


def _komma(x, d=1) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _istid(minuter) -> str:
    try:
        sek = int(round(float(minuter) * 60))
    except (TypeError, ValueError):
        return ""
    return f"{sek // 60}:{sek % 60:02d}"


def _svit(form: list[dict]) -> str:
    """Pågående svit ur formen (nyast sist): vinster i rad eller förluster i rad (förlust efter förlängning räknas som
    förlust här), från tre matcher."""
    if not form:
        return ""
    vann = form[-1]["res"] == "V"
    n = 0
    for f in reversed(form):
        if (f["res"] == "V") != vann:
            break
        n += 1
    if n < 3:
        return ""
    return f"{n} vinster i rad" if vann else f"{n} förluster i rad"


STATUS_KORT = {"out": "borta", "ir": "IR", "ltir": "LTIR", "dtd": "osäker", "gtd": "osäker", "suspended": "avstängd"}
NOTERA_RADER = ("Frånvarande", "Målvakt", "Vila", "Form", "Mål för–mot", "Hemma/borta", "Special", "I form", "Ur form", "Övrigt")


def _chip(text: str, klass: str = "", titel: str = "") -> str:
    return f"<span class='anc {klass}'" + (f" title='{E(titel)}'" if titel else "") + f">{E(text)}</span>"


def _notera_celler(t: dict, mv: dict | None) -> dict:
    """Ett lags värden i Att notera, en kort cell per rad (2026-12-07 kväll, användaren: strukturerat och utan
    överflöd). Bara fakta ur matcher före matchdagen; inget av det påverkar modellen."""
    c = {}
    topp = {p["namn"]: p for p in t.get("spelare") or []}
    ordning = {"out": 0, "ir": 0, "ltir": 0, "suspended": 0, "dtd": 1, "gtd": 1}
    sk = sorted(t.get("skador") or [], key=lambda x: (ordning.get(x.get("status"), 2), -(x.get("poang")
                or (topp.get(x["namn"]) or {}).get("poang") or 0)))
    if sk:
        rad = []
        for x in sk:
            p = topp.get(x["namn"]) or {}
            poang, matcher = x.get("poang", p.get("poang")), x.get("matcher", p.get("matcher"))
            st = str(x.get("status", ""))
            rad.append(f"<span class='anp anfr'><b>{E(x['namn'])}</b>{_chip(STATUS_KORT.get(st, st), st, STATUS_SV.get(st, st))}"
                       + (f"<small>{poang} p/{matcher}</small>" if poang is not None and matcher else "") + "</span>")
        c["Frånvarande"] = "".join(rad)
    elif "skador" in t:
        c["Frånvarande"] = "<span class='anlugn'>Inga</span>"
    start = mv or t.get("trolig_start") or {}
    if start.get("namn"):
        status = MALVAKT_STATUS.get(str(start.get("status", "")).lower(), (str(start.get("status", "")).lower(), ""))[0]
        g = next((x for x in t.get("malvakter") or [] if x["namn"] == start["namn"]), None)
        cell = f"<span class='anp'><b>{E(start['namn'])}</b>"
        if status == "bekräftad":
            cell += _chip("bekräftad", "ok")
        cell += "</span>"
        if g and g.get("raddning") is not None:
            cell += (f"<small class='anrd'>{_procent1(g['raddning'])}" + (f" · senaste 5: {_procent1(g['raddning_5'])}"
                     if g.get("raddning_5") is not None else "") + "</small>")
        sig = [x.lower() for x in t.get("signaler") or [] if _om_malvakt(x)]
        flaggor = []
        if any("ny målvakt" in x or "målvaktsbyte" in x for x in sig):
            forra = next((x.split("→")[-1].strip() for x in sig if "målvaktsbyte" in x and "→" in x), "")
            flaggor.append(_chip("annan än förra matchen", "gul",
                                 f"{_titel(forra)} stod förra matchen" if forra else "Annan målvakt än förra matchen"))
        res = next((x for x in t.get("signaler") or [] if "förstemålvakt" in x.lower()), "")
        if res:
            ettan = res.split("(", 1)[1].split(",")[0] if "(" in res else ""
            flaggor.append(_chip("reserv", "gul", f"{ettan} brukar stå" if ettan else res))
        if flaggor:
            cell += f"<span class='anfl'>{''.join(flaggor)}</span>"
        c["Målvakt"] = cell
    vila = []
    if t.get("back_to_back"):
        vila.append(_chip("spelade igår", "rod"))
    elif t.get("vila_dagar") is not None:
        d = t["vila_dagar"]
        vila.append(f"<span class='anp'><b>{d} {'dag' if d == 1 else 'dagar'}</b></span>")
    if (t.get("matcher_7d") or 0) >= 3:
        vila.append(f"<small>{t['matcher_7d']} matcher på 7 dagar</small>")
    if vila:
        c["Vila"] = "".join(vila)
    sen, sas = t.get("senaste") or {}, t.get("sasong") or {}
    form = []
    if sen.get("matcher"):
        form.append(f"<span class='anp'><b>{sen['v']}–{sen['f']}–{sen['fo']}</b><small>senaste {sen['matcher']}</small></span>")
    sv = _svit(t.get("form") or [])
    if sv:
        form.append(f"<span class='anfl'>{_chip(sv, 'ok' if 'vinster' in sv else 'rod')}</span>")
    if form:
        c["Form"] = "".join(form)
    if sen.get("gm") is not None and sas.get("gm") is not None:
        c["Mål för–mot"] = (f"<span class='anp'><b>{_komma(sen['gm'])}–{_komma(sen['im'])}</b>"
                              f"<small>säsong {_komma(sas['gm'])}–{_komma(sas['im'])}</small></span>")
    pl = t.get("plats") or {}
    if pl.get("matcher"):
        c["Hemma/borta"] = f"<span class='anp'><b>{pl['v']}–{pl['f']}–{pl['fo']}</b><small>{E(t.get('plats_namn', ''))}</small></span>"
    spec = []
    for k, kort in (("pp", "PP"), ("bp", "BP")):
        a_, b_ = sen.get(k), sas.get(k)
        if a_ is not None and b_ is not None and abs(a_ - b_) >= 0.08:
            spec.append(f"<span class='anp'><b>{kort} {a_ * 100:.0f} %</b><small>säsong {b_ * 100:.0f} %</small></span>")
    if spec:
        c["Special"] = "".join(spec)
    het, kall = [], []
    for p in t.get("spelare") or []:
        m = p.get("matcher") or 0
        takt = p["poang"] / m if m else 0
        if p.get("poang_10", 0) >= 8 and p["poang_10"] >= 10 * takt + 2:
            het.append(f"<span class='anp'><b>{E(_efternamn(p['namn']))}</b><small>{p['poang_10']} p/10</small></span>")
        elif m >= 15 and takt >= 0.8 and p.get("poang_10", 99) <= max(3, 10 * takt - 5):
            kall.append(f"<span class='anp'><b>{E(_efternamn(p['namn']))}</b><small>{p['poang_10']} p/10</small></span>")
    if het:
        c["I form"] = "".join(het)
    if kall:
        c["Ur form"] = "".join(kall)
    ovr = [s_ for s_ in t.get("signaler") or [] if not _om_malvakt(s_) and "förstemålvakt" not in s_.lower()
           and "spelade igår" not in s_.lower() and "back-to-back" not in s_.lower()]
    if ovr:
        c["Övrigt"] = "<br>".join(E(x[:1].upper() + x[1:]) for x in ovr)
    return c


def _titel(namn: str) -> str:
    return " ".join(o[:1].upper() + o[1:] for o in str(namn).split())


def _att_notera(r: dict, mv: dict, h: str, a: str, home: str, away: str, inb_txt: str = "") -> str:
    """Att notera, lag mot lag: en rad per ämne med hemmalaget till vänster och bortalaget till höger."""
    ch = _notera_celler(r.get("hemma") or {}, mv.get(h))
    ca = _notera_celler(r.get("borta") or {}, mv.get(a))
    rader = [k for k in NOTERA_RADER if k in ch or k in ca]
    if not rader:
        return "<p class='sub'>Inget underlag än.</p>"
    tom = "<span class='anlugn'>–</span>"
    huvud = (f"<div class='anh'><span class='anlag h'>{LM.marke(home)}<b>{E(h)}</b></span><span></span>"
             f"<span class='anlag a'><b>{E(a)}</b>{LM.marke(away)}</span></div>")
    kropp = "".join(f"<div class='anr'><div class='anv h'>{ch.get(k, tom)}</div><div class='anl'>{E(k)}</div>"
                    f"<div class='anv a'>{ca.get(k, tom)}</div></div>" for k in rader)
    return f"<div class='anot'>{huvud}{kropp}</div>"


def _jamfor(h: dict, a: dict, hemma: str = "", borta: str = "") -> str:
    rows = []
    for key, lab, fmt, hogre in JAMFOR:
        hs, as_ = (h.get("sasong") or {}).get(key), (a.get("sasong") or {}).get(key)
        h10, a10 = (h.get("senaste") or {}).get(key), (a.get("senaste") or {}).get(key)
        if hs is None and as_ is None:
            continue
        tot = (hs or 0) + (as_ or 0)
        wh = 50 if not tot else 100 * (hs or 0) / tot
        bast = None if hs is None or as_ is None or hs == as_ else ("h" if (hs > as_) == hogre else "a")
        rows.append(
            f"<div class='jr'><div class='jv h{' b' if bast == 'h' else ''}'>{_v(hs, fmt)}<small>{_v(h10, fmt)}</small>"
            f"</div><div class='jm'><div class='jl'>{E(lab)}</div><div class='jbar'><div class='h' style='width:{wh:.1f}%'>"
            f"</div><div class='a' style='width:{100 - wh:.1f}%'></div></div></div><div class='jv a{' b' if bast == 'a' else ''}'>"
            f"{_v(as_, fmt)}<small>{_v(a10, fmt)}</small></div></div>")
    from .livemodel import FULLNAME_TO_ABBR

    def lag(namn: str, sida: str) -> str:   # lagets logga och förkortning överst, så att färgen inte är enda ledtråden
        if not namn:
            return "<span>Säsong <small>(senaste 10)</small></span>"
        return (f"<span class='jlag {sida}'>{LM.marke(namn, 'liten')}<b>{E(FULLNAME_TO_ABBR.get(namn, namn))}</b>"
                f"<small>säsong · senaste 10</small></span>")
    return ("<div class='jamfor'><div class='jhuvud'>" + lag(hemma, "h") + "<span></span>"
            + lag(borta, "a") + "</div>" + "".join(rows) + "</div>")


def _spelartabell(t: dict, sida: str) -> str:
    sp = t.get("spelare") or []
    if not sp:
        return "<p class='sub'>Spelardata saknas (MoneyPuck).</p>"
    rows = "".join(
        f"<tr><td><span class='dot {sida}'></span>{E(p['namn'])}<div class='roll'>{E(p.get('roll') or p['pos'])}"
        f"{' · ' + E(STATUS_SV.get(p['status'], p['status'])) if p.get('status') and 'osäker' not in (p.get('roll') or '') else ''}</div></td>"
        f"<td class='num'>{p['poang_10']}</td><td class='num'>{_v(p['skott_10'], 'f1')}</td>"
        f"<td class='num'>{_v(p['istid_10'], 'f1')}</td><td class='num'>{p['poang']}</td></tr>" for p in sp)
    return ("<table class='spelare'><tr><th>Spelare</th><th class='num'>P/10</th><th class='num'>Skott/m</th>"
            f"<th class='num'>Istid</th><th class='num'>P säsong</th></tr>{rows}</table>")


def _lagval_mobil(home: str, away: str) -> str:
    """Två lagknappar (logga och förkortning) som på mobilen visar ett lag i taget, som Spelare i Matchstatistik
    (användarens önskemål 2026-12-07). På datorn döljs knapparna och båda lagen står bredvid varandra."""
    knapp = lambda lag, sida, vald: (f"<button type='button' class='nllv{' vald' if vald else ''}' data-sida='{sida}' "
                                     f"aria-pressed='{'true' if vald else 'false'}'><span class='nllvi'>{LM.marke(lag)}</span>"
                                     f"<b>{E(LM.FULLNAME_TO_ABBR.get(lag, lag))}</b></button>")
    return (f"<div class='nllagval rspval' role='group' aria-label='Välj lag'>{knapp(home, 'h', True)}{knapp(away, 'a', False)}</div>")


def _malvaktsblock(t: dict, lag: str = "") -> str:
    """Målvakterna för ett lag (luftigare och lättare att läsa, användarens önskemål 2026-12-07): kvällens start med läge,
    sedan en rad per målvakt med starter, räddningsprocent i år och de fem senaste starterna, och sist vem som stått
    i de senaste matcherna (äldst till vänster)."""
    tr = t.get("trolig_start")
    huvud = f"<div class='mvlag'>{LM.marke(lag)}<b>{E(lag)}</b></div>" if lag else ""
    if tr:
        # okänt läge (t.ex. "unknown") visas inte som etikett (användarens skärmbild 2026-12-07: "okänd")
        text, klass = MALVAKT_STATUS.get(str(tr.get("status", "")).lower(), ("", ""))
        start = (f"<div class='mvkvall'><small>Startar</small><b>{E(tr['namn'])}</b>"
                 + (f"<span class='bricka {klass}'>{E(text)}</span>" if text else "") + "</div>"
                 + (f"<p class='mvnyhet'>{E(tr['nyhet'])}</p>" if tr.get("nyhet") else ""))
    else:
        start = "<div class='mvkvall'><small>Startar</small><span class='mvokand'>Inte klart än</span></div>"
    pct = lambda x: _procent1(x) or "–"
    rader = "".join(
        f"<div class='mvrad{' start' if tr and g['namn'] == tr['namn'] else ''}'><div class='mvnamn'>{E(g['namn'])}</div>"
        f"<div class='mvtal'><span><b>{g['starter']}</b><small>starter i år</small></span>"
        f"<span><b>{pct(g['raddning'])}</b><small>räddningar i år</small></span>"
        f"<span><b>{pct(g['raddning_5'])}</b><small>senaste 5 starterna</small></span></div></div>"
        for g in t.get("malvakter", []))
    sen = "".join(f"<span title='{E(x.get('datum', ''))}'>{E(x['namn'].split(' ')[-1])}"
                  + (f" <small>{x['insl']} insläppta</small>" if x.get("insl") is not None else "") + "</span>"
                  for x in t.get("senaste_starter", []))
    return (f"<div class='mvkort'>{huvud}{start}<div class='mvlista'>{rader or '<p class=sub>Ingen målvaktsdata.</p>'}</div>"
            + (f"<div class='mvsen'><small>Senaste starterna, äldst först</small><div>{sen}</div></div>" if sen else "")
            + "</div>")


LINJE_SLAPPT_H = 14       # kedjor uppdaterade högst så här länge före nedsläpp räknas som kvällens uppställning


def _slappt(t: dict, start) -> bool:
    """Kedjorna gäller den här matchen: DailyFaceoff uppdaterade dem högst LINJE_SLAPPT_H timmar före nedsläpp
    (oftast efter morgonträningen). Äldre kedjor är från förra matchen och visas inte som startuppställning."""
    try:
        upp, st = pd.Timestamp(t.get("linjer_uppdaterad")), pd.Timestamp(start)
        upp = upp.tz_localize("UTC") if upp.tzinfo is None else upp
        st = st.tz_localize("UTC") if st.tzinfo is None else st
    except (TypeError, ValueError):
        return False
    return bool(t.get("linjer")) and st - pd.Timedelta(hours=LINJE_SLAPPT_H) <= upp <= st + pd.Timedelta(hours=1)


def _efternamn(namn: str) -> str:
    d = str(namn).split()
    return " ".join(d[1:]) if len(d) > 1 else str(namn)


def _spelarbricka(p: dict | None, x: float, y: float, extra: str = "", tat: bool = False) -> str:
    """En spelare på isen (Flashscore-stil): bild (fylls i av webbläsaren ur NHL:s trupplista), nummer och efternamn på en
    etikett, och under matchen mål och assist. x, y = etikettens mitt i procent av isen."""
    stil = f"left:{x:.1f}%;top:{y:.2f}%"
    if not p:
        return f"<span class='lnsp tom' style='{stil}'><span class='lnbild'></span><span class='lnetk'><b>–</b></span></span>"
    nr = "" if p.get("nr") in (None, "") else str(p["nr"])
    return (f"<span class='lnsp{' tat' if tat else ''}' style='{stil}' data-nr='{E(nr)}' data-namn='{E(_efternamn(p['namn']))}' title='{E(str(p['namn']))}'>"
            f"<span class='lnbild'><span class='lnev'></span></span><span class='lnetk'><i>{E(nr)}</i><b>{E(_efternamn(p['namn']))}</b></span>"
            f"{extra}</span>")


def _kort_dag(datum) -> str:
    """2026-11-14 blir 14 nov."""
    try:
        t = pd.Timestamp(datum)
        return f"{t.day} {MAN[t.month - 1]}"
    except (TypeError, ValueError):
        return E(str(datum))


def _malvakt_i_linje(t: dict, start) -> tuple[dict | None, str]:
    """Startmålvakten om DailyFaceoffs besked gäller matchen, annars lagets förstemålvakt utan besked."""
    from .dailyfaceoff import galler_match
    g = (t.get("linjer") or {}).get("g") or []
    sm = t.get("startmalvakt")
    if sm and galler_match(sm, start):
        nr = next((x.get("nr") for x in g if x["namn"] == sm["namn"]), None)
        status = MALVAKT_STATUS.get(str(sm.get("status", "")).lower(), (str(sm.get("status", "")).lower(), ""))
        return dict(namn=sm["namn"], nr=nr), "" if status[0] in ("okänd", "unknown") else status[0]
    return (g[0] if g else None), ""


# Isen ritas i en yta 100 × LN_H (bredd × höjd); spelarnas lägen räknas i samma enheter.
LN_H = 170
# Etikettens mitt: målvakt vid mållinjen, backar i tekningscirklarna, forwards på blålinjen (hemma överst, borta nederst).
# Backarna står mitt i tekningscirklarna (bild + etikett är cirka 19 enheter hög och mäts från etikettens nederkant).
LN_Y = {False: (20, 49, 74), True: (LN_H - 11, LN_H - 35, LN_H - 64)}


def _rink_svg() -> str:
    def cirkel(cx, cy):
        return (f"<circle cx='{cx}' cy='{cy}' r='12'/><circle class='p' cx='{cx}' cy='{cy}' r='.9'/>")
    m = 28.8 - (28 ** 2 - 16.8 ** 2) ** .5          # där mållinjen möter rinkens rundade hörn
    delar = [f"<rect x='.8' y='.8' width='98.4' height='{LN_H - 1.6}' rx='28' ry='28'/>",
             f"<line x1='{m:.1f}' y1='12' x2='{100 - m:.1f}' y2='12'/><line x1='{m:.1f}' y1='{LN_H - 12}' x2='{100 - m:.1f}' y2='{LN_H - 12}'/>",
             "<path d='M43 12 A7 7 0 0 0 57 12'/>", f"<path d='M43 {LN_H - 12} A7 7 0 0 1 57 {LN_H - 12}'/>",
             cirkel(25, 42), cirkel(75, 42), cirkel(25, LN_H - 42), cirkel(75, LN_H - 42),
             f"<line class='bl' x1='.8' y1='72' x2='99.2' y2='72'/><line class='bl' x1='.8' y1='{LN_H - 72}' x2='99.2' y2='{LN_H - 72}'/>",
             f"<line class='ml' x1='.8' y1='{LN_H / 2}' x2='99.2' y2='{LN_H / 2}'/>",
             f"<circle cx='50' cy='{LN_H / 2}' r='7'/><circle class='p' cx='50' cy='{LN_H / 2}' r='1.1'/>"]   # kort mittzon (användarens önskemål)
    return (f"<svg class='lnrink' viewBox='0 0 100 {LN_H}' preserveAspectRatio='none' aria-hidden='true'>"
            + "".join(delar) + "</svg>")


RINK_SVG = _rink_svg()


def _xled(n: int) -> list[float]:
    return {1: [50.0], 2: [25.0, 75.0], 3: [17.0, 50.0, 83.0], 4: [13.0, 37.0, 63.0, 87.0]}.get(n, [100 * (i + 1) / (n + 1) for i in range(n)])


def _lagsida(t: dict, start, linje: str, borta: bool) -> str:
    """En sida av isen: målvakten vid mållinjen, backarna i tekningscirklarna och forwards på blålinjen.
    Hemmalaget överst och bortalaget spegelvänt nederst, så att kedjorna möts vid mittlinjen."""
    L = t.get("linjer") or {}
    yg, yd, yf = (100 * v / LN_H for v in LN_Y[borta])
    if linje.startswith("pp"):
        return _pp_sida(L.get(linje) or [], yg, yd, yf)
    mv, mst = _malvakt_i_linje(t, start)
    f = L.get(f"f{linje}") or []
    d = L.get(f"d{linje}") or []
    delar = [_spelarbricka(mv, 50, yg, f"<em>{E(mst)}</em>" if mst else "")]
    delar += [_spelarbricka(p, x, yd) for p, x in zip(d, _xled(len(d)))]
    delar += ([_spelarbricka(p, x, yf, tat=len(f) > 3) for p, x in zip(f, _xled(len(f)))] or [_spelarbricka(None, 50, yf)])
    return "".join(delar)


def _pp_sida(fem: list, yg: float, yd: float, yf: float) -> str:
    """Powerplay utan målvakt, uppställt som ett vanligt powerplay (1-3-1; användarens önskemål 2026-12-07): pointen
    (backen) närmast mittlinjen, två på kanterna och en i slottet vid tekningscirklarna, en framför mål. Med två backar
    står båda på blålinjen och tre forwards på kanterna och framför mål. Vilken forward som står var är en schematisk
    gissning i DailyFaceoffs ordning; källan anger inte platserna."""
    f = [x for x in fem if x.get("roll") == "F"]
    d = [x for x in fem if x.get("roll") == "D"]
    if not fem:
        return _spelarbricka(None, 50, yd)
    if len(d) >= 2:
        platser = [(33.0, yf), (67.0, yf)][:len(d)] + [(17.0, yd), (83.0, yd), (50.0, yg)][:len(f)]
        spelare = d[:2] + f[:3]
    else:
        platser = [(50.0, yf)] * len(d) + [(17.0, yd), (50.0, yd), (83.0, yd), (50.0, yg)][:len(f)]
        spelare = d + [f[i] for i in (0, 1, 2, 3) if i < len(f)]
    return "".join(_spelarbricka(p, x, y) for p, (x, y) in zip(spelare, platser))


def _uppstallning(th: dict, ta: dict, home: str, away: str, start) -> tuple[str, bool]:
    """Kedjorna i en ram som sidan själv kan fylla på (2026-12-08, användaren: kedjorna så tidigt och rätt som möjligt).
    Ramen bär lagens DailyFaceoff-sidor, nedsläppet, de sparade kedjorna och startmålvakterna; webbläsaren hämtar
    kedjorna på nytt via Cloudflare-tjänsten (/dfo/<lag>) fram till nedsläpp och ritar om när de ändrats."""
    from .dfo_hamta import SLUG
    inre, slappt = _uppstallning_inre(th, ta, home, away, start)
    ab_h, ab_a = LM.FULLNAME_TO_ABBR.get(home, home), LM.FULLNAME_TO_ABBR.get(away, away)

    def kort(t: dict) -> dict:
        mv, mst = _malvakt_i_linje(t, start)
        bekr = bool(t.get("startmalvakt")) and mv is not None and mv.get("namn") == (t.get("startmalvakt") or {}).get("namn")
        return dict(upp=str(t.get("linjer_uppdaterad") or ""), mv=[mv["namn"], str(mv.get("nr") or ""), mst] if bekr and mv else None,
                    L={g: [[str(p.get("namn", "")), "" if p.get("nr") in (None, "") else str(p["nr"]), str(p.get("pos", "")),
                            str(p.get("roll", ""))] for p in rader] for g, rader in (t.get("linjer") or {}).items()})
    try:
        st = pd.Timestamp(start)
        st_iso = (st.tz_localize("UTC") if st.tzinfo is None else st).isoformat()
    except (TypeError, ValueError):
        st_iso = ""
    if not st_iso or not (ab_h in SLUG and ab_a in SLUG):
        return inre, slappt
    data = json.dumps(dict(h=kort(th), a=kort(ta)), ensure_ascii=False, separators=(",", ":"))
    mall = (f"<template class='lnmall'><div class='lnis'>{RINK_SVG}<span class='lnlogga h' title='{E(home)}'>{LM.marke(home)}</span>"
            f"<span class='lnlogga a' title='{E(away)}'>{LM.marke(away)}</span></div></template>")
    return (f"<div class='lnwrap' data-dfo='{SLUG[ab_h]}|{SLUG[ab_a]}' data-ab='{E(ab_h)}|{E(ab_a)}' data-start='{E(st_iso)}'"
            f" data-ln='{E(data)}'>{inre}</div>{mall}"), slappt


def _uppstallning_inre(th: dict, ta: dict, home: str, away: str, start) -> tuple[str, bool]:
    """Startuppställningar (2026-12-07, användarens önskemål; Flashscore-stil efter användarens bild): Femma 1–4 och PP1–PP2
    överst, sedan en ritad isyta med hemmalaget överst och bortalaget nederst. Bilder, mål och assist fylls i av
    webbläsaren (NHL:s trupplista och matchens boxscore). Källa för kedjorna: DailyFaceoff. Returnerar (html, släppt)."""
    sh, sa = _slappt(th, start), _slappt(ta, start)
    ej = ("<div class='lnej'><b>Inte släppta än</b><span>Kedjorna kommer oftast efter morgonträningen, "
          "runt 17–19 svensk tid.</span></div>")
    if not (sh or sa) and not (th.get("linjer") or ta.get("linjer")):
        return ej, False
    val = [(str(i), f"Femma {i}") for i in range(1, 5)] + [("pp1", "PP1"), ("pp2", "PP2")]
    knappar = "".join(f"<button type='button' class='{'vald' if i == 0 else ''}' data-l='{k}' "
                      f"aria-pressed='{'true' if i == 0 else 'false'}'>{n}</button>" for i, (k, n) in enumerate(val))
    ab_h, ab_a = LM.FULLNAME_TO_ABBR.get(home, home), LM.FULLNAME_TO_ABBR.get(away, away)

    def halva(t: dict, ab: str, slappt: bool, k: str, borta: bool) -> str:
        if slappt:
            return f"<div class='lnhalva' data-lag='{E(ab)}'>{_lagsida(t, start, k, borta)}</div>"
        text = f"<span class='lnejsl' style='top:{78 if borta else 22}%'>Inte släppt än</span>"
        if not t.get("linjer"):
            return f"<div class='lnhalva'>{text}</div>"
        # de senast kända kedjorna ligger dolda och visas först när matchen har börjat (lnSpelas, 2026-12-21)
        return f"<div class='lnhalva gammal' data-lag='{E(ab)}'>{text}{_lagsida(t, start, k, borta)}</div>"
    vyer = []
    for i, (k, n) in enumerate(val):
        hem, bort = halva(th, ab_h, sh, k, False), halva(ta, ab_a, sa, k, True)
        vyer.append(f"<div class='lnvy' data-l='{k}'{'' if i == 0 else ' hidden'}>{hem}{bort}</div>")
    upp = max((t.get("linjer_uppdaterad") or "" for t in (th, ta)), default="")
    kalla = ""
    if upp:
        try:
            kalla = f"DailyFaceoff · uppdaterad {_tid(upp)[0]}"
        except (TypeError, ValueError):
            kalla = "DailyFaceoff"
    isen = (f"<div class='lnval' role='group' aria-label='Välj femma'>{knappar}</div>"
            f"<div class='lnis'>{RINK_SVG}<span class='lnlogga h' title='{E(home)}'>{LM.marke(home)}</span>"
            f"<span class='lnlogga a' title='{E(away)}'>{LM.marke(away)}</span>{''.join(vyer)}</div>"
            + (f"<p class='lnkalla'>{E(kalla)}</p>" if kalla else ""))
    return (isen, True) if sh or sa else (f"{ej}<div class='lnforra' hidden>{isen}</div>", False)


def oddsceller(d: pd.DataFrame, hemma: str, borta: str, nhl: bool = False) -> str:
    """Bolagens bästa 1X2-odds till höger på matchkortet (förr en egen lista, 2026-12-30). NHL visar bara 1 och 2
    (användarens val 2026-12-15). Färg bara inom användarens odds (avsnitt 36): grönt fynd, gult möjligt fynd (allt utom BH).
    Värdet i procent bara när det är plus."""
    from .dashboard import BARA_BH
    from .fynd import inom_odds
    if d is None or d.empty:
        return ""
    celler = []
    for utfall, etikett in ((hemma, "1"), ("Draw", "X"), (borta, "2")):
        if nhl and utfall == "Draw":
            continue
        r = d[d["outcome"] == utfall]
        r = {} if r.empty else r.iloc[0]
        if pd.isna(r.get("odds", float("nan"))):
            celler.append(f"<span class='fo tom'><i>{etikett}</i><b>–</b></span>")
            continue
        godkand, ev = bool(r.get("godkand")), r.get("ev")
        mojlig = godkand or str(r.get("skal") or "") == BARA_BH
        farg = (" bra" if godkand else " nara" if mojlig else "") if inom_odds(float(r.odds)) else ""
        ev = f"<small>+{_komma(float(ev) * 100)} %</small>" if pd.notna(ev) and float(ev) > 0 else ""
        celler.append(f"<span class='fo{farg}'><i>{etikett}</i><b>{r.odds:.2f}</b>{ev}</span>")
    return f"<div class='mko'>{''.join(celler)}</div>"


def matchhuvud(hemma: str, borta: str, start: str, odds: str = "", tagg: str = "", nhl: bool = False, spel: str = "") -> str:
    """Matchkortets huvud, samma i båda sporterna: tid, lagen under varandra och målen (under matchen) eller oddsen till
    höger, och våra spel i matchen. Ett tryck öppnar kortets kropp (mkOppna i webbläsaren)."""
    kl, dag = _tid(start)

    def lag(namn: str, sida: str) -> str:
        extra = f"<span hidden class='kvsit' data-sida='{sida}'></span><span class='mksog'></span>" if nhl else ""
        return (f"<div class='fmlag'>{LM.marke(namn)}<span class='fmln'><b>{E(namn.strip())}</b><small class='fmrk'></small></span>"
                f"{extra}<span class='fmm'></span></div>")
    return (f"<div class='mkh' role='button' tabindex='0' aria-expanded='false'><div class='fmkt'><i class='kvpuls' aria-hidden='true'></i>"
            f"<span class='fmtid'>{E(dag[:3])} {E(kl)}</span>{tagg}<span class='nedr' data-start='{E(start)}'></span><i class='mkpil' aria-hidden='true'></i></div>"
            f"<div class='mkrad'><div class='fmkl'>{lag(hemma, 'h')}{lag(borta, 'a')}</div>{odds}</div>"
            f"<div class='fmlive' hidden></div>{spel}</div>")


def matchkort(m: dict, jf: pd.DataFrame) -> str:
    from .livemodel import FULLNAME_TO_ABBR
    h, a = FULLNAME_TO_ABBR.get(m["home"], m["home"]), FULLNAME_TO_ABBR.get(m["away"], m["away"])
    r = m.get("rapport") or {}
    th, ta = r.get("hemma") or {}, r.get("borta") or {}
    j = jf[jf["event_id"] == m["event_id"]] if not jf.empty else jf
    pin = None
    if not j.empty:
        x = j[(j["market"] == "h2h") & (j["outcome"] == m["home"])]
        pin = None if x.empty else float(x["p_fair"].iloc[0])
    if m.get("p_marknad") is not None:
        pin = m["p_marknad"]
    from . import nhl_tider as NT     # NHL:s officiella tid, som Unibet (2026-12-14)
    start_s = NT.officiell(m.get("start", ""), m.get("home", ""), m.get("away", "")) if m.get("start") else ""
    j3 = j[j["market"] == "h2h_3_way"] if not j.empty else j
    # våra spel i matchen fylls i av dashboard._kvspel
    huvud = matchhuvud(m["home"], m["away"], start_s, oddsceller(j3, m["home"], m["away"], nhl=True), nhl=True, spel="<!--spel-->")
    mv = m.get("malvakter") or {}
    lagen = (f"<div class='lagkol lagrader'>{_lagruta(th, h, 'h', mv.get(h))}{_lagruta(ta, a, 'a', mv.get(a))}</div>") if th or ta else ""
    # oddstabellen och "Så räknade vi" är borttagna ur matchrapporten (användarens önskemål 2026-12-07)
    inb = r.get("inbordes") or []
    inb_txt = " · ".join(f"{_kort_dag(x['datum'])}: {E(h)} {x['gm']}–{x['im']}" for x in inb) or "inga möten tidigare i säsongen"
    # matchrapporten: en meny med en del i taget i stället för allt under varandra (användarens önskemål, plan avsnitt 48)
    # ordningen och namnen Lag, Line up, Spelare, Målvakt, Notera, samma på dator och mobil (användarens önskemål 2026-12-07)
    upst, slappt = _uppstallning(th, ta, m["home"], m["away"], m.get("start"))
    delar = [
        ("lagen", "Lag", (_jamfor(th, ta, m["home"], m["away"]) if th and ta else "<p class='sub'>Lagstatistik saknas.</p>")
         + f"<div class='roll rinb'>Inbördes i år: {inb_txt}</div>"),
        ("uppstallning", "Line up", upst),
        ("spelare", "Spelare", "<p class='sub'>Lagens mest tongivande spelare, senaste 10 matcherna.</p>"
         + _lagval_mobil(m["home"], m["away"])
         + f"<div class='tva rsptva' data-vald='h'><div class='rspl h'><div class='rlag'><span class='dot h'></span>{E(h)}</div>{_spelartabell(th, 'h')}</div>"
         f"<div class='rspl a'><div class='rlag'><span class='dot a'></span>{E(a)}</div>{_spelartabell(ta, 'a')}</div></div>"),
        ("malvakter", "Målvakt", f"<div class='tva mvtva'>{_malvaktsblock(th, m['home'])}{_malvaktsblock(ta, m['away'])}</div>"),
        ("notera", "Notera", _att_notera(r, mv, h, a, m["home"], m["away"])),
    ]
    meny = "".join(f"<button type='button' role='tab' aria-selected='{'true' if i == 0 else 'false'}' "
                   f"class='{'vald' if i == 0 else ''}{' ejsl' if k == 'uppstallning' and not slappt else ''}' data-rd='{k}'>"
                   f"{E(n)}"
                   + ("<small>ej släppt</small>" if k == "uppstallning" and not slappt else "") + "</button>"
                   for i, (k, n, _) in enumerate(delar))
    rutor = "".join(f"<div class='rdel' data-rd='{k}'{'' if i == 0 else ' hidden'}>{inre}</div>" for i, (k, _, inre) in enumerate(delar))
    detalj = (f"<details class='rapport'><summary>Matchrapport</summary><div class='rmeny' role='tablist'>{meny}</div><div class='rinnehall'>{rutor}</div></details>")
    nyckel = E(f"{h}|{a}|{m.get('start', '')}")
    # modellen före start till fliken Momentum & Live bet (2026-12-07): väntade mål och vinstchans inkl. förlängning
    try:
        modell = E(json.dumps(dict(lh=round(float(m["lh"]), 4), la=round(float(m["la"]), 4), p=round(float(m["p_cal"]), 4))))
        modell = f" data-modell='{modell}'"
    except (KeyError, TypeError, ValueError):
        modell = ""
    return (f"<article class='match mk' data-nhlmatch='{nyckel}' data-start='{E(start_s)}'{modell}>{huvud}<div class='mkb' hidden>"
            f"<div class='mrad'>{_sannolikhet(m, pin, h, a)}</div>{lagen}{detalj}</div></article>")
