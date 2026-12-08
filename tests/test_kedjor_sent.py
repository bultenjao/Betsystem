"""Kvällens kedjor för sena matcher hämtas på nytt (2026-12-08, VAN–WSH stod på "Inte släppta än")."""
import io
import json
import sqlite3
from datetime import datetime, timezone

from felodds import kedjor_sent as K
from felodds.databas import spara_match_analys
from felodds.dashboard_matcher import _slappt

NU = datetime(2026, 12, 7, 23, 0, tzinfo=timezone.utc)
START = "2026-12-08T02:10:00Z"


def _sida(lag_namn: str, uppdaterad: str) -> bytes:
    def pl(name, cat, grp, pos):
        return dict(name=name, categoryIdentifier=cat, groupIdentifier=grp, positionIdentifier=pos, jerseyNumber=9)
    players = [pl("Anna A", "ev", "f1", "c"), pl("Bo B", "ev", "f1", "lw"), pl("Cy C", "ev", "d1", "ld"),
               pl("Anna A", "pp", "pp1", "sk1")]
    props = {"combinations": dict(teamName=lag_namn, sourceName="Morning Skate", updatedAt=uppdaterad, players=players)}
    return ("<html><script id=\"__NEXT_DATA__\" type=\"application/json\">"
            + json.dumps({"props": {"pageProps": props}}) + "</script></html>").encode()


class Svar(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _lage(tmp_path, wsh_upp="2026-12-06T14:58:20Z"):
    data = tmp_path / "data"
    data.mkdir()
    con = sqlite3.connect(data / "felodds.db")
    con.execute("CREATE TABLE match_analys (datum TEXT, event_id TEXT, home TEXT, away TEXT, start TEXT, detaljer TEXT)")
    gammal = {"Anna A": {}}
    rapport = dict(hemma=dict(lag="VAN", linjer={"f1": [dict(namn="X")]}, linjer_uppdaterad="2026-12-07T18:25:36Z"),
                   borta=dict(lag="WSH", linjer={"f1": [dict(namn="Gammal")]}, linjer_uppdaterad=wsh_upp, skador=[gammal]))
    spara_match_analys(con, "2026-12-07", [dict(event_id="e1", home="Vancouver Canucks", away="Washington Capitals",
                                                start=START, rapport=rapport)])
    con.close()
    return tmp_path


def test_hamtar_bara_lag_utan_kvallens_kedjor_och_byter_dem(tmp_path):
    lage = _lage(tmp_path)
    anrop = []

    def oppna(req, timeout=0):
        anrop.append(req.full_url)
        return Svar(_sida("Washington Capitals", "2026-12-07T22:21:25Z"))
    assert K.uppdatera(lage, NU, oppna=oppna) == 1
    assert len(anrop) == 1 and anrop[0].endswith("/teams/washington-capitals/line-combinations")   # VAN var redan släppt
    con = sqlite3.connect(lage / "data" / "felodds.db")
    d = json.loads(con.execute("SELECT detaljer FROM match_analys").fetchone()[0])
    w = d["rapport"]["borta"]
    assert w["linjer_uppdaterad"] == "2026-12-07T22:21:25Z" and w["linjer"]["f1"][0]["namn"] == "Bo B"
    assert w["pp1"] == ["Anna A"] and w["skador"] == [{"Anna A": {}}]          # bara kedjorna byts
    assert _slappt(w, START)
    tider = json.loads((lage / "data" / "dailyfaceoff" / "2026-12-07" / "hamtad.json").read_text())
    assert "kedjor_WSH.html" in tider


def test_varsam_paus_och_inget_nar_inget_vantar(tmp_path):
    lage = _lage(tmp_path)
    anrop = []

    def oppna(req, timeout=0):
        anrop.append(req.full_url)
        return Svar(_sida("Washington Capitals", "2026-12-06T14:58:20Z"))   # DailyFaceoff har inte uppdaterat än
    assert K.uppdatera(lage, NU, oppna=oppna) == 0
    assert K.uppdatera(lage, NU.replace(minute=20), oppna=oppna) == 0          # inom pausen: ingen ny hämtning
    assert len(anrop) == 1
    assert K.uppdatera(lage, NU.replace(hour=23, minute=45), oppna=oppna) == 0
    assert len(anrop) == 2                                                       # efter pausen: en till
    tidigt = datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc)                   # mer än fem timmar kvar
    assert K.uppdatera(lage, tidigt, oppna=oppna) == 0 and len(anrop) == 2
    sent = datetime(2026, 12, 8, 3, 0, tzinfo=timezone.utc)                      # matchen har börjat
    assert K.uppdatera(lage, sent, oppna=oppna) == 0 and len(anrop) == 2


def test_utan_databas_gors_inget(tmp_path):
    assert K.uppdatera(tmp_path, NU, oppna=lambda *a, **k: 1 / 0) == 0
