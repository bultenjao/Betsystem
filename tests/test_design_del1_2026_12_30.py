"""Felen som rättades före designlyftet 2026-12-30 (bara visning) och den sparade NHL-kopian."""
import json
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from felodds import dashboard as D
from felodds import januari as JAN
from csshjalp import DATOR, MOBIL, css  # noqa: F401

ROT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROT / "scripts"))


def _js(kod: str):
    if not shutil.which("node"):
        pytest.skip("node saknas")
    r = subprocess.run(["node", "-e", kod], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def _funk(namn: str, js: str = None) -> str:
    """En funktion ur sidans skript (slutar där nästa rad börjar med något annat än blanksteg)."""
    rader = (js or D.KASSA_JS)[(js or D.KASSA_JS).index(f"function {namn}("):].split("\n")
    ut = [rader[0]]
    for r in rader[1:]:
        if not r.startswith(" "):
            break
        ut.append(r)
    return "\n".join(ut)


def test_ingen_upprakning_av_pengar_och_resultat():
    # uppräkningen kunde börja före noll ("-76 av 14", "+-371 kr"); talen visas nu direkt
    assert "function rakna(" not in D.KASSA_JS and "rakna(" not in D.KASSA_JS


def test_kombon_ar_inne_forst_nar_alla_ben_ar_inne():
    kod = """
    class CL{constructor(...a){this.s=new Set(a)}add(x){this.s.add(x)}remove(...a){a.forEach(x=>this.s.delete(x))}contains(x){return this.s.has(x)}}
    function kort(ben){const ord={textContent:''},ikon={textContent:''};const b=ben.map(([st,live])=>({dataset:{st},querySelector:q=>live?{live}:null}));
     return {dataset:{st:'oppen',start:new Date(Date.now()-36e5).toISOString(),sport:'fotboll'},classList:new CL('pk','kombo'),ord,ikon,
      querySelectorAll:q=>q==='.pkben'?b:[],querySelector:q=>q==='.pkst .pkord'?ord:q==='.pkst .pkikon'?ikon:null};}
    const K=[kort([['oppen','livein'],['oppen',null]]),kort([['oppen','livein'],['vann',null]]),kort([['oppen','livein'],['forlorade',null]]),
             kort([['oppen','pagar'],['oppen','livein']])];
    const document={querySelectorAll:q=>q==='.pk'?K:[]};
    function ritaBen(e){return e.live} function visaStartade(){} function rensaAvgjort(){} function doljStartade(){} function ritaLage(){}
    """ + _funk("pkSlut") + "\n" + _funk("ritaLive") + "\nritaLive();console.log(JSON.stringify(K.map(k=>[k.ord.textContent,k.classList.contains('livein'),k.ikon.textContent])));"
    assert _js(kod) == [["Pågår · 1 av 2 inne", False, ""], ["Alla ben inne", True, "✓"], ["Gick emot", False, "✕"], ["Live · 1 av 2 inne", False, ""]]


def test_nasta_korning_raknas_efter_klockan():
    tider = D._korningstider(datetime(2026, 12, 30, 1, 50, tzinfo=ZoneInfo("Europe/Stockholm")))
    assert tider == sorted(tider) and {"00:00", "02:45", "07:30", "09:00", "10:00", "18:00", "21:00"} <= set(tider)
    bas = """
    function kor(kl,byggd,sen){const e={getAttribute:()=>TIDER,classList:{toggle(k,v){e.gul=v}},textContent:'',
      parentNode:{querySelector:()=>({getAttribute:()=>byggd})},closest:()=>({querySelector:()=>sen?{}:null})};
     const document={querySelectorAll:()=>[e]};const D0=globalThis.Date;const nu=D0.parse(kl);
     class Date extends D0{constructor(...a){super(...(a.length?a:[nu]))}static now(){return nu}static parse(x){return D0.parse(x)}}
     KROPP nastaKorning();return [e.textContent,!!e.gul];}
    """.replace("TIDER", json.dumps(",".join(tider)))
    js = D.ULADDA_JS[D.ULADDA_JS.index("  function nastaKorning() {"):]
    js = js[:js.index("\n  }\n") + 4]
    ut = _js(bas.replace("KROPP", js) + """
    console.log(JSON.stringify([kor('2026-12-30T00:51:00Z','2026-12-30T00:40:00Z'),
      kor('2026-12-30T00:51:00Z','2026-12-29T22:40:00Z'),kor('2026-12-30T00:51:00Z','2026-12-29T22:40:00Z',true),
      kor('2026-12-30T22:59:00Z','2026-12-30T22:50:00Z')]));""")
    assert ut[0] == ["nästa 02:45", False] and ut[1] == ["körningen 00:45 är sen", True]
    assert ut[2] == ["nästa 02:45", False] and ut[3] == ["nästa 00:00", False]


def _tips(**kw):
    start = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    return dict(dict(match="Boston Bruins - New Jersey Devils", start=start, val="Boston Bruins under 28.5 skott på mål", odds=1.8, p=.64,
                     ev=.15, oddschans=.52, traff=8, matcher=10, linje=28.5), **kw)


def test_startade_spel_doljs_bland_dagens_singlar():
    html = D._listor_html([_tips()], [dict(odds=2.4, p=.5, ev=.2, ben=[_tips(), _tips(match="A - B")])])
    assert html.count("<div class='tkdel'>") == 1 and "1 singel · 1 kombo" in html and html.count("<article class='tk") == len(__import__("re").findall("<article class=.tk[^>]*data-start=.20", html)) == 2
    assert "article.tk[data-start]" in _funk("doljStartade") and "doljStartade()" in _funk("ritaLive")
    assert css(".tk[hidden]", "", "display") == "none"


def test_statusraden_har_samma_ord_i_python_och_webblasaren():
    fall = [(0, 0, 0, 0), (3, 0, 1, 0), (0, 1, 4, 0), (2, 1, 3, 2), (0, 0, 0, 2), (0, 0, 2, 1)]
    ut = _js(_funk("lageText") + f"\nconsole.log(JSON.stringify({json.dumps(fall)}.map(x=>lageText(...x,'Inget spel idag'))));")
    assert ut == [D._lagestext(*x, "Inget spel idag") for x in fall]
    nu = datetime.now(timezone.utc).isoformat()
    p = dict(typ="singel", status="oppen", forst=nu, start=nu, sport="hockey")
    rad = D._toppstatus("3 spel att ta", "Inget spel idag", [p, dict(p, status="vann")])
    assert ">1 pågår</span>" in rad and "data-klara='1'" in rad


def test_vunnet_ben_i_forlorad_kombo_ar_gront():
    assert css(".pk.forlorade:not(.kombo) .pkfyll", "", "background") == css(".pkben.forlorade .pkfyll", "", "background") == "var(--neg)"
    assert css(".pkben.vann .pkfyll", "", "background") == "var(--good)" and ".pk.forlorade .pkfyll" not in D.CSS


def test_matchkortet_visar_hela_lagnamnet_pa_egen_rad():
    import pandas as pd
    from felodds import dashboard_matcher as DM
    m = dict(event_id="e1", home="Tampa Bay Lightning", away="Columbus Blue Jackets", start="2026-12-08T00:10:00Z", lh=3.0, la=2.6,
             p_goal=.6, p_elo=.6, p_cal=.6, reg_1x2={"1": .45, "X": .22, "2": .33}, over_55=.5, over_65=.4, malvakter={},
             rapport=dict(hemma={}, borta={}))
    html = DM.matchkort(m, pd.DataFrame())
    assert "<b>Tampa Bay Lightning</b>" in html and "<b>Columbus Blue Jackets</b>" in html and html.count("class='fmlag'") == 2
    assert css(".fmln b", "", "text-overflow") == "ellipsis"


def test_sammanvagd_star_under_varfor(monkeypatch):
    monkeypatch.setattr(JAN, "PA", True)
    fore, efter = D._tipskort(1, _tips(p_vagd=.58)).split("Varför det här spelet")
    assert "Sammanvägd" not in fore and "<dd>58 %, mitt emellan" in efter
    assert "Sammanvägd" not in D._tipskort(1, _tips())          # inget räknas fram i efterhand


def test_gammal_sparad_nhl_data_anvands_inte(tmp_path):
    import moln
    raw = tmp_path / "data" / "raw"
    (raw / "moneypuck").mkdir(parents=True)

    def skriv(sista: str):
        dagar = [(date(2026, 12, 1) + timedelta(days=i)).isoformat() for i in range(60)]
        (raw / "nhl_games_20262027.json").write_text(json.dumps(
            [dict(gameDate=d, gameScheduleStateId=1, gameStateId=7 if d <= sista else 1) for d in dagar for _ in range(3)]))
    skriv("2026-12-03")
    assert moln.nhl_data_gammal(raw, date(2026, 12, 30))
    skriv("2026-12-28")
    assert not moln.nhl_data_gammal(raw, date(2026, 12, 30))
    flode = (ROT / ".github" / "workflows" / "dagens.yml").read_text(encoding="utf-8")
    assert "actions/cache/save@v4" in flode and "steps.kor.outputs.nhl == 'ja'" in flode and "uses: actions/cache@v4" not in flode


def test_brentford_och_brest_ar_olika_lag():
    # samma färg och kod gav Brentford Brests klubbmärke (2026-12-30)
    from felodds import lagmarken as LM
    assert LM._nyckel("Brentford") != LM._nyckel("Brest")
