"""Pågår får med tips vars match börjar efter senaste bygget (2026-12-09, användarens fråga).

Sidan är statisk: förut togs bara tips med i Pågår om matchen hade startat när sidan byggdes, så Minnesota–Edmonton
och Calgary–Nashville (nedsläpp 02:00) saknade räknaren när sidan byggts 01:40. Nu ligger kommande tips dolda under
Pågår och webbläsaren visar dem vid nedsläpp. Bara visning."""
import json
import re
from datetime import datetime, timezone

import pytest

from felodds import dashboard as D
from felodds import livelage as LL


def _spel(match, start, familj="shots_team", lag="home", val="Över 26.5", linje=26.5):
    h, _, a = match.partition(" - ")
    return dict(match=match, home=h, away=a, start=start, familj=familj, lag=lag, val=val, linje=linje, odds=1.8,
                tips=True, niva="mojligt", marknad=f"Antal skott på mål av {h} - Inklusive förlängning", tid="t")


@pytest.fixture
def bok(tmp_path):
    spel = [_spel("Carolina Hurricanes - New York Rangers", "2026-12-09T00:00:00Z", val="Över 31.5", linje=31.5),
            _spel("Minnesota Wild - Edmonton Oilers", "2026-12-09T01:00:00Z", familj="shots_total", lag=None,
                  val="Under 55.5", linje=55.5),
            _spel("Calgary Flames - Nashville Predators", "2026-12-09T01:00:00Z"),
            _spel("New Jersey Devils - Detroit Red Wings", "2026-12-10T00:00:00Z")]
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps(spel), encoding="utf-8")
    return tmp_path


BYGGD = datetime(2026, 12, 9, 0, 40, tzinfo=timezone.utc)


def test_kommande_tips_tas_med_markta_som_vantande(bok):
    gamla = LL.poster(bok, "hockey", nu=BYGGD)
    assert [p["match"] for p in gamla] == ["Carolina Hurricanes - New York Rangers"]      # så var det förut
    p = LL.poster(bok, "hockey", nu=BYGGD, framat_h=LL.FRAMAT_H)
    vant = {x["match"]: x["vantar"] for x in p}
    assert vant == {"Carolina Hurricanes - New York Rangers": False, "Minnesota Wild - Edmonton Oilers": True,
                    "Calgary Flames - Nashville Predators": True}                         # i morgon kväll: inte än
    assert all(x["live"] and x["live"]["typ"] == "sog" for x in p)


def test_pagar_visar_bara_startade_och_doljer_kommande(bok):
    p = LL.poster(bok, "hockey", nu=BYGGD, framat_h=LL.FRAMAT_H)
    h = D._pagar_html(p, delar="pagar", nu=BYGGD)
    assert re.findall(r"<article class='pk ([^']*)'", h) == ["oppen", "oppen vantar", "oppen vantar"]
    assert "<span class='blkn'>1</span>" in h
    assert D._pagar_html(p, delar="avgjort", nu=BYGGD) == ""                 # väntande hamnar aldrig under Avgjort
    # bara kommande: hela delen dold tills nedsläpp
    h2 = D._pagar_html([x for x in p if x["vantar"]], delar="pagar", nu=BYGGD)
    assert "<section class='pa blk' data-bara='pagar' hidden>" in h2 and "data-pagar hidden" in h2
    # statusraden räknar inte väntande som live
    assert " hidden></span>" in D._toppstatus("x", "y", [x for x in p if x["vantar"]]).split("data-sport='hockey'")[2][:40]


def test_webblasaren_visar_korten_vid_nedslapp(bok):
    pw = pytest.importorskip("playwright.sync_api")
    p = LL.poster(bok, "hockey", nu=BYGGD, framat_h=LL.FRAMAT_H)
    js = D.KASSA_JS
    i = js.index("function visaStartade(){")
    fn = js[i:js.index("function ritaLive(){", i)]
    sida = (f"<style>{D.CSS}</style>" + D._pagar_html([x for x in p if x["vantar"]], delar="pagar")
            + D._pagar_html(p, delar="pagar"))
    try:
        with pw.sync_playwright() as w:
            b = w.chromium.launch()
            s = b.new_page()
            s.set_content(sida)
            s.add_script_tag(content=fn)
            synliga = "()=>[...document.querySelectorAll('.pk')].filter(k=>k.offsetParent).length"
            s.evaluate("()=>{Date.now=()=>Date.parse('2026-12-09T00:59:00Z');visaStartade();}")
            assert s.evaluate(synliga) == 1                                   # bara Carolina
            assert s.evaluate("()=>document.querySelector('section.pa').hidden") is True
            s.evaluate("()=>{Date.now=()=>Date.parse('2026-12-09T01:00:30Z');visaStartade();}")
            assert s.evaluate(synliga) == 2 + 3                               # båda delarna visar nu sina kort
            assert s.evaluate("()=>[...document.querySelectorAll('.blkn')].map(b=>b.textContent)") == ["2", "3"]
            b.close()
    except Exception as e:                                                    # utan webbläsare i miljön
        if "Executable doesn't exist" in str(e):
            pytest.skip("ingen chromium")
        raise
