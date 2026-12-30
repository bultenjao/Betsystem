"""Spelstopp på tipskortet, linjens rörelse efter tipset och notisen "Linjen har flyttat" (2026-12-10; bara visning)."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from felodds import dashboard as D
from felodds import notiser, statistik
from felodds import tips as T

NU = datetime(2026, 12, 10, 17, 30, tzinfo=timezone.utc)          # 18:30 svensk tid


def _bet(linje, odds, typ="OT_OVER", match="New Jersey Devils - Detroit Red Wings", marknad="Skott NJD", **meta):
    return SimpleNamespace(match=match, marknad=marknad, odds=odds, meta=dict(marknadslinje=linje, utfallstyp=typ, **meta))


TIPS = dict(match="New Jersey Devils - Detroit Red Wings", marknad="Skott NJD", val="Över 27.5", odds=1.87, linje=27.5,
            over=True, p=0.66, lagsta_odds=1.56, ev=0.23, start=(NU + timedelta(hours=6)).isoformat())


def test_hall_for_over_och_under():
    assert T.hall(True, 27.5, 1.87, 28.5, 1.87) == "vart"          # högre linje: marknaden tror mer på över
    assert T.hall(True, 27.5, 1.87, 26.5, 1.87) == "mot"
    assert T.hall(False, 27.5, 1.87, 26.5, 1.87) == "vart"
    assert T.hall(True, 27.5, 1.87, 27.5, 1.75) == "vart"           # samma linje: lägre odds på vår sida
    assert T.hall(True, 27.5, 1.87, 27.5, 1.95) == "mot"
    assert T.hall(True, 27.5, 1.87, 27.5, 1.87) == "samma"


def test_linjelage_tar_samma_linje_annars_huvudlinjen():
    # oförändrat pris: inget "nu"
    assert "nu" not in T.linjelage([TIPS], [_bet(27.5, 1.87), _bet(27.5, 1.95, "OT_UNDER")], NU)[0]
    # linjen flyttad, två linjer kvar: den med odds närmast 1,90
    ut = T.linjelage([TIPS], [_bet(28.5, 1.87), _bet(29.5, 2.30), _bet(28.5, 1.93, "OT_UNDER")], NU)[0]
    assert ut["nu"] == dict(linje=28.5, odds=1.87, hall="vart", tid=NU.isoformat(timespec="minutes"))
    # samma linje kvar med lägre odds
    assert T.linjelage([TIPS], [_bet(28.5, 1.87), _bet(27.5, 1.70)], NU)[0]["nu"]["linje"] == 27.5
    # matchen finns inte i analysen: tidigare läge ligger kvar
    gam = dict(TIPS, nu=dict(linje=28.5, odds=1.87, hall="vart", tid="x"))
    assert T.linjelage([gam], [_bet(26.5, 1.8, match="A - B")], NU)[0]["nu"]["tid"] == "x"
    # spelarmarknader jämförs bara med samma spelare
    spel = dict(TIPS, marknad="Skott spelare", deltagare="Jack Hughes", familj="player_shots", linje=2.5, odds=1.8)
    ut = T.linjelage([spel], [_bet(3.5, 1.9, marknad="Skott spelare", deltagare="Nico Hischier", familj="player_shots"),
                              _bet(3.5, 1.85, marknad="Skott spelare", deltagare="Jack Hughes", familj="player_shots")], NU)[0]
    assert ut["nu"]["odds"] == 1.85


def test_spegla_linjer_till_boken_och_statistiken():
    bok = [dict(match=TIPS["match"], marknad=TIPS["marknad"], val=TIPS["val"], tips=True)]
    tips = [dict(TIPS, nu=dict(linje=28.5, odds=1.87, hall="vart", tid="t"))]
    assert T.spegla_linjer(bok, tips) and bok[0]["linje_nu"]["hall"] == "vart"
    assert not T.spegla_linjer(bok, tips)                           # redan speglat
    rader = [dict(marknad="Skott", over=True, liga="NHL", flytt="vart", status="vann", kr=87.0, p=0.66, kombo=False,
                  tips=True, odds=1.87)]
    assert "Linjen efter tipset" in statistik.rorelse_html(rader) and "Med oss" in statistik.rorelse_html(rader)
    assert "Linjen efter tipset" not in statistik.uppdelning_html(rader)      # bara under Teknik (2026-12-30)


def test_tipskortet_har_lagsta_odds_och_unibets_pris_nu():
    html = D._tipskort(1, dict(TIPS, traff=8, matcher=10, oddschans=1 / 1.87,
                               nu=dict(linje=28.5, odds=1.87, hall="vart", tid="t")))
    assert "Ta inte under <b>1.56</b> på 27,5</div>" in html      # gränsen gäller tipsets egen linje
    assert "nedr stopp" not in html and "100 kr ger" not in html      # spelstopp och utbetalning borta (2026-12-12)
    assert "över 28,5 till <b>1.87</b>" in html and "<b class='vart'>Med oss</b>" in html and "Värde" in html
    assert "<span class='uodds'>1.87</span>" in html      # startlinjen och startoddset står kvar
    # samma linje men under gränsen: varning
    html = D._tipskort(1, dict(TIPS, traff=8, matcher=10, oddschans=1 / 1.87,
                               nu=dict(linje=27.5, odds=1.50, hall="vart", tid="t")))
    assert "över 27,5 till <b>1.50</b>" in html and "för lågt nu" in html and "Med oss" in html
    # oddset har stigit på samma linje: mot oss; några hundradelar sägs inte alls
    html = D._stoppdel(dict(TIPS, nu=dict(linje=27.5, odds=1.99, hall="mot", tid="t")))
    assert "över 27,5 till <b>1.99</b>" in html and "Mot oss" in html
    assert "Unibet" not in D._stoppdel(dict(TIPS, nu=dict(linje=27.5, odds=1.84, hall="vart", tid="t")))
    # utan ändring sägs inget om Unibets pris
    html = D._tipskort(1, dict(TIPS, traff=8, matcher=10, oddschans=1 / 1.87))
    assert "Ta inte under <b>1.56</b>" in html and "Unibet" not in html and "Värde" in html


def test_notisen_linjen_har_flyttat_en_gang_per_linje(tmp_path):
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(dict(tips=[dict(
        TIPS, nu=dict(linje=28.5, odds=1.87, hall="vart", tid="t"))], tipskombos=[])), encoding="utf-8")
    h = [x for x in notiser.handelser(tmp_path, NU) if x["nyckel"].startswith("linje|")]
    assert len(h) == 1 and h[0]["titel"].startswith("Ny linje hos Unibet · ")
    assert h[0]["text"] == "Över 28,5 till 1.87 · tipset gavs på 27,5 till 1.87 · med oss"
    assert h[0]["taggar"].startswith("chart_with_upwards_trend")
    # liten oddsändring på samma linje: ingen notis
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(dict(tips=[dict(
        TIPS, nu=dict(linje=27.5, odds=1.83, hall="vart", tid="t"))], tipskombos=[])), encoding="utf-8")
    assert not [x for x in notiser.handelser(tmp_path, NU) if x["nyckel"].startswith(("linje|", "odds|"))]
