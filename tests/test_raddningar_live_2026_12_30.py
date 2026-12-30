"""Målvaktsräddningar följs live som övriga marknader (2026-12-30, användaren: "Ingen livedata" fast siffran fanns)."""
import json
import re
import shutil
import subprocess

import pytest

from felodds import dashboard as D, livelage as LL
from felodds.antalsmodell import STATISTIK as MARKNADER

SPEL = dict(match="Coventry City - Brentford", home="Coventry", away="Brentford", start="2026-12-30T19:30:00Z", stat="raddn",
            sida="away", linje=2.5, val="Brentford över 2.5 räddningar", familj="fb_raddn_lag", liga="E0", status="oppen")


def test_raddningsspel_har_rakaren_och_enheten():
    d = LL.beskrivning(SPEL, "fotboll")
    assert d["typ"] == "raddn" and d["sida"] == "away" and d["enhet"] == "räddningar" and d["over"] is True


def test_alla_fotbollens_marknader_har_rakare_utom_fouls():
    for stat in MARKNADER:
        if stat != "fouls":                                 # fouls granskas aldrig (plan avsnitt 64)
            assert LL.beskrivning(dict(SPEL, stat=stat, familj=f"fb_{stat}_lag"), "fotboll"), stat


def test_molnets_livebild_tar_med_raddningar_och_kraschar_inte():
    e = dict(match_id="1", statistics=[dict(type="Saves", home="2", away="3"), dict(type="Shots On Goal", home="4", away="4")])
    assert LL.fotboll_norm([e])[0]["stat"] == {"raddn": [2.0, 3.0], "sot": [4.0, 4.0]}


@pytest.mark.skipif(not shutil.which("node"), reason="node saknas")
def test_webblasaren_hamtar_raddningarna_ur_matchens_statistik():
    kod = re.search(r"const FBRD=\{\};\nasync function fbRaddn.*?return lista;\}", D.KASSA_JS, re.S).group(0)
    js = ("const LIVEBAS='x',FBLIG={};let n=0,ok=true;const fbMatchar=(m,o)=>m.home===o.hn[0];"
          "async function hamtaJson(u){n++;if(!ok)throw 1;return {stat:[['Saves','2','3']]};}\n" + kod + """
(async()=>{const ben=[{typ:'raddn',hn:['A'],an:['B'],start:'2026-12-30T19:30:00Z',liga:'E0'},{typ:'kort',hn:['C'],an:['D'],start:'2026-12-30T19:30:00Z'}];
const lista=()=>[{id:'7',home:'A',stat:{sot:[4,4]}},{id:'8',home:'C',stat:{}}];
const a=await fbRaddn(lista(),ben);ok=false;const b=await fbRaddn(lista(),ben);const c=await fbRaddn([{id:'7',home:'A',stat:{raddn:[5,5]}}],ben);
console.log(JSON.stringify([a[0].stat,a[1].stat,b[0].stat.raddn,c[0].stat.raddn,n]));})()""")
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert json.loads(r.stdout) == [{"sot": [4, 4], "raddn": [2, 3]}, {}, [2, 3], [5, 5], 2], r.stderr[-500:]
