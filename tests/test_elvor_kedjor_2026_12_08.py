"""Startelvor och kedjor så tidigt och rätt som möjligt (2026-12-08, användarens önskemål).

Sidan frågar själv Cloudflare-tjänsten: /dfo/<lag> (DailyFaceoffs kedjor) fram till nedsläpp och /fotboll/elvor/<liga>
(apifootball.com) från 75 minuter före avspark. Bara information: urval, sannolikheter och rättning ändras inte.
Varför det här spelet visas som korta rader med etikett."""
import json
import re
from pathlib import Path

from felodds import dashboard
from felodds import dashboard_matcher as DM
from felodds.dfo_hamta import SLUG
from felodds.tips import i_ord, punkter

ROOT = Path(__file__).resolve().parents[1]
WORKER = (ROOT / "live" / "worker.js").read_text(encoding="utf-8")


def test_tjansten_har_vagarna_och_slapper_bara_vara_lag_och_ligor():
    assert "/dfo/([a-z-]{4,40})$" in WORKER.replace("\\/", "/") and "/fotboll/elvor/(\\d{3})$" in WORKER.replace("\\/", "/")
    lag = set(re.findall(r"'([a-z-]+)'", WORKER[WORKER.index("const DFO_LAG"):WORKER.index("]);", WORKER.index("const DFO_LAG"))]))
    assert lag == set(SLUG.values())                                   # samma lag som molnkörningen, inget annat
    assert "new Set(['152', '153', '168', '175', '207', '302'])" in WORKER
    assert "sparad('d' + m[1], 600" in WORKER and "sparad('e' + m[1], 300" in WORKER   # tio och fem minuter i tjänsten
    assert "line-combinations" in WORKER and "/api/" not in WORKER     # samma sidor som robots.txt tillåter
    assert "APIkey=${encodeURIComponent(env.APIFOOTBALL_KEY)}" in WORKER and "fotbollDetalj(e)" in WORKER


def _lag(upp, namn="Spelare Ett"):
    return dict(linjer={"f1": [dict(namn=namn, nr=9, pos="c")], "g": [dict(namn="Mål Vakt", nr=1, pos="g")]},
                linjer_uppdaterad=upp)


def test_kedjorna_ligger_i_en_ram_som_sidan_fyller_pa():
    start = "2026-12-09T00:07:00Z"
    html, slappt = DM._uppstallning(_lag("2026-12-07T16:00:00Z"), _lag("2026-12-08T17:00:00Z"),
                                    "Carolina Hurricanes", "New York Rangers", start)
    assert slappt
    m = re.search(r"<div class='lnwrap' data-dfo='carolina-hurricanes\|new-york-rangers' data-ab='CAR\|NYR' "
                  r"data-start='2026-12-09T00:07:00\+00:00' data-ln='([^']+)'>", html)
    assert m
    data = json.loads(m.group(1).replace("&quot;", '"'))
    assert data["h"]["L"]["f1"] == [["Spelare Ett", "9", "c", ""]] and data["a"]["upp"] == "2026-12-08T17:00:00Z"
    assert "<template class='lnmall'><div class='lnis'><svg class='lnrink'" in html
    # okända lag: ingen ram, som förut
    html2, _ = DM._uppstallning({}, {}, "Okänt lag", "Annat lag", start)
    assert "lnwrap" not in html2 and "Inte släppta än" in html2


def test_sidan_fragar_tjansten_och_ritar_om():
    js = dashboard.KASSA_JS if hasattr(dashboard, "KASSA_JS") else ""
    html = dashboard.build(ROOT, user_dir=ROOT / "tests" / "_finns_inte")
    for t in ("async function lnDfoKoll()", "LIVEBAS+'/dfo/'+slug", "u>=start-14*36e5&&u<=start+36e5",
              "async function fbElvorKoll()", "LIVEBAS+'/fotboll/elvor/'+lid", "st-nu<=75*6e4&&nu-st<=15*6e4",
              "setInterval(lnDfoKoll,5*6e4)", "setInterval(fbElvorKoll,12e4)", "(spelar inte enligt NHL)"):
        assert t in html or t in js, t


def test_fotbollskortet_bar_de_ordinarie_och_tipskortet_en_plats_for_elvan():
    kort = dashboard._tipskort(1, dict(match="Lincoln City - Stoke City", liga="E1", start="2026-12-09T19:45:00+00:00",
                                       odds=1.8, p=0.65, oddschans=0.55, traff=7, matcher=10, val="Under 4.5",
                                       marknad="Total Corners by Lincoln City"))
    assert "<div class='tke' hidden data-start='2026-12-09T19:45:00+00:00' data-match='Lincoln City - Stoke City'></div>" in kort
    hockey = dashboard._tipskort(1, dict(match="St Louis Blues - Pittsburgh Penguins", start="2026-12-09T01:00:00Z",
                                         odds=1.8, p=0.65, oddschans=0.55, traff=7, matcher=10, val="Över 27.5"))
    assert "class='tke'" not in hockey


def test_varfor_ar_korta_rader_med_etikett():
    x = dict(traff=15, matcher=20, vantat=51.9, linje=55.5, p=0.6, oddschans=0.55)
    assert punkter(x, i_ord(x)[1]) == [("Bedömning", "Jämnt underlag kräver minst 16 av 20, här 15 av 20"),
                                       ("Modellen", "väntar 51,9 mot linjen 55,5")]
    gap = dict(x, p=0.75, oddschans=0.55)
    assert punkter(gap, i_ord(gap)[1])[-1][0] == "Obs"
    av = dict(traff=6, matcher=10, senaste=[7, 6, 3, 2, 4, 2, 5, 2, 6, 7], grans=4.5, over=False)
    assert punkter(av, "Avvakta")[0] == ("Bedömning", "Två av de tre senaste gick emot spelet")
    assert punkter(av, "Avvakta", elva_osaker=True)[0] == ("Bedömning", "Flera ordinarie saknas i startelvan")
