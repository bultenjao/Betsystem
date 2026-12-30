"""Dagens spel i riktning A (2026-12-30): kortets ordning, gränsen mot dagens odds, avgjorda som rader, 1X2 på Matcher."""
import re
from datetime import datetime, timedelta, timezone

import pandas as pd

from csshjalp import css
from felodds import dashboard as D

NU = datetime.now(timezone.utc)


def _iso(h):
    return (NU + timedelta(hours=h)).isoformat()


def _tips(**kw):
    return dict(dict(match="Colorado Avalanche - St Louis Blues", marknad="Antal skott på mål av Colorado Avalanche",
                     val="Över 32.5", odds=1.81, p=.64, ev=.15, oddschans=.55, traff=7, matcher=10, start=_iso(3), linje=32.5,
                     lagsta_odds=1.65, grans=32.5, over=True, senaste=[38, 33, 35, 43, 22, 24, 45, 36, 38, 26]), **kw)


def test_kortets_ordning():
    h = D._tipskort(1, _tips())
    delar = ["class='kspel'", "class='uodds'", "class='tkrad'", "class='dom ", "Värde <b>", "Ta inte under", "Klarar gränsen",
             ">Chans<", "Senaste matcherna", "Varför det här spelet"]
    pos = [h.index(d) for d in delar]
    assert pos == sorted(pos)


def test_bedomningen_vager_tyngst_och_har_tecken():
    assert "color" not in css(".vchip.pos") and css(".vchip", "", "color") == "var(--text-secondary)"
    assert [css(f".dom.{f}::before", "", "content") for f in ("gron", "gul", "rod")] == ['"✓"', '"!"', '"✕"']


def test_gransen_mot_dagens_odds():
    assert "✓ Klarar gränsen" in D._stoppdel(_tips(nu=dict(linje=32.5, odds=1.65, hall="mot", tid=_iso(-1))))
    assert "✕ Under gränsen" in D._stoppdel(_tips(nu=dict(linje=32.5, odds=1.64, hall="mot", tid=_iso(-1))))
    # flyttad linje: gränsen gäller inte den nya linjen, så inget "klarar" sägs
    h = D._stoppdel(_tips(nu=dict(linje=30.5, odds=1.9, hall="mot", tid=_iso(-1))))
    assert "Linjen har flyttat ↓ mot oss" in h and "Klarar" not in h
    # tiden visas bara när matchen ingick i den senaste granskningen
    t = "2026-12-29T22:05+00:00"
    med, utan = D._kollade([_tips(), _tips(match="A - B")], ["Colorado Avalanche - St Louis Blues"], t)
    assert "kl. 23:05" in D._stoppdel(med) and "kl." not in D._stoppdel(utan)


def _post(status, **kw):
    return dict(dict(typ="singel", status=status, kr=54.0 if status == "vann" else None, odds=1.54, titel="Southampton under 2,5 kort",
                     match="Southampton - West Ham", linje=2.5, over=False, faktiskt=1.0, enhet="kort", id="a", forst=_iso(-1),
                     start=_iso(-1), sport="fotboll", live=None), **kw)


def test_avgjort_ar_rader_som_oppnas_och_pagaende_ar_kort():
    h = D._pkkort(_post("vann"))
    assert h.startswith("<details class='pk vann pkrad1'") and "1 kort · odds 1.54" in h and "+54 kr" in h and "<span class='pkord'>Gick in</span>" in h
    assert "class='pkbar'" in h.split("</summary>")[1]                      # detaljerna ett tryck bort
    assert D._pkkort(_post("oppen")).startswith("<article class='pk oppen'")
    k = D._pkkort(_post("forlorade", typ="kombo", kr=-100.0, ben=[dict(_post("vann")), dict(_post("forlorade"))]))
    assert "1 av 2 inne · odds 1.54" in k and "−100 kr" in k


def test_stallningen_visas_pa_matchraden_under_matchen():
    assert "st:[g.hm??0,g.am??0]" in D.KASSA_JS and "k.querySelector('.lmsep')" in D.KASSA_JS
    assert "class='pkklocka' data-tid='" in D._pkkort(_post("oppen"))


def test_1x2_listan_ligger_pa_matcher():
    r = [dict(event_id="e", match="Leeds - Hull", start=_iso(4), outcome=o, odds=2.0, p_fair=p, ev=0.0, godkand=False, skal="")
         for o, p in (("Leeds", .5), ("Draw", .2), ("Hull", .3))]
    h = D._fotboll_x12(pd.DataFrame(r), {"e": "championship"})
    assert "<h2>1X2 · Championship</h2>" in h and "data-liga='E1'" in h
    src = open(D.__file__, encoding="utf-8").read()
    assert "_hockey_x12(" not in src.split("    idag = [f\"<div class='hero herodag'>")[1].split("# Statistik (2026-12-06)")[0]
    assert re.search(r"matcher_flik = .*_hockey_x12\(", src)


def test_inga_glodande_eller_for_sma_texter_i_komponenterna():
    block = D.CSS.split("==== Gemensamma komponenter")[1]
    assert "gradient" not in block and "uppercase" not in block and not re.search(r"font-size:\d", block.replace("font-size:0", ""))
