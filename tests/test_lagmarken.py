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
