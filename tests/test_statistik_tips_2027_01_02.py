"""Statistik visar bara tipsen som visats; allt annat ligger under Bakom kulisserna på Sammanfattning (2027-01-02)."""
import json

from felodds import dashboard as D
from felodds import januari as JAN
from felodds import pappersbok
from felodds import statistik as ST
from felodds import vecka as VK


def _spel(i, match, tips, status, odds=1.8, niva="mojligt", over=True):
    vinst = {"vann": 100 * (odds - 1), "forlorade": -100.0}.get(status)
    return dict(id=str(i), niva=niva, tips=tips, stat="hornor", familj="fb_hornor_lag", over=over, liga="E0", odds=odds, p=0.65,
                p_vagd=0.58, status=status, vinst=vinst, registrerad="2026-12-31T10:00:00+00:00", start="2026-12-31T15:00:00Z",
                match=match, val=f"{match.split(' - ')[0]} över 4.5 hörnor", linje=4.5, faktiskt=3.0, insats=100.0)


def _bok(tmp_path, monkeypatch):
    START = "2026-12-30T07:00:00+00:00"
    monkeypatch.setattr(JAN, "PA", True)
    monkeypatch.setattr(pappersbok, "AKTIV", "jan")
    monkeypatch.setitem(pappersbok.PERIODER, "jan", ("Januari", START, "2100-01-01T00:00:00+00:00"))
    monkeypatch.setitem(pappersbok.PERIODER, "test", ("Testperioden", pappersbok.TESTPERIOD_START, START))
    (tmp_path / "spelbok_fotboll.json").write_text(json.dumps({"spel": [
        _spel(1, "Arsenal - Fulham", True, "vann"), _spel(2, "Everton - Leeds", False, "forlorade"),
        _spel(3, "Hull - Brighton", False, "forlorade"), _spel(4, "Chelsea - Ipswich", False, "oppen", niva="kombo")]}), encoding="utf-8")


def test_statistik_raknar_bara_visade_tips(tmp_path, monkeypatch):
    _bok(tmp_path, monkeypatch)
    rader = ST.fotbollsrader(tmp_path)
    assert len(ST.visade(rader)) == 2 and len(ST.bakom(rader)) == 2          # singeln och kombon mot de två dolda
    sida = D._fotboll_statistik(tmp_path)
    assert "<b>1</b> av 1 gick in" in sida and "+80 kr" in sida and "Låset" not in sida
    assert "Per odds" in sida and "Per värde" in sida and "Singlar mot kombos" in sida


def test_bakom_kulisserna_har_resten_och_ar_hopfalld(tmp_path, monkeypatch):
    _bok(tmp_path, monkeypatch)
    html = D._sammanfattning_html(tmp_path, [], ST.fotbollsrader(tmp_path), [])
    fore, bakom = html.split("<details class='mer bakom'><summary>Bakom kulisserna</summary>")
    assert "−200 kr" not in fore and "+80 kr" in fore
    assert "Everton över 4,5 hörnor" in bakom and "Hull över 4,5 hörnor" in bakom and "Arsenal" not in bakom and "Chelsea" not in bakom
    assert "−200 kr" in bakom and "Låset" in bakom


def test_en_forlust_kallas_aldrig_bast():
    r = [dict(start=VK.veckostart(None, 0), kombo=False, status="forlorade", p=0.6, kr=-100.0, marknad="Kort", odds=1.8) for _ in range(2)]
    s = VK.sammanfatta(r, VK.veckostart(None, 0), VK.veckostart(None, -1))
    assert s["basta"] is None and s["samsta"]["namn"] == "Kort"


def test_vinnarspel_har_lagets_namn():
    x = dict(familj="dnb_reg", val="2", home="Vancouver Canucks", away="Seattle Kraken")
    assert D._rubrik(x) == "Seattle Kraken vinner, pengarna tillbaka vid oavgjort"
    assert D._rubrik(dict(x, familj="ml", val="Seattle Kraken")) == "Seattle Kraken vinner" and D._rubrik(dict(x, val="X")) == "Oavgjort"
