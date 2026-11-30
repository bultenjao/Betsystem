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


def _form(form: list[dict]) -> str:
    cells = []
    for f in form:
        cls = {"V": "fv", "F": "ff", "FO": "ffo"}[f["res"]]
        tip = f"{f['datum']}: {'hemma' if f['hemma'] else 'borta'} mot {f['mot']} {f['gm']}–{f['im']}"
        cells.append(f"<span class='fr {cls}' data-tip='{E(f['res'])} {f['gm']}–{f['im']}|{E(tip)}'>{E(f['res'])}</span>")
    return "".join(cells)


def _sannolikhet(m: dict, pin_hem: float | None, h: str, a: str) -> str:
    ph = m["p_cal"]
    mark = ""
    if pin_hem is not None:
        mark = (f"<span class='marknad' style='left:{pin_hem * 100:.1f}%' data-tip='{pin_hem:.1%}|Marknaden (Pinnacle "
                f"utan marginal): {E(h)} vinner'></span>")
    under = f"Marknaden: {E(h)} {pin_hem:.0%}" if pin_hem is not None else "Marknadens pris saknas"
    return (f"<div class='sann'><div class='sannrad'><span><b>{E(h)}</b> {ph:.0%}</span><span class='mid'>Vinnare inkl. "
            f"förlängning, vår modell</span><span>{1 - ph:.0%} <b>{E(a)}</b></span></div>"
            f"<div class='sannbar'><div class='h' style='width:{ph * 100:.1f}%' data-tip='{ph:.1%}|Vår modell: {E(h)} "
            f"vinner'></div><div class='a' style='width:{(1 - ph) * 100:.1f}%' data-tip='{1 - ph:.1%}|Vår modell: "
            f"{E(a)} vinner'></div><span class='mitt50'></span>{mark}</div><div class='sannunder'>{under} · markeringen visar marknaden</div></div>")


def _signaler(r: dict | None, mv: dict) -> list[str]:
    out = []
    if not r:
        return out
    for side in ("hemma", "borta"):
        t = r.get(side) or {}
        lag = t.get("lag", "")
        for s in t.get("signaler", []):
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
    godk = int(j["godkand"].sum()) if not j.empty else 0
    best = j["ev"].max() if not j.empty else None
    sig = _signaler(r, m.get("malvakter") or {})
    chips = "".join(f"<span class='chip'>{E(s)}</span>" for s in sig)
    vila = lambda t: ("" if not t else f"vila {t.get('vila_dagar', '–')} d · {t.get('matcher_7d', '–')} matcher senaste 7 d")
    huvud = (f"<div class='tavla'><div class='lag'><span class='abbr h'>{E(h)}</span><div><div class='lagnamn'>"
             f"{E(m['home'])}</div><div class='rekord'>{E(_rekord(th.get('sasong') or {}))}</div></div></div>"
             f"<div class='mitt'><div class='tid'>{E(kl)}</div><div class='datum'>{E(dag)}</div></div>"
             f"<div class='lag b'><div><div class='lagnamn'>{E(m['away'])}</div><div class='rekord'>"
             f"{E(_rekord(ta.get('sasong') or {}))}</div></div><span class='abbr a'>{E(a)}</span></div></div>")
    form = (f"<div class='formrad'><div><div class='etikett'>Form, senaste 10 · {E(vila(th))}</div>{_form(th.get('form', []))}"
            f"</div><div class='hoger'><div class='etikett'>Form, senaste 10 · {E(vila(ta))}</div>{_form(ta.get('form', []))}"
            "</div></div>") if th or ta else ""
    best_txt = "–" if best is None else f"{best:+.1%}"
    status = (f"<span class='bricka ok'>{godk} godkända ben</span>" if godk else
              f"<span class='bricka'>bästa EV {best_txt}</span>")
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
    detalj = (f"<details class='rapport'><summary>Matchrapport: lagjämförelse, spelare, målvakter och odds</summary>"
              f"<div class='rgrid'><div><h4>Lagen</h4>{_jamfor(th, ta) if th and ta else '<p class=sub>Lagstatistik saknas.</p>'}"
              f"<div class='roll'>Inbördes i år: {inb_txt}</div></div>"
              f"<div><h4>Målvakter</h4><div class='tva'><div><span class='dot h'></span><b>{E(h)}</b>{_malvaktsblock(th)}</div>"
              f"<div><span class='dot a'></span><b>{E(a)}</b>{_malvaktsblock(ta)}</div></div></div></div>"
              f"<h4>Tongivande spelare (senaste 10 matcherna)</h4><div class='tva'><div>{_spelartabell(th, 'h')}</div>"
              f"<div>{_spelartabell(ta, 'a')}</div></div>"
              f"<h4>Odds och bedömning</h4><div class='scroll'>{odds}</div><h4>Så räknade vi</h4>{utrakning}</details>")
    return (f"<article class='match'>{huvud}<div class='mrad'>{_sannolikhet(m, pin, h, a)}<div class='mstatus'>{status}"
            f"</div></div>{form}{('<div class=chips>' + chips + '</div>') if chips else ''}{detalj}</article>")
