"""Matchdagsrapport i HTML (privat bruk). Visar flaggor, skäl, osäkerhet och varningar."""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

from .flagging import Combo
from .spelbok import VARNING


def _row(b) -> str:
    return (f"<tr><td>{html.escape(b.match)}</td><td>{html.escape(b.marknad)}</td><td>{html.escape(b.val)}</td>"
            f"<td>{b.odds:.2f}</td><td>{b.p:.1%}</td><td>{1/b.p:.2f}</td><td>{b.ev:+.1%}</td><td>{b.ev_lag:+.1%}</td>"
            f"<td>{html.escape('; '.join(b.skal))}</td></tr>")


def render(classified: dict, combos: list[Combo], datum: str | None = None, marginal_info: str = "",
           combo_stats: dict | None = None) -> str:
    datum = datum or datetime.now().strftime("%Y-%m-%d")
    head = ("<tr><th>Match</th><th>Marknad</th><th>Val</th><th>Odds</th><th>Modell</th><th>Rättvist odds</th>"
            "<th>EV</th><th>EV nedre (80 %)</th><th>Skäl</th></tr>")
    parts = [f"<html><head><meta charset='utf-8'><title>felodds {datum}</title>",
             "<style>body{font-family:system-ui;margin:2rem;max-width:1200px}table{border-collapse:collapse;width:100%}"
             "td,th{border-bottom:1px solid #ddd;padding:4px 6px;font-size:13px;text-align:left}"
             ".varning{background:#f6f6f6;padding:10px;border-left:4px solid #999}</style></head><body>",
             f"<h1>Matchdag {datum}</h1>",
             f"<p>Granskade marknader: {classified['antal_granskade']}. {html.escape(marginal_info)}</p>",
             "<p class='varning'>Alla flaggor är <b>obevisade</b>: systemet har ännu inte visat edge mot stängningsodds "
             "(se docs/utveckling-plan.md, avsnitt 8). Inga garantier. " + html.escape(VARNING) + "</p>"]
    parts.append("<h2>Felodds</h2>")
    if classified["felodds"]:
        parts.append("<table>" + head + "".join(_row(b) for b in classified["felodds"]) + "</table>")
    else:
        parts.append("<p>Inget hittat idag.</p>")
    parts.append("<h2>Kombos (ben från olika matcher)</h2>")
    if combo_stats:
        parts.append(f"<p>Möjliga kombinationer idag: {combo_stats['antal_mojliga']:,}".replace(",", " ") +
                     f". Klarade EV-kraven: {combo_stats['antal_klarade_ev']}. Efter korrigering för multipla tester "
                     f"(Benjamini–Hochberg, FDR {combo_stats['fdr']:.0%}): {combo_stats['antal_klarade_bh']}.</p>")
    if combos:
        parts.append("<table><tr><th>Ben</th><th>Odds</th><th>Modell</th><th>EV</th><th>EV nedre (80 %)</th></tr>")
        for c in combos:
            ben = " × ".join(f"{b.val} ({b.odds:.2f})" for b in c.ben)
            parts.append(f"<tr><td>{html.escape(ben)}</td><td>{c.odds:.2f}</td><td>{c.p:.1%}</td><td>{c.ev:+.1%}</td><td>{c.ev_lag:+.1%}</td></tr>")
        parts.append("</table>")
    else:
        parts.append("<p>Inga kombos klarar tröskeln idag.</p>")
    parts.append("<h2>Bevakning (visas, flaggas inte)</h2>")
    parts.append("<table>" + head + "".join(_row(b) for b in classified["bevakning"][:40]) + "</table>")
    parts.append("<p><small>Data: MoneyPuck.com, NHL.com. Odds från filer du själv laddat ner. Privat analys, ingen spelrådgivning.</small></p>")
    parts.append("</body></html>")
    return "\n".join(parts)


def write(path: str | Path, html_text: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html_text, encoding="utf-8")
    return p
