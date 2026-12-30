"""Lugnare tipskort (2026-12-12, användarens önskemål; bara visning): korta rubriker, lagkoder med märken,
inget spelstopp och ingen utbetalningsrad, singlarna på en rad och en kombo över hela bredden på datorn."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from felodds import dashboard as D  # noqa: E402
from felodds import lagmarken as LM  # noqa: E402
from csshjalp import DATOR, MOBIL, css  # noqa: F401


def test_korta_spelarrubriker():
    assert D._kortnamn("Janis Jérôme Moser") == "J.J. Moser"
    assert D._kortnamn("Connor McDavid") == "C. McDavid" and D._kortnamn("Pastrnak") == "Pastrnak"
    assert D._spelarrubrik("Janis Jérôme Moser Spelare som gör minst 1 poäng (inkl. förlängning) Nej", "") == "J.J. Moser 0 poäng"
    assert D._spelarrubrik("Connor McDavid Spelare som gör minst 2 poäng (inkl. förlängning) Ja", "") == "C. McDavid minst 2 poäng"
    assert D._rubrik(dict(val="Nikita Kucherov skott Över 2.5")) == "N. Kucherov över 2,5 skott på mål"


def test_matchkod_ger_lagkoder_med_marken():
    html = LM.matchkod("Colorado Avalanche - Washington Capitals")
    assert "<b>COL</b>" in html and "<b>WSH</b>" in html and "title='Colorado Avalanche'" in html and "class='lmkod'" in html
    assert LM.matchkod("utan avdelare") == "utan avdelare"


def test_tipskortet_ar_lugnare():
    start = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    x = dict(match="Colorado Avalanche - Washington Capitals", marknad="Antal skott på mål av Colorado Avalanche",
             val="Över 27.5", odds=1.82, p=0.62, ev=0.13, oddschans=0.55, traff=8, matcher=10, start=start)
    html = D._tipskort(1, x)
    assert "class='tkrad'" in html and "<b>COL</b>" in html and "class='tktid'" in html
    assert "Spelstopp" not in html and "100 kr ger" not in html and "<div class='tkta'><small>Ta inte under</small>" in html


def test_singlar_tre_platser_och_kombos_tva_platser_oavsett_antal():
    t = dict(match="A - B", odds=1.8, p=0.66, oddschans=0.56, ev=0.18, titel="A under 26,5 skott på mål")
    assert "<div class='tkgrid t3 n2'>" in D._listor_html([t, dict(t, match="C - D")], [])
    k = dict(odds=2.4, p=0.5, ev=0.2, ben=[dict(t, odds=1.8), dict(t, match="C - D", odds=1.33)])
    html = D._listor_html([t], [k])
    assert html.index("tkgrid t3") < html.index("tkgrid t2")          # singlarna först, kombos på egen rad under
    assert "<div class='kbena'>" in html and "100 kr ger" not in html
    assert css(".tkgrid.t3", DATOR, "grid-template-columns") == "repeat(3,minmax(0,1fr))"
    assert css(".tkgrid.t2", DATOR, "grid-template-columns") == "repeat(2,minmax(0,1fr))"
    assert ".tkgrid.t3.n1" not in D.CSS and ".tkgrid.t2.n1" not in D.CSS
