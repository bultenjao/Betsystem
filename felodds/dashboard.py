"""Dashboard (statisk HTML, privat): dagens flaggor, framåttest med CLV, spelbok i övningsläge."""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

import pandas as pd

from .spelbok import VARNING


def render(flags_today: pd.DataFrame, ledger_summary: dict, spelbok_summary: dict, backtest: dict | None = None) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    p = ["<html><head><meta charset='utf-8'><title>felodds dashboard</title><style>",
         "body{font-family:system-ui;margin:2rem;max-width:1100px;color:#222}h2{margin-top:2rem}",
         ".kort{display:inline-block;border:1px solid #ddd;border-radius:8px;padding:12px 16px;margin:4px;min-width:150px}",
         ".tal{font-size:1.6rem;font-weight:600}table{border-collapse:collapse;width:100%}",
         "td,th{border-bottom:1px solid #eee;padding:4px 6px;font-size:13px;text-align:left}",
         ".varning{background:#f6f6f6;padding:10px;border-left:4px solid #999;margin:1rem 0}</style></head><body>",
         f"<h1>felodds</h1><p>Uppdaterad {now}. Privat verktyg, lägger aldrig spel.</p>",
         f"<p class='varning'>{html.escape(VARNING)} Ingen edge är bevisad: alla flaggor är obevisade tills framåttestet "
         "visar positiv CLV med konfidensintervall över noll (minst 300 spel).</p>"]
    p.append("<h2>Framåttest (förregistrerade flaggor)</h2>")
    n = ledger_summary.get("antal_flaggor", 0)
    clv = ledger_summary.get("clv")
    ki = ledger_summary.get("clv_ki")
    p.append(f"<div class='kort'><div>Flaggor med stängningsodds</div><div class='tal'>{n}</div></div>")
    p.append(f"<div class='kort'><div>Genomsnittlig CLV</div><div class='tal'>{'–' if clv is None else f'{clv:+.1%}'}</div>"
             f"<div>{'' if ki is None else f'95 % KI {ki[0]:+.1%} till {ki[1]:+.1%}'}</div></div>")
    status = "för få spel" if n < 300 else ("edge ej visad" if (ki is None or ki[0] <= 0) else "positiv CLV (granska!)")
    p.append(f"<div class='kort'><div>Status</div><div class='tal' style='font-size:1.1rem'>{status}</div></div>")
    if backtest:
        p.append("<h2>Backtest (matchvinnare, osedd data)</h2>")
        p.append(f"<p>{html.escape(backtest.get('text', ''))}</p>")
    p.append("<h2>Dagens flaggor</h2>")
    if flags_today is None or flags_today.empty:
        p.append("<p>Inget hittat idag.</p>")
    else:
        p.append(flags_today.to_html(index=False, float_format=lambda x: f"{x:.3f}", border=0))
    p.append("<h2>Spelbok (övningsläge)</h2>")
    s = spelbok_summary
    p.append(f"<div class='kort'><div>Hypotetiska spel</div><div class='tal'>{s.get('antal', 0)}</div></div>")
    p.append(f"<div class='kort'><div>Resultat</div><div class='tal'>{s.get('resultat', 0):+.0f}</div></div>")
    p.append(f"<div class='kort'><div>ROI</div><div class='tal'>{s.get('roi', 0):+.1%}</div></div>")
    p.append("<p><small>Data: MoneyPuck.com, NHL.com. Odds från filer du själv laddat ner.</small></p></body></html>")
    return "\n".join(p)


def write(path, text) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
