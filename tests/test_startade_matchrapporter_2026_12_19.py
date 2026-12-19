"""Startade matcher från en tidigare analys står kvar bland matchrapporterna (Boston–New Jersey 2026-12-19)."""
import sqlite3

import pandas as pd

from felodds import databas as DB


def test_startad_match_star_kvar(tmp_path):
    con = sqlite3.connect(tmp_path / "x.db")
    DB.spara_match_analys(con, "2026-12-18", [dict(event_id="nj", home="New Jersey Devils", away="Boston Bruins",
                                                    start="2026-12-19T17:10:00Z"),
                                               dict(event_id="gl", home="A", away="B", start="2026-12-18T17:10:00Z")])
    DB.spara_match_analys(con, "2026-12-19", [dict(event_id="fl", home="Florida Panthers", away="Calgary Flames",
                                                    start="2026-12-19T18:10:00Z")])
    nu = pd.Timestamp("2026-12-19T18:30:00Z")
    assert [m["event_id"] for m in DB.match_analys_for(con, "2026-12-19", nu)] == ["nj", "fl"]
    # nio timmar efter nedsläpp är den borta, och en match som finns i dagens analys tas aldrig två gånger
    assert [m["event_id"] for m in DB.match_analys_for(con, "2026-12-19", pd.Timestamp("2026-12-20T03:00:00Z"))] == ["fl"]
