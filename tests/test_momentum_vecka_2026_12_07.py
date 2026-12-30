"""Veckoknappar, Sammanfattning "Idag först", lagmärken på Pågår/Avgjort och fliken Momentum & Live bet (2026-12-07; bara visning)."""
import re

import pandas as pd

from felodds import dashboard as D
from felodds import vecka as VK
from felodds.dashboard_matcher import matchkort


def _rad(start, status="vann", p=0.6, kr=80.0):
    return dict(start=pd.Timestamp(start), kombo=False, status=status, p=p, kr=kr, marknad="Hörnor för laget",
                titel="A under 4,5 hörnor", linje=4.5, faktiskt=3.0, enhet="hörnor", tips=True)


def test_veckoknappar_ett_kort_i_taget_forvalt_senaste_med_avgjorda():
    rader = [_rad("2026-12-01T18:00Z"), _rad("2026-12-08T18:00Z", status="oppen", kr=None)]
    h = VK.veckoval(rader, "Fotboll", nu=pd.Timestamp("2026-12-09T12:00Z").to_pydatetime(), fran="2026-11-30T11:00:00+00:00")
    knappar = re.findall(r"<button[^>]*data-v='(\d+)'[^>]*>v\. (\d+)</button>", h)
    assert [k[0] for k in knappar] == ["49", "50"]
    assert "class='vkknapp vald' data-v='49'" in h            # förra veckan har avgjorda spel, den här bara öppna
    assert "<article data-v='49' class='vk" in h and "<article data-v='50' hidden class='vk" in h
    assert VK.veckoval([], "Fotboll") == ""
    js = D._kassa_js()
    assert "closest('.vkknapp')" in js and "if(ja)vaxIn(k);" in js


def test_sammanfattning_idag_forst_med_rader_per_sport(tmp_path):
    t = dict(match="Anaheim Ducks - Winnipeg Jets", start=(pd.Timestamp.now(tz="UTC") + pd.Timedelta(hours=3)).isoformat(),
             odds=1.78, p=0.66, oddschans=0.56, ev=0.17, titel="Winnipeg Jets under 26,5 skott på mål", traff=7, matcher=10)
    html = D._sammanfattning_html(tmp_path, [], [], [], [t], [])
    assert html.index(">Spel att ta<") < html.index("Sedan testperiodens start")
    assert "class='sfrad' role='button' tabindex='0' data-tillsport='hockey'" in html and "class='tkrad'" in html
    assert "status-rad" not in html                     # inga dubbla piller i hjälten
    tom = D._sammanfattning_html(tmp_path, [], [], [])
    assert "Inga spel just nu" in tom


def test_pagar_och_avgjort_har_lagmarken_och_basnivatexten_ar_borta():
    p = dict(typ="kombo", status="vann", odds=2.42, kr=142.0, forst="2026-12-06T14:00:00+00:00", sport="fotboll", id="k1",
             ben=[dict(titel="Under 4,5 kort", match="FC Schalke 04 - Borussia Dortmund", start="2026-12-06T14:00:00+00:00",
                       odds=1.83, linje=4.5, over=False, faktiskt=4.0, enhet="kort", status="vann", live=None)])
    kort = D._pkkort(p)
    assert "<div class='tkrad'><span class='lmkod'>" in kort and "1 av 1 inne" in kort
    t = dict(match="A - B", odds=1.8, p=0.66, oddschans=0.56, ev=0.18, titel="A under 26,5 skott på mål")
    assert "enkel basnivå" not in D._listor_html([t], [])


def test_momentum_flik_modell_och_vara_spel_i_matchkortet():
    js = D._kassa_js()
    assert "['momentum','Momentum & Live bet']" in js
    for bit in ("function kvVinst(M,D,kvar)", "function kvModell(art)", "function kvMomentumkurva(", "template.kvspel",
                "'Vinstchans live'", "'Momentum'", "'Våra spel i matchen'", "En riktlinje, ingen garanti.", "'Rättvist odds '",
                "!k.closest('.kvstat')"):
        assert bit in js, bit
    # Momentum & Live bet skriver ingen HTML från NHL som text-till-HTML
    del_ = js.split("const SVGNS=", 1)[1].split("function kvSedan", 1)[0]
    assert "innerHTML" not in del_
    m = dict(event_id="e1", home="Pittsburgh Penguins", away="San Jose Sharks", start="2026-12-06T20:00:00Z",
             lh=3.1, la=2.8, p_goal=.6, p_elo=.6, p_cal=.6, reg_1x2={"1": .45, "X": .22, "2": .33}, over_55=.5, over_65=.4,
             p_marknad=.56, malvakter={}, rapport=dict(hemma={}, borta={}))
    kort = matchkort(m, pd.DataFrame())
    assert "data-modell='{&quot;lh&quot;: 3.1, &quot;la&quot;: 2.8, &quot;p&quot;: 0.6}'" in kort
    post = dict(typ="singel", titel="Pittsburgh över 27,5 skott på mål", match="Pittsburgh Penguins - San Jose Sharks",
                start="2026-12-06T20:00:00+00:00", odds=1.8, linje=27.5, over=True, faktiskt=None, enhet="skott på mål",
                status="oppen", live=None, kr=None, forst="2026-12-06T20:00:00+00:00", sport="hockey", id="x1")
    ut = D._kvspel(kort, [post, post])
    assert ut.count("<template class='kvspel'>") == 1 and ut.count("data-id='x1'") == 1
    annan = dict(post, match="Boston Bruins - New York Rangers", id="x2")
    assert "kvspel" not in D._kvspel(kort, [annan])


def test_live_vinstchans_ar_modellen_fore_start_och_avgors_vid_slutet():
    """Samma räkning som i webbläsaren (kvRegl/kvVinst), här i Python: vid start = modellen, utan tid kvar = ställningen."""
    import math

    def pois(l):
        return [math.exp(-l) * l ** k / math.factorial(k) for k in range(16)]

    def regl(lh, la, d):
        a, b = pois(lh), pois(la)
        p1 = sum(a[i] * b[j] for i in range(16) for j in range(16) if d + i - j > 0)
        px = sum(a[i] * b[j] for i in range(16) for j in range(16) if d + i - j == 0)
        return p1, px
    lh, la, p = 3.1, 2.8, 0.56
    p1, px = regl(lh, la, 0)
    q = min(.7, max(.3, (p - p1) / px))
    assert abs(p1 + q * px - p) < 1e-9
    p1b, pxb = regl(lh * 0.5, la * 0.5, 1)           # ledning med ett mål halvvägs
    assert p1b + q * pxb > p
