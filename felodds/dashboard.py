"""Dashboard (statisk HTML, privat): läget i korthet, dagens flaggor, framåttest med CLV,
spelbok i övningsläge med resultatkurva, och modellens status (validerade marknader, backtest).

build(root) läser allt från filerna under root/data och returnerar HTML. Sidan fungerar utan nät
(ingen extern JavaScript eller typsnitt) och följer systemets ljusa eller mörka läge.
"""
from __future__ import annotations

import html
import json
import math
from datetime import datetime
from pathlib import Path

import pandas as pd

from .spelbok import VARNING, Spelbok

E = html.escape

CSS = """
.viz-root{color-scheme:light;--surface-1:#ffffff;--page:#f9f9f9;--text-primary:#191919;--text-secondary:#666666;
 --grid:#e7e7e7;--axis:#c2c2c2;--series-1:#257de0;--border:rgba(11,11,11,.10);--good:#0aac23;--warning:#fbb315;
 --critical:#dc3c3d;--good-text:#006c10;--neutral:#9c9c9c}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
 --surface-1:#191919;--page:#0b0b0b;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;
 --series-1:#338ced;--border:rgba(255,255,255,.10);--good-text:#53c556;--neutral:#666666}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;--surface-1:#191919;--page:#0b0b0b;--text-primary:#efefef;
 --text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;--series-1:#338ced;--border:rgba(255,255,255,.10);
 --good-text:#53c556;--neutral:#666666}
body{margin:0}
.viz-root{background:var(--page);color:var(--text-primary);font-family:system-ui,-apple-system,"Segoe UI",sans-serif;
 min-height:100vh;padding:2rem;box-sizing:border-box}
.wrap{max-width:1120px;margin:0 auto}
h1{margin:0 0 .25rem;font-size:1.6rem}h2{font-size:1.1rem;margin:2rem 0 .75rem}
.sub{color:var(--text-secondary);margin:0 0 1rem;font-size:.9rem}
.varning{background:var(--surface-1);border:1px solid var(--border);border-left:4px solid var(--neutral);
 padding:10px 14px;border-radius:6px;font-size:.9rem;line-height:1.45}
.rad{display:flex;flex-wrap:wrap;gap:10px}
.kort{background:var(--surface-1);border:1px solid var(--border);border-radius:8px;padding:12px 16px;min-width:170px;flex:1}
.kort .etikett{color:var(--text-secondary);font-size:.8rem}
.kort .tal{font-size:1.55rem;font-weight:600;font-variant-numeric:tabular-nums;margin:2px 0}
.kort .liten{color:var(--text-secondary);font-size:.78rem}
.status{display:inline-flex;align-items:center;gap:6px;font-weight:600}
.prick{width:10px;height:10px;border-radius:50%;display:inline-block}
.panel{background:var(--surface-1);border:1px solid var(--border);border-radius:8px;padding:14px 16px}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
td,th{border-bottom:1px solid var(--grid);padding:5px 6px;text-align:left;vertical-align:top}
th{color:var(--text-secondary);font-weight:500}
.mater{height:8px;background:var(--grid);border-radius:4px;overflow:hidden;margin-top:6px}
.mater > div{height:100%;background:var(--text-secondary);border-radius:4px}
.chart{position:relative}
.chart svg{display:block;width:100%;height:auto}
.tip{position:absolute;pointer-events:none;background:var(--surface-1);border:1px solid var(--border);border-radius:6px;
 padding:6px 8px;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,.12);display:none;white-space:nowrap}
.tip strong{font-size:14px;display:block}
details{margin-top:8px;font-size:13px}summary{cursor:pointer;color:var(--text-secondary)}
small{color:var(--text-secondary)}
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


# ------------------------------------------------------------------ resultatkurva
def _nice_step(raw: float) -> float:
    """Jämnt skalsteg (1, 2, 2,5 eller 5 gånger en tiopotens) för y-axeln."""
    k = 10 ** math.floor(math.log10(raw))
    return next(m * k for m in (1, 2, 2.5, 5, 10) if m * k >= raw)


def chart_svg(kurva: list[tuple[str, float]]) -> str:
    """Kumulativt resultat (en serie) med nollinje, hårkors och tooltip, samt tabellvy."""
    if len(kurva) < 2:
        return "<p class='sub'>Resultatkurvan visas när minst två övningsspel är avgjorda.</p>"
    W, H, L, R, T, B = 760, 240, 56, 64, 14, 30
    ys = [v for _, v in kurva] + [0.0]
    step = _nice_step((max(ys) - min(ys)) / 4 or 1.0)
    lo, hi = math.floor(min(ys) / step) * step, math.ceil(max(ys) / step) * step
    if hi == lo:
        hi = lo + step
    n = len(kurva)
    x = lambda i: L + (W - L - R) * i / (n - 1)
    y = lambda v: T + (H - T - B) * (hi - v) / (hi - lo)
    ticks = [lo + step * k for k in range(int(round((hi - lo) / step)) + 1)]
    g = [f"<line x1='{L}' x2='{W - R}' y1='{y(t):.1f}' y2='{y(t):.1f}' stroke='var(--grid)' stroke-width='1'/>"
         f"<text x='{L - 8}' y='{y(t) + 4:.1f}' text-anchor='end' font-size='11' fill='var(--text-secondary)'>"
         f"{t:,.0f}</text>".replace(",", " ") for t in ticks]
    zero = (f"<line x1='{L}' x2='{W - R}' y1='{y(0):.1f}' y2='{y(0):.1f}' stroke='var(--axis)' stroke-width='1.5'/>")
    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, (_, v) in enumerate(kurva))
    first, last = kurva[0][0], kurva[-1][0]
    xl = (f"<text x='{L}' y='{H - 8}' font-size='11' fill='var(--text-secondary)'>{E(first)}</text>"
          f"<text x='{W - R}' y='{H - 8}' text-anchor='end' font-size='11' fill='var(--text-secondary)'>{E(last)}</text>")
    end = (f"<circle cx='{x(n - 1):.1f}' cy='{y(kurva[-1][1]):.1f}' r='4' fill='var(--series-1)' "
           f"stroke='var(--surface-1)' stroke-width='2'/>"
           f"<text x='{x(n - 1) + 9:.1f}' y='{y(kurva[-1][1]) + 4:.1f}' text-anchor='start' font-size='12' "
           f"fill='var(--text-primary)'>{_fmt_kr(kurva[-1][1])}</text>")
    data = json.dumps([{"d": d, "v": v} for d, v in kurva]).replace("</", "<\\/")
    svg = (f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='Kumulativt resultat i övningsspelboken'>"
           + "".join(g) + zero + xl +
           f"<polyline points='{pts}' fill='none' stroke='var(--series-1)' stroke-width='2' stroke-linejoin='round' "
           f"stroke-linecap='round'/>" + end +
           f"<line id='hk' y1='{T}' y2='{H - B}' stroke='var(--axis)' stroke-width='1' visibility='hidden'/>"
           f"<circle id='hp' r='5' fill='var(--series-1)' stroke='var(--surface-1)' stroke-width='2' visibility='hidden'/>"
           f"<rect id='hit' x='{L}' y='{T}' width='{W - L - R}' height='{H - T - B}' fill='transparent'/></svg>")
    rows = "".join(f"<tr><td>{i + 1}</td><td>{E(d)}</td><td>{_fmt_kr(v)}</td></tr>" for i, (d, v) in enumerate(kurva))
    js = f"""<script>(function(){{
const D={data},W={W},L={L},R={R},T={T},B={B},H={H},lo={lo},hi={hi},n=D.length;
const box=document.getElementById('kurva'),svg=box.querySelector('svg'),tip=box.querySelector('.tip');
const hk=svg.querySelector('#hk'),hp=svg.querySelector('#hp'),hit=svg.querySelector('#hit');
const X=i=>L+(W-L-R)*i/(n-1),Y=v=>T+(H-T-B)*(hi-v)/(hi-lo);
function show(ev){{const r=svg.getBoundingClientRect(),sx=(ev.clientX-r.left)*W/r.width;
 const i=Math.max(0,Math.min(n-1,Math.round((sx-L)/(W-L-R)*(n-1)))),p=D[i];
 hk.setAttribute('x1',X(i));hk.setAttribute('x2',X(i));hk.setAttribute('visibility','visible');
 hp.setAttribute('cx',X(i));hp.setAttribute('cy',Y(p.v));hp.setAttribute('visibility','visible');
 tip.replaceChildren();const s=document.createElement('strong');
 s.textContent=(p.v>=0?'+':'')+Math.round(p.v).toLocaleString('sv-SE')+' (hypotetiskt)';
 const t=document.createElement('span');t.textContent='Spel '+(i+1)+' · '+p.d;tip.append(s,t);
 tip.style.display='block';const px=X(i)*r.width/W,py=Y(p.v)*r.height/H;
 tip.style.left=Math.min(px+12,r.width-tip.offsetWidth-4)+'px';tip.style.top=Math.max(py-48,0)+'px';}}
function hide(){{hk.setAttribute('visibility','hidden');hp.setAttribute('visibility','hidden');tip.style.display='none';}}
hit.addEventListener('pointermove',show);hit.addEventListener('pointerleave',hide);}})();</script>"""
    return (f"<div class='chart' id='kurva'>{svg}<div class='tip'></div></div>"
            f"<details><summary>Visa som tabell</summary><table><tr><th>Spel</th><th>Avgjort</th>"
            f"<th>Kumulativt resultat</th></tr>{rows}</table></details>{js}")


# ------------------------------------------------------------------ dagens spel
def _dagens_spel(udata: Path, sb: Spelbok) -> str:
    """Sektion för Dagens spel (oddsjämförelse mot Pinnacle) ur data/felodds.db."""
    dbp = udata / "felodds.db"
    if not dbp.exists():
        return ("<h2>Dagens spel</h2><p class='sub'>Ingen analys körd än: python3 scripts/dagens.py "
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
    p = ["<h2>Dagens spel</h2>"]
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
        rows = "".join(f"<tr><td>{E(b['match'])}</td><td>{E(b['val'])}</td><td>{E(b['bolag'])}</td>"
                       f"<td>{b['odds']:.2f}</td><td>{1 / b['p_fair']:.2f}</td><td>{b['ev']:+.1%}</td>"
                       f"<td>{'–' if b.get('p_modell') is None else format(b['p_modell'], '.1%')}</td></tr>"
                       for b in x["ben"])
        p.append(f"<div class='panel' style='margin-bottom:8px'><b>Spel {x['nr']} ({E(x['typ'])})</b>: odds "
                 f"{x['odds']:.2f}, väntevärde {x['ev']:+.1%} (nedre {x['ev_lag']:+.1%}), "
                 f"{(x['insats'] or 0):.0f} kr papperspengar<table><tr><th>Match</th><th>Spel</th><th>Bolag</th>"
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


# ------------------------------------------------------------------ sidan
def build(root: str | Path, flags_today: pd.DataFrame | None = None, combo_stats: dict | None = None,
          antal_granskade: int | None = None, antal_bevakning: int | None = None,
          user_dir: str | Path | None = None) -> str:
    """root: repot (modellens sammanfattningar i root/data). user_dir: där oddsbilder, flaggregister och
    spelbok ligger (user_dir/data); standard = root."""
    from .clv import closing_fair_probs, ledger_clv, summarize
    from .flagging import VALIDATED, VALIDATED_PLAYER
    root = Path(root)
    data = root / "data"
    udata = Path(user_dir) / "data" if user_dir else data
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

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
    if antal_granskade is None:   # fristående körning: visa senaste matchdagen från fil
        last = _read_json(udata / "senaste_matchdag.json") or {}
        if last:
            antal_granskade, antal_bevakning = last.get("antal_granskade"), last.get("antal_bevakning")
            combo_stats = last.get("combo_stats")
            flags_today = pd.DataFrame(last.get("felodds", []))

    p = [f"<!DOCTYPE html><html lang='sv'><head><meta charset='utf-8'><meta name='viewport' "
         f"content='width=device-width,initial-scale=1'><title>felodds – dashboard</title><style>{CSS}</style></head>"
         f"<body><div class='viz-root'><div class='wrap'>",
         f"<h1>felodds</h1><p class='sub'>Uppdaterad {now}. Privat analysverktyg för NHL. Lägger aldrig spel.</p>",
         f"<p class='varning'>{E(VARNING)} <b>Ingen edge är bevisad.</b> Alla flaggor är obevisade tills framåttestet "
         "visar positiv CLV med konfidensintervall över noll på minst 300 flaggor (förregistrerat, "
         "docs/utveckling-plan.md avsnitt 8).</p>"]

    p.append(_dagens_spel(udata, sb))

    # läget i korthet
    n, clv, ki = fw.get("antal_flaggor", 0), fw.get("clv"), fw.get("clv_ki")
    st_text, st_var, st_why = _status(n, ki)
    status_html = (f"<span class='status'><span class='prick' style='background:var({st_var})'></span>"
                   f"{E(st_text)}</span>")
    p.append("<h2>Läget i korthet</h2><div class='rad'>")
    p.append(_kort("Framåttest (CLV)", status_html, st_why, _mater(n / 300)))
    p.append(_kort("Genomsnittlig CLV", "–" if clv is None else f"{clv:+.1%}",
                   "" if ki is None else f"95 % KI {ki[0]:+.1%} till {ki[1]:+.1%}"))
    res = bt.get("resultat", {}).get(bt.get("basta_variant", ""), {})
    if res:
        el = bt.get("jamforelse_mot_elo", [None, None, None])
        p.append(_kort("Modell mot Elo (log loss)", f"{res['p_cal']['log_loss']:.4f}",
                       f"Elo {res['p_elo']['log_loss']:.4f}; skillnad {el[0]:+.4f}, KI [{el[1]:+.4f}; {el[2]:+.4f}] "
                       "– inte signifikant" if el[2] is not None and el[2] > 0 else ""))
    p.append(_kort("Provade varianter", f"{len(variants)}", "räknas för korrigering av multipla tester"))
    p.append("</div>")

    # idag
    p.append("<h2>Senaste matchdag</h2>")
    if antal_granskade is None:
        p.append("<p class='sub'>Ingen matchdag körd än (scripts/matchdag.py).</p>")
    if antal_granskade is not None:
        cs = combo_stats or {}
        p.append("<div class='rad'>" + _kort("Granskade marknader", f"{antal_granskade}") +
                 _kort("Felodds", f"{0 if flags_today is None else len(flags_today)}") +
                 _kort("Bevakning", f"{antal_bevakning or 0}", "visas, flaggas inte") +
                 _kort("Kombos efter BH", f"{cs.get('antal_klarade_bh', 0)}",
                       f"{cs.get('antal_klarade_ev', 0)} klarade EV-kraven av "
                       f"{cs.get('antal_mojliga', 0):,} möjliga".replace(",", " ")) + "</div>")
    if antal_granskade is None:
        pass
    elif flags_today is None or flags_today.empty:
        p.append("<p>Inget hittat. Det är ett giltigt svar.</p>")
    else:
        p.append("<div class='panel'>" + flags_today.to_html(index=False, float_format=lambda v: f"{v:.3f}", border=0,
                                                            escape=True) + "</div>")

    # framåttest per marknad
    p.append("<h2>Framåttest per marknad</h2>")
    if lc.empty:
        p.append("<p class='sub'>Inga flaggor med stängningsodds än. CLV mäts mot sista ögonblicksbilden före "
                 "nedsläpp, så spara en oddsfil nära matchstart.</p>")
    else:
        fam = lc.assign(familj=lc.get("familj", pd.Series("okänd", index=lc.index)).fillna("okänd"))
        t = fam.groupby("familj")["clv"].agg(["size", "mean"]).reset_index()
        p.append("<div class='panel'><table><tr><th>Marknad</th><th>Flaggor</th><th>Genomsnittlig CLV</th></tr>" +
                 "".join(f"<tr><td>{E(str(r.familj))}</td><td>{r.size}</td><td>{r.mean:+.1%}</td></tr>"
                         for r in t.itertuples()) + "</table></div>")

    # spelbok
    p.append("<h2>Spelbok (övningsläge)</h2><div class='rad'>")
    p.append(_kort("Hypotetiska spel", f"{s['antal']}", f"{s['oppna']} öppna, {s['avgjorda']} avgjorda, "
                                                         f"{s['ogiltiga']} ogiltiga"))
    roi_ki = s.get("roi_ki")
    p.append(_kort("Resultat", _fmt_kr(s["resultat"]),
                   f"ROI {s['roi']:+.1%}" + ("" if not roi_ki else f", 95 % KI {roi_ki[0]:+.0%} till {roi_ki[1]:+.0%}")))
    if s.get("clv_antal"):
        p.append(_kort("CLV för spelbokens spel", f"{s['clv']:+.1%}",
                       f"{s['clv_antal']} spel, 95 % KI {s['clv_ki'][0]:+.1%} till {s['clv_ki'][1]:+.1%}"))
    if s.get("forlustgrans"):
        p.append(_kort("Förlustgräns", f"{s['varsta_forlust']:,.0f} / {s['forlustgrans']:,.0f}".replace(",", " "),
                       "förlorat + öppna insatser (värsta utfall)", _mater(s["varsta_forlust"] / s["forlustgrans"])))
    if s.get("budget"):
        p.append(_kort("Budget (total insats)", f"{s['total_insats']:,.0f} / {s['budget']:,.0f}".replace(",", " "), "",
                       _mater(s["total_insats"] / s["budget"])))
    p.append("</div>")
    p.append("<div class='panel' style='margin-top:10px'><div class='etikett' style='color:var(--text-secondary);"
             "font-size:.85rem;margin-bottom:4px'>Kumulativt resultat, hypotetiska kronor</div>" + chart_svg(sb.kurva()) +
             "</div>")
    if sb.spel:
        rows = []
        for i, x in list(enumerate(sb.spel))[-20:][::-1]:
            stt = {"vann": "vann", "forlorade": "förlorade", "ogiltigt": "ogiltigt"}.get(x.get("status") or "", "öppet")
            pm = "" if x.get("p_modell") is None else f"{x['p_modell']:.1%}"
            ut = "" if x.get("utfall") is None else _fmt_kr(x["utfall"])
            rows.append(f"<tr><td>{i}</td><td>{E(str(x.get('tid', ''))[:10])}</td><td>{E(str(x.get('beskrivning', '')))}</td>"
                        f"<td>{x['odds']:.2f}</td><td>{x['insats']:.0f}</td>"
                        f"<td>{pm}</td><td>{E(stt)}</td><td>{ut}</td></tr>")
        p.append("<details open><summary>Senaste 20 spelen</summary><div class='panel'><table><tr><th>#</th><th>Tillagt"
                 "</th><th>Spel</th><th>Odds</th><th>Insats</th><th>Modell</th><th>Status</th><th>Utfall</th></tr>" +
                 "".join(rows) + "</table></div></details>")
    k = s["kelly"]
    if k["antal"]:
        p.append(f"<p class='varning'><b>Simulering, kvarts-Kelly:</b> en bank på {k['startbank']:.0f} hade blivit "
                 f"{k['slutbank']:.0f} efter {k['antal']} avgjorda spel. {E(k['varning'])}</p>")

    # modellens status
    p.append("<h2>Modellens status</h2><div class='panel'><table><tr><th>Del</th><th>Läge</th></tr>")
    mn = {"ml": "vinnare inkl. förlängning", "reg_1x2": "1X2 ordinarie tid",
          "dnb_reg": "oavgjort ingen insats (ordinarie tid)"}
    p.append(f"<tr><td>Matchmarknader som får flaggas</td><td>{E(', '.join(mn.get(f, f) for f in sorted(VALIDATED)))} "
             "(slår basnivå i walk-forward)</td></tr>")
    namn = {"player_shots": "skott över {:g}", "player_points": "minst {:g} poäng",
            "player_assists": "minst {:g} assist", "player_goal": "minst {:g} mål"}
    pl = ", ".join(namn[f].format(l).replace(".", ",") for f, l in sorted(VALIDATED_PLAYER))
    p.append(f"<tr><td>Spelarlinjer som får flaggas</td><td>{E(pl)} (validerade mot enkel basnivå, inte mot "
             "spelbolaget)</td></tr>")
    if ab:
        p.append(f"<tr><td>Faktorer (ablation)</td><td>{len(ab.get('faktorer_provade', []))} prövade, nya som klarade "
                 f"kriteriet: {E(', '.join(ab.get('nya_faktorer_som_laggs_till', [])) or 'inga')}</td></tr>")
    if sp:
        p.append(f"<tr><td>Spelarmodellens konstanter</td><td>{E(sp.get('parametrar', {}).get('kalla', ''))}, "
                 f"test {E(' till '.join(sp.get('testperiod', [])))}</td></tr>")
    p.append("<tr><td>Ej validerat</td><td>Totalmål, puck line, perioder och lagmål visas bara som bevakning.</td></tr>")
    p.append("</table></div>")
    p.append("<p><small>Data: MoneyPuck.com (krediteras enligt villkoren), NHL.com. Odds från filer du själv laddat ner. "
             "18+. Spelpaus.se. Stödlinjen 020-81 91 00.</small></p></div></div></body></html>")
    return "\n".join(p)


def write(path, text) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
