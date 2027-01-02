"""Rayo Vallecano-Atlético Madrid (2027-01-02) stod som "Matchen syns inte i livekällan än" fast båda källorna hade den:
de skriver "Atl. Madrid". Alla lag i de fem ligorna ska hittas under källornas stavningar."""
import json
import shutil
import subprocess

import pytest

from felodds import dashboard as DA
from felodds import lagmarken as LM
from felodds import livelage as LL

# livekällornas namn -> namnet på våra kort (bara de som skiljer sig åt)
NAMN = {"Atl. Madrid": "Atlético Madrid", "Ath Bilbao": "Athletic Bilbao", "Dep. A Coruna": "Deportivo La Coruña", "Betis": "Real Betis",
        "Racing Santander": "Real Racing Club de Santander", "Osasuna": "CA Osasuna", "Elche": "Elche CF", "Alaves": "Alavés",
        "Manchester Utd": "Manchester United", "Manchester City": "Manchester City", "Nottingham": "Nottingham Forest", "Hull": "Hull City",
        "Brighton": "Brighton and Hove Albion", "Newcastle": "Newcastle United", "Wolves": "Wolverhampton Wanderers", "QPR": "Queens Park Rangers",
        "West Brom": "West Bromwich Albion", "Sheffield Utd": "Sheffield United", "Blackburn": "Blackburn Rovers", "Charlton": "Charlton Athletic",
        "PSG": "Paris Saint Germain", "Monaco": "AS Monaco", "Lens": "RC Lens", "Le Mans": "Le Mans FC", "B. Monchengladbach": "Borussia Monchengladbach",
        "FC Koln": "1. FC Köln", "Union Berlin": "1. FC Union Berlin", "Schalke": "FC Schalke 04", "Dortmund": "Borussia Dortmund",
        "Mainz": "FSV Mainz 05", "Paderborn": "SC Paderborn", "Hoffenheim": "TSG Hoffenheim"}


@pytest.mark.parametrize("kalla,kort", NAMN.items())
def test_kallans_stavning_hittar_kortet(kalla, kort):
    kand, na = LM.livenamn(kort), LL._norm(kalla)
    los = any(na == b or na in b.split() or b in na.split() or na.startswith(b + " ") or b.startswith(na + " ") for b in kand)
    assert na in kand or los, (kalla, kand)
    assert LM.skilj_ok(kalla, LM.skilj(kort))


@pytest.mark.skipif(not shutil.which("node"), reason="node saknas")
def test_okand_stavning_pa_ena_laget_stoppar_inte_matchen():
    js = DA.KASSA_JS
    bit = js[js.index("function lagNorm("):js.index("function fbJson(")]
    ord_ = "const ORD=new Set();"
    samma = js[js.index("function sammaLag("):js.index("function nhlNorm(")]
    prov = """
    const nu=Date.now(),d=new Date(nu).toLocaleString('sv-SE',{timeZone:'Europe/Stockholm'}),o={hn:['rayo vallecano'],an:['atletico'],hs:[],as:[],lid:'302',start:nu};
    const m=(x)=>Object.assign({home:'Rayo Vallecano',away:'Atm',liga:'302',datum:d.slice(0,10),tid:d.slice(11,16)},x);
    console.log(JSON.stringify([fbMatchar(m({}),o),fbMatchar(m({datum:'',tid:''}),o),fbMatchar(m({}),o,true),fbMatchar(m({liga:'153'}),o),fbMatchar(m({liga:''}),o),
     fbMatchar(m({home:'Betis'}),o),fbMatchar(m({away:'Atm U19'}),o),fbMatchar(m({datum:'2020-01-01'}),o),fbMatchar(m({datum:'',tid:''}),{...o,start:nu-2*864e5})]));"""
    r = subprocess.run(["node", "-e", ord_ + "\n" + bit + samma + prov], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [True, True, False, False, False, False, False, False, False]
