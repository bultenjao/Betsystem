"""Värdet i procent på tipsen och plus/minus i procent i historiken (användarens önskemål 2026-12-06; bara visning)."""
from felodds import dashboard as D


def test_procent_med_tecken():
    assert D._pct(0.123) == "+12 %"
    assert D._pct(-0.04) == "−4 %"
    assert D._pct(0.001) == "0 %"


def test_singelkortet_visar_vardet_vid_oddset():
    x = dict(match="Minnesota Wild - Philadelphia Flyers", val="Under 53.5", marknad="Antal skott på mål",
             odds=1.88, p=0.62, ev=0.1666, oddschans=0.53, traff=13, matcher=20, start="2026-12-06T01:00:00Z")
    html = D._tipskort(1, x)
    assert "Värde <b>+17 %</b>" in html and "vchip pos" not in html      # neutral färg: bedömningen väger tyngst (2026-12-30)


def test_kombokortet_visar_vardet():
    c = dict(odds=2.4, p=0.45, ev=0.08, ben=[dict(match="A - B", val="Under 4.5", odds=1.6),
                                              dict(match="C - D", val="Under 2.5", odds=1.5)])
    assert "+8 %" in D._kombokort(c)


def test_historiken_visar_avkastning_och_varde():
    rader = [D._historikrad("singel", "X under 4,5", "A - B", 1.8, "vann", 80.0, "2026-12-01T18:00:00Z", ev=0.12),
             D._historikrad("singel", "Y under 2,5", "C - D", 1.7, "forlorade", -100.0, "2026-12-02T18:00:00Z", ev=0.09),
             D._historikrad("singel", "Z under 5,5", "E - F", 1.6, "oppen", None, "2026-12-03T18:00:00Z", ev=0.2)]
    html = D._historik_html(rader)
    assert "−20 kr</b>" in html and ">−10 %</b>" in html          # −20 kr på två avgjorda spel à 100 kr
    assert "+12 % värde" in html and "+20 % värde" in html
