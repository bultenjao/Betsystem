"""Startuppställningar i matchrapporten (2026-12-07, användarens önskemål; bara visning)."""
from datetime import datetime, timedelta, timezone

import pandas as pd

from felodds import dashboard as D
from felodds.dailyfaceoff import _linjer
from felodds.dashboard_matcher import _slappt, _uppstallning, matchkort


def _p(namn, nr, pos, grupp, kat="ev"):
    return dict(name=namn, jerseyNumber=nr, positionIdentifier=pos, groupIdentifier=grupp, categoryIdentifier=kat)


def _lag(prefix, uppdaterad, start):
    pl = []
    for i in range(1, 5):
        pl += [_p(f"{prefix} Vanster{i}", 10 + i, "lw", f"f{i}"), _p(f"{prefix} Center{i}", 20 + i, "c", f"f{i}"),
               _p(f"{prefix} Hoger{i}", 30 + i, "rw", f"f{i}")]
    for i in range(1, 4):
        pl += [_p(f"{prefix} Back{i}", 40 + i, "rd", f"d{i}"), _p(f"{prefix} Vback{i}", 50 + i, "ld", f"d{i}")]
    pl += [_p(f"{prefix} Malvakt", 1, "g1", "g"), _p(f"{prefix} Reserv", 30, "g2", "g")]
    pl += [_p(f"{prefix} Center1", 21, "sk1", "pp1", "pp"), _p(f"{prefix} Vanster1", 11, "sk2", "pp1", "pp"),
           _p(f"{prefix} Hoger1", 31, "sk3", "pp1", "pp"), _p(f"{prefix} Center2", 22, "sk4", "pp1", "pp"),
           _p(f"{prefix} Back1", 41, "sk5", "pp1", "pp")]
    spelare = {f"{prefix} Back1": dict(kedja="backpar 1")}
    return dict(linjer=_linjer(pl, spelare), linjer_uppdaterad=uppdaterad,
                startmalvakt=dict(namn=f"{prefix} Malvakt", status="Confirmed", datum=start))


def test_linjer_sorteras_vanster_center_hoger_och_backar_vanster_hoger():
    L = _lag("A", "", "2026-12-07")["linjer"]
    assert [x["namn"] for x in L["f1"]] == ["A Vanster1", "A Center1", "A Hoger1"]
    assert [x["namn"] for x in L["d1"]] == ["A Vback1", "A Back1"]
    assert [x["roll"] for x in L["pp1"]].count("D") == 1 and len(L["pp1"]) == 5


def _topp(vy, namn):
    import re
    m = re.search(r"style='left:[0-9.]+%;top:([0-9.]+)%'[^>]*title='" + namn + "'", vy)
    return float(m.group(1))


def test_isen_malvakt_backar_forwards_mittlinje_forwards_backar_malvakt():
    start = (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat()
    upp = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    th, ta = _lag("H", upp, start), _lag("B", upp, start)
    html, slappt = _uppstallning(th, ta, "Edmonton Oilers", "Seattle Kraken", start)
    assert slappt and [f"data-l='{k}'" in html for k in ("1", "2", "3", "4", "pp1", "pp2")] == [True] * 6
    assert ">Femma 1</button>" in html and "class='lnrink'" in html
    vy = html.split("<div class='lnvy' data-l='1'>", 1)[1].split("<div class='lnvy'", 1)[0]
    toppar = [_topp(vy, n) for n in ("H Malvakt", "H Vback1", "H Vanster1", "B Vanster1", "B Vback1", "B Malvakt")]
    assert toppar == sorted(toppar) and toppar[2] < 50 < toppar[3]
    assert "data-lag='EDM'" in vy and "data-lag='SEA'" in vy and "data-nr='21' data-namn='Center1'" in vy
    assert "<em>bekräftad</em>" in vy and "DailyFaceoff · uppdaterad" in html
    assert html.count("<div class='lnvy' data-l=") == 6 and html.count(" hidden>") == 5
    pp = html.split("<div class='lnvy' data-l='pp1' hidden>", 1)[1].split("<div class='lnvy'", 1)[0]
    assert "Malvakt" not in pp                        # ingen målvakt i powerplay
    # 1-3-1: pointen (backen) närmast mittlinjen, kanterna och slottet vid cirklarna, en framför mål; bortalaget speglat
    hp, ha = (_topp(pp, n) for n in ("H Back1", "B Back1"))
    hn, bn = (_topp(pp, n) for n in ("H Center2", "B Center2"))
    assert hn < _topp(pp, "H Vanster1") == _topp(pp, "H Center1") == _topp(pp, "H Hoger1") < hp < 50 < ha < bn


def test_sidans_skript_fyller_bilder_och_handelser():
    js = D._kassa_js()
    for namn in ("function lnTrupp", "function lnFoton", "function lnRitaHandelser", "function lnTillStat", "'/roster/'", "'/roster/'+ab+'/'+y+(y+1)"):
        assert namn in js
    assert "lnTillStat(e,det)" in js
    block = D.KASSA_JS.split("// Startuppställningar i Flashscore-stil")[1].split("function lnUppdatera")[0]
    assert "\\" not in block and "https://assets.nhle.com/" in block


def test_gamla_kedjor_visas_som_inte_slappta_och_knappen_tonas():
    start = (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat()
    gammal = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    th = _lag("H", gammal, start)
    assert not _slappt(th, start) and not _slappt(dict(th, linjer={}), start)
    html, slappt = _uppstallning(th, th, "Edmonton Oilers", "Seattle Kraken", start)
    assert not slappt and "Inte släppta än" in html
    # de senast kända kedjorna ligger dolda tills matchen har börjat (2026-12-21)
    assert "lnvy" not in html.split("<div class='lnforra' hidden>")[0] and "lnhalva gammal" in html
    m = dict(event_id="e1", home="Edmonton Oilers", away="Seattle Kraken", start=start, lh=3.1, la=2.8, p_goal=.6, p_elo=.6,
             p_cal=.6, reg_1x2={"1": .45, "X": .22, "2": .33}, over_55=.5, over_65=.4, p_marknad=.56, malvakter={},
             rapport=dict(hemma=th, borta=th))
    kort = matchkort(m, pd.DataFrame())
    assert "ejsl' data-rd='uppstallning'>Line up<small>ej släppt</small>" in kort
    js = D._kassa_js()
    assert "closest('.lnval button')" in js


def test_assist_star_under_malskytten():
    css = D.CSS
    assert ".nlpers .nlevx{display:flex" not in css


def test_matchrapportens_spelare_ett_lag_i_taget_pa_mobilen():
    from felodds.dashboard_matcher import _lagval_mobil
    v = _lagval_mobil("Edmonton Oilers", "Seattle Kraken")
    assert "class='nllagval rspval'" in v and "data-sida='h'" in v and "data-sida='a'" in v and ">EDM</b>" in v and ">SEA</b>" in v
    assert "nllv vald' data-sida='h'" in v                       # hemmalaget förvalt
    assert ".rspval{display:none}" in D.CSS and ".rsptva[data-vald=h] .rspl.a" in D.CSS
    js = D._kassa_js()
    assert ".rspval .nllv" in js and "t.dataset.vald=b.dataset.sida" in js
    assert ".kvstat .rmeny{max-width:none" in D.CSS            # Matchstatistikens flikar på en rad på datorn


def test_malvakter_i_matchrapporten_ett_kort_per_lag():
    from felodds.dashboard_matcher import _malvaktsblock
    t = dict(malvakter=[dict(namn="Tristan Jarry", starter=19, raddning=.9123, raddning_5=.93), dict(namn="Devon Levi", starter=8, raddning=.8954, raddning_5=None)],
             senaste_starter=[dict(datum="2026-12-05", namn="Devon Levi", insl=3), dict(datum="2026-12-06", namn="Tristan Jarry", insl=2)],
             trolig_start=dict(namn="Tristan Jarry", status="Confirmed", nyhet=""))
    h = _malvaktsblock(t, "Edmonton Oilers")
    assert "class='mvkort'" in h and "<b>Edmonton Oilers</b>" in h and "<b>Tristan Jarry</b><span class='bricka ok'>bekräftad</span>" in h
    assert "class='mvrad start'" in h and h.count("class='mvrad") == 2 and "91,2 %" in h and "93,0 %" in h
    assert h.index("Levi <small>3 insläppta") < h.index("Jarry <small>2 insläppta")      # äldst först
    assert "Inte klart än" in _malvaktsblock(dict(malvakter=[]), "Edmonton Oilers")
