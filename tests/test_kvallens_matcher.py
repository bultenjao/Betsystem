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
                "' startar om '+mmss(kvar)", "setInterval(kvTick,1e3)", "'Live · uppdaterad '"):
        assert bit in js, bit
    # NHL:s förkortningar och namn skrivs som text; bara den fasta puckbilden sätts som HTML
    del_ = js.split("const NHLF=", 1)[1].split("kvRita();uppdateraKvall()", 1)[0]
    # innerHTML bara för fasta SVG-ikoner (pucken, fotbollens boll), aldrig för data från källan
    assert del_.count("innerHTML") == 8 and "b.innerHTML=PUCK;" in del_ and del_.count("innerHTML=BOLL;") == 5
    assert "box.innerHTML=PLAN_SVG;" in del_          # planritningen i startelvorna, en fast konstant
    assert "i.innerHTML=ikon;" in del_ and "['Shots On Goal',BOLL," in del_     # ikonerna är fasta konstanter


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
    assert ".nljb i.mest{background:#e5484d}" in dashboard.CSS
    assert ".nljb i{display:block;height:100%;background:#e8eef4" in dashboard.CSS


def test_farlig_chans_mal_minnet_och_engelska_utvisningar():
    from felodds import dashboard as D
    js = D._kassa_js()
    # farlig chans: skott från det farliga området eller retur inom 3 s, bara på fliken Matcher
    assert "c.farlig&&c.typ!=='goal'&&c.ord>st.sist" in js and "xg>=NHLX.farlig" in js       # farlig chans = xG över tröskeln (2026-12-07)
    assert "location.hash!=='#matcher'" in js and "'Farlig chans · '" in js and "'MÅL · '" in js
    # första hämtningen ger aldrig mål eller chans
    assert "const baslinje=st.sist<0||nu-st.tid>6e4;" in js and "if(!f||kvLage(g).kl==='kommer')continue;" in js
    # samma Matchstatistik och samma ställe efter omladdning
    assert "sessionStorage.setItem(KVMINNE" in js and "window.scrollTo(0,KVSTART.y||0)" in js
    assert "function kvSedan(t)" in js and "' % räddningar'" in js
    # utvisningarna med engelska namn
    assert "'cross-checking':'Cross-checking'" in js and "Fällning" not in js and "Hög klubba" not in js
    assert ".hmal .nlhand" in D.CSS and ".laddaom{position:relative;flex:none;width:34px;height:34px;border:0;" in dashboard.CSS


def test_sortering_tv_timeout_tidslinje_och_klickbara_kommande_matcher():
    from felodds import dashboard as D
    js = D._kassa_js()
    assert "st.k===k)st.dir=-st.dir;else{st.k=k;st.dir=k==='namn'?1:-1;}" in js      # mest först, sedan minst först
    assert "KVSORT[nyck]||(KVSORT[nyck]=mv?{k:'',dir:-1}:{k:'p',dir:-1})" in js     # standard: poäng, mest först
    assert "const TVPAUS=120," in js and "' · TV-timeout'" in js and "dd.secondaryReason==='tv-timeout'" in js
    assert "function kvTidslinje()" in js and "k.classList.toggle('harrapport',!!kvArtikel(g))" in js
    assert "'Live · uppdaterad '+kvSedan(t)" in js and "' s sedan'" in js
    assert ".sp-fotboll nav a[href='#matcher']{display:none}" not in dashboard.CSS
    assert "'historik','system','matcher','lag'].includes(f)" in js


def test_fotbollens_matchflik_visar_matcher_per_liga_med_1x2_och_kommande(tmp_path):
    import json
    import pandas as pd
    from felodds import dashboard as D
    nu = pd.Timestamp.now(tz="UTC")
    start = (nu + pd.Timedelta(hours=5)).isoformat()
    jf = pd.DataFrame([
        dict(event_id="e1", match="Getafe - Valencia", start=start, outcome="Getafe", p_modell=0.41, p_fair=0.38),
        dict(event_id="e1", match="Getafe - Valencia", start=start, outcome="Draw", p_modell=0.30, p_fair=0.31),
        dict(event_id="e1", match="Getafe - Valencia", start=start, outcome="Valencia", p_modell=0.29, p_fair=0.31)])
    (tmp_path / "kommande.json").write_text(json.dumps({"tid": "", "nhl": [], "fotboll": {
        "D1": [{"home": "Venezia", "away": "Sassuolo", "start": (nu + pd.Timedelta(hours=20)).isoformat()}],
        "SP1": [{"home": "Getafe", "away": "Valencia", "start": start}]}}), encoding="utf-8")
    html = D._fotboll_matcher(tmp_path, jf, {"e1": "laliga"})
    assert html.startswith("<div id='fotbollmatch' hidden>") and "La Liga" in html and "Bundesliga" in html and "Serie A" not in html
    assert html.count("class='fmk'") == 2           # Getafe–Valencia en gång trots att den finns i båda källorna
    assert "41 %" in html and "38 %" in html and "Vår modell" in html and "Marknaden" in html
    assert "Venezia" in html and "Sassuolo" in html


def test_spelare_ett_lag_i_taget_och_mobilblocket():
    """Spelare: lagrutor med logga och förkortning i mitten, ett lag i taget. Mobil: inga avkapade namn, stora tryckytor."""
    from felodds import dashboard as D
    js = D._kassa_js()
    assert "const KVLAG={};" in js and "el('div','nllagval')" in js and "el('button','nllv'+(sida===vald?' vald':''))" in js
    assert "sidor=sidor.filter(x=>x[0]===vald)" in js and "KVLAG[g.id]||'homeTeam'" in js
    assert ".nllagval{display:flex;justify-content:center" in dashboard.CSS
    mobil = D.CSS.split("/* Mobil (iPhone 15", 1)[1]
    for bit in (".fnamn em{white-space:normal", ".vvp{white-space:nowrap", ".kvstat .rmeny{display:grid;grid-template-columns:repeat(4",
                "details.tkmer summary{min-height:44px}", ".alh{flex-wrap:wrap", ".tkh{flex-wrap:wrap"):
        assert bit in mobil, bit


def test_tidslinje_med_prick_tata_rader_och_borttaget_fran_dagens_spel(tmp_path):
    """Tidslinjen har en vågrät linje med en prick där klockan är; Översikten har tätare rader men perioderna under varandra."""
    from felodds import dashboard as D
    js = D._kassa_js()
    assert "function tlAxel(tl,nu)" in js and "el('i','tlpunkt')" in js and "tlnu" not in js and "tlnu" not in dashboard.CSS
    assert ".tlpunkt{position:absolute" in dashboard.CSS
    assert "const pers=el('div','nlpers');p.append(pers);" in js and "repeat(var(--n" not in D.CSS   # inte bredvid varandra
    assert D.X12_FORKLARING == "<p class='sub fforkl'>Övre stapeln = marknaden · Tunna stapeln = vår modell</p>"
    html = D.build(tmp_path, user_dir=tmp_path)
    assert "class='mandag'" not in html and "anrop kvar</span>" not in html


def test_ingen_gron_glod_runt_gult_eller_rott_underlag():
    from felodds import dashboard as D
    src = Path(D.__file__).read_text()
    assert 'glod = _glod(x) if farg == "gron" else ""' in src


def test_tv_timeout_fortsatter_efter_omladdning():
    from felodds import dashboard as D
    js = D._kassa_js()
    assert "function kvTvStart(id,so)" in js and "KV.tv[g.id]=kvTvStart(g.id,sista.sortOrder)" in js
    assert "if(f&&f.s===so&&nu-f.t>=0&&nu-f.t<6e5)return f.t;" in js


def test_singlar_tre_i_bredd_och_kombos_tva_i_bredd():
    from felodds import dashboard as D
    t = dict(match="A - B", odds=1.8, p=0.66, oddschans=0.56, ev=0.18, titel="A under 26,5 skott på mål")
    html = D._listor_html([t], [])
    assert "<div class='tkgrid t3 n1'>" in html and "tkgrid t2" not in html
    assert ".tkgrid.t3{grid-template-columns:repeat(3,minmax(0,1fr))}" in D.CSS and ".tkgrid.t2{grid-template-columns:repeat(2,minmax(0,1fr))}" in dashboard.CSS


def test_hockeyn_har_ingen_ligavaljare_och_ingen_text_om_godkanda_ben(tmp_path):
    from felodds import dashboard as D
    html = D.build(tmp_path, user_dir=tmp_path)
    assert "data-grupp='hockey'" not in html and "1X2 i ordinarie tid</p>" not in html


def test_rutnatet_doljs_pa_mobilen_nar_matchkortet_finns():
    """Användarens önskemål 2026-12-07: på mobilen är rutnätet en dubblett av matchkorten."""
    assert ".nlk.harrapport,.nlv.allarapport{display:none}" in dashboard.CSS
    assert "classList.toggle('allarapport'" in dashboard._kassa_js()


def test_oversikten_har_inramad_utvisningsruta():
    js = dashboard._kassa_js()
    assert "const b=el('span','nlevb utv');b.append(el('i','',String(q.duration||'')));" in js
    assert ".nlevb.utv i{" in dashboard.CSS


def test_powerplay_och_tom_kasse_pa_livekortet():
    js = dashboard._kassa_js()
    assert "sit:kvSitNorm(g.situation)" in js and "m.d.includes('PP')" in js and "m.d.includes('EN')" in js
    assert "kvSattSit(e,g)" in js and "function kvSattTid(" in js
    m = dict(event_id="e1", home="Montréal Canadiens", away="Ottawa Senators", start="2026-12-07T00:00:00+00:00", lh=3.1, la=2.8,
             p_goal=.6, p_elo=.6, p_cal=.6, reg_1x2={"1": .45, "X": .22, "2": .33}, over_55=.5, over_65=.4, p_marknad=.56, malvakter={})
    kort = matchkort(m, pd.DataFrame())
    assert "<div hidden class='kvsit' data-sida='h'></div>" in kort and "<div hidden class='kvsit' data-sida='a'></div>" in kort


def test_momentum_v2_visar_powerplay_farliga_chanser_och_minut():
    js = dashboard.KASSA_JS
    assert "function kvPpBand(" in js and "function kvMinutText(" in js
    assert "'Tom kasse'" in js and "mmfarlig" in js and "mmnulinje" in js
    assert "Tryck på en minut" in js
    # etiketter som skulle krocka hoppas över, Tom kasse går före PP
    assert "lagd[b.s].some(" in js


def test_tv_timeout_utan_nedrakning_och_pp_foljer_matchklockan():
    """Användarens önskemål 2026-12-20: bara "TV-timeout", och PP-tiden räknas inte ned varje sekund."""
    from felodds import dashboard
    js = dashboard.KASSA_JS
    assert "return ' · TV-timeout';}" in js and "TVPAUS-(Date.now()-t)" not in js
    assert "Date.now()-s.t0" not in js and "const kvar=Math.max(0,s.sek);" in js


def test_mal_och_assist_pa_isen_ar_sma_morka_marken():
    """Startuppställningar under matchen: inga vita rutor, små mörka märken (2026-12-21)."""
    from felodds import dashboard as D
    css = D.CSS.split(".lnev{", 1)[1].split(".lnejsl{", 1)[0]
    assert "#f2f5f8" not in css
    assert "border-radius:999px" in css and "#141a21" in css
    assert "lnMarke(LNPUCK,x.g,x.g===1?'1 mål':x.g+' mål','m')" in D.KASSA_JS
    assert "classList.add('ny')" in D.KASSA_JS
