import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import databas as DB  # noqa: E402
from felodds import fotboll as F  # noqa: E402
from felodds import oddsapi  # noqa: E402


def _ev(eid, home, away, start, books):
    return dict(id=eid, sport_key="x", commence_time=start, home_team=home, away_team=away,
                bookmakers=[dict(key=k, title=k, last_update=start, markets=[dict(key="h2h", outcomes=[
                    dict(name=home, price=o[0]), dict(name=away, price=o[1]), dict(name="Draw", price=o[2])])])
                            for k, o in books.items()])


@pytest.fixture
def api(monkeypatch):
    nu = datetime.now(timezone.utc)
    snart = (nu + timedelta(hours=6)).isoformat().replace("+00:00", "Z")
    langt = (nu + timedelta(hours=80)).isoformat().replace("+00:00", "Z")
    data = {
        # Leeds: Pinnacle rättvist ca 45 %, Unibet ger 2,45 -> tydligt värde. Övriga nära marknaden.
        "soccer_efl_champ": [_ev("c1", "Leeds", "Hull", snart, {
            "pinnacle": (2.15, 3.60, 3.50), "unibet_se": (2.45, 3.40, 3.30), "atg_se": (2.10, 3.50, 3.40)})],
        "soccer_france_ligue_one": [_ev("l1", "Lyon", "Nice", snart, {
            "pinnacle": (1.90, 4.20, 3.70), "unibet_se": (1.88, 4.10, 3.60), "atg_se": (1.87, 4.00, 3.60)})],
        "soccer_spain_la_liga": [_ev("s1", "Getafe", "Osasuna", langt, {
            "pinnacle": (2.50, 3.10, 3.00), "unibet_se": (2.45, 3.00, 2.95)})],
    }
    anrop = dict(events=[], fetch=[], kvar=400)
    monkeypatch.setattr(oddsapi, "load_key", lambda root: "nyckel")
    monkeypatch.setattr(oddsapi, "events", lambda key, sport=None: (anrop["events"].append(sport) or data[sport]))

    def fetch(key, markets=None, sport=None, **kw):
        anrop["fetch"].append((sport, tuple(markets)))
        anrop["kvar"] -= 1
        return data[sport], {"kvar": anrop["kvar"], "anvant": 500 - anrop["kvar"], "kostnad": 1}
    monkeypatch.setattr(oddsapi, "fetch", fetch)
    return anrop


def test_fotboll_analys_hamtar_bara_ligor_med_match_och_jamfor_alla_tre_utfall(api, tmp_path, monkeypatch):
    import fotboll as skript
    monkeypatch.setattr(skript, "analys_saknas", lambda con, today, now: False)
    assert skript.main(["--utdata", str(tmp_path)]) == 0
    assert len(api["events"]) == 3                                               # matchlistan kollas för alla (gratis)
    assert [s for s, _ in api["fetch"]] == ["soccer_efl_champ", "soccer_france_ligue_one"]   # La Liga: ingen match snart
    assert all(m == ("h2h",) for _, m in api["fetch"])
    con = DB.connect(tmp_path / "data" / F.DB_NAMN)
    idag = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    j = DB.jamforelser_for(con, idag)
    assert set(j["market"]) == {"h2h_3_way"} and "Draw" in set(j["outcome"])   # oavgjort jämförs i fotboll
    leeds = j[j.outcome == "Leeds"].iloc[0]
    assert leeds.ev > 0.05 and leeds.godkand == 1 and leeds.val == "Leeds vinner"
    spel = DB.spel_for_datum(con, idag)
    assert len(spel) == 1 and 1.75 <= spel[0]["odds"] <= 2.50 and spel[0]["ben"][0]["event_id"] == "c1"
    assert dict(con.execute("SELECT event_id, liga FROM matcher").fetchall()) == {"c1": "championship", "l1": "ligue1"}
    # skanning: inga nya spel, men CLV för spelets ben
    assert skript.main(["--utdata", str(tmp_path), "--skanning"]) == 0
    assert len(DB.spel_for_datum(con, idag)) == 1 and len(DB.alla_clv(con)) == 1
    assert len(DB.skanningar(con)) == 12                                          # analys + skanning, 6 utfall var


def test_fotboll_later_hockeyn_ga_fore_och_skanning_tar_ifatt_analysen(api, tmp_path, monkeypatch):
    import fotboll as skript
    nu = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    assert F.far_hamta(None, nu)[0] and F.far_hamta(500, nu)[0]
    assert not F.far_hamta(10 + 11 * 31, nu)[0] and F.far_hamta(10 + 11 * 31 + 1, nu)[0]
    # budgeten räcker inte: inga odds hämtas
    monkeypatch.setattr(F, "senaste_kvot", lambda udata: 12)
    assert skript.main(["--utdata", str(tmp_path / "a")]) == 0 and api["fetch"] == []
    # skanning när analysen saknas: analysen körs i stället
    monkeypatch.setattr(F, "senaste_kvot", lambda udata: 400)
    monkeypatch.setattr(skript, "analys_saknas", lambda con, today, now: True)
    assert skript.main(["--utdata", str(tmp_path / "b"), "--skanning"]) == 0
    con = DB.connect(tmp_path / "b" / "data" / F.DB_NAMN)
    assert con.execute("SELECT COUNT(*) FROM dagens_analys").fetchone()[0] == 1


def test_sportnyckeln_kontrolleras():
    assert oddsapi._url("soccer_spain_la_liga", "odds/").endswith("/sports/soccer_spain_la_liga/odds/")
    assert oddsapi._url(None, "events").endswith("/icehockey_nhl/events")
    with pytest.raises(oddsapi.OddsApiFel):
        oddsapi._url("../../x", "odds/")


def test_fotbollssidan_har_en_del_per_liga(api, tmp_path, monkeypatch):
    import fotboll as skript
    from felodds import dashboard
    html0 = dashboard.build(ROOT, user_dir=tmp_path)                      # innan något hämtats: tom sida med ligorna
    assert "id='fotboll' hidden" in html0 and "Inte igång än" in html0 and "La Liga" in html0
    monkeypatch.setattr(skript, "analys_saknas", lambda con, today, now: False)
    assert skript.main(["--utdata", str(tmp_path)]) == 0
    html = dashboard.build(ROOT, user_dir=tmp_path)
    fot = html[html.index("id='fotboll'"):]
    for namn in ("Championship", "Ligue 1", "La Liga"):
        assert f"<h2>{namn}</h2>" in fot
    assert "1 fotbollsspel idag" in fot and "Ingen egen modell än" in fot and "fo bra" in fot
    assert "Ingen match inom 24 timmar" in fot                            # La Liga hade ingen match
    kort = fot[fot.index("fpick"):fot.index("</article>")]
    assert "pickfot" not in kort and "Leeds vinner" in kort              # inga papperspengar på fotboll än
