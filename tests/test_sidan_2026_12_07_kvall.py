"""Tidslinjen över hela bredden, alla fotbollsmatcher live, "I går" per speldag och mobilen (2026-12-07 kväll)."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from felodds import dashboard, lagmarken as LM

ROOT = Path(__file__).resolve().parents[1]


def test_tidslinjen_fyller_bredden_pa_datorn():
    css = dashboard.CSS
    assert "@media (min-width:900px){.tl{gap:10px}.tlh{flex:1 1 0;min-width:148px;max-width:none" in css


def test_alla_fotbollsmatcher_far_livekort_utan_tips(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    start = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat(timespec="seconds")
    (d / "kommande.json").write_text(json.dumps(dict(tid=datetime.now(timezone.utc).isoformat(), nhl=[], fotboll={
        "E1": [dict(home="Swansea City", away="Bolton Wanderers", start=start, inne=False)]})), encoding="utf-8")
    html = dashboard.build(ROOT, user_dir=tmp_path)
    kort = html.split("id='fotbollmatch'", 1)[1].split("</article>", 1)[0]
    assert "<article class='fmk' data-start=" in kort                       # inget tips, men följs live
    assert "data-hn='[&quot;swansea&quot;]'" in kort and "data-kort='SWA|BOL'" in kort
    assert "class='fmlive' hidden" in kort and "class='nlmer fbstat' hidden" in kort
    js = dashboard.KASSA_JS
    assert "function fbAktiva(){const nu=Date.now();return [...document.querySelectorAll('.fmk[data-hn]')]" in js
    assert "k.hidden=nu-Date.parse(k.dataset.start)>(k.dataset.utan?FBUTAN:FBBORTA)*36e5" in js   # 9 h; utan livedata 2 h (2026-12-14)


def test_lagkoden_tar_ortnamnet_och_apifootballs_namn_hittas():
    assert LM._kod("Bolton Wanderers") == "BOL" and LM._kod("Plymouth Argyle") == "PLY" and LM._kod("Wrexham AFC") == "WRE"


def test_igar_raknar_nhl_per_speldag(tmp_path):
    from felodds.dashboard_matcher import STHLM
    igar_kvall = (pd.Timestamp.now(tz=STHLM).normalize() - pd.Timedelta(days=1) + pd.Timedelta(hours=23)).tz_convert("UTC")
    natt = igar_kvall + pd.Timedelta(hours=3)              # nedsläpp kl. 02 svensk tid i dag = gårdagens speldag
    forrgar = natt - pd.Timedelta(days=1)                  # nattmatchen dygnet före = förrgårdagens speldag
    rader = [dashboard._historikrad("singel", "X", "A - B", 1.78, "vann", 78.0, natt),
             dashboard._historikrad("singel", "Y", "C - D", 1.89, "vann", 89.0, forrgar)]
    rad = dashboard._morgonrad(rader, tmp_path, "hockey")
    assert "I går: <b>1 av 1</b> tips gick in" in rad and "+78 kr" in rad


def test_mobilen_veckorader_rubriker_och_marke():
    css = dashboard.CSS
    assert ".vrad{grid-template-columns:64px minmax(0,1fr) auto;gap:10px}" in css       # beloppet går inte utanför
    assert ".hlm{display:flex;width:max-content;margin:0 0 5px}" in css
    assert "@media (min-width:641px){.hero{margin:18px 0 6px}" in css                 # mobilens egen marginal gäller
    assert ".marke .mdash{display:none}" in css and "nästa koll vid nästa körning" not in dashboard.build.__code__.co_consts
    assert dashboard._kort_datum("2026-12-19") == "19 dec"


def test_kvallens_matcher_visar_nedrakning_matchrapporten_starttid():
    js = dashboard.KASSA_JS
    assert "return 'Nedsläpp om '+(h?h+' h '+(m%60)+' min':m+' min');" in js
    assert "k.querySelector('.nlst').textContent=kvRutTxt(g,l)" in js
    assert "txt:'Nedsläpp '+new Date(g.start).toLocaleTimeString" in js              # kvLage oförändrad för övriga
