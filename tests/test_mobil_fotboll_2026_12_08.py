"""Fotbollens mobilvy (2026-12-08, användarens önskemål): en statusrad, Unibet som en rad och Historik en rad per typ."""
import json
from datetime import datetime, timedelta, timezone

from felodds import dashboard
from csshjalp import DATOR, MOBIL, css  # noqa: F401


def _marknad(tmp_path, nu):
    (tmp_path / "fotboll_marknad.json").write_text(json.dumps(dict(
        tid=nu.isoformat(), granskade=553, kombos=[], tips=[],
        matcher=[dict(match="West Ham - Middlesbrough", start=(nu + timedelta(hours=20)).isoformat(), marknader=70)])),
        encoding="utf-8")


def test_unibet_blir_en_rad_med_listan_bakom_nar_inget_saknas(tmp_path):
    nu = datetime.now(timezone.utc)
    _marknad(tmp_path, nu)
    (tmp_path / "kommande.json").write_text(json.dumps(dict(tid=nu.isoformat(), nhl=[], fotboll={})), encoding="utf-8")
    al = "<section class='sektion attladda'>LISTAN</section>"
    d = dashboard._fotbollsfiler(tmp_path, al)
    assert d["ihop"] and "id='fotbollsfiler'" in d["uppladdning"] and "class='uladd ett'" in d["uppladdning"]
    assert "LISTAN" in d["uppladdning"] and "Ladda upp fler" in d["uppladdning"] and "id='ulistaf'" in d["uppladdning"]
    assert "1 match granskade" in d["uppladdning"] and "0 tips" in d["uppladdning"]
    # en match det närmaste dygnet saknar fil: listan står för sig, raden fälls ut till stegen
    (tmp_path / "kommande.json").write_text(json.dumps(dict(tid=nu.isoformat(), nhl=[], fotboll={"E1": [
        dict(home="Blackburn Rovers", away="Norwich City", start=(nu + timedelta(minutes=30)).isoformat())]})), encoding="utf-8")   # samma svenska dag till 23:30
    assert dashboard._fotboll_saknas(tmp_path) == 1
    d = dashboard._fotbollsfiler(tmp_path, al)
    assert not d["ihop"] and "LISTAN" not in d["uppladdning"] and "<details class='uladd'>" in d["uppladdning"]


def test_fotbollen_har_en_statusrad_utan_egna_tider_och_morgonrad():
    src = open(dashboard.__file__, encoding="utf-8").read()
    del_ = src[src.index("def _fotboll_html"):src.index("def build(")]
    assert "_morgonrad(" not in del_ and "Uppdaterad <b>" not in del_
    assert 'rad("fotboll", "⚽", f_rubrik, h_tider)' in src
    css = dashboard.CSS
    assert ".toppstatusin{white-space:normal;overflow:visible}" in css and ".u1t{white-space:normal;overflow:visible}" in css


def test_historikens_sammanfattning_en_hel_rad_per_typ_pa_mobilen():
    assert ".hlada .kpi{gap:8px;grid-template-columns:minmax(0,1fr)}" in dashboard.CSS


def test_fotbollens_matchkort_lag_pa_var_sin_rad_och_jamna_kort():
    """Användaren 2026-12-08: korten på Matcher var "ojämnt och snuskigt". Lagen på var sin rad med märket först och
    målen till höger, korten i en rad lika höga, startelvan som en rad längst ned."""
    src = open(dashboard.__file__, encoding="utf-8").read()
    assert "<small class='fmrk'></small></span><span class='fmm'></span></div>" in src
    css = dashboard.CSS
    assert ".fmlista{align-items:stretch}" in css and ".fmk{display:flex;flex-direction:column}" in css
    assert ".fmk .fmelva{margin-top:auto" in css and ".fmk .fmvs{display:none}" in css
    js = dashboard.KASSA_JS
    assert "k.querySelectorAll('.fmm')" in js and "classList.toggle('fmfor'" in js
    assert "Startelvan inte ute än · brukar starta" in src


def test_tidslinjen_staplar_manga_matcher_i_kolumner_utan_dubbletter():
    """2026-12-08: 20:45-rutan listade 14 rader (7 matcher två gånger) i en lång kolumn."""
    import pandas as pd
    from felodds import dashboard as D
    assert D._tlklass(2) == "tlmatch" and D._tlklass(8) == "tlmatch mang k2" and D._tlklass(14) == "tlmatch mang k3"
    t = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(hours=3)).isoformat()
    lag = [("Queens Park Rangers", "Wolves"), ("Swansea", "Bolton"), ("West Bromwich", "Cardiff City"),
           ("Wrexham", "Charlton"), ("Birmingham", "Watford"), ("West Ham", "Middlesbrough"), ("Blackburn", "Norwich")]
    matcher = [dict(match=f"{h} - {a}", start=t) for h, a in lag] + [dict(match=f"{h} - {a} ", start=t) for h, a in lag]
    html = D._tidslinje_fotboll(dict(matcher=matcher), pd.DataFrame())
    assert html.count("class='tlm'") == 7 and "7 matcher" in html and "tlmatch mang k2" in html
    assert css(".tlh.k2", DATOR, "flex-grow") == "2"
    assert css(".tlh.mang .tlms", "(max-width:899px)", "display") == "none"      # på mobilen räcker antalet
