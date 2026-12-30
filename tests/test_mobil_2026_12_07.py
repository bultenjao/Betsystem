"""Mobilvyn 2026-12-07: tätare stil, kompakta 1X2-rader, inga tomlägen, historik med bara utfallet och takten i paus."""
from felodds import dashboard
from csshjalp import DATOR, MOBIL, css  # noqa: F401


def _mobilblock() -> str:
    i = dashboard.CSS.find("/* Mobil v2")
    assert i > 0
    return dashboard.CSS[i:]


def test_mobilblocket_finns_och_ar_tatare():
    m = _mobilblock()
    assert "@media (max-width:640px)" in m
    assert css(".hero h1", MOBIL, "display") == "none"                     # rubriken upprepar statusraden
    assert css(".fbar", MOBIL, "display") == css(".fforkl", MOBIL, "display") == css(".fo.tom", MOBIL, "display") == "none"   # 1X2 utan staplar
    assert '"fm fodds" "ft fodds"' in m                      # oddsen bredvid lagen
    assert css("html", MOBIL, "font-size") == "var(--t3)"


def test_tomt_lage_sager_nasta_hamtning_och_doljs_nar_spel_finns():
    """Inga spel: en ruta med nästa hämtning (2026-12-30); webbläsaren visar den när det sista spelet har börjat."""
    h = dashboard._inga_spel("fotboll")
    assert "Inga nya spel än." in h and "data-tider='9,12,17,19'" in h and " hidden" not in h
    assert " hidden" in dashboard._inga_spel("hockey", True) and "data-tider='10,12,19,21'" in dashboard._inga_spel("hockey")
    assert "function nastaHamtning()" in dashboard.KASSA_JS and "tomspel[data-sport]" in dashboard.KASSA_JS


def test_spelansvar_under_teknik_utan_sidfot():
    # användarens val 2026-12-07: ingen sidfot; 18+, Spelpaus och Stödlinjen ligger under Teknik på båda sporterna
    assert "Spelpaus.se" in dashboard.SPELANSVAR and "Stödlinjen 020-81 91 00" in dashboard.SPELANSVAR
    import inspect
    src = inspect.getsource(dashboard)
    assert src.count("SPELANSVAR") >= 3 and "<footer>" not in src and "Logga ut" not in src
    assert "giltigt svar" not in src


def test_live_raknaren_dold_nar_hidden():
    assert ".tslive[hidden]{display:none}" in dashboard.CSS


def test_sammanfattningens_pagar_far_ingen_ram():
    assert "section.blk.kompakt{background:none;border:0" in dashboard.CSS


def test_historiken_visar_bara_utfallet():
    typ = {"kombo": "Kombo", "system": "Systemets spel"}
    ord_ = {"oppen": "väntar", "ogiltigt": "ogiltigt"}
    r = {"typ": "singel", "status": "vann", "detalj": "slutade 39 skott på mål (MIN 21, PHI 18; NHL)"}
    assert dashboard._hutfall(r, typ, ord_) == "39 skott på mål"
    k = {"typ": "kombo", "status": "forlorade", "detalj": "slutade 7 hörnor · slutade 2 hörnor"}
    assert dashboard._hutfall(k, typ, ord_) == "Kombo · 7 hörnor · 2 hörnor"
    assert dashboard._hutfall({"typ": "singel", "status": "oppen", "detalj": ""}, typ, ord_) == "väntar"
    assert dashboard._hutfall({"typ": "singel", "status": "vann", "detalj": ""}, typ, ord_) == ""


def test_takten_raknar_pausen_som_spelade_perioder():
    js = dashboard.KASSA_JS
    assert "if(!klar&&g.paus&&g.period>=1)andel=Math.min(1,g.period/3);" in js


def test_menyns_ordning(tmp_path):
    import inspect
    src = inspect.getsource(dashboard)
    i = src.find('(("idag", "Dagens spel")')
    rad = src[i:i + 200]
    assert [rad.index(x) for x in ('"idag"', '"matcher"', '"historik"', '"system"')] == sorted(
        rad.index(x) for x in ('"idag"', '"matcher"', '"historik"', '"system"'))


def test_momentum_ritas_som_staplar_per_minut():
    js = dashboard.KASSA_JS
    assert "function kvMomStaplar(" in js and "kvMomStaplar(s,ser,x,y,H,fh,fa);" in js
    i = js.find("function kvMomentumkurva(")
    kropp = js[i:js.find("\nfunction ", i + 10)]
    assert "kvTvafarg" not in kropp and "mmlinje" not in kropp      # ingen yta eller linje längre
    assert "Math.floor(t/60)" in js                                   # en stapel per minut
