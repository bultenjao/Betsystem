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


def _rekord(b: dict) -> str:
    if not b:
        return ""
    return f"{b['v']}–{b['f']}–{b['fo']} · {_v(b['poang_pct'], 'pct')} av poängen"


def _rekord_html(b: dict) -> str:
    """Rekordet i kortets huvud: vinster–förluster–förlängningsförluster, och andelen poäng (döljs på smal skärm)."""
    if not b:
        return ""
    return f"{E(str(b['v']))}–{E(str(b['f']))}–{E(str(b['fo']))}<span class='rp'> · {E(_v(b['poang_pct'], 'pct'))} av poängen</span>"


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
        skillnad = round((ph - pin_hem) * 100)
        dom = ("Modellen och marknaden är nästan överens." if abs(skillnad) < 2 else
               f"Modellen tror mer på {E(h if skillnad > 0 else a)} än marknaden ({abs(skillnad)} procentenheter).")
    return (f"<div class='vv'><div class='vvt'><span class='h'>{E(h)}</span><span>Vem vinner? Inklusive förlängning</span>"
            f"<span class='a'>{E(a)}</span></div>{rader}<div class='vvdom'>{dom}</div></div>")


MALVAKT_STATUS = {"confirmed": ("bekräftad", "ok"), "likely": ("trolig", "kanske"), "expected": ("trolig", "kanske"),
                  "projected": ("trolig", "kanske"), "probable": ("trolig", "kanske"), "unconfirmed": ("obekräftad", "")}


def _om_malvakt(signal: str) -> bool:
    return "målvakt" in signal.lower()


def _procent1(x) -> str:
    return "" if x is None or pd.isna(x) else f"{x * 100:.1f} %".replace(".", ",")


def _lagruta(t: dict, abbr: str, sida: str, mv: dict | None) -> str:
    """Lagets läge inför matchen på tre rader: form, vila och målvakt. Samma uppställning för båda lagen."""
    rader = []
    if t.get("form"):
        rader.append(("Form", f"<div class='formchips'>{_form(t['form'])}</div><div class='lkl'>senaste "
                              f"{len(t['form'])}, nyast till höger</div>"))
    if t.get("vila_dagar") is not None or t.get("matcher_7d") is not None:
        dagar = t.get("vila_dagar")
        vila = "spelade igår" if t.get("back_to_back") else ("–" if dagar is None else f"{dagar} {'dag' if dagar == 1 else 'dagar'} vila")
        rader.append(("Vila", f"{E(vila)} · {E(str(t.get('matcher_7d', '–')))} matcher på 7 dagar"))
    start = mv or t.get("trolig_start") or {}
    if start.get("namn"):
        text, klass = MALVAKT_STATUS.get(str(start.get("status", "")).lower(), (str(start.get("status", "")).lower(), ""))
        extra = []
        if (mv or {}).get("raddning") is not None:
            extra.append(f"räddar {_procent1(mv['raddning'])}")
        forra = (t.get("senaste_starter") or [{}])[-1].get("namn")
        ettan = (t.get("malvakter") or [{}])[0].get("namn")
        if forra and forra != start["namn"]:
            extra.append(f"förra matchen stod {E(forra)}" + (", lagets förstemålvakt" if forra == ettan else ""))
        if ettan and ettan != start["namn"] and ettan != forra:
            extra.append(f"förstemålvakt är {E(ettan)}")
        rader.append(("Målvakt", f"<b>{E(start['namn'])}</b>" + (f" <span class='mvs {klass}'>{E(text)}</span>" if text else "")
                      + (f"<div class='lkl'>{' · '.join(extra)}</div>" if extra else "")))
    else:
        rader.append(("Målvakt", "<span class='lkl'>startmålvakten är inte känd än</span>"))
    inre = "".join(f"<div class='lkr'><span class='lke'>{e}</span><div>{v}</div></div>" for e, v in rader)
    namn = next((n for n, k in LM.FULLNAME_TO_ABBR.items() if k == abbr), abbr)
    return f"<div class='lk'><div class='lkh'>{LM.marke(namn)}{E(abbr)}</div>{inre}</div>"


def _signaler(r: dict | None, mv: dict) -> list[str]:
    out = []
    if not r:
        return out
    for side in ("hemma", "borta"):
        t = r.get(side) or {}
        lag = t.get("lag", "")
        for s in t.get("signaler", []):
            if not _om_malvakt(s):            # målvakten har en egen rad i lagrutan
                out.append(f"{lag}: {s}")
        if t.get("back_to_back"):
            out.append(f"{lag}: spelade igår (back-to-back)")
        for sk in t.get("skador", []):
            if sk["status"] in ("out", "ir", "ltir", "suspended"):
                spl = next((p for p in t.get("spelare", []) if p["namn"] == sk["namn"]), None)
                if spl:  # bara frånvaro som spelar roll: bland lagets 8 mest tongivande
                    out.append(f"{lag}: {sk['namn']} {STATUS_SV.get(sk['status'], sk['status'])}")
    return out


def _jamfor(h: dict, a: dict) -> str:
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
    return ("<div class='jamfor'><div class='jhuvud'><span>Säsong <small>(senaste 10)</small></span><span></span>"
            "<span>Säsong <small>(senaste 10)</small></span></div>" + "".join(rows) + "</div>")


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


def _malvaktsblock(t: dict) -> str:
    tr = t.get("trolig_start")
    rad = ""
    if tr:
        rad = (f"<div class='mvstart'><b>{E(tr['namn'])}</b> <span class='bricka'>{E(tr['status'])}</span>"
               f"<div class='roll'>{E(tr.get('nyhet', ''))}</div></div>")
    else:
        rad = "<div class='roll'>Startmålvakt inte inläst (spara DailyFaceoffs sida för bekräftad starter).</div>"
    sv = lambda x: "–" if x is None else f"{x:.3f}".replace(".", ",")
    per = "".join(f"<tr><td>{E(g['namn'])}</td><td class='num'>{g['starter']}</td><td class='num'>"
                  f"{sv(g['raddning'])}</td><td class='num'>{sv(g['raddning_5'])}</td></tr>"
                  for g in t.get("malvakter", []))
    sen = " → ".join(f"{E(x['namn'].split(' ')[-1])}" for x in t.get("senaste_starter", []))
    return (f"{rad}<table class='spelare'><tr><th>Målvakt</th><th class='num'>Starter</th><th class='num'>Rädd %</th>"
            f"<th class='num'>Senaste 5</th></tr>{per}</table><div class='roll'>Senaste starterna: {sen or '–'}</div>")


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
    kl, dag = _tid(m.get("start", ""))
    try:      # en match som har börjat ska inte se ut som en kommande
        t0 = pd.Timestamp(m.get("start"))
        if (t0.tz_localize("UTC") if t0.tzinfo is None else t0) <= pd.Timestamp.now(tz="UTC"):
            dag += " · startad"
    except (ValueError, TypeError):
        pass
    godk = int(j["godkand"].sum()) if not j.empty else 0
    best = j["ev"].max() if not j.empty else None
    sig = _signaler(r, m.get("malvakter") or {})
    chips = "".join(f"<span class='chip'>{E(s)}</span>" for s in sig)
    huvud = (f"<div class='tavla'><div class='lag'>{LM.marke(m['home'], 'stor')}<div><div class='lagnamn'>"
             f"{E(m['home'])}</div><div class='rekord'>{_rekord_html(th.get('sasong') or {})}</div><div class='kvsog'></div></div></div>"
             f"<div class='mitt'><div class='tid'>{E(kl)}</div><div class='datum'>{E(dag)}</div>"
             "<div hidden class='kvlive'><b></b><small></small></div></div>"
             f"<div class='lag b'><div><div class='lagnamn'>{E(m['away'])}</div><div class='rekord'>"
             f"{_rekord_html(ta.get('sasong') or {})}</div><div class='kvsog'></div></div>{LM.marke(m['away'], 'stor')}</div></div>")
    mv = m.get("malvakter") or {}
    lagen = (f"<div class='lagkol'>{_lagruta(th, h, 'h', mv.get(h))}{_lagruta(ta, a, 'a', mv.get(a))}</div>") if th or ta else ""
    best_txt = "–" if best is None else f"{best:+.1%}"
    status = (f"<span class='bricka ok'>{godk} godkända ben</span>" if godk else
              f"<span class='bricka'>bästa värde hos bolagen {best_txt.replace('.', ',').replace('%', ' %')}</span>")
    rows = []
    for x in j.sort_values(["market", "outcome"]).itertuples() if not j.empty else []:
        bk = json.loads(x.alla_bolag or "{}")
        from .dashboard import _bolag
        bolag = " · ".join(f"{_bolag(k)} {v:.2f}" for k, v in sorted(bk.items(), key=lambda t: _bolag(t[0])))
        pm = "–" if x.p_modell is None or pd.isna(x.p_modell) else f"{x.p_modell:.1%}"
        rows.append(f"<tr class='{'godk' if x.godkand else ''}'><td>{E(MARKNAD.get(x.market, x.market))}</td><td>{E(x.val)}"
                    f"</td><td class='liten'>{E(bolag)}</td><td class='num'>{x.odds:.2f} <small>{E(_bolag(x.bolag))}"
                    f"</small></td><td class='num'>{1 / x.p_fair:.2f} <small>{x.p_fair:.1%}</small></td><td class='num'>"
                    f"{pm}</td><td class='num'><b>{x.ev:+.1%}</b></td><td class='liten'>"
                    f"{'<b>godkänt</b>' if x.godkand else E(x.skal or '')}</td></tr>")
    odds = ("<table class='odds'><tr><th>Marknad</th><th>Utfall</th><th>Alla bolag</th><th class='num'>Bästa spelbara</th>"
            "<th class='num'>Rättvist (Pinnacle)</th><th class='num'>Vår modell</th><th class='num'>EV</th><th>Bedömning</th>"
            "</tr>" + "".join(rows) + "</table>") if rows else "<p class='sub'>Inga jämförbara odds.</p>"
    rr = m["reg_1x2"]
    utrakning = (f"<ol class='steg'><li>Väntade mål i ordinarie tid: <b>{m['lh']:.2f}</b> – <b>{m['la']:.2f}</b> "
                 f"(målmodell, lagens anfalls- och försvarsstyrka, nya matcher väger tyngst).</li>"
                 f"<li>1X2 i ordinarie tid {rr['1']:.1%} / {rr['X']:.1%} / {rr['2']:.1%}; över 5,5 mål {m['over_55']:.1%}, "
                 f"över 6,5 mål {m['over_65']:.1%}.</li><li>Hemmaseger inkl. förlängning: målmodellen {m['p_goal']:.1%}, "
                 f"Elo {m['p_elo']:.1%}, sammanvägt och kalibrerat <b>{m['p_cal']:.1%}</b>.</li>"
                 f"<li>EV = bästa odds hos de svenska bolagen × Pinnacles rättvisa sannolikhet − 1. Krav: minst +3 %, klarar "
                 f"korrigering för multipla tester och vår modell säger inte emot.</li></ol>")
    inb = r.get("inbordes") or []
    inb_txt = " · ".join(f"{x['datum']}: {E(h)} {x['gm']}–{x['im']}" for x in inb) or "inga möten tidigare i säsongen"
    # matchrapporten: en meny med en del i taget i stället för allt under varandra (användarens önskemål, plan avsnitt 48)
    delar = [
        ("lagen", "Lagen", (_jamfor(th, ta) if th and ta else "<p class='sub'>Lagstatistik saknas.</p>")
         + f"<div class='roll rinb'>Inbördes i år: {inb_txt}</div>"),
        ("malvakter", "Målvakter", f"<div class='tva'><div><div class='rlag'><span class='dot h'></span>{E(h)}</div>"
         f"{_malvaktsblock(th)}</div><div><div class='rlag'><span class='dot a'></span>{E(a)}</div>{_malvaktsblock(ta)}</div></div>"),
        ("spelare", "Spelare", "<p class='sub'>Lagens mest tongivande spelare, senaste 10 matcherna.</p>"
         f"<div class='tva'><div><div class='rlag'><span class='dot h'></span>{E(h)}</div>{_spelartabell(th, 'h')}</div>"
         f"<div><div class='rlag'><span class='dot a'></span>{E(a)}</div>{_spelartabell(ta, 'a')}</div></div>"),
        ("odds", "Odds", f"<div class='scroll'>{odds}</div>"),
        ("rakning", "Så räknade vi", utrakning)]
    meny = "".join(f"<button type='button' role='tab' aria-selected='{'true' if i == 0 else 'false'}' "
                   f"class='{'vald' if i == 0 else ''}' data-rd='{k}'>{E(n)}</button>"
                   for i, (k, n, _) in enumerate(delar))
    rutor = "".join(f"<div class='rdel' data-rd='{k}'{'' if i == 0 else ' hidden'}>{inre}</div>" for i, (k, _, inre) in enumerate(delar))
    detalj = (f"<details class='rapport'><summary>Matchrapport</summary><div class='rmeny' role='tablist'>{meny}</div><div class='rinnehall'>{rutor}</div></details>")
    notera = f"<div class='notera'><span class='lke'>Att notera</span><div class='chips'>{chips}</div></div>" if chips else ""
    nyckel = E(f"{h}|{a}|{m.get('start', '')}")
    return (f"<article class='match' data-nhlmatch='{nyckel}'><span class='kvpuls' aria-hidden='true'></span>{huvud}<div class='mrad'>{_sannolikhet(m, pin, h, a)}<div class='mstatus'>{status}"
            f"</div></div>{lagen}{notera}{detalj}</article>")
