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
    # som före designlyftet (2026-12-30, användaren: "massa krusiduller som vi inte hade innan")
    delar = ["class='dom ", "Värde <b>", "class='uodds'", "class='kspel'", "class='tkrad'", ">Chans<", "Senaste matcherna",
             "Ta inte under", "Varför det här spelet"]
    pos = [h.index(d) for d in delar]
    assert pos == sorted(pos)


def test_bedomningen_vager_tyngst_och_har_tecken():
    assert "color" not in css(".vchip.pos") and css(".vchip", "", "color") == "var(--text-secondary)"
    assert [css(f".dom.{f}::before", "", "content") for f in ("gron", "gul", "rod")] == ['"✓"', '"!"', '"✕"']


def test_gransen_mot_dagens_odds():
    assert "för lågt nu" not in D._stoppdel(_tips(nu=dict(linje=32.5, odds=1.65, hall="mot", tid=_iso(-1))))
    assert "för lågt nu" in D._stoppdel(_tips(nu=dict(linje=32.5, odds=1.64, hall="mot", tid=_iso(-1))))
    # flyttad linje: gränsen gäller inte den nya linjen, så inget "klarar" sägs
    h = D._stoppdel(_tips(nu=dict(linje=30.5, odds=1.9, hall="mot", tid=_iso(-1))))
    assert "över 30,5 till <b>1.90</b>" in h and "Mot oss" in h and "på 32,5" in h and "för lågt nu" not in h
    # Unibets pris skrivs alltid med linje och klockslag, och bara när det skiljer från tipset
    t = "2026-12-29T22:05+00:00"
    assert "Unibet 23:05: över 32,5 till <b>1.70</b>" in D._stoppdel(_tips(nu=dict(linje=32.5, odds=1.70, hall="vart", tid=t)))
    assert "Unibet" not in D._stoppdel(_tips()) and "Unibet" not in D._stoppdel(_tips(nu=dict(linje=32.5, odds=1.81, hall="samma", tid=t)))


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


def test_oddsen_star_pa_matchkorten_i_stallet_for_en_egen_lista():
    """Matcher har en lista per sport (2026-12-30): oddsen på kortet, ingen egen 1X2-lista och inget rutnät."""
    from felodds import dashboard_matcher as DM
    d = pd.DataFrame([dict(event_id="e", match="Leeds - Hull", start=_iso(4), outcome=o, odds=odds, p_fair=.4, ev=ev, godkand=g, skal=skal)
                      for o, odds, ev, g, skal in (("Leeds", 2.0, .04, True, ""), ("Draw", 3.4, -.05, False, "EV under 3%"),
                                                   ("Hull", 3.6, .06, False, D.BARA_BH))])
    h = DM.oddsceller(d, "Leeds", "Hull")
    assert "<span class='fo bra'><i>1</i><b>2.00</b><small>+4,0 %</small>" in h and "<i>X</i><b>3.40</b></span>" in h
    assert "fo nara" not in h                                   # 3.60 ligger utanför användarens odds
    assert DM.oddsceller(pd.DataFrame(), "Leeds", "Hull") == ""
    src = open(D.__file__, encoding="utf-8").read()
    assert "_x12_rader" not in src and "nlvlista" not in src
    huvud = DM.matchhuvud("Leeds", "Hull", _iso(4), h, spel="<div class='mkspel'></div>")
    assert huvud.startswith("<div class='mkh' role='button' tabindex='0' aria-expanded='false'>") and "class='mkspel'" in huvud


def test_vara_spel_syns_pa_matchkortet_och_samma_spel_star_en_gang():
    singel = dict(id="1", typ="singel", status="oppen", odds=1.47, titel="Birmingham under 2,5 kort")
    kombo = dict(id="2", typ="kombo", status="oppen", odds=2.4, ben=[dict(singel)])
    h = D._spelrader([(singel, singel), (kombo, kombo["ben"][0])])
    assert h.count("class='mkspel") == 1 and "Birmingham under 2,5 kort" in h and "1.47 · även kombo" in h
    assert "1.47 · i kombo" in D._spelrader([(kombo, kombo["ben"][0])])


def test_inga_glodande_eller_for_sma_texter_i_komponenterna():
    block = D.CSS.split("==== Gemensamma komponenter")[1]
    assert "gradient" not in block and "uppercase" not in block and not re.search(r"font-size:\d", block.replace("font-size:0", ""))


def test_klockslaget_ar_nar_unibets_pris_lastes_inte_nar_sidan_byggdes(tmp_path):
    import json
    from types import SimpleNamespace
    from felodds import tips as T
    b = SimpleNamespace(match=_tips()["match"], marknad=_tips()["marknad"], odds=1.70, meta=dict(marknadslinje=32.5, utfallstyp="OT_OVER"))
    assert T.last_tid(tmp_path, "hockey") is None
    (tmp_path / "inkorg_status.json").write_text(json.dumps(dict(tid="2026-12-30T18:00+00:00", hockey_last="2026-12-30T16:14+00:00")))
    x = T.linjelage([_tips()], [b], last=T.last_tid(tmp_path, "hockey"))[0]
    assert x["nu"]["tid"] == "2026-12-30T16:14+00:00" and "Unibet 17:14" in D._stoppdel(x)
    assert T.last_tid(tmp_path, "fotboll") == "2026-12-30T18:00+00:00"        # äldre statusfil utan fältet
