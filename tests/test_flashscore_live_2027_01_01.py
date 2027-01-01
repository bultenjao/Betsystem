"""Flashscore som livekälla för fotbollens matcher (2027-01-01, användarens önskemål och besked att de sagt ja)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from felodds import dashboard as D

pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node saknas")
WORKER = (Path(__file__).resolve().parents[1] / "live/worker.js").read_text()

LISTA = ("<div id=\"score-data\"><h4>ENGLAND: Championship <a href=\"/standings/x/\">Standings</a></h4>"
         "<span class=\"live\">75'</span>Bristol City - West Ham<img src=\"b.gif\" class=\"rcard-1\"> <a href=\"/match/WrW749th/?s=2\" class=\"live\">1-2</a><br />"
         "<span class=\"live\">Half Time</span>Derby - Blackburn <a href=\"/match/nZxO0RuH/\" class=\"live\">0-1</a><br />"
         "<span>13:30</span>Millwall - Wolves <a href=\"/match/GWy1gqYj/\" class=\"fin\">2-0</a><br />"
         "<span class=\"status canceled\">Postponed</span>Hull - Leeds <a href=\"/match/GWy1gqYk/\" class=\"sched\">&nbsp;-&nbsp;</a><br />"
         "<h4>ENGLAND: Championship Women</h4><span class=\"live\">9'</span>Derby W - Hull W <a href=\"/match/AAAAAAAA/\" class=\"live\">3-0</a><br />")


def _h(t, ikon, txt, bred=""):
    return f"<div class=\"incident soccer\"><p class=\"i-field time{bred}\">{t}'</p><p class=\"i-field icon {ikon}\">&nbsp;</p>{txt}</div>"


SUMMA = ("<div id=\"main\"><h3><a>Swansea</a> - <a>QPR</a></h3><div class=\"detail\"><span><b>2-1</b></span> (1-1,1-0)</div>"
         "<div class=\"detail\"><span class=\"live\">2nd Half - 90+4'</span></div><div class=\"detail\">29.12.2026 20:45</div>"
         "<h4>1st Half: <b>1-1</b></h4><div class=\"detail\">" + _h(25, "ball", "Widell M. (Own goal) [QPR]")
         + _h("45+1", "ball", "Opoku J. (Eom Ji-Sung) [SWA]", "-wide") + _h(40, "y-card", "Kamara G. [QPR]") + "</div>"
         "<h4>2nd Half: <b>1-0</b></h4><div class=\"detail\">" + _h(61, "substitution", "Vale H. <span>(Mulugeta I.)</span> [QPR]")
         + _h(70, "yr-card", "Kamara G. [QPR]") + _h(75, "penalty-missed", "Vale H. (Penalty missed) [QPR]")
         + _h("90+2", "ball", "Cullen L. (Penalty) [SWA]", "-wide") + "</div></div>")


def _s(namn, h, a):
    return (f"<div data-testid=\"wcl-statistics\" data-size=\"small\"><div><div class=\"wcl-value_x\">{h}</div></div><span>{namn}</span>"
            f"<div>{a}</div><div data-testid=\"wcl-chart\"><i></i></div></div>")


STAT = (_s("Expected goals (xG)", "1.20", "0.10") + _s("Ball possession", "52%", "48%") + _s("Total shots", 16, 4) + _s("Shots on target", 7, 1)
        + _s("Corner kicks", 4, 3) + _s("Passes", "<b>87%</b><i>(328/379)</i>", "<b>87%</b><i>(297/342)</i>") + _s("Yellow cards", 0, 2)
        + _s("Red cards", 0, 1) + _s("Goalkeeper saves", 1, 5) + _s("Total shots", 99, 99))


def _node(js):
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-900:]
    return json.loads(r.stdout)


def _worker(js):
    return _node(WORKER.replace("export default", "const W =") + "\n(async()=>{" + js + "})();")


def test_listan_tar_bara_vara_ligor_och_ger_stallning_och_minut():
    l = _worker(f"console.log(JSON.stringify(fsLista({json.dumps(LISTA)})))")
    assert [(m["home"], m["away"], m["status"], m["hm"], m["am"]) for m in l] == [
        ("Bristol City", "West Ham", "75", "1", "2"), ("Derby", "Blackburn", "Half Time", "0", "1"),
        ("Millwall", "Wolves", "Finished", "2", "0"), ("Hull", "Leeds", "Postponed", "", "")]
    assert {m["liga"] for m in l} == {"153"}


def test_matchen_ger_statistik_och_handelser_pa_ratt_lag():
    d = _worker(f"console.log(JSON.stringify(fsMatch('WrW749th',{json.dumps(STAT)},{json.dumps(SUMMA)})))")
    st = {t: (h, a) for t, h, a in d["stat"]}
    assert st["Shots Total"] == ("16", "4") and st["Saves"] == ("1", "5") and st["xG"] == ("1.20", "0.10")
    assert st["Passes Total"] == ("379", "342") and st["Passes Accurate"] == ("328", "297")
    assert (d["status"], d["hm"], d["am"], d["datum"]) == ("90+4", "2", "1", "2026-12-29")
    assert [(m["t"], m["s"], m["n"], m["a"], m["sc"]) for m in d["mal"]] == [
        ("25", "a", "M. Widell (o.g.)", "", "0 - 1"), ("45+1", "h", "J. Opoku", "Eom Ji-Sung", "1 - 1"), ("90+2", "h", "L. Cullen (PG)", "", "2 - 1")]
    assert [(k["s"], k["k"]) for k in d["kort"]] == [("a", "y"), ("a", "yr")]
    assert d["byten"] == [dict(t="61", s="a", ut="I. Mulugeta", inn="H. Vale")]


def test_handelser_som_inte_stammer_med_stallningen_anvands_inte():
    d = _worker(f"console.log(JSON.stringify(fsMatch('WrW749th',{json.dumps(STAT)},{json.dumps(SUMMA.replace('<b>2-1</b>', '<b>3-1</b>'))})))")
    assert "mal" not in d and d["hm"] == "3" and d["stat"]


def test_tjansten_vilar_efter_ett_nej_och_gar_aldrig_runt_det():
    ut = _worker("let n=0;globalThis.fetch=async()=>{n++;return {ok:false,status:403,text:async()=>''};};"
                 "const q=u=>W.fetch(new Request('https://x'+u),{URSPRUNG:'https://s'});"
                 "const s=[(await q('/fs/lista')).status,(await q('/fs/lista')).status,(await q('/fs/match/WrW749th')).status,(await q('/fs/match/../x')).status];"
                 "console.log(JSON.stringify([s,n]))")
    assert ut == [[502, 502, 502, 404], 1]


def _klient(js):
    k = D.KASSA_JS
    def tag(a, b):
        i = k.index(a)
        return k[i:k.index(b, i)]
    kod = tag("const FS={lista", "async function uppdateraLive") + tag("function fbLage(st)", "// exakta namn går") + tag("function fbNum(x)", "function fbMin(")
    return _node("const LIVEBAS='x',FBLIG={E1:'153'};const document={getElementById:()=>null,querySelectorAll:()=>[]};const fbJson=JSON.parse;"
                 "const fbMatchar=(m,o)=>o.hn.includes(m.home)&&o.an.includes(m.away);let svar={},anrop=[];"
                 "async function hamtaJson(u){anrop.push(u);const v=svar[u.slice(1)];if(!v)throw 1;return v;}\n" + kod
                 + "\n(async()=>{const BEN=[{s:'fb',typ:'raddn',hn:['Southampton'],an:['Cardiff'],start:new Date().toISOString(),liga:'E1'}];" + js + "})();")


BAS = ("const API=[{id:'7',home:'Southampton',away:'Cardiff',liga:'153',status:'75',hm:'1',am:'0',gk:[0,3],rk:[0,0],stat:{skott:[16,2],sot:[7,1],farliga:[50,42],hornor:[4,3]}}];"
       "svar['/fs/lista']=[{id:'hbrWnNLt',liga:'153',home:'Southampton',away:'Cardiff',status:'76',hm:'2',am:'0'}];"
       "svar['/fs/match/hbrWnNLt']={id:'hbrWnNLt',status:'77',hm:'2',am:'0',stat:[['Shots Total','16','4'],['Shots On Goal','7','1'],['Saves','1','5'],['Yellow Cards','0','3']],"
       "kort:[{s:'a',k:'yr'}]};")


def test_flashscore_gar_fore_och_anfallen_ligger_kvar():
    m, n = _klient(BAS + "await fsHamta(BEN);await fsHamta(BEN);console.log(JSON.stringify([fsBlanda(API,BEN),anrop.length]));")
    assert len(m) == 1 and n == 2                           # högst en hämtning per 15 sekunder
    m = m[0]
    assert (m["id"], m["status"], m["hm"]) == ("7", "77", "2")
    assert m["stat"] == {"skott": [16, 4], "sot": [7, 1], "farliga": [50, 42], "hornor": [0, 0], "raddn": [1, 5], "gula": [0, 3], "roda": [0, 0]}
    assert m["gk"] is None and m["dg"] == [0, 1]


def test_matchen_syns_aven_om_apifootball_saknar_den():
    m = _klient(BAS + "await fsHamta(BEN);console.log(JSON.stringify(fsBlanda([],BEN)));")
    assert len(m) == 1 and m[0]["id"] == "fshbrWnNLt" and m[0]["stat"]["raddn"] == [1, 5]


def test_utan_flashscore_galler_apifootball_som_forut():
    ut = _klient(BAS + "svar={};const a=await fsHamta(BEN);await fsHamta(BEN);console.log(JSON.stringify([a,anrop.length,JSON.stringify(fsBlanda(API,BEN))===JSON.stringify(API)]));")
    assert ut == [False, 1, True]


def test_kallan_namns_inte_pa_sidan():
    assert not re.search(r"textContent[^;]*Flashscore", D.KASSA_JS)
