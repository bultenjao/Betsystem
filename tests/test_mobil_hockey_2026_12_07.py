"""Hockeyns mobilvy 2026-12-07 (användarens skärmbilder och svar på fyra frågor): en statusrad, Unibet som en rad när
kvällens filer är inne, korta fliknamn i matchrapporten och svenska procent (odds behåller punkten). Bara visning."""
import json
from datetime import datetime, timedelta, timezone

from felodds import dashboard
from felodds import dashboard_matcher as DM
from csshjalp import DATOR, MOBIL, css  # noqa: F401


def test_procent_skrivs_svenskt_men_odds_med_punkt():
    assert dashboard._p(-0.04, 1, True) == "−4,0 %"
    assert dashboard._p(0.015, 1, True) == "+1,5 %"
    assert dashboard._p(0.62) == "62 %"
    assert dashboard._p(0.0004, 1, True) == "0,0 %"          # noll får inget tecken
    src = open(dashboard.__file__, encoding="utf-8").read()
    assert "_p(r.ev, 1, True) if pd.notna(r.ev) and float(r.ev) > 0" in src and "<b>{r.odds:.2f}</b>" in src     # 1X2-rutorna (bara plusvärde sedan 2026-12-15)

def test_en_statusrad_med_uppdaterad_och_nasta():
    tider = "<span class='tsm'><span class='tsupp' data-uppd='2026-12-07T19:05:00+00:00'>uppdaterad <b>20:05</b></span> · nästa <b>20:30</b></span>"
    rad = dashboard._toppstatus("Inget spel idag", "1 singel idag", [], tider)
    hockey = rad.split("data-sport='hockey'>")[1].split("data-sport='fotboll'")[0]
    assert "Inget spel idag" in hockey and "uppdaterad <b>20:05</b>" in hockey and "nästa <b>20:30</b>" in hockey
    assert "uppdaterad <b>20:05</b>" in rad.split("data-sport='fotboll'>")[1]          # fotbollen har samma rad sedan 2026-12-08
    assert "querySelectorAll('[data-uppd]')" in open(dashboard.__file__, encoding="utf-8").read()          # tiden blir gul/röd när sidan är gammal


def test_unibet_blir_en_rad_nar_kvallens_filer_ar_inne(tmp_path):
    nu = datetime.now(timezone.utc)
    speldag = (nu - timedelta(hours=10)).strftime("%Y-%m-%d")
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(dict(datum=speldag, antal_filer=4, antal_granskade=720,
                                                                    felodds=[], granskad=nu.isoformat())), encoding="utf-8")
    al = "<section class='sektion attladda'><div class='al' data-sport='hockey'>LISTAN</div></section>"
    h = dashboard._hockeyfiler(tmp_path, speldag, al)       # ingen kommande-lista: inget saknas
    assert h["ihop"] and "details class='uladd ett'" in h["uppladdning"] and "LISTAN" in h["uppladdning"]
    assert "4 matcher granskade" in h["uppladdning"] and "0\u00a0tips" in h["uppladdning"]
    assert "matcher lästa" not in h["uppladdning"] and "Hela marknaden från Unibet" not in h["uppladdning"]
    # en av kvällens matcher saknar fil: uppladdningen visas som förut, med listan för sig
    (tmp_path / "kommande.json").write_text(json.dumps(dict(nhl=[dict(home="Boston Bruins", away="Buffalo Sabres",
                                                                       start=(nu + timedelta(hours=1)).isoformat())])), encoding="utf-8")
    if (nu + timedelta(hours=1) - timedelta(hours=10)).strftime("%Y-%m-%d") == speldag:
        h = dashboard._hockeyfiler(tmp_path, speldag, al)
        assert not h["ihop"] and "LISTAN" not in h["uppladdning"] and "Hela marknaden från Unibet" in h["uppladdning"]


def test_morgondagens_matcher_lyser_inte_gult_forran_deras_kvall():
    js = dashboard.KASSA_JS
    assert "g.classList.toggle('senare',sen)" in js and "if(!sen){kvar+=k;idag+=n;}" in js
    assert ".algrupp:not(.senare) .alc:not(.klar)" in js


def test_matchrapportens_flikar_i_anvandarens_ordning():
    import pandas as pd
    m = dict(event_id="e1", home="Tampa Bay Lightning", away="Columbus Blue Jackets", start="2026-12-08T00:10:00Z", lh=3.0, la=2.6,
             p_goal=.6, p_elo=.6, p_cal=.6, reg_1x2={"1": .45, "X": .22, "2": .33}, over_55=.5, over_65=.4, malvakter={},
             rapport=dict(hemma={}, borta={}))
    meny = DM.matchkort(m, pd.DataFrame()).split("class='rmeny'")[1].split("</div>")[0]
    ordning = [x.split("'")[0] for x in meny.split("data-rd='")[1:]]
    assert ordning == ["lagen", "uppstallning", "spelare", "malvakter", "notera"]
    for namn in (">Lag<", ">Line up", ">Spelare<", ">Målvakt<", ">Notera<"):
        assert namn in meny
    assert css("details.rapport .rmeny", MOBIL, "grid-template-columns") == "repeat(5,minmax(0,1fr))"


def test_lagfliken_har_lagens_loggor_och_namn_overst():
    t = dict(sasong=dict(gp=10), senaste10=dict(gp=10))
    html = DM._jamfor(t, t, "Tampa Bay Lightning", "Columbus Blue Jackets")
    assert "class='jlag h'" in html and "<b>TBL</b>" in html and "<b>CBJ</b>" in html


def test_okant_malvaktslage_visas_inte():
    t = dict(trolig_start=dict(namn="Jet Greaves", status="okänd"), malvakter=[])
    assert "okänd" not in DM._malvaktsblock(t, "Columbus Blue Jackets")
    t["trolig_start"]["status"] = "Confirmed"
    assert "bekräftad" in DM._malvaktsblock(t, "Columbus Blue Jackets")


def test_franvarande_har_samma_upplagg_och_kedjorna_far_nummer_ur_truppen():
    assert "<span class='anp anfr'>" in open(DM.__file__, encoding="utf-8").read()
    assert ".anp.anfr small{grid-column:1/-1}" in dashboard.CSS
    assert "if(!sp.dataset.nr){const f=s.filter(x=>x[1]===lnNorm(sp.dataset.namn))" in dashboard.KASSA_JS


def test_fotbollens_livematcher_star_overst_liga_for_liga():
    """Fotbollens Matcher (2026-12-07, användarens önskemål): pågående matcher alltid överst, delat liga för liga."""
    src = open(dashboard.__file__, encoding="utf-8").read()
    # sedan 2026-12-08 delas varje liga i Live, Kommande och Avslutade (användarens önskemål)
    assert "<div class='fmgrp{' live' if g == 'live' else ''}' data-g='{g}' hidden>" in src and "data-liga='{E(m.get('kod', ''))}'" in src
    js = dashboard.KASSA_JS
    assert "function fbOrdna()" in js and "fbRitaAndra();fbUpdRubrik();fbOrdna();}" in js
    assert "g.hidden=!n" in js              # en del (Live, Kommande, Avslutade) syns bara när den har matcher


def test_ingen_vit_ram_overst_pa_mobilen():
    assert css(".tlh.nasta", "", "border-color") == "var(--axis)" and not css(".tlh.nasta", "", "box-shadow")


def test_ingen_vit_list_i_telefonens_statusfalt():
    from felodds import dashboard
    assert css("html", "", "background") == css("body", "", "background") == "var(--page)"
    assert "env(safe-area-inset-top" in dashboard.CSS
    import inspect
    src = inspect.getsource(dashboard.build)
    assert "viewport-fit=cover" in src and "name='color-scheme' content='dark'" in src


def test_startade_fotbollsmatcher_star_kvar_i_kommande():
    from datetime import datetime, timezone
    from felodds import kommande as K
    nu = datetime(2026, 12, 7, 22, 0, tzinfo=timezone.utc)
    gammal = {"fotboll": {"I1": [dict(home="Lecce", away="Pisa", start="2026-12-07T19:45:00Z"),
                                 dict(home="Roma", away="Inter", start="2026-12-08T19:45:00Z")]},
              "fotboll_startade": {"I1": [dict(home="Genoa", away="Como", start="2026-12-07T08:00:00Z")]}}
    ny = {"fotboll": {"I1": [dict(home="Roma", away="Inter", start="2026-12-08T19:45:00Z")]}}
    ut = K.startade(gammal, ny, nu)
    assert [m["home"] for m in ut["I1"]] == ["Lecce"]          # Genoa startade för mer än 9 timmar sedan


def test_fotbollens_slutresultat_sparas_och_korten_star_kvar():
    from felodds import dashboard
    js = dashboard.KASSA_JS
    assert "betsystem-fbslut" in js and "fbSparaLista(LV.fb)" in js
    assert "sp=Object.values(FBC)" in js and "sp.find(pe)||sp.find(p)" in js           # slutresultatet efter omladdning
    assert "FBBORTA=9" in js and "2.5*36e5" not in js.split("function fbAktiva")[1][:400]


def test_mobil_ladda_om_till_vanster_och_sport_till_hoger():
    """Användarens önskemål 2026-12-07: på mobilen står ladda om-ikonen längst till vänster
    och sportväljaren längst till höger, märket i mitten."""
    from felodds import dashboard
    css = dashboard.CSS
    assert ".toppin{display:grid;grid-template-columns:1fr auto 1fr" in css
    assert ".toppin>.laddaom{grid-column:1;justify-self:start" in css
    assert ".toppin>.sport{grid-column:3;justify-self:end" in css
    # regeln ska komma efter den gamla centreringen så att den gäller
    assert css.index(".toppin>.sport{grid-column:3") > css.index(".toppin{justify-content:center")


def test_sportvaljaren_har_emojier_igen():
    """Användarens önskemål 2026-12-07: emojierna tillbaka i sportväljaren."""
    from felodds import dashboard
    assert "hockey:['🏒','Hockey'],fotboll:['⚽','Fotboll'],sammanfattning:['📊','Sammanfattning']" in dashboard.KASSA_JS
    for t in ("🏒 Hockey", "⚽ Fotboll", "📊 Sammanfattning", "<span class='sportikon'>🏒</span>"):
        assert t in dashboard.SPORTVALJARE
