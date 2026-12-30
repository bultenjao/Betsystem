"""Designlyftet, del 4 och 5: Statistik, Sammanfattning och Lag (2026-12-30; bara visning)."""
import re

from csshjalp import MOBIL, css

from felodds import dashboard as D
from felodds import statistik as ST
from felodds.lagsidor_webb import LAG_JS


def _grupp(namn, vunna, n, kr, spel=None):
    return {"namn": namn, "vunna": vunna, "avgjorda": n, "spel": spel or n, "kr": kr, "roi": kr / (100 * n) if n else 0.0, "modell": 0.64}


def test_rader_med_fa_spel_tonas_ned_och_visar_ingen_procent():
    html = ST._tabell("Per marknad", [_grupp("Lagets skott på mål", 7, 12, 120.0), _grupp("Vinnare", 1, 1, 80.0),
                                      _grupp("Spelarens skott", 0, 0, 0.0, spel=1)])
    stor, liten = html.split("Vinnare")
    assert "7 av 12" in stor and "58 %" in stor and "få spel" not in stor
    assert "få spel" in liten and "100 %" not in liten          # 1 av 1 ser inte ut som ett resultat
    assert "Väntar: Spelarens skott (1)" in html


def test_noll_kronor_far_inget_plustecken():
    assert "+0" not in ST.kompakt_html([], "Hockey", "", "hockey") and "Inga avgjorda singlar" in ST.kompakt_html([], "Hockey", "", "hockey")


def test_lag_har_en_vaxel_och_filterknappar_i_stallet_for_tva_vaxlar():
    assert LAG_JS.count("<div class='lgval'>${lgToppVal()}<div class='hfilter'>") == 2      # tabellen och spelarlistan
    assert "aria-pressed" in LAG_JS and "Sortera efter" in LAG_JS
    assert css(".ltr", "", "gap") == "12px" and css(".ltr", MOBIL, "gap") == "8px"          # luft mellan talen


def test_inga_farger_toningar_eller_sma_tryckytor():
    assert "radial-gradient(120% 140%" not in D.CSS
    for sel in (".sportknapp", ".laddaom", ".algh", ".lnval button", "details.elva>summary"):
        px = css(sel, "", "min-height") or css(sel, "", "height")
        assert int(re.match(r"\d+", px)[0]) >= 44, sel
    assert "summary:focus-visible" in D.CSS


def test_ingen_livedata_sags_forst_nar_matchen_har_borjat():
    b = {"status": "oppen", "linje": 2.5, "enhet": "räddningar"}
    assert "Ingen livedata" not in D._livedel(dict(b, start="2099-01-01T20:00:00Z"))
    assert "Ingen livedata" in D._livedel(dict(b, start="2026-12-01T20:00:00Z"))
