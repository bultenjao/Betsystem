"""Lagmärken, kortare tipskort och kurvan i historiken (användarens val 2026-12-06; bara visning)."""
from felodds import dashboard as D
from felodds import lagmarken as LM


def test_nhl_lag_far_logga_och_forkortning():
    i = LM.info("Minnesota Wild")
    assert i["kod"] == "MIN" and i["logga"].endswith("/MIN_dark.svg")
    assert "assets.nhle.com" in LM.marke("Montréal Canadiens")


def test_fotbollslag_far_farg_och_kod_utan_logga():
    assert LM.info("Borussia Dortmund")["kod"] == "BVB"
    assert LM.info("Manchester City")["kod"] == "MCI" and LM.info("Manchester United")["kod"] == "MUN"
    assert LM.info("Atletico Madrid")["kod"] == "ATM" and LM.info("Real Madrid")["kod"] == "RMA"
    assert LM.info("FC Schalke 04")["logga"] is None


def test_okant_lag_far_samma_farg_varje_gang():
    a, b = LM.info("Okänt FC Lag"), LM.info("Okänt FC Lag")
    assert a == b and a["kod"] == "OKA"


def test_lagnamn_escapas():
    assert "<script>" not in LM.matchrad("<script>x</script> - B")


def test_tipskortet_har_lagmarken_och_utfallbar_motivering():
    x = dict(match="Minnesota Wild - Philadelphia Flyers", val="Under 53.5", marknad="Antal skott på mål",
             odds=1.88, p=0.62, ev=0.1666, oddschans=0.53, traff=13, matcher=20, start="2026-12-06T01:00:00Z",
             senaste=[50, 55, 48, 60, 52, 49, 51, 47, 58, 53], grans=53.5, over=False, vantat=51.3)
    html = D._tipskort(1, x)
    assert "class='lm" in html and "MIN_dark.svg" in html
    assert "<details class='tkmer'>" in html


def test_historiken_har_kurva():
    rader = [D._historikrad("singel", "X under 4,5", "A - B", 1.8, "vann", 80.0, "2026-12-01T18:00:00Z", ev=0.12)]
    assert "class='hkurva'" in D._historik_html(rader)


def test_kombokortet_visar_benen_uträkningen_och_utbetalningen():
    c = dict(odds=2.42, p=0.59, ev=0.42,
             ben=[dict(match="FC Schalke 04 - Borussia Dortmund", val="Under 4.5", marknad="Totalt antal kort", odds=1.83,
                       p=0.71, oddschans=0.55, traff=16, matcher=20, start="2026-12-06T14:30:00Z"),
                  dict(match="Tottenham - Arsenal", val="Under 6.5", marknad="Antal hörnor av Arsenal", odds=1.32,
                       p=0.82, oddschans=0.76, traff=8, matcher=10, start="2026-12-06T16:30:00Z")])
    html = D._kombokort(c)
    assert "Båda spelen måste gå in" in html and html.count("class='kben'") == 2
    assert "1.83 × 1.32" in html and "242 kr" in html and "Modellen <b>59%</b>" in html


def test_singelkortet_visar_vad_100_kr_ger():
    x = dict(match="A - B", val="Under 4.5", marknad="Totalt antal kort", odds=1.83, p=0.71, ev=0.3, oddschans=0.55,
             traff=16, matcher=20, start="2026-12-06T14:30:00Z")
    assert "100 kr ger <b>183 kr</b>" in D._tipskort(1, x)
