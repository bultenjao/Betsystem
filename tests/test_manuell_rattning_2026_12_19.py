"""Manuell rättning av fotbollsspel (2026-12-19)."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from felodds import fotbollsfiler as FF
from felodds import manuell_rattning as M

NU = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)


def _ben(match, sida, stat, linje, typ, odds=1.8):
    h, a = match.split(" - ")
    return dict(id=f"{match}|{stat}|{linje}", match=match, liga="E1", home=h, away=a, start="2026-12-18T20:00:00Z",
                familj=f"fb_{stat}_lag", stat=stat, sida=sida, linje=linje, utfallstyp=typ, odds=odds)


def _bok(tmp, spel):
    (tmp / "data").mkdir(parents=True, exist_ok=True)
    FF.spara_bok(tmp / "data", spel)


def _kor(tmp, poster):
    (tmp / "kor").mkdir(exist_ok=True)
    (tmp / "kor" / "manuell_rattning.json").write_text(json.dumps(poster), encoding="utf-8")


def test_singel_och_kombo_rattas_och_saknade_varden_vantar(tmp_path):
    a = dict(_ben("A - B", "home", "skott", 13.5, "OT_OVER", 1.97), insats=100, status="oppen")
    c = dict(_ben("A - B", None, "skott", 24.5, "OT_OVER"), insats=100, status="oppen")
    k1, k2 = _ben("C - D", "home", "kort", 2.5, "OT_UNDER"), _ben("E - F", "home", "sot", 6.5, "OT_OVER", 1.5)
    kombo = dict(id="kombo", match="C - D + E - F", odds=2.7, insats=100, status="oppen", start=k1["start"], ben=[k1, k2])
    _bok(tmp_path, [a, c, kombo])
    _kor(tmp_path, [dict(match="A - B", datum="2026-12-18", sida="home", stat="skott", varde=17),
                    dict(match="C - D", datum="2026-12-18", sida="home", stat="kort", varde=3),
                    dict(match="E - F", datum="2026-12-18", sida="home", stat="sot", varde=9)])
    assert M.uppdatera_med(tmp_path, tmp_path, NU) == 2
    s = {x["id"]: x for x in FF.las_bok(tmp_path / "data")}
    assert s[a["id"]]["status"] == "vann" and s[a["id"]]["kalla"] == "manuell" and round(s[a["id"]]["vinst"]) == 97
    assert s[c["id"]]["status"] == "oppen"          # matchens total saknar bortalagets skott
    assert s["kombo"]["status"] == "forlorade" and s["kombo"]["vinst"] == -100


def test_football_data_kontrollerar_manuella(tmp_path):
    a = dict(_ben("A - B", "home", "skott", 13.5, "OT_OVER"), insats=100, status="vann", kalla="manuell", vinst=80.0)
    _bok(tmp_path, [a])
    h = pd.DataFrame([dict(liga="E1", home="A", away="B", datum=pd.Timestamp("2026-12-18"), hs=12.0, as_=9.0,
                           hy=1.0, ay=1.0, hr=0.0, ar=0.0)])
    assert FF.avgor(tmp_path / "data", h, NU) == 1
    s = FF.las_bok(tmp_path / "data")[0]
    assert s["status"] == "forlorade" and s.get("omrattad") and s["kontrollerad"]


def test_trasig_fil_stoppar_inget(tmp_path):
    (tmp_path / "kor").mkdir()
    (tmp_path / "kor" / "manuell_rattning.json").write_text("{trasig", encoding="utf-8")
    assert M.uppdatera_med(tmp_path, tmp_path, NU) == 0
