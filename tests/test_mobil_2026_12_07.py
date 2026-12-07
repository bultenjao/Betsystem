"""Mobilvyn 2026-12-07: tätare stil, kompakta 1X2-rader, inga tomlägen, historik med bara utfallet och takten i paus."""
from felodds import dashboard


def _mobilblock() -> str:
    i = dashboard.CSS.find("/* Mobil v2")
    assert i > 0
    return dashboard.CSS[i:]


def test_mobilblocket_finns_och_ar_tatare():
    m = _mobilblock()
    assert "@media (max-width:640px)" in m
    assert ".hero h1{display:none}" in m                     # rubriken upprepar statusraden
    assert ".tomspel{display:none}" in m                # "Inget värt att spela" döljs helt
    assert ".fbar,.fforkl{display:none}" in m and ".fo.tom{display:none}" in m   # 1X2 utan staplar
    assert '"fm fodds" "ft fodds"' in m                      # oddsen bredvid lagen
    assert "html{font-size:15px}" in m


def test_tomlage_har_klass_for_att_doljas():
    assert dashboard.FOTBOLL_TOM.count("tomspel") == 0       # fotbollens startsida rörs inte
    import inspect
    src = inspect.getsource(dashboard)
    assert src.count("<p class='lugnrad tomspel'>") == 2 and "⏸" not in src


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
