"""Dashboard (statisk HTML, privat): läget i korthet, dagens flaggor, framåttest med CLV,
spelbok i övningsläge med resultatkurva, och modellens status (validerade marknader, backtest).

build(root) läser allt från filerna under root/data och returnerar HTML. Sidan fungerar utan nät
(ingen extern JavaScript eller typsnitt) och följer systemets ljusa eller mörka läge.
"""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from .spelbok import VARNING, Spelbok

E = html.escape
BOLAG = {"unibet_se": "Unibet", "atg_se": "ATG", "pinnacle": "Pinnacle", "betsson": "Betsson",
         "nordicbet": "NordicBet", "betmgm_se": "BetMGM", "expekt_se": "Nya Expekt"}


def _bolag(k: str) -> str:
    return BOLAG.get(k, k)

CSS = """
.viz-root{color-scheme:light;--surface-1:#ffffff;--page:#f4f5f7;--text-primary:#191919;--text-secondary:#666666;
 --grid:#e7e7e7;--axis:#c2c2c2;--series-1:#257de0;--series-2:#f47230;--neg:#ec4647;--border:rgba(11,11,11,.10);
 --good:#0aac23;--good-text:#006c10;--warning:#fbb315;--critical:#dc3c3d;--neutral:#9c9c9c;--shadow:0 1px 2px rgba(0,0,0,.05),
 0 4px 14px rgba(0,0,0,.04)}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
 --surface-1:#191919;--page:#0b0b0b;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;
 --series-1:#338ced;--series-2:#e76624;--neg:#eb6263;--border:rgba(255,255,255,.10);--neutral:#666666;
 --shadow:none;--good-text:#53c556}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--good-text:#53c556;--surface-1:#191919;--page:#0b0b0b;--text-primary:#efefef;
 --text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--series-1:#338ced;--series-2:#e76624;--neg:#eb6263;
 --border:rgba(255,255,255,.10);--neutral:#666666;--shadow:none}
*{box-sizing:border-box}body{margin:0}
.viz-root{background:var(--page);color:var(--text-primary);min-height:100vh;
 font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-variant-numeric:tabular-nums}
a{color:var(--series-1);text-decoration:none}a:hover{text-decoration:underline}
.topp{position:sticky;top:0;z-index:10;background:color-mix(in srgb,var(--page) 88%,transparent);
 backdrop-filter:blur(8px);border-bottom:1px solid var(--border)}
.toppin{max-width:1180px;margin:0 auto;padding:10px 24px;display:flex;align-items:center;gap:20px;flex-wrap:wrap}
.marke{font-weight:700;font-size:1.15rem;letter-spacing:-.01em}
.marke span{font-weight:400;color:var(--text-secondary);font-size:.8rem;margin-left:8px}
nav{display:flex;gap:4px;flex-wrap:wrap}
nav a{color:var(--text-secondary);padding:5px 10px;border-radius:999px;font-size:.85rem}
nav a:hover{background:var(--surface-1);color:var(--text-primary);text-decoration:none}
.wrap{max-width:1180px;margin:0 auto;padding:20px 24px 48px}
.sektion{margin-top:34px;scroll-margin-top:70px}
.sekhuvud{margin-bottom:12px}.sekhuvud h2{margin:0;font-size:1.25rem;letter-spacing:-.01em}
h2{font-size:1.25rem;margin:34px 0 10px;scroll-margin-top:70px}h3{font-size:1rem;margin:22px 0 8px}
.sub{color:var(--text-secondary);margin:4px 0 10px;font-size:.88rem}
.varning{background:var(--surface-1);border:1px solid var(--border);border-left:4px solid var(--neutral);
 padding:10px 14px;border-radius:8px;font-size:.85rem;line-height:1.5;margin:6px 0 0}
.kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin-top:18px}
.kpi .kort .tal{font-size:1.9rem}
.rad{display:flex;flex-wrap:wrap;gap:12px;margin-bottom:12px}
.kort{background:var(--surface-1);border:1px solid var(--border);border-radius:12px;padding:14px 16px;min-width:170px;
 flex:1;box-shadow:var(--shadow)}
.kort .etikett{color:var(--text-secondary);font-size:.78rem;text-transform:uppercase;letter-spacing:.04em}
.kort .tal{font-size:1.5rem;font-weight:650;margin:4px 0 2px;letter-spacing:-.01em}
.kort .liten{color:var(--text-secondary);font-size:.8rem}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:14px;margin:12px 0}
.panel{background:var(--surface-1);border:1px solid var(--border);border-radius:12px;padding:16px 18px;
 box-shadow:var(--shadow);overflow-x:auto}
.diagram .dtitel{font-weight:600;font-size:.95rem}.diagram .dunder{color:var(--text-secondary);font-size:.8rem;
 margin-bottom:8px}
.diagram svg{display:block;width:100%;height:auto;overflow:visible}
svg .ax{font-size:11px;fill:var(--text-secondary)}svg .lbl{font-size:12px;fill:var(--text-primary)}
svg .mark{cursor:default}svg .mark:hover{opacity:.8}
.tomt{color:var(--text-secondary);font-size:.85rem;padding:36px 0;text-align:center}
.status{display:inline-flex;align-items:center;gap:6px;font-weight:600}
.prick{width:10px;height:10px;border-radius:50%;display:inline-block}
table{border-collapse:collapse;width:100%;font-size:13px}
td,th{border-bottom:1px solid var(--grid);padding:7px 8px;text-align:left;vertical-align:top}
th{color:var(--text-secondary);font-weight:500;font-size:12px;text-transform:uppercase;letter-spacing:.03em}
tr:last-child td{border-bottom:none}
.mater{height:6px;background:var(--grid);border-radius:3px;overflow:hidden;margin-top:8px}
.mater > div{height:100%;background:var(--series-1);border-radius:3px}
.tip{position:fixed;pointer-events:none;background:var(--surface-1);border:1px solid var(--border);border-radius:8px;
 padding:7px 10px;font-size:12px;box-shadow:0 4px 16px rgba(0,0,0,.16);display:none;z-index:20;
 color:var(--text-secondary)}
.tip strong{font-size:14px;display:block;color:var(--text-primary)}
details{margin-top:10px;font-size:13px}summary{cursor:pointer;color:var(--text-secondary);padding:4px 0}
details.tabellvy{margin-top:4px}details.tabellvy table{margin-top:6px}
details.panel > summary{color:var(--text-primary);list-style-position:outside;margin-left:14px}
.bricka{white-space:nowrap;display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;border:1px solid var(--border)}
.bricka.vann{border-color:var(--good)}.bricka.förlorade{border-color:var(--critical)}
.bricka.vann::before,.bricka.förlorade::before,.bricka.öppet::before,.bricka.ogiltigt::before{content:"";
 display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;vertical-align:1px;background:var(--neutral)}
.bricka.vann::before{background:var(--good)}.bricka.förlorade::before{background:var(--critical)}
footer{margin-top:40px;padding-top:16px;border-top:1px solid var(--border);color:var(--text-secondary);font-size:.8rem}
small{color:var(--text-secondary)}
.viz-root{font-family:"Inter",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.kort .tal,.hero h1,.tavla .abbr,.tavla .tid,.jv{font-family:"Inter Tight","Inter",system-ui,sans-serif}
.hero{margin:22px 0 4px}.hero h1{font-size:clamp(26px,3.4vw,40px);line-height:1.08;margin:0;letter-spacing:-.02em;
 text-wrap:balance}
.match{background:var(--surface-1);border:1px solid var(--border);border-radius:14px;padding:16px 18px;margin:12px 0;
 box-shadow:var(--shadow)}
.tavla{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;gap:14px}
.tavla .lag{display:flex;align-items:center;gap:12px;min-width:0}.tavla .lag.b{justify-content:flex-end;text-align:right}
.tavla .abbr{font-weight:800;font-size:1.35rem;letter-spacing:.02em;padding:6px 10px;border-radius:10px;color:#fff}
.abbr.h{background:var(--series-1)}.abbr.a{background:var(--series-2)}
.lagnamn{font-weight:650;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rekord{color:var(--text-secondary);font-size:.8rem}
.mitt{text-align:center}.mitt .tid{font-weight:700;font-size:1.3rem}.mitt .datum{color:var(--text-secondary);font-size:.78rem}
.mrad{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:16px;align-items:end;margin-top:14px}
.sannrad{display:flex;justify-content:space-between;font-size:.88rem;margin-bottom:5px}
.sannrad .mid{color:var(--text-secondary);font-size:.78rem}
.sannbar{position:relative;display:flex;height:12px;border-radius:6px;overflow:visible;gap:2px}
.sannbar .h{background:var(--series-1);border-radius:6px 0 0 6px}.sannbar .a{background:var(--series-2);border-radius:0 6px 6px 0}
.sannbar .marknad{position:absolute;top:-5px;width:3px;height:22px;margin-left:-1.5px;background:var(--text-primary);
 border-radius:2px;box-shadow:0 0 0 2px var(--surface-1)}
.sannunder{color:var(--text-secondary);font-size:.76rem;margin-top:6px}
.bricka.ok{border-color:var(--good)}.bricka.ok::before{content:"";display:inline-block;width:7px;height:7px;
 border-radius:50%;margin-right:6px;vertical-align:1px;background:var(--good)}
.formrad{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:14px}.formrad .hoger{text-align:right}
.formrad .etikett{color:var(--text-secondary);font-size:.74rem;margin-bottom:4px}
.fr{display:inline-flex;align-items:center;justify-content:center;min-width:26px;height:22px;padding:0 4px;margin:0 2px 2px 0;
 border-radius:6px;font-size:11px;font-weight:700;border:1px solid var(--border)}
.fr.fv{background:color-mix(in srgb,var(--good) 18%,transparent);border-color:var(--good)}
.fr.ff{background:color-mix(in srgb,var(--critical) 14%,transparent);border-color:var(--critical)}
.fr.ffo{background:color-mix(in srgb,var(--warning) 18%,transparent);border-color:var(--warning)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
.chip{font-size:.78rem;padding:3px 10px;border-radius:999px;border:1px solid var(--warning);
 background:color-mix(in srgb,var(--warning) 12%,transparent)}
details.rapport{margin-top:12px;border-top:1px solid var(--grid);padding-top:6px}
details.rapport > summary{font-weight:600;color:var(--series-1)}
details.rapport h4{margin:16px 0 8px;font-size:.9rem}
.rgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:18px}
.tva{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:14px}
.jamfor .jhuvud{display:grid;grid-template-columns:1fr 2fr 1fr;color:var(--text-secondary);font-size:.72rem}
.jamfor .jhuvud span:last-child{text-align:right}
.jr{display:grid;grid-template-columns:1fr 2fr 1fr;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid var(--grid)}
.jv{font-weight:600;font-size:.92rem}.jv small{display:block;font-weight:400;color:var(--text-secondary);font-size:.72rem}
.jv.a{text-align:right}.jv.b::before{content:"● ";font-size:.6rem;vertical-align:2px}
.jv.h.b::before{color:var(--series-1)}.jv.a.b::before{color:var(--series-2)}
.jm .jl{text-align:center;font-size:.76rem;color:var(--text-secondary)}
.jbar{display:flex;height:6px;gap:2px;margin-top:3px}.jbar .h{background:var(--series-1);border-radius:3px 0 0 3px}
.jbar .a{background:var(--series-2);border-radius:0 3px 3px 0}
table.spelare td,table.spelare th,table.odds td,table.odds th{padding:5px 6px}
td.num,th.num{text-align:right;white-space:nowrap}.roll{color:var(--text-secondary);font-size:.74rem}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:1px}
.dot.h{background:var(--series-1)}.dot.a{background:var(--series-2)}
table.odds tr.godk td{background:color-mix(in srgb,var(--good) 10%,transparent)}td.liten{font-size:.74rem;color:var(--text-secondary)}
.scroll{overflow-x:auto}.mvstart{margin:4px 0 6px}ol.steg{font-size:.85rem;line-height:1.6;padding-left:20px}
@media (max-width:640px){.tavla{grid-template-columns:1fr auto 1fr;gap:6px}.lagnamn{display:none}.rekord{font-size:.7rem}
 .mrad{grid-template-columns:1fr}.formrad{grid-template-columns:1fr}.formrad .hoger{text-align:left}}
nav a.aktiv{background:var(--text-primary);color:var(--surface-1)}
nav a{font-weight:500;font-size:.9rem;padding:7px 14px}
.flik{padding-top:6px}
.hero .sub{margin-top:8px}
.picks{display:grid;gap:14px;margin:18px 0 8px}
.pick{background:var(--surface-1);border:1px solid var(--border);border-radius:16px;padding:18px 20px;box-shadow:var(--shadow);
 transition:border-color .2s}
.pick.vald{border-color:var(--good);box-shadow:0 0 0 2px color-mix(in srgb,var(--good) 35%,transparent)}
.pickhuvud{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap}
.picknr{width:26px;height:26px;border-radius:50%;background:var(--text-primary);color:var(--surface-1);display:inline-flex;
 align-items:center;justify-content:center;font-weight:700;font-size:.85rem;align-self:center}
.pickodds{font-family:"Inter Tight","Inter",sans-serif;font-size:2.1rem;font-weight:800;letter-spacing:-.02em;line-height:1}
.picktyp{color:var(--text-secondary);font-size:.85rem}.pickev{margin-left:auto;font-weight:700;color:var(--good-text,#006c10)}
ul.ben{list-style:none;padding:0;margin:12px 0 14px}
ul.ben li{display:grid;grid-template-columns:88px minmax(0,1fr) auto auto;gap:12px;align-items:baseline;padding:8px 0;
 border-top:1px solid var(--grid)}
.bm{font-weight:700}.bo{white-space:nowrap}.br{color:var(--text-secondary);font-size:.8rem;white-space:nowrap}
.pickfot{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px}
.pickfot label{display:flex;align-items:center;gap:8px;font-size:.9rem}
input.insats,input.startkassa{width:110px;font:inherit;font-size:16px;padding:9px 10px;border-radius:10px;border:1px solid var(--border);
 background:var(--page);color:var(--text-primary)}
button{font:inherit;font-weight:600;padding:10px 16px;min-height:44px;border-radius:10px;border:1px solid var(--border);
 background:var(--surface-1);color:var(--text-primary);cursor:pointer}
button.lagg{background:var(--series-1);color:#fff;border-color:transparent}
.pick.vald button.lagg{background:var(--surface-1);color:var(--text-primary);border-color:var(--border)}
button:disabled{opacity:.55;cursor:default}button:focus-visible,input:focus-visible,a:focus-visible{outline:2px solid
 var(--series-1);outline-offset:2px}
.kelly{color:var(--text-secondary);font-size:.78rem}.lagd{font-weight:600;color:var(--good-text,#006c10)}
.tomt.stort{font-size:1.05rem;padding:40px 12px;background:var(--surface-1);border:1px dashed var(--border);border-radius:16px;
 margin:18px 0}
.kompakt{background:var(--surface-1);border:1px solid var(--border);border-radius:14px;overflow:hidden}
a.krad{display:grid;grid-template-columns:56px 100px minmax(0,1fr) 48px;gap:12px;align-items:center;padding:12px 16px;
 border-bottom:1px solid var(--grid);color:var(--text-primary);text-decoration:none}a.krad:last-child{border-bottom:none}
a.krad:hover{background:var(--page);text-decoration:none}.krad .kt{color:var(--text-secondary);font-size:.85rem}
.krad .km{font-weight:700}.krad .kb{position:relative;height:8px;background:var(--series-2);border-radius:4px}
.krad .kb .h{position:absolute;left:0;top:0;bottom:0;background:var(--series-1);border-radius:4px 0 0 4px}
.krad .kb i{position:absolute;top:-5px;width:3px;height:18px;margin-left:-1.5px;background:var(--text-primary);border-radius:2px;
 box-shadow:0 0 0 2px var(--surface-1)}.krad .kp{text-align:right;font-weight:600;font-size:.9rem}
ul.minalista{list-style:none;padding:0;margin:0}
ul.minalista li{display:grid;grid-template-columns:90px minmax(0,1fr) 52px 76px 96px 80px;gap:10px;align-items:center;
 padding:9px 0;border-top:1px solid var(--grid);font-size:.85rem}
.md{color:var(--text-secondary)}.mo,.mi,.mu{text-align:right;white-space:nowrap}.mu{font-weight:700}
.minkurva svg{display:block;width:100%;height:auto}
details.installningar .panel{display:grid;gap:10px}textarea.flytt{width:100%;font:inherit;font-size:14px;border-radius:10px;
 border:1px solid var(--border);padding:8px;background:var(--page);color:var(--text-primary)}
@media (max-width:640px){ul.ben li{grid-template-columns:76px minmax(0,1fr);gap:2px 10px}.bm{white-space:nowrap}
 .bo{grid-column:2}.br{grid-column:2}
 a.krad{grid-template-columns:48px 86px minmax(0,1fr) 40px;gap:8px;padding:12px}
 ul.minalista li{grid-template-columns:1fr auto;gap:4px 10px}.md{grid-column:1/-1}.mb{grid-column:1/-1}
 .pickodds{font-size:1.8rem}}
details.korlogg{margin-top:8px}details.korlogg ul{list-style:none;padding:0;margin:6px 0 0;background:var(--surface-1);
 border:1px solid var(--border);border-radius:10px}
details.korlogg li{display:grid;grid-template-columns:90px 130px 1fr;gap:10px;padding:7px 12px;border-bottom:1px solid var(--grid);
 font-size:.82rem}details.korlogg li:last-child{border-bottom:none}.kt{color:var(--text-secondary)}.kn{font-weight:600}
@media (max-width:640px){details.korlogg li{grid-template-columns:80px 1fr}.kd{grid-column:1/-1}}
.spelkort{margin-bottom:10px;border-left:4px solid var(--series-1)}
.spelhuvud{display:flex;flex-wrap:wrap;align-items:center;gap:8px 18px;margin-bottom:6px}
.spelnr{font-weight:700;font-size:1.05rem}.speltal{color:var(--text-secondary);font-size:.88rem}
.speltal b{color:var(--text-primary);font-size:1.05rem}
@media (max-width:640px){.topp{position:static}.wrap{padding:14px 14px 40px}.kpi{grid-template-columns:1fr 1fr}
 .kpi .kort .tal{font-size:1.4rem}.kort{min-width:140px;padding:12px}}
"""


def _read_json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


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
    return f"{x:+,.0f}".replace(",", " ")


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
    p.append(f"<p class='sub'>Analys {E(datum)}: {jamf} utfall jämförda mot Pinnacle, {godk} godkända ben, "
             f"{nspel} spel (högst 3). Anrop kvar denna månad: {'–' if kvar is None else kvar}. "
             "Regler: docs/utveckling-plan.md avsnitt 11.</p>")
    idag = [x for x in alla if x["datum"] == datum]
    if not idag:
        p.append("<p>Inget spel klarar kraven idag. Det är ett giltigt svar.</p>")
    for x in idag:
        rows = "".join(f"<tr><td>{E(b['match'])}</td><td>{E(b['val'])}</td><td>{E(_bolag(b['bolag']))}</td>"
                       f"<td>{b['odds']:.2f}</td><td>{1 / b['p_fair']:.2f}</td><td>{b['ev']:+.1%}</td>"
                       f"<td>{'–' if b.get('p_modell') is None else format(b['p_modell'], '.1%')}</td></tr>"
                       for b in x["ben"])
        p.append(f"<div class='panel spelkort'><div class='spelhuvud'><span class='spelnr'>Spel {x['nr']}</span>"
                 f"<span class='bricka'>{E(x['typ'])}</span><span class='speltal'><b>{x['odds']:.2f}</b> odds</span>"
                 f"<span class='speltal'><b>{x['ev']:+.1%}</b> väntevärde (nedre {x['ev_lag']:+.1%})</span>"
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
             _kort("Resultat (papperspengar)", _fmt_kr(res), f"ROI {res / ins:+.1%}" if ins else ""))
    if not clv.empty:
        m, lo, hi = bootstrap_ci(clv["clv"].to_numpy())
        p.append(_kort("CLV mot Pinnacles stängning", f"{m:+.1%}",
                       f"{len(clv)} ben, 95 % KI {lo:+.1%} till {hi:+.1%}; kriterium: minst 300 ben, KI över 0",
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
    gs = sorted(raw.glob("nhl_goalie_starts_*.json"))
    out.append(("Målvaktsstarter (NHL)", "ok" if gs else "saknas",
                f"{gs[-1].name}, hämtad {datetime.fromtimestamp(gs[-1].stat().st_mtime):%Y-%m-%d %H:%M}" if gs
                else "kör python3 scripts/hamta_nhl.py"))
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
                txt = (f"senaste analys {h[1][:16].replace('T', ' ')} UTC, {o['event_id'].nunique()} matcher, "
                       f"anrop kvar {h[3] if h[3] is not None else '–'}")
                if saknas:
                    txt += ". " + "; ".join(saknas[:6]) + (" …" if len(saknas) > 6 else "")
                out.append(("Odds (Pinnacle, Unibet, ATG)", niva, txt))
            else:
                out.append(("Odds (Pinnacle, Unibet, ATG)", "saknas", "kör python3 scripts/dagens.py"))
            out.append(("Stängningsodds (CLV)", "ok" if st and st[0][:10] == idag.strftime("%Y-%m-%d") else "varning",
                        f"senast {st[0][:16].replace('T', ' ')} UTC" if st else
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


def _datakontroll_html(root: Path, udata: Path) -> str:
    rows = "".join(f"<tr><td>{E(d)}</td><td>{_ikon(n)}</td><td>{E(t)}</td></tr>" for d, n, t in datakontroll(root, udata))
    return ("<h2 id='data'>Datakontroll</h2><div class='panel'><table><tr><th>Underlag</th><th>Status</th>"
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
        start = str(m.get("start", ""))[:16].replace("T", " ")
        summ = (f"<b>{E(m['home'])} – {E(m['away'])}</b> <span class='sub'>{E(start)} UTC · vår modell hemmaseger "
                f"{m['p_cal']:.1%} · bästa EV {'–' if best is None else f'{best:+.1%}'}"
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
                f"{m['oavgjort_faktor']:.2f}): 1X2 i ordinarie tid {r['1']:.1%} / {r['X']:.1%} / {r['2']:.1%}; "
                f"över 5,5 mål {m['over_55']:.1%}, över 6,5 mål {m['over_65']:.1%}.</li>"
                f"<li>Hemmaseger inkl. förlängning: målmodellen {m['p_goal']:.1%}, Elo {m['p_elo']:.1%}, "
                f"sammanvägt och kalibrerat <b>{m['p_cal']:.1%}</b>.</li>"
                f"<li>Målvakter: {E(mv_txt)}.</li>"
                f"<li>Varje utfall jämförs nedan med Pinnacles pris utan marginal (marknadens rättvisa sannolikhet) "
                f"och bästa odds hos Unibet eller ATG. EV = odds × rättvis sannolikhet − 1.</li></ol>")
        rows = []
        for x in j.sort_values(["market", "outcome"]).itertuples() if not j.empty else []:
            bk = json.loads(x.alla_bolag or "{}")
            bolag = ", ".join(f"{_bolag(k)} {v:.2f}" for k, v in sorted(bk.items(), key=lambda t: _bolag(t[0])))
            status = "<b>godkänt</b>" if x.godkand else E(x.skal or "")
            rows.append(f"<tr><td>{E(_MARKNAD.get(x.market, x.market))}</td><td>{E(x.val)}</td><td>{E(bolag)}</td>"
                        f"<td>{x.odds:.2f} ({E(_bolag(x.bolag))})</td><td>{1 / x.p_fair:.2f} "
                        f"({x.p_fair:.1%})</td><td>{'–' if x.p_modell is None or pd.isna(x.p_modell) else f'{x.p_modell:.1%}'}"
                        f"</td><td>{x.ev:+.1%}</td><td>{status}</td></tr>")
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
        return _kort(namn, f"{m:+.1%}", f"{len(d)} ben, 95 % KI {lo:+.1%} till {hi:+.1%}. {st[0]}: {st[2]}. {forkl}",
                     _mater(len(d) / 300))
    return ("<h2 id='matning'>Mätning: slår vi marknaden?</h2><p class='sub'>CLV = vårt odds × Pinnacles rättvisa "
            "sannolikhet vid stängning − 1. Positivt betyder att vi fick bättre pris än marknadens slutbud, oavsett "
            "hur matchen gick. Det är det säkraste tecknet på en verklig fördel och syns mycket snabbare än "
            "vinst och förlust.</p><div class='rad'>" +
            kort("CLV, benen i dagens spel", a, "Det förregistrerade kriteriet (avsnitt 11).") +
            kort("CLV, alla godkända ben", b, "Fler mätpunkter med samma regler; redovisas separat.") + "</div>")


# ------------------------------------------------------------------ hur vi räknar
HUR_VI_RAKNAR = """<h2 id='metod'>Hur vi räknar</h2><div class='panel' style='font-size:14px;line-height:1.6'>
<p><b>1. Lagens styrka.</b> En målmodell (Poisson med Dixon–Coles-korrektion) skattar varje lags anfalls- och
försvarsstyrka och hemmafördelen ur alla tidigare matcher. Nyare matcher väger mer (halveringstid 120 dagar).
Resultatet är väntade mål i ordinarie tid för båda lagen.</p>
<p><b>2. Sannolikheter.</b> Ur de väntade målen räknas sannolikheten för varje slutresultat, och därmed för 1X2,
vinnare inklusive förlängning och totalmål. En Elo-rating vägs in, och summan kalibreras mot hur träffsäkra
prognoserna varit tidigare (walk-forward, utan att se framtiden).</p>
<p><b>3. Matchdagens information.</b> Bekräftade startmålvakter (DailyFaceoff) justerar de väntade målen utifrån
målvaktens räddningsprocent jämfört med lagets. Justeringen är inte testad bakåt och märks därför.</p>
<p><b>4. Marknadens pris.</b> Pinnacles odds med marginalen borttagen (Shin-metoden) används som marknadens rättvisa
sannolikhet p. Det är bolaget vars priser i praktiken ligger närmast verkligheten. Unibet och ATG erbjuder 1X2 i
ordinarie tid, som Pinnacle inte ger här. Då härleds p ur Pinnacles vinnarmarknad: chansen för oavgjort efter 60
minuter (vår modell, 18–26 %) dras bort, och förlängningen delas nästan lika mellan lagen. Det härledda priset får
större osäkerhet (2 procentenheter). Oavgjort jämförs aldrig.</p>
<p><b>5. Väntevärde.</b> EV = odds × p − 1. Exempel: odds 2,30 och p = 46 % ger 2,30 × 0,46 − 1 = +5,8 %.</p>
<p><b>6. Krav för ett godkänt ben.</b> EV minst +3 % hos Unibet eller ATG; att det inte bara kan vara slump bland alla
utfall vi jämför den dagen (Benjamini–Hochberg, FDR 20 %, med 1,5 procentenheters osäkerhet i p); och att vår egen
modell inte säger emot (för vinnare och 1X2).</p>
<p><b>7. Dagens spel.</b> Högst 3: singel eller dubbel med odds 2,25–3,00 och högst ett volatilt spel 5–6, aldrig två ben
från samma match. Rangordnas efter väntevärdets nedre gräns. 0 spel är ett giltigt svar.</p>
<p><b>8. Uppföljning.</b> Spelen avgörs automatiskt mot NHL:s resultat. Vinst och förlust i papperskassan svänger mycket
av slump; CLV mot Pinnacles stängning visar om metoden har en verklig fördel. Kriterium: positiv CLV med 95 %
konfidensintervall över noll på minst 300 ben.</p></div>"""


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
        try:
            t = pd.Timestamp(hamtad)
            t = (t.tz_convert(ZoneInfo("Europe/Stockholm")) if t.tzinfo else t).strftime("%d/%m %H:%M")
        except (ValueError, TypeError):
            t = str(hamtad)[:16]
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


KORTIDER = ((7, 30, "analys"), (18, 0, "uppdatering efter uppställningar"), (0, 30, "stängningsodds"))


def _nasta_korning(nu: datetime) -> str:
    from datetime import timedelta
    kand = []
    for h, m, namn in KORTIDER:
        t = nu.replace(hour=h, minute=m, second=0, microsecond=0)
        if t <= nu:
            t += timedelta(days=1)
        kand.append((t, namn))
    t, namn = min(kand)
    return f"nästa körning {t:%H:%M} ({namn})"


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
    from .odds import kelly_fraction
    ben = "".join(f"<li><span class='bm'>{E(b['match'])}</span><span class='bv'>{E(b['val'])}</span>"
                  f"<span class='bo'>{E(b['bolag'])} <b>{b['odds']:.2f}</b></span>"
                  f"<span class='br'>rättvist {b['rattvist']:.2f}</span></li>" for b in p["ben"])
    kel = kelly_fraction(p["p"], p["odds"], 0.25)
    return (f"<article class='pick' data-id='{p['id']}' data-odds='{p['odds']}' data-start='{E(p['start'])}' "
            f"data-kelly='{kel:.4f}'><div class='pickhuvud'><span class='picknr'>{nr}</span><span class='pickodds'>"
            f"{p['odds']:.2f}</span><span class='picktyp'>{E(p['typ'])}</span><span class='pickev'>"
            f"{p['ev']:+.1%} value</span></div><ul class='ben'>{ben}</ul><div class='pickfot'>"
            f"<label>Insats <input class='insats' type='number' inputmode='numeric' min='1' step='10' value='100'> kr"
            f"</label><button class='lagg' type='button'>Lägg papperspengar</button>"
            f"<span class='kelly'></span><span class='lagd' aria-live='polite'></span></div></article>")


def _kompakta_matcher(ma: list, jf: pd.DataFrame) -> str:
    from .dashboard_matcher import _tid
    if not ma:
        return ""
    rows = []
    for m in ma:
        kl, _ = _tid(m.get("start", ""))
        pin = None
        if not jf.empty:
            r = jf[(jf["event_id"] == m["event_id"]) & (jf["market"] == "h2h") & (jf["outcome"] == m["home"])]
            pin = None if r.empty else float(r["p_fair"].iloc[0])
        if m.get("p_marknad") is not None:
            pin = m["p_marknad"]
        mark = "" if pin is None else f"<i style='left:{pin * 100:.1f}%'></i>"
        rows.append(f"<a class='krad' href='#matcher'><span class='kt'>{E(kl)}</span><span class='km'>"
                    f"{E(_abbr_match(m['home'], m['away']))}</span><span class='kb'><span class='h' style='width:"
                    f"{m['p_cal'] * 100:.1f}%'></span>{mark}</span><span class='kp'>{m['p_cal']:.0%}</span></a>")
    return ("<section class='sektion'><div class='sekhuvud'><h2>Kvällens matcher</h2><p class='sub'>Stapeln = vår "
            "modells chans för hemmalaget, strecket = marknaden. Tryck för hela matchrapporten.</p></div>"
            f"<div class='kompakt'>{''.join(rows)}</div></section>")


KASSA_JS = """<script>{
const D=JSON.parse(document.getElementById('fdata').textContent);const KEY='felodds-kassa-v1';
const P=Object.fromEntries(D.picks.map(p=>[String(p.id),p]));
function ladda(){try{const s=JSON.parse(localStorage.getItem(KEY));if(s&&s.val)return s;}catch(e){}return{start:10000,val:{}};}
function spara(s){try{localStorage.setItem(KEY,JSON.stringify(s));return true;}catch(e){return false;}}
let S=ladda();
const kr=v=>Math.round(v).toLocaleString('sv-SE')+' kr';
const pm=v=>(v>=0?'+':'−')+Math.abs(Math.round(v)).toLocaleString('sv-SE')+' kr';
function utfall(id,v){const p=P[id];if(!p||!p.status)return null;if(p.status==='vann')return v.insats*(p.odds_eff-1);
 if(p.status==='forlorade')return -v.insats;return 0;}
function lage(){let res=0,oppet=0,ins=0,n=0,vunna=0;const kurva=[];
 const lista=Object.entries(S.val).sort((a,b)=>(P[a[0]]?.datum||'').localeCompare(P[b[0]]?.datum||''));
 for(const [id,v] of lista){const u=utfall(id,v);if(u===null){oppet+=v.insats;continue;}
  res+=u;n++;if(u>0)vunna++;if(P[id]?.status!=='ogiltigt')ins+=v.insats;kurva.push([P[id]?.datum||'',S.start+res]);}
 return{kassa:S.start+res,res,oppet,ins,n,vunna,kurva,lista,ledigt:S.start+res-oppet};}
function startat(p){return p.start&&new Date(p.start)<=new Date();}
function ritaKort(){const L=lage();document.querySelectorAll('article.pick').forEach(el=>{const id=el.dataset.id,p=P[id];
 const knapp=el.querySelector('.lagg'),inp=el.querySelector('.insats'),txt=el.querySelector('.lagd'),
 kel=el.querySelector('.kelly');const v=S.val[id];
 kel.textContent='kvarts-Kelly: '+kr(Math.max(0,L.ledigt)*parseFloat(el.dataset.kelly))+' (simulering)';
 if(v){el.classList.add('vald');inp.value=v.insats;inp.disabled=true;knapp.textContent=startat(p)?'Lagt':'Ångra';
  knapp.disabled=!!startat(p);txt.textContent='Lagt '+kr(v.insats);}
 else{el.classList.remove('vald');inp.disabled=!!startat(p);knapp.disabled=!!startat(p);
  knapp.textContent=startat(p)?'Matchen har startat':'Lägg papperspengar';txt.textContent='';}});}
document.querySelectorAll('article.pick .lagg').forEach(b=>b.addEventListener('click',()=>{
 const el=b.closest('article.pick'),id=el.dataset.id,inp=el.querySelector('.insats'),txt=el.querySelector('.lagd');
 if(S.val[id]){delete S.val[id];}else{const ins=Math.round(parseFloat(inp.value));const L=lage();
  if(!(ins>0)){txt.textContent='Ange en insats över 0.';return;}
  if(ins>L.ledigt){txt.textContent='Det finns bara '+kr(L.ledigt)+' ledigt i kassan.';return;}
  S.val[id]={insats:ins,tid:new Date().toISOString()};}
 if(!spara(S))txt.textContent='Webbläsaren tillåter inte sparande här; valet gäller bara tills sidan stängs.';
 ritaKort();ritaKassa();}));
function el(t,c,txt){const e=document.createElement(t);if(c)e.className=c;if(txt!==undefined)e.textContent=txt;return e;}
function ritaKurva(box,kurva){box.replaceChildren();if(kurva.length<2){box.append(el('div','tomt',
 'Kurvan visas när minst två av dina spel är avgjorda.'));return;}
 const W=680,H=220,L=56,R=60,T=12,B=26,vals=kurva.map(k=>k[1]).concat([S.start]);
 let lo=Math.min(...vals),hi=Math.max(...vals);const pad=(hi-lo)*.1||100;lo-=pad;hi+=pad;
 const x=i=>L+(W-L-R)*i/(kurva.length-1),y=v=>T+(H-T-B)*(hi-v)/(hi-lo),ns='http://www.w3.org/2000/svg';
 const svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 '+W+' '+H);
 const add=(n,a,t)=>{const e=document.createElementNS(ns,n);for(const k in a)e.setAttribute(k,a[k]);if(t)e.textContent=t;svg.append(e);return e;};
 for(let k=0;k<=3;k++){const v=lo+(hi-lo)*k/3;add('line',{x1:L,x2:W-R,y1:y(v),y2:y(v),stroke:'var(--grid)'});
  add('text',{x:L-8,y:y(v)+4,'text-anchor':'end',class:'ax'},Math.round(v).toLocaleString('sv-SE'));}
 add('line',{x1:L,x2:W-R,y1:y(S.start),y2:y(S.start),stroke:'var(--axis)','stroke-dasharray':'4 3'});
 add('text',{x:W-R+6,y:y(S.start)+4,class:'ax'},'start');
 add('polyline',{points:kurva.map((k,i)=>x(i)+','+y(k[1])).join(' '),fill:'none',stroke:'var(--series-1)','stroke-width':2,
  'stroke-linejoin':'round','stroke-linecap':'round'});
 const sist=kurva[kurva.length-1];add('circle',{cx:x(kurva.length-1),cy:y(sist[1]),r:4,fill:'var(--series-1)'});
 add('text',{x:x(kurva.length-1)+8,y:y(sist[1])+4,class:'lbl'},Math.round(sist[1]).toLocaleString('sv-SE'));
 add('text',{x:L,y:H-6,class:'ax'},kurva[0][0]);add('text',{x:W-R,y:H-6,'text-anchor':'end',class:'ax'},sist[0]);
 box.append(svg);}
function ritaKassa(){const L=lage(),k=document.getElementById('minkassa');if(!k)return;
 k.querySelector('[data-k=kassa]').textContent=kr(L.kassa);
 k.querySelector('[data-k=kassasub]').textContent='start '+kr(S.start)+(L.oppet?' · '+kr(L.oppet)+' i öppna spel':'');
 k.querySelector('[data-k=res]').textContent=pm(L.res);
 k.querySelector('[data-k=roi]').textContent=L.ins?('ROI '+(L.res/L.ins*100).toFixed(1).replace('.',',')+' %'):'inga avgjorda spel än';
 k.querySelector('[data-k=spel]').textContent=String(Object.keys(S.val).length);
 k.querySelector('[data-k=spelsub]').textContent=L.n+' avgjorda · '+L.vunna+' vunna';
 ritaKurva(k.querySelector('.minkurva'),L.kurva);
 const ul=k.querySelector('.minalista');ul.replaceChildren();
 const lista=L.lista.slice().reverse();if(!lista.length)ul.append(el('li','tomt','Du har inte lagt några papperspengar än. Gå till Idag och välj spel.'));
 for(const [id,v] of lista){const p=P[id];const li=el('li');const u=utfall(id,v);
  const st=!p?'okänt':(!p.status?'öppet':({vann:'vann',forlorade:'förlorade',ogiltigt:'ogiltigt'}[p.status]));
  li.append(el('span','md',p?p.datum:''),el('span','mb',p?p.ben.map(b=>b.match+': '+b.val).join(' + '):'(spelet finns inte längre)'),
   el('span','mo',p?p.odds.toFixed(2):''),el('span','mi',kr(v.insats)),el('span','bricka '+st,st),
   el('span','mu',u===null?'':pm(u)));ul.append(li);}
 const si=k.querySelector('.startkassa');if(document.activeElement!==si)si.value=S.start;}
const k=document.getElementById('minkassa');
if(k){k.querySelector('.startkassa').addEventListener('change',e=>{const v=Math.round(parseFloat(e.target.value));
  if(v>0){S.start=v;spara(S);ritaKassa();ritaKort();}});
 const nb=k.querySelector('.nollstall');nb.addEventListener('click',()=>{if(nb.dataset.steg!=='1'){nb.dataset.steg='1';
  nb.textContent='Säker? Tryck igen för att radera alla dina papperspengar';return;}S={start:S.start,val:{}};spara(S);
  nb.dataset.steg='';nb.textContent='Nollställ min kassa';ritaKassa();ritaKort();});
 k.querySelector('.exportera').addEventListener('click',async()=>{const t=k.querySelector('.flytt');t.value=JSON.stringify(S);
  try{await navigator.clipboard.writeText(t.value);k.querySelector('.flyttinfo').textContent='Kopierat. Klistra in på den andra enheten och tryck Importera.';}
  catch(e){t.select();k.querySelector('.flyttinfo').textContent='Markera texten och kopiera den.';}});
 k.querySelector('.importera').addEventListener('click',()=>{try{const s=JSON.parse(k.querySelector('.flytt').value);
  if(!s||typeof s.val!=='object'||!(s.start>0))throw 0;S={start:s.start,val:s.val};spara(S);ritaKassa();ritaKort();
  k.querySelector('.flyttinfo').textContent='Importerat.';}catch(e){k.querySelector('.flyttinfo').textContent='Texten kunde inte läsas.';}});}
function visaFlik(){const h=(location.hash||'#idag').slice(1);const f=['idag','kassa','matcher','system'].includes(h)?h:
 (document.getElementById(h)?.closest('.flik')?.id||'idag');document.querySelectorAll('.flik').forEach(x=>x.hidden=x.id!==f);
 document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('aktiv',a.getAttribute('href')==='#'+f));}
window.addEventListener('hashchange',visaFlik);visaFlik();ritaKort();ritaKassa();
}</script>"""


MIN_KASSA_HTML = """<section class='sektion' id='minkassa'><div class='sekhuvud'><h2>Min papperskassa</h2><p class='sub'>
Bara spelen du själv har valt på fliken Idag. Sparas i den här webbläsaren. Låtsaspengar.</p></div>
<div class='kpi'><div class='kort'><div class='etikett'>Kassa</div><div class='tal' data-k='kassa'>–</div>
<div class='liten' data-k='kassasub'></div></div><div class='kort'><div class='etikett'>Resultat</div>
<div class='tal' data-k='res'>–</div><div class='liten' data-k='roi'></div></div><div class='kort'><div class='etikett'>
Mina spel</div><div class='tal' data-k='spel'>0</div><div class='liten' data-k='spelsub'></div></div></div>
<div class='panel diagram' style='margin-top:12px'><div class='dtitel'>Min kassa över tid</div><div class='minkurva'></div></div>
<div class='panel' style='margin-top:12px'><div class='dtitel' style='font-weight:600;margin-bottom:6px'>Mina spel</div>
<ul class='minalista'></ul></div>
<details class='installningar'><summary>Inställningar</summary><div class='panel'>
<label>Startkassa <input class='startkassa' type='number' inputmode='numeric' min='1' step='100'> kr</label>
<p class='sub'>Flytta din kassa till en annan enhet (t.ex. från datorn till mobilen):</p>
<button class='exportera' type='button'>Kopiera min kassa</button> <button class='importera' type='button'>Importera</button>
<textarea class='flytt' rows='3' placeholder='Klistra in här för att importera'></textarea><p class='sub flyttinfo'></p>
<button class='nollstall' type='button'>Nollställ min kassa</button></div></details></section>"""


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
        last = _read_json(udata / "senaste_matchdag.json") or {}
        if last:
            antal_granskade, antal_bevakning = last.get("antal_granskade"), last.get("antal_bevakning")
            combo_stats = last.get("combo_stats")
            flags_today = pd.DataFrame(last.get("felodds", []))

    nav = "".join(f"<a href='#{a}'>{t}</a>" for a, t in (
        ("idag", "Idag"), ("kassa", "Min kassa"), ("matcher", "Matcher"), ("system", "System")))
    nu = datetime.now(ZoneInfo("Europe/Stockholm"))
    p = [f"<!DOCTYPE html><html lang='sv'><head><meta charset='utf-8'><meta name='viewport' "
         f"content='width=device-width,initial-scale=1'><meta name='robots' content='noindex,nofollow'>"
         f"<title>felodds – dashboard</title><link rel='preconnect' href='https://fonts.googleapis.com'>"
         f"<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&"
         f"family=Inter+Tight:wght@600;700;800&display=swap'><style>{CSS}</style></head>"
         f"<body><div class='viz-root'><header class='topp'><div class='toppin'><div class='marke'>felodds"
         f"<span>NHL · papperspengar</span></div><nav>{nav}</nav></div></header><main class='wrap'>"]
    system = [f"<p class='varning'>{E(VARNING)} <b>Ingen edge är bevisad.</b> Allt här är papperspengar tills "
              "mätningen visar positiv CLV med konfidensintervall över noll på minst 300 ben (förregistrerat).</p>"]

    # ---- nyckeltal
    alla_clv = db["clv_alla"] if not db["clv_alla"].empty else db["clv"]
    clv_txt, clv_sub = "–", "mäts när stängningsodds hämtats"
    if not alla_clv.empty:
        from .evaluate import bootstrap_ci
        m, lo, hi = bootstrap_ci(alla_clv["clv"].to_numpy())
        clv_txt, clv_sub = f"{m:+.1%}", f"{len(alla_clv)} ben, KI {lo:+.1%} till {hi:+.1%}"
    an = db["analys"]
    if an and an[3]:
        rubrik = f"{an[3]} spel klarar kraven idag"
    elif an:
        rubrik = "Inget spel klarar kraven idag – och det är ett giltigt svar"
    else:
        rubrik = "Ingen analys körd än"
    dagar = sb.per_dag()
    igar = f" · senaste dagen {_fmt_kr(dagar[-1]['resultat'])} kr" if dagar else ""
    idag_spel = [x for x in _picks_data(db, sb) if an and x["datum"] == an[0]]
    idag = [f"<div class='hero'><h1>{E(rubrik)}</h1><p class='sub'>Uppdaterad {now} · {E(_nasta_korning(nu))}"
            + (f" · {an[1]} utfall i {len(db['matcher'])} matcher jämförda mot marknadens rättvisa pris" if an else "")
            + "</p></div>"]
    if idag_spel:
        idag.append("<div class='picks'>" + "".join(_spelkort(x, i) for i, x in enumerate(idag_spel, 1)) + "</div>")
        idag.append("<p class='sub'>Välj själv vilka spel du vill lägga papperspengar på. Lagda spel avgörs automatiskt "
                    "nästa morgon och syns under Min kassa. Ingen edge är bevisad.</p>")
    elif an:
        idag.append("<div class='tomt stort'>Inget erbjuder tillräckligt value idag. Vi väntar hellre än spelar för att "
                    "spela.</div>")
    else:
        idag.append("<div class='tomt stort'>Ingen analys körd än: python3 scripts/dagens.py</div>")
    idag.append(_kompakta_matcher(db["matcher"], db["jamf"]))
    system.append(f"<div class='hero'><h1>Systemet</h1><p class='sub'>{E(igar.strip(' ·'))}</p>{_korlogg(udata)}</div>")
    system.append("<div class='kpi'>"
             + _kort("Papperskassa", f"{s['kassa']:,.0f} kr".replace(",", " "),
                     f"{_fmt_kr(s['resultat'])} kr sedan start ({s['roi']:+.1%} ROI)")
             + _kort("Dagens spel", "–" if not an else f"{an[3]} av 3",
                     "ingen analys än" if not an else f"{an[2]} godkända ben av {an[1]} jämförda ({an[0]})")
             + _kort("CLV mot marknaden", clv_txt, clv_sub)
             + _kort("Anrop kvar (Odds API)", "–" if db["kvar"] is None else str(db["kvar"]), "av 500 per månad")
             + "</div>")

    # ---- dagens spel
    ds = _dagens_spel(udata, sb)
    ds = ds.replace("<h2 id='dagens'>Dagens spel</h2>", "<div class='sekhuvud'><h2>Dagens spel</h2></div>", 1)
    system.append(f"<section id='dagens' class='sektion'>{ds}</section>")

    # ---- matcher: diagram + utfällbara uträkningar
    jf, ma = db["jamf"], db["matcher"]
    hrad = []
    for m in ma:
        pin = None
        if not jf.empty:
            r = jf[(jf["event_id"] == m["event_id"]) & (jf["market"] == "h2h") & (jf["outcome"] == m["home"])]
            pin = None if r.empty else float(r["p_fair"].iloc[0])
        if m.get("p_marknad") is not None:
            pin = m["p_marknad"]
        hrad.append((_abbr_match(m["home"], m["away"]), m["p_cal"], pin))
    evr = []
    if not jf.empty:
        for r in jf.sort_values("ev", ascending=False).head(10).itertuples():
            kort_val = r.val.replace(" (inkl. förlängning)", "").replace(" i ordinarie tid", " (ord.)")
            evr.append((f"{_abbr_match(*r.match.split(' - ', 1))}: {kort_val}"[:40], float(r.ev), bool(r.godkand)))
    grid = ("<div class='grid2'>"
            + _diagram("Hemmaseger: vår modell mot marknaden", "Stor skillnad = antingen felodds eller modellfel",
                       G.hantel(hrad))
            + _diagram("Dagens högsta väntevärden", "Bästa odds hos Unibet/ATG mot Pinnacles rättvisa pris",
                       G.ev_staplar(evr)) + "</div>")
    from .dashboard_matcher import matchkort
    kort_html = "".join(matchkort(m, jf) for m in ma) if ma else \
        "<p class='sub'>Visas efter första körningen av scripts/dagens.py.</p>"
    matcher_flik = _sektion("matcherna", "Dagens matcher", "Tryck på Matchrapport för lagjämförelse, spelare, "
                            "målvakter, odds och hela uträkningen. Blått = hemmalaget, orange = bortalaget.",
                            kort_html + grid)

    # ---- papperskassa
    kurva = [(d, sb.startkassa + v) for d, v in sb.kurva()]
    kort = (_kort("Kassa", f"{s['kassa']:,.0f} kr".replace(",", " "), f"start {s['startkassa']:,.0f} kr".replace(",", " "))
            + _kort("Spel", f"{s['antal']}", f"{s['oppna']} öppna · {s['avgjorda']} avgjorda · {s['ogiltiga']} ogiltiga")
            + _kort("Träffprocent", f"{s['vunna'] / max(1, s['avgjorda'] - s['ogiltiga']):.0%}" if s["avgjorda"] else "–",
                    f"{s['vunna']} vunna")
            + _kort("Resultat", f"{_fmt_kr(s['resultat'])} kr", f"ROI {s['roi']:+.1%}" + (
                "" if not s.get("roi_ki") else f", KI {s['roi_ki'][0]:+.0%} till {s['roi_ki'][1]:+.0%}")))
    if s.get("forlustgrans"):
        kort += _kort("Förlustgräns", f"{s['varsta_forlust']:,.0f} / {s['forlustgrans']:,.0f}".replace(",", " "),
                      "värsta möjliga förlust just nu", _mater(s["varsta_forlust"] / s["forlustgrans"]))
    kassa_grid = ("<div class='grid2'>"
                  + _diagram("Kassa över tid", "Hypotetiska kronor efter varje avgjort spel",
                             G.linje(kurva, ref=sb.startkassa, ref_text="start", fmt="kr", enhet=" kr",
                                     tom="Kurvan visas när minst två spel är avgjorda."))
                  + _diagram("Resultat per dag", "Blått = plus, rött = minus",
                             G.staplar([(d["datum"], d["resultat"]) for d in sb.per_dag()][-30:])) + "</div>")
    senaste = ""
    if sb.spel:
        rows = []
        for i, x in list(enumerate(sb.spel))[-20:][::-1]:
            stt = {"vann": "vann", "forlorade": "förlorade", "ogiltigt": "ogiltigt"}.get(x.get("status") or "", "öppet")
            ut = "" if x.get("utfall") is None else _fmt_kr(x["utfall"])
            rows.append(f"<tr><td>{E(str(x.get('tid', ''))[:10])}</td><td>{E(str(x.get('beskrivning', '')))}</td>"
                        f"<td>{x['odds']:.2f}</td><td>{x['insats']:.0f}</td><td><span class='bricka {E(stt)}'>{E(stt)}"
                        f"</span></td><td>{ut}</td></tr>")
        senaste = ("<details open><summary>Senaste 20 spelen</summary><div class='panel'><table><tr><th>Tillagt</th>"
                   "<th>Spel</th><th>Odds</th><th>Insats</th><th>Status</th><th>Utfall</th></tr>" + "".join(rows)
                   + "</table></div></details>")
    k = s["kelly"]
    kelly = (f"<p class='varning'><b>Simulering, kvarts-Kelly:</b> en bank på {k['startbank']:.0f} hade blivit "
             f"{k['slutbank']:.0f} efter {k['antal']} avgjorda spel. {E(k['varning'])}</p>") if k["antal"] else ""
    system.append(_sektion("systemkassa", "Systemets kassa", "Alla föreslagna spel à 100 kr, oavsett vad du valt. "
                           "Det är systemets egen mätning.",
                      f"<div class='rad'>{kort}</div>{kassa_grid}{_per_dag_html(sb)}{senaste}{kelly}"))

    # ---- mätning
    mat = _matning(udata).replace("<h2 id='matning'>Mätning: slår vi marknaden?</h2>", "", 1)
    if not alla_clv.empty:
        pts, band = _lopande_clv(alla_clv)
        mat += ("<div class='grid2'>"
                + _diagram("Löpande CLV med 95 % intervall", "Kriteriet uppfyllt när hela bandet ligger över noll "
                           "på minst 300 ben", G.linje(pts, ref=0.0, ref_text="0", fmt="pct+", band=band))
                + _diagram("Fördelning av CLV per ben", "", G.histogram(list(alla_clv["clv"]))) + "</div>")
    system.append(_sektion("matning", "Mätning: slår vi marknaden?", "", mat))

    # ---- datakontroll
    system.append(_datakontroll_html(root, udata).replace("<h2 id='data'>Datakontroll</h2>",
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
                                          "" if clv_fl is None else f"CLV {clv_fl:+.1%}, KI {ki_fl[0]:+.1%} till "
                                          f"{ki_fl[1]:+.1%}") + "</div>")
    system.append(_sektion("modell", "Modellen", "Hur bra vår egen sannolikhetsmodell är, mätt på matcher den inte sett.",
                      "".join(mod) + "<h3>Matchdag med Kambi-filer</h3>" + "".join(md)))

    system.append(HUR_VI_RAKNAR.replace("<h2 id='metod'>Hur vi räknar</h2>",
                                   "<section id='metod' class='sektion'><div class='sekhuvud'><h2>Hur vi räknar</h2>"
                                   "</div>", 1) + "</section>")
    data_js = json.dumps({"picks": _picks_data(db, sb)}, ensure_ascii=False).replace("</", "<\\/")
    p.append(f"<div class='flik' id='idag'>{''.join(idag)}</div>")
    p.append(f"<div class='flik' id='kassa'>{MIN_KASSA_HTML}</div>")
    p.append(f"<div class='flik' id='matcher'>{matcher_flik}</div>")
    p.append(f"<div class='flik' id='system'>{''.join(system)}</div>")
    p.append("<footer>Data: MoneyPuck.com (krediteras enligt villkoren), NHL.com, The Odds API, DailyFaceoff (sidor du "
             "sparat). Privat analys, ingen spelrådgivning. 18+ · Spelpaus.se · Stödlinjen 020-81 91 00</footer>")
    p.append(f"</main></div><script type='application/json' id='fdata'>{data_js}</script>{G.JS}{KASSA_JS}"
             "</body></html>")
    return "\n".join(p)


def write(path, text) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
