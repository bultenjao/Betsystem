"""Diagram i ren SVG för dashboarden (ingen extern JavaScript, fungerar utan nät, ljust och mörkt läge).

Färger via CSS-variabler i dashboarden: --series-1 (blå), --series-2 (orange), --neg (röd, negativt i
divergerande staplar), --grid, --axis, --text-*. Alla diagram har tooltip (data-tip) och tabellvy.
Följer dataviz-riktlinjerna: tunna markeringar, 2 px linjer, rundade stapeländar mot baslinjen,
en y-axel, legend vid två serier.
"""
from __future__ import annotations

import html
import json
import math

E = html.escape
W = 680


def nice_step(raw: float) -> float:
    if raw <= 0 or not math.isfinite(raw):
        return 1.0
    k = 10 ** math.floor(math.log10(raw))
    return next(m * k for m in (1, 2, 2.5, 5, 10) if m * k >= raw)


def _ticks(lo: float, hi: float, n: int = 4) -> tuple[float, float, list[float]]:
    step = nice_step((hi - lo) / n or abs(hi) or 1.0)
    a, b = math.floor(lo / step) * step, math.ceil(hi / step) * step
    if a == b:
        b = a + step
    return a, b, [a + step * k for k in range(int(round((b - a) / step)) + 1)]


def _sv(t: str) -> str:
    """Procent på svenska: "−4,5 %"."""
    return t.replace("%", " %").replace(".", ",").replace("-", "−")


def _fmt(v: float, fmt: str) -> str:
    if fmt in ("pct", "pct+") and abs(v) < 1e-12:
        return "0 %"
    if fmt == "pct":
        return _sv(f"{v:.0%}" if abs(v) >= 0.1 or v == 0 else f"{v:.1%}")
    if fmt == "pct+":
        return _sv(f"{v:+.0%}" if abs(v) >= 0.1 else f"{v:+.1%}")
    return f"{v:,.0f}".replace(",", " ").replace("-", "−")


def _yaxis(lo, hi, ticks, x0, x1, y, fmt) -> str:
    return "".join(f"<line x1='{x0}' x2='{x1}' y1='{y(t):.1f}' y2='{y(t):.1f}' stroke='var(--grid)'/>"
                   f"<text x='{x0 - 8}' y='{y(t) + 4:.1f}' text-anchor='end' class='ax'>{_fmt(t, fmt)}</text>"
                   for t in ticks)


def _tabell(head: list[str], rows: list[list[str]]) -> str:
    return ("<details class='tabellvy'><summary>Visa som tabell</summary><table><tr>"
            + "".join(f"<th>{E(h)}</th>" for h in head) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{E(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table></details>")


def _tom(text: str) -> str:
    return f"<div class='tomt'>{E(text)}</div>"


# ------------------------------------------------------------------ linjediagram med hårkors
def linje(punkter: list[tuple[str, float]], ref: float | None = None, ref_text: str = "", fmt: str = "kr",
          hojd: int = 230, band: list[tuple[float, float]] | None = None, tom: str = "För få punkter än.",
          enhet: str = "") -> str:
    if len(punkter) < 2:
        return _tom(tom)
    L, R, T, B = 60, 64, 14, 28
    vals = [v for _, v in punkter] + ([ref] if ref is not None else []) + \
        ([x for b in band for x in b] if band else [])
    lo, hi, ticks = _ticks(min(vals), max(vals))
    n = len(punkter)
    x = lambda i: L + (W - L - R) * i / (n - 1)
    y = lambda v: T + (hojd - T - B) * (hi - v) / (hi - lo)
    g = [_yaxis(lo, hi, ticks, L, W - R, y, fmt)]
    if band:
        up = " ".join(f"{x(i):.1f},{y(b[1]):.1f}" for i, b in enumerate(band))
        dn = " ".join(f"{x(i):.1f},{y(b[0]):.1f}" for i, b in reversed(list(enumerate(band))))
        g.append(f"<polygon points='{up} {dn}' fill='var(--series-1)' opacity='.14'/>")
    if ref is not None:
        g.append(f"<line x1='{L}' x2='{W - R}' y1='{y(ref):.1f}' y2='{y(ref):.1f}' stroke='var(--axis)' "
                 f"stroke-width='1.5' stroke-dasharray='4 3'/>"
                 f"<text x='{W - R + 6}' y='{y(ref) + 4:.1f}' class='ax'>{E(ref_text)}</text>")
    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, (_, v) in enumerate(punkter))
    g.append(f"<polyline points='{pts}' fill='none' stroke='var(--series-1)' stroke-width='2' stroke-linejoin='round' "
             "stroke-linecap='round'/>")
    lx, lv = x(n - 1), punkter[-1][1]
    g.append(f"<circle cx='{lx:.1f}' cy='{y(lv):.1f}' r='4' fill='var(--series-1)' stroke='var(--surface-1)' "
             f"stroke-width='2'/><text x='{lx + 8:.1f}' y='{y(lv) + 4:.1f}' class='lbl'>{_fmt(lv, fmt)}</text>")
    g.append(f"<text x='{L}' y='{hojd - 8}' class='ax'>{E(punkter[0][0])}</text>"
             f"<text x='{W - R}' y='{hojd - 8}' text-anchor='end' class='ax'>{E(punkter[-1][0])}</text>")
    data = [[round(x(i), 1), round(y(v), 1), lab, _fmt(v, fmt) + enhet] for i, (lab, v) in enumerate(punkter)]
    hit = (f"<rect class='hit' x='{L}' y='{T}' width='{W - L - R}' height='{hojd - T - B}' fill='transparent' "
           f"data-pts='{E(json.dumps(data))}'/>")
    svg = (f"<svg viewBox='0 0 {W} {hojd}' role='img' class='lc'>{''.join(g)}"
           f"<line class='hk' y1='{T}' y2='{hojd - B}' stroke='var(--axis)' visibility='hidden'/>"
           f"<circle class='hp' r='5' fill='var(--series-1)' stroke='var(--surface-1)' stroke-width='2' "
           f"visibility='hidden'/>{hit}</svg>")
    return svg + _tabell(["Punkt", "Värde"], [[lab, _fmt(v, fmt) + enhet] for lab, v in punkter])


# ------------------------------------------------------------------ divergerande staplar (resultat per dag)
def staplar(items: list[tuple[str, float]], fmt: str = "kr", hojd: int = 210, tom: str = "Inga avgjorda dagar än.",
            enhet: str = " kr", rubriker: tuple[str, str] = ("Dag", "Resultat")) -> str:
    if not items:
        return _tom(tom)
    L, R, T, B = 60, 16, 14, 28
    lo, hi, ticks = _ticks(min(0.0, min(v for _, v in items)), max(0.0, max(v for _, v in items)))
    n = len(items)
    bw = (W - L - R) / n
    y = lambda v: T + (hojd - T - B) * (hi - v) / (hi - lo)
    g = [_yaxis(lo, hi, ticks, L, W - R, y, fmt),
         f"<line x1='{L}' x2='{W - R}' y1='{y(0):.1f}' y2='{y(0):.1f}' stroke='var(--axis)' stroke-width='1.5'/>"]
    w = max(2.0, min(28.0, bw - 2))
    for i, (lab, v) in enumerate(items):
        cx = L + bw * i + (bw - w) / 2
        top, bot = (y(v), y(0)) if v >= 0 else (y(0), y(v))
        h = max(bot - top, 1.0)
        r = min(4.0, w / 2, h)
        farg = "var(--good)" if v >= 0 else "var(--neg)"
        # rundad ände bort från baslinjen
        if v >= 0:
            d = (f"M{cx:.1f},{bot:.1f} V{top + r:.1f} Q{cx:.1f},{top:.1f} {cx + r:.1f},{top:.1f} H{cx + w - r:.1f} "
                 f"Q{cx + w:.1f},{top:.1f} {cx + w:.1f},{top + r:.1f} V{bot:.1f} Z")
        else:
            d = (f"M{cx:.1f},{top:.1f} V{bot - r:.1f} Q{cx:.1f},{bot:.1f} {cx + r:.1f},{bot:.1f} H{cx + w - r:.1f} "
                 f"Q{cx + w:.1f},{bot:.1f} {cx + w:.1f},{bot - r:.1f} V{top:.1f} Z")
        g.append(f"<path d='{d}' fill='{farg}' class='mark' data-tip='{E(_fmt(v, fmt))}{E(enhet)}|{E(lab)}'/>")
    g.append(f"<text x='{L}' y='{hojd - 8}' class='ax'>{E(items[0][0])}</text>"
             f"<text x='{W - R}' y='{hojd - 8}' text-anchor='end' class='ax'>{E(items[-1][0])}</text>")
    return (f"<svg viewBox='0 0 {W} {hojd}' role='img'>{''.join(g)}</svg>"
            + _tabell(list(rubriker), [[lab, _fmt(v, fmt)] for lab, v in items]))


# ------------------------------------------------------------------ histogram
def histogram(values: list[float], bredd: float = 0.02, ref: float = 0.0, hojd: int = 200,
              tom: str = "Inga mätvärden än.") -> str:
    if len(values) < 3:
        return _tom(tom)
    lo = math.floor(min(values) / bredd) * bredd
    hi = math.ceil(max(values) / bredd) * bredd + (bredd if max(values) % bredd == 0 else 0)
    nb = max(1, int(round((hi - lo) / bredd)))
    counts = [0] * nb
    for v in values:
        counts[min(nb - 1, int((v - lo) / bredd))] += 1
    L, R, T, B = 44, 16, 14, 28
    _, cmax, ticks = _ticks(0, max(counts))
    y = lambda c: T + (hojd - T - B) * (cmax - c) / cmax
    x = lambda v: L + (W - L - R) * (v - lo) / (hi - lo)
    g = [_yaxis(0, cmax, ticks, L, W - R, y, "kr")]
    for k, c in enumerate(counts):
        a, b = lo + k * bredd, lo + (k + 1) * bredd
        if c:
            x0, x1 = x(a) + 1, x(b) - 1
            g.append(f"<rect x='{x0:.1f}' y='{y(c):.1f}' width='{max(x1 - x0, 1):.1f}' height='{y(0) - y(c):.1f}' "
                     f"rx='2' fill='var(--series-1)' class='mark' data-tip='{c} ben|{_fmt(a, 'pct+')} till {_fmt(b, 'pct+')}'/>")
    if lo <= ref <= hi:
        g.append(f"<line x1='{x(ref):.1f}' x2='{x(ref):.1f}' y1='{T}' y2='{hojd - B}' stroke='var(--axis)' "
                 f"stroke-width='1.5' stroke-dasharray='4 3'/><text x='{x(ref) + 4:.1f}' y='{T + 10}' class='ax'>0</text>")
    g.append(f"<line x1='{L}' x2='{W - R}' y1='{y(0):.1f}' y2='{y(0):.1f}' stroke='var(--axis)'/>"
             f"<text x='{L}' y='{hojd - 8}' class='ax'>{_fmt(lo, 'pct+')}</text>"
             f"<text x='{W - R}' y='{hojd - 8}' text-anchor='end' class='ax'>{_fmt(hi, 'pct+')}</text>")
    rows = [[f"{_fmt(lo + k * bredd, 'pct+')} till {_fmt(lo + (k + 1) * bredd, 'pct+')}", str(c)]
            for k, c in enumerate(counts) if c]
    return f"<svg viewBox='0 0 {W} {hojd}' role='img'>{''.join(g)}</svg>" + _tabell(["Intervall", "Antal"], rows)


# ------------------------------------------------------------------ hantel: vår modell mot marknaden
def hantel(rader: list[tuple[str, float, float]], namn=("Vår modell", "Pinnacle (rättvist)"),
           tom: str = "Inga matcher i senaste analysen.") -> str:
    if not rader:
        return _tom(tom)
    L, R, T, rad = 200, 24, 30, 26
    hojd = T + rad * len(rader) + 26
    x = lambda p: L + (W - L - R) * p
    g = [f"<g class='legend'><line x1='{L}' x2='{L + 16}' y1='12' y2='12' stroke='var(--series-1)' stroke-width='3' "
         f"stroke-linecap='round'/><text x='{L + 22}' y='16' class='lbl'>{E(namn[0])}</text>"
         f"<line x1='{L + 150}' x2='{L + 166}' y1='12' y2='12' stroke='var(--series-2)' stroke-width='3' "
         f"stroke-linecap='round'/><text x='{L + 172}' y='16' class='lbl'>{E(namn[1])}</text></g>"]
    for t in (0, .25, .5, .75, 1):
        g.append(f"<line x1='{x(t):.1f}' x2='{x(t):.1f}' y1='{T - 6}' y2='{hojd - 24}' stroke='var(--grid)'/>"
                 f"<text x='{x(t):.1f}' y='{hojd - 8}' text-anchor='middle' class='ax'>{_sv(f'{t:.0%}')}</text>")
    for i, (lab, a, b) in enumerate(rader):
        cy = T + rad * i + rad / 2
        g.append(f"<text x='{L - 10}' y='{cy + 4:.1f}' text-anchor='end' class='lbl'>{E(lab)}</text>")
        if a is not None and b is not None:
            g.append(f"<line x1='{x(a):.1f}' x2='{x(b):.1f}' y1='{cy:.1f}' y2='{cy:.1f}' stroke='var(--axis)' "
                     "stroke-width='2'/>")
        for v, farg, nm in ((b, "var(--series-2)", namn[1]), (a, "var(--series-1)", namn[0])):
            if v is not None:
                g.append(f"<circle cx='{x(v):.1f}' cy='{cy:.1f}' r='5' fill='{farg}' stroke='var(--surface-1)' "
                         f"stroke-width='2' class='mark' data-tip='{v:.1%}|{E(nm)}: {E(lab)}'/>")
    rows = [[lab, "–" if a is None else f"{a:.1%}", "–" if b is None else f"{b:.1%}"] for lab, a, b in rader]
    return f"<svg viewBox='0 0 {W} {hojd}' role='img'>{''.join(g)}</svg>" + _tabell(["Match", namn[0], namn[1]], rows)


# ------------------------------------------------------------------ horisontella staplar: dagens bästa EV
def ev_staplar(rader: list[tuple[str, float, bool]], troskel: float = 0.03, tom: str = "Inga jämförda utfall än.") -> str:
    if not rader:
        return _tom(tom)
    L, R, T, rad = 250, 56, 40, 24
    hojd = T + rad * len(rader) + 26
    vals = [v for _, v, _ in rader] + [troskel, 0.0]
    lo, hi, ticks = _ticks(min(vals), max(vals))
    x = lambda v: L + (W - L - R) * (v - lo) / (hi - lo)
    g = [f"<g class='legend'><rect x='{L}' y='4' width='12' height='12' rx='3' fill='var(--series-1)'/>"
         f"<text x='{L + 18}' y='14' class='lbl'>Godkänt ben</text><rect x='{L + 120}' y='4' width='12' height='12' "
         f"rx='3' fill='var(--neutral)'/><text x='{L + 138}' y='14' class='lbl'>Inte godkänt</text></g>"]
    for t in ticks:
        g.append(f"<line x1='{x(t):.1f}' x2='{x(t):.1f}' y1='{T}' y2='{hojd - 24}' stroke='var(--grid)'/>"
                 f"<text x='{x(t):.1f}' y='{hojd - 8}' text-anchor='middle' class='ax'>{_fmt(t, 'pct+')}</text>")
    for i, (lab, v, ok) in enumerate(rader):
        cy = T + rad * i + 4
        a, b = (x(0), x(v)) if v >= 0 else (x(v), x(0))
        g.append(f"<text x='{L - 10}' y='{cy + 12:.1f}' text-anchor='end' class='lbl'>{E(lab)}</text>"
                 f"<rect x='{a:.1f}' y='{cy:.1f}' width='{max(b - a, 1):.1f}' height='16' rx='3' "
                 f"fill='var({'--series-1' if ok else '--neutral'})' class='mark' "
                 f"data-tip='{_fmt(v, 'pct+')}|{E(lab)}{' – godkänt' if ok else ''}'/>"
                 f"<text x='{max(a, b) + 6:.1f}' y='{cy + 12:.1f}' class='ax'>{_fmt(v, 'pct+')}</text>")
    g.append(f"<line x1='{x(0):.1f}' x2='{x(0):.1f}' y1='{T}' y2='{hojd - 24}' stroke='var(--axis)' stroke-width='1.5'/>"
             f"<line x1='{x(troskel):.1f}' x2='{x(troskel):.1f}' y1='{T}' y2='{hojd - 24}' stroke='var(--axis)' "
             f"stroke-dasharray='4 3'/><text x='{x(troskel) + 4:.1f}' y='{T - 6}' class='ax'>krav {troskel:+.0%}</text>")
    rows = [[lab, _fmt(v, "pct+"), "ja" if ok else "nej"] for lab, v, ok in rader]
    return f"<svg viewBox='0 0 {W} {hojd}' role='img'>{''.join(g)}</svg>" + _tabell(["Utfall", "EV", "Godkänt"], rows)


# ------------------------------------------------------------------ kalibreringsdiagram
def kalibrering(rader: list[dict], hojd: int = 380, tom: str = "Ingen kalibreringstabell.") -> str:
    """rader: {bin, n, modell, utfall, ki_lag, ki_hog} (evaluate.calibration_table)."""
    if not rader:
        return _tom(tom)
    L, R, T, B = 56, 20, 14, 34
    lo, hi = 0.2, 0.8
    sz = min(W - L - R, hojd - T - B)
    x = lambda p: L + sz * (p - lo) / (hi - lo)
    y = lambda p: T + sz * (hi - p) / (hi - lo)
    g = []
    for t in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        g.append(f"<line x1='{L}' x2='{L + sz}' y1='{y(t):.1f}' y2='{y(t):.1f}' stroke='var(--grid)'/>"
                 f"<text x='{L - 8}' y='{y(t) + 4:.1f}' text-anchor='end' class='ax'>{_sv(f'{t:.0%}')}</text>"
                 f"<text x='{x(t):.1f}' y='{T + sz + 16:.1f}' text-anchor='middle' class='ax'>{_sv(f'{t:.0%}')}</text>")
    g.append(f"<line x1='{x(lo):.1f}' y1='{y(lo):.1f}' x2='{x(hi):.1f}' y2='{y(hi):.1f}' stroke='var(--axis)' "
             f"stroke-dasharray='4 3'/><text x='{x(hi) - 4:.1f}' y='{y(hi) + 14:.1f}' text-anchor='end' class='ax'>"
             "perfekt kalibrering</text>")
    g.append(f"<text x='{L + sz / 2:.1f}' y='{hojd - 4}' text-anchor='middle' class='ax'>Modellens sannolikhet</text>")
    for r in rader:
        if not (lo <= r["modell"] <= hi):
            continue
        cx = x(r["modell"])
        g.append(f"<line x1='{cx:.1f}' x2='{cx:.1f}' y1='{y(min(hi, r['ki_hog'])):.1f}' y2='{y(max(lo, r['ki_lag'])):.1f}' "
                 "stroke='var(--series-1)' stroke-width='2' opacity='.45'/>"
                 f"<circle cx='{cx:.1f}' cy='{y(min(hi, max(lo, r['utfall']))):.1f}' r='{4 + min(5, r['n'] / 120):.1f}' "
                 f"fill='var(--series-1)' stroke='var(--surface-1)' stroke-width='2' class='mark' "
                 f"data-tip='{r['utfall']:.1%} faktiskt|modellen {r['modell']:.1%}, {r['n']} matcher'/>")
    rows = [[r["bin"], str(r["n"]), f"{r['modell']:.1%}", f"{r['utfall']:.1%}",
             f"{r['ki_lag']:.1%}–{r['ki_hog']:.1%}"] for r in rader]
    return (f"<svg viewBox='0 0 {L + sz + R} {hojd}' role='img' style='max-width:440px;margin:0 auto'>{''.join(g)}</svg>"
            + _tabell(["Fack", "Matcher", "Modell", "Faktiskt", "95 % KI"], rows))


# ------------------------------------------------------------------ interaktion (en gång per sida)
JS = """<div id='tt' class='tip'></div><script>(function(){
const tt=document.getElementById('tt');
function show(ev,a,b){tt.replaceChildren();const s=document.createElement('strong');s.textContent=a;tt.append(s);
 if(b){const t=document.createElement('span');t.textContent=b;tt.append(t);}tt.style.display='block';
 const x=Math.min(ev.clientX+14,window.innerWidth-tt.offsetWidth-8),y=Math.max(ev.clientY-tt.offsetHeight-12,8);
 tt.style.left=x+'px';tt.style.top=y+'px';}
function hide(){tt.style.display='none';}
document.querySelectorAll('[data-tip]').forEach(el=>{const [a,b]=el.getAttribute('data-tip').split('|');
 el.addEventListener('pointermove',ev=>show(ev,a,b));el.addEventListener('pointerleave',hide);});
document.querySelectorAll('svg.lc').forEach(svg=>{const hit=svg.querySelector('.hit'),hk=svg.querySelector('.hk'),
 hp=svg.querySelector('.hp'),P=JSON.parse(hit.getAttribute('data-pts'));
 hit.addEventListener('pointermove',ev=>{const r=svg.getBoundingClientRect(),vb=svg.viewBox.baseVal,
  sx=(ev.clientX-r.left)*vb.width/r.width;let k=0;P.forEach((p,i)=>{if(Math.abs(p[0]-sx)<Math.abs(P[k][0]-sx))k=i;});
  const p=P[k];hk.setAttribute('x1',p[0]);hk.setAttribute('x2',p[0]);hk.setAttribute('visibility','visible');
  hp.setAttribute('cx',p[0]);hp.setAttribute('cy',p[1]);hp.setAttribute('visibility','visible');show(ev,p[3],p[2]);});
 hit.addEventListener('pointerleave',()=>{hk.setAttribute('visibility','hidden');hp.setAttribute('visibility','hidden');hide();});});
})();</script>"""
