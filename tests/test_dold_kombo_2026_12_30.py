"""Ett spel från en tidigare period vars match spelas efter januaristarten visas inte (kombon Brentford + Birmingham)."""
import json

import pandas as pd

from felodds import dashboard, lagsidor, livelage, notiser
from felodds import januari as JAN
from felodds import pappersbok as PB

BREN = dict(liga="E0", home="Coventry", away="Brentford", match="Coventry City - Brentford", stat="raddn", sida="away",
            val="Brentford över 2.5 räddningar", linje=2.5, utfallstyp="OT_OVER", start="2026-12-30T19:30:00Z", odds=1.86)
BIRM = dict(liga="E1", home="Birmingham", away="Cardiff", match="Birmingham - Cardiff City", stat="kort", sida="home",
            val="Birmingham under 2.5 kort", linje=2.5, utfallstyp="OT_UNDER", start="2026-12-29T20:00:00Z", odds=1.47)


def _bok(tmp_path, status="oppen"):
    spel = [dict(id="k", niva="kombo", odds=2.75, val="Brentford + Birmingham", match="a / b", ben=[BREN, BIRM], status=status,
                 vinst=None if status == "oppen" else 175, registrerad="2026-12-29T12:33:23+00:00"),
            dict(BREN, id="s#j", tips=True, status="oppen", registrerad="2026-12-30T09:49:42+00:00"),
            dict(BIRM, id="g", tips=True, status="vann", vinst=47, faktiskt=1, registrerad="2026-12-29T10:00:00+00:00")]
    (tmp_path / "spelbok_fotboll.json").write_text(json.dumps(dict(spel=spel)), encoding="utf-8")


def _id(tmp_path):
    return {p["id"] for p in livelage.poster(tmp_path, "fotboll", pd.Timestamp("2026-12-30T14:00Z"), framat_h=14)}


def test_kombon_fran_i_gar_visas_inte(tmp_path, monkeypatch):
    monkeypatch.setattr(PB, "AKTIV", "jan")
    monkeypatch.setitem(PB.PERIODER, "jan", ("Januari", JAN.pd.Timestamp("2026-12-30T07:00Z"), pd.Timestamp("2028-01-01", tz="UTC")))
    _bok(tmp_path)
    assert _id(tmp_path) == {"s#j", "g"}      # nattens avgjorda ligger kvar tills den faller bort
    assert not [r for _, _, r in lagsidor._bocker(tmp_path, "fotboll") if r["kombo"]]
    _bok(tmp_path, "vann")
    assert {b["id"] for b in notiser._bocker(tmp_path)} == {"f|g"}      # ingen notis om kombon
    monkeypatch.setattr(dashboard, "VISA_TIDIGARE", True)
    assert "k" in _id(tmp_path)
