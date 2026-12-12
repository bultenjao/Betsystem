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
    assert "Båda spelen måste gå in" not in html and html.count("class='kben'") == 2     # lugnare kort (2026-12-12)
    assert "1.83 × 1.32" in html and "242 kr" not in html and "<div class='kbena'>" in html and "Modellen <b>59 %</b>" in html


def test_singelkortet_visar_inte_vad_100_kr_ger():
    x = dict(match="A - B", val="Under 4.5", marknad="Totalt antal kort", odds=1.83, p=0.71, ev=0.3, oddschans=0.55,
             traff=16, matcher=20, start="2026-12-06T14:30:00Z")
    assert "100 kr ger" not in D._tipskort(1, x)       # borttaget på användarens begäran (2026-12-12)


def _fake_anropa(nyckel, action=None, league_id=None, **_):
    if action == "get_teams":
        return {"152": [dict(team_name="Arsenal", team_badge="https://apiv3.apifootball.com/badges/141_arsenal.jpg"),
                        dict(team_name="Chelsea", team_badge="https://evil.example/badge.jpg"),
                        dict(team_name="Spurs", team_badge=f"https://apiv3.apifootball.com/badges/{nyckel}.jpg")]}.get(league_id, [])
    return {"fel": "okänd"}


def test_klubbmarken_hamtas_sparas_utan_nyckel_och_visas(tmp_path):
    import json
    from datetime import datetime, timezone
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "fotboll_startelva_ligor.json").write_text(json.dumps({"E0": "152", "E1": "153"}))
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    assert LM.hamta(tmp_path, now=now, anropa=_fake_anropa, nyckel="hemlig123")
    text = (tmp_path / "data" / LM.KLUBBFIL).read_text()
    assert "hemlig123" not in text and "evil.example" not in text and "141_arsenal.jpg" in text
    assert not LM.hamta(tmp_path, now=now, anropa=_fake_anropa, nyckel="hemlig123")     # högst en gång i månaden
    try:
        assert LM.ladda(tmp_path / "data") == 1
        m = LM.marke("Arsenal FC")
        assert "141_arsenal.jpg" in m and "klubb" in m
        assert "<img" not in LM.marke("Chelsea")           # ogiltig adress ger färgbrickan
        assert "nhl" in LM.marke("Minnesota Wild")
    finally:
        LM.ladda(tmp_path / "saknas")
    assert LM.info("Arsenal")["logga"] is None


def test_klubbmarken_utan_nyckel_gor_inget(tmp_path):
    (tmp_path / "data").mkdir()
    assert not LM.hamta(tmp_path, anropa=_fake_anropa, nyckel="")


def test_klubbmarken_behaller_gamla_lag_nar_kallan_ger_farre(tmp_path):
    """apifootballs gratisnivå ger bara Championship: övriga ligors märken får inte försvinna vid omhämtningen."""
    import json
    from datetime import datetime, timezone
    data = tmp_path / "data"
    data.mkdir()
    (data / "fotboll_startelva_ligor.json").write_text(json.dumps({"E0": "152", "E1": "153"}))
    (data / LM.KLUBBFIL).write_text(json.dumps(dict(tid="2026-11-01T00:00+00:00", lag={
        "Real Madrid": "https://apiv3.apifootball.com/badges/76_real-madrid.jpg",
        "Arsenal": "https://apiv3.apifootball.com/badges/gammal_arsenal.jpg",
        "Ond": "https://evil.example/x.jpg"})))
    now = datetime(2026, 12, 6, tzinfo=timezone.utc)
    assert LM.hamta(tmp_path, now=now, anropa=_fake_anropa, nyckel="hemlig123")
    lag = json.loads((data / LM.KLUBBFIL).read_text())["lag"]
    assert lag["Real Madrid"].endswith("76_real-madrid.jpg")          # behållen
    assert lag["Arsenal"].endswith("141_arsenal.jpg")                 # ersatt av den nya
    assert "Ond" not in lag


def test_klubbmarken_tomt_svar_ror_inte_filen(tmp_path):
    import json
    from datetime import datetime, timezone
    data = tmp_path / "data"
    data.mkdir()
    (data / "fotboll_startelva_ligor.json").write_text(json.dumps({"E0": "999"}))
    gammal = json.dumps(dict(tid="2026-11-01T00:00+00:00", lag={"Real Madrid": "https://apiv3.apifootball.com/badges/76.jpg"}))
    (data / LM.KLUBBFIL).write_text(gammal)
    assert not LM.hamta(tmp_path, now=datetime(2026, 12, 6, tzinfo=timezone.utc), anropa=_fake_anropa, nyckel="k")
    assert (data / LM.KLUBBFIL).read_text() == gammal
