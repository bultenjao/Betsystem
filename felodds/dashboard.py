"""Dashboard (statisk HTML, privat): läget i korthet, dagens flaggor, framåttest med CLV,
spelbok i övningsläge med resultatkurva, och modellens status (validerade marknader, backtest).

build(root) läser allt från filerna under root/data och returnerar HTML. Sidan fungerar utan nät
(ingen extern JavaScript eller typsnitt) och följer systemets ljusa eller mörka läge.
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import januari as JAN
from . import lagmarken as LM
from . import lagsidor_webb as LAGW
from .spelbok import VARNING, Spelbok

E = html.escape
BOLAG = {"unibet_se": "Unibet", "atg_se": "ATG", "pinnacle": "Pinnacle", "betsson": "Betsson",
         "nordicbet": "NordicBet", "betmgm_se": "BetMGM", "expekt_se": "Nya Expekt", "leovegas_se": "LeoVegas",
         "svenskaspel_se": "Svenska Spel", "betfair_ex_eu": "Betfair", "matchbook": "Matchbook"}


def _bolag(k: str) -> str:
    return BOLAG.get(k, k)

CSS = (Path(__file__).with_name("stil.css")).read_text(encoding="utf-8")
"""Hela sidans stil (felodds/stil.css): variabler för färg, text, hörn och rörelse överst, sedan komponenter. 2026-12-30."""


def _stil() -> str:
    """Stilen utan kommentarer och onödiga radbrytningar."""
    return re.sub(r"\n\s*", "", re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))


def _read_json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _svensk(x, fmt: str = "%Y-%m-%d %H:%M") -> str:
    """En tidpunkt i svensk tid. Tider utan zon är sparade i UTC. Allt på sidan visas i svensk tid, aldrig i UTC."""
    from zoneinfo import ZoneInfo
    try:
        t = pd.Timestamp(x)
        if pd.isna(t):
            return ""
        return (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert(ZoneInfo("Europe/Stockholm")).strftime(fmt)
    except (ValueError, TypeError):
        return str(x)[:16]


def _status(n: int, ki) -> tuple[str, str, str]:
    """(text, färgvariabel, förklaring) för framåttestet enligt förregistrerat kriterium (avsnitt 8)."""
    if n < 300:
        return "Pågår", "--neutral", f"{n} av minst 300 flaggor med stängningsodds"
    if ki is None or ki[0] <= 0:
        return "Edge ej visad", "--warning", "KI för CLV innehåller noll"
    return "Positiv CLV – granska", "--good", "KI över noll; kontrollera multipla tester innan slutsats"


def _kort(etikett: str, tal: str, liten: str = "", extra: str = "") -> str:
    return (f"<div class='kort'><div class='etikett'>{E(etikett)}</div><div class='tal'>{tal}</div>"
            f"<div class='liten'>{E(liten)}</div>{extra}</div>")


def _mater(andel: float) -> str:
    return f"<div class='mater'><div style='width:{max(0.0, min(1.0, andel)) * 100:.0f}%'></div></div>"


def _fmt_kr(x: float) -> str:
    return "0" if round(x) == 0 else f"{x:+,.0f}".replace(",", " ").replace("-", "−")


def _p(x, d: int = 0, tecken: bool = False) -> str:
    """Procent på svenska: decimalkomma, mellanrum före tecknet och riktigt minustecken (−4,0 %, +1,5 %, 62 %).
    Odds skrivs däremot med punkt, som hos spelbolagen (användarens val 2026-12-07)."""
    v = float(x) * 100
    t = f"{abs(v):.{d}f}"
    noll = float(t) == 0
    tecken_ = "" if noll else "−" if v < 0 else "+" if tecken else ""
    return f"{tecken_}{t.replace('.', ',')} %"


def _pct(x: float) -> str:
    """Procent med tecken och svenskt mellanrum, samma minustecken som kronorna: +12 %, −4 %, 0 %."""
    v = round(float(x) * 100)
    return "0 %" if v == 0 else f"{v:+d} %".replace("-", "−")


def _vardet(x: dict):
    """Värdet som visas på korten: modellens eget, från januari det på den sammanvägda chansen, som styr ordningen (variant 161)."""
    from .tips import rang
    v = rang(x) if JAN.PA else float("-inf")
    return v if v > float("-inf") else x.get("ev")


def _vardechip(ev) -> str:
    """Spelets värde (chansen × oddset − 1). Neutralt sedan 2026-12-30: bedömningen väger tyngst, och ett grönt värde
    bredvid "Avvakta" sade emot den (användarens uppdrag)."""
    try:
        v = float(ev)
    except (TypeError, ValueError):
        return ""
    if v != v:
        return ""
    return (f"<span class='vchip' title='{'Värde på den sammanvägda chansen: chansen gånger oddset minus 1' if JAN.PA else 'Värde enligt modellen: modellens chans gånger oddset minus 1'}'>"
            f"Värde <b>{_pct(v)}</b></span>")


# ------------------------------------------------------------------ dagens spel
def _dagens_spel(udata: Path, sb: Spelbok) -> str:
    """Sektion för Dagens spel (oddsjämförelse mot Pinnacle) ur data/felodds.db."""
    dbp = udata / "felodds.db"
    if not dbp.exists():
        return ("<h2 id='dagens'>Dagens spel</h2><p class='sub'>Ingen analys körd än: python3 scripts/dagens.py "
                "(kräver ODDS_API_KEY i .env).</p>")
    from . import databas as DB
    from .evaluate import bootstrap_ci
    con = DB.connect(dbp)
    try:
        last = con.execute("SELECT datum, jamforda, godkanda_ben, spel FROM dagens_analys ORDER BY datum DESC "
                           "LIMIT 1").fetchone()
        kvar = DB.senaste_kvot(con)
        alla = DB.alla_spel(con)
        clv = DB.alla_clv(con)
    finally:
        con.close()
    p = ["<h2 id='dagens'>Dagens spel</h2>"]
    if not last:
        p.append("<p class='sub'>Ingen analys körd än.</p>")
        return "".join(p)
    datum, jamf, godk, nspel = last
    p.append(f"<p class='sub'>{E(datum)} · {jamf} utfall jämförda · {godk} godkända ben · {nspel} spel</p>")
    idag = [x for x in alla if x["datum"] == datum]
    if not idag:
        p.append("<p>Inget spel klarar kraven idag.</p>")
    for x in idag:
        rows = "".join(f"<tr><td>{E(b['match'])}</td><td>{E(b['val'])}</td><td>{E(_bolag(b['bolag']))}</td>"
                       f"<td>{b['odds']:.2f}</td><td>{1 / b['p_fair']:.2f}</td><td>{_p(b['ev'], 1, True)}</td>"
                       f"<td>{'–' if b.get('p_modell') is None else format(b['p_modell'], '.1%')}</td></tr>"
                       for b in x["ben"])
        p.append(f"<div class='panel spelkort'><div class='spelhuvud'><span class='spelnr'>Spel {x['nr']}</span>"
                 f"<span class='bricka'>{E(x['typ'])}</span><span class='speltal'><b>{x['odds']:.2f}</b> odds</span>"
                 f"<span class='speltal'><b>{_p(x['ev'], 1, True)}</b> väntevärde (nedre {_p(x['ev_lag'], 1, True)})</span>"
                 f"<span class='speltal'><b>{(x['insats'] or 0):.0f} kr</b> papperspengar</span></div>"
                 f"<table><tr><th>Match</th><th>Spel</th><th>Bolag</th>"
                 f"<th>Odds</th><th>Pinnacle rättvist</th><th>EV</th><th>Vår modell</th></tr>{rows}</table></div>")
    # över tid
    ds = [x for x in sb.spel if x.get("kalla") == "dagens-spel"]
    avg = [x for x in ds if x.get("utfall") is not None and x.get("status") != "ogiltigt"]
    res = sum(x["utfall"] for x in avg)
    ins = sum(x["insats"] for x in avg)
    p.append("<div class='rad'>" + _kort("Dagens spel totalt", f"{len(alla)}",
                                         f"{len(avg)} avgjorda, {sum(1 for x in avg if x['utfall'] > 0)} vunna") +
             _kort("Resultat (papperspengar)", _fmt_kr(res), f"ROI {_p(res / ins, 1, True)}" if ins else ""))
    if not clv.empty:
        m, lo, hi = bootstrap_ci(clv["clv"].to_numpy())
        p.append(_kort("CLV mot Pinnacles stängning", f"{_p(m, 1, True)}",
                       f"{len(clv)} ben, 95 % KI {_p(lo, 1, True)} till {_p(hi, 1, True)}; kriterium: minst 300 ben, KI över 0",
                       _mater(len(clv) / 300)))
    else:
        p.append(_kort("CLV mot Pinnacles stängning", "–", "kör scripts/dagens.py --stangning nära nedsläpp"))
    p.append("</div>")
    return "".join(p)


# ------------------------------------------------------------------ datakontroll
def _ikon(niva: str) -> str:
    farg, text = {"ok": ("--good", "OK"), "varning": ("--warning", "Varning"),
                  "saknas": ("--critical", "Saknas")}[niva]
    return f"<span class='status'><span class='prick' style='background:var({farg})'></span>{text}</span>"


def datakontroll(root: Path, udata: Path, idag: datetime | None = None) -> list[tuple[str, str, str]]:
    """[(del, nivå, förklaring)] – är dagens underlag färskt och komplett?"""
    idag = idag or datetime.now()
    raw = root / "data" / "raw"
    out = []
    files = sorted(raw.glob("nhl_games_2*.json"))
    if files:
        games = json.loads(files[-1].read_text())
        klara = [g["gameDate"] for g in games if g.get("gameStateId") in (6, 7)]
        senast = max(klara) if klara else None
        alder = (idag.date() - datetime.strptime(senast, "%Y-%m-%d").date()).days if senast else None
        niva = "ok" if alder is not None and alder <= 2 else "varning"
        out.append(("NHL-resultat", niva, f"senaste färdigspelade match {senast or '–'} ({files[-1].name}); "
                                          "uppdateras av scripts/dagens.py"))
    else:
        out.append(("NHL-resultat", "saknas", "kör python3 scripts/hamta_nhl.py"))
    from . import farskhet      # innehållets senaste matchdatum, inte filens ålder (2026-12-17)
    fk = farskhet.kontroll(raw, idag.date())
    for namn, d in fk["kallor"].items():
        if namn == "NHL-resultat":
            continue
        niva = "saknas" if not d else ("varning" if namn in fk["efter"] else "ok")
        out.append((namn, niva, f"senaste match {d or '–'}" + (" · står still" if niva == "varning" else "")))
    mp = raw / "moneypuck" / "all_teams.csv"
    if mp.exists():
        t = datetime.fromtimestamp(mp.stat().st_mtime)
        out.append(("MoneyPuck (spelare, xG)", "ok" if (idag - t).days <= 3 else "varning",
                    f"hämtad {t:%Y-%m-%d %H:%M}; uppdatera med python3 scripts/hamta_nhl.py --forny"))
    else:
        out.append(("MoneyPuck (spelare, xG)", "saknas", "behövs för spelarmarknader: python3 scripts/hamta_nhl.py"))
    dbp = udata / "felodds.db"
    if dbp.exists():
        from . import databas as DB
        con = DB.connect(dbp)
        try:
            h = con.execute("SELECT id, hamtad, syfte, kvar FROM hamtningar WHERE syfte LIKE 'analys%' "
                            "ORDER BY id DESC LIMIT 1").fetchone()
            st = con.execute("SELECT hamtad FROM hamtningar WHERE syfte LIKE 'stangning%' ORDER BY id DESC "
                             "LIMIT 1").fetchone()
            if h:
                o = DB.odds_for_fetch(con, h[0])
                saknas = []
                for (eid, hm, aw), g in o.groupby(["event_id", "home", "away"]):
                    miss = [b for b in ("pinnacle", "unibet_se", "atg_se") if b not in set(g["bookmaker"])]
                    if miss:
                        saknas.append(f"{hm}–{aw}: saknar {', '.join(miss)}")
                when = pd.Timestamp(h[1]).tz_convert(None) if pd.Timestamp(h[1]).tzinfo else pd.Timestamp(h[1])
                niva = "ok" if (pd.Timestamp(idag) - when).days < 1 and not saknas else "varning"
                txt = (f"senaste analys {_svensk(h[1])}, {o['event_id'].nunique()} matcher, "
                       f"anrop kvar {h[3] if h[3] is not None else '–'}")
                if saknas:
                    txt += ". " + "; ".join(saknas[:6]) + (" …" if len(saknas) > 6 else "")
                out.append(("Odds (Pinnacle, Unibet, ATG)", niva, txt))
            else:
                out.append(("Odds (Pinnacle, Unibet, ATG)", "saknas", "kör python3 scripts/dagens.py"))
            out.append(("Stängningsodds (CLV)", "ok" if st and st[0][:10] == idag.strftime("%Y-%m-%d") else "varning",
                        f"senast {_svensk(st[0])}" if st else
                        "aldrig hämtade: kör python3 scripts/dagens.py --stangning nära första nedsläpp"))
            senaste = con.execute("SELECT MAX(datum) FROM dagens_analys").fetchone()[0]
            ma = DB.match_analys_for(con, senaste) if senaste else []
            lag = [v for m in ma for v in (m.get("malvakter") or {}).values()]
            bekr = sum(1 for v in lag if v and v.get("status") in ("Confirmed", "Likely"))
            out.append(("Startmålvakter (DailyFaceoff)", "ok" if ma and bekr == 2 * len(ma) else "varning",
                        f"bekräftade/troliga för {bekr} av {2 * len(ma)} lag" if ma else "ingen analys än")
                       if ma else ("Startmålvakter (DailyFaceoff)", "varning", "ingen analys än"))
        finally:
            con.close()
    else:
        out.append(("Odds (Pinnacle, Unibet, ATG)", "saknas", "kör python3 scripts/dagens.py (kräver ODDS_API_KEY)"))
    return out


def _modellkoll_html(udata: Path, sport: str) -> str:
    """Vad den senaste analysen faktiskt räknade med (felodds/modellkoll.py). Bara visning."""
    from . import modellkoll
    s = modellkoll.las(udata).get(sport)
    if not s:
        return ""
    rows = "".join(f"<tr><td>{E(p['namn'])}</td><td>{_ikon('ok' if p['ok'] else 'saknas')}</td><td>{E(p['text'])}</td></tr>"
                   for p in s.get("punkter") or [])
    return (f"<h2>Modellkoll</h2><p class='sub'>Vad analysen {E(_svensk(s.get('tid')))} räknade med.</p><div class='panel'>"
            f"<table class='radtab'><tr><th>Underlag</th><th>Status</th><th>Detaljer</th></tr>{rows}</table></div>")


def _datakontroll_html(root: Path, udata: Path) -> str:
    rows = "".join(f"<tr><td>{E(d)}</td><td>{_ikon(n)}</td><td>{E(t)}</td></tr>" for d, n, t in datakontroll(root, udata))
    return ("<h2 id='data'>Datakontroll</h2><div class='panel'><table class='radtab'><tr><th>Underlag</th><th>Status</th>"
            f"<th>Detaljer</th></tr>{rows}</table></div>")


# ------------------------------------------------------------------ dagens matcher (utfällbar uträkning)
_MARKNAD = {"h2h": "Vinnare inkl. förl.", "h2h_3_way": "1X2 ordinarie tid", "totals": "Totalmål inkl. förl."}


def _dagens_matcher(udata: Path) -> str:
    dbp = udata / "felodds.db"
    head = "<h2 id='matcher'>Dagens matcher</h2>"
    if not dbp.exists():
        return head + "<p class='sub'>Visas efter första körningen av scripts/dagens.py.</p>"
    from . import databas as DB
    con = DB.connect(dbp)
    try:
        datum = con.execute("SELECT MAX(datum) FROM dagens_analys").fetchone()[0]
        ma = DB.match_analys_for(con, datum) if datum else []
        jf = DB.jamforelser_for(con, datum) if datum else pd.DataFrame()
    finally:
        con.close()
    if not ma:
        return head + "<p class='sub'>Inga matcher i senaste analysen.</p>"
    p = [head, f"<p class='sub'>Analys {E(datum)}. Klicka på en match för hela uträkningen.</p>"]
    for m in ma:
        j = jf[jf["event_id"] == m["event_id"]] if not jf.empty else jf
        best = j["ev"].max() if not j.empty else None
        godk = int(j["godkand"].sum()) if not j.empty else 0
        start = _svensk(m.get("start", ""))
        summ = (f"<b>{E(m['home'])} – {E(m['away'])}</b> <span class='sub'>{E(start)} · vår modell hemmaseger "
                f"{_p(m['p_cal'], 1)} · bästa EV {'–' if best is None else f'{_p(best, 1, True)}'}"
                f"{' · ' + str(godk) + ' godkända ben' if godk else ''}</span>")
        mv = m.get("malvakter") or {}
        mv_txt = "; ".join(f"{ab}: {v['namn']} ({v['status']}"
                           + (f", räddning {v['raddning']:.3f} på {v['matcher']} matcher mot lagets {v['lagets']:.3f}"
                              if v.get("raddning") else "") + ")" for ab, v in mv.items() if v) or \
            "inga startmålvakter inlästa (ingen målvaktsjustering)"
        r = m["reg_1x2"]
        steg = (f"<ol style='font-size:13px;line-height:1.6'>"
                f"<li>Målmodellen (lagens anfalls- och försvarsstyrka ur alla tidigare matcher, nya väger tyngst) "
                f"ger väntade mål i ordinarie tid: <b>{m['lh']:.2f}</b> – <b>{m['la']:.2f}</b>.</li>"
                f"<li>Ur dem räknas sannolikheten för varje slutresultat (Dixon–Coles; oavgjort-faktor "
                f"{m['oavgjort_faktor']:.2f}): 1X2 i ordinarie tid {_p(r['1'], 1)} / {_p(r['X'], 1)} / {_p(r['2'], 1)}; "
                f"över 5,5 mål {_p(m['over_55'], 1)}, över 6,5 mål {_p(m['over_65'], 1)}.</li>"
                f"<li>Hemmaseger inkl. förlängning: målmodellen {_p(m['p_goal'], 1)}, Elo {_p(m['p_elo'], 1)}, "
                f"sammanvägt och kalibrerat <b>{_p(m['p_cal'], 1)}</b>.</li>"
                f"<li>Målvakter: {E(mv_txt)}.</li>"
                f"<li>Varje utfall jämförs nedan med Pinnacles pris utan marginal (marknadens rättvisa sannolikhet) "
                f"och bästa odds hos de svenska bolagen. EV = odds × rättvis sannolikhet − 1.</li></ol>")
        rows = []
        for x in j.sort_values(["market", "outcome"]).itertuples() if not j.empty else []:
            bk = json.loads(x.alla_bolag or "{}")
            bolag = ", ".join(f"{_bolag(k)} {v:.2f}" for k, v in sorted(bk.items(), key=lambda t: _bolag(t[0])))
            status = "<b>godkänt</b>" if x.godkand else E(x.skal or "")
            rows.append(f"<tr><td>{E(_MARKNAD.get(x.market, x.market))}</td><td>{E(x.val)}</td><td>{E(bolag)}</td>"
                        f"<td>{x.odds:.2f} ({E(_bolag(x.bolag))})</td><td>{1 / x.p_fair:.2f} "
                        f"({_p(x.p_fair, 1)})</td><td>{'–' if x.p_modell is None or pd.isna(x.p_modell) else f'{_p(x.p_modell, 1)}'}"
                        f"</td><td>{_p(x.ev, 1, True)}</td><td>{status}</td></tr>")
        tab = ("<table><tr><th>Marknad</th><th>Utfall</th><th>Alla bolag</th><th>Bästa spelbara</th>"
               "<th>Pinnacle rättvist</th><th>Vår modell</th><th>EV</th><th>Bedömning</th></tr>" + "".join(rows)
               + "</table>") if rows else "<p class='sub'>Inga jämförbara odds för matchen.</p>"
        p.append(f"<details class='panel' style='margin-bottom:6px'><summary style='color:var(--text-primary)'>{summ}"
                 f"</summary>{steg}{tab}</details>")
    return "".join(p)


# ------------------------------------------------------------------ papperskassa per dag och mätning
def _per_dag_html(sb: Spelbok) -> str:
    dagar = sb.per_dag()
    if not dagar:
        return ""
    rows = "".join(f"<tr><td>{E(d['datum'])}</td><td>{d['spel']}</td><td>{d['vunna']}</td><td>{d['insats']:.0f}</td>"
                   f"<td>{_fmt_kr(d['resultat'])}</td><td>{d['kassa']:,.0f}</td></tr>".replace(",", " ")
                   for d in reversed(dagar[-30:]))
    return ("<details><summary>Resultat per dag (senaste 30)</summary><div class='panel'><table><tr><th>Dag</th>"
            "<th>Avgjorda spel</th><th>Vunna</th><th>Insats</th><th>Resultat</th><th>Kassa</th></tr>" + rows +
            "</table></div></details>")


def _matning(udata: Path) -> str:
    dbp = udata / "felodds.db"
    if not dbp.exists():
        return ""
    from . import databas as DB
    from .evaluate import bootstrap_ci
    con = DB.connect(dbp)
    try:
        a, b = DB.alla_clv(con), DB.alla_clv_alla(con)
    finally:
        con.close()
    def kort(namn, d, forkl):
        if d.empty:
            return _kort(namn, "–", forkl)
        m, lo, hi = bootstrap_ci(d["clv"].to_numpy())
        st = _status(len(d), (lo, hi))
        return _kort(namn, f"{_p(m, 1, True)}", f"{len(d)} ben, 95 % KI {_p(lo, 1, True)} till {_p(hi, 1, True)}. {st[0]}: {st[2]}. {forkl}",
                     _mater(len(d) / 300))
    return ("<h2 id='matning'>Mätning: slår vi marknaden?</h2><p class='sub'>CLV = vårt odds × Pinnacles rättvisa "
            "sannolikhet vid stängning − 1. Positivt betyder att vi fick bättre pris än marknadens slutbud, oavsett "
            "hur matchen gick. Det är det tydligaste tecknet på en verklig fördel och syns mycket snabbare än "
            "vinst och förlust.</p><div class='rad'>" +
            kort("CLV, benen i dagens spel", a, "Det förregistrerade kriteriet (avsnitt 11).") +
            kort("CLV, alla godkända ben", b, "Fler mätpunkter med samma regler; redovisas separat.") + "</div>")


# ------------------------------------------------------------------ hur vi räknar
# ------------------------------------------------------------------ körlogg
SYFTE = {"analys": "Analys", "stangning": "Stängningsodds"}


def _korlogg(udata: Path, n: int = 8) -> str:
    """Vad systemet har gjort: senaste körningarna i svensk tid."""
    dbp = udata / "felodds.db"
    if not dbp.exists():
        return ""
    from zoneinfo import ZoneInfo
    from . import databas as DB
    con = DB.connect(dbp)
    try:
        rows = con.execute(
            "SELECT h.id, h.hamtad, h.syfte, h.kvar, (SELECT COUNT(DISTINCT event_id) FROM odds o WHERE o.hamtning_id = h.id),"
            " (SELECT a.spel FROM dagens_analys a WHERE a.hamtning_id = h.id),"
            " (SELECT a.godkanda_ben FROM dagens_analys a WHERE a.hamtning_id = h.id)"
            " FROM hamtningar h ORDER BY h.id DESC LIMIT ?", (n,)).fetchall()
    finally:
        con.close()
    if not rows:
        return ""
    items = []
    for _, hamtad, syfte, kvar, matcher, spel, godk in rows:
        t = _svensk(hamtad, "%d/%m %H:%M")
        typ = SYFTE.get(str(syfte).split(" ")[0], str(syfte))
        detalj = f"{matcher} matcher"
        if spel is not None:
            detalj += f" · {godk} godkända ben · <b>{spel} spel</b>"
        items.append(f"<li><span class='kt'>{E(t)}</span><span class='kn'>{E(typ)}</span><span class='kd'>{detalj}"
                     f"{'' if kvar is None else f' · {kvar} anrop kvar'}</span></li>")
    return ("<details class='korlogg'><summary>Körlogg: vad systemet har gjort</summary><ul>" + "".join(items)
            + "</ul></details>")


# ------------------------------------------------------------------ sidan
def _sektion(id_: str, titel: str, under: str, innehall: str) -> str:
    return (f"<section id='{id_}' class='sektion'><div class='sekhuvud'><h2>{E(titel)}</h2>"
            + (f"<p class='sub'>{under}</p>" if under else "") + f"</div>{innehall}</section>")


def _diagram(titel: str, under: str, svg: str) -> str:
    return (f"<div class='panel diagram'><div class='dtitel'>{E(titel)}</div>"
            + (f"<div class='dunder'>{E(under)}</div>" if under else "") + f"{svg}</div>")


def _abbr_match(home: str, away: str) -> str:
    from .livemodel import FULLNAME_TO_ABBR
    return f"{FULLNAME_TO_ABBR.get(home, home)}–{FULLNAME_TO_ABBR.get(away, away)}"


def _db_data(udata: Path) -> dict:
    dbp = udata / "felodds.db"
    out = dict(kvar=None, analys=None, spel=[], clv=pd.DataFrame(), clv_alla=pd.DataFrame(), matcher=[],
               jamf=pd.DataFrame())
    if not dbp.exists():
        return out
    from . import databas as DB
    con = DB.connect(dbp)
    try:
        out["kvar"] = DB.senaste_kvot(con)
        out["analys"] = con.execute("SELECT datum, jamforda, godkanda_ben, spel FROM dagens_analys ORDER BY datum DESC "
                                    "LIMIT 1").fetchone()
        out["spel"] = DB.alla_spel(con)
        out["clv"], out["clv_alla"] = DB.alla_clv(con), DB.alla_clv_alla(con)
        if out["analys"]:
            out["matcher"] = DB.match_analys_for(con, out["analys"][0])
            out["jamf"] = DB.jamforelser_for(con, out["analys"][0])
    finally:
        con.close()
    return out


def _lopande_clv(d: pd.DataFrame) -> tuple[list, list]:
    import numpy as np
    v = d["clv"].to_numpy(float)
    pts, band = [], []
    for k in range(1, len(v) + 1):
        m = float(v[:k].mean())
        se = float(v[:k].std(ddof=1) / np.sqrt(k)) if k > 1 else 0.0
        pts.append((f"ben {k}", m))
        band.append((m - 1.96 * se, m + 1.96 * se))
    return pts, band


def _korningar_utc() -> list[tuple[int, int, str]]:
    from .budget import SKANNINGAR
    t = [(6, 30, "analys"), (17, 0, "uppdatering")]
    return t + [(int(x[:2]), int(x[3:]), "skanning") for x in SKANNINGAR]


def _korningstider(nu: datetime) -> list[str]:
    """Klockslagen i svensk tid då sidan byggs om (körningarna och Unibet-hämtningarna), sorterade. Webbläsaren väljer
    nästa efter klockan (nastaKorning i ULADDA_JS); förut räknades den när sidan byggdes och stod kvar (2026-12-30)."""
    from datetime import timezone
    u = nu.astimezone(timezone.utc)
    t = {f"{u.replace(hour=h, minute=m).astimezone(nu.tzinfo):%H:%M}" for h, m, _ in _korningar_utc()}
    return sorted(t | {f"{int(h):02d}:00" for x in AUTO_TIDER.values() for h in re.findall(r"[0-9]+", x)})


def _picks_data(db: dict, sb: Spelbok) -> list[dict]:
    """Alla föreslagna spel med utfall (från systemets egen övningsbok) för sidans papperskassa."""
    status = {x.get("dagens_spel_id"): x for x in sb.spel if x.get("dagens_spel_id") is not None}
    out = []
    for p in db["spel"]:
        x = status.get(p["id"])
        st = None if not x else x.get("status")
        odds_eff = p["odds"]
        if x and st == "vann" and x.get("insats"):
            odds_eff = 1 + x["utfall"] / x["insats"]
        out.append(dict(id=p["id"], datum=p["datum"], typ=p["typ"], odds=round(p["odds"], 3), p=round(p["p"], 4),
                        ev=round(p["ev"], 4), status=st, odds_eff=round(odds_eff, 3),
                        start=min((b.get("start") or "") for b in p["ben"]) if p["ben"] else "",
                        ben=[dict(match=_abbr_match(b["home"], b["away"]), val=b["val"], bolag=_bolag(b["bolag"]),
                                  odds=b["odds"], rattvist=round(1 / b["p_fair"], 2)) for b in p["ben"]]))
    return out


def _spelkort(p: dict, nr: int) -> str:
    ben = "".join(f"<li><span class='bm'>{E(b['match'])}</span><span class='bv'>{E(b['val'])}"
                  f"{' · favorit utan eget värde' if b.get('fyllnad') else ''}</span>"
                  f"<span class='bo'>{E(b['bolag'])} <b>{b['odds']:.2f}</b></span></li>" for b in p["ben"])
    impl, chans = 1 / p["odds"], p["p"]
    ev = p["ev"]
    return (f"<article class='pick' data-id='{p['id']}' data-odds='{p['odds']}' data-start='{E(p['start'])}'>"
            f"<div class='pt'><span class='picknr'>{nr}</span><span class='pchip'>{E(p['typ'])}</span>{_nedr(p.get('start'))}"
            f"<span class='pvalue{'' if ev >= 0.05 else ' svag'}'>{'Bra värde' if ev >= 0.05 else 'Litet värde'} "
            f"{_p(ev, 0, True)}</span></div>"
            f"<div class='pmid'><div><div class='plabel'>Odds</div><div class='pickodds'>{p['odds']:.2f}</div></div>"
            f"<div><div class='plabel'>Chans</div><div class='pchans'>{_p(chans, 0)}</div></div>"
            f"<div><div class='plabel'>Väntat</div><div class='pvant'>{ev * 100:+.0f} kr</div></div></div>"
            f"<div class='pbar'><span class='fyll' style='width:{chans * 100:.1f}%'></span>"
            f"<span class='bolag' style='left:{impl * 100:.1f}%'></span></div>"
            f"<div class='pbarleg'><span class='y'>▍ bolagets pris {_p(impl, 0)}</span>"
            f"<span class='g'>rättvis chans {_p(chans, 0)}</span></div>"
            f"<ul class='ben'>{ben}</ul></article>")


def _kompakta_matcher(ma: list, jf: pd.DataFrame) -> str:
    from .dashboard_matcher import _tid
    if not ma:
        return ""
    rows = []
    for m in ma:
        from . import nhl_tider as NT
        kl, _ = _tid(NT.officiell(m.get("start", ""), m.get("home", ""), m.get("away", "")) if m.get("start") else "")
        pin = None
        if not jf.empty:
            r = jf[(jf["event_id"] == m["event_id"]) & (jf["market"] == "h2h") & (jf["outcome"] == m["home"])]
            pin = None if r.empty else float(r["p_fair"].iloc[0])
        if m.get("p_marknad") is not None:
            pin = m["p_marknad"]
        mark = "" if pin is None else f"<i style='left:{pin * 100:.1f}%'></i>"
        from .livemodel import FULLNAME_TO_ABBR as A
        ph = m["p_cal"]
        rows.append(f"<a class='krad' href='#matcher'><span class='kt'><small>{E(_[:3])}</small> {E(kl)}</span>"
                    f"<span class='kl h'><b>{E(A.get(m['home'], m['home']))}</b> {_p(ph, 0)}</span>"
                    f"<span class='kb'><span class='h' style='width:{ph * 100:.1f}%'></span><span class='mitt50'></span>"
                    f"{mark}</span><span class='kl a'>{_p(1 - ph, 0)} <b>{E(A.get(m['away'], m['away']))}</b></span></a>")
    return ("<section class='sektion'><div class='sekhuvud'><h2>Kvällens matcher</h2><p class='sub'>Vår modells chans "
            "att vinna · gult streck = marknaden · mitten = 50/50</p></div>"
            f"<div class='kompakt'>{''.join(rows)}</div></section>")


KASSA_JS = """<script>{
// fotbollens momentum: deklareras först, eftersom livehämtningen körs direkt när sidan laddas (2026-12-08: en pågående
// match gav 'Cannot access FBMV before initialization' och stoppade resten av skriptet)
const FBMV={farliga:['Dangerous Attacks',1],sot:['Shots On Goal',3],skott:['Shots Total',1],hornor:['Corners',1]};
const pm=v=>(v>0?'+':v<0?'−':'')+Math.abs(Math.round(v)).toLocaleString('sv-SE')+' kr';
function el(t,c,txt){const e=document.createElement(t);if(c)e.className=c;if(txt!==undefined)e.textContent=txt;return e;}
function ritaKurva(box,kurva,tom){box.replaceChildren();if(kurva.length<2){box.append(el('div','tomt',
 tom||'Kurvan visas när ditt första spel är avgjort.'));return;}
 // ritas i skärmens egen bredd så att texten blir läsbar på telefonen; jämna steg på axeln (2026-12-06)
 const W=Math.max(300,Math.round(box.clientWidth||680)),H=W<520?190:240,L=48,R=58,T=14,B=14,vals=kurva.map(k=>k[1]).concat([0]);
 let lo=Math.min(...vals),hi=Math.max(...vals);const sp=(hi-lo)||100,rå=sp/3,mag=Math.pow(10,Math.floor(Math.log10(rå)));
 const steg=[1,2,2.5,5,10].map(f=>f*mag).find(v=>v>=rå)||10*mag;lo=Math.floor(lo/steg)*steg;hi=Math.ceil(hi/steg)*steg;
 if(hi===lo)hi=lo+steg;
 const x=i=>L+(W-L-R)*i/(kurva.length-1),y=v=>T+(H-T-B)*(hi-v)/(hi-lo),ns='http://www.w3.org/2000/svg';
 const svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 '+W+' '+H);
 const add=(n,a,t)=>{const e=document.createElementNS(ns,n);for(const k in a)e.setAttribute(k,a[k]);if(t)e.textContent=t;svg.append(e);return e;};
 const sist=kurva[kurva.length-1],farg=sist[1]>=0?'var(--good)':'var(--neg)';
 for(let v=lo;v<=hi+1e-9;v+=steg){if(Math.abs(v)<1e-9)continue;add('line',{x1:L,x2:W-R,y1:y(v),y2:y(v),stroke:'var(--grid)'});
  add('text',{x:L-8,y:y(v)+4,'text-anchor':'end',class:'ax'},Math.round(v).toLocaleString('sv-SE'));}
 const pts=kurva.map((k,i)=>x(i)+','+y(k[1])).join(' ');
 add('polygon',{points:x(0)+','+y(0)+' '+pts+' '+x(kurva.length-1)+','+y(0),fill:farg,'fill-opacity':.12});
 add('line',{x1:L,x2:W-R,y1:y(0),y2:y(0),stroke:'var(--axis)','stroke-dasharray':'4 3'});
 add('text',{x:W-R+6,y:y(0)+4,class:'ax'},'0 kr');
 add('polyline',{points:pts,fill:'none',stroke:farg,'stroke-width':2.5,'stroke-linejoin':'round','stroke-linecap':'round'});
 add('circle',{cx:x(kurva.length-1),cy:y(sist[1]),r:5,fill:farg});
 add('text',{x:x(kurva.length-1)+9,y:y(sist[1])+4,class:'lbl'},pm(sist[1]));
 box.append(svg);}
const SPORTER={hockey:['🏒','Hockey'],fotboll:['⚽','Fotboll'],sammanfattning:['📊','Sammanfattning']};
function sport(){try{const v=localStorage.getItem('betsystem-sport');if(SPORTER[v])return v;}catch(e){}return 'hockey';}
function visaFlik(){const h=(location.hash||'#idag').slice(1);const f=['idag','matcher','system','historik','lag'].includes(h)?h:
 (document.getElementById(h)?.closest('.flik')?.id||'idag');const sp=sport(),fot=document.getElementById('fotboll'),
 fh=document.getElementById('fotbollhist'),fs=document.getElementById('fotbollstat'),sm=document.getElementById('sammanfattning'),fmk=document.getElementById('fotbollmatch');
 const ff=sp==='fotboll'&&!['historik','system','matcher','lag'].includes(f)?'idag':f;   // fotbollen: Dagens spel, Matcher, Historik och Statistik
 document.querySelectorAll('.flik').forEach(x=>x.hidden=sp!=='hockey'||x.id!==f);
 document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('aktiv',sp!=='sammanfattning'&&a.getAttribute('href')==='#'+ff));
 if(sm)sm.hidden=sp!=='sammanfattning';document.body.classList.toggle('sp-samman',sp==='sammanfattning');
 document.querySelectorAll('.ts').forEach(t=>t.classList.toggle('vis',t.dataset.sport===sp));
 if(fot)fot.hidden=!(sp==='fotboll'&&ff==='idag');if(fh)fh.hidden=!(sp==='fotboll'&&ff==='historik');if(fs)fs.hidden=!(sp==='fotboll'&&ff==='system');
 if(fmk)fmk.hidden=!(sp==='fotboll'&&ff==='matcher');ritaFmk();
 const flg=document.getElementById('fotbolllag');if(flg)flg.hidden=!(sp==='fotboll'&&ff==='lag');if(typeof lagRita==='function')lagRita(sp,ff);
 document.body.classList.toggle('sp-fotboll',sp==='fotboll');ritaTidslinje();
 if(typeof vaxIn==='function'){synliga().forEach(vaxIn);bevakaAvgjorda();}
 const k=document.querySelector('.sportknapp');if(k){k.querySelector('.sportikon').textContent=SPORTER[sp][0];
  k.querySelector('.sportnamn').textContent=SPORTER[sp][1];}
 document.querySelectorAll('.sportmeny button').forEach(b=>b.classList.toggle('vald',b.dataset.sport===sp));}
{const k=document.querySelector('.sportknapp'),m=document.querySelector('.sportmeny');
 if(k&&m){const stang=()=>{m.hidden=true;k.setAttribute('aria-expanded','false');};
  k.addEventListener('click',e=>{e.stopPropagation();m.hidden=!m.hidden;k.setAttribute('aria-expanded',String(!m.hidden));});
  m.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{try{localStorage.setItem('betsystem-sport',b.dataset.sport);}catch(e){}
   stang();visaFlik();window.scrollTo({top:0,behavior:'instant'});}));
  document.addEventListener('click',stang);document.addEventListener('keydown',e=>{if(e.key==='Escape')stang();});}}
function visaLiga(){document.querySelectorAll('.ligaval').forEach(lv=>{const nyckel='betsystem-liga-'+(lv.dataset.grupp||'x');
 let v='alla';try{v=localStorage.getItem(nyckel)||'alla';}catch(e){}
 const knappar=[...lv.querySelectorAll('.lv')];if(!knappar.some(b=>b.dataset.liga===v))v='alla';
 knappar.forEach(b=>b.classList.toggle('vald',b.dataset.liga===v));
 lv.parentElement.querySelectorAll('.ligadel').forEach(x=>x.hidden=v!=='alla'&&x.dataset.liga!==v);});}
document.querySelectorAll('.ligaval .lv').forEach(b=>b.addEventListener('click',()=>{
 try{localStorage.setItem('betsystem-liga-'+(b.closest('.ligaval').dataset.grupp||'x'),b.dataset.liga);}catch(e){}visaLiga();}));
// Mjuka övergångar (plan avsnitt 49): höjden glider mellan delarna, och innehållet tonas in. Av för den som valt mindre rörelse.
const RORELSE=!(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches);
function glid(el,fore){if(!RORELSE||!el.animate)return;const efter=el.offsetHeight;if(Math.abs(efter-fore)<2)return;
 el.animate([{height:fore+'px'},{height:efter+'px'}],{duration:160,easing:'cubic-bezier(.2,.7,.2,1)'});}
// Matchrapportens meny: en del i taget
document.addEventListener('click',e=>{const b=e.target.closest('.rmeny button');if(!b||b.classList.contains('vald'))return;
 const r=b.closest('.rapport,.nlmer'),inn=r.querySelector('.rinnehall'),fore=inn?inn.offsetHeight:0;
 r.querySelectorAll('.rmeny button').forEach(x=>{x.classList.toggle('vald',x===b);x.setAttribute('aria-selected',String(x===b));});
 r.querySelectorAll('.rdel').forEach(x=>x.hidden=x.dataset.rd!==b.dataset.rd);
 if(inn)glid(inn,fore);b.scrollIntoView({block:'nearest',inline:'nearest',behavior:RORELSE?'smooth':'auto'});});
// Dagens tidslinje: det som har passerat tonas ned och det som står näst på tur markeras (sidan är statisk).
function ritaTidslinje(){const nu=Date.now();document.querySelectorAll('.tl').forEach(tl=>{let nasta=null,forsta=null;
 tl.querySelectorAll('.tlh').forEach(e=>{const t=Date.parse(e.dataset.t);const forbi=!(t>nu);
  e.classList.toggle('forbi',forbi);e.classList.remove('nasta');if(!forbi&&!nasta)nasta=e;if(e.classList.contains('pagar')&&!forsta)forsta=e;
  const n=e.querySelector('.tlnedr');if(n&&(forbi||e!==nasta))n.remove();});
 if(nasta){nasta.classList.add('nasta');let n=nasta.querySelector('.tlnedr');if(!n){n=el('small','tlnedr');nasta.querySelector('b').after(n);}
  const m=Math.max(1,Math.round((Date.parse(nasta.dataset.t)-nu)/6e4)),h=Math.floor(m/60);n.textContent='om '+(h?h+' h '+(m%60)+' min':m+' min');}
 tlAxel(tl,nu);
 const mal=forsta||nasta,steg=forsta?'p':'n';   // en pågående match går före nästa händelse
 if(mal&&tl.offsetParent&&tl.dataset.rullad!==steg&&tl.dataset.rullad!=='p'){tl.dataset.rullad=steg;tl.scrollLeft=Math.max(0,mal.offsetLeft-tl.querySelector('.tlh').offsetLeft);}});}
// Vågrät linje under korten med en prick där klockan är just nu, mellan föregående och nästa händelse (2026-12-07, användarens önskemål)
function tlAxel(tl,nu){const kort=[...tl.querySelectorAll('.tlh')];if(!kort.length||!tl.offsetParent)return;
 let ax=tl.querySelector('.tlaxel');if(!ax){ax=el('div','tlaxel');ax.setAttribute('aria-hidden','true');ax.append(el('i','tlfyll'),el('i','tlpunkt'));tl.append(ax);}
 ax.querySelectorAll('.tlstreck').forEach(x=>x.remove());
 const start=kort[0].offsetLeft,sist=kort[kort.length-1],slut=sist.offsetLeft+sist.offsetWidth;
 const c=kort.map(e=>e.offsetLeft+e.offsetWidth/2),t=kort.map(e=>Date.parse(e.dataset.t)),n=kort.length-1;let x;
 if(nu<=t[0])x=c[0]-Math.min(1,(t[0]-nu)/72e5)*(c[0]-start);
 else if(nu>=t[n])x=c[n]+Math.min(1,(nu-t[n])/72e5)*(slut-c[n]);
 else{let i=0;while(i<n-1&&t[i+1]<=nu)i++;x=c[i]+(c[i+1]-c[i])*(nu-t[i])/Math.max(1,t[i+1]-t[i]);}
 c.forEach((v,i)=>{const s=el('i','tlstreck'+(t[i]<=nu?' forbi':''));s.style.left=(v-start)+'px';ax.append(s);});
 ax.style.left=start+'px';ax.style.width=(slut-start)+'px';ax.style.setProperty('--x',Math.round(x-start)+'px');}
document.addEventListener('click',e=>{const h=e.target.closest('.tlh.tlmatch');if(h){location.hash='#matcher';window.scrollTo({top:0,behavior:'instant'});}});
setInterval(ritaTidslinje,30000);window.addEventListener('resize',()=>ritaTidslinje());
// Nedräkning till avspark (plan avsnitt 50)
function ritaNedr(){const nu=Date.now();document.querySelectorAll('.nedr').forEach(e=>{const d=Date.parse(e.dataset.start)-nu;
 let t='';const st=e.classList.contains('stopp');if(!(d>0))t=st?'stängt':'startad';else if(d<=864e5){const m=Math.round(d/6e4),h=Math.floor(m/60);t=(st?'':'om ')+(h?h+' h '+(m%60)+' min':m+' min');}
 else if(st)t=Math.round(d/864e5)+' d';
 e.textContent=t;e.classList.toggle('snart',d>0&&d<=18e5);e.classList.toggle('startad',!(d>0));});}
setInterval(ritaNedr,30000);
// fotbollens matchkort: matcher som startade för mer än tre timmar sedan döljs, ligor utan matcher likaså
const FBBORTA=9;   // timmar efter avspark som ett fotbollskort står kvar (som hockeyns, 2026-12-07)
const FBUTAN=2;    // kort utan livedata (ligor utan apifootball, 2026-12-14) döljs två timmar efter avspark
function ritaFmk(){const nu=Date.now();document.querySelectorAll('.fmk[data-start]').forEach(k=>k.hidden=nu-Date.parse(k.dataset.start)>(k.dataset.utan?FBUTAN:FBBORTA)*36e5);
 if(typeof fbOrdna==='function')fbOrdna();else document.querySelectorAll('.fmliga').forEach(s=>{const n=s.querySelectorAll('.fmk:not([hidden])').length;s.hidden=!n;const b=s.querySelector('.blkn');if(b)b.textContent=String(n);});}
setInterval(ritaFmk,6e4);
// felodds i filerna: döljs vid matchens start, och hela delen när inget är kvar (2026-12-14)
function ritaFelodds(){const nu=Date.now();document.querySelectorAll('.ufel[data-felstart]').forEach(r=>{r.hidden=nu>=Date.parse(r.dataset.felstart);});
 document.querySelectorAll('.ufelblk').forEach(b=>{b.hidden=!b.querySelector('.ufel:not([hidden])');});}
ritaFelodds();setInterval(ritaFelodds,6e4);
// Historiken: filter och en rad per vecka
function ritaHist(w){const f=w.dataset.filter||'alla',u=w.dataset.utfall||'alla';let dag=null,synligaIDag=0,syns=0;const veckor={},ku=[];
 const slutaDag=()=>{if(dag)dag.hidden=!synligaIDag;};
 w.querySelectorAll('.hist > *').forEach(e=>{if(e.classList.contains('hdag')){slutaDag();dag=e;synligaIDag=0;return;}
  if(!e.classList.contains('hrad'))return;
  const typ=f==='alla'||e.dataset.typ===f,vis=typ&&(u==='alla'||e.dataset.st===u);e.hidden=!vis;if(vis){synligaIDag++;syns++;}
  if(!typ||f==='alla'&&e.dataset.dubbel)return;   // singel som ingår i en visad kombo av två singlar: kombon räknas i stället (2026-12-19)
  const v=e.dataset.v||'';const x=veckor[v]||(veckor[v]={n:0,in:0,vant:0,kr:0});
  if(e.dataset.st==='oppen')x.vant++;else if(e.dataset.st!=='ogiltigt'){x.n++;if(e.dataset.st==='vann')x.in++;const kr=parseFloat(e.dataset.kr)||0;x.kr+=kr;ku.unshift([v,kr]);}});
 slutaDag();const ing=w.querySelector('.hingen');if(ing)ing.hidden=syns>0;
 // summan, kurvan och veckorna följer typen, aldrig utfallet
 w.querySelectorAll('.hsum').forEach(e=>{e.hidden=e.dataset.hs!==f&&w.querySelectorAll('.hsum').length>1;});
 const kb=w.querySelector('.hkurva');if(kb){let s=0;ritaKurva(kb,[['start',0]].concat(ku.map(k=>[k[0],s+=k[1]])),'Kurvan visas när det första spelet är avgjort.');}
 const box=w.querySelector('.hveckor');if(!box)return;box.replaceChildren();
 const lista=Object.entries(veckor).filter(([v])=>v).sort((a,b)=>b[0].localeCompare(a[0]));if(!lista.length)return;
 box.append(el('div','dtitel','Per vecka'));
 for(const [v,x] of lista){const r=el('div','vrad');const bar=el('span','vbar');const fy=el('i');
  fy.style.width=((x.n?x.in/x.n:0)*100)+'%';bar.append(fy);
  r.append(el('span','vnamn','v. '+Number(v.split('-')[1])),bar,
   el('span','vtxt',x.n?x.in+' av '+x.n+' gick in':x.vant+' väntar'),
   el('span','vkr '+(x.kr>0?'pos':x.kr<0?'neg':''),x.n?pm(x.kr)+' ('+pc(x.kr/(100*x.n))+')':''));box.append(r);}}
function pc(a){const v=Math.round(a*100);return v===0?'0 %':(v>0?'+':'−')+Math.abs(v)+' %';}
document.addEventListener('click',e=>{const b=e.target.closest('.hlada [data-hf],.hlada [data-hu]');if(!b)return;const w=b.closest('.hlada');
 if(b.dataset.hf)w.dataset.filter=b.dataset.hf;else w.dataset.utfall=b.dataset.hu;
 b.parentNode.querySelectorAll('button').forEach(x=>{x.classList.toggle('vald',x===b);x.setAttribute('aria-pressed',String(x===b));});ritaHist(w);});
document.querySelectorAll('.hlada').forEach(ritaHist);
// Provperioden | Testperioden (2026-12-19): en del i taget, valet sparas per flik
{const PV='betsystem-period-'+(document.querySelector('.pseg [data-pv=jan]')?'jan':'test');const visa=(w,v)=>{w.querySelectorAll(':scope>.pseg button').forEach(b=>b.classList.toggle('vald',b.dataset.pv===v));
  w.querySelectorAll(':scope>.pdel').forEach(d=>{d.hidden=d.dataset.pv!==v;if(!d.hidden)d.querySelectorAll('.hlada').forEach(ritaHist);});};
 let spar={};try{spar=JSON.parse(sessionStorage.getItem(PV)||'{}')||{};}catch(e){}
 document.querySelectorAll('.pvaxel').forEach((w,i)=>{w.dataset.pi=i;if(spar[i])visa(w,spar[i]);});
 document.addEventListener('click',e=>{const b=e.target.closest('.pseg button');if(!b)return;const w=b.closest('.pvaxel');visa(w,b.dataset.pv);
  spar[w.dataset.pi]=b.dataset.pv;try{sessionStorage.setItem(PV,JSON.stringify(spar));}catch(e){}});}
// kurvorna ritas om när rutan får en ny bredd (dold flik som visas, vriden telefon)
if('ResizeObserver' in window){const RO=new ResizeObserver(es=>{for(const e of es){const w=Math.round(e.contentRect.width);
 if(!w||e.target._w===w)continue;const forsta=e.target._w===undefined;e.target._w=w;if(forsta&&e.target.querySelector('svg')&&w===e.target.querySelector('svg').viewBox.baseVal.width)continue;
 ritaHist(e.target.closest('.hlada'));}});
 document.querySelectorAll('.hkurva').forEach(b=>RO.observe(b));}
// Ladda om-knappen uppe till vänster. Sidan frågar var andra minut, och när appen öppnas igen, om en nyare version
// finns; då får knappen en liten prick (ersätter rutan "Ny data finns", 2026-12-06).
{const knapp=document.querySelector('.laddaom');const mt=document.querySelector("meta[name='felodds-byggd']");const v=mt?mt.content:'';
 if(knapp)knapp.addEventListener('click',()=>{knapp.classList.add('snurrar');knapp.setAttribute('aria-label','Uppdaterar');location.reload();});
 const kolla=()=>{if(!knapp||!v||location.protocol.indexOf('http')!==0||document.hidden||knapp.classList.contains('ny'))return;
  fetch(location.pathname+'?v='+Date.now(),{cache:'no-store',credentials:'same-origin'}).then(r=>r.ok?r.text():'').then(t=>{
   const m=/name='felodds-byggd' content='([^']+)'/.exec(t||'');if(m&&m[1]>v){knapp.classList.add('ny');
    knapp.title='Ny data finns: tryck för att uppdatera';knapp.setAttribute('aria-label','Ny data finns, uppdatera sidan');}}).catch(()=>{});};
 setInterval(kolla,12e4);document.addEventListener('visibilitychange',kolla);}
// Svep mellan flikarna på telefonen (plan avsnitt 50)
{let x0=null,y0=0,t0=0;const hinder='.tl,.rmeny,.hfilter,.scroll,table,input,textarea,select,.ligaval,.ulankar,.brickor,svg,.alm,.tlh';
 const main=document.querySelector('main');
 if(main){main.addEventListener('touchstart',e=>{if(e.touches.length!==1||e.target.closest(hinder)){x0=null;return;}
   x0=e.touches[0].clientX;y0=e.touches[0].clientY;t0=Date.now();},{passive:true});
  main.addEventListener('touchend',e=>{if(x0===null)return;const t=e.changedTouches[0],dx=t.clientX-x0,dy=t.clientY-y0;x0=null;
   if(Math.abs(dx)<70||Math.abs(dx)<1.8*Math.abs(dy)||Date.now()-t0>700)return;
   const lankar=[...document.querySelectorAll('nav a')].filter(a=>a.offsetParent);const i=lankar.findIndex(a=>a.classList.contains('aktiv'));
   const ny=lankar[i+(dx<0?1:-1)];if(i<0||!ny)return;document.body.dataset.svep=dx<0?'v':'h';location.hash=ny.getAttribute('href');
   window.scrollTo({top:0,behavior:'instant'});setTimeout(()=>{delete document.body.dataset.svep;},400);},{passive:true});}}
// Att ladda upp: matcher som startat räknas bort, och varje liga visar hur många som är inne (plan avsnitt 50)
function ritaAttLadda(){const nu=Date.now(),sd=new Date(nu-36e6).toISOString().slice(0,10);document.querySelectorAll('.al').forEach(al=>{let kvar=0,alla=0,idag=0;
 al.querySelectorAll('.algrupp').forEach(g=>{let k=0,n=0;g.querySelectorAll('.alc').forEach(c=>{const ute=!(Date.parse(c.dataset.start)>nu);
   c.hidden=ute;if(ute)return;n++;if(!c.classList.contains('klar'))k++;});
  // NHL: bara kvällens speldag räknas som kvar; senare speldagar visas lugnt tills det är deras kväll (användaren 2026-12-07)
  const dd=g.dataset.dag?Math.round((Date.parse(g.dataset.dag)-Date.parse(sd))/864e5):0,sen=dd>0;
  g.hidden=!n;alla+=n;if(!sen){kvar+=k;idag+=n;}g.classList.toggle('senare',sen);const a=g.querySelector('.alant');if(a)a.textContent=(n-k)+'/'+n;
  const f=g.querySelector('.albar i');if(f)f.style.width=(n?(n-k)/n*100:0)+'%';g.classList.toggle('klar',n>0&&!k);
  if(!g.dataset.init){g.dataset.init='1';g.open=!!k&&!sen;}      // ligor där allt är inne och senare speldagar fälls ihop
  if(g.dataset.dag){const l=g.querySelector('.alliga');if(l&&(dd===0||dd===1))l.textContent='NHL '+(dd?'i morgon':'ikväll');}});
 const sek=al.closest('.attladda');if(sek)sek.hidden=!alla;const sum=al.querySelector('.alsum');
 // påminnelse: NHL efter kl. 18 svensk tid samma kväll, fotboll när en match som inte är inne börjar inom två timmar
 const tim=Number(new Date().toLocaleString('sv-SE',{timeZone:'Europe/Stockholm',hour:'2-digit',hour12:false}));
 const snart=[...al.querySelectorAll('.algrupp:not(.senare) .alc:not(.klar):not([hidden])')].some(c=>Date.parse(c.dataset.start)-nu<72e5);
 const dags=kvar>0&&(al.dataset.sport==='hockey'?tim>=18:snart);al.classList.toggle('dags',dags);
 if(sum){sum.textContent=kvar?(dags?'Dags att ladda upp · ':'')+(kvar===1?'1 match kvar':kvar+' matcher kvar'):idag?'Allt är inne':'';
  sum.classList.toggle('klar',!kvar);}});}
setInterval(ritaAttLadda,60000);
document.addEventListener('click',e=>{const b=e.target.closest('[data-tillmal]');if(!b)return;const m=document.getElementById(b.dataset.tillmal);
 if(!m)return;m.querySelectorAll('details.uladd').forEach(d=>d.open=true);m.scrollIntoView({block:'start',behavior:RORELSE?'smooth':'auto'});});
// ---- Staplar som växer fram när en flik öppnas (2026-12-06). Pengar och resultat visas direkt, utan uppräkning (2026-12-30)
const STAPLAR='.stfyll,.stband,.gaps i,.kfyll,.albar i,.vbar i,.mater>div,.vkbar i,.pkfyll';
function vaxIn(rot){if(!RORELSE||!rot)return;rot.querySelectorAll(STAPLAR).forEach(e=>{e.classList.remove('vx');void e.offsetWidth;e.classList.add('vx');});}
function synliga(){return [...document.querySelectorAll('.flik,#fotboll,#fotbollhist,#fotbollstat,#fotbollmatch,#sammanfattning')].filter(x=>!x.hidden);}
// matchrapportens Spelare på mobilen: ett lag i taget (2026-12-07)
document.addEventListener('click',e=>{const b=e.target.closest('.rspval .nllv');if(!b)return;const w=b.closest('.rdel');w.querySelectorAll('.rspval .nllv').forEach(x=>{const ja=x===b;x.classList.toggle('vald',ja);x.setAttribute('aria-pressed',ja?'true':'false');});const t=w.querySelector('.rsptva');if(t)t.dataset.vald=b.dataset.sida;});
// startuppställningarna: en kedja i taget (2026-12-07)
document.addEventListener('click',e=>{const b=e.target.closest('.lnval button');if(!b)return;const w=b.closest('.rdel');w.querySelectorAll('.lnval button').forEach(x=>{const ja=x===b;x.classList.toggle('vald',ja);x.setAttribute('aria-pressed',ja?'true':'false');});w.querySelectorAll('.lnvy').forEach(v=>v.hidden=v.dataset.l!==b.dataset.l);});
// Startuppställningar i Flashscore-stil (2026-12-07): spelarbilder ur NHL:s trupplista, mål och assist ur matchens boxscore.
// Trupplistan begärs per säsong: '/roster/EDM/current' skickas vidare till api-web.nhle.com, som webbläsaren inte får läsa.
const LNTRUPP='betsystem-trupp',LNBOX={},LNHAMTAR={};let LNT={};try{LNT=JSON.parse(localStorage.getItem(LNTRUPP)||'{}')||{};}catch(e){}
const lnNorm=t=>String(t||'').normalize('NFD').replace(/[^a-zA-Z]/g,'').toLowerCase();
async function lnTrupp(ab){const c=LNT[ab];if(c&&Date.now()-c.t<12*36e5)return c.s;if(LNHAMTAR['t'+ab])return null;LNHAMTAR['t'+ab]=true;
 try{const nu=new Date(),y=nu.getUTCFullYear()-(nu.getUTCMonth()<6?1:0);const d=await nhlJson('/roster/'+ab+'/'+y+(y+1));const s=[];
  ['forwards','defensemen','goalies'].forEach(k=>(d[k]||[]).forEach(p=>s.push([p.sweaterNumber,lnNorm((p.lastName||{}).default),p.headshot||''])));
  LNT[ab]={t:Date.now(),s};try{localStorage.setItem(LNTRUPP,JSON.stringify(LNT));}catch(e){}return s;}
 catch(e){return null;}finally{LNHAMTAR['t'+ab]=false;}}
function lnBild(s,nr,namn){const n=lnNorm(namn);let p=s.find(x=>String(x[0])===String(nr)&&x[1]===n);
 if(!p){const f=s.filter(x=>x[1]===n);if(f.length===1)p=f[0];}return p&&p[2]&&p[2].indexOf('https://assets.nhle.com/')===0?p[2]:'';}
async function lnFoton(is){const lag=[...new Set([...is.querySelectorAll('.lnhalva[data-lag]')].map(h=>h.dataset.lag))];
 for(const ab of lag){const s=await lnTrupp(ab);if(!s)continue;
  is.querySelectorAll('.lnhalva[data-lag="'+ab+'"] .lnsp[data-namn]').forEach(sp=>{const b=sp.querySelector('.lnbild');
   // tröjnumret ur NHL:s trupplista när DailyFaceoff saknar det (bara vid entydigt efternamn)
   if(!sp.dataset.nr){const f=s.filter(x=>x[1]===lnNorm(sp.dataset.namn));if(f.length===1&&f[0][0]){sp.dataset.nr=String(f[0][0]);const i=sp.querySelector('.lnetk i');if(i)i.textContent=String(f[0][0]);}}
   if(b.classList.contains('foto'))return;
   const u=lnBild(s,sp.dataset.nr,sp.dataset.namn);if(u){b.style.backgroundImage="url('"+u+"')";b.classList.add('foto');}});}}
const LNPUCK="<svg viewBox='0 0 20 20' aria-hidden='true'><ellipse cx='10' cy='12' rx='7.5' ry='3.4' fill='#7d8792'/><rect x='2.5' y='8.2' width='15' height='3.8' fill='#7d8792'/><ellipse cx='10' cy='8.2' rx='7.5' ry='3.4' fill='#e8eef4'/></svg>";
// Små mörka märken vid porträttet i Flashscores stil: puck för mål, A för assist, antal bara över 1 (2026-12-21)
function lnMarke(inn,antal,titel,kl){const s=document.createElement('span');s.className=kl;s.title=titel;s.setAttribute('aria-label',titel);s.innerHTML=inn;if(antal>1){const u=document.createElement('b');u.textContent=String(antal);s.append(u);}return s;}
function lnRitaHandelser(is,box){const st=(box&&box.playerByGameStats)||{};const per={};
 [['homeTeam','homeTeam'],['awayTeam','awayTeam']].forEach(([k,t])=>{const ab=((box||{})[t]||{}).abbrev;if(!ab)return;const m={};
  ['forwards','defense','goalies'].forEach(g=>((st[k]||{})[g]||[]).forEach(p=>{m[String(p.sweaterNumber)]={g:p.goals||0,a:p.assists||0,n:lnNorm((p.name||{}).default)};}));per[ab]=m;});
 is.querySelectorAll('.lnhalva[data-lag] .lnsp[data-nr]').forEach(sp=>{const ev=sp.querySelector('.lnev');if(!ev)return;
  let x=(per[sp.closest('.lnhalva').dataset.lag]||{})[sp.dataset.nr];if(x&&x.n&&!x.n.endsWith(lnNorm(sp.dataset.namn)))x=null;const ny=[];
  // efter nedsläpp är NHL:s matchstatistik facit: en spelare i DailyFaceoffs kedjor som inte står i den spelar inte (2026-12-08)
  const alla=Object.values(per[sp.closest('.lnhalva').dataset.lag]||{}),ej=alla.length>=15&&!alla.some(v=>v.n&&v.n.endsWith(lnNorm(sp.dataset.namn)));
  if(sp.classList.contains('ejspel')!==ej){sp.classList.toggle('ejspel',ej);sp.title=ej?sp.title.split(' (')[0]+' (spelar inte enligt NHL)':sp.title.split(' (')[0];}
  if(x&&x.g)ny.push(lnMarke(LNPUCK,x.g,x.g===1?'1 mål':x.g+' mål','m'));if(x&&x.a)ny.push(lnMarke('A',x.a,x.a===1?'1 assist':x.a+' assist','a'));
  const sig=ny.map(n=>n.title).join('|');if(ev.dataset.sig===sig)return;if(ev.dataset.sig!==undefined)ny.forEach(n=>n.classList.add('ny'));ev.dataset.sig=sig;ev.replaceChildren(...ny);});}
async function lnHandelser(art,is){const id=Number(art.dataset.kvid);if(!id)return;const g=(KV.g||[]).find(x=>x.id===id);if(!g)return;const l=kvLage(g);if(l.kl==='kommer')return;
 const d=(KV.det||{})[id];let box=d&&d.box;const c=LNBOX[id];
 if(!box||(l.kl==='live'&&Date.now()-((KV.detTid||{})[id]||0)>3e4)){
  if(c&&(l.kl==='slut'?c.slut:Date.now()-c.t<3e4))box=c.box;
  else if(!LNHAMTAR['b'+id]){LNHAMTAR['b'+id]=true;try{const b=await nhlJson('/gamecenter/'+id+'/boxscore');LNBOX[id]={t:Date.now(),box:b,slut:l.kl==='slut'};box=b;}catch(e){box=box||(c&&c.box);}finally{LNHAMTAR['b'+id]=false;}}}
 if(box)lnRitaHandelser(is,box);}
// Under och efter matchen döljs Matchrapporten: kedjorna flyttas då till en egen flik i Matchstatistik, där mål och assist syns.
function lnTillStat(art,det){const k=art.querySelector('.rapport .rdel[data-rd=uppstallning]');if(!k||!k.querySelector('.lnis'))return;
 const b=el('button','','Startuppställningar');b.type='button';b.dataset.rd='uppstallning';b.setAttribute('role','tab');b.setAttribute('aria-selected','false');
 const meny=det.querySelector('.rmeny');meny.insertBefore(b,meny.querySelector('[data-rd=momentum]'));
 const p=el('div','rdel');p.dataset.rd='uppstallning';p.hidden=true;p.append(...k.childNodes);det.querySelector('.rinnehall').append(p);lnSpelas(p);}
// När matchen börjat visas lagets senast kända kedjor i stället för "Inte släppt än"; NHL:s matchstatistik stryker dem som inte spelar (2026-12-21)
function lnSpelas(p){p.querySelectorAll('.lnis').forEach(x=>x.classList.add('spelas'));p.querySelectorAll('.lnforra').forEach(f=>{f.hidden=false;const t=f.parentNode.querySelector('.lnej');if(t)t.remove();});
 const ab=[...new Set([...p.querySelectorAll('.lnhalva.gammal')].map(h=>h.dataset.lag))];if(ab.length&&!p.querySelector('.lngnot')){const kl=p.querySelector('.lnkalla');if(kl)kl.after(el('p','lnkalla lngnot',ab.join(' och ')+': senast kända kedjor'));}}
// Kedjorna hämtas på nytt fram till nedsläpp (2026-12-08, användaren: "så tidigt som möjligt och accurate"): sidan frågar
// Cloudflare-tjänsten (/dfo/<lag>, DailyFaceoffs sida, sparad tio minuter i tjänsten) var femte minut från åtta timmar före
// nedsläpp och ritar om isen när kedjorna är nyare än de sparade. Samma regel som molnkörningen för om de gäller kvällens
// match: uppdaterade högst 14 timmar före nedsläpp (dashboard_matcher._slappt).
const LNDFO={},LNHO=170,LNYL={h:[20,49,74],a:[159,135,106]};
function lnXled(n){return ({1:[50],2:[25,75],3:[17,50,83],4:[13,37,63,87]})[n]||Array.from({length:n},(_,i)=>100*(i+1)/(n+1));}
function lnEfter(n){const d=String(n||'').split(' ').filter(Boolean);return d.length>1?d.slice(1).join(' '):String(n||'');}
function lnSp(p,x,y,extra,tat){const s=el('span','lnsp'+(p?'':' tom')+(tat?' tat':''));s.style.left=x.toFixed(1)+'%';s.style.top=y.toFixed(2)+'%';
 if(!p){s.append(el('span','lnbild'));const e=el('span','lnetk');e.append(el('b','','–'));s.append(e);return s;}
 s.dataset.nr=p[1]||'';s.dataset.namn=lnEfter(p[0]);s.title=p[0];const b=el('span','lnbild');b.append(el('span','lnev'));
 const e=el('span','lnetk');e.append(el('i','',p[1]||''),el('b','',lnEfter(p[0])));s.append(b,e);if(extra)s.append(el('em','',extra));return s;}
function lnPp(fem,yg,yd,yf){const f=fem.filter(x=>x[3]==='F'),d=fem.filter(x=>x[3]==='D');if(!fem.length)return [lnSp(null,50,yd)];let pl,sp;
 if(d.length>=2){pl=[[33,yf],[67,yf]].slice(0,d.length).concat([[17,yd],[83,yd],[50,yg]].slice(0,f.length));sp=d.slice(0,2).concat(f.slice(0,3));}
 else{pl=d.map(()=>[50,yf]).concat([[17,yd],[50,yd],[83,yd],[50,yg]].slice(0,f.length));sp=d.concat(f.slice(0,4));}
 return sp.map((p,i)=>pl[i]?lnSp(p,pl[i][0],pl[i][1]):null).filter(Boolean);}
function lnSida(t,l,borta){const L=t.L||{},[yg,yd,yf]=LNYL[borta?'a':'h'].map(v=>100*v/LNHO);
 if(l.indexOf('pp')===0)return lnPp(L[l]||[],yg,yd,yf);
 const mv=t.mv?[t.mv[0],t.mv[1]]:(L.g||[])[0]||null,f=L['f'+l]||[],d=L['d'+l]||[];
 const ut=[lnSp(mv,50,yg,t.mv?t.mv[2]:'')];d.forEach((p,i)=>ut.push(lnSp(p,lnXled(d.length)[i],yd)));
 if(f.length)f.forEach((p,i)=>ut.push(lnSp(p,lnXled(f.length)[i],yf,'',f.length>3)));else ut.push(lnSp(null,50,yf));return ut;}
function lnSlappt(t,start){const u=Date.parse(t.upp||'');return !!t.L&&Object.keys(t.L).length>0&&Number.isFinite(u)&&u>=start-14*36e5&&u<=start+36e5;}
function lnRita(w,d){const start=Date.parse(w.dataset.start),sh=lnSlappt(d.h,start),sa=lnSlappt(d.a,start);if(!(sh||sa))return;
 const ab=w.dataset.ab.split('|'),forr=(w.querySelector('.lnval button.vald')||{}).dataset,vald=(forr&&forr.l)||'1';
 const val=[['1','Femma 1'],['2','Femma 2'],['3','Femma 3'],['4','Femma 4'],['pp1','PP1'],['pp2','PP2']];
 const knappar=el('div','lnval');knappar.setAttribute('role','group');knappar.setAttribute('aria-label','Välj femma');
 val.forEach(([k,n])=>{const b=el('button',k===vald?'vald':'',n);b.type='button';b.dataset.l=k;b.setAttribute('aria-pressed',k===vald?'true':'false');knappar.append(b);});
 const mall=w.parentNode.querySelector('template.lnmall');if(!mall)return;const is=mall.content.firstElementChild.cloneNode(true);
 val.forEach(([k])=>{const vy=el('div','lnvy');vy.dataset.l=k;vy.hidden=k!==vald;
  [[d.h,sh,false,ab[0],22],[d.a,sa,true,ab[1],78]].forEach(([t,ok,borta,lag,y])=>{const h=el('div','lnhalva');
   const s=el('span','lnejsl','Inte släppt än');s.style.top=y+'%';
   if(ok){h.dataset.lag=lag;h.append(...lnSida(t,k,borta));}else if(Object.keys(t.L||{}).length){h.classList.add('gammal');h.dataset.lag=lag;h.append(s,...lnSida(t,k,borta));}else h.append(s);vy.append(h);});
  is.append(vy);});
 const upp=Math.max(...[d.h,d.a].map(t=>Date.parse(t.upp||'')||0));
 const kalla=el('p','lnkalla','DailyFaceoff · uppdaterad '+new Date(upp).toLocaleTimeString('sv-SE',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Stockholm'}));
 w.replaceChildren(knappar,is,kalla);if(w.closest('.kvstat'))lnSpelas(w);
 const art=w.closest('.rapport');const mb=art&&art.querySelector('.rmeny button[data-rd=uppstallning]');
 if(mb&&mb.classList.contains('ejsl')){mb.classList.remove('ejsl');const sm=mb.querySelector('small');if(sm)sm.remove();}
 if(w.offsetParent)lnFoton(is);}
async function lnDfoHamta(slug){const c=LNDFO[slug],nu=Date.now();if(c&&(c.hamtar||nu-c.t<9*6e4))return c.v;
 LNDFO[slug]={t:c?c.t:0,v:c?c.v:null,hamtar:true};
 try{const v=await hamtaJson(LIVEBAS+'/dfo/'+slug);LNDFO[slug]={t:nu,v:v&&v.L?v:null};}
 catch(e){LNDFO[slug]={t:nu+6e5,v:c?c.v:null};}return LNDFO[slug].v;}
async function lnDfoKoll(){if(!LIVEBAS||document.hidden)return;const nu=Date.now();
 for(const w of document.querySelectorAll('.lnwrap[data-dfo]')){const st=Date.parse(w.dataset.start);if(!(st-nu<=8*36e5&&nu-st<=10*6e4))continue;
  let d;try{d=JSON.parse(w.dataset.ln||'{}');}catch(e){continue;}if(!d.h||!d.a)continue;
  const slugs=w.dataset.dfo.split('|');let andrat=false;
  for(const [i,s] of [[0,'h'],[1,'a']]){const k=await lnDfoHamta(slugs[i]);if(!k)continue;const t=d[s],ny=Date.parse(k.upp||'')||0,gl=Date.parse(t.upp||'')||0;
   if(ny>gl||(!Object.keys(t.L||{}).length&&Object.keys(k.L).length)){t.upp=k.upp;t.L=k.L;andrat=true;}}
  if(andrat){w.dataset.ln=JSON.stringify(d);lnRita(w,d);}}}
setTimeout(lnDfoKoll,4000);setInterval(lnDfoKoll,5*6e4);document.addEventListener('visibilitychange',()=>{if(!document.hidden)lnDfoKoll();});
function lnUppdatera(){document.querySelectorAll('.rdel[data-rd=uppstallning]:not([hidden]) .lnis').forEach(is=>{if(!is.offsetParent)return;
 lnFoton(is);const art=is.closest('article.match');if(art)lnHandelser(art,is);});}
document.addEventListener('click',e=>{const b=e.target.closest('.rmeny button[data-rd=uppstallning],.lnval button,details.rapport>summary');if(b)setTimeout(lnUppdatera,60);});
setInterval(()=>{if(!document.hidden)lnUppdatera();},15e3);
// veckoknapparna: ett veckokort i taget (2026-12-07)
document.addEventListener('click',e=>{const b=e.target.closest('.vkknapp');if(!b)return;const w=b.closest('.vkv');w.querySelectorAll('.vkknapp').forEach(x=>{const ja=x===b;x.classList.toggle('vald',ja);x.setAttribute('aria-pressed',ja?'true':'false');});w.querySelectorAll(':scope>.vk').forEach(k=>{const ja=k.dataset.v===b.dataset.v;k.hidden=!ja;if(ja)vaxIn(k);});});
document.addEventListener('click',e=>{const b=e.target.closest('[data-tillsport]');if(!b)return;
 try{localStorage.setItem('betsystem-sport',b.dataset.tillsport);}catch(x){}location.hash='#idag';visaFlik();window.scrollTo({top:0,behavior:'instant'});});

// ---- Avslöjandet: ett spel som rättats sedan sidan sågs sist vänds till grönt eller rött
const SEDDA='betsystem-sedda';
function sedda(){try{return JSON.parse(localStorage.getItem(SEDDA)||'[]');}catch(e){return [];}}
function markeraSedd(id){try{const s=sedda().filter(x=>x!==id);s.push(id);localStorage.setItem(SEDDA,JSON.stringify(s.slice(-400)));}catch(e){}}
const AVS=('IntersectionObserver' in window)?new IntersectionObserver(es=>{for(const e of es){if(!e.isIntersecting)continue;
 const k=e.target;AVS.unobserve(k);if(sedda().includes(k.dataset.id))continue;markeraSedd(k.dataset.id);if(!RORELSE)continue;
 k.classList.remove('avsloja');void k.offsetWidth;k.classList.add('avsloja');}},{threshold:.6}):null;
function bevakaAvgjorda(){document.querySelectorAll('.pk[data-st=vann],.pk[data-st=forlorade]').forEach(k=>{
 if(sedda().includes(k.dataset.id))return;if(AVS)AVS.observe(k);else markeraSedd(k.dataset.id);});}

// ---- Live under matchen (2026-12-06). NHL: /nhl/* på samma adress (Render skickar vidare till api-web.nhle.com/v1)
// eller den egna Cloudflare-tjänsten; fotboll: bara Cloudflare-tjänsten (nyckeln stannar där). Annars: ögonblicksbilden.
const LIVEBAS=((document.querySelector("meta[name='felodds-live']")||{}).content||'').replace(/\\/$/,'');
const ORD=new Set(@@ORD@@);
const LV={nhl:[],box:{},fb:[],kalla:'',tid:null,fbk:'',fbt:null,nhlFel:0,fbFel:0,fbTid:0};
// fotbollens senaste läge per match sparas i webbläsaren (ett dygn), så att slutresultatet står kvar efter omladdning (2026-12-07)
const FBSLUT='betsystem-fbslut';let FBC={};try{const o=JSON.parse(localStorage.getItem(FBSLUT)||'{}'),nu=Date.now();
 for(const k in o)if(nu-(o[k].sparad_t||0)<864e5)FBC[k]=o[k];}catch(e){FBC={};}
// t = när källan läste läget (ögonblicksbilden sparas med sin egen tid, så att den aldrig går före ett nyare läge)
function fbSparaLista(lista,t){const kort=[...document.querySelectorAll('.fmk[data-hn]')].map(k=>fbPassar(k)),nu=t||Date.now();
 for(const m of lista||[])if(m&&m.id&&kort.some(p=>p(m))&&!((FBC[m.id]||{}).sparad_t>nu))FBC[m.id]=Object.assign({},m,{sparad_t:nu});
 try{localStorage.setItem(FBSLUT,JSON.stringify(FBC));}catch(e){}}
// fotbollens tipsmatcher på fliken Matcher (se fbRita längre ned)
const FB={det:{},hamt:{},tid:{},fel:{},mal:{},hand:{}};
{try{const d=JSON.parse((document.getElementById('fbdet')||{}).textContent||'{}');for(const k in d)FB.det[k]=d[k];}catch(e){}}
const FLAGGA="<svg viewBox='0 0 24 24' aria-hidden='true' class='flagga'><path d='M11 17.5V2.5'/><path d='M11 3l7.5 3.2L11 9.4'/><path d='M11 17.5l-7.5 4M11 17.5l7.5 4'/><path d='M5.6 16.2a6.2 6.2 0 0 0 10.8 0'/></svg>";
const GULT="<svg viewBox='0 0 24 24' aria-hidden='true' class='gultkort'><path d='M8.5 3h7L18 5.5v13L15.5 21h-7L6 18.5v-13z'/></svg>";
const BOLL="<svg viewBox='0 0 24 24' aria-hidden='true' class='boll'><circle cx='12' cy='12' r='10'/><path d='M12 7.2l4.2 3-1.6 5h-5.2l-1.6-5z'/></svg>";
const FBTYP=[['Ball Possession','Bollinnehav',1],['xG','Förväntade mål (xG)',0,1],['Big Chances','Stora chanser'],['Shots Total','Skott'],['Shots On Goal','Skott på mål'],['Shots Off Goal','Skott utanför mål'],
 ['Shots Blocked','Blockerade skott'],['Shots Inside Box','Skott i straffområdet'],['Corners','Hörnor'],['Saves','Räddningar'],
 ['Fouls','Fouls'],['Offsides','Offside'],['Yellow Cards','Gula kort'],['Red Cards','Röda kort'],['Passes Total','Passningar'],
 ['Passes Accurate','Lyckade passningar'],['Attacks','Anfall'],['Dangerous Attacks','Farliga anfall']];
const FBKORT={hornor:'Corners',sot:'Shots On Goal',skott:'Shots Total',gula:'Yellow Cards',roda:'Red Cards',farliga:'Dangerous Attacks',anfall:'Attacks'};
function lagNorm(s){return String(s||'').normalize('NFKD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ')
 .split(' ').filter(o=>o&&!ORD.has(o)).join(' ');}
function lagExakt(a,kand){const na=lagNorm(a);return !!na&&kand.includes(na);}
// Fotbollens livelista omfattar alla pågående matcher i världen (granskningen 2026-12-08): en match i källan godtas bara
// med samma namn, inga dam-, ungdoms- eller reservlag ("Arsenal W", "Liverpool U21"), inga skiljande ord som laget
// inte har ("Bristol Rovers" är inte "Bristol City", "Man City" inte "Man United"), samma liga när den är känd och
// avspark inom tre timmar. Samma regler som felodds/livelage.py::passar.
const FBLIG={E1:'153',SP1:'302',F1:'168',E0:'152',I1:'207',D1:'175'};
const FBSKILJ=new Set(['city','united','rovers','wednesday','town','county','albion','wanderers','rangers']);
const FBUNG=new Set(['w','women','fem','femenino','feminin','u15','u16','u17','u18','u19','u20','u21','u22','u23','ii','b','res','reserves','youth']);
function fbOrd(n){return String(n||'').normalize('NFKD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean)
 .map(o=>o==='utd'?'united':o==='wed'?'wednesday':o);}
function fbUng(n){return fbOrd(n).some(o=>FBUNG.has(o));}
// källans datum och tid är i Europe/Berlin (samma som svensk tid)
function fbSvOff(t){const s=new Date(t).toLocaleString('sv-SE',{timeZone:'Europe/Stockholm',hour12:false});const u=Date.parse(s.replace(' ','T')+'Z');return Number.isFinite(u)?u-t:0;}
function fbKallStart(m){if(!m||!m.datum)return NaN;const t=Date.parse(m.datum+'T'+(String(m.tid||'').trim()||'12:00')+':00Z');return Number.isFinite(t)?t-fbSvOff(t):NaN;}
function fbMatchar(m,o,exakt){if(!m||!m.home||!m.away||fbUng(m.home)||fbUng(m.away))return false;const f=exakt?lagExakt:sammaLag;
 // en okänd stavning på ena laget får inte stoppa matchen (2027-01-02: "Atl. Madrid"): i rätt liga och vid rätt tid
 // räcker det att det andra laget stämmer exakt, eftersom ett lag bara spelar en match per dag
 if(!(f(m.home,o.hn||[])&&f(m.away,o.an||[]))){if(exakt||!o.lid||String(m.liga||'')!==o.lid||!(lagExakt(m.home,o.hn||[])||lagExakt(m.away,o.an||[])))return false;
  const t=fbKallStart(m);return Number.isFinite(t)&&Number.isFinite(o.start)?Math.abs(t-o.start)<=3*36e5:!m.datum&&Date.now()-o.start<12*36e5&&o.start-Date.now()<3*36e5;}
 if(Array.isArray(o.hs)&&!fbOrd(m.home).every(w=>!FBSKILJ.has(w)||o.hs.includes(w)))return false;
 if(Array.isArray(o.as)&&!fbOrd(m.away).every(w=>!FBSKILJ.has(w)||o.as.includes(w)))return false;
 if(o.lid&&m.liga&&String(m.liga)!==o.lid)return false;
 const t=fbKallStart(m);if(Number.isFinite(t)&&Number.isFinite(o.start))return Math.abs(t-o.start)<=3*36e5;
 return !m.datum||!Number.isFinite(o.start)||Math.abs(Date.parse(m.datum)-o.start)<2*864e5;}
function fbJson(x){try{return JSON.parse(x);}catch(e){return null;}}
function sammaLag(a,kand){const na=lagNorm(a);return !!na&&kand.some(nb=>na===nb||nb.split(' ').includes(na)||na.split(' ').includes(nb)||
 na.startsWith(nb+' ')||nb.startsWith(na+' '));}
function nhlNorm(d){return ((d&&d.games)||[]).map(g=>({id:g.id,state:g.gameState,period:g.period||0,ptyp:(g.periodDescriptor||{}).periodType||'',
 klocka:(g.clock||{}).timeRemaining||'',paus:!!(g.clock||{}).inIntermission,pausSek:Number((g.clock||{}).secondsRemaining)||0,last:Date.now(),start:g.startTimeUTC,ha:g.homeTeam.abbrev,aa:g.awayTeam.abbrev,
 hm:g.homeTeam.score,am:g.awayTeam.score,hs:g.homeTeam.sog,as_:g.awayTeam.sog}));}
function boxNorm(d){const ut=[],s=(d&&d.playerByGameStats)||{};for(const [sida,k] of [['home','homeTeam'],['away','awayTeam']])
 for(const gr of ['forwards','defense'])for(const p of ((s[k]||{})[gr]||[]))ut.push({namn:(p.name||{}).default||'',sida,sog:p.sog,goals:p.goals,
  assists:p.assists,points:p.points});return ut;}
function spelare(lista,namn){const n=lagNorm(namn).split(' ');if(!n.length)return null;const efter=n.slice(1).join(' ')||n[0],forst=n[0][0];
 const t=(lista||[]).filter(p=>{const q=lagNorm(p.namn).split(' ');return q.slice(1).join(' ')===efter&&q[0][0]===forst;});return t.length===1?t[0]:null;}
function dagar(start){const t=Date.parse(start);return [...new Set([0,10].map(h=>new Date(t-h*36e5).toISOString().slice(0,10)))];}
// läget för ett ben: {klar, live, varde, klocka, andel (spelad del av matchen)} eller null
function benLage(d){const nu=Date.now(),st=Date.parse(d.start);
 if(d.s==='nhl'){const g=LV.nhl.find(g=>g.ha===d.ha&&g.aa===d.aa&&Math.abs(Date.parse(g.start)-st)<6*36e5);if(!g)return null;
  if(g.state==='FUT'||g.state==='PRE')return {ej:true};
  const klar=g.state==='FINAL'||g.state==='OFF';let v=null;
  if(d.typ==='sog')v=d.sida==='home'?g.hs:d.sida==='away'?g.as_:(g.hs??0)+(g.as_??0);
  else if(d.typ==='mal'||d.typ==='res')v=(g.hm??0)+(g.am??0);
  else if(d.typ.startsWith('p_')){const p=spelare(LV.box[g.id],d.namn);if(p)v=p[{p_sog:'sog',p_points:'points',p_assists:'assists',p_goals:'goals'}[d.typ]];}
  const per=g.period>3?(g.ptyp==='SO'?'Straffar':'Förl.'):'P'+g.period;
  const kl=klar?'Slut':g.paus?kvPaus(g):per+' '+g.klocka;let andel=null;
  if(!klar&&g.paus&&g.period>=1)andel=Math.min(1,g.period/3);
  else if(!klar&&g.period>=1&&g.period<=3){const [mm,ss]=String(g.klocka).split(':').map(Number);andel=((g.period-1)*20+(20-(mm+(ss||0)/60)))/60;}
  return {klar,live:!klar,varde:v,klocka:kl,andel,st:[g.hm??0,g.am??0],res:d.typ==='res'?(g.ha+' '+(g.hm??0)+'–'+(g.am??0)+' '+g.aa):''};}
 const o={hn:d.hn,an:d.an,hs:d.hs,as:d.as_,lid:FBLIG[d.liga]||'',start:st};
 const m=LV.fb.find(m=>fbMatchar(m,o,true))||LV.fb.find(m=>fbMatchar(m,o));if(!m)return null;
 const L=fbLage(m.status);if(L.kl==='kommer')return {ej:true};if(L.kl==='ej')return {ej:true,txt:L.txt};
 const klar=L.kl==='slut',live=!klar,min=parseInt(String(m.status||''),10);
 // statistik som saknas i källan är okänd, inte 0 (granskningen 2026-12-08: Burnley–Blackburn hade bara hörnor och
 // skott på mål, så ett korttips "under" stod som klart). Saknas bara kort eller hörnor medan skotten finns är de 0.
 const st2=m.stat||{},harB=('skott' in st2)||('sot' in st2),par=k=>st2[k]||(harB&&(k==='hornor'||k==='gula'||k==='roda')?[0,0]:null);let p=null;
 if(d.typ==='kort'){const g=par('gula'),r=par('roda'),gk=Array.isArray(m.gk)?m.gk:null,rk=Array.isArray(m.rk)?m.rk:null;
  if(g||r||gk){const gg=[0,1].map(i=>Math.max(g?g[i]:0,gk?gk[i]:0)),rr=[0,1].map(i=>Math.max(r?r[i]:0,rk?rk[i]:0));const dg=Array.isArray(m.dg)?m.dg:[0,0];p=[gg[0]+2*rr[0]-(dg[0]||0),gg[1]+2*rr[1]-(dg[1]||0)];}}  /* rött = 2 kort; två gula och rött = 3 (dg), som hos Unibet */
 else if(d.typ==='mal')p=[Number(m.hm)||0,Number(m.am)||0];else p=par(d.typ);
 const v=p?(d.sida==='home'?p[0]:d.sida==='away'?p[1]:p[0]+p[1]):null;
 return {klar,live,varde:v,klocka:klar?'Slut':L.txt,st:String(m.hm??'')===''?null:[Number(m.hm)||0,Number(m.am)||0],andel:Number.isFinite(min)?Math.min(1,min/90):(L.kl==='paus'?.5:null)};}
function tal(v){return String(Math.round(v*10)/10).replace('.',',');}
function ritaBen(el){const d=JSON.parse(el.dataset.live),l=benLage(d),k=el.closest('.pkben')||el.closest('.pk');
 if(!k||!['oppen'].includes(k.dataset.st))return null;const fel=k.closest('.pk');
 const klocka=k.querySelector('.pkklocka'),stall=k.querySelector('.lmsep'),txt=el.querySelector('.pktxt'),ta=el.querySelector('.pktal'),fy=el.querySelector('.pkfyll');
 k.classList.remove('pagar','livein','liveut');benIkon(k,'');
 if(!l){klocka.textContent=klocka.dataset.tid||'';klocka.classList.remove('live');const slut=Date.now()>Date.parse(d.start)+(d.s==='nhl'?4:2.5)*36e5;
  txt.textContent=slut?'':d.s==='fb'&&!LIVEBAS?'Livesiffror för fotboll är inte påslagna':
  (d.s==='fb'?LV.fbt:LV.tid)?'Matchen syns inte i livekällan än':'Hämtar livesiffror …';return null;}
 if(l.ej){klocka.textContent=l.txt||klocka.dataset.tid||'Inte startad';klocka.classList.remove('live');return null;}
 if(klocka.textContent!==l.klocka)klocka.textContent=l.klocka;
 // ställningen i matchen mellan lagen på kortets andra rad (2026-12-30)
 if(stall&&Array.isArray(l.st)&&stall.textContent!==l.st.join('–')){stall.textContent=l.st.join('–');stall.classList.add('stallning');}
 klocka.classList.toggle('live',l.live);
 if(d.typ==='res'){txt.textContent=l.res;if(l.live)k.classList.add('pagar');return l.live?'pagar':null;}
 if(l.varde==null){txt.textContent='Siffran finns inte i källan än';if(l.live)k.classList.add('pagar');return l.live?'pagar':null;}
 const v=Number(l.varde),forr=parseFloat((ta.textContent||'').replace(',','.'));
 if(ta.textContent!==tal(v)){ta.textContent=tal(v);if(Number.isFinite(forr)&&forr!==v&&RORELSE){ta.classList.remove('nytt');void ta.offsetWidth;ta.classList.add('nytt');}}
 const mx=Math.max(parseFloat(el.dataset.max)||1,v*1.1);fy.style.width=Math.min(100,v/mx*100)+'%';
 const ln=el.querySelector('.pklinje');if(ln&&d.linje!=null)ln.style.left=(d.linje/mx*100)+'%';
 let lage='pagar',t='';const L=d.linje,enh=d.enhet||'';
 if(L==null){t=l.live?'Pågår':'Slut';}
 else if(d.over){const beh=Math.floor(L)+1-v;
  if(v>L){lage='livein';t='Över linjen'+(l.klar?'':' redan');}
  else if(l.klar){lage='liveut';t='Slutade under linjen';}
  else t=beh===1?'1 '+enh+' till':beh+' '+enh+' till';}
 else{const kvar=Math.floor(L)-v;
  if(v>L){lage='liveut';t='Över linjen';}
  else if(l.klar){lage='livein';t='Höll sig under linjen';}
  else t='Får bli högst '+kvar+' till';}
 if(l.live&&lage==='pagar'&&l.andel>=.15&&L!=null)t+=' · takt cirka '+Math.round(v/l.andel);
 if(lage!=='pagar')t+=' · rättas efter matchen';txt.textContent=t;
 k.classList.add(lage);if(l.live&&lage==='pagar')k.classList.add('pagar');benIkon(k,lage);return lage;}
// kombons ben: bock när benet redan gått in, kryss när det gått emot, annars den röda pricken (eller inget)
function benIkon(k,lage){if(!k.classList.contains('pkben'))return;const i=k.querySelector('.pkbh .pkikon');if(i)i.textContent=lage==='livein'?'✓':lage==='liveut'?'✕':'';}
// tips vars match började efter senaste bygget ligger dolda under Pågår och visas vid nedsläpp
function visaStartade(){const nu=Date.now();document.querySelectorAll('.pk.vantar').forEach(k=>{if(nu>=Date.parse(k.dataset.start))k.classList.remove('vantar');});
 document.querySelectorAll('.padel[data-pagar]').forEach(d=>{const n=d.querySelectorAll('.pk:not(.vantar)').length;d.hidden=!n;
  const b=d.querySelector('.blkn');if(b)b.textContent=n;const s=d.closest('section.pa');if(s&&s.dataset.bara==='pagar')s.hidden=!n;});}
// Ett rättat spel försvinner från Avgjort 12 timmar efter att matchen är klar; summan räknas på dem som är kvar (2026-12-30)
function rensaAvgjort(){const nu=Date.now();document.querySelectorAll('.klardel').forEach(d=>{let andrat=false;
  d.querySelectorAll('.pk[data-bort]:not([hidden])').forEach(k=>{if(nu>=Date.parse(k.dataset.bort)){k.hidden=true;andrat=true;}});if(!andrat)return;
  const kvar=[...d.querySelectorAll('.pk:not([hidden])')],avg=kvar.filter(k=>(k.dataset.st==='vann'||k.dataset.st==='forlorade')&&k.dataset.dubbel===undefined);
  const s=d.querySelector('.parsum');if(s){s.hidden=!avg.length;const kr=avg.reduce((x,k)=>x+(parseFloat(k.dataset.kr)||0),0),b=document.createElement('b');
   b.className=kr>0?'pos':kr<0?'neg':'';b.textContent=(kr>0?'+':kr<0?'−':'')+Math.abs(Math.round(kr)).toLocaleString('sv-SE')+' kr';
   s.replaceChildren(avg.filter(k=>k.dataset.st==='vann').length+' av '+avg.length+' gick in · ',b);}
  if(!kvar.length){d.hidden=true;const p=d.closest('section.pa');if(p&&!p.querySelector('.padel:not([hidden])'))p.hidden=true;}});}
function ritaLive(){visaStartade();rensaAvgjort();doljStartade();document.querySelectorAll('.pk').forEach(k=>{if(k.dataset.st!=='oppen'||k.classList.contains('vantar'))return;
  // alla ben räknas, även de utan livesiffror: en kombo är inne först när varje ben har gått in (2026-12-30)
  const lagen=(k.classList.contains('kombo')?[...k.querySelectorAll('.pkben')]:[k]).map(b=>{const e=b.querySelector('.pkl[data-live]');
   return b.dataset.st==='vann'?'livein':b.dataset.st==='forlorade'?'liveut':e?ritaBen(e):null;});
  const ord=k.querySelector('.pkst .pkord'),ikon=k.querySelector('.pkst .pkikon'),kombo=k.classList.contains('kombo'),inne=lagen.filter(x=>x==='livein').length;
  if(kombo){k.classList.remove('pagar','livein','liveut');
   if(lagen.includes('liveut'))k.classList.add('liveut');else if(lagen.length&&lagen.every(x=>x==='livein'))k.classList.add('livein');
   else if(lagen.includes('pagar')||k.querySelector('.pkklocka.live'))k.classList.add('pagar');}
  // bock i den gröna ringen när spelet gått in, kryss när det gått emot (2026-12-30)
  if(ikon)ikon.textContent=k.classList.contains('livein')?'✓':k.classList.contains('liveut')?'✕':'';
  if(ord)ord.textContent=k.classList.contains('livein')?(kombo?'Alla ben inne':'Klart'):k.classList.contains('liveut')?'Gick emot':
   (k.classList.contains('pagar')?'Live':pkSlut(k)?'Väntar på rättning':'Pågår')+(kombo&&inne?' · '+inne+' av '+lagen.length+' inne':'');});
 document.querySelectorAll('.tslive').forEach(t=>{const sp=t.dataset.sport;
  const n=pkOppna(sp).filter(k=>!pkSlut(k)).length;t.hidden=!n;t.textContent=n?n+' pågår':'';});ritaLage();}
// Sista benets start + så länge en match kan pågå: därefter väntar spelet på rättning
function pkSlut(k){return Date.now()>Date.parse(k.dataset.sist||k.dataset.start)+(k.dataset.sport==='hockey'?4:2.5)*36e5;}
function pkOppna(sp){return [...document.querySelectorAll('.pk[data-st=oppen]:not(.vantar)')].filter(k=>(sp==='alla'||k.dataset.sport===sp)&&!k.closest('#sammanfattning')&&!k.closest('.kvstat'));}
// Statusraden skiljer på spel att ta, pågående (.tslive) och avgjorda (2026-12-30); samma ord som _lagestext i Python
function lageText(ta,rattas,klara,pagar,tom){const d=[];if(ta)d.push(ta+' spel att ta');if(rattas)d.push(rattas+' rättas');if(klara)d.push(klara===1?'1 avgjort':klara+' avgjorda');
 if(!ta&&!pagar)d.unshift(d.length?'Inga spel att ta':tom);return d.join(' · ');}
function ritaLage(){document.querySelectorAll('.tslage').forEach(t=>{const sp=t.dataset.sport,rot=document.querySelector(sp==='hockey'?'#idag':'#fotboll');if(!rot)return;
 const ta=rot.querySelectorAll('.tkdel article.tk:not([hidden])').length+[...rot.querySelectorAll('.pick[data-start]')].filter(k=>Date.parse(k.dataset.start)>Date.now()).length;
 const o=pkOppna(sp),r=o.filter(pkSlut).length,p=o.length-r;let x=lageText(ta,r,Number(t.dataset.klara)||0,p,t.dataset.tom);
 if(t.dataset.kort)x=(p?p+' pågår'+(x?' · ':''):'')+x.charAt(0).toLowerCase()+x.slice(1);if(t.textContent!==x)t.textContent=x;});}
// Ett spel vars match har börjat visas bara under Pågår, inte också bland dagens singlar och kombos (2026-12-30)
function doljStartade(){const nu=Date.now();document.querySelectorAll('article.tk[data-start],.sfrad[data-start]').forEach(k=>{k.hidden=nu>=Date.parse(k.dataset.start);});
 document.querySelectorAll('.tkdel').forEach(d=>{const n=d.querySelectorAll('article.tk:not([hidden]),.sfrad:not([hidden])').length;d.hidden=!n;
  const b=d.querySelector('.blkn');if(!b)return;const s=d.querySelectorAll('article.tk:not(.kombo):not([hidden])').length,k=d.querySelectorAll('article.tk.kombo:not([hidden])').length;
  const t=s+k?antalSpel(s,k):String(n);if(b.textContent!==t)b.textContent=t;});
 // tomt läge: visas när inget spel finns kvar att ta (2026-12-30)
 document.querySelectorAll('.tomspel[data-sport]').forEach(t=>{const rot=t.parentElement;t.hidden=!!rot.querySelector('.tkdel article.tk:not([hidden])')||[...rot.querySelectorAll('.pick[data-start]')].some(k=>Date.parse(k.dataset.start)>nu);});
 nastaHamtning();}
function antalSpel(s,k){return [s?s+(s===1?' singel':' singlar'):'',k?k+(k===1?' kombo':' kombos'):''].filter(Boolean).join(' · ');}
function nastaHamtning(){const n=new Date().toLocaleTimeString('sv-SE',{hour:'2-digit',minute:'2-digit',hourCycle:'h23',timeZone:'Europe/Stockholm'}).split(':'),nu=+n[0]*60+ +n[1];
 document.querySelectorAll('.nastahamt').forEach(e=>{const t=e.dataset.tider.split(',').map(Number),x=t.find(h=>h*60>nu);
  const s='Nästa hämtning '+(x===undefined?'i morgon ':'')+String(x===undefined?t[0]:x).padStart(2,'0')+':00';if(e.textContent!==s)e.textContent=s;});}
function aktivaBen(){const nu=Date.now();return [...document.querySelectorAll('.pk[data-st=oppen] .pkl[data-live]')].map(e=>JSON.parse(e.dataset.live))
 .filter(d=>{const t=Date.parse(d.start);return nu>=t-10*6e4&&nu<=t+(d.s==='nhl'?12:2.5)*36e5;});}
async function hamtaJson(url){const r=await fetch(url,{cache:'no-store'});if(!r.ok)throw new Error(r.status);
 if(!/json/.test(r.headers.get('content-type')||''))throw new Error('inte json');return r.json();}
// NHL först via sidans egen adress (omskrivningsregeln i Render), annars via Cloudflare-tjänsten.
// NHL:s matchlista spärrar ofta anrop från Cloudflare (felkod 1015), därför går Render före.
const NHLBASER=['/nhl'].concat(LIVEBAS?[LIVEBAS+'/nhl']:[]);let nhlBas=0;
async function nhlJson(vag){let fel;for(let i=0;i<NHLBASER.length;i++){const j=(nhlBas+i)%NHLBASER.length;
 try{const v=await hamtaJson(NHLBASER[j]+vag);nhlBas=j;return v;}catch(e){fel=e;}}throw fel;}
let livePagar=false;
// Målvaktsräddningarna saknas i livelistan från tjänsten men finns i matchens statistik (samma väg som Matchstatistik, inget extra
// anrop mot källan). Hämtas bara för matcher där vi har ett räddningsspel (2026-12-30). Senaste kända siffran ligger kvar vid avbrott.
const FBRD={};
async function fbRaddn(lista,ben){for(const d of ben.filter(d=>d.typ==='raddn')){const o={hn:d.hn,an:d.an,hs:d.hs,as:d.as_,lid:FBLIG[d.liga]||'',start:Date.parse(d.start)};
  const m=lista.find(m=>fbMatchar(m,o,true))||lista.find(m=>fbMatchar(m,o));if(!m||!m.id||(m.stat||{}).raddn)continue;
  try{const r=((await hamtaJson(LIVEBAS+'/fotboll/'+encodeURIComponent(m.id))).stat||[]).find(x=>x[0]==='Saves'),v=r&&[parseFloat(r[1]),parseFloat(r[2])];
   if(v&&v.every(Number.isFinite))FBRD[m.id]=v;}catch(e){}
  if(FBRD[m.id])m.stat=Object.assign({},m.stat,{raddn:FBRD[m.id]});}return lista;}
// Flashscore (2027-01-01, användarens önskemål; användaren uppger att de svarat ja): ställning, minut, statistik och
// händelser för fotbollens matcher, via Cloudflare-tjänsten (/fs/lista och /fs/match/<id>). Våra spel och utfälld
// Matchstatistik var 15:e sekund, övriga kort varje minut när fliken Matcher syns. Svarar den inte gäller apifootball.
const FS={lista:[],t:0,tid:0,fel:0,det:{},dt:{}};
const FSK={'Shots Total':'skott','Shots On Goal':'sot','Corners':'hornor','Yellow Cards':'gula','Red Cards':'roda','Saves':'raddn'};
function fsMal(ben){const nu=Date.now(),ut=ben.filter(d=>d.s==='fb').map(d=>({o:{hn:d.hn,an:d.an,hs:d.hs,as:d.as_,lid:FBLIG[d.liga]||'',start:Date.parse(d.start)},prio:true}));
 const flik=document.getElementById('fotbollmatch'),syns=!!flik&&flik.offsetParent!==null;
 document.querySelectorAll('.fmk[data-hn]').forEach(k=>{const d=k.dataset,start=Date.parse(d.start);if(nu<start-10*6e4||nu>start+4*36e5)return;const det=k.querySelector('.fbstat');
  ut.push({o:{hn:fbJson(d.hn||'[]')||[],an:fbJson(d.an||'[]')||[],hs:d.hs?fbJson(d.hs):null,as:d.as?fbJson(d.as):null,lid:FBLIG[d.liga]||'',start},
   prio:!!(syns&&det&&det.open),syns});});
 return ut.map(x=>Object.assign(x,{f:FS.lista.find(m=>fbMatchar(m,x.o,true))||FS.lista.find(m=>fbMatchar(m,x.o))})).filter(x=>x.f);}
async function fsHamta(ben){const nu=Date.now();if(!LIVEBAS||nu<FS.fel)return false;let ny=false;
 if(nu-FS.tid>=15e3){FS.tid=nu;try{const l=await hamtaJson(LIVEBAS+'/fs/lista');if(!Array.isArray(l))throw 1;FS.lista=l;FS.t=Date.now();ny=true;}catch(e){FS.fel=nu+6e5;return false;}}
 const ko=new Map();for(const x of fsMal(ben)){const kl=fbLage(x.f.status).kl,d=FS.det[x.f.id],gm=nu-(FS.dt[x.f.id]||0);
  const ja=kl==='slut'?!(d&&fbLage(d.status).kl==='slut')&&gm>=15e3&&(!!d||x.prio):(kl==='live'||kl==='paus')&&(x.prio?gm>=15e3:x.syns&&gm>=6e4);
  if(ja)ko.set(x.f.id,1);}
 const id=[...ko.keys()];for(let i=0;i<id.length;i+=4)await Promise.all(id.slice(i,i+4).map(async n=>{
  try{const d=await hamtaJson(LIVEBAS+'/fs/match/'+n);if(d&&d.id===n&&Array.isArray(d.stat)){FS.det[n]=d;d.last=Date.now();ny=true;}}catch(e){}FS.dt[n]=Date.now();}));
 return ny;}
// Flashscores siffror läggs över apifootballs (anfall och startelvor finns bara där). Korten tas ur statistiken, som bara
// räknar spelarna; händelselistan har även tränarnas. Två gula som ger rött är 3 kort (dg).
function fsBlanda(lista,ben){if(Date.now()-FS.t>3*6e4)return lista;const ut=lista.slice();
 for(const {o,f} of fsMal(ben)){const d=FS.det[f.id],nyast=d&&d.last>=FS.t?d:f,kl=fbLage(nyast.status).kl;if(kl==='kommer'||ut.some(m=>m.fs===f.id))continue;
  let i=ut.findIndex(m=>fbMatchar(m,o,true));if(i<0)i=ut.findIndex(m=>fbMatchar(m,o));
  const m=Object.assign({id:'fs'+f.id,liga:f.liga,home:f.home,away:f.away,stat:{}},i<0?{}:ut[i],{fs:f.id,status:nyast.status});
  if(String(nyast.hm)!==''){m.hm=nyast.hm;m.am=nyast.am;}
  if(d&&(Date.now()-d.last<3*6e4||fbLage(d.status).kl==='slut')){const st={};for(const [t,h,a] of d.stat)if(FSK[t])st[FSK[t]]=[fbNum(h),fbNum(a)];
   if(st.skott||st.sot){for(const t of ['hornor','gula','roda'])st[t]=st[t]||[0,0];m.stat=Object.assign({},m.stat,st);m.fsd=true;m.gk=m.rk=null;
    m.dg=[0,0];for(const q of d.kort||[])if(q.k==='yr')m.dg[q.s==='a'?1:0]++;}}
  if(i<0)ut.push(m);else ut[i]=m;}
 return ut;}
// matchens detaljer: Flashscores statistik och händelser över apifootballs, startelvan kvar
function fsDetalj(live,det){const f=live&&live.fs&&FS.det[live.fs];if(!f||!f.stat.length)return det;const st=new Map(((det&&det.stat)||[]).map(x=>[x[0],x]));
 for(const x of f.stat)st.set(x[0],x);if(!f.stat.some(x=>x[0]==='Red Cards'))st.delete('Red Cards');
 const ut=Object.assign({},det||{id:live.id,home:f.home,away:f.away,mal:[],kort:[],byten:[],elva:{}},{stat:[...st.values()],stat1:null,status:live.status,hm:live.hm,am:live.am});
 if(f.mal){ut.mal=f.mal;ut.kort=f.kort;ut.byten=f.byten;}return ut;}
async function uppdateraLive(){if(livePagar||document.hidden)return;const ben=aktivaBen(),fbm=typeof fbAktiva==='function'&&fbAktiva();
 if(!ben.length&&!fbm){ritaLive();if(typeof fbRita==='function')fbRita();return;}
 livePagar=true;let ny=false;
 try{const nhl=ben.filter(d=>d.s==='nhl'),fb=ben.filter(d=>d.s==='fb'),nu=Date.now();
  if(nhl.length&&nu>=LV.nhlFel){
   try{const lista=[];for(const dag of [...new Set(nhl.flatMap(d=>dagar(d.start)))])lista.push(...nhlNorm(await nhlJson('/score/'+dag)));
    LV.nhl=lista;ny=true;LV.kalla='live';LV.tid=Date.now();
    for(const g of lista){if(g.state==='FUT'||g.state==='PRE')continue;
     if(nhl.some(d=>d.typ.startsWith('p_')&&d.ha===g.ha&&d.aa===g.aa))LV.box[g.id]=boxNorm(await nhlJson('/gamecenter/'+g.id+'/boxscore'));}
   }catch(e){LV.nhlFel=nu+6e4;}}
  if((fb.length||fbm)&&LIVEBAS){const fs=await fsHamta(ben);let api=false;
   if(nu>=LV.fbFel&&nu-LV.fbTid>=2e4){LV.fbTid=nu;try{LV.fbr=await hamtaJson(LIVEBAS+'/fotboll');api=true;}catch(e){LV.fbFel=nu+6e4;}}
   if(fs||api){LV.fb=await fbRaddn(fsBlanda(LV.fbr||[],ben),fb);ny=true;LV.fbk='live';LV.fbt=Date.now();fbSparaLista(LV.fb);}}
 }finally{livePagar=false;ritaLive();if(typeof fbRita==='function')fbRita();}}
// ögonblicksbilden från senaste molnkörningen först, sedan livekällorna medan en match pågår: NHL var 10:e sekund
// (NHL:s egen källa uppdateras ungefär var 15:e sekund), fotbollen var 20:e (tjänsten frågar apifootball högst var 30:e)
{let b={};try{b=JSON.parse(document.getElementById('livedata').textContent||'{}');}catch(e){}
 if(b&&b.hamtad){LV.nhl=b.nhl||[];LV.box=b.nhlspelare||{};LV.fb=LV.fbr=b.fotboll||[];LV.kalla='bild';LV.tid=Date.parse(b.hamtad);LV.fbk='bild';LV.fbt=Date.parse(b.hamtad);fbSparaLista(LV.fb,LV.fbt);}
 ritaLive();uppdateraLive();setInterval(uppdateraLive,1e4);document.addEventListener('visibilitychange',()=>{if(!document.hidden)uppdateraLive();});}

// ---- Kvällens NHL-matcher live (2026-12-06, användarens önskemål). Rutnätet överst på fliken Matcher: lika stora kort med
// ställning, skott på mål och tid i matchen. Matchkorten blir under och efter matchen ett livekort med
// "Matchstatistik" (översikt händelse för händelse, lag, spelare, målvakter). NHL:s öppna API via /nhl/*. Bara visning.
const NHLF=@@NHLF@@;
const KV={g:[],tid:0,fel:0,ok:false,dag:'',hamtar:false,det:{},detTid:{},detHamtar:{},hand:{},pbp:{},tv:{}};
// Utvisningarna med NHL:s engelska namn (användarens önskemål 2026-12-06): Tripping, Slashing, High-sticking …
const STRAFF={'high-sticking':'High-sticking','high-sticking-double-minor':'High-sticking – double minor','cross-checking':'Cross-checking',
 'delay-of-game':'Delay of game','delaying-game-puck-over-glass':'Delay of game – puck over glass','too-many-men-on-the-ice':'Too many men on the ice',
 'unsportsmanlike-conduct':'Unsportsmanlike conduct','holding-the-stick':'Holding the stick','goalie-interference':'Goaltender interference',
 'interference-on-goalkeeper':'Goaltender interference','game-misconduct':'Game misconduct','abuse-of-officials':'Abuse of officials',
 'delaying-game-unsuccessful-challenge':'Delay of game – unsuccessful challenge','delaying-game-faceoff-violation':'Delay of game – faceoff violation',
 'delaying-game-illegal-play-by-goalie':'Delay of game – illegal play by goalie','delaying-game-smothering-puck':'Delay of game – smothering puck',
 'closing-hand-on-puck':'Closing hand on puck','illegal-check-to-head':'Illegal check to head','throwing-equipment':'Throwing equipment',
 'covering-puck-in-crease':'Covering puck in crease','tripping-on-breakaway':'Tripping – breakaway','hooking-on-breakaway':'Hooking – breakaway',
 'holding-on-breakaway':'Holding – breakaway','slashing-on-breakaway':'Slashing – breakaway','checking-from-behind':'Checking from behind',
 'head-butting':'Head-butting','butt-ending':'Butt-ending','bench-minor':'Bench minor','broken-stick':'Playing with broken stick',
 'leaving-penalty-box':'Leaving penalty box','match-penalty':'Match penalty'};
function straff(k){const t=STRAFF[k];if(t)return t;const s=String(k||'').replace(/-/g,' ');return s.charAt(0).toUpperCase()+s.slice(1);}
const BORTA_EFTER=9*36e5;            // avslutade matcher försvinner ungefär sex timmar efter slutsignalen (nedsläpp + 9 h)
function kvDag(){return new Date(Date.now()-10*36e5).toISOString().slice(0,10);}
function ab(x){const s=String(x||'');return /^[A-Z]{2,3}$/.test(s)?s:'';}
function nm(o){return String(((o||{}).default)||'');}
function vand(n){const d=String(n||'').split(' ');return d.length>1&&/^[A-ZÅÄÖ]{1,2}[.]$/.test(d[0])?d.slice(1).join(' ')+' '+d[0]:String(n||'');}
function nhlLogga(a){const s=el('span','lm logga nhl');s.style.setProperty('--lf',NHLF[a]||'#2a3445');s.dataset.k=a;s.setAttribute('aria-hidden','true');
 if(a){const i=document.createElement('img');i.src='https://assets.nhle.com/logos/nhl/svg/'+a+'_dark.svg';i.alt='';i.loading='lazy';
  i.decoding='async';i.referrerPolicy='no-referrer';i.onerror=()=>i.remove();s.append(i);}return s;}
function perNamn(n,typ){return typ==='SO'?'Straffar':(typ==='OT'||n>3)?'Förl.':'P'+n;}
function perRubrik(n,typ){return typ==='SO'?'Straffar':(typ==='OT'||n>3)?'Förlängning':n+':a perioden';}
function kvNorm(d){return ((d&&d.games)||[]).map(g=>{const pd=g.periodDescriptor||{},c=g.clock||{},h=g.homeTeam||{},a=g.awayTeam||{};
 return {id:Number(g.id)||0,state:String(g.gameState||''),sched:String(g.gameScheduleState||''),period:g.period||0,ptyp:pd.periodType||'',
  klocka:String(c.timeRemaining||''),paus:!!c.inIntermission,gar:!!c.running,pausSek:Number(c.secondsRemaining)||0,last:Date.now(),start:g.startTimeUTC,ha:ab(h.abbrev),aa:ab(a.abbrev),hn:nm(h.name),an:nm(a.name),
  hm:h.score,am:a.score,hs:h.sog,as_:a.sog,sista:String((g.gameOutcome||{}).lastPeriodType||''),sit:kvSitNorm(g.situation),
  mal:(g.goals||[]).map(m=>({per:(m.periodDescriptor||{}).number||m.period||0,ptyp:(m.periodDescriptor||{}).periodType||'',tid:String(m.timeInPeriod||''),
   namn:nm(m.name),lag:ab(m.teamAbbrev),ass:(m.assists||[]).map(x=>nm(x.name)).filter(Boolean),
   styrka:String(m.strength||''),mod:String(m.goalModifier||''),hs:m.homeScore,as_:m.awayScore}))};}).filter(g=>g.id&&g.ha&&g.aa);}
// Numerärt läge ur NHL:s situation: powerplay (tiden som NHL anger, följer matchklockan) och tom kasse (2026-12-07, 2026-12-20)
function kvSitNorm(s){if(!s||typeof s!=='object')return null;const lag=x=>({d:((x||{}).situationDescriptions||[]).map(String),n:Number((x||{}).strength)||0});
 const h=lag(s.homeTeam),a=lag(s.awayTeam);if(!h.d.length&&!a.d.length)return null;return {h,a,sek:Number(s.secondsRemaining)||0,t0:Date.now()};}
function kvSitText(g,sida){const s=g&&g.sit;if(!s||kvLage(g).kl!=='live')return null;const m=sida==='h'?s.h:s.a,o=sida==='h'?s.a:s.h;const delar=[];let kl='';
 if(m.d.includes('PP')){kl='pp';const std=(m.n===5&&o.n===4)||(m.n===4&&o.n===3)||!m.n||!o.n;
  const kvar=Math.max(0,s.sek);   // följer matchklockan (uppdateras med NHL:s läge), räknas inte ned varje sekund (2026-12-20)
 delar.push('PP'+(std?'':' '+m.n+' mot '+o.n)+(kvar>0?(std?' ':' · ')+mmss(kvar):''));}
 if(m.d.includes('EN')){if(!kl)kl='en';delar.push('Tom kasse');}
 return delar.length?{txt:delar.join(' · '),kl}:null;}
function kvSattSit(e,g){e.querySelectorAll('.kvsit').forEach(x=>{const r=kvSitText(g,x.dataset.sida),t=r?r.txt:'';
  if(x.textContent!==t)x.textContent=t;x.hidden=!r;x.className='kvsit'+(r?' '+r.kl:'');});}
function mmss(sek){sek=Math.max(0,Math.round(sek));return Math.floor(sek/60)+':'+String(sek%60).padStart(2,'0');}
function kvPaus(g){const nasta=g.period>=3?(g.ptyp==='OT'||g.period>3?'Straffar':'Förlängningen'):'P'+(g.period+1);
 const kvar=g.pausSek?g.pausSek-(Date.now()-g.last)/1000:0;
 return kvar>0?'Paus · '+nasta+' startar om '+mmss(kvar):'Paus efter '+perNamn(g.period,g.ptyp)+' · '+nasta+' startar strax';}
function kvLage(g){const slut=g.state==='OFF'||g.state==='FINAL',live=g.state==='LIVE'||g.state==='CRIT';
 if(g.sched==='PPD'||g.sched==='CNCL')return {kl:'kommer',txt:g.sched==='PPD'?'Uppskjuten':'Inställd'};
 if(slut)return {kl:'slut',txt:'Slut'+(g.sista==='OT'?' efter förlängning':g.sista==='SO'?' efter straffar':'')};
 if(live){const p=perNamn(g.period,g.ptyp);return {kl:'live',txt:g.paus?kvPaus(g):g.ptyp==='SO'?'Straffar':p+' · '+g.klocka+kvTv(g)};}
 return {kl:'kommer',txt:'Nedsläpp '+new Date(g.start).toLocaleTimeString('sv-SE',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Stockholm'})};}
// TV-timeout: senaste händelsen i NHL:s flöde är ett stopp märkt "tv-timeout" och klockan står. Pausen är 120 sekunder,
// räknat från när sidan såg den (flödet ligger 10–30 sekunder efter isen, så tiden kan vara något för hög).
const TVPAUS=120,TVMINNE='betsystem-tv';
// Starttiden för ett tv-stopp sparas i webbläsaren per match och stopp, så att nedräkningen fortsätter efter omladdning (2026-12-07)
function kvTvStart(id,so){const nu=Date.now();let m={};try{m=JSON.parse(localStorage.getItem(TVMINNE)||'{}')||{};}catch(e){}
 const f=m[id];if(f&&f.s===so&&nu-f.t>=0&&nu-f.t<6e5)return f.t;
 for(const k in m)if(!(nu-m[k].t<6e5))delete m[k];m[id]={s:so,t:nu};try{localStorage.setItem(TVMINNE,JSON.stringify(m));}catch(e){}return nu;}
// Bara "TV-timeout", ingen nedräkning (användarens önskemål 2026-12-20)
function kvTv(g){const t=KV.tv&&KV.tv[g.id];if(!t||g.gar||g.paus)return '';return ' · TV-timeout';}
function kvSynlig(g,l){const nu=Date.now(),t=Date.parse(g.start);if(l.kl==='slut')return nu-t<BORTA_EFTER;
 if(l.kl==='live')return true;return t-nu<=24*36e5;}
// ---- Matchkortet, samma i båda sporterna (2026-12-30): ett tryck på huvudet öppnar kroppen med rapporten före matchen
// och statistiken under och efter. Öppnas en rapport eller statistik på annat sätt följer kortet med.
function mkSynk(a){const pa=a.classList.contains('oppen');a.querySelectorAll('details.rapport,details.kvstat,details.fbstat').forEach(d=>{const v=pa&&!d.hidden;if(d.open!==v)d.open=v;});}
function mkOppna(a,pa){const h=a.querySelector('.mkh'),b=a.querySelector('.mkb');if(!h||!b)return;a.classList.toggle('oppen',pa);h.setAttribute('aria-expanded',String(pa));b.hidden=!pa;mkSynk(a);}
document.addEventListener('click',e=>{const h=e.target.closest('.mkh');if(h)mkOppna(h.parentNode,!h.parentNode.classList.contains('oppen'));});
document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.classList&&e.target.classList.contains('mkh')){e.preventDefault();e.target.click();}});
document.addEventListener('toggle',e=>{const d=e.target;if(!d||!d.open||!d.matches||!d.matches('details.rapport,details.kvstat,details.fbstat'))return;
 const a=d.closest('.mk');if(a&&!a.classList.contains('oppen'))mkOppna(a,true);},true);
// målen: tyngre siffra för vinnaren när matchen är slut
function mkMal(k,vv,slut){k.querySelectorAll('.fmm').forEach((e,i)=>kvSiffra(e,vv[i]));
 k.querySelectorAll('.fmlag').forEach((e,i)=>e.classList.toggle('fmfor',slut&&vv[0]!==''&&Number(vv[i])<Number(vv[1-i])));}
function mkAntal(sek){sek.querySelectorAll('.fmgrp').forEach(g=>{const n=g.querySelectorAll('.mk:not([hidden])').length;g.hidden=!n;const c=g.querySelector('.fmgn');if(c&&c.textContent!==String(n))c.textContent=String(n);});}
// NHL-match utan matchrapport än: samma kort, fyllt ur NHL:s matchlista
function kvKort(g){const k=el('article','match mk');k.dataset.nhlmatch=[g.ha,g.aa,g.start].join('|');k.dataset.start=g.start;k.dataset.enkel='1';
 const h=el('div','mkh');h.setAttribute('role','button');h.tabIndex=0;h.setAttribute('aria-expanded','false');const t=el('div','fmkt'),n=el('span','nedr');n.dataset.start=g.start;
 t.append(el('i','kvpuls'),el('span','fmtid',new Date(g.start).toLocaleDateString('sv-SE',{weekday:'short',timeZone:'Europe/Stockholm'})+' '+new Date(g.start).toLocaleTimeString('sv-SE',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Stockholm'})),n,el('i','mkpil'));
 const rad=el('div','mkrad'),l=el('div','fmkl');[[g.ha,g.hn,'h'],[g.aa,g.an,'a']].forEach(([ab,namn,sida])=>{const d=el('div','fmlag'),m=el('span','fmln');m.append(el('b','',namn||ab));
  const s=el('span','kvsit');s.dataset.sida=sida;s.hidden=true;d.append(nhlLogga(ab),m,s,el('span','mksog'),el('span','fmm'));l.append(d);});
 rad.append(l);h.append(t,rad);const b=el('div','mkb');b.hidden=true;b.append(el('p','nltom','Matchrapporten kommer vid nästa analys.'));k.append(h,b);return k;}
function kvSiffra(e,v){if(e.textContent===v)return;const forr=e.textContent;e.textContent=v;
 if(forr!==''&&RORELSE){e.classList.remove('nytt');void e.offsetWidth;e.classList.add('nytt');}}
// NHL:s matcher i en lista: Live, Kommande och Avslutade, som i fotbollen
function kvLista(lista){const sek=document.getElementById('nhlmatcher');if(!sek)return;const kom=sek.querySelector('.fmgrp[data-g=kom] .fmlista');
 const ids=new Set(lista.map(x=>String(x.g.id)));sek.querySelectorAll('.mk[data-enkel]').forEach(k=>{if(!ids.has(k.dataset.kvid)&&KV.ok)k.remove();});
 let nya=false;for(const {g} of lista)if(!kvArtikel(g)){const k=kvKort(g);k.dataset.kvid=String(g.id);kom.append(k);nya=true;}
 if(nya){ritaNedr();kvRitaAndra();}
 sek.querySelectorAll('.mk').forEach(k=>{const g=k.classList.contains('kvpagar')?'live':k.classList.contains('kvslut')?'slut':'kom',mal=sek.querySelector('.fmgrp[data-g='+g+'] .fmlista');
  if(k.parentNode===mal&&!nya)return;const fore=[...mal.children].find(x=>x!==k&&(g==='slut'?x.dataset.start<k.dataset.start:x.dataset.start>k.dataset.start));
  if(k.parentNode!==mal||k.nextElementSibling!==(fore||null))mal.insertBefore(k,fore||null);});
 mkAntal(sek);const tom=document.getElementById('nlvtom');
 if(tom){tom.hidden=!!sek.querySelector('.mk:not([hidden])');const t=KV.ok?'Inga NHL-matcher det närmaste dygnet.':KV.fel?'NHL svarar inte just nu. Försöker igen strax.':'Hämtar matcherna …';if(tom.textContent!==t)tom.textContent=t;}}
// ---- Matchstatistik: fyra delar som i matchrapporten
function kvStatistik(id){const det=document.createElement('details');det.className='nlmer kvstat';det.dataset.id=String(id);
 const sum=document.createElement('summary');sum.textContent='Matchstatistik';const meny=el('div','rmeny');meny.setAttribute('role','tablist');
 const inn=el('div','rinnehall');
 [['oversikt','Översikt'],['lag','Lag'],['spelare','Spelare'],['malvakter','Målvakter'],['momentum','Momentum & Live bet']].forEach(([n,t],i)=>{
  const b=el('button',i?'':'vald',t);b.type='button';b.dataset.rd=n;b.setAttribute('role','tab');b.setAttribute('aria-selected',String(!i));meny.append(b);
  const p=el('div','rdel');p.dataset.rd=n;p.hidden=!!i;inn.append(p);});
 det.append(sum,meny,inn,el('div','kvupd'));det.addEventListener('toggle',()=>{if(det.open){kvRitaDet(det);kvDetaljer(id);}});return det;}
const PUCK="<svg viewBox='0 0 24 16' aria-hidden='true'><ellipse cx='12' cy='10' rx='10' ry='4.5'/><path d='M2 6v4c0 2.5 4.5 4.5 10 4.5s10-2 10-4.5V6'/><ellipse cx='12' cy='6' rx='10' ry='4.5'/></svg>";
function kvHandelse(sida,tid,bricka,rader){const r=el('div','nlev '+sida);const t=el('span','nlevt',tid),txt=el('div','nlevx');
 rader.forEach(x=>txt.append(x));if(sida==='h')r.append(t,bricka,txt);else r.append(txt,bricka,t);return r;}
function kvRad(fore,namn){const d=el('div','nlevn');if(fore)d.append(el('span','nlevf',fore+' '));d.append(el('b','',namn));return d;}
function kvOversikt(p,g,d,l){p.replaceChildren();const pens=(((d.land||{}).summary||{}).penalties)||[];const h=[];
 for(const m of g.mal)h.push({per:m.per,ptyp:m.ptyp,tid:m.tid,typ:'mal',m});
 for(const x of pens)for(const q of (x.penalties||[]))h.push({per:(x.periodDescriptor||{}).number,ptyp:(x.periodDescriptor||{}).periodType,tid:String(q.timeInPeriod||''),typ:'utv',q});
 const sek=t=>{const [a,b]=String(t).split(':').map(Number);return (a||0)*60+(b||0);};
 h.sort((a,b)=>a.per-b.per||sek(a.tid)-sek(b.tid));
 const sista=Math.max(l.kl==='kommer'?0:g.period||0,...h.map(x=>x.per||0));
 if(!sista){p.append(el('p','nltom','Matchen har inte börjat.'));return;}
 // perioderna under varandra; på datorn tätare rader med assist på samma rad (2026-12-07, användarens önskemål)
 const pers=el('div','nlpers');p.append(pers);
 for(let n=1;n<=sista;n++){const ev=h.filter(x=>x.per===n);const typ=(ev[0]||{}).ptyp||(n>3?(n===5&&g.ptyp==='SO'?'SO':'OT'):'REG');
  const mh=g.mal.filter(m=>m.per===n&&m.lag===g.ha).length,ma=g.mal.filter(m=>m.per===n&&m.lag===g.aa).length;
  const rub=el('div','nlperh');rub.append(el('span','',perRubrik(n,typ)),el('span','',mh+' - '+ma));
  const kol=el('div','nlper');kol.append(rub);pers.append(kol);
  if(!ev.length){kol.append(el('p','nltom nlevtom','Inga mål eller utvisningar.'));continue;}
  for(const x of ev){
   if(x.typ==='mal'){const m=x.m,sida=m.lag===g.aa?'a':'h';const b=el('span','nlevb mal');b.innerHTML=PUCK;b.append(el('b','',(m.hs??'')+' - '+(m.as_??'')));
    const fore=m.styrka==='pp'?'(Powerplay)':m.styrka==='sh'?'(Boxplay)':m.mod==='empty-net'?'(Tom kasse)':m.mod==='penalty-shot'?'(Straffslag)':'';
    const rader=[kvRad(fore,vand(m.namn))];if(m.ass.length)rader.push(el('div','nlevass',m.ass.map(vand).join(' + ')));
    kol.append(kvHandelse(sida,m.tid,b,rader));}
   else{const q=x.q,lagab=ab(nm(q.teamAbbrev)),sida=lagab===g.aa?'a':'h',c=q.committedByPlayer;
    const vem=c?nm(c.lastName)+' '+nm(c.firstName).slice(0,1)+'.':'';const orsak='('+straff(q.descKey)+')';
    const b=el('span','nlevb utv');b.append(el('i','',String(q.duration||'')));const rad=el('div','nlevn');
    if(sida==='h'){if(vem)rad.append(el('span','',vem+' '));rad.append(el('span','nlevf',orsak));}
    else{rad.append(el('span','nlevf',orsak+' '));if(vem)rad.append(el('span','',vem));}
    const rader=[rad];if(q.servedBy)rader.push(el('div','nlevass','avtjänas av '+vand(nm(q.servedBy))));
    kol.append(kvHandelse(sida,x.tid,b,rader));}}}
 const st=(((d.land||{}).summary||{}).threeStars)||[];
 if(st.length&&l.kl==='slut'){p.append(el('div','nlperh','Matchens tre stjärnor'));
  const sj=el('div','nlstjar');p.append(sj);
  st.forEach(s=>{const r=el('div','nlstj');const t=el('div');const mv=s.position==='G'||s.savePctg!=null;   // målvakt: räddningsprocent i stället för mål och assist
   t.append(el('b','',vand(nm(s.name))),el('small','',mv?(s.savePctg!=null?String(Math.round(Number(s.savePctg)*1000)/10).replace('.',',')+' % räddningar':'Målvakt'):(s.goals||0)+' mål · '+(s.assists||0)+' assist'));
   r.append(el('span','nlstjs','★'.repeat(s.star||1)),nhlLogga(ab(s.teamAbbrev)),t);sj.append(r);});}}
function kvLag(p,g,d){const rr=d.rr||{},ts=rr.teamGameStats||[],pbp=d.pbp,bx=((d.box||{}).playerByGameStats)||{};
 const v=k=>{const s=ts.find(x=>x.category===k);return s?[s.homeValue,s.awayValue]:null;};
 const rader=[];const bar=(rub,hv,av,hn,an,max)=>rader.push({rub,hv:String(hv),av:String(av),hn:Number(hn)||0,an:Number(an)||0,max});
 bar('Skott på mål',g.hs??0,g.as_??0,g.hs,g.as_);
 if(pbp&&pbp.plays&&NHLX){const xl=kvXgLista(pbp),sum=h=>xl.filter(c=>c.hem===h).reduce((a,c)=>a+c.xg,0),fl=h=>xl.filter(c=>c.hem===h&&c.farlig).length;
  const f1=v=>v.toFixed(1).replace('.',',');bar('Förväntade mål (xG)',f1(sum(true)),f1(sum(false)),sum(true),sum(false));bar('Farliga chanser',fl(true),fl(false),fl(true),fl(false));}
 if(pbp&&pbp.plays){const hid=(pbp.homeTeam||{}).id,aid=(pbp.awayTeam||{}).id,n=t=>pbp.plays.filter(x=>x.typeDescKey==='missed-shot'&&(x.details||{}).eventOwnerTeamId===t).length;
  bar('Skott utanför mål',n(hid),n(aid),n(hid),n(aid));}
 const bl=v('blockedShots');if(bl)bar('Blockerade skott',bl[0],bl[1],bl[0],bl[1]);
 const sv=s=>((bx[s]||{}).goalies||[]).reduce((a,x)=>a+(Number(x.saves)||0),0);if(bx.homeTeam)bar('Målvaktsräddningar',sv('homeTeam'),sv('awayTeam'),sv('homeTeam'),sv('awayTeam'));
 const pp=v('powerPlay');if(pp){const del=s=>{const [m,t]=String(s).split('/').map(Number);return [m||0,t||0];};const [hm,ht]=del(pp[0]),[am,at]=del(pp[1]);
  const pr=(m,t)=>t?Math.round(m/t*100):0;
  bar('Powerplay',hm+'/'+ht,am+'/'+at,pr(hm,ht),pr(am,at),100);
  bar('Boxplay',(at-am)+'/'+at,(ht-hm)+'/'+ht,at?pr(at-am,at):0,ht?pr(ht-hm,ht):0,100);}
 const pens=(((d.land||{}).summary||{}).penalties)||null,pim=v('pim');
 if(pens){const n=a=>pens.reduce((s,x)=>s+(x.penalties||[]).filter(q=>ab(nm(q.teamAbbrev))===a).length,0),hn=n(g.ha),an=n(g.aa);
  bar('Utvisningar',hn+(pim?' ('+pim[0]+' min)':''),an+(pim?' ('+pim[1]+' min)':''),hn,an);}
 const fo=v('faceoffWins'),fp=v('faceoffWinningPctg');
 if(fp)bar('Tekningar',Math.round(Number(fp[0])*100)+' %'+(fo?' · '+fo[0]:''),(fo?fo[1]+' · ':'')+Math.round(Number(fp[1])*100)+' %',fp[0],fp[1],1);
 p.replaceChildren();const hh=el('div','nljh');hh.append(nhlLogga(g.ha),el('span','','Lag'),nhlLogga(g.aa));p.append(hh);
 // Laget med mest i kategorin får röd stapel, det andra vit; lika = båda vita (2026-12-06).
 for(const x of rader){const r=el('div','nljr');const t=el('div','nljt');t.append(el('b','h',x.hv),el('span','',x.rub),el('b','a',x.av));
  const nam=x.max||(x.hn+x.an),b=el('div','nljb'),bred=v=>(nam?Math.min(100,v/nam*100):0)+'%';
  const sh=el('div','sida h'),sa=el('div','sida a'),ih=el('i',x.hn>x.an?'mest':''),ia=el('i',x.an>x.hn?'mest':'');
  ih.style.width=bred(x.hn);ia.style.width=bred(x.an);sh.append(ih);sa.append(ia);b.append(sh,sa);r.append(t,b);p.append(r);}}
// Spelare och Målvakter: tryck på en kolumn för mest först, tryck igen för minst först. Standard: poäng, mest först (2026-12-06).
const KVSORT={};
function kvToi(t){const [a,b]=String(t||'').split(':').map(Number);return (a||0)*60+(b||0);}
const SPKOL=[['Spelare','namn',x=>vand(nm(x.name))],['M','m',x=>x.goals||0],['A','a',x=>x.assists||0],['P','p',x=>x.points||0],['Skott','s',x=>x.sog||0],
 ['+/−','pm',x=>Number(x.plusMinus)||0],['Tackl.','t',x=>x.hits||0],['Istid','i',x=>kvToi(x.toi)]];
const MVKOL=[['Målvakt','namn',x=>vand(nm(x.name))],['Räddningar','r',x=>Number(x.saves)||0],['Rädd %','rp',x=>Number(x.savePctg)||0],
 ['Insläppta','in',x=>Number(x.goalsAgainst)||0],['Istid','i',x=>kvToi(x.toi)]];
// Spelare: ett lag i taget, valt med lagrutorna i mitten överst (2026-12-06, användarens önskemål). Standard: hemmalaget.
const KVLAG={};
function kvSpelare(p,g,d,mv){const bx=((d.box||{}).playerByGameStats)||null;const lage=[...p.querySelectorAll('.scroll')].map(x=>x.scrollLeft);p.replaceChildren();
 if(!bx){p.append(el('p','nltom','Hämtar …'));return;}
 let sidor=[['homeTeam',g.ha],['awayTeam',g.aa]];
 if(!mv){const vald=KVLAG[g.id]||'homeTeam',val=el('div','nllagval');val.setAttribute('role','group');val.setAttribute('aria-label','Välj lag');
  for(const [sida,lagab] of sidor){const b=el('button','nllv'+(sida===vald?' vald':''));b.type='button';b.setAttribute('aria-pressed',String(sida===vald));
   b.append(el('span','nllvi'),el('b','',lagab));b.firstChild.append(nhlLogga(lagab));
   b.addEventListener('click',()=>{if(KVLAG[g.id]===sida||(!KVLAG[g.id]&&sida==='homeTeam'))return;KVLAG[g.id]=sida;kvSpelare(p,g,KV.det[g.id]||d,mv);});val.append(b);}
  p.append(val);sidor=sidor.filter(x=>x[0]===vald);}
 const nyck=g.id+(mv?'m':'s'),kol=mv?MVKOL:SPKOL,st=KVSORT[nyck]||(KVSORT[nyck]=mv?{k:'',dir:-1}:{k:'p',dir:-1});
 const fn=(kol.find(c=>c[1]===st.k)||[])[2];
 const ordna=lista=>{if(!fn)return lista;const bas=(a,b)=>(b.points||0)-(a.points||0)||(b.goals||0)-(a.goals||0)||(b.sog||0)-(a.sog||0)||kvToi(b.toi)-kvToi(a.toi);
  return lista.slice().sort((a,b)=>{const x=fn(a),y=fn(b);const c=typeof x==='string'?x.localeCompare(y,'sv'):x-y;return st.dir*c||bas(a,b);});};
 for(const [sida,lagab] of sidor){const s=bx[sida]||{};if(mv){const h=el('div','nllag');h.append(nhlLogga(lagab),el('span','',lagab));p.append(h);}
  const t=el('table','nlsp'),hr=el('tr');
  kol.forEach(([rub,k])=>{const th=el('th',st.k===k?'sorterad':'',rub+(st.k===k?(st.dir<0?' ↓':' ↑'):''));th.dataset.k=k;th.tabIndex=0;
   th.setAttribute('aria-sort',st.k===k?(st.dir<0?'descending':'ascending'):'none');
   const valj=()=>{if(st.k===k)st.dir=-st.dir;else{st.k=k;st.dir=k==='namn'?1:-1;}kvSpelare(p,g,KV.det[g.id]||d,mv);};
   th.addEventListener('click',valj);th.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();valj();}});hr.append(th);});t.append(hr);
  if(!mv){for(const x of ordna([...(s.forwards||[]),...(s.defense||[])])){const r=el('tr',(x.points||0)>0?'nlpo':'');const c=el('td');
    c.append(document.createTextNode(vand(nm(x.name))),el('small','',String(x.position||'')));
    const pm=Number(x.plusMinus)||0;r.append(c,...[x.goals,x.assists,x.points,x.sog,(pm>0?'+':'')+pm,x.hits,x.toi].map(v=>el('td','',String(v??'–'))));t.append(r);}}
  else{for(const x of ordna((s.goalies||[]).filter(x=>x.toi&&x.toi!=='00:00'))){const r=el('tr','nlpo');
    r.append(el('td','',vand(nm(x.name))),el('td','',(x.saves??'–')+' av '+(x.shotsAgainst??'–')),
     el('td','',x.savePctg!=null?String(Math.round(Number(x.savePctg)*1000)/10).replace('.',',')+' %':'–'),el('td','',String(x.goalsAgainst??'–')),el('td','',String(x.toi)));t.append(r);}}
  const w=el('div','scroll');w.append(t);p.append(w);w.scrollLeft=lage.shift()||0;}}
function kvRitaDet(det){const id=Number(det.dataset.id),g=KV.g.find(x=>x.id===id);if(!g)return;const d=KV.det[id]||{},l=kvLage(g);
 const p=n=>det.querySelector('.rdel[data-rd='+n+']');
 kvOversikt(p('oversikt'),g,d,l);
 if(d.rr||d.box)kvLag(p('lag'),g,d);else p('lag').replaceChildren(el('p','nltom','Hämtar …'));
 kvSpelare(p('spelare'),g,d,false);kvSpelare(p('malvakter'),g,d,true);kvMomentum(p('momentum'),g,d,l,det);
 kvUpd(det);}
// ---- Momentum & Live bet (2026-12-07, användarens önskemål): momentumkurvan, vår vinstchans live och våra spel i matchen.
// Vinstchansen är vår matchmodell före start (väntade mål per lag och chansen inkl. förlängning), omräknad med ställningen
// och tiden kvar: återstående mål per lag är Poisson med den väntade takten gånger andelen tid kvar. Oavgjort efter
// ordinarie tid ger hemmalaget samma andel av förlängningen som modellen gav före start. Utvisningar, tom kasse och
// målvaktsbyten ingår inte, och modellen är inte prövad live: det är en riktlinje, ingen förutsägelse.
// ---- xG, farlig chans och momentum (2026-12-07): modellerna i data/nhl_live.json, tränade på NHL:s play-by-play 2025/26
// och prövade på 2026/27 (scripts/nhl_live_modell.py, version 16 i docs/backtest-resultat.md). Samma räkning som i Python.
const NHLX=@@NHLX@@;
const FBL=@@FBL@@;
const KVTYP=new Set(['shot-on-goal','missed-shot','blocked-shot','goal','faceoff','hit','giveaway','takeaway','penalty','period-start','period-end','stoppage','delayed-penalty']);
const KVXG=new WeakMap();
function kvTid(x){const pd=x.periodDescriptor||{};return (Math.min(pd.number||1,4)-1)*1200+kvSekP(x.timeInPeriod);}
function kvSit(x){const s=String(x.situationCode||'1551');return /^[0-9]{4}$/.test(s)?s.split('').map(Number):[1,5,5,1];}
function kvSpelPl(pbp){return ((pbp&&pbp.plays)||[]).filter(x=>(x.periodDescriptor||{}).periodType!=='SO'&&((x.periodDescriptor||{}).number||1)<5&&KVTYP.has(x.typeDescKey))
 .slice().sort((a,b)=>(a.sortOrder||0)-(b.sortOrder||0));}
// xG för varje oblockerat skott (skott mot tom kasse räknas inte): avstånd, vinkel, skottyp, retur, rusning och numerärt läge.
function kvXgLista(pbp){if(!pbp||!pbp.plays||!NHLX)return [];const f=KVXG.get(pbp);if(f)return f;
 const hid=(pbp.homeTeam||{}).id,W=NHLX.xg.w,ut=[];let fore=null;
 for(const x of kvSpelPl(pbp)){const d=x.details||{},typ=x.typeDescKey,hem=d.eventOwnerTeamId===hid,t=kvTid(x);
  const X=Number(d.xCoord),Y=Number(d.yCoord);let xs=null;
  if(d.xCoord!=null&&isFinite(X)){const s=x.homeTeamDefendingSide==='left'?1:x.homeTeamDefendingSide==='right'?-1:0;
   xs=s?X*(hem?s:-s):(d.zoneCode==='O'?Math.abs(X):null);}
  const e={typ,t,hem,xs,y:d.yCoord!=null&&isFinite(Y)?Y:null};
  if((typ==='shot-on-goal'||typ==='missed-shot'||typ==='goal')&&xs!=null&&e.y!=null){const [ag,ask,hsk,hg]=kvSit(x);
   const egna=hem?hsk:ask,mot=hem?ask:hsk,egmv=hem?hg:ag,motmv=hem?ag:hg;
   if(motmv!==0){const dx=89-xs,yy=Math.abs(e.y),dist=Math.hypot(dx,yy),v=Math.atan2(yy,dx)*180/Math.PI;
    const skytt=fore&&(fore.typ==='blocked-shot'?fore.hem!==hem:fore.hem===hem);
    const retur=!!(fore&&skytt&&['shot-on-goal','missed-shot','blocked-shot'].includes(fore.typ)&&t-fore.t>=0&&t-fore.t<=3);
    const rus=!!(fore&&t-fore.t>=0&&t-fore.t<=4&&fore.xs!=null&&(fore.hem===hem?fore.xs:-fore.xs)<25);
    let rv=0;if(retur&&fore.xs!=null&&fore.y!=null){const fx=fore.hem===hem?fore.xs:-fore.xs;rv=Math.abs(v-Math.atan2(Math.abs(fore.y),89-fx)*180/Math.PI);}
    const st=NHLX.typer.includes(d.shotType)?d.shotType:'ovrig';
    const F={dist,logdist:Math.log1p(dist),vinkel:v,vinkel2:v*v/100,bakom:dx<0?1:0,retur:+retur,retur_vinkel:retur?rv:0,rusning:+rus,
     pp:+(egna>mot),sh:+(egna<mot),extra:+(egmv===0),ot:+(((x.periodDescriptor||{}).number||1)===4),t_ovrig:+(st==='ovrig'),
     retur_15:+(retur&&dist<15),retur_25:+(retur&&dist<25),rus_20:+(rus&&dist<20),rus_30:+(rus&&dist<30),retur_v45:retur?rv/45:0};
    NHLX.typer.slice(1).forEach(k=>F['t_'+k]=+(st===k));
    NHLX.avst.forEach(([a,b])=>F['d_'+a+'_'+b]=+(dist>=a&&dist<b));NHLX.vink.forEach(([a,b])=>F['v_'+a+'_'+b]=+(v>=a&&v<b));
    let z=NHLX.xg.intercept;for(const k in W)z+=W[k]*(F[k]||0);const xg=1/(1+Math.exp(-z));
    ut.push({t,hem,xg,farlig:xg>=NHLX.farlig,typ,ord:x.sortOrder||0});}}
  fore=e;}
 KVXG.set(pbp,ut);return ut;}
// Momentum = väntad xG-skillnad (hemma minus borta) de närmaste två minuterna, skattad ur de senaste minuternas händelser
// med avtagande vikt: xG, vunna tekningar, tacklingar och puckvinster i anfallszonen, motståndarens puckförluster i egen
// zon och numerärt läge. Vikterna är skattade på 2025/26 och prövade på 2026/27.
function kvMomSerie(pbp,slut,steg){const M=NHLX.momentum,W=M.w,tau=M.tau,hid=(pbp.homeTeam||{}).id,pl=kvSpelPl(pbp),pts=[];
 for(const s of kvXgLista(pbp))pts.push([s.t,s.hem?1:-1,'xg',s.xg]);
 for(const x of pl){const d=x.details||{},typ=x.typeDescKey,hem=d.eventOwnerTeamId===hid,z=d.zoneCode,t=kvTid(x);
  if(typ==='blocked-shot')pts.push([t,hem?-1:1,'block',1]);
  else if(typ==='faceoff'&&z==='O')pts.push([t,hem?1:-1,'ozfo',1]);
  else if(typ==='hit'&&z==='O')pts.push([t,hem?1:-1,'ozhit',1]);
  else if(typ==='takeaway'&&z==='O')pts.push([t,hem?1:-1,'oztake',1]);
  else if(typ==='giveaway'&&z==='D')pts.push([t,hem?-1:1,'dzgive',1]);}
 const sit=pl.map(x=>[kvTid(x),kvSit(x)]),ut=[];
 for(let t=0;t<=slut;t+=steg){let v=0;for(const [tt,s,k,val] of pts)if(tt<=t&&W[k])v+=W[k]*s*val*Math.pow(.5,(t-tt)/tau);
  let si=[1,5,5,1];for(const [tt,s] of sit){if(tt<=t)si=s;else break;}
  const [ag,ask,hsk,hg]=si;v+=(W.pp||0)*((hsk-ask)+(ag===0?1:0)-(hg===0?1:0));ut.push([t,v]);}
 return ut;}
const SVGNS='http://www.w3.org/2000/svg';
function sv(tag,a){const e=document.createElementNS(SVGNS,tag);for(const k in a)e.setAttribute(k,a[k]);return e;}
function kvPois(l){const p=[Math.exp(-l)];for(let k=1;k<16;k++)p.push(p[k-1]*l/k);return p;}
function kvRegl(lh,la,D){const a=kvPois(lh),b=kvPois(la);let p1=0,px=0;
 for(let i=0;i<16;i++)for(let j=0;j<16;j++){const d=D+i-j,w=a[i]*b[j];if(d>0)p1+=w;else if(d===0)px+=w;}return [p1,px];}
function kvModell(art){try{const m=JSON.parse(art.dataset.modell||'');if(!(m.lh>0&&m.la>0&&m.p>0&&m.p<1))return null;
 const [p1,px]=kvRegl(m.lh,m.la,0);m.q=Math.min(.7,Math.max(.3,(m.p-p1)/px));return m;}catch(e){return null;}}
function kvVinst(M,D,kvar){if(kvar<=0)return D>0?1:D<0?0:M.q;const f=kvar/3600,[p1,px]=kvRegl(M.lh*f,M.la*f,D);return p1+M.q*px;}
function kvSpeltid(g,l){const s=kvSekP(g.klocka);if(l.kl==='kommer')return 0;
 if(l.kl==='slut'){const sista=g.mal.filter(m=>m.ptyp!=='SO').map(m=>kvMalSek(m));return g.sista==='REG'||!g.sista?3600:Math.max(3600,...sista);}
 if(g.period>3)return 3600+(g.paus?300:Math.max(0,300-s));return (g.period-1)*1200+(g.paus?1200:Math.max(0,1200-s));}
function kvMalSek(m){return (Math.min(m.per,4)-1)*1200+kvSekP(m.tid);}
function kvFarg(a,reserv){const f=String(NHLF[a]||'');const m=/^#([0-9a-f]{6})$/i.exec(f);if(!m)return reserv;
 const n=parseInt(m[1],16),r=n>>16,g=n>>8&255,b=n&255,lum=(.2126*r+.7152*g+.0722*b)/255;
 if(lum>=.32)return f;const t=.55;return 'rgb('+[r,g,b].map(c=>Math.round(c+(255-c)*t)).join(',')+')';}
function kvRgb(f){const m=/^#([0-9a-f]{6})$/i.exec(f);if(m){const n=parseInt(m[1],16);return [n>>16,n>>8&255,n&255];}
 const r=/rgb[(]([0-9]+),([0-9]+),([0-9]+)[)]/.exec(f);return r?[+r[1],+r[2],+r[3]]:[232,238,244];}
// lagens färger i graferna: bortalaget får ljust grått om färgerna ligger för nära varandra
function kvFargPar(g){const fh=kvFarg(g.ha,'#e8eef4');let fa=kvFarg(g.aa,'#e5484d');const a=kvRgb(fh),b=kvRgb(fa);
 if(Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2])<90)fa=(a[0]+a[1]+a[2])/3>170?'#8b97a6':'#e8eef4';return [fh,fa];}
let KVSVGID=0;
function kvPuck(lag,farg,text){const p=el('i','mmpuck');p.style.setProperty('--lagf',farg);p.title=text;p.setAttribute('aria-label',text);return p;}
function kvMaltext(g,m){return 'Mål '+m.lag+' '+(m.hs??'')+(m.hs!=null?'–':'')+(m.as_??'')+' · '+(m.ptyp==='OT'?'Förl.':'P'+m.per)+' '+(m.tid||'')+(m.namn?' · '+m.namn:'');}
function kvLagrad(g,ph,M){const [fh,fa]=kvFargPar(g),r=el('div','mmlag');
 [[g.ha,ph,fh],[g.aa,1-ph,fa]].forEach(([a,p,f],i)=>{const s=el('div','mmsida'+(i?' b':''));const t=el('div','mmlagn');t.append(nhlLogga(a),el('b','',a));
  const pc=el('div','mmpct',Math.round(p*100)+' %');pc.style.color=f;const o=el('div','mmodds',p>.01&&p<.99?'Rättvist odds '+(1/p).toFixed(2).replace('.',','):'');
  s.append(t,pc,o);r.append(s);});
 const bar=el('div','mmsplit');const h=el('i','h'),a=el('i','a');h.style.background=fh;a.style.background=fa;h.style.flexBasis=(ph*100).toFixed(1)+'%';a.style.flexBasis=((1-ph)*100).toFixed(1)+'%';
 bar.append(h,a,el('b','mmhalv'));r.append(bar);return r;}
function kvAxel(box,slut){const ax=el('div','mmax');const per=slut>3600?[[0,'P1'],[1200,'P2'],[2400,'P3'],[3600,'Förl.']]:[[0,'P1'],[1200,'P2'],[2400,'P3']];
 per.forEach(([t,n],i)=>{const nx=i+1<per.length?per[i+1][0]:slut;const s=el('span','',n);s.style.left=(t/slut*100)+'%';s.style.width=((nx-t)/slut*100)+'%';ax.append(s);});box.append(ax);}
// yta mellan kurvan och mittlinjen: hemmalagets färg ovanför, bortalagets under (klippt i två halvor)
function kvTvafarg(s,dp,x0,x1,mitt,H,fh,fa){const id='mm'+(++KVSVGID),def=sv('defs',{});
 [['t',0,mitt],['b',mitt,H-mitt]].forEach(([k,y,h])=>{const c=sv('clipPath',{id:id+k});c.append(sv('rect',{x:0,y,width:99999,height:h}));def.append(c);});
 s.append(def);const yta=dp+' L'+x1.toFixed(1)+' '+mitt+' L'+x0.toFixed(1)+' '+mitt+' Z';
 s.append(sv('path',{d:yta,fill:fh,'fill-opacity':'.32','clip-path':'url(#'+id+'t)'}),sv('path',{d:yta,fill:fa,'fill-opacity':'.32','clip-path':'url(#'+id+'b)'}));}
function kvVinstkurva(box,g,l,M){const nu=kvSpeltid(g,l),slut=Math.max(3600,nu>3600?3900:3600),W=600,H=160,[fh,fa]=kvFargPar(g);
 const mal=g.mal.filter(m=>m.ptyp!=='SO').map(m=>({...m,t:kvMalSek(m),d:m.lag===g.ha?1:-1})).sort((a,b)=>a.t-b.t);
 const D=t=>mal.reduce((s,m)=>s+(m.t<=t?m.d:0),0);
 const ts=new Set([0]);for(let t=30;t<Math.min(nu,3600);t+=30)ts.add(t);mal.forEach(m=>{if(m.t<=nu){ts.add(Math.max(0,m.t-.01));ts.add(m.t);}});ts.add(nu);
 const pts=[...ts].filter(t=>t<=nu).sort((a,b)=>a-b).map(t=>{let p=kvVinst(M,D(t),Math.max(0,3600-t));
  if(t>=3600&&l.kl!=='slut')p=D(t)>0?1:D(t)<0?0:M.q;return [t,p];});
 if(l.kl==='slut'&&pts.length){const hv=(g.hm??0)>(g.am??0);pts.push([nu,hv?1:0]);}
 const x=t=>t/slut*W,y=p=>4+(1-p)*(H-8);
 const s=sv('svg',{viewBox:'0 0 '+W+' '+H,class:'mmsvg',preserveAspectRatio:'none',role:'img','aria-label':'Vinstchans över matchen'});
 [1200,2400,3600].forEach(t=>{if(t<slut)s.append(sv('line',{x1:x(t),x2:x(t),y1:0,y2:H,class:'mmper'}));});
 s.append(sv('line',{x1:0,x2:W,y1:y(.5),y2:y(.5),class:'mmmitt'}));
 if(pts.length>1){const dp=pts.map((q,i)=>(i?'L':'M')+x(q[0]).toFixed(1)+' '+y(q[1]).toFixed(1)).join(' ');
  kvTvafarg(s,dp,0,x(pts[pts.length-1][0]),y(.5),H,fh,fa);
  s.append(sv('path',{d:dp,class:'mmlinje','vector-effect':'non-scaling-stroke'}));}
 const wrap=el('div','mmgraf mmnat');wrap.append(s,el('span','mmhorn t',g.ha),el('span','mmhorn b',g.aa));
 const sist=pts[pts.length-1];if(sist&&l.kl==='live'){const pr=el('i','mmnu');pr.style.left=(x(sist[0])/W*100)+'%';pr.style.top=(y(sist[1])/H*100)+'%';wrap.append(pr);}
 mal.filter(m=>m.t<=nu).forEach(m=>{const p=m.t>=3600?(m.d>0?1:0):kvVinst(M,D(m.t),Math.max(0,3600-m.t));
  const pk=kvPuck(m.lag,m.lag===g.ha?fh:fa,kvMaltext(g,m));pk.style.left=(x(m.t)/W*100)+'%';pk.style.top=(y(p)/H*100)+'%';wrap.append(pk);});
 box.append(wrap);kvAxel(box,slut);return sist?sist[1]:M.p;}
// momentum som staplar (användarens önskemål 2026-12-07): en stapel per minut, snittet av minutens värden,
// hemmalaget uppåt och bortalaget nedåt i lagens färger; den pågående minuten något ljusare
function kvMomStaplar(s,ser,x,y,H,fh,fa){const min=new Map();
 for(const [t,v] of ser){const i=Math.floor(t/60);const m=min.get(i)||[0,0];m[0]+=v;m[1]++;min.set(i,m);}
 const sista=Math.max(...min.keys()),bw=x(60),gap=Math.max(.8,bw*.16);
 for(const [i,[sum,n]] of min){const v=sum/n;if(Math.abs(v)<1e-4)continue;const yy=y(v),top=Math.min(yy,H/2),h=Math.max(1,Math.abs(yy-H/2));
  s.append(sv('rect',{x:(x(i*60)+gap/2).toFixed(2),y:top.toFixed(2),width:Math.max(.6,bw-gap).toFixed(2),height:h.toFixed(2),
   fill:v>0?fh:fa,'fill-opacity':i===sista?'.6':'.92',rx:Math.min(1.2,bw*.12).toFixed(2),class:'mmstap'}));}}
// Momentum v2 (2026-12-07, användarens önskemål): staplarna kvar, och nu syns varför. Powerplay och extra utespelare som
// band i lagets färg, farliga chanser som gula prickar, mål som puckar, en nu-linje under matchen, och ett tryck på en
// minut visar vad som hände (skott, xG, farliga chanser, utvisningar, mål). Bara visning; modellen är oförändrad.
const KVMOM={};
function kvPpBand(pl,nu){const ut=[];let cur=null;
 const stang=t=>{if(cur){cur.t1=Math.max(cur.t0,t);if(cur.t1-cur.t0>=5)ut.push(cur);cur=null;}};
 for(const x of pl){const t=kvTid(x);if(t>nu)break;const [ag,ask,hsk,hg]=kvSit(x);
  const s=hsk>ask?'h':ask>hsk?'a':null,typ=s&&((s==='h'&&hg===0)||(s==='a'&&ag===0))?'tom':'pp';
  if(cur&&(cur.s!==s||cur.typ!==typ))stang(t);if(s&&!cur)cur={t0:t,s,typ,styrka:s==='h'?hsk+' mot '+ask:ask+' mot '+hsk};}
 stang(nu);return ut;}
function kvMinut(pbp,g,i){const hid=(pbp.homeTeam||{}).id,t0=i*60,t1=t0+60,r={h:{sk:0,xg:0,f:0},a:{sk:0,xg:0,f:0},utv:[],mal:[]};
 for(const s of kvXgLista(pbp))if(s.t>=t0&&s.t<t1){const q=r[s.hem?'h':'a'];q.sk++;q.xg+=s.xg;if(s.farlig)q.f++;}
 for(const x of kvSpelPl(pbp)){const t=kvTid(x);if(t<t0||t>=t1)continue;const d=x.details||{},hem=d.eventOwnerTeamId===hid;
  if(x.typeDescKey==='blocked-shot')r[hem?'a':'h'].sk++;
  else if(x.typeDescKey==='penalty')r.utv.push((hem?g.ha:g.aa)+' utvisning'+(d.descKey?' ('+straff(d.descKey)+')':''));}
 for(const m of g.mal)if(m.ptyp!=='SO'){const t=kvMalSek(m);if(t>=t0&&t<t1)r.mal.push('Mål '+m.lag+(m.namn?' · '+m.namn:''));}
 return r;}
function kvMinutText(pbp,g,i){const r=kvMinut(pbp,g,i),per=Math.min(4,Math.floor(i/20)+1),m=i-(per-1)*20;
 const f1=v=>v.toFixed(2).replace('.',','),lag=(a,q)=>a+': '+q.sk+' skott'+(q.f?' ('+q.f+' farlig'+(q.f>1?'a':'')+')':'')+' · xG '+f1(q.xg);
 const box=el('div','mminfo');box.append(el('b','',(per>3?'Förl.':'P'+per)+' · '+m+':00–'+(m+1)+':00'));
 const rad=el('div','mminfr');rad.append(el('span','',lag(g.ha,r.h)),el('span','',lag(g.aa,r.a)));box.append(rad);
 const hand=r.mal.concat(r.utv);if(hand.length)box.append(el('div','mminfh',hand.join(' · ')));return box;}
function kvMomentumkurva(box,g,l,d){if(!d.pbp){box.append(el('p','nltom','Hämtar …'));return;}
 const nu=kvSpeltid(g,l),slut=Math.max(3600,nu>3600?3900:3600),W=600,H=150,[fh,fa]=kvFargPar(g);
 const ser=kvMomSerie(d.pbp,Math.min(nu,slut),20);if(ser.length<2){box.append(el('p','nltom','Visas när matchen kommit igång.'));return;}
 const mx=Math.max(.12,...ser.map(q=>Math.abs(q[1]))),x=t=>t/slut*W,y=v=>H/2-Math.sign(v)*Math.sqrt(Math.abs(v)/mx)*(H/2-8);   // rotskala: små skiften syns bredvid powerplay
 const s=sv('svg',{viewBox:'0 0 '+W+' '+H,class:'mmsvg',preserveAspectRatio:'none',role:'img','aria-label':'Momentum över matchen'});
 const band=kvPpBand(kvSpelPl(d.pbp),Math.min(nu,slut));
 for(const b of band){const h=b.s==='h';s.append(sv('rect',{x:x(b.t0).toFixed(2),y:h?0:H/2,width:Math.max(1,x(b.t1)-x(b.t0)).toFixed(2),height:H/2,
  fill:h?fh:fa,'fill-opacity':b.typ==='tom'?'.16':'.11',class:'mmband'}));
  s.append(sv('rect',{x:x(b.t0).toFixed(2),y:h?0:H-3,width:Math.max(1,x(b.t1)-x(b.t0)).toFixed(2),height:3,fill:h?fh:fa,'fill-opacity':'.85'}));}
 [1200,2400,3600].forEach(t=>{if(t<slut)s.append(sv('line',{x1:x(t),x2:x(t),y1:0,y2:H,class:'mmper'}));});
 s.append(sv('line',{x1:0,x2:W,y1:H/2,y2:H/2,class:'mmmitt'}));
 kvMomStaplar(s,ser,x,y,H,fh,fa);
 const wrap=el('div','mmgraf mmnat mmv2');wrap.append(s,el('span','mmhorn t',g.ha),el('span','mmhorn b',g.aa));
 const bpx=box.clientWidth||340,lagd={h:[],a:[]};   // etiketter som skulle krocka hoppas över (Tom kasse går före PP)
 for(const b of band.slice().sort((p,q)=>(p.typ==='tom'?0:1)-(q.typ==='tom'?0:1))){if(x(b.t1)-x(b.t0)<14)continue;
  const pc=(x(b.t0)+x(b.t1))/2/W*100,bw=b.typ==='tom'?66:24,mpx=Math.min(bpx-bw/2-3,Math.max(bw/2+3,pc/100*bpx));
  if(lagd[b.s].some(([l,r])=>mpx+bw/2+4>l&&mpx-bw/2-4<r))continue;lagd[b.s].push([mpx-bw/2,mpx+bw/2]);
  const e=el('span','mmppt '+(b.s==='h'?'t':'b'),b.typ==='tom'?'Tom kasse':'PP');if(pc>88){e.style.right='3px';e.style.transform='none';}else if(pc<8){e.style.left='3px';e.style.transform='none';}else e.style.left=pc+'%';
  e.title=(b.s==='h'?g.ha:g.aa)+' '+b.styrka;wrap.append(e);}
 for(const c of kvXgLista(d.pbp))if(c.farlig&&c.typ!=='goal'&&c.t<=nu){const e=el('i','mmfarlig '+(c.hem?'h':'a'));e.style.left=(x(c.t)/W*100)+'%';
  e.style.setProperty('--lagf',c.hem?fh:fa);e.title='Farlig chans '+(c.hem?g.ha:g.aa)+' · xG '+c.xg.toFixed(2).replace('.',',');wrap.append(e);}
 g.mal.filter(m=>m.ptyp!=='SO'&&kvMalSek(m)<=nu).forEach(m=>{const h=m.lag===g.ha,pk=kvPuck(m.lag,h?fh:fa,kvMaltext(g,m));
  pk.classList.add(h?'h':'a');pk.style.left=(kvMalSek(m)/slut*100)+'%';wrap.append(pk);});
 if(l.kl==='live'){const n=el('i','mmnulinje');n.style.left=(x(Math.min(nu,slut))/W*100)+'%';wrap.append(n);}
 // tryck (eller dra) på grafen: minuten markeras och vad som hände visas under
 const mark=el('i','mmval');wrap.append(mark);const info=el('div','mminfobox');const sistaMin=Math.max(0,Math.ceil(Math.min(nu,slut)/60)-1);
 const valj=i=>{i=Math.max(0,Math.min(sistaMin,i));KVMOM[g.id]=i;mark.hidden=false;mark.style.left=(x(i*60)/W*100)+'%';mark.style.width=(x(60)/W*100)+'%';
  info.replaceChildren(kvMinutText(d.pbp,g,i));};
 const fran=e=>{const r=wrap.getBoundingClientRect();return Math.floor((e.clientX-r.left)/r.width*slut/60);};
 wrap.addEventListener('pointerdown',e=>{valj(fran(e));wrap.setPointerCapture&&wrap.setPointerCapture(e.pointerId);});
 wrap.addEventListener('pointermove',e=>{if(e.buttons)valj(fran(e));});
 mark.hidden=true;box.append(wrap);kvAxel(box,slut);
 if(KVMOM[g.id]!=null)valj(KVMOM[g.id]);else info.append(el('p','mmtips','Tryck på en minut för att se vad som hände.'));
 const nuv=ser[ser.length-1][1],led=Math.abs(nuv)<.02?'Jämnt just nu':(nuv>0?g.ha:g.aa)+' trycker på';
 const lg=el('div','mmleg');lg.append(el('b','mmlage',l.kl==='live'?led:''));
 const tecken=(k,t)=>{const s2=el('span','mmlt');s2.append(el('i',k),document.createTextNode(t));return s2;};
 lg.append(tecken('lt puck','Mål'),tecken('lt farlig','Farlig chans'),tecken('lt band','Powerplay'));
 box.append(lg,info,el('p','mmnot','Staplarna: väntade mål (xG) närmaste två minuterna enligt skott, tekningar, puckvinster och numerärt läge.'));}
function kvMomentum(p,g,d,l,det){const art=det.closest('article.match');const M=art?kvModell(art):null;
 let o=p.querySelector('.mmvin'),m2=p.querySelector('.mmmom'),sp=p.querySelector('.mmspel');
 if(!o){p.replaceChildren();o=el('section','mmdel mmvin');m2=el('section','mmdel mmmom');sp=el('section','mmdel mmspel');p.append(o,m2,sp);
  const t=art&&art.querySelector('template.kvspel');sp.append(el('h4','mmrub','Våra spel i matchen'));
  if(t){const g2=el('div','pagrid mmkort');g2.append(t.content.cloneNode(true));sp.append(g2);}else sp.append(el('p','nltom','Inga spel från oss i den här matchen.'));}
 o.replaceChildren(el('h4','mmrub','Vinstchans live'));
 if(!M)o.append(el('p','nltom','Vår modell saknas för matchen.'));
 else if(l.kl==='kommer'){o.append(kvLagrad(g,M.p,M),el('p','mmnot','Före start: vår modell inklusive förlängning.'));}
 else{const b=el('div','');const ph=kvVinstkurva(b,g,l,M);o.append(kvLagrad(g,ph,M),b,el('p','mmnot','Vår modell före start, omräknad med ställning och tid kvar. En riktlinje, ingen garanti.'));}
 m2.replaceChildren(el('h4','mmrub','Momentum'));if(l.kl==='kommer')m2.append(el('p','nltom','Visas när matchen startat.'));else kvMomentumkurva(m2,g,l,d);
 ritaLive();}
function kvSedan(t){const s=Math.max(0,Math.round((Date.now()-t)/1e3));return s<3?'nyss':s<60?'för '+s+' s sedan':'för '+Math.round(s/60)+' min sedan';}
function kvUpd(det){const upd=det.querySelector('.kvupd');if(!upd)return;const id=Number(det.dataset.id),g=KV.g.find(x=>x.id===id),t=KV.detTid[id];
 const l=g?kvLage(g):{kl:''},v=!t?'Hämtar …':l.kl==='slut'?'Slutstatistik':'Live · uppdaterad '+kvSedan(t);
 upd.classList.toggle('live',!!t&&l.kl==='live');if(upd.textContent!==v)upd.textContent=v;}
async function kvDetaljer(id){const g=KV.g.find(x=>x.id===id);if(!g||KV.detHamtar[id])return;const l=kvLage(g);if(l.kl==='kommer')return;
 const d=KV.det[id];if(d&&(l.kl==='slut'?d.slut:Date.now()-(KV.detTid[id]||0)<9e3))return;
 KV.detHamtar[id]=true;
 try{const [rr,land,box,pbp]=await Promise.all(['right-rail','landing','boxscore','play-by-play'].map(v=>nhlJson('/gamecenter/'+id+'/'+v).catch(()=>null)));
  const f=d||{};KV.det[id]={rr:rr||f.rr,land:land||f.land,box:box||f.box,pbp:pbp||f.pbp,slut:l.kl==='slut'&&!!(rr&&land&&box&&pbp)};KV.detTid[id]=Date.now();}
 finally{KV.detHamtar[id]=false;}
 document.querySelectorAll('.kvstat[data-id="'+id+'"]').forEach(det=>kvRitaDet(det));kvAterstall();}
// Efter en omladdning: samma Matchstatistik öppen, samma del vald och samma ställe på sidan (sparas per flik, 2026-12-06).
const KVMINNE='betsystem-kvlage';let KVSTART={};try{KVSTART=JSON.parse(sessionStorage.getItem(KVMINNE)||'{}')||{};}catch(e){}
let kvAter=KVSTART.hash===location.hash&&location.hash==='#matcher'&&Date.now()-(KVSTART.t||0)<30*6e4;
if(kvAter&&'scrollRestoration' in history)history.scrollRestoration='manual';
function kvSpara(){if(kvAter)return;try{const o={};document.querySelectorAll('.kvstat[open]').forEach(d=>{const b=d.querySelector('.rmeny button.vald');o[d.dataset.id]=b?b.dataset.rd:'oversikt';});
 sessionStorage.setItem(KVMINNE,JSON.stringify({open:o,y:Math.round(scrollY),hash:location.hash,t:Date.now()}));}catch(e){}}
function kvAterstall(){if(!kvAter)return;const vanta=Object.keys(KVSTART.open||{}).filter(id=>document.querySelector('.kvstat[data-id="'+id+'"]')&&!KV.detTid[id]);
 if(vanta.length)return;kvAter=false;window.scrollTo(0,KVSTART.y||0);}
setTimeout(()=>{if(kvAter){kvAter=false;window.scrollTo(0,KVSTART.y||0);}},6e3);
addEventListener('pagehide',kvSpara);addEventListener('beforeunload',kvSpara);
document.addEventListener('visibilitychange',()=>{if(document.hidden)kvSpara();});
function kvValjDel(det,n){det.querySelectorAll('.rmeny button').forEach(x=>{x.classList.toggle('vald',x.dataset.rd===n);x.setAttribute('aria-selected',String(x.dataset.rd===n));});
 det.querySelectorAll('.rdel').forEach(x=>x.hidden=x.dataset.rd!==n);}
function kvHitta(ha,aa,start){const t=Date.parse(start);return KV.g.find(g=>g.ha===ha&&g.aa===aa&&(!t||Math.abs(Date.parse(g.start)-t)<12*36e5));}
// ---- läget på matchkorten: tid, mål, skott och numerärt läge
function kvRitaAndra(){document.querySelectorAll('article.match[data-nhlmatch]').forEach(e=>{const [ha,aa,st]=e.dataset.nhlmatch.split('|');const g=kvHitta(ha,aa,st);
  const l=g?kvLage(g):null,visa=!!l&&l.kl!=='kommer',slut=visa&&l.kl==='slut';
  e.classList.toggle('kvpagar',visa&&!slut);e.classList.toggle('kvslut',slut);e.classList.toggle('live',visa&&!slut);e.classList.toggle('slut',slut);e.classList.toggle('igang',visa);
  e.hidden=slut&&!kvSynlig(g,l);if(!g)return;e.dataset.kvid=String(g.id);const tid=e.querySelector('.fmtid');
  if(!visa){if(g.sched==='PPD'||g.sched==='CNCL')tid.textContent=l.txt;return;}
  if(tid.textContent!==l.txt)tid.textContent=l.txt;mkMal(e,[String(g.hm??0),String(g.am??0)],slut);
  e.querySelectorAll('.mksog').forEach((x,i)=>{const t=String((i?g.as_:g.hs)??0);if(x.textContent!==t)x.textContent=t;});kvSattSit(e,g);
  let det=e.querySelector('.kvstat');if(!det){det=kvStatistik(g.id);lnTillStat(e,det);e.querySelector('.mkb').append(det);
   const del=kvAter&&(KVSTART.open||{})[g.id];if(del){kvValjDel(det,del);det.open=true;}else mkSynk(e);}if(det.open)kvRitaDet(det);});}
function kvRita(){const ordning={live:0,kommer:1,slut:2};
 const lista=KV.g.map(g=>({g,l:kvLage(g)})).filter(x=>kvSynlig(x.g,x.l))
  .sort((x,y)=>ordning[x.l.kl]-ordning[y.l.kl]||Date.parse(x.g.start)-Date.parse(y.g.start));
 kvRitaAndra();kvLista(lista);kvRitaHand();kvTidslinje();if(KV.ok)kvAterstall();}
// Dagens tidslinje: ställning och period i pågående matcher, slutresultat efteråt (2026-12-06)
function kvTidslinje(){let andrad=false;
 document.querySelectorAll('.tlm[data-tlm]').forEach(e=>{const [ha,aa,st]=e.dataset.tlm.split('|');const g=kvHitta(ha,aa,st);if(!g)return;const l=kvLage(g);
  const live=l.kl==='live',slut=l.kl==='slut',kom=l.kl==='kommer';
  const em=kom?ha+'–'+aa:ha+' '+(g.hm??0)+'–'+(g.am??0)+' '+aa,sm=live?(g.paus?'Paus':l.txt.split(' · ').slice(0,2).join(' ')):slut?(g.sista==='OT'?'Slut (förl.)':g.sista==='SO'?'Slut (str.)':'Slut'):'';
  const e1=e.querySelector('em'),e2=e.querySelector('small');if(e1.textContent!==em){e1.textContent=em;andrad=true;}if(e2.textContent!==sm)e2.textContent=sm;
  e.classList.toggle('live',live);e.classList.toggle('slut',slut);});
 document.querySelectorAll('.tlh').forEach(h=>{const p=!!h.querySelector('.tlm.live');if(h.classList.contains('pagar')!==p){h.classList.toggle('pagar',p);andrad=true;}});
 if(andrad)ritaTidslinje();}
async function uppdateraKvall(){if(document.hidden||KV.hamtar||sport()!=='hockey')return;const nu=Date.now();
 const behov=!KV.ok||KV.dag!==kvDag()||nu-KV.tid>5*6e4||KV.g.some(g=>{const l=kvLage(g).kl,t=Date.parse(g.start);
  return l==='live'||(l==='kommer'&&t-nu<15*6e4&&nu-t<5*36e5);});
 if(behov&&nu>=KV.fel){KV.hamtar=true;try{const dag=kvDag(),forr=KV.dag===dag?new Map(KV.g.map(g=>[g.id,g])):new Map();
  KV.g=kvNorm(await nhlJson('/score/'+dag));KV.dag=dag;KV.tid=Date.now();KV.ok=true;KV.fel=0;
  // mål: ställningen har ändrats sedan förra hämtningen (aldrig vid första hämtningen)
  for(const g of KV.g){const f=forr.get(g.id);if(!f||kvLage(g).kl==='kommer')continue;const dh=(g.hm??0)-(f.hm??0),da=(g.am??0)-(f.am??0);
   if(dh>0)kvNyHand(g.id,'mal',g.ha);else if(da>0)kvNyHand(g.id,'mal',g.aa);else if(dh<0||da<0)delete KV.hand[g.id];}}
  catch(e){KV.fel=nu+3e4;}finally{KV.hamtar=false;}}
 kvRita();kvChanser();
 for(const d of document.querySelectorAll('.kvstat[open]'))await kvDetaljer(Number(d.dataset.id));}
// ---- Farlig chans och mål (2026-12-06, skärpt 2026-12-07). En farlig chans = ett skott vars xG är minst NHLX.farlig
// (ungefär en gång per match; i provet på 2026/27 gick ungefär vart tredje sådant skott in, mot vart fjortonde av alla skott).
// NHL:s händelser kommer 10–30 sekunder efter det som hänt på isen: det är ett besked om en chans som just varit, ingen förutsägelse.
function kvNyHand(id,typ,lag){const h=KV.hand[id],nu=Date.now();if(typ==='chans'&&h&&h.typ==='mal'&&h.till>nu)return;
 KV.hand[id]={typ,lag,till:nu+(typ==='mal'?3e4:15e3),ny:true};kvRitaHand();}
function kvSekP(t){const [a,b]=String(t||'').split(':').map(Number);return (a||0)*60+(b||0);}
async function kvChanser(){if(location.hash!=='#matcher'||document.hidden)return;const nu=Date.now();
 await Promise.all(KV.g.filter(g=>kvLage(g).kl==='live'&&!g.paus).map(async g=>{const st=KV.pbp[g.id]||(KV.pbp[g.id]={sist:-1,tid:0,hamtar:false});
  if(st.hamtar||nu-st.tid<9e3)return;st.hamtar=true;
  try{const d=await nhlJson('/gamecenter/'+g.id+'/play-by-play');const pl=((d&&d.plays)||[]).slice().sort((a,b)=>(a.sortOrder||0)-(b.sortOrder||0));
   const hid=(d.homeTeam||{}).id,lag=t=>t===hid?g.ha:g.aa,max=pl.reduce((m,x)=>Math.max(m,x.sortOrder||0),-1);
   const baslinje=st.sist<0||nu-st.tid>6e4;
   if(!baslinje){
    for(const x of pl)if(x.typeDescKey==='goal'&&(x.sortOrder||0)>st.sist)kvNyHand(g.id,'mal',lag((x.details||{}).eventOwnerTeamId));
    for(const c of kvXgLista(d))if(c.farlig&&c.typ!=='goal'&&c.ord>st.sist)kvNyHand(g.id,'chans',c.hem?g.ha:g.aa);}
   const sista=pl[pl.length-1],dd=(sista&&sista.details)||{};
   const tv=!!sista&&sista.typeDescKey==='stoppage'&&(dd.reason==='tv-timeout'||dd.secondaryReason==='tv-timeout');
   if(tv&&!g.gar){if(!KV.tv[g.id]||KV.tv[g.id+'s']!==sista.sortOrder){KV.tv[g.id]=kvTvStart(g.id,sista.sortOrder);KV.tv[g.id+'s']=sista.sortOrder;}}else delete KV.tv[g.id];
   if(max>st.sist)st.sist=max;st.tid=Date.now();}
  catch(e){}finally{st.hamtar=false;}}));}
function kvRitaHand(){const nu=Date.now();
 for(const g of KV.g){const h=KV.hand[g.id],akt=!!h&&h.till>nu&&kvLage(g).kl==='live';if(h&&!akt)delete KV.hand[g.id];
  const text=akt?(h.typ==='mal'?'MÅL · ':'Farlig chans · ')+h.lag:'';
  for(const k of document.querySelectorAll('article.match[data-kvid="'+g.id+'"]')){const f=k.querySelector('.fmkt');let c=f.querySelector('.fmhand');
   if(!c){if(!akt)continue;c=el('span','fmhand');f.insertBefore(c,f.querySelector('.nedr'));}
   if(c.textContent!==text)c.textContent=text;const ch=akt&&h.typ==='chans',ml=akt&&h.typ==='mal';
   if(akt&&h.ny&&RORELSE){k.classList.remove('hchans','hmal');void k.offsetWidth;}
   k.classList.toggle('hchans',ch);k.classList.toggle('hmal',ml);}
  if(akt)h.ny=false;}}
// tryck på ett kort i rutnätet eller en pågående 1X2-rad: till matchens rapport med Matchstatistik utfälld
function kvArtikel(g){return document.querySelector('article.match[data-kvid="'+g.id+'"]')||[...document.querySelectorAll('article.match[data-nhlmatch]')]
 .find(e=>{const [ha,aa,st]=e.dataset.nhlmatch.split('|');return kvHitta(ha,aa,st)===g;})||null;}
function kvVisa(id){const g=KV.g.find(x=>x.id===Number(id)),k=g?kvArtikel(g):document.querySelector('article.match[data-kvid="'+id+'"]');if(!k)return false;mkOppna(k,true);
 if(RORELSE){k.classList.remove('kvmark');void k.offsetWidth;k.classList.add('kvmark');}setTimeout(()=>k.scrollIntoView({block:'start',behavior:RORELSE?'smooth':'auto'}),80);return true;}
function kvTick(){document.querySelectorAll('.kvstat[open]').forEach(kvUpd);kvRitaHand();
 const nu=document.getElementById('nlvupd');if(nu){const live=KV.g.some(g=>kvLage(g).kl==='live'),v=KV.ok?(live?'Live · uppdaterad ':'Uppdaterad ')+kvSedan(KV.tid):'';
  nu.classList.toggle('live',live&&KV.ok);if(nu.textContent!==v)nu.textContent=v;}
 for(const g of KV.g){if(kvLage(g).kl!=='live')continue;document.querySelectorAll('[data-kvid="'+g.id+'"]').forEach(e=>kvSattSit(e,g));
  if(!(g.paus||KV.tv[g.id]))continue;const t=kvLage(g).txt;
  document.querySelectorAll('.match[data-kvid="'+g.id+'"] .fmtid').forEach(e=>{if(e.textContent!==t)e.textContent=t;});}}
// ---- Fotbollens tipsmatcher live (2026-12-07, användarens önskemål): livekort och Matchstatistik på fliken Matcher,
// bara för matcher med våra tips. Källor utan extra anrop: Cloudflare-tjänsten (/fotboll och /fotboll/<id> ur samma
// hämtning), ögonblicksbilden och data/fotboll_matchdetalj.json (startelvan före avspark, slutstatistiken efter). Bara visning.
// en gemensam statustolkning för korten, tipsen och tidslinjen (granskningen 2026-12-08: "Suspended" innehåller
// "pen" och blev "Slut efter straffar", "Canc." och "Awarded" tolkades fel)
function fbLage(st){const s=String(st||'').trim(),m=parseInt(s,10);
 if(/postp/i.test(s))return {kl:'ej',txt:'Framflyttad'};
 if(/canc/i.test(s))return {kl:'ej',txt:'Inställd'};
 if(/aband/i.test(s))return {kl:'ej',txt:'Avbruten'};
 if(/award/i.test(s))return {kl:'ej',txt:'Tilldömd'};
 if(/susp|interr/i.test(s))return {kl:'paus',txt:'Uppehåll'};
 if(/after et|aet/i.test(s))return {kl:'slut',txt:'Slut efter förlängning'};
 if(/after pen|^pen/i.test(s))return {kl:'slut',txt:'Slut efter straffar'};
 if(/finish|ended|^ft$/i.test(s))return {kl:'slut',txt:'Slut'};
 if(/break/i.test(s))return {kl:'paus',txt:'Paus före förlängning'};
 if(/half/i.test(s))return {kl:'paus',txt:'Halvtid'};
 if(Number.isFinite(m))return {kl:'live',txt:s.replace(/ /g,'')+"'"};
 if(/extra/i.test(s))return {kl:'live',txt:'Förlängning'};
 return {kl:'kommer',txt:''};}
// exakta namn går först, så att "Manchester United" aldrig tar Manchester Citys livedata (2026-12-08)
function fbPassar(k,exakt){const d=k.dataset,o={hn:fbJson(d.hn||'[]')||[],an:fbJson(d.an||'[]')||[],hs:d.hs?fbJson(d.hs):null,as:d.as?fbJson(d.as):null,
 lid:FBLIG[d.liga]||'',start:Date.parse(d.start)};return m=>fbMatchar(m,o,exakt);}
// läget tas från den nyaste källan: livelistan (hämtad nu eller ögonblicksbilden), det sparade läget i webbläsaren
// eller matchens detaljer (granskningen 2026-12-08: en gammal ögonblicksbild gick före "Finished"). En match vars
// avspark var för mer än 2 h 15 min sedan och som ingen färsk källa säger är slut visas som "Resultat inte bekräftat".
function fbKalla(k){const p=fbPassar(k),pe=fbPassar(k,true),lv=LV.fb||[],sp=Object.values(FBC),kand=[];
 const a=lv.find(pe)||lv.find(p);if(a)kand.push([a,LV.fbt||0]);const b=sp.find(pe)||sp.find(p);if(b)kand.push([b,b.sparad_t||0]);
 kand.sort((x,y)=>y[1]-x[1]);const live=kand.length?kand[0][0]:null,lt=kand.length?kand[0][1]:0;
 let det=live&&FB.det[live.id];if(!p(det))det=Object.values(FB.det).filter(p).sort((a,b)=>String(b.sparad||'').localeCompare(String(a.sparad||'')))[0]||null;
 const dt=det?(FB.tid[det.id]||Date.parse(det.sparad||'')||0):0,fs=!!(live&&live.fs&&Date.now()-lt<3*6e4),src=det&&!fs&&(!live||dt>=lt)?det:live,t=src===det?dt:lt;det=fsDetalj(live,det);
 let l=src?fbLage(src.status):{kl:'kommer',txt:''};const nu=Date.now(),start=Date.parse(k.dataset.start);
 if(l.kl!=='slut'&&l.kl!=='ej'&&nu>start+135*6e4&&nu-t>3*6e4)l={kl:'okand',txt:'Resultat inte bekräftat'};
 return {live,det,src,l,t};}
function fbStat(c){const ut={};if(c.det)for(const [t,h,a] of (c.det.stat||[]))ut[t]=[h,a];
 const lv=c.live&&c.src===c.live?c.live:null;
 if(lv)for(const k in (lv.stat||{})){const v=lv.stat[k];if(FBKORT[k]&&v)ut[FBKORT[k]]=[String(v[0]),String(v[1])];}
 // källan utelämnar kort och hörnor som är noll, men ibland saknas hela blocket med skott, kort och passningar: då är
 // korten okända, inte 0 (granskningen 2026-12-08)
 if(ut['Shots Total']||ut['Shots On Goal']||ut['Passes Total'])for(const t of ['Corners','Yellow Cards','Red Cards'])ut[t]=ut[t]||['0','0'];
 // korten ur händelselistan: röda alltid (statistiken saknar ibland det röda kortet), gula medan matchen pågår (statistiken
 // uppdateras i omgångar; efter slutsignal gäller den: 93 % rätt mot football-data mot 83 % för händelselistan)
 const ev={y:[0,0],r:[0,0]};let har=false;if(c.live&&c.live.fsd)return ut;   // Flashscores statistik är färsk och räknar korten rätt
 if(c.det&&Array.isArray(c.det.kort)&&(!lv||c.det.id===lv.id)){har=true;for(const q of c.det.kort){const i=q.s==='a'?1:0;if(q.k==='y')ev.y[i]++;else ev.r[i]++;}}
 if(lv&&Array.isArray(lv.gk)){har=true;for(const i of [0,1]){ev.y[i]=Math.max(ev.y[i],fbNum(lv.gk[i]));ev.r[i]=Math.max(ev.r[i],fbNum((lv.rk||[0,0])[i]));}}
 const mx=(t,e)=>{const v=ut[t]||['0','0'];ut[t]=[String(Math.max(fbNum(v[0]),e[0])),String(Math.max(fbNum(v[1]),e[1]))];};
 if(har){mx('Red Cards',ev.r);if(c.l&&(c.l.kl==='live'||c.l.kl==='paus'))mx('Yellow Cards',ev.y);else if(!ut['Yellow Cards'])mx('Yellow Cards',ev.y);}
 // bollinnehav som inte stämmer med passningarna visas inte: källans första bollinnehav kan vara 10 % mot 90 %, och det
 // riktiga ligger inom 2 pe från passningsandelen i 99 % av 11 892 matcher (2026-12-08, West Ham–Middlesbrough)
 const bp=ut['Ball Possession'],pt=ut['Passes Total'];
 if(bp){const h=fbNum(bp[0]),a=fbNum(bp[1]),ph=pt?fbNum(pt[0]):0,pa=pt?fbNum(pt[1]):0;
  if(!(h+a>=98&&h+a<=102)||ph+pa<100||Math.abs(h-100*ph/(ph+pa))>8)delete ut['Ball Possession'];}
 return ut;}
// skott, passningar, räddningar, fouls och kort uppdateras hos källan i omgångar: står de kvar på halvtidens siffror
// en bra bit in i andra halvlek säger sidan det (West Ham–Middlesbrough 2026-12-08: i minut 60 samma som i halvtid)
function fbHalvtidslage(c){const d=c.det;if(!d||!d.stat1||!(c.l&&(c.l.kl==='live')))return false;const min=fbMin(c.src&&c.src.status);if(!(min>=55))return false;
 const f={},h={};for(const [t,x,y] of d.stat||[])f[t]=x+'|'+y;for(const [t,x,y] of d.stat1||[])h[t]=x+'|'+y;
 return ['Shots Total','Passes Total'].every(t=>f[t]&&f[t]===h[t]);}
function fbNum(x){const v=parseFloat(String(x==null?'':x).replace('%',''));return Number.isFinite(v)?v:0;}
function fbMin(t){const [a,b]=String(t||'').split('+');return (parseInt(a,10)||0)+(parseInt(b,10)||0)/100;}
function fbHalvlek(x){const h=String(x.h||'');if(/1st/i.test(h))return 1;if(/2nd/i.test(h))return 2;if(/extra/i.test(h))return 3;if(/pen/i.test(h))return 4;
 const m=fbMin(x.t);return m<=45.99?1:m<=90.99?2:3;}
function fbKortkod(k){return (k.dataset.kort||'|').split('|');}
function fbMarke(k,i){const m=k.querySelectorAll('.fmlag .lm')[i];return m?m.cloneNode(true):el('span');}
// Översikt (2026-12-08, användarens önskemål: enklare att förstå varje del): minuten i mitten, hemmalaget till
// vänster och bortalaget till höger, filter Allt/Mål/Kort/Byten, assist och byten utskrivna i ord
const FBOVF={};
function fbLagChip(k,i){const d=el('div','fblagc'+(i?' a':''));const n=el('b','',fbLagnamn(k,i));if(i)d.append(n,fbMarke(k,i));else d.append(fbMarke(k,i),n);return d;}
function fbOversikt(p,c,k){p.replaceChildren();const d=c.det;
 if(!d||c.l.kl==='kommer'){p.append(el('p','nltom','Matchen har inte börjat.'));return;}
 const h=[];for(const m of d.mal||[])h.push({typ:'mal',x:m});for(const x of d.kort||[])h.push({typ:'kort',x});for(const x of d.byten||[])h.push({typ:'byte',x});
 h.forEach(e=>{e.hl=fbHalvlek(e.x);e.m=fbMin(e.x.t);});h.sort((a,b)=>a.hl-b.hl||a.m-b.m);
 const sista=Math.max(c.l.kl==='slut'||c.l.kl==='live'&&fbMin(c.src.status)>45.99?2:1,...h.map(e=>e.hl).filter(x=>x<4));
 // ställningen kan ligga före händelserna (ögonblicksbilden har bara ställning och statistik): då står inte "Inga mål"
 // och halvlekens ställning visas inte förrän händelserna kommit (2026-12-08, WBA–Cardiff 1–0 visade "Inga mål")
 const src=c.src||{},stall=fbNum(src.hm)+fbNum(src.am),saknas=stall>h.filter(e=>e.typ==='mal').length;
 const id=k.dataset.start+'|'+k.dataset.hn,filt=FBOVF[id]||'allt';
 const topp=el('div','fbovtopp'),lag=el('div','fbovlag');lag.append(fbLagChip(k,0),fbLagChip(k,1));
 const fl=el('div','fbfilt');[['allt','Allt'],['mal','Mål'],['kort','Kort'],['byte','Byten']].forEach(([v,n])=>{
  const cnt=v==='allt'?h.length:h.filter(e=>e.typ===v).length,b=el('button','fbfk'+(v===filt?' vald':''));b.type='button';
  b.append(n+' ',el('span','',String(cnt)));b.addEventListener('click',()=>{FBOVF[id]=v;fbOversikt(p,c,k);});fl.append(b);});
 topp.append(lag);if(h.length)topp.append(fl);p.append(topp);
 if(saknas)p.append(el('p','nltom','Ställning '+fbNum(src.hm)+'–'+fbNum(src.am)+'. Målen och händelserna har inte kommit från källan än.'));
 for(let n=1;n<=sista;n++){const ev=h.filter(e=>e.hl===n);const mh=ev.filter(e=>e.typ==='mal'&&e.x.s==='h').length,ma=ev.filter(e=>e.typ==='mal'&&e.x.s==='a').length;
  const sek=el('section','fbhl'),rub=el('div','fbhlh');rub.append(el('span','',n===1?'1:a halvlek':n===2?'2:a halvlek':'Förlängning'),el('b','',saknas?'':mh+' – '+ma));sek.append(rub);
  const vis=ev.filter(e=>filt==='allt'||e.typ===filt);if(saknas&&!ev.length)continue;
  if(!vis.length){if(!saknas)sek.append(el('p','fbhltom',ev.length?'Inget sådant i halvleken.':'Inga mål, kort eller byten.'));}
  else{const lista=el('div','fbevl');vis.forEach(e=>lista.append(fbHandelse(e)));sek.append(lista);}p.append(sek);}
 const extra=[d.domare?'Domare: '+d.domare.split(',')[0]:'',d.arena||''].filter(Boolean).join(' · ');if(extra)p.append(el('p','fbinfo',extra));}
function fbHandelse(e){const x=e.x,sida=x.s==='a'?'a':'h',r=el('div','fbev '+sida+' t-'+e.typ),inn=el('div','fbevc'),ik=el('span','fbevi'),txt=el('div','fbevx');
 if(e.typ==='mal'){const own=/own/i.test(x.i||'')||FBOG.test(x.n||''),pen=/pen/i.test(x.i||'')||FBPG.test(x.n||'');ik.innerHTML=BOLL;ik.append(el('b','',String(x.sc||'').replace(/ *- */,'–')));
  const nm=el('div','fbevn');nm.append(el('b','',fbUtanTill(x.n)));if(own)nm.append(el('span','fbevtag','självmål'));if(pen)nm.append(el('span','fbevtag','straff'));
  txt.append(nm);if(x.a)txt.append(el('div','fbevs','Assist: '+x.a));}
 else if(e.typ==='kort'){ik.append(el('i','fbkk '+(x.k==='y'?'gul':x.k==='r'?'rod':'gulrod')));const nm=el('div','fbevn');nm.append(el('b','',x.n||''));
  if(x.k==='r')nm.append(el('span','fbevtag rod','rött kort'));else if(x.k&&x.k!=='y')nm.append(el('span','fbevtag rod','andra gula'));txt.append(nm);}
 else{ik.classList.add('byte');ik.textContent='⇄';const a=el('div','fbevn');a.append(el('span','fbin','▲'),el('b','',x.inn||'–'));
  const b=el('div','fbevs');b.append(el('span','fbut','▼'),document.createTextNode(' '+(x.ut||'–')));txt.append(a,b);}
 if(sida==='h')inn.append(txt,ik);else inn.append(ik,txt);
 const tom=el('div','fbevc tom');r.append(sida==='h'?inn:tom,el('span','fbevt',String(x.t||'')+"'"),sida==='h'?tom:inn);return r;}
// Lag: bollinnehavet överst som en delad stapel i lagens färger, sedan kategorierna i grupper med hockeyns staplar
// (laget med mest i kategorin rött); användarens önskemål 2026-12-08: enklare att förstå varje del
const FBOMG=new Set(['Skott','Passningar','Försvar och disciplin']);
const FBGRUPP=[['Skott',['xG','Big Chances','Shots Total','Shots On Goal','Shots Off Goal','Shots Blocked','Shots Inside Box']],
 ['Anfall',['Attacks','Dangerous Attacks','Corners','Offsides']],['Passningar',['Passes Total','Passes Accurate']],
 ['Försvar och disciplin',['Saves','Fouls','Yellow Cards','Red Cards']]];
function fbLagRad(s,typ){const def=FBTYP.find(t=>t[0]===typ);if(!def)return null;const [,rub,pct,dec]=def,v=s[typ];if(!v)return null;const hn=fbNum(v[0]),an=fbNum(v[1]);
 if(!(hn+an)&&!/Cards/.test(typ))return null;
 if(typ==='Passes Accurate'){if(!s['Passes Total'])return null;const th=fbNum(s['Passes Total'][0]),ta=fbNum(s['Passes Total'][1]);
  const ph=th?Math.round(hn/th*100):0,pa=ta?Math.round(an/ta*100):0;return {rub:'Passningsprecision',hv:ph+' %',av:pa+' %',hn:ph,an:pa,max:100};}
 if(dec)return {rub,hv:hn.toFixed(2).replace('.',','),av:an.toFixed(2).replace('.',','),hn,an,max:0};
 return {rub,hv:pct?Math.round(hn)+' %':String(Math.round(hn)),av:pct?Math.round(an)+' %':String(Math.round(an)),hn,an,max:pct?100:0};}
function fbLag(p,c,k){p.replaceChildren();const s=fbStat(c);
 const grupper=FBGRUPP.map(([n,typer])=>[n,typer.map(t=>fbLagRad(s,t)).filter(Boolean)]).filter(([,r])=>r.length),bol=s['Ball Possession'];
 if(!grupper.length&&!bol){p.append(el('p','nltom',c.l.kl==='kommer'?'Matchen har inte börjat.':'Statistiken finns inte i källan än.'));return;}
 const topp=el('div','fbovlag');topp.append(fbLagChip(k,0),fbLagChip(k,1));p.append(topp);
 if(bol){const hb=fbNum(bol[0]),ab=fbNum(bol[1]),sum=hb+ab||1,[fh,fa]=fbFargPar(k),r=el('div','fbbol'),t=el('div','fbbolt');
  t.append(el('b','',Math.round(hb)+' %'),el('span','','Bollinnehav'),el('b','',Math.round(ab)+' %'));
  const bar=el('div','fbbolb'),ih=el('i'),ia=el('i');ih.style.flexBasis=(hb/sum*100)+'%';ia.style.flexBasis=(ab/sum*100)+'%';ih.style.background=fh;ia.style.background=fa;bar.append(ih,ia);
  r.append(t,bar);p.append(r);}
 const halvtid=fbHalvtidslage(c);
 for(const [namn,rader] of grupper){const g=el('section','fblg'),gh=el('h4','fblgh',namn);if(halvtid&&FBOMG.has(namn))gh.append(el('span','fblgt','läge från halvtid'));g.append(gh);
  for(const x of rader){const r=el('div','nljr');const t=el('div','nljt');t.append(el('b','h',x.hv),el('span','',x.rub),el('b','a',x.av));
   const nam=x.max||(x.hn+x.an),b=el('div','nljb'),bred=v=>(nam?Math.min(100,v/nam*100):0)+'%';
   const sh=el('div','sida h'),sa=el('div','sida a'),ih=el('i',x.hn>x.an?'mest':''),ia=el('i',x.an>x.hn?'mest':'');
   ih.style.width=bred(x.hn);ia.style.width=bred(x.an);sh.append(ih);sa.append(ia);b.append(sh,sa);r.append(t,b);g.append(r);}
  p.append(g);}}
// Startelvor (2026-12-08, användarens önskemål: lag för lag, snyggt uppställda): ett lag i taget på en ritad planhalva
// i formationen ur källan (lineup_position 1 = målvakt, sedan linje för linje, först i linjen = höger sida), med mål,
// kort och byte på spelaren; avbytare och tränare under. Saknas formation eller positioner visas listan som förut.
const FBELV={},FBPART=new Set(['van','von','de','da','di','do','dos','das','del','der','la','le','el','al','ten','ter','mac','st']);
const PLAN_SVG="<svg class='fbplsvg' viewBox='0 0 100 110' preserveAspectRatio='none' aria-hidden='true'>"
 +"<rect x='0' y='0' width='100' height='110' class='gr'/>"+[0,1,2,3,4,5,6,7,8,9,10].map(i=>i%2?"<rect x='0' y='"+(i*10)+"' width='100' height='10' class='rand'/>":'').join('')
 +"<rect x='3' y='2' width='94' height='106' class='lj'/><path d='M38 2 A12 12 0 0 0 62 2' class='lj'/><circle cx='50' cy='2' r='.9' class='pk'/>"
 +"<rect x='21' y='86' width='58' height='22' class='lj'/><rect x='37' y='100' width='26' height='8' class='lj'/><circle cx='50' cy='94' r='.9' class='pk'/>"
 +"<path d='M41 86 A11 11 0 0 1 59 86' class='lj'/><rect x='44' y='108' width='12' height='2' class='lj mal'/></svg>";
function fbEfternamn(n){const d=String(n||'').trim().split(/ +/);if(d.length<2)return d[0]||'';const a=d[d.length-2];return FBPART.has(a.toLowerCase())?a+' '+d[d.length-1]:d[d.length-1];}
function fbLinjer(x,sys){const st=(x.start||[]).map(s=>({nr:s[0],n:s[1],pos:parseInt(s[2],10)||0}));
 const rader=String(sys||'').split('-').map(n=>parseInt(n,10)).filter(n=>n>0);
 if(st.length!==11||rader.reduce((a,b)=>a+b,0)!==10||new Set(st.map(s=>s.pos)).size!==11||st.some(s=>s.pos<1||s.pos>11))return null;
 st.sort((a,b)=>a.pos-b.pos);const lin=[[st[0]]];let i=1;for(const n of rader){lin.push(st.slice(i,i+n));i+=n;}return lin;}
// källan skriver självmål som "(o.g.)" eller "(OG)" och straff som "(PG)" efter namnet (granskningen 2026-12-08)
const FBOG=/[(] *(o[.]? *g[.]?|og) *[)]/i,FBPG=/[(] *pg *[)]/i;
function fbUtanTill(n){return String(n||'').replace(/ *[(] *(o[.]? *g[.]?|og|pg) *[)] */ig,' ').trim();}
function fbSpinfo(d,s,namn){return {mal:(d.mal||[]).filter(m=>m.s===s&&!FBOG.test(m.n||'')&&fbSamma(namn,m.n)).length,
 kort:(d.kort||[]).filter(q=>q.s===s&&fbSamma(namn,q.n)),ut:(d.byten||[]).find(b=>b.s===s&&fbSamma(namn,b.ut)),inn:(d.byten||[]).find(b=>b.s===s&&fbSamma(namn,b.inn))};}
function fbTextfarg(f){const q=kvRgb(f);return (.2126*q[0]+.7152*q[1]+.0722*q[2])/255>.6?'#0b0f14':'#fff';}
function fbPlan(d,s,lin,farg){const box=el('div','fbplan');box.innerHTML=PLAN_SVG;const L=lin.length-1;
 lin.forEach((rad,j)=>{const y=j===0?91:L<2?44:76-(j-1)*(64/(L-1));
  rad.forEach((sp,i)=>{const x=(rad.length-i)/(rad.length+1)*100,info=fbSpinfo(d,s,sp.n),e=el('div','fbspl'+(j===0?' mv':''));
   e.style.left=x.toFixed(2)+'%';e.style.top=y.toFixed(2)+'%';const t=el('span','fbtroj',sp.nr||'');t.style.setProperty('--lagf',farg);if(j)t.style.color=fbTextfarg(farg);
   if(info.mal){const b=el('span','fbbd fbbm');b.innerHTML=BOLL;if(info.mal>1)b.append(el('small','',String(info.mal)));t.append(b);}
   if(info.kort.length){const q=info.kort[info.kort.length-1];t.append(el('i','fbbd fbbk fbkk '+(q.k==='y'?'gul':q.k==='r'?'rod':'gulrod')));}
   if(info.ut)t.append(el('span','fbbd fbbb','▼ '+info.ut.t+"'"));
   e.title=(sp.nr?sp.nr+' ':'')+sp.n;e.append(t,el('span','fbspn',fbEfternamn(sp.n)));box.append(e);});});
 return box;}
function fbSamma(full,kort){const f=lagNorm(full).split(' '),q=lagNorm(fbUtanTill(kort)).split(' ').filter(Boolean);if(!f[0]||!q.length)return false;
 const efter=q.length>1&&q[0].length<=2?q.slice(1).join(' '):q.join(' '),forst=q.length>1&&q[0].length<=2?q[0][0]:'';
 const ff=f.join(' ');return (ff===efter||ff.endsWith(' '+efter))&&(!forst||f[0][0]===forst);}
function fbSpRad(d,s,sp,inbytt){const r=el('div','fbsp');r.append(el('span','fbnr',sp[0]||''),el('span','fbnm',sp[1]));const ik=el('span','fbik'),info=fbSpinfo(d,s,sp[1]);
 if(info.mal){const b=el('span','fbm');b.innerHTML=BOLL;if(info.mal>1)b.append(el('small','',String(info.mal)));ik.append(b);}
 for(const q of info.kort)ik.append(el('i','fbkk '+(q.k==='y'?'gul':q.k==='r'?'rod':'gulrod')));
 if(info.ut)ik.append(el('span','fbut','▼ '+info.ut.t+"'"));if(inbytt&&info.inn)ik.append(el('span','fbin','▲ '+info.inn.t+"'"));
 r.append(ik);if(inbytt&&!info.inn)r.classList.add('ejin');return r;}
function fbElva(p,c,k){p.replaceChildren();const d=c.det,e=d&&d.elva;
 if(!e||!((e.h||{}).start||[]).length&&!((e.a||{}).start||[]).length){p.append(el('p','nltom','Startelvorna är inte ute än.'));return;}
 const id=k.dataset.start+'|'+k.dataset.hn,s=FBELV[id]||'h',i=s==='a'?1:0,x=e[s]||{},farg=fbFargPar(k)[i];
 const val=el('div','fbelval');['h','a'].forEach((t,j)=>{const b=el('button','fbelk'+(t===s?' vald':''));b.type='button';b.setAttribute('aria-pressed',t===s?'true':'false');
  const nm=el('span','fbelkn');nm.append(el('b','',fbLagnamn(k,j)||(j?d.away:d.home)),el('small','',(d.sys||[])[j]||''));b.append(fbMarke(k,j),nm);
  b.addEventListener('click',()=>{FBELV[id]=t;const fore=(p.closest('.rinnehall')||{}).offsetHeight||0;fbElva(p,c,k);const inn=p.closest('.rinnehall');if(inn)glid(inn,fore);});val.append(b);});
 p.append(val);
 const lin=fbLinjer(x,(d.sys||[])[i]);
 if(lin)p.append(fbPlan(d,s,lin,farg));
 else if((x.start||[]).length){const l=el('div','fbel');(x.start||[]).forEach(sp=>l.append(fbSpRad(d,s,sp,false)));p.append(l);}
 else p.append(el('p','nltom','Laget har inte lämnat sin startelva än.'));
 if((x.byten||[]).length){const f=el('section','fbelfot');f.append(el('h4','fblgh','Avbytare'));const l=el('div','fbavb');(x.byten||[]).forEach(sp=>l.append(fbSpRad(d,s,sp,true)));f.append(l);p.append(f);}
 if(x.tranare)p.append(el('p','fbtr','Tränare: '+x.tranare));}
// ---- Momentum & Live bet i fotboll (plan avsnitt 58). Vinstchansen = modellen som klarade provet (version 18):
// lagens väntade mål före matchen ur marknaden, omräknad minut för minut med ställningen, kvarten och röda kort.
// Momentum = förändringen i lagens löpande statistik (farliga anfall, skott, hörnor) mellan sidans hämtningar,
// sparad i webbläsaren: en beskrivning av det sidan sett, ingen prognos. Bara visning.
function fbSeg(m){return Math.min(5,Math.max(0,Math.floor((m-1)/15)));}
function fbMult(b,seg,d,rd){if(!b)return 1;let x=b[seg];if(d===1)x+=b[6];else if(d>=2)x+=b[7];else if(d===-1)x+=b[8];else if(d<=-2)x+=b[9];
 if(rd>0)x+=b[10];else if(rd<0)x+=b[11];return Math.exp(x);}
// baklänges minut för minut över ställningen (0–12 mål per lag); svar för punkterna [t, mål hemma, mål borta]
function fbBak(lh,la,rd,punkter,bb){const N=13,b=bb!==undefined?bb:(FBL&&FBL.visas!=='A'?FBL.b:null),rho=(FBL&&FBL.rho)||0;let V=new Float64Array(N*N*4);
 for(let h=0;h<N;h++)for(let a=0;a<N;a++){let w=1;if(rho){if(!h&&!a)w=1-lh*la*rho;else if(!h&&a===1)w=1+lh*rho;else if(h===1&&!a)w=1+la*rho;else if(h===1&&a===1)w=1-rho;w=Math.max(1e-6,w);}
  const i=(h*N+a)*4;V[i]=h>a?w:0;V[i+1]=h===a?w:0;V[i+2]=h<a?w:0;V[i+3]=w;}
 const beh=new Map();for(const p of punkter){if(!beh.has(p[0]))beh.set(p[0],[]);beh.get(p[0]).push(p);}
 const svar=new Map(),tmin=Math.min(...punkter.map(p=>p[0]));
 for(let t=90;t>=tmin;t--){for(const [tt,h,a] of beh.get(t)||[]){const i=(Math.min(h,12)*N+Math.min(a,12))*4;svar.set(tt+'|'+h+'|'+a,[V[i]/V[i+3],V[i+1]/V[i+3],V[i+2]/V[i+3]]);}
  if(t===tmin)break;const seg=fbSeg(t),U=new Float64Array(N*N*4);
  for(let h=0;h<N;h++)for(let a=0;a<N;a++){const d=h-a,rh=lh/90*fbMult(b,seg,d,rd),ra=la/90*fbMult(b,seg,-d,-rd),eh=Math.exp(-rh),ea=Math.exp(-ra);
   const ph=[eh,rh*eh,Math.max(0,1-eh-rh*eh)],pa=[ea,ra*ea,Math.max(0,1-ea-ra*ea)],o=(h*N+a)*4;
   for(let x=0;x<3;x++)for(let y=0;y<3;y++){const w=ph[x]*pa[y],j=(Math.min(h+x,12)*N+Math.min(a+y,12))*4;U[o]+=w*V[j];U[o+1]+=w*V[j+1];U[o+2]+=w*V[j+2];U[o+3]+=w*V[j+3];}}
  V=U;}
 return svar;}
function fbMinut(t){const m=parseInt(String(t||'').split('+')[0],10);return Number.isFinite(m)?Math.min(90,Math.max(1,m)):null;}
// spelade minuter: "67" = minut 67 pågår (66 spelade), "45+2" och halvtid = 45, "90+3" = 89 (tilläggstiden räknas till sista minuten)
function fbSpelat(c){const l=c.l,s=String((c.src||{}).status||'');if(l.kl==='slut')return 90;if(l.kl==='paus')return 45;
 const m=parseInt(s,10);if(!Number.isFinite(m))return 0;if(s.indexOf('+')>=0)return m>=90?89:45;return Math.max(0,Math.min(89,m-1));}
function fbHandelser(c){const d=c.det,mal=[],roda=[];
 for(const m of (d&&d.mal)||[]){const t=fbMinut(m.t);if(t&&(m.s==='h'||m.s==='a')&&fbHalvlek(m)<3)mal.push({t,s:m.s,x:m});}
 for(const k of (d&&d.kort)||[]){const t=fbMinut(k.t);if(t&&k.k&&k.k!=='y'&&(k.s==='h'||k.s==='a'))roda.push({t,s:k.s});}
 return {mal,roda};}
const FBV={};
function fbVinstSerie(k,c){let M;try{M=JSON.parse(k.dataset.vinst||'');}catch(e){return null;}if(!(M&&M.lh>0&&M.la>0&&FBL))return null;
 const nu=fbSpelat(c),{mal,roda}=fbHandelser(c),src=c.src||{};
 const hm=fbNum(src.hm),am=fbNum(src.am),st=fbStat(c),rn=st['Red Cards']||[0,0];
 const nyckel=[M.lh,M.la,nu,hm,am,mal.map(m=>m.t+m.s).join(),roda.map(m=>m.t+m.s).join(),fbNum(rn[0]),fbNum(rn[1]),c.l.kl].join('|');
 if(FBV[k.dataset.start+k.dataset.hn]&&FBV[k.dataset.start+k.dataset.hn].n===nyckel)return FBV[k.dataset.start+k.dataset.hn].v;
 const pkt=[],ant=(lista,s,t)=>lista.filter(m=>m.s===s&&m.t<=t).length;
 for(let t=0;t<=nu;t++){let h=ant(mal,'h',t),a=ant(mal,'a',t),rh=ant(roda,'h',t),ra=ant(roda,'a',t);
  if(t===nu){h=Math.max(h,hm);a=Math.max(a,am);rh=Math.max(rh,fbNum(rn[0]));ra=Math.max(ra,fbNum(rn[1]));}   // källans ställning går före händelselistan
  pkt.push([t,h,a,rh-ra]);}
 const grupper=new Map();for(const p of pkt){if(!grupper.has(p[3]))grupper.set(p[3],[]);grupper.get(p[3]).push(p);}
 const svar=new Map();for(const [rd,lista] of grupper){const s=fbBak(M.lh,M.la,rd,lista.map(p=>[p[0],p[1],p[2]]),M.b);for(const p of lista)svar.set(p.join('|'),s.get(p[0]+'|'+p[1]+'|'+p[2]));}
 let serie=pkt.map(p=>[p[0],...svar.get(p.join('|'))]);
 if(c.l.kl==='slut'){const f=hm>am?[1,0,0]:hm===am?[0,1,0]:[0,0,1];serie.push([90,...f]);}
 const v={serie,mal,nu,M};FBV[k.dataset.start+k.dataset.hn]={n:nyckel,v};return v;}
function fbLjus(f,reserv){const m=/^#([0-9a-f]{6})$/i.exec(String(f||''));if(!m)return reserv;const n=parseInt(m[1],16),r=n>>16,g=n>>8&255,b=n&255,lum=(.2126*r+.7152*g+.0722*b)/255;
 if(lum>=.32)return f;return 'rgb('+[r,g,b].map(x=>Math.round(x+(255-x)*.55)).join(',')+')';}
function fbFargPar(k){const [a,b]=(k.dataset.farg||'|').split('|');const fh=fbLjus(a,'#e8eef4');let fa=fbLjus(b,'#e5484d');const p=kvRgb(fh),q=kvRgb(fa);
 if(Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2])<90)fa=(p[0]+p[1]+p[2])/3>170?'#8b97a6':'#e8eef4';return [fh,fa];}
function fbLagnamn(k,i){const b=k.querySelectorAll('.fmln b')[i];return b?b.textContent.trim():'';}
function fbLagrad3(k,p){const [fh,fa]=fbFargPar(k),r=el('div','mmlag fb3');
 [[0,p[0],fh],[1,p[1],'#8b97a6'],[2,p[2],fa]].forEach(([i,v,f])=>{const s=el('div','mmsida'+(i===2?' b':i===1?' x':''));const t=el('div','mmlagn');
  if(i===1)t.append(el('b','','Oavgjort'));else t.append(fbMarke(k,i?1:0),el('b','',(fbKortkod(k)[i?1:0]||fbLagnamn(k,i?1:0))));
  const pc=el('div','mmpct',Math.round(v*100)+' %');if(i!==1)pc.style.color=f;
  s.append(t,pc,el('div','mmodds',v>.01&&v<.99?'Rättvist odds '+(1/v).toFixed(2).replace('.',','):''));r.append(s);});
 const bar=el('div','mmsplit');[[p[0],fh],[p[1],'rgba(139,151,166,.55)'],[p[2],fa]].forEach(([v,f])=>{const i=el('i');i.style.background=f;i.style.flexBasis=(v*100).toFixed(1)+'%';bar.append(i);});
 r.append(bar);return r;}
function fbAxel(box){const ax=el('div','mmax fbax');[[0,45,'1:a halvlek'],[45,90,'2:a halvlek']].forEach(([a,b,n])=>{const s=el('span','',n);s.style.left=(a/90*100)+'%';s.style.width=((b-a)/90*100)+'%';ax.append(s);});box.append(ax);}
// vinstchansen över matchen: hemmalagets chans överst, oavgjort i mitten, bortalagets underst
function fbVinstkurva(box,k,v){const W=600,H=150,[fh,fa]=fbFargPar(k),x=t=>t/90*W,y=p=>p*H;
 const s=sv('svg',{viewBox:'0 0 '+W+' '+H,class:'mmsvg fbvsvg',preserveAspectRatio:'none',role:'img','aria-label':'Vinstchans över matchen'});
 const pts=v.serie;if(pts.length>1){const ovre=pts.map(q=>[x(q[0]),y(q[1])]),undre=pts.map(q=>[x(q[0]),y(q[1]+q[2])]);
  const lin=a=>a.map((q,i)=>(i?'L':'M')+q[0].toFixed(1)+' '+q[1].toFixed(1)).join(' ');const x1=ovre[ovre.length-1][0].toFixed(1);
  s.append(sv('path',{d:'M0 0 L'+x1+' 0 '+lin(ovre.slice().reverse()).replace(/^M/,'L')+' Z',fill:fh,'fill-opacity':'.5'}));
  s.append(sv('path',{d:lin(ovre)+' '+lin(undre.slice().reverse()).replace(/^M/,'L')+' Z',fill:'#8b97a6','fill-opacity':'.16'}));
  s.append(sv('path',{d:lin(undre)+' L'+x1+' '+H+' L0 '+H+' Z',fill:fa,'fill-opacity':'.5'}));
  s.append(sv('path',{d:lin(ovre),class:'mmlinje tunn','vector-effect':'non-scaling-stroke'}),sv('path',{d:lin(undre),class:'mmlinje tunn','vector-effect':'non-scaling-stroke'}));}
 s.append(sv('line',{x1:x(45),x2:x(45),y1:0,y2:H,class:'mmper'}));
 const wrap=el('div','mmgraf mmnat');wrap.append(s);
 for(const m of v.mal){const b=el('span','fbvboll '+(m.s==='h'?'h':'a'));b.innerHTML=BOLL;b.style.left=(x(m.t)/W*100)+'%';b.style.setProperty('--lagf',m.s==='h'?fh:fa);
  b.title='Mål '+(fbKortkod(k)[m.s==='h'?0:1]||'')+' '+String(m.x.t||'')+"'"+(m.x.n?' · '+m.x.n:'');wrap.append(b);}
 if(v.nu<90&&pts.length){const n=el('i','mmnulinje');n.style.left=(x(v.nu)/W*100)+'%';wrap.append(n);}
 box.append(wrap);fbAxel(box);}
// momentum: sidan sparar lagens summor vid varje hämtning (localStorage, en match i högst ett dygn)
function fbMomLas(){try{return JSON.parse(localStorage.getItem('betsystem-fbmom')||'{}')||{};}catch(e){return {};}}
function fbMomSpara(k,c){if(!(c.l.kl==='live'||c.l.kl==='paus'))return;const s=fbStat(c),m=c.l.kl==='paus'?45:Math.min(90,Math.max(1,parseInt(String(c.src.status),10)||0));if(!m)return;
 const rad=[m];for(const key in FBMV){const v=s[FBMV[key][0]];rad.push(v?fbNum(v[0]):null,v?fbNum(v[1]):null);}
 if(rad.slice(1).every(x=>x==null))return;rad.push(c.live&&c.live.fsd?1:0);const alla=fbMomLas(),id=k.dataset.start+'|'+k.dataset.hn,x=alla[id]||{t:Date.now(),s:[]};
 const sista=x.s[x.s.length-1];if(sista&&sista.join()===rad.join())return;x.s.push(rad);x.t=Date.now();alla[id]=x;
 for(const n in alla)if(Date.now()-(alla[n].t||0)>864e5)delete alla[n];try{localStorage.setItem('betsystem-fbmom',JSON.stringify(alla));}catch(e){}}
function fbMomSerie(k){const x=fbMomLas()[k.dataset.start+'|'+k.dataset.hn];if(!x||x.s.length<2)return null;const per=new Map(),nycklar=Object.keys(FBMV);
 for(let i=1;i<x.s.length;i++){const a=x.s[i-1],b=x.s[i];const tot=[0,0];
  nycklar.forEach((n,j)=>{const w=FBMV[n][1];for(const s of [0,1]){const p=a[1+2*j+s],q=b[1+2*j+s];if(p==null||q==null||q<p||n!=='farliga'&&(a[9]||0)!==(b[9]||0))continue;
   let d=q-p;if(n==='skott'){const ps=a[3+s],qs=b[3+s];if(ps!=null&&qs!=null)d-=Math.max(0,qs-ps);}tot[s]+=w*d;}});
  const m0=Math.max(1,Math.min(90,a[0])),m1=Math.max(m0,Math.min(90,b[0])),n=m1-m0+1;
  for(let m=m0;m<=m1;m++){const v=per.get(m)||[0,0];v[0]+=tot[0]/n;v[1]+=tot[1]/n;per.set(m,v);}}
 return {per,fran:x.s[0][0]};}
function fbMomentumkurva(box,k,c){const ser=fbMomSerie(k);
 if(!ser||!ser.per.size){box.append(el('p','nltom',c.l.kl==='kommer'?'Visas när matchen startat.':'Byggs upp medan sidan är öppen under matchen.'));return;}
 const W=600,H=130,[fh,fa]=fbFargPar(k),x=t=>t/90*W,mx=Math.max(2,...[...ser.per.values()].flat()),y=v=>Math.sqrt(v/mx)*(H/2-6);
 const s=sv('svg',{viewBox:'0 0 '+W+' '+H,class:'mmsvg',preserveAspectRatio:'none',role:'img','aria-label':'Tryck i matchen'});
 s.append(sv('line',{x1:x(45),x2:x(45),y1:0,y2:H,class:'mmper'}),sv('line',{x1:0,x2:W,y1:H/2,y2:H/2,class:'mmmitt'}));
 const bw=x(1),gap=Math.max(.8,bw*.16);
 for(const [m,[h,a]] of ser.per){const x0=(x(m-1)+gap/2).toFixed(2),w=Math.max(.6,bw-gap).toFixed(2);
  if(h>0)s.append(sv('rect',{x:x0,y:(H/2-y(h)).toFixed(2),width:w,height:Math.max(1,y(h)).toFixed(2),fill:fh,'fill-opacity':'.92',class:'mmstap'}));
  if(a>0)s.append(sv('rect',{x:x0,y:(H/2).toFixed(2),width:w,height:Math.max(1,y(a)).toFixed(2),fill:fa,'fill-opacity':'.92',class:'mmstap'}));}
 const wrap=el('div','mmgraf mmnat');const kod=fbKortkod(k);wrap.append(s,el('span','mmhorn t',kod[0]||''),el('span','mmhorn b',kod[1]||''));
 for(const m of fbHandelser(c).mal){const b=el('span','fbvboll '+(m.s==='h'?'h':'a'));b.innerHTML=BOLL;b.style.left=(x(m.t)/W*100)+'%';b.style.setProperty('--lagf',m.s==='h'?fh:fa);wrap.append(b);}
 box.append(wrap);fbAxel(box);
 const sista=[...ser.per.entries()].filter(([m])=>m>Math.max(...ser.per.keys())-5).reduce((t,[,v])=>[t[0]+v[0],t[1]+v[1]],[0,0]);
 const led=c.l.kl!=='live'?'':sista[0]+sista[1]<1.5?'Lugnt just nu':sista[0]>1.6*sista[1]?(kod[0]+' trycker på'):sista[1]>1.6*sista[0]?(kod[1]+' trycker på'):'Jämnt just nu';
 const lg=el('div','mmleg');lg.append(el('b','mmlage',led));box.append(lg);
 box.append(el('p','mmnot','Farliga anfall, skott och hörnor per minut'+(ser.fran>1?', från '+ser.fran+"' när sidan öppnades":'')+'. Skott på mål väger tre gånger mer.'));}
function fbMomentum(p,c,k){let o=p.querySelector('.mmvin'),m2=p.querySelector('.mmmom'),sp=p.querySelector('.mmspel');
 if(!o){p.replaceChildren();o=el('section','mmdel mmvin');m2=el('section','mmdel mmmom');sp=el('section','mmdel mmspel');p.append(o,m2,sp);
  const t=k.querySelector('template.kvspel');sp.append(el('h4','mmrub','Våra spel i matchen'));
  if(t){const g2=el('div','pagrid mmkort');g2.append(t.content.cloneNode(true));sp.append(g2);}else sp.append(el('p','nltom','Inga spel från oss i den här matchen.'));}
 o.replaceChildren(el('h4','mmrub','Vinstchans live'));const v=fbVinstSerie(k,c);
 if(!v)o.append(el('p','nltom',FBL?'Marknadens odds före matchen saknas för den här matchen.':'Ingen modell för vinstchansen än.'));
 else{const nu=v.serie[v.serie.length-1];o.append(fbLagrad3(k,nu.slice(1)));
  if(c.l.kl==='kommer')o.append(el('p','mmnot','Före start: marknadens odds utan marginal.'));
  else{const b=el('div','');fbVinstkurva(b,k,v);o.append(b,el('p','mmnot','Marknaden före start, omräknad med ställning, tid kvar och röda kort. En riktlinje, ingen garanti.'));}}
 m2.replaceChildren(el('h4','mmrub','Momentum'));fbMomentumkurva(m2,k,c);ritaLive();}
function fbRitaDet(det,c,k){const fore=(det.querySelector('.rinnehall')||{}).offsetHeight||0;
 fbOversikt(det.querySelector(".rdel[data-rd='oversikt']"),c,k);fbLag(det.querySelector(".rdel[data-rd='lag']"),c,k);
 fbElva(det.querySelector(".rdel[data-rd='elva']"),c,k);fbMomentum(det.querySelector(".rdel[data-rd='mom']"),c,k);const inn=det.querySelector('.rinnehall');if(inn)glid(inn,fore);fbUpd(det,c);}
function fbUpd(det,c){const upd=det.querySelector('.kvupd');if(!upd)return;const id=c.src&&c.src.id,t=(c.live&&c.live.fs&&FS.dt[c.live.fs])||(id&&FB.tid[id]);
 const v=c.l.kl==='slut'?'Slutstatistik':c.l.kl==='kommer'?'Före avspark':t?'Live · uppdaterad '+kvSedan(t):
  LV.fbt?(LV.fbk==='bild'?'Uppdaterad '+new Date(LV.fbt).toLocaleTimeString('sv-SE',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Stockholm'}):'Live · uppdaterad '+kvSedan(LV.fbt)):'';
 upd.classList.toggle('live',(c.l.kl==='live'||c.l.kl==='paus')&&(!!t||LV.fbk!=='bild'));if(upd.textContent!==v)upd.textContent=v;}
async function fbHamtaDet(id){const nu=Date.now();if(!LIVEBAS||!id||/^fs/.test(id)||FB.hamt[id]||nu<(FB.fel[id]||0)||nu-(FB.tid[id]||0)<2e4)return;
 FB.hamt[id]=true;try{const d=await hamtaJson(LIVEBAS+'/fotboll/'+encodeURIComponent(id));if(d&&d.id){d.sparad=new Date().toISOString();FB.det[id]=d;FB.tid[id]=Date.now();}}
 catch(e){FB.fel[id]=Date.now()+3e5;}finally{FB.hamt[id]=false;fbRita();}}
function fbRita(){const nu=Date.now();document.querySelectorAll('.fmk[data-hn]').forEach(k=>{const c=fbKalla(k),l=c.l,nyckel=k.dataset.start+k.dataset.hn;fbMomSpara(k,c);
 const igang=['live','paus','slut','ej'].includes(l.kl);k.classList.toggle('igang',igang);k.classList.toggle('live',l.kl==='live'||l.kl==='paus');k.classList.toggle('slut',l.kl==='slut');
 k.classList.toggle('okand',l.kl==='okand');
 const tid=k.querySelector('.fmtid');if(tid){if(!tid.dataset.orig)tid.dataset.orig=tid.textContent;const v=igang||l.kl==='okand'?l.txt:tid.dataset.orig;if(tid.textContent!==v)tid.textContent=v;}
 const src=c.src,ok=igang&&src&&String(src.hm)!=='';mkMal(k,ok?[String(fbNum(src.hm)),String(fbNum(src.am))]:['',''],ok&&l.kl==='slut');
 // mål: etiketten "MÅL · ARS" i 30 sekunder. Bara när både förra och nuvarande avläsningen är färska (högst två minuter
 // gamla): ögonblicksbilden följd av livelistan larmade förr för mål som var en timme gamla (granskningen 2026-12-08)
 if(igang&&src&&String(src.hm)!==''){const h=fbNum(src.hm),a=fbNum(src.am),forr=FB.mal[nyckel],farsk=nu-(c.t||0)<12e4;
  if(forr&&forr[2]&&farsk&&(h>forr[0]||a>forr[1])&&l.kl!=='slut'){const kod=fbKortkod(k);
   FB.hand[nyckel]={lag:h>forr[0]&&a>forr[1]?kod[0]+' och '+kod[1]:h>forr[0]?kod[0]:kod[1],till:nu+3e4,ny:true};}
  FB.mal[nyckel]=[h,a,farsk];}
 fbRitaHand(k,nyckel);
 const s=fbStat(c),rk=k.querySelectorAll('.fmrk'),roda=[0,1].map(i=>fbNum((s['Red Cards']||[0,0])[i]));
 rk.forEach((e,i)=>{const n=igang?roda[i]:0;if(e.childElementCount!==n){e.replaceChildren();for(let j=0;j<n;j++)e.append(el('i','fbkk rod'));}});
 // ikoner i stället för ord (2026-12-07, användarens önskemål): boll = skott på mål, hörnflagga = hörnor, gult kort
 const lv=k.querySelector('.fmlive');if(lv){const del=[];const par=(t,ikon,namn)=>{const v=s[t];if(v)del.push([ikon,namn,Math.round(fbNum(v[0])),Math.round(fbNum(v[1]))]);};
  // bara siffror som finns i källan (fbStat fyller i 0 där källan utelämnar nollor); okänt visas inte som 0
  if(igang)for(const [t,ikon,namn] of [['Shots On Goal',BOLL,'Skott på mål'],['Corners',FLAGGA,'Hörnor'],['Yellow Cards',GULT,'Gula kort']])par(t,ikon,namn);
  const nyckel=del.map(x=>x[1]+x[2]+'-'+x[3]).join('|');lv.hidden=!del.length;
  if(lv.dataset.v!==nyckel){lv.dataset.v=nyckel;lv.replaceChildren(...del.map(([ikon,namn,h,a])=>{const e=el('span','fmst');e.title=namn;e.setAttribute('aria-label',namn+' '+h+' mot '+a);
   const i=el('span','fmik');i.innerHTML=ikon;e.append(el('b','',String(h)),i,el('b','',String(a)));return e;}));}}
 const det=k.querySelector('.fbstat');if(det){const elva=c.det&&c.det.elva&&(((c.det.elva.h||{}).start||[]).length||((c.det.elva.a||{}).start||[]).length);
  const dolt=!(igang&&l.kl!=='ej'||elva);if(det.hidden!==dolt){det.hidden=dolt;mkSynk(k);}
  if(det.open){if(l.kl==='kommer'&&!det.dataset.valt){det.dataset.valt='1';kvValjDel(det,'elva');}
   if((l.kl==='live'||l.kl==='paus'||l.kl==='slut'&&!(c.det&&(c.det.stat||[]).length))&&c.live)fbHamtaDet(c.live.id);fbRitaDet(det,c,k);}}
 const ordn=l.kl==='live'||l.kl==='paus'?'0':l.kl==='slut'||l.kl==='ej'?'2':'1';if(k.style.order!==ordn)k.style.order=ordn;});
 fbRitaAndra();fbUpdRubrik();fbOrdna();}
// pågående matcher överst, liga för liga (2026-12-07): kortet flyttas till livefältet och tillbaka till sin liga
// ligaväljaren (2026-12-08): vald liga sparas i webbläsaren; finns den inte på sidan gäller första knappen
const FBLV='betsystem-fbliga';
function fbSvDag(t){return new Date(t).toLocaleDateString('sv-SE',{timeZone:'Europe/Stockholm'});}
function fbLigaVal(){const kn=[...document.querySelectorAll('#fotbollmatch .fmlv')];if(!kn.length)return '';let v='';try{v=localStorage.getItem(FBLV)||'';}catch(e){}
 if(!kn.some(b=>b.dataset.liga===v))v=kn[0].dataset.liga;const idag=fbSvDag(Date.now());
 kn.forEach(b=>{const ja=b.dataset.liga===v;b.classList.toggle('vald',ja);b.setAttribute('aria-pressed',ja?'true':'false');
  const sel=b.dataset.liga?`.fmk[data-liga="${b.dataset.liga}"]`:'.fmk[data-liga]';
  const c=[...document.querySelectorAll('#fotbollmatch '+sel)].filter(k=>!k.hidden&&fbSvDag(Date.parse(k.dataset.start))<=idag).length;
  const sp=b.querySelector('.fmlvn');if(sp&&sp.textContent!=='('+c+')')sp.textContent='('+c+')';});return v;}
document.addEventListener('click',e=>{const b=e.target.closest('#fotbollmatch .fmlv');if(!b)return;
 try{localStorage.setItem(FBLV,b.dataset.liga);}catch(x){}fbOrdna();});
// varje liga i delarna Live, Kommande och Avslutade (2026-12-08, användarens önskemål): pågående och matcher vars
// avspark passerats står under Live, slutspelade (och inställda) under Avslutade, resten under Kommande; tomma delar döljs
function fbGrupp(k){if(k.dataset.utan)return Date.now()>=Date.parse(k.dataset.start)?'start':'kom';if(k.classList.contains('slut')||k.classList.contains('okand'))return 'slut';if(k.classList.contains('live'))return 'live';
 const c=fbKalla(k);if(c.l&&(c.l.kl==='ej'||c.l.kl==='okand'))return 'slut';return Date.now()>=Date.parse(k.dataset.start)?'live':'kom';}
function fbOrdna(){const v=fbLigaVal(),visa=lig=>!v||lig===v;
 const fm=document.getElementById('fotbollmatch');if(fm)fm.classList.toggle('envald',!!v);
 document.querySelectorAll('#fotbollmatch .fmk[data-liga]').forEach(k=>{const g=fbGrupp(k);
  const gem=!v&&g!=='kom'?document.querySelector(`#fotbollmatch .fmalla .fmgrp[data-g="${g}"] .fmlista`):null;
  const mal=gem||document.querySelector(`#fotbollmatch .fmliga[data-liga="${k.dataset.liga}"] .fmgrp[data-g="${g}"] .fmlista`);
  if(!mal||k.parentNode===mal)return;const fore=[...mal.children].find(x=>g==='slut'?x.dataset.start<k.dataset.start:x.dataset.start>k.dataset.start);
  mal.insertBefore(k,fore||null);});
 document.querySelectorAll('#fotbollmatch .fmliga').forEach(s=>{let m=0;s.querySelectorAll('.fmgrp').forEach(g=>{const n=g.querySelectorAll('.fmk:not([hidden])').length;
   g.classList.toggle('forst',!!n&&!m);m+=n;g.hidden=!n;const c=g.querySelector('.fmgn');if(c&&c.textContent!==String(n))c.textContent=String(n);});
  s.hidden=!m||!visa(s.dataset.liga);const c=s.querySelector('.blkn');if(c)c.textContent=String(m);});
 document.querySelectorAll('#fotbollmatch .fmalla').forEach(s=>{let m=0;s.querySelectorAll('.fmgrp').forEach(g=>{const n=g.querySelectorAll('.fmk:not([hidden])').length;
   g.classList.toggle('forst',!!n&&!m);m+=n;g.hidden=!n;const c=g.querySelector('.fmgn');if(c&&c.textContent!==String(n))c.textContent=String(n);});s.hidden=!m||!!v;});
}
// 1X2-raderna och tidslinjen i fotboll visar ställning och minut medan matchen pågår, som i hockeyn (2026-12-07)
function fbPseudo(j){return {dataset:{hn:JSON.stringify(j[0]||[]),an:JSON.stringify(j[1]||[]),start:j[2]||'',
 hs:j[5]?JSON.stringify(j[5]):'',as:j[6]?JSON.stringify(j[6]):'',liga:j[7]||''}};}
function fbRitaAndra(){let andrad=false;
 document.querySelectorAll('.tlm[data-ftlm]').forEach(e=>{let j;try{j=JSON.parse(e.dataset.ftlm);}catch(x){return;}const c=fbKalla(fbPseudo(j)),l=c.l;
  const igang=['live','paus','slut'].includes(l.kl)&&!!c.src&&String(c.src.hm??'')!=='',live=igang&&l.kl!=='slut';
  const fl=!!e.querySelector('.tlmf'),em=igang?(fl?'':j[3]+' ')+fbNum(c.src.hm)+'–'+fbNum(c.src.am)+(fl?'':' '+j[4]):fl?'–':j[3]+'–'+j[4],sm=igang?l.txt:'';
  const e1=e.querySelector('em'),e2=e.querySelector('small');if(e1.textContent!==em){e1.textContent=em;andrad=true;}if(e2.textContent!==sm)e2.textContent=sm;
  e.classList.toggle('live',live);e.classList.toggle('slut',igang&&l.kl==='slut');});
 document.querySelectorAll('.tlh').forEach(h=>{const p=!!h.querySelector('.tlm.live');if(h.classList.contains('pagar')!==p){h.classList.toggle('pagar',p);andrad=true;}});
 if(andrad)ritaTidslinje();}
function fbVisa(j){const t=Date.parse(j[2]);const k=[...document.querySelectorAll('.fmk[data-hn]')].find(k=>{const hn=JSON.parse(k.dataset.hn||'[]');
  return hn.some(n=>(j[0]||[]).includes(n))&&Math.abs(Date.parse(k.dataset.start)-t)<3*36e5;});if(!k)return;
 mkOppna(k,true);setTimeout(()=>k.scrollIntoView({block:'start',behavior:RORELSE?'smooth':'auto'}),80);}
function fbUpdRubrik(){const e=document.getElementById('fbmupd');if(!e)return;const live=!!document.querySelector('.fmk.live');
 const v=!LV.fbt?'':LV.fbk==='bild'?'Uppdaterad '+new Date(LV.fbt).toLocaleTimeString('sv-SE',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Stockholm'}):(live?'Live · uppdaterad ':'Uppdaterad ')+kvSedan(LV.fbt);
 e.classList.toggle('live',live&&LV.fbk!=='bild');if(e.textContent!==v)e.textContent=v;}
function fbRitaHand(k,nyckel){const h=FB.hand[nyckel],akt=!!h&&h.till>Date.now();if(h&&!akt)delete FB.hand[nyckel];
 const f=k.querySelector('.fmkt');if(!f)return;let t=f.querySelector('.fmhand');if(!t){if(!akt)return;t=el('span','fmhand');f.insertBefore(t,f.querySelector('.nedr'));}
 const v=akt?'MÅL · '+h.lag:'';if(t.textContent!==v)t.textContent=v;if(akt&&h.ny&&RORELSE){k.classList.remove('hmal');void k.offsetWidth;h.ny=false;}k.classList.toggle('hmal',akt);}
function fbAktiva(){const nu=Date.now();return [...document.querySelectorAll('.fmk[data-hn]')].some(k=>{const t=Date.parse(k.dataset.start);
 const kl=fbKalla(k).l.kl;if(kl==='slut'||kl==='ej')return false;return nu>=t-10*6e4&&nu<=t+4*36e5;});}
document.addEventListener('toggle',e=>{const d=e.target;if(d&&d.classList&&d.classList.contains('fbstat')&&d.open)fbRita();},true);
setInterval(()=>{fbUpdRubrik();document.querySelectorAll('.fmk[data-hn]').forEach(k=>{fbRitaHand(k,k.dataset.start+k.dataset.hn);
 const d=k.querySelector('.fbstat[open]');if(d)fbUpd(d,fbKalla(k));});},1e3);
fbRita();
// Startelvorna så tidigt som källan har dem (2026-12-08, användarens önskemål): från 75 minuter före avspark frågar sidan
// Cloudflare-tjänsten (/fotboll/elvor/<liga>, ett anrop per liga och fem minuter i tjänsten) varannan minut tills båda
// elvorna finns, räknar "8 av 10 ordinarie" mot lagets ordinarie (data-ord, samma regel som startelva_live) och fyller i
// korten på Matcher och tipskorten på Dagens spel. Bara information: urvalet och sannolikheterna ändras inte.
const FBELVA_OSAKER=0.7;
function fbNamnNorm(t){return String(t||'').normalize('NFD').replace(/[^a-zA-Z ]/g,'').toLowerCase().split(' ').filter(Boolean).join(' ');}
function fbElvaLag(start,ord){const ute=(start||[]).length>=11;if(!ute)return {ute:false};
 const s=new Set(start.map(p=>fbNamnNorm(p[1])));if(!ord||!ord.length)return {ute:true,n:0};
 const saknas=ord.filter(n=>!s.has(fbNamnNorm(n)));return {ute:true,n:ord.length,k:ord.length-saknas.length,saknas};}
function fbElvaRad(k,e){const rad=k.querySelector('.fmelva');let ord={};try{ord=JSON.parse(k.dataset.ord||'{}')||{};}catch(x){}
 const namn=[...k.querySelectorAll('.fmln b')].map(b=>b.textContent.trim()),lag=[fbElvaLag((e.h||{}).start,ord.h),fbElvaLag((e.a||{}).start,ord.a)];
 const delar=[],saknas=[];let osaker=false;
 lag.forEach((x,i)=>{const n=namn[i]||'';if(!x.ute)delar.push(document.createTextNode(n+' inte ute än'));
  else if(!x.n)delar.push(document.createTextNode(n+' ute'));
  else{const sp=el('span',x.k/x.n<FBELVA_OSAKER?'osaker':'',n+' '+x.k+' av '+x.n+' ordinarie');if(x.k/x.n<FBELVA_OSAKER)osaker=true;delar.push(sp);
   if(x.saknas.length){const d=el('div');d.append(el('b','',n),document.createTextNode(' saknar '+x.saknas.slice(0,5).join(', ')));saknas.push(d);}}});
 const bygg=()=>{const f=document.createDocumentFragment();f.append(document.createTextNode('Startelva · '));
  delar.forEach((d,i)=>{if(i)f.append(document.createTextNode(' · '));f.append(d.cloneNode(true));});return f;};
 const fyll=r=>{if(!r)return;r.hidden=false;if(saknas.length){const det=el('details','elva'),sum=el('summary');sum.append(bygg());det.append(sum,...saknas.map(s=>s.cloneNode(true)));r.replaceChildren(det);}
  else r.replaceChildren(bygg());};
 fyll(rad);
 // tipskorten på Dagens spel med samma match (samma avspark inom tre timmar och samma hemmalag)
 const st=Date.parse(k.dataset.start),hn=fbJson(k.dataset.hn||'[]')||[];
 document.querySelectorAll('.tke[data-match][data-start]').forEach(r=>{const t=Date.parse(r.dataset.start),h=String(r.dataset.match).split(' - ')[0].trim();
  if(Math.abs(t-st)<3*36e5&&h&&sammaLag(h,hn)){fyll(r);r.classList.toggle('varn',osaker);
   // för många ordinarie saknas i laget spelet gäller: "Spela inte" direkt (plan avsnitt 69)
   const s=r.dataset.sida,ber=s==='home'?[lag[0]]:s==='away'?[lag[1]]:lag,kort=r.closest('.tk'),dom=kort&&kort.querySelector('.dom');
   if(r.dataset.stopp&&dom&&ber.some(x=>x.ute&&x.n&&x.k/x.n<FBELVA_OSAKER)){dom.textContent='Spela inte';dom.className='dom rod';
    kort.classList.remove('gron','gul','glod');kort.classList.add('rod');}}});}
async function fbElvorKoll(){if(!LIVEBAS||document.hidden)return;const nu=Date.now(),ligor=new Map();
 document.querySelectorAll('.fmk[data-hn][data-start][data-ord]').forEach(k=>{const st=Date.parse(k.dataset.start);
  if(k.dataset.elva==='1'||!(st-nu<=75*6e4&&nu-st<=15*6e4))return;const lid=FBLIG[k.dataset.liga];if(!lid)return;
  if(!ligor.has(lid))ligor.set(lid,[]);ligor.get(lid).push(k);});
 for(const [lid,kort] of ligor){let lista;try{lista=await hamtaJson(LIVEBAS+'/fotboll/elvor/'+lid);}catch(x){continue;}if(!Array.isArray(lista))continue;
  for(const k of kort){const m=lista.find(fbPassar(k,true))||lista.find(fbPassar(k));if(!m||!m.id)continue;const e=m.elva||{};
   const hut=((e.h||{}).start||[]).length>=11,aut=((e.a||{}).start||[]).length>=11;if(!hut&&!aut)continue;
   const gl=FB.det[m.id];FB.det[m.id]=gl?Object.assign({},gl,{elva:e,sys:m.sys}):Object.assign({},m,{sparad:new Date(nu-3e5).toISOString()});
   fbElvaRad(k,e);if(hut&&aut)k.dataset.elva='1';}}
 if(typeof fbRita==='function')fbRita();}
setTimeout(fbElvorKoll,5000);setInterval(fbElvorKoll,12e4);document.addEventListener('visibilitychange',()=>{if(!document.hidden)fbElvorKoll();});
kvRita();uppdateraKvall();setInterval(uppdateraKvall,1e4);setInterval(kvTick,1e3);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)uppdateraKvall();});
window.addEventListener('hashchange',()=>{if(location.hash==='#matcher')uppdateraKvall();});
ritaNedr();ritaAttLadda();
// @@LAGJS@@
window.addEventListener('hashchange',visaFlik);visaFlik();visaLiga();
}</script>"""


def _kassa_js() -> str:
    """Sidans skript med fotbollsmodellens fyllnadsord (för att känna igen lagnamn i livekällan)."""
    from .fotbollsmodell import _ORD
    from .lagmarken import NHL_FARG
    return (KASSA_JS.replace("@@ORD@@", json.dumps(sorted(_ORD))).replace("@@NHLF@@", json.dumps(NHL_FARG))
            .replace("@@NHLX@@", json.dumps(nhl_live_js()))
            .replace("@@FBL@@", json.dumps(_fbl_param())).replace("// @@LAGJS@@", LAGW.LAG_JS))


def _lagdata_js(udata: Path) -> str:
    """Fliken Lag: NHL-tabellen och fotbollens ligor med lag, inbäddade som JSON (2026-12-10)."""
    from . import lagsidor as LG
    try:
        d = dict(nhl=LG.nhl_data(udata), fotboll=LG.fotboll_data(udata))
    except Exception:
        d = dict(nhl=dict(lag=[], spel={}), fotboll=dict(ligor=[]))
    return json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _fbl_param() -> dict | None:
    """Vinstchans live i fotboll (plan avsnitt 58): modell och koefficienter, eller null om ingen klarade kravet."""
    from . import fotboll_live as FL
    p = FL.las_param(NHL_LIVE.parent / "fotboll_live.json")
    return None if p is None else dict(visas=p["visas"], b=p["b"], rho=p["rho"])


NHL_LIVE = Path(__file__).resolve().parents[1] / "data" / "nhl_live.json"


def nhl_live_js() -> dict | None:
    """Koefficienterna för xG, farlig chans och momentum till webbläsaren (data/nhl_live.json, scripts/nhl_live_modell.py).
    Saknas filen blir det null: då visas varken xG eller farliga chanser och momentum."""
    try:
        d = json.loads(NHL_LIVE.read_text(encoding="utf-8"))
        return dict(xg=dict(intercept=round(d["xg"]["intercept"], 5), w={k: round(v, 5) for k, v in d["xg"]["w"].items()}),
                    typer=d["typer"], avst=d["avst"], vink=d["vink"], farlig=d["farlig"],
                    momentum=dict(tau=d["momentum"]["tau"], w={k: round(v, 6) for k, v in d["momentum"]["w"].items()}))
    except (OSError, ValueError, KeyError):
        return None


LISTLANK = "https://eu-offering-api.kambicdn.com/offering/v2018/ubse/listView/ice_hockey/nhl.json?lang=sv_SE&market=SE"
MATCHLANK = ("https://eu-offering-api.kambicdn.com/offering/v2018/ubse/betoffer/event/{id}.json"
             "?lang=sv_SE&market=SE&includeParticipants=false")


VISA_MATCHER_H = 24   # det närmaste dygnets matcher visas i listan över matchlänkar

ULADDA_JS = """<script>
(function(){
  // listan över matchlänkar: visa det närmaste dygnets matcher utifrån klockan nu, inte när sidan byggdes
  function dagens() {
    var nu = Date.now();
    document.querySelectorAll('.urad.dagens[data-start]:not(.fdagens)').forEach(function(r) {
      var t = Date.parse(r.getAttribute('data-start'));
      r.hidden = !(t > nu && t <= nu + __TIMMAR__ * 3600e3);
    });
  }
  dagens(); setInterval(dagens, 60000);
  // varning när sidan inte uppdaterats på länge: pillret blir gult efter 10 timmar och rött efter ett dygn
  // (mellan förmiddagens analys och uppdateringen kl. 18:00 svensk tid går det upp till nio timmar utan någon körning)
  function farskhet() {
    document.querySelectorAll('[data-uppd]').forEach(function(p) {
      var t = Date.parse(p.getAttribute('data-uppd')), h = (Date.now() - t) / 3600e3, b = p.querySelector('b');
      if (!t || h <= 10 || !b) return;
      p.classList.remove('gron'); p.classList.add(h > 24 ? 'rod' : 'gul');
      var d = new Date(t);
      b.textContent = d.toLocaleDateString('sv-SE', {day: 'numeric', month: 'short', timeZone: 'Europe/Stockholm'}) + ' ' +
                      d.toLocaleTimeString('sv-SE', {hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Stockholm'});
    });
  }
  farskhet(); setInterval(farskhet, 600000);
  // en Unibet-hämtning som är mer än en halvtimme sen (GitHub startar ibland sent eller inte alls)
  function senHamtning() {
    var k = function(d) { return d.toLocaleTimeString('sv-SE', {hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Europe/Stockholm'}); };
    var n = k(new Date()).split(':'), nu = +n[0] * 60 + +n[1];
    document.querySelectorAll('.tssen').forEach(function(e) {
      var t = Date.parse(e.getAttribute('data-hamtad')), alder = (Date.now() - t) / 60000;
      var h = e.getAttribute('data-tider').split(',').map(Number).filter(function(x) { return nu >= x * 60 + 30; }).pop();
      var sen = h === undefined ? 0 : nu - h * 60;
      e.hidden = !(t && sen && alder > sen && alder < 2160);      // äldre än 36 h: hämtningen är avstängd
      if (e.hidden) return;
      e.textContent = 'Hämtningen kl. ' + h + (sen > 180 ? ' blev inte av' : ' är sen') + ' · oddsen är från ' +
                      (alder > nu ? 'i går ' : '') + k(new Date(t));
    });
  }
  senHamtning(); setInterval(senHamtning, 60000);
  // nästa körning räknas efter klockan nu, inte när sidan byggdes; sen = mer än en halvtimme efter tiden utan ny sida
  function nastaKorning() {
    var n = new Date().toLocaleTimeString('sv-SE', {hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Europe/Stockholm'}).split(':');
    var nu = +n[0] * 60 + +n[1], min = function(x) { var d = x.split(':'); return +d[0] * 60 + +d[1]; };
    document.querySelectorAll('.tsnasta').forEach(function(e) {
      var t = e.getAttribute('data-tider').split(','), upp = e.parentNode.querySelector('[data-uppd]');
      var forra = t.filter(function(x) { return min(x) < nu - 30; }).pop() || t[t.length - 1], sedan = (nu - min(forra) + 1440) % 1440;
      var alder = upp ? (Date.now() - Date.parse(upp.getAttribute('data-uppd'))) / 60000 : 0;
      var rad = e.closest('.ts'), hamt = rad && rad.querySelector('.tssen:not([hidden])');
      var sen = alder > sedan && !hamt, nasta = t.filter(function(x) { return min(x) > nu; })[0] || t[0];
      e.classList.toggle('gul', sen);
      e.textContent = sen ? 'körningen ' + forra + ' är sen' : 'nästa ' + nasta;
    });
  }
  nastaKorning(); setInterval(nastaKorning, 60000);
  var lag = new Set(__LAG__), mall = __LANK__, falt = document.getElementById('ulista'), ut = document.getElementById('ulokal');
  if (!falt || !ut) return;
  function hitta(x, fynd) {            // tål att formatet skiljer sig: letar upp alla matcher var de än ligger
    if (!x || typeof x !== 'object') return;
    if (x.homeName && x.awayName && x.id && x.start) fynd.push(x);
    for (var k in x) hitta(x[k], fynd);
  }
  function txt(s) { var d = document.createElement('span'); d.textContent = s; return d.innerHTML; }
  falt.addEventListener('change', function() {
    var f = falt.files && falt.files[0];
    if (!f) return;
    var r = new FileReader();
    r.onload = function() {
      var fynd = [], nu = Date.now(), sedda = {}, finns = {};    // finns: står redan i den sparade listan nedanför
      document.querySelectorAll('.urad.hdagens[data-id]').forEach(function(r) { finns[r.getAttribute('data-id')] = 1; });
      try { hitta(JSON.parse(String(r.result).replace(/^\uFEFF/, '')), fynd); } catch (e) { fynd = null; }
      if (!fynd) { ut.innerHTML = "<div class='uvarn'>Filen gick inte att läsa.</div>"; return; }
      var m = fynd.filter(function(e) {
        var t = Date.parse(e.start);
        if (sedda[e.id] || !lag.has(e.homeName) || !lag.has(e.awayName) || !(t > nu && t <= nu + 36 * 3600e3)) return false;
        return sedda[e.id] = true;
      }), inom = m.length;
      m = m.filter(function(e) { return !finns[String(parseInt(e.id, 10))]; })
        .sort(function(a, b) { return Date.parse(a.start) - Date.parse(b.start); });
      if (!m.length) { ut.innerHTML = inom ? '' : "<div class='uvarn'>Inga kommande NHL-matcher i filen.</div>"; return; }
      ut.innerHTML = m.map(function(e) {
        var kl = new Date(e.start).toLocaleTimeString('sv-SE', {hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Stockholm'});
        return "<div class='urad'><span class='kt'>" + txt(kl) + "</span><span class='um'>" + txt(e.homeName + ' - ' + e.awayName) +
               "</span><a class='knapp liten' target='_blank' rel='noopener' href='" + mall.replace('{id}', parseInt(e.id, 10)) +
               "'>Öppna</a></div>";
      }).join('');
      ut.querySelectorAll('a').forEach(function(a) { a.addEventListener('click', function() { a.textContent = '✓'; a.classList.add('klar'); }); });
    };
    r.readAsText(f);
  });
})();
</script>"""

# Fotbollens översikter hos Unibet, en per liga (plan avsnitt 38 F). Användaren öppnar och sparar dem själv.
_KAMBI = "https://eu-offering-api.kambicdn.com/offering/v2018/ubse/listView/football/{}.json?lang=sv_SE&market=SE"
FOTBOLLSLISTOR = (("Championship", _KAMBI.format("england/the_championship")), ("Ligue 1", _KAMBI.format("france/ligue_1")),
                  ("La Liga", _KAMBI.format("spain/la_liga")), ("Premier League", _KAMBI.format("england/premier_league")),
                  ("Bundesliga", _KAMBI.format("germany/bundesliga")))
VISA_FOTBOLL_H = 48   # så långt fram visas matchlänkarna för fotboll

ULADDA_FOTBOLL_JS = """<script>
(function(){
  function dagens() {
    var nu = Date.now();
    document.querySelectorAll('.urad.fdagens').forEach(function(r) {
      var t = Date.parse(r.getAttribute('data-start'));
      r.hidden = !(t > nu && t <= nu + __TIMMAR__ * 3600e3);
    });
  }
  dagens(); setInterval(dagens, 60000);
  var mall = __LANK__, falt = document.getElementById('ulistaf'), ut = document.getElementById('ulokalf');
  if (!falt || !ut) return;
  function hitta(x, fynd) {
    if (!x || typeof x !== 'object') return;
    if (x.homeName && x.awayName && x.id && x.start && String(x.sport || '').toUpperCase() === 'FOOTBALL') fynd.push(x);
    for (var k in x) hitta(x[k], fynd);
  }
  function txt(s) { var d = document.createElement('span'); d.textContent = s; return d.innerHTML; }
  var alla = {};
  function visa() {
    var finns = {};     // matcher som redan står i den sparade listan nedanför visas inte två gånger
    document.querySelectorAll('.urad.fdagens[data-id]').forEach(function(r) { finns[r.getAttribute('data-id')] = 1; });
    var nu = Date.now(), inom = Object.keys(alla).map(function(k) { return alla[k]; }).filter(function(e) {
      var t = Date.parse(e.start); return t > nu && t <= nu + __TIMMAR__ * 3600e3;
    }), m = inom.filter(function(e) { return !finns[String(parseInt(e.id, 10))]; })
      .sort(function(a, b) { return Date.parse(a.start) - Date.parse(b.start); });
    if (!m.length) { ut.innerHTML = inom.length ? '' : "<div class='uvarn'>Inga kommande fotbollsmatcher i filerna.</div>"; return; }
    ut.innerHTML = m.map(function(e) {
      var d = new Date(e.start), kl = d.toLocaleDateString('sv-SE', {weekday: 'short', timeZone: 'Europe/Stockholm'}) + ' ' +
              d.toLocaleTimeString('sv-SE', {hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Stockholm'});
      return "<div class='urad dagens'><span class='kt'>" + txt(kl) + "</span><span class='um'>" + txt(e.homeName + ' - ' + e.awayName) +
             "</span><a class='knapp liten' target='_blank' rel='noopener' href='" + mall.replace('{id}', parseInt(e.id, 10)) +
             "'>Öppna</a></div>";
    }).join('');
    ut.querySelectorAll('a').forEach(function(a) { a.addEventListener('click', function() { a.textContent = '✓'; a.classList.add('klar'); }); });
  }
  falt.addEventListener('change', function() {
    Array.prototype.forEach.call(falt.files || [], function(f) {
      var r = new FileReader();
      r.onload = function() {
        var fynd = [];
        try { hitta(JSON.parse(String(r.result).replace(/^\\uFEFF/, '')), fynd); } catch (e) { fynd = []; }
        fynd.forEach(function(e) { alla[e.id] = e; });
        visa();
      };
      r.readAsText(f);
    });
  });
})();
</script>"""


def _morgonrad(rader: list[dict], udata: Path, sport: str) -> str:
    """En rad överst: hur gårdagens tips gick och vad som finns att ladda upp i dag (användarens val, plan avsnitt 53)."""
    from . import kommande as K
    from .dashboard_matcher import STHLM
    igar = (pd.Timestamp.now(tz=STHLM) - pd.Timedelta(days=1)).date()
    def dag(t):   # NHL: nattens matcher (före kl. 10 UTC) hör till kvällen före, som speldagen i övrigt
        return (t.tz_convert("UTC") - pd.Timedelta(hours=10)).date() if sport == "hockey" else t.tz_convert(STHLM).date()
    gar = [r for r in rader if r["typ"] in ("singel", "kombo") and not r.get("dubbel") and r["tid"] is not None
           and dag(r["tid"]) == igar]
    klara = [r for r in gar if r["status"] in ("vann", "forlorade")]
    delar = []
    if klara:
        kr = sum(float(r["kr"] or 0) for r in klara)
        delar.append(f"I går: <b>{sum(r['status'] == 'vann' for r in klara)} av {len(klara)}</b> tips gick in "
                     f"<span class='{'pos' if kr > 0 else 'neg' if kr < 0 else ''}'>{_fmt_kr(kr)} kr</span>")
    elif gar:
        delar.append(f"I går: {len(gar)} tips, inte avgjorda än")
    d = K.las(udata)
    nu = pd.Timestamp.now(tz="UTC")
    if sport == "hockey":
        kvar = [m for m in d.get("nhl") or [] if not m["inne"] and (pd.Timestamp(m["start"]) - pd.Timedelta(hours=10)).date() == nu.date()]
    else:
        kvar = [m for v in (d.get("fotboll") or {}).values() for m in v
                if not m["inne"] and pd.Timestamp(m["start"]) <= nu + pd.Timedelta(hours=24)]
    kvar = [m for m in kvar if pd.Timestamp(m["start"]) > nu]
    if kvar:
        delar.append(f"I dag: <b>{len(kvar)}</b> {'match' if len(kvar) == 1 else 'matcher'} att ladda upp")
    elif d:
        delar.append("I dag: allt är uppladdat")
    return f"<div class='morgon'>{' · '.join(delar)}</div>" if delar else ""


AUTO_TIDER = {"nhl": "10, 12, 19 och 21", "fotboll": "9, 12, 17 och 19"}       # samma som scripts/unibet_hamta.py TIDER


def _auto_rad(udata: Path, sport: str = "nhl") -> str:
    """Raden om sportens automatiska hämtning (plan avsnitt 65). Tom innan den körts första gången."""
    omg = (_read_json(udata / "unibet_hamtning.json") or {}).get("omgangar") or []
    o = ([x for x in omg if sport in (x.get("sporter") or AUTO_TIDER)] or [{}])[-1]
    if not o.get("tid"):
        return ""
    if o.get("status") == "ok":
        return f"<p class='alauto'>Hämtas automatiskt kl. {AUTO_TIDER[sport]} · senast {E(_svensk(o['tid'], '%-d/%-m %H:%M'))}</p>"
    return f"<p class='alauto fel'>Hämtningen {E(_svensk(o['tid'], '%-d/%-m %H:%M'))} gick inte: ladda upp filerna själv</p>"


def _att_ladda_upp(udata: Path, sport: str) -> str:
    """Vilka matcher som finns att ladda upp det närmaste dygnet och vilka som redan är inne (plan avsnitt 50).

    Hockey: NHL. Fotboll: en rad per liga. Webbläsaren räknar bort matcher som har startat. Tomt om listan saknas.
    """
    from . import kommande as K
    d = K.las(udata)
    if not d:
        return ""
    from .dashboard_matcher import DAGAR
    from .livemodel import FULLNAME_TO_ABBR
    if sport == "hockey":      # en grupp per speldag: nattens matcher hör till kvällen före
        # NHL:s speldag byter kl. 10 UTC; webbläsaren skriver om rubriken till "ikväll"/"i morgon" efter sin klocka
        dag = lambda x: (pd.Timestamp(x).tz_convert("UTC") - pd.Timedelta(hours=10)).date()     # noqa: E731
        idag = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=10)).date()
        nhl = [m for m in d.get("nhl") or [] if K.pa_matchdagen(m["start"], "nhl")]

        def rubrik(dagen) -> str:
            if dagen == idag:
                return "NHL ikväll"
            if (dagen - idag).days == 1:
                return "NHL i morgon"
            return f"NHL {DAGAR[dagen.weekday()]} {dagen.day}/{dagen.month}"
        grupper = [(rubrik(dagen), [m for m in nhl if dag(m["start"]) == dagen], str(dagen))
                   for dagen in sorted({dag(m["start"]) for m in nhl})]
        mal = "unibet"
    else:
        grupper = [(namn, [m for m in (d.get("fotboll") or {}).get(kod) or [] if K.pa_matchdagen(m["start"], "fotboll")], "") for kod, (_, namn) in K.FOTBOLL.items()]
        mal = "fotbollsfiler"
    grupper = [g for g in grupper if g[1]]
    if not grupper:
        return ""
    if sport != "hockey":      # ligor med matcher kvar först; hockeyns speldagar i tidsordning
        grupper.sort(key=lambda g: (all(x["inne"] for x in g[1]), g[1][0]["start"]))

    def lag(namn: str) -> str:
        kort = FULLNAME_TO_ABBR.get(namn, namn) if sport == "hockey" else namn
        return f"<span class='allag'>{LM.marke(namn, 'liten')}<span class='aln'>{E(kort)}</span><span class='alk'>{E(LM.info(namn)['kod'])}</span></span>"
    # Matchlänkarna ur den sparade Unibet-översikten (förr en egen lista i uppladdningen; användaren 2026-12-12)
    unibet = (_read_json(udata / ("unibet_matcher.json" if sport == "hockey" else "unibet_fotboll_matcher.json")) or {}).get("matcher") or []
    lika = K.samma_nhl_lag if sport == "hockey" else K.samma_lag

    def lank(m: dict) -> str:
        t = _ts(m.get("start"))
        for u in unibet:
            try:
                ut, uid = _ts(u.get("start")), int(u["id"])
            except (ValueError, TypeError, KeyError):
                continue
            if (t is not None and ut is not None and abs((ut - t).total_seconds()) <= 3 * 3600
                    and lika(str(u.get("home", "")), m["home"]) and lika(str(u.get("away", "")), m["away"])):
                return MATCHLANK.format(id=uid)
        return ""

    def status(m: dict) -> str:
        if m["inne"]:
            return "<span class='alst'>Inne</span>"
        u = lank(m)
        if m.get("tidig"):     # filen saknade skottlinjerna: ladda upp matchen igen (2026-12-13)
            return (f"<a class='alst alopna' target='_blank' rel='noopener' href='{E(u)}' "
                    f"title='Filen saknade skott på mål'>Utan skott ↗</a>" if u
                    else "<span class='alst' title='Filen saknade skott på mål'>Utan skott</span>")
        return (f"<a class='alst alopna' target='_blank' rel='noopener' href='{E(u)}'>Öppna</a>" if u
                else "<span class='alst'>Saknas</span>")
    rader = []
    for namn, matcher, dagen in grupper:
        rad = "".join(
            f"<div class='alc{' klar' if m['inne'] else ''}' data-start='{E(m['start'])}'>"
            f"<span class='alt'>{E(_avspark(m['start']))}</span>"
            f"<span class='alpar'>{lag(m['home'])}<span class='alsep'>–</span>{lag(m['away'])}</span>"
            f"{status(m)}</div>" for m in matcher)
        rader.append(f"<details class='algrupp' open{f' data-dag={chr(39)}{dagen}{chr(39)}' if dagen else ''}>"
                     f"<summary class='algh'><span class='alliga'>{E(namn)}</span><span class='albar'><i></i></span>"
                     f"<span class='alant'></span><span class='alpil' aria-hidden='true'></span></summary>"
                     f"<div class='alm'>{rad}</div></details>")
    return (f"<section class='sektion attladda'><div class='al' data-sport='{sport}'><div class='alh'><b>Att ladda upp</b>"
            f"<span class='alsum'></span>"
            f"<button type='button' class='alknapp' data-tillmal='{mal}'>Ladda upp →</button></div>"
            f"{_auto_rad(udata, sport)}{''.join(rader)}</div></section>")


def _kommande(x) -> bool:
    """En match som har startat ska inte se ut som ett spel. Saknas starttiden (äldre filer) visas raden."""
    try:
        t = pd.Timestamp(x.get("start"))
        if pd.isna(t):
            return True
        return (t.tz_localize("UTC") if t.tzinfo is None else t) > pd.Timestamp.now(tz="UTC")
    except (ValueError, TypeError):
        return True


def _utan_gamla_tips(d: dict, falt: str, nu=None) -> dict:
    """Analysen utan tips och kombos om den gjordes före testperiodens start (de ligger bara i historiken)."""
    from . import pappersbok
    if not d or not pappersbok.fore_test(d.get(falt)) or pappersbok.fore_test(nu if nu is not None else pd.Timestamp.now(tz="UTC")):
        return d
    return dict(d, tips=[], kombos=[], tipskombos=[])


def _visade(tips: list, kombos: list) -> tuple[list, list]:
    """De singlar (högst 3) och kombos (högst 2) som visas, totalt och de bästa först: bara matcher som inte startat.

    Förut gällde taket per speldag, så fyra singlar kunde visas samtidigt (2026-12-20, användaren: "aldrig").
    """
    from .tips import basta      # högst 3 singlar och 2 kombos totalt, de bästa (användarens beslut 2026-12-20)
    return basta([x for x in tips if _kommande(x)], [c for c in kombos if c.get("ben") and all(_kommande(b) for b in c["ben"])])


def _avspark(start) -> str:
    """Starttid i svensk tid: "20:45" om matchen går idag, annars "tis 20:45". Tomt om tiden saknas."""
    from .dashboard_matcher import DAGAR, STHLM
    t = _ts(start)
    if t is None:
        return ""
    t = t.tz_convert(STHLM)
    return f"{t:%H:%M}" if t.date() == pd.Timestamp.now(tz=STHLM).date() else f"{DAGAR[t.weekday()]} {t:%H:%M}"


def _komma(text: str) -> str:
    """Svenskt decimalkomma i tal som 4.5 och 27.5 (odds visas som förut)."""
    return re.sub(r"(\d)\.(\d)", r"\1,\2", str(text))


def _kortnamn(namn: str) -> str:
    """"Janis Jérôme Moser" blir "J.J. Moser": förnamnen som initialer, efternamnet helt (2026-12-12, kortare rubrik)."""
    delar = [d for d in re.split(r"\s+", str(namn or "").strip()) if d]
    if len(delar) < 2:
        return " ".join(delar)
    return "".join(d[0] + "." for d in delar[:-1]) + " " + delar[-1]


def _spelarrubrik(val: str, deltagare=None) -> str:
    """Spelarspelens rubrik kort: "J.J. Moser 0 poäng", "N. Kucherov över 2,5 skott". Tom sträng om texten är okänd."""
    val = val.strip()
    m = re.fullmatch(r"(.+?) skott (Över|Under) (\d+(?:\.\d+)?)", val)
    if m:
        return f"{_kortnamn(deltagare or m.group(1))} {m.group(2).lower()} {m.group(3)} skott på mål"
    m = re.fullmatch(r"(.+?) Spelare som (?:gör|får|når) minst (\d+) (poäng|assist\w*|mål)\b.*?\b(Ja|Nej)", val)
    if m:
        namn, n, enhet, ja = _kortnamn(deltagare or m.group(1)), int(m.group(2)), m.group(3), m.group(4) == "Ja"
        enhet = "assist" if enhet.startswith("assist") else enhet
        if ja:
            return f"{namn} minst {n} {enhet}"
        return f"{namn} 0 {enhet}" if n == 1 else f"{namn} högst {n - 1} {enhet}"
    m = re.fullmatch(r"(.+?) minst 1 PP-poäng (Ja|Nej)", val)
    if m:
        return f"{_kortnamn(deltagare or m.group(1))} {'minst 1' if m.group(2) == 'Ja' else '0'} PP-poäng"
    return ""


def _rubrik(x: dict) -> str:
    """Spelets rubrik i klartext: "Minnesota Wild under 27,5 skott på mål" i stället för bara "Under 27.5" (plan avsnitt 53)."""
    val = str(x.get("val") or x.get("beskrivning") or "")
    fam = str(x.get("familj") or "")
    if fam in ("ml", "dnb_reg", "reg_1x2"):          # förut stod det bara "2" eller lagets namn (2027-01-02)
        lag = {"1": x.get("home"), "2": x.get("away")}.get(val.strip(), val)
        return "Oavgjort" if val.strip().upper() in ("X", "DRAW") else f"{lag or val} vinner" + (
            ", pengarna tillbaka vid oavgjort" if fam == "dnb_reg" else "")
    sp = _spelarrubrik(val, x.get("deltagare"))
    if sp:
        return _komma(sp)
    m = re.fullmatch(r"(Över|Under) (\d+(?:\.\d+)?)", val.strip())
    if m:
        marknad = re.sub(r"\s*[-–]\s*inklusive förlängning.*$", "", str(x.get("marknad") or ""), flags=re.I).strip()
        sida, linje = m.group(1).lower(), m.group(2)
        a = re.fullmatch(r"Antal (.+?) (?:av|för) (.+)", marknad)
        b = re.fullmatch(r"(?:Totalt )?[Aa]ntal (.+)", marknad)
        if a:
            val = f"{a.group(2)} {sida} {linje} {a.group(1)}"
        elif b:
            val = f"{m.group(1)} {linje} {b.group(1)} i matchen"
        elif marknad:
            val = f"{val} · {marknad}"
    return _komma(val)


def _nedr(start) -> str:
    """Nedräkning till avspark, som webbläsaren håller aktuell ("om 1 h 20 min"; gul den sista halvtimmen)."""
    t = _ts(start)
    return f" <span class='nedr' data-start='{E(t.isoformat())}'></span>" if t is not None else ""


MANAD_KORT = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]


def _bricktips(m) -> str:
    """Rutan som visas när pekaren står på en bricka (eller vid tryck): motståndarens logga och förkortning, hemma eller
    borta och datum (2026-12-09, användarens önskemål: se vilka lag spelet bommat mot). Tom sträng utan motståndare."""
    if not isinstance(m, (list, tuple)) or not m or not str(m[0] or "").strip():
        return ""
    namn = str(m[0]).strip()
    i = LM.info(namn)
    plats = {"h": "hemma", "b": "borta"}.get(str(m[1]) if len(m) > 1 else "", "")
    dag = ""
    try:
        t = pd.Timestamp(str(m[2])) if len(m) > 2 and m[2] else None
        dag = f"{t.day} {MANAD_KORT[t.month - 1]}" if t is not None else ""
    except (ValueError, TypeError):
        pass
    under = " · ".join(v for v in (plats, dag) if v)
    return (f"<em class='bt' role='tooltip'><span class='btm'>{LM.marke(namn)}<b>mot {E(i['kod'])}</b></span>"
            + (f"<small>{E(under)}</small>" if under else "") + "</em>")


def _brickrad(sen: list, mot: list, grans, over: bool) -> str:
    """Brickorna för en rad värden (nyast först in, äldst till vänster ut), med motståndarens ruta där den finns."""
    from .tips import _tal
    mot = list(mot or [])
    mot = mot + [None] * (len(sen) - len(mot))
    ut, par = [], list(zip(sen[:20], mot[:20]))
    for nr, (v, m) in enumerate(reversed(par)):
        try:
            ratt = float(v) > float(grans) if over else float(v) < float(grans)
        except (ValueError, TypeError):
            continue
        tip = _bricktips(m)
        kant = " v" if nr < 3 else " h" if nr >= len(par) - 3 else ""
        attr = f" tabindex='0' class='{'in' if ratt else 'ut'} harbt{kant}'" if tip else f" class='{'in' if ratt else 'ut'}'"
        ut.append(f"<i{attr}>{E(_tal(float(v)))}{tip}</i>")
    return "".join(ut)


def _brickor(x: dict) -> str:
    """De senaste matchernas värden som brickor, äldst till vänster: grön = gick in, röd = gick emot spelet.

    Med motståndare (fältet motst, samma ordning som senaste) får varje bricka en ruta med motståndarens logga och
    förkortning när pekaren står på den eller när man trycker på den (mobilen). Matchens total (senaste_lag) visas som
    två rader, en per lag med lagets märke först: matchens total i lagets senaste matcher (2026-12-09)."""
    sen, grans, over = x.get("senaste") or [], x.get("grans"), x.get("over")
    if grans is None or over is None:
        return ""
    aria = "' role='img' aria-label='De senaste matcherna, nyast till höger. Grön gick in, röd gick emot.'>"
    if sen:
        rad = _brickrad(sen, x.get("motst"), grans, over)
        return f"<div class='brickor{aria}{rad}</div>" if rad else ""
    lagen, mot = x.get("senaste_lag") or {}, x.get("motst_lag") or {}
    hemma, _, borta = str(x.get("match", "")).partition(" - ")
    rader = []
    for k, namn in (("h", hemma.strip()), ("a", borta.strip())):
        rad = _brickrad(list(lagen.get(k) or []), mot.get(k), grans, over)
        if rad:
            rader.append(f"<div class='brickor brlag{aria}<span class='brmk' title='{E(namn)}'>{LM.marke(namn, 'liten')}</span>{rad}</div>")
    return "".join(rader) if len(rader) == 2 else ""


def _gapstapel(x: dict) -> str:
    """Oddsets chans och modellens chans på samma stapel, så att gapet mellan dem syns (användarens val, plan avsnitt 47)."""
    try:
        o, m = float(x["oddschans"]), float(x["p"])
    except (KeyError, TypeError, ValueError):
        return ""
    if not (0 < o < 1 and 0 < m < 1):
        return ""
    lag, hog = min(o, m), max(o, m)
    pin = (x.get("pinnacle") or {}).get("p")
    pin_txt = f"<span>Pinnacle <b>{_p(float(pin), 0)}</b></span>" if pin is not None else ""
    return (f"<div class='gap'><div class='gapt'><span>Oddset <b>{_p(o, 0)}</b></span>{pin_txt}<span>Modellen <b>{_p(m, 0)}</b></span></div>"
            f"<div class='gaps' role='img' aria-label='Oddset {_p(o, 0)}, modellen {_p(m, 0)}'><i class='o' style='width:{lag:.1%}'></i>"
            f"<i class='m{'' if m >= o else ' under'}' style='left:{lag:.1%};width:{hog - lag:.1%}'></i></div></div>")


def _elvarad(elva: str) -> str:
    """Startelvans rad: vilka som brukar starta visas vid tryck (plan avsnitt 53)."""
    delar = []
    for d in str(elva).split(" · "):
        m = re.fullmatch(r"(.*?): startelvan inte ute än\. Brukar starta: (.+)", d)
        if m:
            namn = [n.strip() for n in m.group(2).split(",") if n.strip()]
            delar.append(f"<details class='elva'><summary>{E(m.group(1))}: startelvan inte ute än</summary>"
                         f"<div>Brukar starta: {E(', '.join(namn))}</div></details>")
        else:
            delar.append(f"<div>{E(d)}</div>")
    return "".join(delar)


def _tipskort(nr: int, x: dict, med_marknad: bool = False) -> str:
    """Ett singelkort, i samma upplägg som före 2026-12-30 (användaren: "massa krusiduller som vi inte hade innan"):
    bedömningen, värdet och oddset, spelet, matchen, oddsets och modellens chans, de senaste matcherna, lägsta odds och
    Unibets pris om det skiljer. Den sammanvägda chansen, som värdet räknas på, står under "Varför det här spelet"."""
    from .tips import i_ord, motivering, punkter, varfor
    ord_, bed = i_ord(x)
    elva = str(x.get("startelva") or "")
    if elva.startswith("Osäker"):
        bed = "Avvakta"                      # flera ordinarie saknas i startelvan
    if x.get("stopp"):
        bed = "Spela inte"                   # samma gräns, skarpare ord från januari (plan avsnitt 69)
    skal = varfor(x, bed, elva.startswith("Osäker"))
    rader_ = punkter(x, bed, elva.startswith("Osäker")) if (ord_ or skal) else []
    farg = {"Spela inte": "rod", "Avvakta": "rod", "Jämnt underlag": "gron"}.get(bed, "gul")
    stapel, brickor = _gapstapel(x), _brickor(x)
    mb = x.get("matchbild") or {}
    if mb.get("ph") is not None:       # matchbilden ur Unibets odds (plan avsnitt 51)
        hemma, _, borta = str(x.get("match", "")).partition(" - ")
        fav, pf = (hemma, mb["ph"]) if mb["ph"] >= mb["pa"] else (borta, mb["pa"])
        rader_.append(("Matchbild", f"{fav} vinner {_p(pf, 0)} enligt oddset, över 2,5 mål "
                                    f"{_p(float(mb['po']), 0)}. Modellen tar hänsyn till det."))
    if x.get("p_vagd"):       # hälften modellen, hälften Unibet utan marginal (plan avsnitt 68)
        rader_.append(("Sammanvägd", f"{_p(float(x['p_vagd']), 0)}, mitt emellan modellen och Unibets pris. Värdet räknas på den."))
    t, antal = int(x.get("traff") or 0), int(x.get("matcher") or 0)
    if stapel:        # de tre talen: oddset och modellen på stapeln, träffen vid brickorna
        traff = (f"<div class='sub tkm'>{t} av {antal} senaste gick in{' · nyast till höger' if brickor else ''}</div>" if antal else "")
        tal = (f"<div class='tksek'><div class='tkl'>Chans</div>{stapel}</div>"
               + (f"<div class='tksek'><div class='tkl'>Senaste matcherna</div>{brickor}{traff}</div>"
                  if brickor or traff else ""))
    else:
        tal = f"<div class='tksek'><div class='tkl'>Underlag</div>{brickor}<div class='sub tkm'>{E(motivering(x))}</div></div>"
    from .apifootball_ligor import har as api_har
    tke_attr = (f" data-start='{E(str(x.get('start') or ''))}' data-match='{E(str(x.get('match') or ''))}'"
                + (f" data-sida='{E(str(x.get('sida') or ''))}' data-stopp=1" if JAN.PA else "")
                if api_har(x.get("liga")) and x.get("start") else "")
    return (f"<article class='tk {farg}' data-start='{E(str(x.get('start') or ''))}'>"
            f"{_tkhuvud(bed, farg, _rubrik(x), x.get('odds', 0), _vardechip(_vardet(x)))}"
            f"{_kortmatch(x, nedr=False)}{tal}{_stoppdel(x)}"
            + (f"<div class='tke{' varn' if elva.startswith('Osäker') else ''}'{tke_attr}>{_elvarad(elva)}</div>" if elva
               else f"<div class='tke' hidden{tke_attr}></div>" if tke_attr else "")
            # en sak per rad med etikett (2026-12-08, användaren: "lite bättre struktur här")
            + (f"<details class='tkmer'><summary>Varför det här spelet</summary><dl class='tkdl'>"
               + "".join(f"<div><dt>{E(a)}</dt><dd>{E(b)}</dd></div>" for a, b in rader_)
               + "</dl></details>" if rader_ else "")
            + "</article>")


def _tkhuvud(etikett: str, farg: str, titel: str, odds, varde: str = "") -> str:
    """Tipskortets två första rader: bedömningen till vänster, värdet och oddset till höger, och spelet under dem."""
    return (f"<div class='tkh'><span class='dom {farg}'>{E(etikett)}</span><span class='tko'>{varde}"
            f"<span class='uodds'>{float(odds or 0):.2f}</span></span></div>" + (f"<b class='kspel'>{E(titel)}</b>" if titel else ""))


def _korthuvud(titel: str, odds) -> str:
    """Första raden på alla spelkort: spelet till vänster och oddset stort till höger."""
    return f"<div class='kh'><b class='kspel'>{E(titel)}</b><span class='uodds'>{float(odds or 0):.2f}</span></div>"


def _kortmatch(x: dict, klocka: bool = False, nedr: bool = True) -> str:
    """Andra raden: lagen och tiden. klocka: raden fylls med ställning och period i webbläsaren (kort under Pågår)."""
    tid = E(_avspark(x.get("start")))
    hoger = (f"<span class='pkklocka' data-tid='{tid}'>{tid}</span>" if klocka
             else f"<span class='tktid'>{tid}{_nedr(x.get('start')) if nedr else ''}</span>")
    return f"<div class='tkrad'>{LM.matchkod(str(x.get('match', '')), 'liten')}{hoger}</div>"


MEDMOT = {"vart": "Med oss", "mot": "Mot oss"}


def _unibet_nu(x: dict) -> dict:
    """Unibets pris vid senaste hämtningen mot tipset: lagsta (odds att ta), linje, odds, flyttad, lagt (under gränsen på
    samma linje), hall ("vart" = med oss, "mot") och tid. linje är None när inget väsentligt skiljer från tipset."""
    from .tips import FLYTT_ODDS, hall
    try:
        p = float(x.get("p") or 0)
        lagsta = float(x.get("lagsta_odds") or 0) or (1.05 / p if p > 0 else 0.0)
    except (TypeError, ValueError):
        lagsta = 0.0
    ut = dict(lagsta=lagsta, linje=None, odds=None, flyttad=False, lagt=False, hall="samma", tid="")
    nu = x.get("nu") or {}
    try:
        nl, no, linje, odds = float(nu["linje"]), float(nu["odds"]), float(x["linje"]), float(x["odds"])
    except (KeyError, TypeError, ValueError):
        return ut
    flyttad = abs(nl - linje) > 1e-9
    lagt = not flyttad and bool(lagsta) and round(no, 2) < round(lagsta, 2)
    if not flyttad and not lagt and abs(no - odds) < FLYTT_ODDS - 1e-9:      # några hundradelar säger inget
        return ut
    return dict(ut, linje=nl, odds=no, flyttad=flyttad, lagt=lagt, hall=hall(bool(x.get("over")), linje, odds, nl, no),
                tid=str(nu.get("tid") or ""))


def _stoppdel(x: dict) -> str:
    """Lägsta odds att ta på tipsets egen linje och, när Unibet flyttat linjen eller oddset, en rad under med den nya
    linjen, klockslaget den lästes och om rörelsen gick med eller mot oss. Kortet i övrigt gäller alltid linjen och
    oddset när tipset gavs (användaren 2026-12-30: "så visar vi alltid startlinan … går mot oss eller med oss så står
    det under"). Linjen skrivs alltid ut: ett nytt odds kan höra till en annan linje."""
    from .tips import _tal
    u = _unibet_nu(x)
    if not u["lagsta"]:
        return ""
    pa = f" på {_tal(float(x['linje']))}" if u["flyttad"] else ""       # gränsen gäller bara tipsets egen linje
    ta = f"<div class='tkta'>Ta inte under <b>{u['lagsta']:.2f}</b>{pa}</div>"
    if u["linje"] is None:
        return ta
    kl = f" {_svensk(u['tid'], '%H:%M')}" if u["tid"] else ""
    return (f"{ta}<div class='tkror'><span>Unibet{kl}: {'över' if x.get('over') else 'under'} {_tal(u['linje'])} till "
            f"<b>{u['odds']:.2f}</b>{' · för lågt nu' if u['lagt'] else ''}</span>"
            f"<b class='{u['hall']}'>{MEDMOT.get(u['hall'], '')}</b></div>")


def _chansstapel(etikett: str, p, o=None) -> str:
    """En stapel för chansen: modellens chans fylld, oddsets chans som streck (kombon: båda benen måste gå in)."""
    try:
        p = float(p)
    except (TypeError, ValueError):
        return ""
    if not 0 < p < 1:
        return ""
    streck = (f"<i class='ostreck' style='left:{float(o):.1%}' title='Oddsets chans {_p(float(o), 0)}'></i>"
              if o is not None and 0 < float(o) < 1 else "")
    return (f"<div class='kchans'><div class='tkl'>{E(etikett)}</div>"
            f"<div class='kbar' role='img' aria-label='Modellen {_p(p, 0)}'><i class='kfyll' style='width:{p:.1%}'></i>{streck}</div>"
            f"<div class='kleg'><span><i class='lp m'></i>Modellen <b>{_p(p, 0)}</b></span>"
            + (f"<span><i class='lp o'></i>Oddset <b>{_p(float(o), 0)}</b></span>" if streck else "") + "</div></div>")


def _forsta_start(ben: list) -> str:
    return min((str(b.get("start") or "") for b in ben if b.get("start")), default="")


def _kombokort(c: dict) -> str:
    """Kombon: benen under varandra med eget odds, sedan bedömningen, uträkningen och chansen att båda går in."""
    ben_l = list(c.get("ben", []))
    rutor = []
    for b in ben_l:
        t, antal = int(b.get("traff") or 0), int(b.get("matcher") or 0)
        tal = [f"<span>Modellen <b>{_p(float(b.get('p', 0)), 0)}</b></span>"]
        if b.get("oddschans"):
            tal.insert(0, f"<span>Oddset <b>{_p(float(b['oddschans']), 0)}</b></span>")
        if antal:
            tal.append(f"<span><b>{t} av {antal}</b> senaste</span>")
        rutor.append(f"<div class='kben'>{_korthuvud(_rubrik(b), b.get('odds', 0))}{_kortmatch(b, nedr=False)}"
                     f"<div class='kbtal'>{''.join(tal)}</div></div>")
    odds = float(c.get("odds", 0))
    rakning = " × ".join(f"{float(b.get('odds', 0)):.2f}" for b in ben_l)
    namn = f"Kombo · {len(ben_l)} spel"
    huvud = (_tkhuvud("Spela inte · startelvan", "rod", namn, odds, _vardechip(_vardet(c))) if c.get("stopp")
             else _tkhuvud(namn, "", "", odds, _vardechip(_vardet(c))))
    return (f"<article class='tk kombo{' rod' if c.get('stopp') else ''}' data-start='{E(_forsta_start(ben_l))}'>"
            f"{huvud}"
            f"<div class='kbena'>{''.join(rutor)}</div>"
            f"<div class='ksum'><div class='kratt'><span>{E(rakning)}</span><span>=</span><b>{odds:.2f}</b></div>"
            + _chansstapel("Chans att båda går in", c.get("p"), 1 / odds if odds > 1 else None)
            + "</div></article>")


# ------------------------------------------------------------------ pågår och avgjort (2026-12-06; bara visning)
def _skala(linje, fakt) -> float:
    """Stapelns maximum: gott om plats över linjen, och alltid plats för det faktiska antalet."""
    l = float(linje or 0)
    return max(l * 1.5, l + 3, float(fakt or 0) * 1.1, 1.0)


def _har_startat(start) -> bool:
    """Har matchen börjat? Okänd tid räknas som startad."""
    t = pd.to_datetime(str(start or ""), utc=True, errors="coerce")
    return pd.isna(t) or t <= pd.Timestamp.now(tz="UTC")


def _livedel(b: dict, liten: bool = False) -> str:
    """Räknaren mot linjen: antal, linje, stapel och en rad text. Webbläsaren uppdaterar den under matchen."""
    from .tips import _tal
    lv = b.get("live")
    linje, fakt = b.get("linje"), b.get("faktiskt")
    if linje is None and fakt is None and not lv:
        return ""
    mx = _skala(linje, fakt)
    data = f" data-live='{E(json.dumps(lv, ensure_ascii=False))}'" if lv else ""
    fyll = f"width:{min(1.0, float(fakt) / mx):.1%}" if fakt is not None else "width:0%"
    stl = (f"<i class='pklinje' style='left:{float(linje) / mx:.1%}'></i>" if linje is not None else "")
    lin = "" if linje is None else "linje " + _komma(_tal(float(linje)))
    enhet = b.get("enhet") or (lv or {}).get("enhet") or ""
    if enhet and (fakt is not None or lv):
        lin = enhet + (f" · {lin}" if lin else "")    # "13 hörnor · linje 10,5", ingen upprepad mening
    # utan livedata sägs det först när matchen har börjat; före start finns inget att säga
    utan = "" if lv or not _har_startat(b.get("start")) else "Ingen livedata · rättas efter matchen"
    return (f"<div class='pkl{' liten' if liten else ''}'{data} data-max='{mx:.2f}'>"
            f"<div class='pkrad'><span class='pktal'>{'' if fakt is None else E(_tal(fakt))}</span>"
            f"<span class='pklin'>{E(lin)}</span></div>"
            f"<div class='pkbar'><i class='pkfyll' style='{fyll}'></i>{stl}</div>"
            + (f"<div class='pktxt'>{utan}</div>" if b.get("status") == "oppen" else "")
            + "</div>")


PK_ETIKETT = {"vann": ("✓", "Gick in"), "forlorade": ("✕", "Gick inte in"), "ogiltigt": ("–", "Ogiltigt"),
              "oppen": ("", "Pågår")}


def _pk_etikett(status: str, start: str, sport: str) -> str:
    from .livelage import PAGAR_H
    tecken, text = PK_ETIKETT[status]
    t = _ts(start)
    if status == "oppen" and t is not None and pd.Timestamp.now(tz="UTC") > t + pd.Timedelta(hours=PAGAR_H[sport]):
        text = "Väntar på rättning"
    return f"<span class='pkst'><i class='pkikon'>{tecken}</i><span class='pkord'>{text}</span></span>"


def _kvspel(html_: str, poster: list[dict]) -> str:
    """Våra spel i matchen till fliken Momentum & Live bet (2026-12-07): samma kort som under Pågår, i en mall i
    matchkortet som webbläsaren klonar. En kombo visas i varje match där den har ett ben."""
    from .livemodel import FULLNAME_TO_ABBR

    def nyckel(match: str) -> tuple[str, str]:
        h, _, a = str(match).partition(" - ")
        return FULLNAME_TO_ABBR.get(h.strip(), h.strip()), FULLNAME_TO_ABBR.get(a.strip(), a.strip())
    sedda, per = set(), []
    for p in poster:
        if p["id"] in sedda:
            continue
        sedda.add(p["id"])
        for b in (p.get("ben") or [p]):
            per.append((nyckel(b.get("match", "")), _ts(b.get("start")), p, b))

    def infoga(m: re.Match) -> str:
        h, a, start = html.unescape(m.group(2)).split("|", 2)
        t = _ts(start)
        par, ids = [], set()
        for (kh, ka), ts, p, b in per:
            if (kh, ka) == (h, a) and t is not None and ts is not None and abs(ts - t) <= pd.Timedelta(hours=12) and p["id"] not in ids:
                ids.add(p["id"])
                par.append((p, b))
        return m.group(1) + _spelmall(par) + m.group(3) + _spelrader(par)
    return re.sub(r"(<article class='match mk' data-nhlmatch='([^']*)'[^>]*>)(.*?)<!--spel-->", infoga, html_, flags=re.S)


def _spelmall(par: list) -> str:
    return f"<template class='kvspel'>{''.join(_pkkort(p) for p, _ in par)}</template>" if par else ""


def _spelrader(par: list) -> str:
    """Våra spel i matchen, en rad var på matchkortet: läge, spelet och oddset (kombons ben märks)."""
    rader: dict = {}      # samma spel som singel och i kombo är en rad
    for p, b in par:
        st, titel = str(b.get("status") or p["status"]), str(b.get("titel") or p.get("titel") or "")
        typer = rader.setdefault((st, titel, f"{float(b.get('odds') or p['odds']):.2f}"), set())
        typer.add("kombo" if p.get("ben") and p["typ"] != "singel" else "singel")
    ut = ""
    for (st, titel, odds), typer in rader.items():
        kombo = "" if typer == {"singel"} else " · i kombo" if typer == {"kombo"} else " · även kombo"
        ut += (f"<div class='mkspel {E(st)}'><i class='pkikon'>{PK_ETIKETT.get(st, ('', ''))[0]}</i><b>{E(titel)}</b>"
               f"<span>{odds}{kombo}</span></div>")
    return ut


def _pkkort(p: dict, nu=None) -> str:
    """Ett spel vars match har börjat (webbläsaren uppdaterar det under matchen). Pågående: ett kort med antalet mot
    linjen. Avgjort: en rad med utfallet och kronorna som öppnas till samma innehåll (2026-12-30)."""
    st = p["status"]
    ben = p.get("ben") if p["typ"] != "singel" else None
    sist = max((str(b.get("start") or "") for b in (ben or [p])), default="") or str(p["forst"])
    attr = f"data-id='{E(p['id'])}' data-st='{st}' data-start='{E(p['forst'])}' data-sist='{E(sist)}' data-sport='{p['sport']}'"
    if st != "oppen":
        attr += f" data-bort='{_bort(p).isoformat()}' data-kr='{float(p.get('kr') or 0):g}'{' data-dubbel' if p.get('dubbel') else ''}"
    klass = f"pk{' kombo' if ben else ''} {st}{' vantar' if p.get('vantar') else ''}"
    titel = f"Kombo · {len(ben)} spel" if ben else str(p["titel"])
    if ben:
        inre = "".join(
            f"<div class='pkben {b['status']}' data-st='{b['status']}'><div class='kh pkbh'><i class='pkikon'>{PK_ETIKETT[b['status']][0]}</i>"
            f"<b class='kspel'>{E(b['titel'])}</b><span class='uodds'>{float(b['odds']):.2f}</span></div>"
            f"{_kortmatch(b, True)}{_livedel(b, True)}{_berdel(b, True)}</div>" for b in ben)
    else:
        inre = f"{_kortmatch(p, True)}{_livedel(p)}{_berdel(p)}"
    nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    slut = nu > (_ts(sist) or nu) + pd.Timedelta(hours=_pagar_h(p["sport"]))
    if st == "oppen" and not slut:
        return f"<article class='{klass}' {attr}>{_pk_etikett(st, sist, p['sport'])}{_korthuvud(titel, p['odds'])}{inre}</article>"
    kr = (f"<b class='pkkr {'pos' if p['kr'] > 0 else 'neg' if p['kr'] < 0 else ''}'>{_fmt_kr(p['kr'])} kr</b>"
          if p.get("kr") is not None else "<span></span>")
    return (f"<details class='{klass} pkrad1' {attr}><summary>{_pk_etikett(st, sist, p['sport'])}"
            f"<span class='pkmitt'><b class='kspel'>{E(titel)}</b><small>{E(_pk_under(p, ben))}</small></span>{kr}</summary>"
            f"<div class='pkinne'>{inre}</div></details>")


def _bort(p: dict) -> pd.Timestamp:
    """När ett rättat spel försvinner från Avgjort: 12 timmar efter att sista matchen är klar (användarens önskemål
    2026-12-30). Det ligger kvar i Historik. Webbläsaren gör samma sak (`rensaAvgjort`) mellan ombyggnaderna."""
    from .livelage import AVGJORT_H, MATCH_H
    t = [x for x in (_ts(b.get("start")) for b in (p.get("ben") or [p])) if x is not None] or [_ts(p["forst"])]
    return max(t) + pd.Timedelta(hours=MATCH_H[p.get("sport") or "hockey"] + AVGJORT_H)


def _pagar_h(sport: str) -> float:
    from .livelage import PAGAR_H
    return PAGAR_H[sport]


def _pk_under(p: dict, ben: list | None) -> str:
    """Raden under ett avgjort spel: utfallet och oddset, till exempel "7 hörnor · odds 1.67" eller "1 av 2 inne"."""
    from .tips import _tal
    odds = f"odds {float(p['odds']):.2f}"
    if p["status"] == "oppen":
        return f"Väntar på rättning · {odds}"
    if p["status"] == "ogiltigt":
        return f"Ogiltigt, insatsen tillbaka · {odds}"
    if ben:
        return f"{sum(b['status'] == 'vann' for b in ben)} av {len(ben)} inne · {odds}"
    fakt = p.get("faktiskt")
    return (f"{_komma(_tal(float(fakt)))} {p.get('enhet') or ''}".strip() + f" · {odds}") if fakt is not None else odds


def _berdel(b: dict, liten: bool = False) -> str:
    """Spelets berättelse efter matchen (2026-12-10): liten kurva mot linjen och en mening om hur det avgjordes."""
    from . import berattelse as BR
    ber = b.get("berattelse")
    if not ber or b.get("status") not in ("vann", "forlorade"):
        return ""
    txt = BR.text(ber, b.get("linje"), b.get("over"), b.get("enhet") or "")
    if not txt:
        return ""
    return (f"<div class='ber{' liten' if liten else ''}'>{BR.svg(ber, b.get('linje'), b.get('over'), b['status'] == 'vann')}"
            f"<div class='bertxt'>{E(txt)}</div></div>")


def _blockrub(titel: str, hoger: str = "", live: bool = False) -> str:
    """Rubriken för en huvuddel på Dagens spel: samma utseende överallt (2026-12-06, användaren: "otroligt enkelt")."""
    prick = "<i class='blkpuls'></i>" if live else ""
    return f"<div class='blkh'><h2 class='blkrub'>{prick}{E(titel)}</h2>{hoger}</div>"


def _senast_uppladdat(udata: Path, sport: str):
    """När matchfiler för sporten senast laddades upp (UTC), ur inkorg_status.json; None om det inte är känt."""
    st = _read_json(Path(udata) / "inkorg_status.json") or {}
    t = st.get(f"{sport}_tid")
    if not t and st.get("matchfiler" if sport == "hockey" else "fotbollsfiler"):
        t = st.get("tid")              # äldre statusfil utan tid per sport
    if not t and sport == "hockey":    # annars när NHL-filerna senast granskades
        t = (_read_json(Path(udata) / "senaste_matchdag.json") or {}).get("granskad")
    return _ts(t) if t else None


def _efter_uppladdning(poster: list[dict], udata: Path, sport: str) -> list[dict]:
    """Avgjort på Dagens spel töms när nya matchfiler laddas upp (användarens önskemål 2026-12-12): avgjorda tips vars
    match startade före senaste uppladdningen visas inte där längre (de finns kvar i Historik och Sammanfattning)."""
    t = _senast_uppladdat(udata, sport)
    if t is None:
        return poster
    return [p for p in poster if p["status"] == "oppen" or (_ts(p.get("forst")) is not None and _ts(p.get("forst")) >= t)]


def _pagar_html(poster: list[dict], kompakt: bool = False, delar: str = "bada", nu=None) -> str:
    """Pågår och Avgjort, var för sig, för tips vars match startat det senaste dygnet. Samma kort i båda delarna.

    delar: "pagar", "avgjort" eller "bada". kompakt (Sammanfattning): de pågående först och högst åtta sammanlagt.
    Tips vars match inte har börjat (vantar) läggs dolda under Pågår; webbläsaren visar dem vid nedsläpp
    (`visaStartade`), så att en match som börjar efter senaste bygget ändå får sitt kort (2026-12-09).
    """
    if not poster:
        return ""
    vantande = sorted((p for p in poster if p.get("vantar")), key=lambda p: p["forst"]) if delar != "avgjort" else []
    poster = [p for p in poster if not p.get("vantar")]
    if kompakt and delar == "avgjort":
        poster = [p for p in poster if p["status"] != "oppen"][:8] + [p for p in poster if p["status"] == "oppen"]
    elif kompakt:
        poster = sorted(poster, key=lambda p: p["status"] != "oppen")[:8]
    # spel vars match är slut men inte rättad står under Avgjort, märkta "Väntar på rättning" (2026-12-14, användarens val)
    _nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    def slut(p) -> bool:
        from .livelage import PAGAR_H
        t = [_ts(b.get("start")) for b in (p.get("ben") or [p])]
        t = [x for x in t if x is not None]
        return bool(t) and _nu > max(t) + pd.Timedelta(hours=PAGAR_H[p.get("sport") or "hockey"])
    oppna = [p for p in poster if p["status"] == "oppen" and not slut(p)] if delar != "avgjort" else []
    klara = [p for p in poster if p["status"] != "oppen" and _bort(p) > _nu or p["status"] == "oppen" and slut(p)] if delar != "pagar" else []
    if not oppna and not klara and not vantande:
        return ""
    bara = " data-bara='pagar'" if delar == "pagar" else ""
    tom = " hidden" if delar == "pagar" and not oppna else ""
    ut = f"<section class='pa blk{' kompakt' if kompakt else ''}'{bara}{tom}>"
    if oppna or vantande:
        ut += (f"<div class='padel' data-pagar{'' if oppna else ' hidden'}>"
               + _blockrub("Pågår nu", f"<span class='blkn'>{len(oppna)}</span>", live=True)
               + "<div class='pagrid'>" + "".join(_pkkort(p, _nu) for p in oppna + vantande) + "</div>"
               + ("<div class='blkmellan'></div>" if klara else "") + "</div>")
    if klara:
        vunna = sum(p["status"] == "vann" for p in klara)
        avg = [p for p in klara if p["status"] in ("vann", "forlorade") and not p.get("dubbel")]   # som du spelar (2026-12-19)
        vunna = sum(p["status"] == "vann" for p in avg)
        summa = sum(float(p.get("kr") or 0) for p in avg)
        krk = "pos" if summa > 0 else "neg" if summa < 0 else ""
        sm = (f"<span class='parsum'>{vunna} av {len(avg)} gick in · <b class='{krk}'>{_fmt_kr(summa)} kr</b></span>"
              if avg else "")
        ut += ("<div class='klardel'>" + _blockrub("Avgjort", sm) + "<div class='pklista'>"
               + "".join(_pkkort(p, _nu) for p in klara) + "</div></div>")
    return ut + "</section>"


def _listor_html(tips: list, kombos: list, med_marknad: bool = False) -> str:
    """Spel att ta: dagens singlar och kombos ur filerna (plan avsnitt 39–40) under en rubrik (2026-12-30)."""
    tips, kombos = _visade(tips, kombos)
    if not tips and not kombos:
        return ""
    ut = "<div class='tkdel'>" + _blockrub("Spel att ta", f"<span class='blkn'>{_antal_spel(len(tips), len(kombos))}</span>")
    # på datorn tre singlar och två kombos i bredd (användarens önskemål 2026-12-07); på mobilen under varandra
    if tips:
        ut += f"<div class='tkgrid t3 n{len(tips)}'>" + "".join(_tipskort(nr, x, med_marknad) for nr, x in enumerate(tips, 1)) + "</div>"
    if kombos:
        ut += f"<div class='tkgrid t2 n{len(kombos)}'>" + "".join(_kombokort(c) for c in kombos) + "</div>"
    return ut + "</div>"


def _antal_spel(singlar: int, kombos: int) -> str:
    """"2 singlar · 1 kombo" (antalSpel i KASSA_JS räknar om när en match börjar)."""
    return " · ".join(d for d in ((f"{singlar} {'singel' if singlar == 1 else 'singlar'}" if singlar else ""),
                                  (f"{kombos} {'kombo' if kombos == 1 else 'kombos'}" if kombos else "")) if d)


def _nasta_hamtning(sport: str) -> str:
    """Platsen där webbläsaren skriver "Nästa hämtning 09:00" (nastaHamtning)."""
    tider = ",".join(re.findall(r"[0-9]+", AUTO_TIDER["nhl" if sport == "hockey" else "fotboll"]))
    return f"<span class='nastahamt' data-tider='{tider}'></span>"


def _inga_spel(sport: str, dolt: bool = False) -> str:
    """Tomt läge på Dagens spel, i samma ruta som spelen: nästa hämtning räknas i webbläsaren (nastaHamtning)."""
    return (f"<div class='tkdel tomspel' data-sport='{sport}'{' hidden' if dolt else ''}>{_blockrub('Spel att ta')}"
            f"<p class='tomlage'>Inga nya spel än.{_nasta_hamtning(sport)}</p></div>")


def _uppladdare(repo: str) -> str:
    """Länken till GitHubs egen uppladdning i mappen inkorg/."""
    if not (repo and re.fullmatch(r"[\w.-]+/[\w.-]+", repo)):
        return "<span class='sub'>ladda upp i mappen inkorg</span>"
    return (f"<a class='knapp' target='_blank' rel='noopener' href='https://github.com/{E(repo)}/upload/main/inkorg'>"
            "Ladda upp</a>")


def _unibetrad(sport: str, ident: str, delar: list[str], saknas: int, al: str, inre: str) -> str:
    """Uppladdningen som en rad i båda sporterna: läget och nästa hämtning, med listan och stegen ett tryck bort.

    Filerna hämtas automatiskt (plan avsnitt 65), så stegen behövs bara när hämtningen inte fungerar (2026-12-30).
    """
    text = " · ".join(d.replace(" ", chr(160)) if i else d for i, d in enumerate(delar))
    kvar = (f"<span class='u1k'>{saknas} {'match' if saknas == 1 else 'matcher'} kvar{_nasta_hamtning(sport)}</span>") if saknas else ""
    return (f"<section class='sektion uett' id='{ident}'><details class='uladd ett'><summary><span class='u1'><i></i>Unibet</span>"
            f"<span class='u1t'>{text}{kvar}</span><span class='u1pil' aria-hidden='true'></span></summary>"
            f"<div class='u1inne'>{al}<div class='u1rub'>Ladda upp filer</div>{inre}</div></details></section>")


def _fotbollsfiler(udata: Path, al: str = "") -> dict:
    """Hörnor, kort, skott och skott på mål ur Unibet-filer som användaren själv laddar upp (plan avsnitt 38 F).

    Returnerar delarna var för sig: spel (dagens singlar och kombos, visas överst på sidan), uppladdning (stegen och
    matchlänkarna, hopfälld när dagens filer är inne), tips och kombos (det som visas) samt inne.
    """
    from . import fotbollsfiler as FF
    from .dashboard_matcher import _tid
    repo = ""
    try:
        repo = (udata / "repo.txt").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    ladda = _uppladdare(repo)
    mapp = udata / "odds_fotboll"
    from . import kommande as K
    klara = {f.stem for f in mapp.glob("20*/*.json")} if mapp.exists() else set()   # uppladdad (oavsett dag, 2026-12-19)
    nu, rader, forsta = pd.Timestamp.now(tz="UTC"), [], None
    for m in sorted((_read_json(udata / "unibet_fotboll_matcher.json") or {}).get("matcher", []), key=lambda x: str(x.get("start", ""))):
        try:
            start = pd.Timestamp(m.get("start"))
            start = start.tz_localize("UTC") if start.tzinfo is None else start
            mid = int(m["id"])
        except (ValueError, TypeError, KeyError):
            continue
        if start <= nu:
            continue
        if str(mid) not in klara and K.pa_matchdagen(m["start"], "fotboll") and (forsta is None or start < forsta):
            forsta = start                 # första matchen det närmaste dygnet som inte är uppladdad (för tidslinjen)
        # Den sparade listan visas inte längre här (användaren 2026-12-12): länkarna står i Att ladda upp.
    listor = "".join(f"<a class='knapp liten' target='_blank' rel='noopener' href='{E(u)}'>{E(n)}</a> " for n, u in FOTBOLLSLISTOR)
    steg = (f"<div class='usteg'><b>1</b><span>Öppna översikterna och spara filerna<span class='ulankar'>{listor}</span></span>"
            f"<span></span></div>"
            f"<div class='usteg'><b>2</b><span>Välj filerna du sparade</span><label class='knapp liten'>Välj"
            f"<input type='file' id='ulistaf' accept='.json,application/json' multiple hidden></label></div>"
            f"<div id='ulokalf'></div>"
            f"<div class='usteg'><b>3</b><span>Spara de matcher du vill och ladda upp alla filer på en gång</span>{ladda}</div>"
            + ULADDA_FOTBOLL_JS.replace("__LANK__", json.dumps(MATCHLANK)).replace("__TIMMAR__", str(VISA_FOTBOLL_H)))
    last, res, spel, tips, fkombos = _utan_gamla_tips(_read_json(udata / FF.RESULTAT) or {}, "tid"), "", "", [], []
    try:
        farsk = bool(last) and nu - pd.Timestamp(last.get("tid")) <= pd.Timedelta(hours=36)
    except (ValueError, TypeError):
        farsk = False
    gr_txt = ""          # när filerna senast granskades, i svensk tid (datum med om det inte är idag)
    if farsk and last.get("tid"):
        gr_txt = _svensk(last["tid"], "%H:%M")
        if _svensk(last["tid"], "%Y-%m-%d") != _svensk(nu, "%Y-%m-%d"):
            gr_txt = _svensk(last["tid"], "%d/%m %H:%M").lstrip("0")
    if farsk:
        tips, fkombos = last.get("tips") or [], last.get("kombos") or []
        from . import startelva_live      # startelvan som information bredvid singeln (plan avsnitt 44)
        elvor = startelva_live.las(udata)
        from .apifootball_ligor import har as api_har      # startelvan bara där apifootball ger oss ligan (2026-12-14)
        tips = [dict(x, startelva=startelva_live.text(elvor.get(x.get("id"))) or "Startelvan hämtas inom två timmar före avspark")
                if api_har(x.get("liga")) else x for x in tips]
        # för många ordinarie saknas: kortet säger "Spela inte" (plan avsnitt 69)
        tips = [dict(x, stopp=startelva_live.stopp(x, elvor)) for x in tips]
        fkombos = [dict(c, stopp=startelva_live.stopp(c, elvor)) for c in fkombos]
        tips, fkombos = _visade(tips, fkombos)
        lasta = bool(last.get("matcher"))      # annars är alla siffror noll och säger inget (2026-12-21)
        res = "" if not lasta else (f"<div class='ures'>" + (f"<span class='pill ugransk'><i></i>Granskade <b>{E(gr_txt)}</b></span>" if gr_txt else "")
               + f"<span class='pill gron'><i></i><b>{len(last.get('matcher') or [])}</b> matcher lästa</span>"
               f"<span class='pill'><i></i><b>{int(last.get('granskade', 0))}</b> spel granskade</span>"
               f"<span class='pill {'gron' if tips else ''}'><i></i><b>{len(tips)}</b> singlar</span>"
               f"<span class='pill {'gron' if fkombos else ''}'><i></i><b>{len(fkombos)}</b> kombos</span></div>")
        spel = _listor_html(tips, fkombos)
        if not tips and lasta:
            res += "<div class='sub' style='margin-top:8px'>Inget speltips i filerna.</div>"
        varn = [str(x) for x in (last.get("avvisade") or [])[:6]]
        if last.get("matcher") and not int(last.get("granskade", 0)):   # namnen på Unibets marknader stämmer inte med läsaren
            varn.append("Inga marknader kändes igen i filerna. Säg till, så rättas läsaren.")
        if varn:
            res += "<div class='uvarn'>" + "<br>".join(E(v) for v in varn) + "</div>"
    inne = farsk and any(_kommande(m) for m in (last.get("matcher") or []) if isinstance(m, dict))   # en analyserad match återstår
    n_m, delar = len(last.get("matcher") or []) if farsk else 0, []
    if n_m:
        delar = [f"{n_m} {'match' if n_m == 1 else 'matcher'} granskade" + (f" {E(gr_txt)}" if gr_txt else ""), f"{len(tips)} tips"]
        if fkombos:
            delar.append(f"{len(fkombos)} {'kombo' if len(fkombos) == 1 else 'kombos'}")
    uppladdning = _unibetrad("fotboll", "fotbollsfiler", delar, _fotboll_saknas(udata), al, f"{steg}{''.join(rader)}{res}")
    spel = f"<section class='sektion filspel'>{spel}</section>" if spel else ""
    return dict(spel=spel, uppladdning=uppladdning, tips=tips, kombos=fkombos, inne=inne, forsta_oanalyserad=forsta,
                matcher=(last.get("matcher") or []) if farsk else [])


def _fotbollsfiler_sektion(udata: Path) -> str:
    """Dagens singlar och kombos följda av uppladdningen, som en del (används fristående och i tester)."""
    d = _fotbollsfiler(udata)
    return d["spel"] + d["uppladdning"]


def _fotboll_saknas(udata: Path) -> int:
    """Antal av dagens fotbollsmatcher (svensk tid) som inte har startat och saknar fil."""
    from . import kommande as K
    nu = pd.Timestamp.now(tz="UTC")
    n = 0
    for matcher in (K.las(udata).get("fotboll") or {}).values():
        for m in matcher or []:
            try:
                t = pd.Timestamp(m["start"])
                t = t.tz_localize("UTC") if t.tzinfo is None else t
            except (KeyError, ValueError, TypeError):
                continue
            if not m.get("inne") and nu < t and K.pa_matchdagen(m["start"], "fotboll"):
                n += 1
    return n


def _nhl_saknas_ikvall(udata: Path) -> int:
    """Antal av kvällens NHL-matcher (speldagen byter kl. 10 UTC) som inte har startat och saknar uppladdad fil."""
    from . import kommande as K
    nu = pd.Timestamp.now(tz="UTC")
    dag = (nu - pd.Timedelta(hours=10)).date()
    n = 0
    for m in K.las(udata).get("nhl") or []:
        try:
            t = pd.Timestamp(m["start"])
            t = t.tz_localize("UTC") if t.tzinfo is None else t
        except (KeyError, ValueError, TypeError):
            continue
        if not m.get("inne") and t > nu and (t.tz_convert("UTC") - pd.Timedelta(hours=10)).date() == dag:
            n += 1
    return n


def _hockeyfiler(udata: Path, idag: str, al: str = "") -> dict:
    """Hela marknaden från Unibet-filer som användaren själv laddar upp i inkorg/ (plan avsnitt 18).

    Returnerar delarna var för sig, som _fotbollsfiler: spel, uppladdning, tips, kombos och inne. När alla kvällens filer
    är inne blir uppladdningen en enda rad, "Unibet · 4 matcher granskade 14:59 · 0 tips", och listan Att ladda upp (al)
    ligger bakom den (ihop = True; användarens val 2026-12-07).
    """
    from .dashboard_matcher import _tid
    repo = ""
    try:
        repo = (udata / "repo.txt").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    ladda = _uppladdare(repo)
    # Översikten innehåller flera dagars matcher. Alla kommande sparas, och sidan visar det närmaste dygnets:
    # länkarna finns då varje dag utan att översikten behöver laddas upp på nytt. Startade matcher visas aldrig.
    lista = _read_json(udata / "unibet_matcher.json") or {}
    oddsmapp = udata / "odds"
    klara = {f.stem for f in oddsmapp.glob("20*/*.json")} if oddsmapp.exists() else set()
    rader = []
    nu = pd.Timestamp.now(tz="UTC")
    # Den sparade listan visas inte längre här (användaren 2026-12-12): länkarna står i Att ladda upp.
    status = _read_json(udata / "inkorg_status.json") or {}
    if str(status.get("datum") or "") >= idag and status.get("avvisade"):
        rader.append("<div class='uvarn'>" + "<br>".join(E(str(x)) for x in status["avvisade"][:6]) + "</div>")
    # Snabbflödet (plan avsnitt 29, punkt d): översiktsfilen läses i webbläsaren, så matchlänkarna visas direkt
    # och alla filer kan laddas upp på en gång. Inget hämtas automatiskt; användaren öppnar och sparar varje fil själv.
    from .avgorande import FULLNAME_TO_ABBR
    steg = (f"<div class='usteg'><b>1</b><span>Öppna översikten och spara filen</span>"
            f"<a class='knapp liten' target='_blank' rel='noopener' href='{E(LISTLANK)}'>Öppna</a></div>"
            f"<div class='usteg'><b>2</b><span>Välj filen du sparade</span><label class='knapp liten'>Välj"
            f"<input type='file' id='ulista' accept='.json,application/json' hidden></label></div>"
            f"<div id='ulokal'></div>"
            f"<div class='usteg'><b>3</b><span>Spara varje match och ladda upp alla filer på en gång</span>{ladda}</div>"
            + ULADDA_JS.replace("__LAG__", json.dumps(sorted(FULLNAME_TO_ABBR), ensure_ascii=False))
                       .replace("__LANK__", json.dumps(MATCHLANK)).replace("__TIMMAR__", str(VISA_MATCHER_H)))
    last = _utan_gamla_tips(_read_json(udata / "senaste_matchdag.json") or {}, "granskad")
    res, spel, tipsen, tkombos = "", "", [], []
    inne = str(last.get("datum") or "") >= idag and bool(last.get("antal_filer"))
    # när oddsfilerna senast granskades (fältet granskad, annars inkorgens senaste körning), i svensk tid
    granskad = last.get("granskad") or (status.get("tid") if str(status.get("datum") or "") >= idag else "")
    gr_txt = _svensk(granskad, "%H:%M") if granskad else ""
    if gr_txt and _svensk(granskad, "%Y-%m-%d") != _svensk(pd.Timestamp.now(tz="UTC"), "%Y-%m-%d"):
        gr_txt = _svensk(granskad, "%d/%m %H:%M").lstrip("0")
    if inne:
        fel = last.get("felodds") or []
        tipsen, tkombos = _visade(last.get("tips") or [], last.get("tipskombos") or [])
        from . import pinnacle_spelare as PS      # Pinnacles chans på spelartipsen (bara visning, 2026-12-19)
        tipsen = [dict(x, pinnacle=PS.for_tips(udata, x)) if x.get("familj") in PS.FAMILJ else x for x in tipsen]
        # en sammanfattning i raden i stället för sex brickor (användaren 2026-12-07: samma siffror stod tre gånger)
        res = ""
        rader_fel = ""
        # felodds vars match har startat visas inte (2026-12-14, användarens val); webbläsaren döljer dem vid start
        nu_ = pd.Timestamp.now(tz="UTC")

        def startar(*xs) -> pd.Timestamp | None:
            t = [_ts(x.get("start")) for x in xs]
            t = [x for x in t if x is not None]
            return min(t) if t else None

        def ostartad(t) -> bool:
            return t is None or t > nu_

        def dstart(t) -> str:
            return f" data-felstart='{E(t.isoformat())}'" if t is not None else ""
        fel = [x for x in fel if ostartad(startar(x))]
        for x in fel[:6]:
            rader_fel += (f"<div class='ufel'{dstart(startar(x))}><div><b>{E(str(x.get('val', '')))}</b><div class='sub'>"
                          f"{E(str(x.get('match', '')))} · {E(str(x.get('marknad', '')))}</div></div>"
                          f"<div class='uodds'>{float(x.get('odds', 0)):.2f}</div>"
                          f"<div class='pvalue'>{_p(float(x.get('ev', 0)), 0, True)}</div></div>")
        for c in [c for c in (last.get("kombos") or []) if ostartad(startar(*(c.get("ben") or [])))][:3]:
            ben = " + ".join(f"{E(str(b.get('val', '')))} ({float(b.get('odds', 0)):.2f})" for b in c.get("ben", []))
            rader_fel += (f"<div class='ufel'{dstart(startar(*(c.get('ben') or [])))}><div><b>Kombo</b><div class='sub'>{ben}</div></div>"
                          f"<div class='uodds'>{float(c.get('odds', 0)):.2f}</div>"
                          f"<div class='pvalue'>{_p(float(c.get('ev', 0)), 0, True)}</div></div>")
        if rader_fel:
            spel += f"<div class='ufelblk'><div class='urub'>Felodds i filerna</div><div class='panel'>{rader_fel}</div></div>"
        spel += _listor_html(tipsen, tkombos, med_marknad=True)
    mp = _read_json(udata / "unibet_marknad.json") or {}
    if str(mp.get("datum") or "") >= idag:   # vinnare, totalmål och handikapp mot Pinnacle (plan avsnitt 24)
        res += (f"<div class='umot'><div class='dtitel'>Mot Pinnacle: vinnare, totalmål och handikapp</div>"
                f"<div class='ures'><span class='pill'><i></i><b>{int(mp.get('jamforda', 0))}</b> utfall jämförda</span>"
                f"<span class='pill {'gron' if mp.get('fynd') else ''}'><i></i><b>{int(mp.get('fynd', 0))}</b> fynd</span></div></div>")
        rader_p = ""
        for x in [x for x in (mp.get("rader") or []) if x.get("godkand")][:6]:   # bara fynd listas (plan avsnitt 39 A)
            rader_p += (f"<div class='ufel'><div><b>{E(str(x.get('val', '')))}</b><div class='sub'>{E(str(x.get('match', '')))}"
                        f" · rättvist {float(x.get('rattvist', 0)):.2f}</div></div><div class='uodds'>"
                        f"{float(x.get('odds', 0)):.2f}</div><div class='pvalue'>{_p(float(x.get('ev', 0)), 1, True)}</div></div>")
        if rader_p:
            spel += f"<div class='urub'>Fynd mot Pinnacle</div><div class='panel'>{rader_p}</div>"
    delar = []
    if inne:
        n_fel, n_m = len(last.get("felodds") or []), last.get("antal_filer")
        delar = [f"{n_m} {'match' if n_m == 1 else 'matcher'} granskade" + (f" {E(gr_txt)}" if gr_txt else ""), f"{len(tipsen)} tips"]
        if tkombos:
            delar.append(f"{len(tkombos)} {'kombo' if len(tkombos) == 1 else 'kombos'}")
        if n_fel:
            delar.append(f"{n_fel} felodds")
    uppladdning = _unibetrad("hockey", "unibet", delar, _nhl_saknas_ikvall(udata), al, f"{steg}{''.join(rader)}{res}")
    spel = f"<section class='sektion filspel'>{spel}</section>" if spel else ""
    return dict(spel=spel, uppladdning=uppladdning, tips=tipsen, kombos=tkombos, inne=inne)


def _unibet_sektion(udata: Path, idag: str) -> str:
    """Dagens singlar och kombos följda av uppladdningen, som en del (används fristående och i tester)."""
    d = _hockeyfiler(udata, idag)
    return d["spel"] + d["uppladdning"]


MAL_BEN = 300   # förregistrerat: minst så många ben innan något sägs om metoden (plan avsnitt 11)


def _slar_vi_marknaden(clv: pd.DataFrame) -> str:
    """En enda tydlig mätare: slår spelen slutpriset (CLV), och hur långt har mätningen kommit?"""
    n = 0 if clv is None or clv.empty else len(clv)
    if n == 0:
        return ""          # rutan visas först när det finns något att mäta (användarens val 2026-11-30)
    else:
        from .evaluate import bootstrap_ci
        m, lo, hi = bootstrap_ci(clv["clv"].to_numpy())
        tal = f"{_p(m, 1, True)}"
        under = f"Troligt intervall {_p(lo, 1, True)} till {_p(hi, 1, True)}" if n >= 10 else "För få ben för att ge ett intervall"
        if n < MAL_BEN:
            dom, farg = "För tidigt att säga", "gul"
        elif lo > 0:
            dom, farg = "Spelen slår slutpriset", "gron"
        else:
            dom, farg = "Ingen fördel visad", "rod"
    return (f"<section class='sektion'><div class='sekhuvud'><h2>Slår vi marknaden?</h2></div><div class='panel slar'>"
            f"<div><span class='pill {farg}'><i></i><b>{E(dom)}</b></span><div class='storsiffra' style='margin-top:10px'>"
            f"{tal}</div><div class='sub'>{E(under)}</div></div><div><div class='plabel'>Mätta ben: {n} av {MAL_BEN}</div>"
            f"{_mater(n / MAL_BEN)}</div></div></section>")


def _varde_under_dygnet(udata: Path, dagar: int = 14) -> str:
    """Hur många godkända ben skanningarna hittat per klockslag (svensk tid) de senaste dagarna."""
    dbp = udata / "felodds.db"
    if not dbp.exists():
        return ""
    from datetime import timedelta, timezone
    from zoneinfo import ZoneInfo
    from . import databas as DB
    from . import grafer as G
    con = DB.connect(dbp)
    try:
        d = DB.skanningar(con, (datetime.now(timezone.utc) - timedelta(days=dagar)).isoformat())
    finally:
        con.close()
    d = _fran_perioden(d)
    if d.empty:
        return ""
    from .fynd import inom_odds
    antal_hamtningar = d["hamtad"].nunique()
    d = d[[inom_odds(float(o)) is not None for o in d["odds"]]]     # bara användarens odds: höga odds ger mest brus
    if d.empty:
        return ""
    t = pd.to_datetime(d["hamtad"], utc=True).dt.tz_convert(ZoneInfo("Europe/Stockholm")).dt.floor("15min")
    d = d.assign(tid=t.dt.strftime("%H:%M"))
    per = d.groupby("tid").agg(godk=("godkand", "sum"), n=("hamtad", "nunique"), basta=("ev", "max")).sort_index()
    if not per["godk"].sum():     # inga godkända ben än: tabellen vore bara nollor
        return ""
    per["snitt"] = per["godk"] / per["n"]
    top = max(float(per["snitt"].max()), 1.0)
    rader = []
    for tid, r in per.iterrows():
        farg = "var(--good)" if r.basta >= 0.03 else "var(--warning)" if r.basta >= 0 else "var(--neg)"
        rader.append(f"<div class='drad'><span class='dt'>{E(tid)}</span><span class='db'><i style='width:"
                     f"{r.snitt / top * 100:.0f}%'></i></span><span class='dn'>{r.snitt:.1f} ben</span>"
                     f"<span class='de' style='color:{farg}'>{_p(r.basta, 1, True)}</span></div>")
    return _sektion("dygnet", "Värde under dygnet", f"Senaste {dagar} dagarna · {antal_hamtningar} hämtningar · odds 1,20–2,29",
                    "<div class='panel dygn'><div class='drad dh'><span>Tid</span><span>Godkända ben per hämtning</span>"
                    "<span></span><span>Bästa EV</span></div>" + "".join(rader) + "</div>")


SPORTVALJARE = ("<div class='sport'><button type='button' class='sportknapp' aria-haspopup='true' aria-expanded='false'>"
                "<span class='sportikon'>🏒</span><span class='sportnamn'>Hockey</span><span class='pil'>▾</span></button>"
                "<div class='sportmeny' hidden><button type='button' data-sport='hockey'>🏒 Hockey</button>"
                "<button type='button' data-sport='fotboll'>⚽ Fotboll</button>"
                "<button type='button' data-sport='sammanfattning'>📊 Sammanfattning</button></div></div>")

BARA_BH = "klarar inte korrigeringen för multipla tester"     # skälet när allt utom BH är uppfyllt (dagens.compare)


def _las_skanningar(dbp: Path, dagar: int = 21) -> pd.DataFrame:
    if not dbp.exists():
        return pd.DataFrame()
    from datetime import timedelta
    from . import databas as DB
    con = DB.connect(dbp)
    try:
        return DB.skanningar(con, (datetime.now(timezone.utc) - timedelta(days=dagar)).isoformat())
    finally:
        con.close()


def _just_nu_html(*skanningar: pd.DataFrame) -> str:
    """Utfall som klarar kraven vid den senaste hämtningen (plan avsnitt 23). Tomt om inget finns.

    Varje databas (NHL, SHL/Liiga, fotboll) har sina egna hämtningar: "senaste hämtningen" räknas per databas.
    """
    from zoneinfo import ZoneInfo
    from .dagens import MIN_CHANS, STARKT_EV
    from .fynd import inom_odds, just_nu, lagsta_odds, pappersinsats
    delar = [x for x in (just_nu(sk) for sk in skanningar if sk is not None and not sk.empty) if not x.empty]
    if not delar:
        return ""
    d = pd.concat(delar, ignore_index=True).sort_values(["godkand", "ev"], ascending=False)
    rader = []
    for r in d.head(10).itertuples():
        try:
            t = pd.Timestamp(r.hamtad).tz_convert(ZoneInfo("Europe/Stockholm")).strftime("%H:%M")
        except (ValueError, TypeError):
            t = ""
        strikt = bool(r.godkand)
        stark = " · starkt" if float(r.ev) >= STARKT_EV else ""
        if float(r.p_fair) >= MIN_CHANS and inom_odds(float(r.odds)) == "singel":
            stark = f" · <b class='pos'>speltips</b> · chans {_p(float(r.p_fair), 0)}" + stark
        rader.append(f"<div class='ufel'><div><b>{E(str(r.val))}</b><div class='sub'>{E(str(r.match))} · "
                     f"{E(_bolag(r.bolag))} · hittat {E(t)} · {'fynd' if strikt else 'möjligt fynd'}{stark}"
                     f"{' · bara i dubbel' if inom_odds(float(r.odds)) == 'dubbel' else ''} · värde ned till "
                     f"{lagsta_odds(float(r.p_fair)):.2f} · pappersinsats {pappersinsats(strikt, float(r.ev))} kr</div></div>"
                     f"<div class='uodds'>{float(r.odds):.2f}</div>"
                     f"<div class='pvalue{'' if strikt else ' svag'}'>{_p(float(r.ev), 0, True)}</div></div>")
    return ("<section class='sektion justnu'><div class='sekhuvud'><h2><span class='puls'></span>Just nu</h2>"
            "<p class='sub'><b class='pos'>Grönt</b> = fynd, <b style='color:var(--warning)'>gult</b> = möjligt fynd. "
            "Kolla oddset hos bolaget innan du spelar.</p></div>"
            f"<div class='panel'>{''.join(rader)}</div></section>")


def _fynd_sektion(sk: pd.DataFrame, titel: str = "Höll fynden?") -> str:
    """Mätning av fynden: oddset när utfallet först klarade kraven mot priset vid sista hämtningen före start."""
    from .fynd import clv_fynd

    from .fynd import inom_odds

    def panel(kolumn, rubrik):
        f = clv_fynd(sk, kolumn)
        if not f.empty:   # bara användarens odds (avsnitt 36); höga odds ger mest brus och spelas inte
            f = f[[inom_odds(float(o)) is not None for o in f["odds"]]]
        return _slar_vi_marknaden(f[["clv"]] if not f.empty else f).replace("Slår vi marknaden?", rubrik, 1).replace(
            "Mätta ben", "Mätta", 1).replace("Första spelen mäts mot slutpriset före matchstart.",
                                            "Mäts mot priset vid sista hämtningen före matchstart.", 1)
    return (panel("godkand", titel) + panel("mojlig", "Höll de möjliga fynden?")
            + panel("stoppad", "Stoppade av modellen: hade de hållit?"))


def _provperiod_html(udata: Path, databaser=("felodds.db", "fotboll.db"), sport: str | None = None, fyndbok: bool = False,
                     period: str | None = None) -> str:
    """Provperiodens fyndbok (plan avsnitt 30): 100 kr papperspengar på varje fynd och möjligt fynd.

    sport "hockey" eller "fotboll" visar bara den sportens böcker (Statistik per sport, 2026-12-06); None visar alla."""
    from . import databas as DB
    from . import pappersbok
    if sport is not None:
        databaser = ("felodds.db",) if sport == "hockey" else ("fotboll.db",)
    delar = []
    for namn in databaser:
        if (udata / namn).exists():
            con = DB.connect(udata / namn)
            try:
                delar.append(pappersbok.provperiodens_rader(con, period or pappersbok.AKTIV))
            finally:
                con.close()
    d = pd.concat([x for x in delar if not x.empty], ignore_index=True) if any(not x.empty for x in delar) else pd.DataFrame()
    pp, s = pappersbok.provperiod(namn=period or pappersbok.AKTIV), pappersbok.sammanfatta(d)
    lage = (f"dag {max(pp['dag'], 1)}" if pp["oppen"] and pp["pagar"]
            else f"dag {min(max(pp['dag'], 1), pp['dagar'])} av {pp['dagar']}" if pp["pagar"]
            else "börjar " + _kort_datum(pp["start"]) if pp["dag"] < 1 else "avslutad " + _kort_datum(pp["slut"]))
    res, roi = s["resultat"], s["roi"]
    farg = "pos" if res > 0 else "neg" if res < 0 else ""
    bok = (_kort("Fyndboken", f"<span class='{farg}'>{_fmt_kr(res)} kr</span>",
                 "inga avgjorda spel än" if roi is None else f"{_p(roi, 1, True)} på {s['insatt']:.0f} kr insatt")
           + _kort("Spel", str(s["spel"]), f"{s['avgjorda']} avgjorda · {s['oppna']} öppna")
           + _kort("Mot slutpriset", "–" if s["clv"] is None else f"{_p(s['clv'], 1, True)}",
                   "mäts när en senare hämtning finns" if s["clv"] is None else f"{s.get('clv_n', 0)} mätta spel"))
    if fyndbok:   # fyndbokens tre kort ligger under Teknik (användarens önskemål 2026-12-07)
        return f"<section class='sektion'><div class='sekhuvud'><h2>Fyndboken</h2></div><div class='kpi'>{bok}</div></section>"
    kort = ""
    if not d.empty:
        for niva, rubrik in (("fynd", "Varav fynd"), ("mojligt", "Varav möjliga fynd")):
            x = pappersbok.sammanfatta(d[d["niva"] == niva])
            kort += _kort(rubrik, f"{_fmt_kr(x['resultat'])} kr", f"{x['spel']} spel"
                          + ("" if x["roi"] is None else f" · {_p(x['roi'], 1, True)}"))
        from .dagens import MIN_CHANS      # speltips: värde och hög chans (plan avsnitt 38 E)
        x = pappersbok.sammanfatta(d[(d["p_fair"] >= MIN_CHANS) & (d["odds"] <= 2.0)])
        kort += _kort("Varav speltips", f"{_fmt_kr(x['resultat'])} kr", f"{x['spel']} spel med minst {_p(MIN_CHANS, 0)} chans"
                      + ("" if x["roi"] is None else f" · {_p(x['roi'], 1, True)}"))
    try:   # filboken: Unibet-filernas marknader mot våra modeller (plan avsnitt 30). Bara provperiodens spel räknas.
        fil = udata / "spelbok_mojliga.json"
        alla = Spelbok.load(fil).spel if fil.exists() and sport != "fotboll" else []
        alla = [x for x in alla if pappersbok.i_period(x, x.get("tid"), period)]     # tid sparas i UTC utan zon
    except Exception:
        alla = []
    for rubrik, rader in (("Unibet-filerna", [x for x in alla if x.get("niva") != "kombo"]),
                          ("Hockeykombos", [x for x in alla if x.get("niva") == "kombo"])):
        if not rader:
            continue
        klara = [x for x in rader if x.get("utfall") is not None and x.get("status") != "ogiltigt"]
        fr, ins = sum(float(x["utfall"]) for x in klara), sum(float(x["insats"]) for x in klara)
        kort += _kort(rubrik, f"<span class='{'pos' if fr > 0 else 'neg' if fr < 0 else ''}'>{_fmt_kr(fr)} kr</span>",
                      f"{len(rader)} spel · {len(klara)} avgjorda" + (f" · {_p(fr / ins, 1, True)}" if ins else ""))
    from . import fotbollsfiler as FF      # fotbollsfilerna: hörnor, kort, skott och skott på mål (plan avsnitt 38)
    spel = FF.las_bok(udata) if sport != "hockey" else []
    if spel:
        t0, t1 = pappersbok.granser(period)
        if (period or pappersbok.AKTIV) == "test":
            spel = [x for x in spel if not pappersbok.gammal_match(x)]      # matcher uppladdade före version 2
        x = FF.sammanfatta(spel, t0.isoformat(), t1.isoformat())
        fr = x["resultat"]
        if x["spel"]:
            kort += _kort("Fotbollsfilerna", f"<span class='{'pos' if fr > 0 else 'neg' if fr < 0 else ''}'>{_fmt_kr(fr)} kr</span>",
                          f"{x['spel']} spel · {x['avgjorda']} avgjorda" + (f" · {_p(x['roi'], 1, True)}" if x["roi"] is not None else "")
                          + f" · {x['tips']['spel']} speltips")
        kb = x["kombos"]
        if kb["spel"]:      # kombona räknas i Sammanfattning och Uppdelat; här står de för sig, som hockeyns (2026-12-21)
            fr = kb["resultat"]
            kort += _kort("Fotbollskombos", f"<span class='{'pos' if fr > 0 else 'neg' if fr < 0 else ''}'>{_fmt_kr(fr)} kr</span>",
                          f"{kb['spel']} spel · {kb['avgjorda']} avgjorda" + (f" · {_p(kb['roi'], 1, True)}" if kb["roi"] is not None else ""))
    if not kort:
        return ""
    return (f"<section class='sektion'><div class='sekhuvud'><h2>{E(pp['namn'])}</h2><p class='sub'>{E(lage)} · "
            f"{E(_perioddatum(pp))}</p></div><div class='kpi'>{kort}</div></section>")


def _perioddatum(pp: dict) -> str:
    """"19 dec–30 dec", eller "sedan 30 dec" för en period utan slutdatum."""
    return f"sedan {_kort_datum(pp['start'])}" if pp.get("oppen") else f"{_kort_datum(pp['start'])}–{_kort_datum(pp['slut'])}"


VISA_TIDIGARE = False
"""Provperioden och testperioden på Historik, Statistik och Sammanfattning. Dolda när Januarimodellen gäller (användaren
2026-12-30: "göm tidigare perioder bakom utseendet men kvar i koden"). Sätt True för att visa dem igen; böckerna är orörda."""


def _visa_tidigare() -> bool:
    from . import pappersbok
    return VISA_TIDIGARE or pappersbok.AKTIV != "jan"


def _fran_perioden(sk: pd.DataFrame) -> pd.DataFrame:
    """Skanningarna sedan den pågående periodens start när tidigare perioder är dolda, annars alla."""
    from . import pappersbok
    if _visa_tidigare() or sk.empty or "hamtad" not in sk:
        return sk
    t = pd.to_datetime(sk["hamtad"], utc=True, errors="coerce", format="mixed")
    return sk[t >= pappersbok.granser("jan")[0]]


def _tidigare_perioder(udata: Path, sport: str) -> str:
    """Tidigare perioder hopfällda under den pågående: testperioden (när Januarimodellen gäller) och provperioden."""
    from . import pappersbok
    if not _visa_tidigare():
        return ""
    from . import statistik as ST
    las = ST.hockeyrader if sport == "hockey" else ST.fotbollsrader
    return "".join(_tidigare_period(las(udata, n), _provperiod_html(udata, sport=sport, period=n), n)
                   for n in (("test", "prov") if pappersbok.AKTIV == "jan" else ("prov",)))


def _tidigare_period(rader: list[dict], provdel: str, namn: str = "prov") -> str:
    """Provperioden 30 nov–19 dec, hopfälld under testperioden (användarens beslut 2026-12-19)."""
    from . import pappersbok
    from . import statistik as ST
    pp = pappersbok.provperiod(namn=namn)
    if not rader and not provdel:
        return ""
    return (f"<details class='mer'><summary>{E(pp['namn'])} {E(_perioddatum(pp))}</summary>"
            + ST.traff_html(rader) + ST.uppdelning_html(rader) + provdel + "</details>")


def _kort_datum(iso: str) -> str:
    """2026-12-19 → "19 dec" (svensk, kort)."""
    try:
        d = pd.Timestamp(str(iso)[:10])
    except (ValueError, TypeError):
        return str(iso)
    return f"{d.day} {('jan feb mar apr maj jun jul aug sep okt nov dec').split()[d.month - 1]}"


# Kvällens NHL-matcher live (2026-12-06, användarens önskemål): fylls i webbläsaren från NHL:s öppna API (KASSA_JS, kvRita).
KVALL_HTML = ("<section class='nlv' id='nhlmatcher'><div class='fmtopp'><span class='nlvupd' id='nlvupd'></span></div>"
              "<p class='tomlage' id='nlvtom' hidden></p>" + "".join(
                  f"<div class='fmgrp{' live' if g == 'live' else ''}' data-g='{g}'{'' if g == 'kom' else ' hidden'}><h3 class='fmgrub'>"
                  f"{'<i class=fmpuls></i>' if g == 'live' else ''}{t}<span class='fmgn'></span></h3><div class='fmlista'>"
                  f"{'@@KORT@@' if g == 'kom' else ''}</div></div>"
                  for g, t in (("live", "Live"), ("kom", "Kommande"), ("slut", "Avslutade"))) + "</section>")


VANTAR_MATNING = ("<p class='sub vantar'>Mätningen mot slutpriset visas här när de första spelen har stängt.</p>")


def _ts(x):
    """Tidpunkt som UTC, eller None."""
    try:
        t = pd.Timestamp(x)
        if pd.isna(t):
            return None
        return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    except (ValueError, TypeError):
        return None


def _antal_matcher(n: int) -> str:
    return "1 match" if n == 1 else f"{n} matcher"


def _avgjorda_idag(poster: list[dict], sport: str) -> int:
    """Dagens avgjorda singlar och kombos. Hockeyns dag är speldagen (byter 10:00 UTC), fotbollens den svenska dagen."""
    def dag(t) -> str:
        t = pd.Timestamp(t)
        return (t - pd.Timedelta(hours=10)).strftime("%Y-%m-%d") if sport == "hockey" else _svensk(t, "%Y-%m-%d")
    nu = dag(pd.Timestamp.now(tz="UTC"))
    return sum(p["sport"] == sport and p["status"] != "oppen" and dag(p["forst"]) == nu for p in poster)


def _antal_pagar(poster: list[dict], sport: str) -> tuple[int, int]:
    """(pågår, väntar på rättning) bland spelen vars match har börjat."""
    from .livelage import PAGAR_H
    nu, pagar, rattas = pd.Timestamp.now(tz="UTC"), 0, 0
    for p in poster:
        if p["sport"] != sport or p["status"] != "oppen" or p.get("vantar"):
            continue
        t = [x for x in (_ts(b.get("start")) for b in (p.get("ben") or [p])) if x is not None]
        slut = bool(t) and nu > max(t) + pd.Timedelta(hours=PAGAR_H[sport])
        pagar, rattas = pagar + (not slut), rattas + slut
    return pagar, rattas


def _lagestext(ta: int, rattas: int, klara: int, pagar: int, tomt: str) -> str:
    """Statusradens ord: "2 spel att ta · 1 rättas · 3 avgjorda" (det som pågår står bredvid, med röd prick). Samma ord
    som lageText i webbläsaren. Förut stod "3 singlar och 3 kombos idag" när nästan alla var avgjorda (2026-12-30)."""
    d = [t for t in (f"{ta} spel att ta" if ta else "", f"{rattas} rättas" if rattas else "",
                     ("1 avgjort" if klara == 1 else f"{klara} avgjorda") if klara else "") if t]
    if not ta and not pagar:
        d.insert(0, "Inga spel att ta" if d else tomt)
    return " · ".join(d)


def _pagar_nu(poster: list[dict]) -> bool:
    return any(p["status"] == "oppen" and not p.get("vantar") for p in poster)


def _tidslinje(handelser: list) -> str:
    """Dagens tidslinje: [(tid, text, klass)] från två timmar bakåt till ett dygn framåt, högst tolv. Bara visning.

    Sidan är statisk, så webbläsaren avgör vad som har passerat och vad som står näst på tur (KASSA_JS, ritaTidslinje).
    """
    from .dashboard_matcher import STHLM
    nu = pd.Timestamp.now(tz="UTC")
    rader = []
    for h in sorted((h for h in handelser if h[0] is not None), key=lambda h: h[0]):
        t, text, klass = h[:3]
        extra = h[3] if len(h) > 3 else ""      # färdig html (matcherna i en nedsläppsgrupp), byggd med E()
        if not (nu - pd.Timedelta(hours=2) <= t <= nu + pd.Timedelta(hours=24)):
            continue
        rader.append(f"<div class='tlh {E(klass)}' data-t='{E(t.isoformat())}'><b>{t.tz_convert(STHLM):%H:%M}</b>"
                     f"<span>{E(text)}</span>{extra}</div>")
    return f"<div class='tl' aria-label='Dagens tidslinje'>{''.join(rader[:12])}</div>" if rader else ""


def _tlklass(n: int) -> str:
    """Nedsläpps-/avsparksrutan: matcherna i en, två eller tre kolumner (2026-12-08, användaren: listan blev superlång).
    På datorn blir rutan lika många gånger bredare som den har kolumner (CSS .tlh.k2/.k3)."""
    return "tlmatch" + ("" if n <= 2 else " mang") + ("" if n <= 5 else " k2" if n <= 10 else " k3")


def _samlade_starter(starter: dict, ord_: str) -> list:
    """Matcher som börjar inom 20 minuter från varandra blir en händelse: [(tid, text, "match")]."""
    ut, grupp = [], []
    for t in sorted(starter):
        if grupp and t - grupp[0] > pd.Timedelta(minutes=20):
            ut.append(grupp)
            grupp = []
        grupp.append(t)
    if grupp:
        ut.append(grupp)
    rader = []
    for g in ut:
        namn = [m for t in g for m in sorted(starter[t])]
        rader.append((g[0], f"{ord_} · {namn[0]}" if len(namn) == 1 else f"{ord_} · {len(namn)} matcher", "tlmatch"))
    return rader


def _korningar_idag(tider: tuple, text: str) -> list:
    """Schemalagda körningar (timme, minut i UTC) det närmaste halvdygnet, så att raden inte fylls av morgondagen."""
    nu = pd.Timestamp.now(tz="UTC")
    ut = []
    for d in (0, 1):
        for tim, minut in tider:
            t = nu.normalize() + pd.Timedelta(days=d, hours=tim, minutes=minut)
            if t <= nu + pd.Timedelta(hours=12):
                ut.append((t, text, ""))
    return ut


def _tidslinje_hockey(matcher: list, filer: dict, idag: str) -> str:
    from .dashboard_matcher import STHLM
    h = _korningar_idag(((6, 30),), "Morgonens analys") + _korningar_idag(((17, 0),), "Dagens spel uppdateras")
    try:      # bästa tiden att ladda upp NHL-filerna: 19–21 svensk tid samma kväll
        t = pd.Timestamp(f"{idag} 19:00").tz_localize(STHLM).tz_convert("UTC")
        h.append((t, "Filerna är inne" if filer.get("inne") else "Ladda upp NHL-filer, 19–21",
                  "klar" if filer.get("inne") else "gor"))
    except (ValueError, TypeError):
        pass
    # Nedsläppen: en ruta per grupp (inom 20 minuter) med matcherna på var sin rad. Webbläsaren fyller i ställning och
    # period medan matchen pågår och slutresultatet efteråt (kvTidslinje, 2026-12-06).
    from .livemodel import FULLNAME_TO_ABBR
    from . import nhl_tider as NT
    starter: dict = {}
    for m in matcher:
        st = NT.officiell(m.get("start"), m["home"], m["away"]) if m.get("start") else m.get("start")
        t = _ts(st)
        if t is not None:
            starter.setdefault(t, []).append((FULLNAME_TO_ABBR.get(m["home"], m["home"]), FULLNAME_TO_ABBR.get(m["away"], m["away"]),
                                              str(st or "")))
    grupper: list = []
    for t in sorted(starter):
        if grupper and t - grupper[-1][0] <= pd.Timedelta(minutes=20):
            grupper[-1][1].extend(sorted(starter[t]))
        else:
            grupper.append((t, sorted(starter[t])))
    for t, ms in grupper:
        rad = "".join(f"<div class='tlm' data-tlm='{E(ha)}|{E(aa)}|{E(st)}'><i></i><em>{E(ha)}–{E(aa)}</em><small></small></div>"
                      for ha, aa, st in ms)
        h.append((t, "Nedsläpp" if len(ms) == 1 else f"{len(ms)} matcher", _tlklass(len(ms)), f"<div class='tlms'>{rad}</div>"))
    return _tidslinje(h)


def _tidslinje_fotboll(filer: dict, jf: pd.DataFrame) -> str:
    h = _korningar_idag(((8, 0), (17, 30)), "Fotbollsodds hämtas")
    if filer.get("forsta_oanalyserad") is not None:     # fotbollsfilerna laddas bäst upp ungefär en timme före avspark
        h.append((filer["forsta_oanalyserad"] - pd.Timedelta(minutes=75), "Ladda upp fotbollsfiler", "gor"))
    med_spel = {}
    for x in list(filer.get("tips") or []) + [b for c in (filer.get("kombos") or []) for b in c.get("ben", [])]:
        t = _ts(x.get("start"))
        if t is not None:
            med_spel[(t, str(x.get("match", "")))] = True
    from .apifootball_ligor import har as api_har      # startelvan bara där apifootball ger oss ligan (2026-12-14)
    liga = {(_ts(x.get("start")), str(x.get("match", ""))): x.get("liga") for x in list(filer.get("tips") or [])
            + [b for c in (filer.get("kombos") or []) for b in c.get("ben", [])]}
    for t, match in med_spel:
        if api_har(liga.get((t, match))):
            h.append((t - pd.Timedelta(minutes=60), f"Startelvan väntas · {match}", "gor"))
    # avsparkerna: en ruta per grupp (inom 20 minuter) med matcherna på var sin rad; webbläsaren fyller i ställning och
    # minut medan matchen pågår och slutresultatet efteråt (fbTidslinje, 2026-12-07), som i hockeyn
    starter: dict = {}
    for t, match in med_spel:
        starter.setdefault(t, set()).add(match)
    for m in filer.get("matcher") or []:
        t = _ts(m.get("start")) if isinstance(m, dict) else None
        if t is not None:
            starter.setdefault(t, set()).add(str(m.get("match", "")))
    if jf is not None and not jf.empty and "start" in jf.columns:
        for match, start in jf.drop_duplicates("event_id")[["match", "start"]].itertuples(index=False):
            t = _ts(start)
            if t is not None:
                starter.setdefault(t, set()).add(str(match))
    grupper: list = []
    for t in sorted(starter):
        ms = sorted(m for m in starter[t] if " - " in m)
        if not ms:
            continue
        if grupper and t - grupper[-1][0] <= pd.Timedelta(minutes=20):
            grupper[-1][1].extend((m, t) for m in ms if m not in {x for x, _ in grupper[-1][1]})
        else:
            grupper.append((t, [(m, t) for m in ms]))
    for t, ms in grupper:
        rad, sedda = "", set()
        for match, tm in ms:
            hemma, _, borta = match.partition(" - ")
            ha, aa = _kort_lag(hemma.strip()), _kort_lag(borta.strip())
            if (ha, aa) in sedda:      # samma match under två stavningar (oddskällan och Unibet-filen), 2026-12-08
                continue
            sedda.add((ha, aa))
            # lagmärken i stället för koder (2026-12-08, användarens önskemål); koderna står kvar för skärmläsare
            rad += (f"<div class='tlm' data-ftlm='{E(_fnamn_json(hemma.strip(), borta.strip(), tm.isoformat()))}'"
                    f" title='{E(hemma.strip())} – {E(borta.strip())}'><i></i>"
                    f"<span class='tlmf'>{LM.marke(hemma, 'liten')}<em>–</em>{LM.marke(borta, 'liten')}"
                    f"<span class='sr'>{E(ha)}–{E(aa)}</span></span><small></small></div>")
        n = len(sedda)
        h.append((t, "Avspark" if n == 1 else f"{n} matcher", _tlklass(n), f"<div class='tlms'>{rad}</div>"))
    return _tidslinje(h)


def _hber(x: dict, sport: str) -> str:
    """Berättelsen (kurva och mening) för en avgjord singel i historiken, och Unibets pris efter tipset."""
    from . import livelage as LL
    from .tips import _tal
    ut = ""
    nu = x.get("linje_nu") or {}
    if nu.get("hall") in ("vart", "mot"):
        try:
            ut = (f"<div class='hflytt {nu['hall']}'>Efter tipset: {E(_tal(float(nu['linje'])))} till {float(nu['odds']):.2f}"
                  f" · {MEDMOT[nu['hall']].lower()}</div>")
        except (KeyError, TypeError, ValueError):
            ut = ""
    if not x.get("berattelse"):
        return ut
    typ = LL.HOCKEYTYP.get(str(x.get("familj") or ""), "") if sport == "hockey" else str(x.get("stat") or "")
    return _berdel(dict(berattelse=x["berattelse"], linje=x.get("linje"), over=LL._sida(x), enhet=LL.ENHET.get(typ, ""),
                        status=str(x.get("status") or "")), True) + ut


def _hperiod(x: dict, registrerad) -> str:
    """Vilken period ett spel hör till i Historik och Sammanfattning: "jan" (från 2026-12-30), "test" om det registrerades i testperioden (och inte
    gäller en match från före modellversion 2), annars "prov" (användarens önskemål 2026-12-19: två flikar)."""
    from . import pappersbok
    return pappersbok.period_av(x, registrerad)


def _histvarde(x: dict):
    """Värdet när tipset gavs: samma mått som på kortet i spelets period (sammanvägt från januari)."""
    return _vardet(x) if _hperiod(x, x.get("registrerad") or x.get("tid")) == "jan" else x.get("ev")


def _historikrad(typ: str, titel: str, under: str, odds, status, kr, tid, detalj: str = "", ev=None, ber: str = "",
                 dubbel: bool = False, period: str = "prov") -> dict:
    return dict(typ=typ, titel=titel, under=under, odds=float(odds or 0), kr=kr, tid=_ts(tid), detalj=detalj, ev=ev, ber=ber,
                dubbel=dubbel, period=period,
                status={"vann": "vann", "forlorade": "forlorade", "ogiltigt": "ogiltigt"}.get(str(status or ""), "oppen"))


def _historik_hockey(udata: Path, picks: list, bakom: bool = False) -> list[dict]:
    """Hockeyns historik: singlar och kombos ur filboken (bara de som visats som tips) och systemets spel.
    bakom: i stället spelen som räknats men aldrig visats (Bakom kulisserna, 2027-01-02), även ur den ordinarie boken."""
    rader, bok = [], []
    for fil in ("spelbok_mojliga.json", "spelbok.json") if bakom else ("spelbok_mojliga.json",):
        try:
            bok = bok + (Spelbok.load(udata / fil).spel if (udata / fil).exists() else [])
        except Exception:
            pass
    from .tips import raknas_ej, tackta_singlar
    singlar = tackta_singlar(bok)
    for x in bok:
        if x.get("niva") == "kombo":
            if bakom:
                continue
            ben = x.get("ben") or []
            rader.append(_historikrad("kombo", " + ".join(_rubrik(b) for b in ben),
                                      " · ".join(dict.fromkeys(str(b.get("match", "")) for b in ben)), x.get("odds"),
                                      x.get("status"), x.get("utfall"),
                                      min((str(b.get("start")) for b in ben if b.get("start")), default=x.get("tid")),
                                      str(x.get("forklaring") or ""), _histvarde(x), period=_hperiod(x, x.get("tid"))))
        elif bool(x.get("tips")) != bakom:
            rader.append(_historikrad("singel", _rubrik(x), str(x.get("match", "")),
                                      x.get("odds"), x.get("status"), x.get("utfall"), x.get("start") or x.get("tid"),
                                      str(x.get("forklaring") or ""), _histvarde(x), _hber(x, "hockey"),
                                      dubbel=raknas_ej(x, singlar), period=_hperiod(x, x.get("tid"))))
    return rader if bakom else rader + _historik_system(picks)


def _historik_system(picks: list) -> list[dict]:
    """Systemets egna spel (Dagens spel) som historikrader; 100 kr papperspengar per spel."""
    rader = []
    for p in picks:
        kr = {"vann": 100 * (float(p.get("odds_eff") or p["odds"]) - 1), "forlorade": -100.0, "ogiltigt": 0.0}.get(p.get("status"))
        rader.append(_historikrad("system", " + ".join(str(b["val"]) for b in p["ben"]),
                                  " · ".join(dict.fromkeys(str(b["match"]) for b in p["ben"])), p["odds"], p.get("status"), kr,
                                  p.get("start") or p.get("datum"), ev=p.get("ev"),
                                  period=_hperiod(p, p.get("skapad") or p.get("datum") or p.get("start"))))
    return rader


def _historik_fotboll(udata: Path, picks: list, bakom: bool = False) -> list[dict]:
    """Fotbollens historik: singlar och kombos ur fotbollsfilernas bok och systemets fotbollsspel (bakom: se hockeyn)."""
    from . import antalsmodell as A
    from . import fotbollsfiler as FF
    from .tips import _tal

    def slut(b) -> str:
        if b.get("faktiskt") is None:
            return ""
        return f"slutade {_tal(float(b['faktiskt']))} {A.NAMN.get(b.get('stat'), '')}".strip()

    def elva(x) -> str:          # märktes "Spela inte" före avspark (plan avsnitt 69)
        return "märkt Spela inte" if x.get("elva_stopp") else ""
    from .tips import raknas_ej, tackta_singlar
    rader = []
    bok = FF.las_bok(udata)
    singlar = tackta_singlar(bok)
    for x in bok:
        if x.get("niva") == "kombo":
            if bakom:
                continue
            ben = x.get("ben") or []
            rader.append(_historikrad("kombo", " + ".join(_rubrik(b) for b in ben),
                                      " · ".join(dict.fromkeys(str(b.get("match", "")) for b in ben)), x.get("odds"),
                                      x.get("status"), x.get("vinst"),
                                      min((str(b.get("start")) for b in ben if b.get("start")), default=x.get("registrerad")),
                                      " · ".join(t for t in [slut(b) for b in ben] + [elva(x)] if t), _histvarde(x),
                                      period=_hperiod(x, x.get("registrerad"))))
        elif bool(x.get("tips")) != bakom:
            rader.append(_historikrad("singel", _rubrik(x), str(x.get("match", "")), x.get("odds"), x.get("status"),
                                      x.get("vinst"), x.get("start") or x.get("registrerad"),
                                      " · ".join(t for t in (slut(x), elva(x)) if t), _histvarde(x),
                                      _hber(x, "fotboll"), dubbel=raknas_ej(x, singlar),
                                      period=_hperiod(x, x.get("registrerad"))))
    return rader if bakom else rader + _historik_system(picks)


def _hutfall(r: dict, ord_: dict) -> str:
    """Raden under rubriken i historiken: bara utfallet ("39 skott på mål", "13 hörnor"), utan matchnamn och
    rättningens förklaring (2026-12-07, användarens val)."""
    delar = []
    for d in str(r.get("detalj") or "").split(" · "):
        d = re.sub(r"\s*\(.*$", "", d).strip()
        d = re.sub(r"^slutade\s+", "", d)
        if d:
            delar.append(d)
    if not delar:
        delar = [ord_.get(r.get("status"), "")] if r.get("status") in ("oppen", "ogiltigt") else []
    return " · ".join(x for x in delar if x)


def _hvarde(ev) -> str:
    """Värdet enligt modellen när tipset gavs, litet under oddset i historiken."""
    try:
        v = float(ev)
    except (TypeError, ValueError):
        return ""
    return "" if v != v else f"<span class='hvarde'>{_pct(v)} värde</span>"


def _periodvaxel(test: str, prov: str, jan: str = "") -> str:
    """Provperioden | Testperioden som en växel överst, som Lag | Spelare (användarens önskemål 2026-12-19). Testperioden
    är vald från början; valet sparas per flik i webbläsaren (sessionStorage betsystem-period)."""
    return ("<div class='pvaxel'><div class='lgseg pseg' role='tablist'>"
            "<button type='button' role='tab' data-pv='prov'>Provperioden</button>"
            + ("<button type='button' role='tab' data-pv='test'>Testperioden</button>"
               "<button type='button' role='tab' class='vald' data-pv='jan'>Januari</button></div>" if jan else
               "<button type='button' role='tab' class='vald' data-pv='test'>Testperioden</button></div>")
            + f"<div class='pdel' data-pv='prov' hidden>{prov}</div><div class='pdel' data-pv='test'{' hidden' if jan else ''}>{test}</div>"
            + (f"<div class='pdel' data-pv='jan'>{jan}</div>" if jan else "") + "</div>")


def _historik_perioder(rader: list[dict]) -> str:
    """Historik i två delar: testperioden och provperioden (med allt äldre)."""
    from . import pappersbok
    test = [r for r in rader if r.get("period") == "test"]
    prov = [r for r in rader if r.get("period") not in ("test", "jan")]
    jan = [r for r in rader if r.get("period") == "jan"]
    pt = pappersbok.provperiod(namn="test")
    tom = ("<p class='tomlage'><b>Inga tips i testperioden än</b>"
           f"Testperioden {E(_kort_datum(pt['start']))}–{E(_kort_datum(pt['slut']))}.</p>")
    tom_jan = "<p class='tomlage'><b>Inga spel med Januarimodellen än</b>De visas här så fort de har visats på Dagens spel.</p>"
    if not _visa_tidigare():
        return _historik_html(jan) if jan else tom_jan
    return _periodvaxel(_historik_html(test) if test else tom, _historik_html(prov),
                        (_historik_html(jan) if jan else tom_jan) if pappersbok.AKTIV == "jan" else "")


TYPNAMN = {"singel": "Singlar", "kombo": "Kombos", "system": "Systemspel"}


def _hsumma(rader: list[dict], typ: str = "") -> dict:
    """Resultatet i historiken, 100 kr per spel: ogiltiga räknas inte, och en singel som ingår i en visad kombo av två
    singlar räknas bara när singlarna visas för sig (användarens beslut 2026-12-19)."""
    d = [r for r in rader if (r["typ"] == typ if typ else not r.get("dubbel"))]
    klara = [r for r in d if r["status"] in ("vann", "forlorade")]
    kr = sum(float(r["kr"] or 0) for r in klara)
    return dict(n=len(klara), inne=sum(r["status"] == "vann" for r in klara), kr=kr,
                roi=kr / (100 * len(klara)) if klara else None, vantar=sum(r["status"] == "oppen" for r in d))


def _tecken(kr: float) -> str:
    return "pos" if kr > 0 else "neg" if kr < 0 else ""


def _hsammanfattning(rader: list[dict], typer: list[str]) -> str:
    """Resultat, antal, träff och avkastning högst upp i Historik; en ruta per typ som växlar med filtret."""
    ut = ""
    for t in ["alla"] + (typer if len(typer) > 1 else []):
        x = _hsumma(rader, "" if t == "alla" else t)
        celler = "".join(f"<div><small>{n}</small><b class='{k}'>{v}</b></div>" for n, v, k in (
            ("Avgjorda", str(x["n"]), ""), ("Gick in", f"{x['inne']} <i>{_p(x['inne'] / x['n'], 0)}</i>" if x["n"] else "–", ""),
            ("Avkastning", _pct(x["roi"]) if x["n"] else "–", _tecken(x["kr"]) if x["n"] else ""), ("Väntar", str(x["vantar"]), "")))
        delar = ""
        if t == "alla" and len(typer) > 1:
            for u in typer:
                y = _hsumma(rader, u)
                delar += (f"<div class='hsrad'><span>{TYPNAMN[u]}</span><span>{str(y['inne']) + ' av ' + str(y['n']) + ' gick in' if y['n'] else 'inga avgjorda'}</span>"
                          f"<b class='{_tecken(y['kr'])}'>{_fmt_kr(y['kr']) + ' kr (' + _pct(y['roi']) + ')' if y['n'] else '–'}</b></div>")
        ut += (f"<div class='hsum' data-hs='{t}'{'' if t == 'alla' else ' hidden'}><div class='hstal'><small>Resultat</small>"
               f"<b class='{_tecken(x['kr'])}'>{_fmt_kr(x['kr'])} kr</b></div><div class='hsceller'>{celler}</div>{delar}</div>")
    return ut


def _historik_html(rader: list[dict]) -> str:
    """Historik: hur singlarna, kombosarna och systemets spel gick. Nyast först. Papperspengar, 100 kr per spel.

    Sammanfattningen överst, filter för typ och utfall, och en kort rad per spel som öppnas till matchen, värdet och
    berättelsen (2026-12-30)."""
    from .dashboard_matcher import DAGAR, MAN, STHLM
    if not rader:
        return "<p class='tomlage'><b>Ingen historik än</b>Singlar och kombos hamnar här så fort de har visats på sidan.</p>"
    typer = [t for t in TYPNAMN if any(r["typ"] == t for r in rader)]
    filter_ = ("<div class='lgseg htyp' role='group' aria-label='Typ'>" + "".join(
        f"<button type='button' class='{'vald' if k == 'alla' else ''}' aria-pressed='{'true' if k == 'alla' else 'false'}' data-hf='{k}'>{n}</button>"
        for k, n in [("alla", "Alla")] + [(t, TYPNAMN[t]) for t in typer]) + "</div>") if len(typer) > 1 else ""
    lagen = [(k, n) for k, n in (("vann", "Vunna"), ("forlorade", "Förlorade"), ("oppen", "Väntar"), ("ogiltigt", "Ogiltiga"))
             if any(r["status"] == k for r in rader)]
    if len(lagen) > 1:
        filter_ += ("<div class='hfilter' role='group' aria-label='Utfall'>" + "".join(
            f"<button type='button' class='{'vald' if k == 'alla' else ''}' aria-pressed='{'true' if k == 'alla' else 'false'}' data-hu='{k}'>{n}</button>"
            for k, n in [("alla", "Alla")] + lagen) + "</div>")
    ord_ = {"vann": "gick in", "forlorade": "gick inte in", "ogiltigt": "ogiltigt, insatsen tillbaka", "oppen": "väntar"}
    ut, dag_nu = [], None
    forst = pd.Timestamp("1970-01-01", tz="UTC")
    for r in sorted(rader, key=lambda r: r["tid"] if r["tid"] is not None else forst, reverse=True):
        t = None if r["tid"] is None else r["tid"].tz_convert(STHLM)
        dag = "" if t is None else f"{DAGAR[t.weekday()]} {t.day} {MAN[t.month - 1]}"
        if dag != dag_nu:
            ut.append(f"<div class='hdag'>{E(dag or 'Okänd dag')}</div>")
            dag_nu = dag
        vecka = "" if t is None else f"{t.isocalendar()[0]}-{t.isocalendar()[1]:02d}"
        oppen = r["kr"] is None or r["status"] == "oppen"
        kr = "<span></span>" if oppen else f"<b class='pkkr hkr {_tecken(r['kr'])}'>{_fmt_kr(float(r['kr']))} kr</b>"
        ben = str(r["titel"]).split(" + ") if r["typ"] != "singel" else []
        utfall = _hutfall(r, ord_)
        titel = f"{'Kombo' if r['typ'] == 'kombo' else 'Systemspel'} · {len(ben)} spel" if len(ben) > 1 else str(r["titel"])
        under = str(r["titel"]) if len(ben) > 1 else utfall
        matcher = [m for m in str(r.get("under") or "").split(" · ") if m]
        rad = [f"<div class='tkrad'>{LM.matchkod(m)}</div>" for m in matcher]
        fakta_ben = [x for x in utfall.split(" · ") if x]
        if len(ben) > 1:            # benen var för sig, med sin match och sitt utfall när källan har dem
            par = len(ben) == len(matcher)
            inre = "".join(f"<div class='hben'>{E(b)}<span>{E(fakta_ben[i]) if len(fakta_ben) == len(ben) else ''}</span></div>"
                           + (rad[i] if par else "") for i, b in enumerate(ben)) + ("" if par else "".join(rad))
            inre += f"<div class='sub'>{E(utfall)}</div>" if utfall and len(fakta_ben) != len(ben) else ""
        else:
            inre = "".join(rad)
        fakta = [_hvarde(r.get("ev")), "" if t is None else f"Start {t:%H:%M}"]
        inre += f"<div class='sub'>{' · '.join(x for x in fakta if x)}</div>{r.get('ber') or ''}"
        ut.append(f"<details class='hrad pkrad1 {r['status']}' data-typ='{r['typ']}' data-st='{r['status']}' data-v='{vecka}' "
                  f"data-kr='{'' if oppen else round(float(r['kr']), 2)}'{' data-dubbel=1' if r.get('dubbel') else ''}><summary>"
                  f"<i class='pkikon'>{PK_ETIKETT.get(r['status'], ('', ''))[0]}</i><span class='pkmitt'><b class='kspel'>{E(titel)}</b>"
                  f"<small>{E(' · '.join(x for x in (under, f"odds {r['odds']:.2f}") if x))}</small></span>{kr}</summary>"
                  f"<div class='pkinne'>{inre}</div></details>")
    kurva = ("<div class='htva'><div class='panel diagram hkurvbox'><div class='dtitel'>Resultat över tid</div><div class='hkurva'></div></div>"
             "<div class='hveckor'></div></div>") if any(r["status"] in ("vann", "forlorade") for r in rader) else ""
    return (f"<div class='hlada'>{_hsammanfattning(rader, typer)}{kurva}{filter_}<div class='pklista hist'>{''.join(ut)}"
            "<p class='hingen' hidden>Inga spel med det valet.</p></div></div>")


# ------------------------------------------------------------------ statusrad, måndagskort och Sammanfattning (2026-12-06)
def _livemeta() -> str:
    """Adressen till den egna Cloudflare-tjänsten för livesiffror (repovariabeln LIVE_URL), om den finns, och </head>."""
    import os
    url = os.environ.get("LIVE_URL", "").strip().rstrip("/")
    ok = re.fullmatch(r"https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9._-]+)*", url or "")
    return (f"<meta name='felodds-live' content='{E(url)}'>" if ok else "") + "</head>"



def _sen_hamtning(udata: Path, sport: str) -> str:
    """Gul rad under statusraden när sportens senaste Unibet-hämtning är sen. Dold; webbläsaren visar den efter klockan
    (senHamtning i ULADDA_JS), eftersom sidan inte byggs om när GitHub inte startar. Bara information."""
    omg = (_read_json(udata / "unibet_hamtning.json") or {}).get("omgangar") or []
    o = [x for x in omg if x.get("status") == "ok" and x.get("tid") and sport in (x.get("sporter") or AUTO_TIDER)]
    if not o:
        return ""
    return (f"<span class='tssen' data-hamtad='{E(o[-1]['tid'])}' "
            f"data-tider='{','.join(re.findall(r'[0-9]+', AUTO_TIDER[sport]))}' hidden></span>")


def _toppstatus(h_rubrik: str, f_rubrik: str, poster: list[dict], h_tider: str = "", sen: dict | None = None) -> str:
    """Dagens läge på en rad under sidhuvudet, per sport (webbläsaren visar den som är vald och räknar det som pågår).

    Hockeyn har också när sidan byggdes och nästa körning på samma rad (h_tider, färdig html): "Inget spel idag ·
    uppdaterad 20:05 · nästa 20:30" (användarens val 2026-12-07: en statusrad i stället för tre)."""
    def lage(sport, text, kort=False):
        tom = text if text and not re.search(r"\d", text) and not text.startswith("Inga spel att ta") else "Inget spel idag"
        return (f"<span class='tslage' data-sport='{sport}' data-klara='{_avgjorda_idag(poster, sport)}' data-tom='{E(tom)}'"
                f"{' data-kort=1' if kort else ''}>{E(text[:1].lower() + text[1:] if kort else text)}</span>")
    def rad(sport, ikon, text, extra=""):
        n = _antal_pagar(poster, sport)[0]
        live = f">{n} pågår" if n else " hidden>"
        return (f"<span class='ts' data-sport='{sport}'><span class='tslive' data-sport='{sport}'{live}</span>{lage(sport, text)}{extra}"
                f"{(sen or {}).get(sport, '')}</span>")
    return ("<div class='toppstatus'><div class='toppstatusin'>" + rad("hockey", "🏒", h_rubrik, h_tider) + rad("fotboll", "⚽", f_rubrik, h_tider)
            + f"<span class='ts' data-sport='sammanfattning'>Hockey: {lage('hockey', h_rubrik, True)} · Fotboll: {lage('fotboll', f_rubrik, True)}"
            + "</span></div></div>")


def _bedomning(x: dict) -> tuple[str, str]:
    """Bedömningen och dess färg, som på singelkortet (Avvakta när startelvan är osäker)."""
    from .tips import i_ord
    _, bed = i_ord(x)
    if str(x.get("startelva") or "").startswith("Osäker"):
        bed = "Avvakta"
    if x.get("stopp"):
        bed = "Spela inte"
    return bed, {"Spela inte": "rod", "Avvakta": "rod", "Jämnt underlag": "gron"}.get(bed, "gul")


def _sfrad(x: dict, sport: str, kombo: bool = False) -> str:
    """En rad under "Spel att ta" på Sammanfattning: spelet, sporten, matchen och tiden, bedömning och odds. Ett tryck
    leder till sportens Dagens spel, där hela kortet finns."""
    ben = list(x.get("ben") or []) if kombo else [x]
    if kombo:
        titel = " + ".join(_rubrik(b) for b in ben)
        dom = "<span class='dom rod'>Spela inte</span>" if x.get("stopp") else f"<span class='dom'>Kombo · {len(ben)} spel</span>"
    else:
        bed, farg = _bedomning(x)
        titel, dom = _rubrik(x), f"<span class='dom {farg}'>{E(bed)}</span>"
    start = _forsta_start(ben) if kombo else str(x.get("start") or "")
    matcher = "".join(LM.matchkod(m) for m in dict.fromkeys(str(b.get("match", "")) for b in ben))
    return (f"<div class='sfrad' role='button' tabindex='0' data-tillsport='{sport}' data-start='{E(start)}'>"
            f"<div class='kh'><b class='kspel'>{E(titel)}</b><span class='uodds'>{float(x.get('odds', 0)):.2f}</span></div>"
            f"<div class='tkrad'>{matcher}<span class='tktid'>{E(_avspark(start))}</span></div>"
            f"<div class='sfh'>{dom}<small>{'Hockey' if sport == 'hockey' else 'Fotboll'}</small></div></div>")


def _bakom_html(udata: Path, hrader: list, frader: list) -> str:
    """Bakom kulisserna (användarens önskemål 2027-01-02): alla spel som räknats men aldrig visats som tips, hopfällt sist
    på Sammanfattning, en sport i taget med summa, uppdelning och varje spel. Låset ligger också här."""
    from . import pappersbok
    from . import statistik as ST
    delar = []
    for sport, hist, rader in (("hockey", _historik_hockey, hrader), ("fotboll", _historik_fotboll, frader)):
        spel = [r for r in hist(udata, [], bakom=True) if _visa_tidigare() or r["period"] == pappersbok.AKTIV]
        bak = ST.bakom(rader)
        delar.append((sport, (_historik_html(spel) + ST.uppdelning_html(bak) + ST.rorelse_html(bak)) if spel
                      else "<p class='tomlage'>Inga spel än</p>"))
    knappar = "".join(f"<button type='button' role='tab'{' class=vald' if i == 0 else ''} data-pv='{k}'>{k.capitalize()}</button>"
                      for i, (k, _) in enumerate(delar))
    return ("<details class='mer bakom'><summary>Bakom kulisserna</summary>"
            "<p class='sub'>Spel som räknats men inte visats som tips.</p>"
            f"{ST.las_html(udata)}<div class='pvaxel'><div class='lgseg pseg' role='tablist'>{knappar}</div>"
            + "".join(f"<div class='pdel' data-pv='{k}'{' hidden' if i else ''}>{h}</div>" for i, (k, h) in enumerate(delar))
            + "</div></details>")


def _sammanfattning_html(udata: Path, hrader: list, frader: list, h_poster: list,
                         h_tips: list | None = None, h_kombos: list | None = None) -> str:
    """Sammanfattning (2026-12-07, användarens val "Idag först"): båda sporterna på en sida, i den här ordningen:
    pågår, spel att ta, avgjort, träff och kronor per sport sedan testperiodens start, veckan."""
    from . import livelage as LL
    from . import statistik as ST
    from . import vecka as VK
    ff = _fotbollsfiler(udata)
    ht, hk = _visade(h_tips or [], h_kombos or [])
    rader = ([(x.get("start") or "", _sfrad(x, "hockey")) for x in ht]
             + [(x.get("start") or "", _sfrad(x, "fotboll")) for x in ff["tips"]]
             + [(min(str(b.get("start") or "") for b in c["ben"]), _sfrad(c, "hockey", True)) for c in hk]
             + [(min(str(b.get("start") or "") for b in c["ben"]), _sfrad(c, "fotboll", True)) for c in ff["kombos"]])
    rader.sort(key=lambda r: str(r[0]))
    idag = (_blockrub("Spel att ta", f"<span class='blkn'>{len(rader)}</span>")
            + ("<div class='pagrid sflista'>" + "".join(r[1] for r in rader) + "</div>" if rader
               else "<p class='tomlage'>Inga spel just nu</p>"))
    alla = sorted(h_poster + LL.poster(udata, "fotboll", framat_h=LL.FRAMAT_H), key=lambda p: p["forst"], reverse=True)
    if not rader and _pagar_nu(alla):
        idag = ""
    def del_(hr, fr, titel):
        hr, fr = ST.visade(hr), ST.visade(fr)            # bara tipsen; resten under Bakom kulisserna
        vecka = VK.veckoval(hr + fr, "båda sporterna")
        return ("<section class='blk'>" + _blockrub(titel) + "<div class='skgrid'>"
                + ST.kompakt_html(hr, "Hockey", "", "hockey") + ST.kompakt_html(fr, "Fotboll", "", "fotboll")
                + "</div></section>" + (f"<section class='blk'>{_blockrub('Veckan')}{vecka}</section>" if vecka else ""))
    from . import pappersbok
    prov = del_(ST.hockeyrader(udata, "prov"), ST.fotbollsrader(udata, "prov"), "Provperioden") if _visa_tidigare() else ""
    if not _visa_tidigare():
        perioder = del_(hrader, frader, f"Januari, sedan {_kort_datum(pappersbok.provperiod(namn='jan')['start'])}")
    elif pappersbok.AKTIV == "jan":
        perioder = _periodvaxel(del_(ST.hockeyrader(udata, "test"), ST.fotbollsrader(udata, "test"), "Testperioden"), prov,
                                del_(hrader, frader, f"Januari, sedan {_kort_datum(pappersbok.provperiod(namn='jan')['start'])}"))
    else:
        perioder = _periodvaxel(del_(hrader, frader, "Sedan testperiodens start"), prov)
    return ("<div id='sammanfattning' hidden><div class='hero'><h1>Sammanfattning</h1></div>"
            + _pagar_html(alla, kompakt=True, delar="pagar")
            + (f"<section class='blk{' tkdel' if rader else ''}'>{idag}</section>" if idag else "")
            + _pagar_html(alla, kompakt=True, delar="avgjort")
            + perioder + _bakom_html(udata, hrader, frader)
            + "</div>")


FOTBOLL_TOM = ("<p class='tomlage'><b>Här kommer fotbollen</b>"
               "Första hämtningen görs vid nästa körning.</p>")



# ------------------------------------------------------------------ fotbollens Matcher-flik (2026-12-06)
FLIGA_TILL_KOD = {"championship": "E1", "ligue1": "F1", "laliga": "SP1"}


def _fotboll_1x2_kommande(con, nu: pd.Timestamp | None = None, h: float = 36) -> list[dict]:
    """1X2 för matcher som inte ingår i dagens jämförelser (2026-12-08, användaren: "varför är inte allt uppdaterat").

    Dagens analys jämför bara matcher inom ett dygn, men samma hämtning ger Pinnacles 1X2 för alla kommande matcher i
    ligan och modellen räknar prognos för dem. Här läses de ur databasen: modellens senaste prognos och Pinnacles
    senaste 1X2 utan marginal (Shin). Inga anrop, bara visning på fliken Matcher.
    """
    from .odds import devig
    nu = nu if nu is not None else pd.Timestamp.now(tz="UTC")
    ut = []
    try:
        liga_for = dict(con.execute("SELECT event_id, liga FROM matcher").fetchall())
        modell = {}
        for eid, det in con.execute("SELECT event_id, detaljer FROM match_analys ORDER BY datum"):
            try:
                modell[eid] = json.loads(det)
            except (TypeError, ValueError):
                pass
        senast = dict(con.execute("SELECT event_id, MAX(hamtning_id) FROM odds WHERE bookmaker = 'pinnacle' "
                                  "AND market = 'h2h_3_way' GROUP BY event_id").fetchall())
    except Exception:
        return []
    for eid, hid in senast.items():
        rader = con.execute("SELECT start, home, away, outcome, price FROM odds WHERE event_id = ? AND hamtning_id = ? "
                            "AND bookmaker = 'pinnacle' AND market = 'h2h_3_way'", (eid, hid)).fetchall()
        if not rader:
            continue
        start, hemma, borta = rader[0][:3]
        t, kod = _ts(start), FLIGA_TILL_KOD.get(liga_for.get(eid, ""), "")
        pris = {r[3]: float(r[4]) for r in rader}
        if t is None or not kod or not (nu < t <= nu + pd.Timedelta(hours=h)) or set(pris) != {hemma, "Draw", borta}:
            continue
        try:
            fair = devig([pris[hemma], pris["Draw"], pris[borta]], "shin")
        except ValueError:
            continue
        r = (modell.get(eid) or {}).get("reg_1x2") or {}
        pm = [r.get(k) for k in ("1", "X", "2")]
        p = {k: (float(m) if isinstance(m, (int, float)) else None, float(f)) for k, m, f in zip(("h", "x", "b"), pm, fair)}
        ut.append(dict(start=t, hemma=hemma, borta=borta, p=p, kod=kod))
    return ut


# Matchstatistik för fotbollens tipsmatcher (2026-12-07): Översikt, Lag och Startelvor; fylls i webbläsaren (fbRita)
FBSTAT_HTML = ("<details class='nlmer fbstat' hidden><summary>Matchstatistik</summary>"
               "<div class='rmeny' role='tablist'><button type='button' class='vald' data-rd='oversikt' role='tab' aria-selected='true'>Översikt</button>"
               "<button type='button' data-rd='lag' role='tab' aria-selected='false'>Lag</button>"
               "<button type='button' data-rd='elva' role='tab' aria-selected='false'>Startelvor</button>"
               "<button type='button' data-rd='mom' role='tab' aria-selected='false'>Momentum &amp; Live bet</button></div>"
               "<div class='rinnehall'><div class='rdel' data-rd='oversikt'></div><div class='rdel' data-rd='lag' hidden></div>"
               "<div class='rdel' data-rd='elva' hidden></div><div class='rdel' data-rd='mom' hidden></div></div><div class='kvupd'></div></details>")


def _fnamn_json(hemma: str, borta: str, start: str, liga: str = "") -> str:
    """[hemmalagets namn, bortalagets namn, start] till livekällan: normaliserade namn plus apifootballs stavning."""
    from . import lagmarken as LM
    from .livelage import _norm as lnorm
    namn = [LM.livenamn(x) for x in (hemma, borta)]
    return json.dumps([namn[0], namn[1], start, _kort_lag(hemma), _kort_lag(borta), LM.skilj(hemma), LM.skilj(borta), liga],
                      ensure_ascii=False)


def _kort_lag(namn: str) -> str:
    """Lagets kod på tre bokstäver till etiketten "MÅL · ARS" (samma som lagmärket)."""
    from . import lagmarken as LM
    return str(LM.info(namn).get("kod") or "")


VECKODAGAR = ("måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag")
MANADER = ("januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober",
           "november", "december")


def _nasta_matchdag(start) -> str:
    """Tom Matcher-flik: bara när nästa matchdag är, inga lag (användarens val 2026-12-15)."""
    t = _ts(start)
    if t is None:
        return "<p class='tomlage fmnasta'>Inga matcher det närmaste dygnet</p>"
    sv = t.tz_convert("Europe/Stockholm")
    return (f"<p class='tomlage fmnasta'>Nästa matchdag <span>{VECKODAGAR[sv.weekday()]} {sv.day} "
            f"{MANADER[sv.month - 1]}</span></p>")


def _fotboll_matcher(udata: Path, jf: pd.DataFrame | None, liga_for: dict, fler: list | None = None) -> str:
    """Fotbollens Matcher-flik, statisk: det närmaste dygnets matcher per liga med tid, lag och märken, vår modell mot
    marknaden (1X2, Pinnacle utan marginal) där det finns, och startelvan eller "Brukar starta" där den är hämtad.
    Bara visning. Matcherna kommer ur dagens jämförelser och listan över kommande matcher (kommande.json)."""
    from . import kommande as KO
    from . import lagmarken as LM
    from . import startelva_live as SL
    from .dashboard_matcher import matchhuvud, oddsceller
    nu = pd.Timestamp.now(tz="UTC")
    matcher: dict = {}          # (liga, hemma, borta) -> dict
    if jf is not None and not jf.empty:
        for eid, d in jf.groupby("event_id"):
            hemma, _, borta = str(d["match"].iloc[0]).partition(" - ")
            t = _ts(d["start"].iloc[0])
            kod = FLIGA_TILL_KOD.get(liga_for.get(eid, ""), "")
            if t is None or not borta or not kod:
                continue
            p = {}
            for x in d.itertuples():
                nyckel = "x" if x.outcome == "Draw" else "h" if x.outcome == hemma else "b" if x.outcome == borta else None
                if nyckel:
                    p[nyckel] = (float(x.p_modell) if x.p_modell == x.p_modell and x.p_modell is not None else None, float(x.p_fair))
            matcher[(kod, hemma, borta)] = dict(start=t, hemma=hemma, borta=borta, p=p, kod=kod, odds=oddsceller(d, hemma, borta))
    for m in fler or []:        # kommande matcher utanför dagens jämförelser: 1X2 ur senaste hämtningen (2026-12-08)
        if not any(k == m["kod"] and KO.samma_lag(m["hemma"], v["hemma"]) and abs((v["start"] - m["start"]).total_seconds()) < 3 * 3600
                   for (k, _, _), v in matcher.items()):
            matcher[(m["kod"], m["hemma"], m["borta"])] = m
    ko = KO.las(udata) or {}
    for kod, lista in [(k, v) for d in (ko.get("fotboll") or {}, ko.get("fotboll_startade") or {}) for k, v in d.items()]:
        for m in lista or []:
            t = _ts(m.get("start"))
            if t is None or any(k == kod and KO.samma_lag(m["home"], v["hemma"]) and abs((v["start"] - t).total_seconds()) < 3 * 3600
                                for (k, _, _), v in matcher.items()):
                continue
            matcher[(kod, m["home"], m["away"])] = dict(start=t, hemma=m["home"], borta=m["away"], p={}, kod=kod)
    # matcher med våra tips (visade singlar och kombos) får livekort och Matchstatistik (2026-12-07)
    from . import fotbollsfiler as FF
    from .livelage import _norm as lnorm
    for x in FF.las_bok(udata):
        if not (x.get("niva") == "kombo" or x.get("tips")):
            continue
        for b in x.get("ben") or [x]:
            t = _ts(b.get("start"))
            hemma, _, borta = str(b.get("match", "")).partition(" - ")
            hemma, borta = hemma.strip() or str(b.get("home", "")), borta.strip() or str(b.get("away", ""))
            if t is None or not borta or not (nu - pd.Timedelta(hours=9) <= t <= nu + pd.Timedelta(hours=36)):
                continue
            kod = str(b.get("liga") or "")
            namn_h = LM.livenamn(hemma, b.get("home"))
            namn_a = LM.livenamn(borta, b.get("away"))
            v = next((v for (k, _, _), v in matcher.items() if k == kod and abs((v["start"] - t).total_seconds()) < 3 * 3600
                      and (KO.samma_lag(hemma, v["hemma"]) or KO.samma_lag(str(b.get("home", "")), v["hemma"]))), None)
            if v is None:
                v = matcher[(kod, hemma, borta)] = dict(start=t, hemma=hemma, borta=borta, p={}, kod=kod)
            v["tips"] = (namn_h, namn_a)
    # startelvan per lag (sparas per spel; samma lag kan stå i flera spel)
    # bara svar för samma match (avspark inom tre timmar): ett lags gamla elva visades vid lagets nästa match (2026-12-08)
    elvor: list = [(lag, _ts(st.get("start"))) for st in SL.las(udata).values() for lag in (st or {}).get("lag", [])
                   if _ts((st or {}).get("start")) is not None]

    def elvalag(lag: str, start) -> dict | None:
        kandidater = [x for x, t in elvor if abs((t - start).total_seconds()) < 3 * 3600 and SL._samma_lag(str(x.get("lag", "")), lag)]
        return next((x for x in kandidater if x.get("ute")), None) or next(iter(kandidater), None)

    def elvadel(m: dict) -> str:
        """Startelvan som en rad längst ned på kortet (2026-12-08, användaren: korten var ojämna). Namnen fälls ut."""
        lagen = [x for x in (elvalag(m["hemma"], m["start"]), elvalag(m["borta"], m["start"])) if x]
        if not lagen:
            return "<div class='fmelva' hidden></div>"      # fylls i av webbläsaren när elvan kommer (2026-12-08)
        if not any(x.get("ute") for x in lagen):
            lista = "".join(f"<div><b>{E(str(x.get('lag', '')))}</b> {E(', '.join(x['brukar']))}</div>" for x in lagen if x.get("brukar"))
            rad = (f"<details class='elva'><summary>Startelvan inte ute än · brukar starta</summary>{lista}</details>" if lista
                   else "Startelvan inte ute än")
            return f"<div class='fmelva'>{rad}</div>"
        delar, saknas = [], []
        for x in lagen:
            namn = E(str(x.get("lag", "")))
            if not x.get("ute"):
                delar.append(f"{namn} inte ute än")
            elif not x.get("ordinarie"):
                delar.append(f"{namn} ute")
            else:
                n, k = int(x["ordinarie"]), int(x["startar"])
                delar.append(f"<span class='{'osaker' if k / n < SL.OSAKER_ANDEL else ''}'>{namn} {k} av {n} ordinarie</span>")
                if x.get("saknas"):
                    saknas.append(f"<div><b>{namn}</b> saknar {E(', '.join(x['saknas'][:5]))}</div>")
        rad = "Startelva · " + " · ".join(delar)
        return (f"<div class='fmelva'>" + (f"<details class='elva'><summary>{rad}</summary>{''.join(saknas)}</details>"
                                           if saknas else rad) + "</div>")

    # vinstchans live (plan avsnitt 58): lagens väntade mål före matchen ur Pinnacles 1X2 utan marginal och, när en
    # Unibet-fil är uppladdad, över/under 2,5 ur den (annars ligans snitt); bara i ligorna modellen prövats på
    from . import fotboll_live as FL
    fparam = FL.las_param(udata / "fotboll_live.json") or FL.las_param(NHL_LIVE.parent / "fotboll_live.json")
    try:
        fm = json.loads((udata / "fotboll_marknad.json").read_text(encoding="utf-8")).get("matcher") or []
    except (OSError, ValueError, AttributeError):
        fm = []

    def fore(m: dict, kod: str):
        fil = next((x.get("odds") for x in fm if x.get("odds") and _ts(x.get("start")) is not None
                    and abs((_ts(x["start"]) - m["start"]).total_seconds()) < 3 * 3600
                    and KO.samma_lag(str(x.get("match", "")).partition(" - ")[0], m["hemma"])), None)
        p = m.get("p") or {}
        ph, pa = (p["h"][1], p["b"][1]) if p.get("h") and p.get("b") else ((fil["ph"], fil["pa"]) if fil else (None, None))
        return FL.fore_match(fparam, kod, ph, pa, fil["po"] if fil else None)

    from . import livelage as LL
    fposter = LL.poster(udata, "fotboll", framat_h=LL.FRAMAT_H)

    def spelen(m: dict) -> list:
        """Våra spel i matchen: raderna på kortet och korten under fliken Momentum & Live bet."""
        par, ids = [], set()
        for p in fposter:
            for b in (p.get("ben") or [p]):
                h, _, a = str(b.get("match", "")).partition(" - ")
                t = _ts(b.get("start"))
                if (p["id"] not in ids and t is not None and abs((t - m["start"]).total_seconds()) <= 12 * 3600
                        and KO.samma_lag(h.strip(), m["hemma"]) and KO.samma_lag(a.strip(), m["borta"])):
                    ids.add(p["id"])
                    par.append((p, b))
        return par

    from .apifootball_ligor import har as api_har

    def x12(m: dict) -> str:
        """Vår modell mot marknaden i 1X2 (Pinnacle utan marginal), tom sträng utan priser."""
        if not m["p"]:
            return ""
        rader = ""
        for namn, i in (("Vår modell", 0), ("Marknaden", 1)):
            v = [m["p"].get(k, (None, None))[i] for k in ("h", "x", "b")]
            hogst = max((x for x in v if x is not None), default=None)
            celler = "".join(f"<span class='{'max' if x is not None and x == hogst else ''}'>{round(x * 100)} %</span>"
                             if x is not None else "<span>–</span>" for x in v)
            rader += f"<div class='f1r'><span class='f1n'>{namn}</span>{celler}</div>"
        return f"<div class='f1x2'><div class='f1r f1h'><span></span><span>1</span><span>X</span><span>2</span></div>{rader}</div>"

    def kort(m: dict) -> str:
        if not api_har(m.get("kod")):
            return enkelt(m)
        iso = m["start"].isoformat()
        par = spelen(m)
        # alla matcher följs live (2026-12-07, användarens önskemål): samma hämtning ger alla pågående matcher,
        # så det kostar inga extra anrop; tipsmatcherna syns längre efter slutsignalen
        tips = tuple(sorted(set((m.get("tips") or ([], []))[i]) | set(LM.livenamn(x))) for i, x in enumerate((m["hemma"], m["borta"])))
        attr = (f" data-hn='{E(json.dumps(list(tips[0]), ensure_ascii=False))}' data-an='{E(json.dumps(list(tips[1]), ensure_ascii=False))}'"
                f" data-hs='{E(json.dumps(LM.skilj(m['hemma'])))}' data-as='{E(json.dumps(LM.skilj(m['borta'])))}'"
                f" data-kort='{E(_kort_lag(m['hemma']))}|{E(_kort_lag(m['borta']))}'"
                f" data-farg='{E(LM.info(m['hemma'])['farg'])}|{E(LM.info(m['borta'])['farg'])}'")
        # lagens ordinarie (brukar starta), så att webbläsaren själv kan räkna "8 av 10 ordinarie" när elvan kommer
        # från Cloudflare-tjänsten (2026-12-08, användaren: startelvorna så tidigt som möjligt)
        eh, ea = elvalag(m["hemma"], m["start"]), elvalag(m["borta"], m["start"])
        if eh and ea and eh.get("ute") and ea.get("ute"):
            attr += " data-elva='1'"
        else:
            attr += f" data-ord='{E(json.dumps({'h': (eh or {}).get('brukar') or [], 'a': (ea or {}).get('brukar') or []}, ensure_ascii=False))}'"
        lam = fore(m, m.get("kod", ""))
        if lam:
            attr += f" data-vinst='{E(json.dumps({'lh': lam[0], 'la': lam[1], **FL.takter_for(fparam, m.get('kod', ''))}))}'"
        return (f"<article class='fmk mk{' tipmatch' if m.get('tips') else ''}' data-start='{E(iso)}' data-liga='{E(m.get('kod', ''))}'{attr}>"
                + matchhuvud(m["hemma"], m["borta"], iso, m.get("odds", ""), ligtag(m), spel=_spelrader(par))
                + f"<div class='mkb' hidden>{x12(m)}{elvadel(m)}{FBSTAT_HTML}</div>{_spelmall(par)}</article>")

    def ligtag(m: dict) -> str:
        # ligans namn på kortet, syns bara i de gemensamma delarna Live och Avslutade under "Alla" (2026-12-19)
        namn = (KO.FOTBOLL.get(m.get("kod", "")) or ("", ""))[1]
        return f"<span class='fmligtag'>{E(namn)}</span>" if namn else ""

    def enkelt(m: dict) -> str:
        """Enkelt matchkort för ligor utan apifootball (2026-12-14, användarens val): tid, nedräkning, lag med märken
        och vår modell mot marknaden. Ingen livescore, startelva eller Matchstatistik. Webbläsaren lägger det under
        Startade vid avspark och döljer det två timmar senare (data-utan)."""
        iso = m["start"].isoformat()
        kropp = x12(m)
        return (f"<article class='fmk mk utan' data-start='{E(iso)}' data-liga='{E(m.get('kod', ''))}' data-utan='1'>"
                + matchhuvud(m["hemma"], m["borta"], iso, m.get("odds", ""), ligtag(m), spel=_spelrader(spelen(m)))
                + (f"<div class='mkb' hidden>{kropp}</div>" if kropp else "") + "</article>")

    delar, ligor = [], []
    idag = _svensk(nu, "%Y-%m-%d")
    for kod, (_, namn) in KO.FOTBOLL.items():
        ms = sorted((v for (k, _, _), v in matcher.items() if k == kod
                     and nu - pd.Timedelta(hours=8 if v.get("tips") else 3) <= v["start"] <= nu + pd.Timedelta(hours=36)),
                    key=lambda v: v["start"])
        if ms:
            ligor.append((kod, namn, sum(1 for v in ms if _svensk(v["start"], "%Y-%m-%d") == idag)))
            # varje liga delas i Live, Kommande och Avslutade (2026-12-08, användarens önskemål); fbOrdna flyttar korten
            # mellan delarna i webbläsaren efter matchens läge, och tomma delar döljs
            grp = "".join(f"<div class='fmgrp{' live' if g == 'live' else ''}' data-g='{g}' hidden><h3 class='fmgrub'>"
                          f"{'<i class=fmpuls></i>' if g == 'live' else ''}{t}<span class='fmgn'></span></h3><div class='fmlista'>"
                          f"{''.join(kort(m) for m in ms) if g == 'kom' else ''}</div></div>"
                          for g, t in (("live", "Live"), ("kom", "Kommande"), ("start", "Startade"), ("slut", "Avslutade")))
            delar.append(f"<section class='sektion fmliga' data-liga='{E(kod)}'><div class='blkh'><h2 class='blkrub'>{E(namn)}</h2>"
                         f"<span class='blkn'>{len(ms)}</span></div>{grp}</section>")
    # ligaväljare överst (2026-12-08, användarens önskemål): en knapp per liga med antal matcher idag, "Liga (x)";
    # valet sparas i webbläsaren och gäller både Live och ligornas listor (fbOrdna)
    val = ""
    if ligor:
        knappar = ([("", "Alla", sum(n for _, _, n in ligor))] if len(ligor) > 1 else []) + ligor
        val = ("<div class='fmligval' role='group' aria-label='Liga'>" + "".join(
            f"<button type='button' class='fmlv{' vald' if i == 0 else ''}' data-liga='{E(k)}' aria-pressed='{'true' if i == 0 else 'false'}'>"
            f"{E(n)} <span class='fmlvn'>({c})</span></button>" for i, (k, n, c) in enumerate(knappar)) + "</div>")
    # under "Alla" står alla pågående matcher överst och alla avslutade sist, oavsett liga; kommande per liga
    # (2026-12-19, användarens önskemål). fbOrdna flyttar korten dit och tillbaka när en liga väljs.
    def gemensam(id_: str, grupper) -> str:
        return (f"<section class='sektion fmalla' id='{id_}' hidden>" + "".join(
            f"<div class='fmgrp{' live' if g == 'live' else ''}' data-g='{g}' hidden><h3 class='fmgrub'>"
            f"{'<i class=fmpuls></i>' if g == 'live' else ''}{t}<span class='fmgn'></span></h3><div class='fmlista'></div></div>"
            for g, t in grupper) + "</section>")
    inne = ((gemensam("fmalla-live", (("live", "Live"), ("start", "Startade"))) + "".join(delar)
             + gemensam("fmalla-slut", (("slut", "Avslutade"),))) if delar else _nasta_matchdag(ko.get("fotboll_nasta")))
    return (f"<div id='fotbollmatch' hidden>"
            f"<div class='fmtopp'>{val}<span class='nlvupd' id='fbmupd'></span></div>{inne}</div>")

# Spelansvar och källa, längst ned under Teknik på båda sporternas Statistik (användarens val 2026-12-07: ingen sidfot)
SPELANSVAR = "<p class='spelansvar'>18+ · Spelpaus.se · Stödlinjen 020-81 91 00 · Data: MoneyPuck.com</p>"


def _statistik_topp(rader: list, alla: list) -> str:
    """Statistik i samma ordning i båda sporterna: Träffar modellen? (med resultatet bredvid på datorn), veckan, uppdelat.
    Bara tipsen som visats, som i Historik (användaren 2027-01-02); resten står under Bakom kulisserna på Sammanfattning."""
    from . import statistik as ST
    from . import vecka as VK
    rader, vecka = ST.visade(rader), VK.veckoval(ST.visade(alla))
    return (f"<div class='sttva'>{ST.traff_html(rader)}{ST.resultat_html(rader)}</div>"
            + (f"<section class='blk'>{_blockrub('Veckan')}{vecka}</section>" if vecka else "") + ST.uppdelning_html(rader))


def _fotboll_statistik(udata: Path) -> str:
    """Fotbollens Statistik (2026-12-06, användarens val: en per sport): träffar modellen, uppdelat, provperioden."""
    from . import statistik as ST
    from .fotboll import DB_NAMN
    rader = ST.fotbollsrader(udata)
    alla = ST.fotbollsrader(udata, "alla") if _visa_tidigare() else rader
    fynd = _fynd_sektion(_fran_perioden(_las_skanningar(udata / DB_NAMN))) if (udata / DB_NAMN).exists() else ""
    return ("<div id='fotbollstat' hidden><div class='hero'><h1>Statistik</h1></div>"
            + _statistik_topp(rader, alla)
            + _tidigare_perioder(udata, "fotboll")
            + f"<details class='mer'><summary>Teknik</summary>{_provperiod_html(udata, sport='fotboll')}{_provperiod_html(udata, sport='fotboll', fyndbok=True)}{ST.rorelse_html(ST.visade(rader))}{fynd}{_modellkoll_html(udata, 'fotboll')}{SPELANSVAR}</details>"
            + "</div>")


def _fotboll_html(udata: Path) -> tuple[str, list]:
    """Fotbollssidan: dagens spel och en del per liga (plan avsnitt 20). Tom tills första hämtningen.

    Returnerar (html, spel för papperskassan). Fotbollsspelens id får prefixet f så att de inte krockar med hockeyns.
    """
    from zoneinfo import ZoneInfo
    from . import databas as DB
    from .dashboard_matcher import _tid
    from .fotboll import DB_NAMN, LIGOR
    huvud = "<div id='fotboll' hidden>"
    ligachips = "".join(f"<span class='chip2'>{E(n)}</span>" for _, n in LIGOR.values())
    dbp = udata / DB_NAMN
    if not dbp.exists():
        return (huvud + "<div class='hero'><h1>Fotboll</h1><div class='status-rad'><span class='pill gul'><i></i>"
                "<b>Inte igång än</b></span></div></div>" + FOTBOLL_TOM + f"<div class='ligor'>{ligachips}</div></div>"
                "<div id='fotbollhist' hidden><div class='hero'><h1>Historik</h1></div>"
                f"{_historik_perioder(_historik_fotboll(udata, []))}</div>" + _fotboll_matcher(udata, None, {})
                + _fotboll_statistik(udata)), []
    con = DB.connect(dbp)
    try:
        an = con.execute("SELECT datum, jamforda, godkanda_ben, spel FROM dagens_analys ORDER BY datum DESC LIMIT 1").fetchone()
        try:
            liga_for = dict(con.execute("SELECT event_id, liga FROM matcher").fetchall())
        except Exception:
            liga_for = {}
        jf = DB.jamforelser_for(con, an[0]) if an else pd.DataFrame()
        spel = DB.spel_for_datum(con, an[0]) if an else []
        alla_spel = DB.alla_spel(con)
        fler_1x2 = _fotboll_1x2_kommande(con)
        try:
            resultat = {r[0]: (r[1], r[2]) for r in con.execute("SELECT spel_id, status, vinst FROM resultat")}
        except Exception:
            resultat = {}
        senast = con.execute("SELECT hamtad FROM hamtningar ORDER BY id DESC LIMIT 1").fetchone()
        clv = DB.alla_clv_alla(con)
    finally:
        con.close()
    al_fotboll = _att_ladda_upp(udata, "fotboll")
    filer = _fotbollsfiler(udata, al_fotboll)
    from . import livelage as LL
    f_poster = LL.poster(udata, "fotboll", framat_h=LL.FRAMAT_H)
    pagar_n, ratt_n = _antal_pagar(f_poster, "fotboll")
    rubrik = _lagestext((int(an[3]) if an else 0) + len(filer["tips"]) + len(filer["kombos"]), ratt_n, _avgjorda_idag(f_poster, "fotboll"),
                        pagar_n, "Inget spel idag" if an else "Ingen analys körd än")
    # En statusrad (2026-12-08, som hockeyn): när sidan byggdes och nästa körning står i raden under sidhuvudet,
    # gårdagens tips under Avgjort och det som återstår att ladda upp under Att ladda upp.
    pills = []
    har_modell = not jf.empty and "p_modell" in jf.columns and jf["p_modell"].notna().any()
    if not har_modell and not jf.empty:      # utan jämförelser finns inget att kontrollera; då sägs inget om modellen
        pills.append("<span class='pill gul'><i></i>Modellen saknas: inga spel godkänns</span>")
    ut = [huvud, f"<div class='hero herodag'><h1>{E(rubrik)}</h1>"
                 + (f"<div class='status-rad'>{''.join(pills)}</div>" if pills else "")
                 + f"{_tidslinje_fotboll(filer, jf)}</div>"]
    from . import statistik as ST
    ut.append(_pagar_html(f_poster, delar="pagar"))            # 1. pågår just nu
    # alla fotbollsspel till papperskassan (status sätts när matcherna finns i resultatkällan)
    def _pk(x):
        st = resultat.get(x["id"], (None, None))[0]
        return dict(id=f"f{x['id']}", datum=x.get("datum") or (an[0] if an else ""), typ=x["typ"], odds=round(x["odds"], 3), p=round(x["p"], 4),
                    ev=round(x["ev"], 4), status=st, odds_eff=round(x["odds"], 3),
                    start=min((b.get("start") or "") for b in x["ben"]) if x["ben"] else "",
                    ben=[dict(match=f"{b['home']}–{b['away']}", val=b["val"], bolag=_bolag(b["bolag"]), odds=b["odds"],
                              rattvist=round(1 / b["p_fair"], 2)) for b in x["ben"]])
    kassaspel = [_pk(x) for x in alla_spel]
    if spel:
        kort = [_spelkort(_pk(x), i).replace("<article class='pick'", "<article class='pick fpick'", 1)
                for i, x in enumerate(spel, 1)]
        ut.append("<div class='picks'>" + "".join(kort) + "</div>")
    ut.append(filer["spel"])                 # 2. spel att ta: systemets spel, singlar och kombos
    if an:
        ut.append(_inga_spel("fotboll", bool(filer["tips"] or filer["kombos"] or spel)))
    sk_fot = _las_skanningar(dbp)
    ut.append(_just_nu_html(sk_fot))
    ut.append(_pagar_html(_efter_uppladdning(f_poster, udata, "fotboll"), delar="avgjort"))   # 3. avgjort
    ut.append(filer["uppladdning"])                           # 4. en rad, med Att ladda upp och stegen bakom
    # mätningarna ligger hopfällda sist (2026-12-06, användaren: enkelt att förstå)
    matning = _slar_vi_marknaden(clv).replace("Slår vi marknaden?", "Slår fotbollsspelen marknaden?", 1) + _fynd_sektion(sk_fot)
    mer = [matning]
    if alla_spel:
        vinst = sum(v for _, v in resultat.values())
        vunna = sum(1 for st, _ in resultat.values() if st == "vann")
        kl = "pos" if vinst > 0 else "neg" if vinst < 0 else ""
        mer.append("<section class='sektion'><div class='sekhuvud'><h2>Systemets fotbollsspel</h2><p class='sub'>Alla "
                   "föreslagna spel à 100 kr.</p></div><div class='rad'>"
                   + _kort("Resultat", f"<span class='{kl}'>{_fmt_kr(vinst)} kr</span>", "")
                   + _kort("Spel", str(len(alla_spel)), f"{len(alla_spel) - len(resultat)} öppna · {len(resultat)} avgjorda")
                   + _kort("Träff", f"{_p(vunna / len(resultat), 0)}" if resultat else "–", f"{vunna} vunna") + "</div></section>")
    if "".join(mer):
        ut.append(f"<details class='mer'><summary>Mätningar mot marknaden</summary>{''.join(mer)}</details>")
    ut.append("</div>")
    ut.append("<div id='fotbollhist' hidden><div class='hero'><h1>Historik</h1></div>"
              f"{_historik_perioder(_historik_fotboll(udata, kassaspel))}</div>")
    ut.append(_fotboll_matcher(udata, jf, liga_for, fler_1x2))
    ut.append(_fotboll_statistik(udata))
    return "".join(ut), kassaspel


def build(root: str | Path, flags_today: pd.DataFrame | None = None, combo_stats: dict | None = None,
          antal_granskade: int | None = None, antal_bevakning: int | None = None,
          user_dir: str | Path | None = None) -> str:
    """root: repot (modellens sammanfattningar i root/data). user_dir: där oddsbilder, flaggregister,
    spelbok och databas ligger (user_dir/data); standard = root."""
    from . import grafer as G
    from .clv import closing_fair_probs, ledger_clv, summarize
    from .flagging import VALIDATED, VALIDATED_PLAYER
    root = Path(root)
    data = root / "data"
    udata = Path(user_dir) / "data" if user_dir else data
    LM.ladda(udata)
    from . import kalibrering as _KAL
    _KAL.las_omladdade(udata)       # matcher som laddats upp på nytt räknas i testperioden (2026-12-19)
    from . import nhl_tider as NT
    NT.ladda(data / "raw")          # NHL:s officiella nedsläppstider för visningen (2026-12-14)
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Europe/Stockholm")).strftime("%Y-%m-%d %H:%M")

    snaps = pd.read_csv(udata / "odds_snapshots.csv") if (udata / "odds_snapshots.csv").exists() else pd.DataFrame()
    closing = closing_fair_probs(snaps) if not snaps.empty else pd.DataFrame()
    ledger = pd.read_csv(udata / "flaggor.csv") if (udata / "flaggor.csv").exists() else pd.DataFrame()
    lc = ledger_clv(ledger, closing) if not ledger.empty and not closing.empty else pd.DataFrame()
    fw = summarize(lc) if not lc.empty else {"antal_flaggor": 0}
    sb = Spelbok.load(udata / "spelbok.json")
    s = sb.sammanfattning(closing if not closing.empty else None)
    bt = _read_json(data / "backtest_sammanfattning.json") or {}
    ab = _read_json(data / "ablation_sammanfattning.json") or {}
    sp = _read_json(data / "spelarkalibrering.json") or {}
    variants = _read_json(data / "varianter.json") or []
    db = _db_data(udata)
    if antal_granskade is None:   # fristående körning: visa senaste matchdagen från fil
        last = _utan_gamla_tips(_read_json(udata / "senaste_matchdag.json") or {}, "granskad")
        if last:
            antal_granskade, antal_bevakning = last.get("antal_granskade"), last.get("antal_bevakning")
            combo_stats = last.get("combo_stats")
            flags_today = pd.DataFrame(last.get("felodds", []))

    ikon = {
        "idag": "<path d='M12 2l3 6.5 7 .8-5.2 4.8 1.4 7L12 17.8 5.8 21l1.4-7L2 9.3l7-.8z'/>",
        "matcher": "<circle cx='12' cy='12' r='9'/><path d='M3 12h18M12 3v18'/>",
        "system": "<path d='M4 20V10M10 20V4M16 20v-7M22 20H2'/>",
        "historik": "<circle cx='12' cy='12' r='9'/><path d='M12 7v5l3 2'/>",
        "lag": "<path d='M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z'/>"}
    nav = "".join(f"<a href='#{a}'><svg viewBox='0 0 24 24' aria-hidden='true'>{ikon[a]}</svg><span>{t}</span></a>"
                  for a, t in (("idag", "Dagens spel"), ("matcher", "Matcher"), ("lag", "Lag"), ("historik", "Historik"),
                               ("system", "Statistik")))   # ordningen enligt användaren 2026-12-07; Lag 2026-12-10
    nu = datetime.now(ZoneInfo("Europe/Stockholm"))
    p = [f"<!DOCTYPE html><html lang='sv'><head><meta charset='utf-8'><meta name='viewport' "
         f"content='width=device-width,initial-scale=1,viewport-fit=cover'><meta name='color-scheme' content='dark'><meta name='robots' content='noindex,nofollow'>"
         f"<meta name='felodds-byggd' content='{datetime.now(timezone.utc).isoformat(timespec='seconds')}'>"
         f"<title>Betsystem dashboard</title><meta name='theme-color' content='#0a0e13'><link rel='manifest' href='manifest.webmanifest'>"
         f"<meta name='mobile-web-app-capable' content='yes'><meta name='apple-mobile-web-app-capable' content='yes'>"
         f"<meta name='apple-mobile-web-app-status-bar-style' content='black-translucent'>"
         f"<meta name='apple-mobile-web-app-title' content='Betsystem'><link rel='apple-touch-icon' href='ikon-180.png'>"
         f"<link rel='icon' type='image/png' href='ikon-192.png'>"
         f"<script>if('serviceWorker' in navigator&&location.protocol.indexOf('http')===0)"
         f"navigator.serviceWorker.register('sw.js').catch(function(){{}});</script>"
         f"<link rel='preconnect' href='https://fonts.googleapis.com'>"
         f"<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&"
         f"family=Inter+Tight:wght@600;700;800&display=swap'><style>{_stil()}</style>"
         f"{_livemeta()}"
         f"<body><div class='viz-root'><header class='topp'><div class='toppin'><button type='button' class='laddaom' aria-label='Uppdatera sidan' title='Uppdatera'><svg viewBox='0 0 24 24' aria-hidden='true'><path d='M20 12a8 8 0 1 1-2.34-5.66'/><polyline points='20 4 20 9 15 9'/></svg></button><div class='marke'>Betsystem<span class='mdash'>dashboard</span>"
         f"</div><nav>{nav}</nav>{SPORTVALJARE}</div>@@TOPPSTATUS@@</header><main class='wrap'>"]
    system = []

    # ---- nyckeltal
    alla_clv = db["clv_alla"] if not db["clv_alla"].empty else db["clv"]
    clv_txt, clv_sub = "–", "mäts när stängningsodds hämtats"
    if not alla_clv.empty:
        from .evaluate import bootstrap_ci
        m, lo, hi = bootstrap_ci(alla_clv["clv"].to_numpy())
        clv_txt, clv_sub = f"{_p(m, 1, True)}", f"{len(alla_clv)} ben, KI {_p(lo, 1, True)} till {_p(hi, 1, True)}"
    an = db["analys"]
    from datetime import timedelta   # NHL-speldagen byter 10:00 UTC, så nattens matcher hör till kvällen före
    speldag = (datetime.now(timezone.utc) - timedelta(hours=10)).strftime("%Y-%m-%d")
    al_hockey = _att_ladda_upp(udata, "hockey")
    filer = _hockeyfiler(udata, speldag, al_hockey)
    from . import livelage as LL
    h_poster = LL.poster(udata, "hockey", framat_h=LL.FRAMAT_H)
    pagar_n, ratt_n = _antal_pagar(h_poster, "hockey")
    rubrik = _lagestext((int(an[3]) if an else 0) + len(filer["tips"]) + len(filer["kombos"]), ratt_n, _avgjorda_idag(h_poster, "hockey"),
                        pagar_n, "Inget spel idag" if an or filer["inne"] else "Ingen analys körd än")
    dagar = sb.per_dag()
    igar = f" · senaste dagen {_fmt_kr(dagar[-1]['resultat'])} kr" if dagar else ""
    idag_spel = [x for x in _picks_data(db, sb) if an and x["datum"] == an[0]]
    # En statusrad (användarens val 2026-12-07): rubriken, när sidan byggdes och nästa körning står i raden under
    # sidhuvudet; gårdagens tips syns under Avgjort och det som återstår att ladda upp under Att ladda upp.
    # Tiden blir gul efter 10 timmar och röd efter ett dygn (farskhet i KASSA_JS).
    tider_ = _korningstider(nu)
    h_tider = (f"<span class='tsm'><span class='tsupp' data-uppd='{E(datetime.now(timezone.utc).isoformat(timespec='seconds'))}'>"
               f"uppdaterad <b>{now[11:]}</b></span> · <span class='tsnasta' data-tider='{','.join(tider_)}'>"
               f"nästa {next((t for t in tider_ if t > now[11:]), tider_[0])}</span></span>")
    # anropen som återstår visas bara under Statistik → Teknik (användarens önskemål 2026-12-07)
    idag = [f"<div class='hero herodag'><h1>{E(rubrik)}</h1>{_tidslinje_hockey(db['matcher'], filer, speldag)}</div>"]
    from . import statistik as ST
    from . import vecka as VK
    hrader = ST.hockeyrader(udata)
    idag.append(_pagar_html(h_poster, delar="pagar"))          # 1. pågår just nu
    if idag_spel:                                               # 2. dagens spel: systemets spel, singlar och kombos
        idag.append("<div class='picks'>" + "".join(_spelkort(x, i) for i, x in enumerate(idag_spel, 1)) + "</div>")
    elif not an:
        idag.append("<p class='tomlage'>Ingen analys körd än: python3 scripts/dagens.py</p>")
    idag.append(filer["spel"])
    if an:
        idag.append(_inga_spel("hockey", bool(filer["tips"] or filer["kombos"] or idag_spel)))
    sk_nhl = _las_skanningar(udata / "felodds.db")
    hl_html, sk_hl = "", pd.DataFrame()       # SHL och Liiga är borttagna (plan avsnitt 42)
    sk_hockey = pd.concat([x for x in (sk_nhl, sk_hl) if not x.empty], ignore_index=True) if not (sk_nhl.empty and sk_hl.empty) else pd.DataFrame()
    idag.append(_just_nu_html(sk_nhl, sk_hl))
    idag.append(_pagar_html(_efter_uppladdning(h_poster, udata, "hockey"), delar="avgjort"))   # 3. avgjort
    # ligaväljaren (Alla/NHL) är borta: bara NHL finns i hockeyn just nu (användaren 2026-12-07)
    idag.append(filer["uppladdning"])                           # 4. en rad, med Att ladda upp och stegen bakom
    # Statistik (2026-12-06): veckan och träffar modellen först, tekniken hopfälld längst ned
    system.append("<div class='hero'><h1>Statistik</h1></div>")
    system.append(_statistik_topp(hrader, ST.hockeyrader(udata, "alla") if _visa_tidigare() else hrader))
    teknik = [_korlogg(udata)]
    kvar = db["kvar"]
    from .budget import KVOT, KORNINGAR_PER_DAG, dagar_kvar
    behov = KORNINGAR_PER_DAG * dagar_kvar(nu)
    budget_kort = _kort("Anrop kvar", "–" if kvar is None else str(kvar),
                        "" if kvar is None else f"behov resten av månaden ≈ {behov}",
                        "" if kvar is None else _mater(kvar / KVOT))
    teknik.append("<div class='kpi'>"
             + _kort("Systemets resultat", f"<span class='{'pos' if s['resultat'] > 0 else 'neg' if s['resultat'] < 0 else ''}'>"
                     f"{_fmt_kr(s['resultat'])} kr</span>", f"ROI {_p(s['roi'], 1, True)}" if s["avgjorda"] else "inga avgjorda spel")
             + _kort("Dagens spel", "–" if not an else f"{an[3]} av 3",
                     "ingen analys än" if not an else f"{an[2]} godkända ben av {an[1]} jämförda ({an[0]})")
             + budget_kort + "</div>")
    system.append(_tidigare_perioder(udata, "hockey"))
    teknik.append(_slar_vi_marknaden(alla_clv) + _fynd_sektion(_fran_perioden(sk_hockey)) + _varde_under_dygnet(udata))

    # ---- dagens spel
    ds = _dagens_spel(udata, sb)
    ds = ds.replace("<h2 id='dagens'>Dagens spel</h2>", "<div class='sekhuvud'><h2>Dagens spel</h2></div>", 1)
    system_mer = [f"<section id='dagens' class='sektion'>{ds}</section>"]

    # ---- matcher: diagram + utfällbara uträkningar
    jf, ma = db["jamf"], db["matcher"]
    from .dashboard_matcher import matchkort
    kort_html = "".join(matchkort(m, jf) for m in ma) if ma else \
        ""
    # en lista per match med oddsen på kortet; 1X2-listan och Matchrapporter är inlagda i den (användarens uppdrag 2026-12-30)
    matcher_flik = KVALL_HTML.replace("@@KORT@@", kort_html)
    matcher_flik = _kvspel(matcher_flik, h_poster + LL.poster(udata, "hockey", nu=pd.Timestamp.now(tz="UTC") + pd.Timedelta(hours=12)))

    # ---- systemets kassa (alla föreslagna spel à 100 kr), resultat från 0
    avg_n = max(1, s["avgjorda"] - s["ogiltiga"])
    kort = (_kort("Resultat", f"<span class='{'pos' if s['resultat'] > 0 else 'neg' if s['resultat'] < 0 else ''}'>"
                  f"{_fmt_kr(s['resultat'])} kr</span>", f"ROI {_p(s['roi'], 1, True)}" if s["avgjorda"] else "")
            + _kort("Spel", f"{s['antal']}", f"{s['oppna']} öppna · {s['avgjorda']} avgjorda")
            + _kort("Träff", f"{_p(s['vunna'] / avg_n, 0)}" if s["avgjorda"] else "–", f"{s['vunna']} vunna"))
    kassa_grid = ("<div class='grid2'>"
                  + _diagram("Resultat över tid", "", G.linje(sb.kurva(), ref=0.0, ref_text="0", fmt="kr", enhet=" kr",
                                                             tom="Kurvan visas när minst två spel är avgjorda."))
                  + _diagram("Resultat per dag", "", G.staplar([(d["datum"], d["resultat"]) for d in sb.per_dag()][-30:]))
                  + "</div>")
    senaste = ""
    if sb.spel:
        rows = []
        for x in sb.spel[-10:][::-1]:
            stt = {"vann": "vann", "forlorade": "förlorade", "ogiltigt": "ogiltigt"}.get(x.get("status") or "", "öppet")
            ut = "" if x.get("utfall") is None else _fmt_kr(x["utfall"])
            kl = "pos" if (x.get("utfall") or 0) > 0 else "neg" if (x.get("utfall") or 0) < 0 else ""
            rows.append(f"<tr><td>{E(_kort_datum(_svensk(x.get('tid', ''), '%Y-%m-%d')))}</td><td>{E(str(x.get('beskrivning', '')))}</td>"
                        f"<td class='num'>{x['odds']:.2f}</td><td><span class='bricka {E(stt)}'>{E(stt)}</span></td>"
                        f"<td class='num {kl}'>{ut}</td></tr>")
        senaste = ("<div class='panel'><table class='radtab spelrad'><tr><th>Dag</th><th>Spel</th><th class='num'>Odds</th><th>Status</th>"
                   "<th class='num'>Resultat</th></tr>" + "".join(rows) + "</table></div>")
    if sb.spel:          # tomma kurvor visas inte förrän systemet har haft ett spel
        teknik.append(_sektion("systemkassa", "Systemets spel", "Alla föreslagna spel à 100 kr.",
                               f"<div class='rad'>{kort}</div>{kassa_grid}{senaste}"))

    # ---- mätning
    mat = _matning(udata).replace("<h2 id='matning'>Mätning: slår vi marknaden?</h2>", "", 1)
    if not alla_clv.empty:
        pts, band = _lopande_clv(alla_clv)
        mat += ("<div class='grid2'>"
                + _diagram("Löpande CLV med 95 % intervall", "Kriteriet uppfyllt när hela bandet ligger över noll "
                           "på minst 300 ben", G.linje(pts, ref=0.0, ref_text="0", fmt="pct+", band=band))
                + _diagram("Fördelning av CLV per ben", "", G.histogram(list(alla_clv["clv"]))) + "</div>")
    system_mer.append(_sektion("matning", "Mätning i detalj", "", mat))

    # ---- modellkoll och datakontroll
    system_mer.append(_modellkoll_html(udata, "hockey"))
    system_mer.append(_datakontroll_html(root, udata).replace("<h2 id='data'>Datakontroll</h2>",
                                                     "<section id='data' class='sektion'><div class='sekhuvud'>"
                                                     "<h2>Datakontroll</h2><p class='sub'>Är dagens underlag färskt och "
                                                     "komplett?</p></div>", 1) + "</section>")

    # ---- modellen
    mod = []
    res = bt.get("resultat", {}).get(bt.get("basta_variant", ""), {})
    if res:
        el = bt.get("jamforelse_mot_elo", [None, None, None])
        mod.append("<div class='rad'>" + _kort("Modell (log loss)", f"{res['p_cal']['log_loss']:.4f}",
                                               "lägre är bättre; 1 711 osedda matcher")
                   + _kort("Elo ensam", f"{res['p_elo']['log_loss']:.4f}",
                           f"skillnad {el[0]:+.4f}, KI [{el[1]:+.4f}; {el[2]:+.4f}]" if el[0] is not None else "")
                   + _kort("Alltid hemmaseger", f"{res.get('konstant_hemmaandel', {}).get('log_loss', float('nan')):.4f}",
                           "enkel basnivå")
                   + _kort("Provade varianter", f"{len(variants)}", "räknas för multipla tester") + "</div>")
    kal = data / "kalibrering.csv"
    kal_rows = pd.read_csv(kal).to_dict("records") if kal.exists() else []
    mn = {"ml": "vinnare inkl. förlängning", "reg_1x2": "1X2 ordinarie tid", "dnb_reg": "oavgjort ingen insats"}
    namn = {"player_shots": "skott över {:g}", "player_points": "minst {:g} poäng",
            "player_assists": "minst {:g} assist", "player_goal": "minst {:g} mål"}
    pl = ", ".join(namn[f].format(l).replace(".", ",") for f, l in sorted(VALIDATED_PLAYER))
    status = ("<div class='panel'><table><tr><th>Del</th><th>Läge</th></tr>"
              f"<tr><td>Matchmarknader som får flaggas</td><td>{E(', '.join(mn.get(f, f) for f in sorted(VALIDATED)))}"
              "</td></tr>"
              f"<tr><td>Spelarlinjer som får flaggas</td><td>{E(pl)} (mot enkel basnivå, inte mot spelbolaget)</td></tr>"
              + (f"<tr><td>Faktorer (ablation)</td><td>{len(ab.get('faktorer_provade', []))} prövade; nya som klarade "
                 f"kriteriet: {E(', '.join(ab.get('nya_faktorer_som_laggs_till', [])) or 'inga')}</td></tr>" if ab else "")
              + (f"<tr><td>Spelarmodellens konstanter</td><td>{E(sp.get('parametrar', {}).get('kalla', ''))}</td></tr>"
                 if sp else "")
              + "<tr><td>Ej validerat</td><td>Totalmål (egen modell), puck line, perioder och lagmål.</td></tr>"
              "</table></div>")
    mod.append("<div class='grid2'>" + _diagram("Kalibrering (backtest, osedda matcher)",
                                                "Prickarna ska ligga nära diagonalen; staplar = 95 % intervall",
                                                G.kalibrering(kal_rows)) + status + "</div>")
    # matchdag med Kambi-filer och flaggregistret
    md = []
    if antal_granskade is not None:
        cs = combo_stats or {}
        md.append("<div class='rad'>" + _kort("Granskade marknader (Kambi-fil)", f"{antal_granskade}")
                  + _kort("Felodds", f"{0 if flags_today is None else len(flags_today)}")
                  + _kort("Bevakning", f"{antal_bevakning or 0}", "visas, flaggas inte")
                  + _kort("Kombos efter BH", f"{cs.get('antal_klarade_bh', 0)}",
                          f"av {cs.get('antal_mojliga', 0):,} möjliga".replace(",", " ")) + "</div>")
        if flags_today is not None and not flags_today.empty:
            md.append("<div class='panel'>" + flags_today.to_html(index=False, float_format=lambda v: f"{v:.3f}",
                                                                  border=0, escape=True) + "</div>")
    n_fl, clv_fl, ki_fl = fw.get("antal_flaggor", 0), fw.get("clv"), fw.get("clv_ki")
    md.append("<div class='rad'>" + _kort("Flaggor med stängningsodds (matchdag)", f"{n_fl}",
                                          "" if clv_fl is None else f"CLV {_p(clv_fl, 1, True)}, KI {_p(ki_fl[0], 1, True)} till "
                                          f"{_p(ki_fl[1], 1, True)}") + "</div>")
    system_mer.append(_sektion("modell", "Modellen", "Hur bra vår egen sannolikhetsmodell är, mätt på matcher den inte sett.",
                      "".join(mod) + "<h3>Matchdag med Kambi-filer</h3>" + "".join(md)))

    fotboll_html, fotbollsspel = _fotboll_html(udata)
    data_js = json.dumps({"picks": _picks_data(db, sb) + fotbollsspel}, ensure_ascii=False).replace("</", "<\\/")
    p.append(f"<div class='flik' id='idag'>{''.join(idag)}</div>")
    p.append(f"<div class='flik' id='historik'><div class='hero'><h1>Historik</h1></div>"
             f"{_historik_perioder(_historik_hockey(udata, _picks_data(db, sb)))}</div>")
    p.append(f"<div class='flik' id='matcher'>{matcher_flik}</div>")
    p.append("<div class='flik' id='lag'><div class='hero'><h1>Lag</h1></div><div class='lagvy' id='nhllag'></div></div>"
             "<div id='fotbolllag' hidden><div class='hero'><h1>Lag</h1></div><div class='lagvy' id='fblag'></div></div>")
    system.append("<details class='mer'><summary>Teknik</summary>" + _provperiod_html(udata, sport="hockey") + _provperiod_html(udata, sport="hockey", fyndbok=True)
                  + ST.rorelse_html(ST.visade(hrader)) + "".join(teknik + system_mer) + SPELANSVAR + "</details>")
    p.append(f"<div class='flik' id='system'>{''.join(system)}</div>")
    p.append(fotboll_html)
    frader = ST.fotbollsrader(udata)
    f_rubrik = re.search(r"<div id='fotboll' hidden><div class='hero[^']*'><h1>(.*?)</h1>", fotboll_html)
    f_rubrik = html.unescape(f_rubrik.group(1)) if f_rubrik else "Fotboll"
    p.append(_sammanfattning_html(udata, hrader, frader, h_poster, filer.get("tips"), filer.get("kombos")))
    p[0] = p[0].replace("@@TOPPSTATUS@@", _toppstatus(rubrik, f_rubrik, h_poster + LL.poster(udata, "fotboll", framat_h=LL.FRAMAT_H), h_tider,
                                                              dict(hockey=_sen_hamtning(udata, "nhl"), fotboll=_sen_hamtning(udata, "fotboll"))))
    live_js = json.dumps(LL.las(udata), ensure_ascii=False).replace("</", "<\\/")
    from . import fotboll_detalj as FD
    igar = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    fbdet_js = json.dumps({k: v for k, v in FD.las(udata).items() if str(v.get("datum") or "") >= igar},
                          ensure_ascii=False).replace("</", "<\\/")
    p.append(f"</main></div><script type='application/json' id='fdata'>{data_js}</script>"
             f"<script type='application/json' id='livedata'>{live_js}</script>"
             f"<script type='application/json' id='fbdet'>{fbdet_js}</script>"
             f"<script type='application/json' id='lagdata'>{_lagdata_js(udata)}</script>{G.JS}{_kassa_js()}"
             "</body></html>")
    return "\n".join(p)


def write(path, text) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
