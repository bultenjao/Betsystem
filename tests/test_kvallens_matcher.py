"""Kvällens NHL-matcher live på fliken Matcher (2026-12-06, användarens önskemål; bara visning)."""
from pathlib import Path

import pandas as pd

from felodds import dashboard
from felodds.dashboard_matcher import matchkort


def test_fliken_matcher_har_kvallens_matcher_overst(tmp_path):
    html = dashboard.build(tmp_path, user_dir=tmp_path)
    flik = html.split("<div class='flik' id='matcher'>", 1)[1]
    assert flik.index("Kvällens matcher</h2>") < flik.index("Matchrapporter")
    assert "id='nlvlista'" in flik
    js = dashboard._kassa_js()
    assert "@@NHLF@@" not in js and '"PIT": "#FCB514"' in js
    for bit in ("'/score/'+dag", "'right-rail','landing','boxscore','play-by-play'", "kvRitaAndra", "'Matchstatistik'",
                "['oversikt','Översikt'],['lag','Lag'],['spelare','Spelare'],['malvakter','Målvakter']", "'Skott utanför mål'",
                "'Målvaktsräddningar'", "'Boxplay'", "Paus efter", "efter förlängning", "12*36e5", "BORTA_EFTER=9*36e5",
                "' startar om '+mmss(kvar)", "setInterval(kvTick,1e3)", "'Uppdateras var 10:e sekund · senast '"):
        assert bit in js, bit
    # NHL:s förkortningar och namn skrivs som text; bara den fasta puckbilden sätts som HTML
    del_ = js.split("const NHLF=", 1)[1].split("kvRita();uppdateraKvall()", 1)[0]
    assert del_.count("innerHTML") == 1 and "b.innerHTML=PUCK;" in del_


def test_1x2_rader_och_matchkort_far_matchnyckel_for_stallningen():
    d = pd.DataFrame([dict(event_id="e1", match="Pittsburgh Penguins - San Jose Sharks", start="2026-12-06T20:00:00Z",
                           outcome=o, odds=od, p_fair=p, ev=-0.02, godkand=False)
                      for o, od, p in (("Pittsburgh Penguins", 2.2, .44), ("Draw", 4.0, .22), ("San Jose Sharks", 2.85, .34))])
    rad = dashboard._x12_rader(d, nhl=True)
    assert "data-nhlmatch='PIT|SJS|2026-12-06T20:00:00Z'" in rad and "class='kvlive' hidden" in rad
    assert "data-nhlmatch" not in dashboard._x12_rader(d)        # fotbollens rader är oförändrade
    m = dict(event_id="e1", home="Pittsburgh Penguins", away="San Jose Sharks", start="2026-12-06T20:00:00Z",
             lh=3.1, la=2.8, p_goal=.6, p_elo=.6, p_cal=.6, reg_1x2={"1": .45, "X": .22, "2": .33}, over_55=.5, over_65=.4,
             p_marknad=.56, malvakter={}, rapport=dict(hemma={}, borta={}))
    kort = matchkort(m, pd.DataFrame())
    assert "data-nhlmatch='PIT|SJS|2026-12-06T20:00:00Z'" in kort and "<div hidden class='kvlive'>" in kort
    assert kort.count("<div class='kvsog'></div>") == 2 and "<span class='kvpuls' aria-hidden='true'></span>" in kort


def test_cloudflare_tjansten_slapper_igenom_lagstatistik_och_utvisningar():
    w = Path(__file__).resolve().parents[1].joinpath("live/worker.js").read_text(encoding="utf-8")
    assert "(boxscore|right-rail|landing|play-by-play)" in w


def test_lagstaplarna_ar_roda_for_laget_med_mest_och_vita_annars():
    from felodds import dashboard as D
    js = D._kassa_js() if hasattr(D, "_kassa_js") else D.KASSA_JS
    assert "x.hn>x.an?'mest':''" in js and "x.an>x.hn?'mest':''" in js
    assert ".nljb i.mest{background:#e5484d}" in D.CSS
    assert ".nljb i{display:block;height:100%;background:#e8eef4" in D.CSS
