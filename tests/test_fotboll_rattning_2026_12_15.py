"""Fotbollsspel rättas även veckor utan match inom 36 timmar (fel som rättats 2026-12-15).

Måndagens spel (Atalanta–Genoa, Juventus–Monza) väntade på football-data till fredagens omgång, eftersom säsongsfilerna
bara hämtades när en liga hade match inom 36 timmar. NHL visar bara 1 och 2 i 1X2-listan.
"""
import io
import json
from datetime import datetime, timezone
from pathlib import Path

from felodds import fotbollsmodell as M

NU = datetime(2026, 12, 15, 17, 30, tzinfo=timezone.utc)


class _Svar(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _oppna(anrop):
    def f(req, timeout=30):
        anrop.append(req.full_url)
        return _Svar(b"Div,Date,HomeTeam\nI1,14/12/2026,Atalanta\n")
    return f


def test_hamtar_nar_spel_vantar(tmp_path):
    anrop = []
    n = M.hamta_for_rattning(tmp_path, NU, ["2026-12-14T17:30:00Z"], paus=0, oppna=_oppna(anrop))
    assert n == 6 and len(anrop) == 6 and all("/2627/" in u for u in anrop)
    assert (tmp_path / "I1_2627.csv").exists()
    assert json.loads((tmp_path / M.RATTNING_STATUS).read_text())["filer"] == 6


def test_hamtar_inte_utan_vantande_spel(tmp_path):
    anrop = []
    # matchen har inte spelats klart än, och en för gammal ignoreras
    assert M.hamta_for_rattning(tmp_path, NU, ["2026-12-15T16:30:00Z", "2026-12-01T15:00:00Z", None, "x"],
                                paus=0, oppna=_oppna(anrop)) == 0
    assert anrop == []


def test_hogst_var_tredje_timme(tmp_path):
    anrop = []
    M.hamta_for_rattning(tmp_path, NU, ["2026-12-14T17:30:00Z"], paus=0, oppna=_oppna(anrop))
    from datetime import timedelta
    assert M.hamta_for_rattning(tmp_path, NU + timedelta(hours=1), ["2026-12-14T17:30:00Z"], paus=0,
                                oppna=_oppna(anrop)) == 0
    assert M.hamta_for_rattning(tmp_path, NU + timedelta(hours=3, minutes=1), ["2026-12-14T17:30:00Z"], paus=0,
                                oppna=_oppna(anrop)) == 6
    assert len(anrop) == 12


def test_fotbollsskriptet_anropar_hamtningen():
    src = (Path(__file__).resolve().parents[1] / "scripts" / "fotboll.py").read_text(encoding="utf-8")
    assert "M.hamta_for_rattning(mapp, now, starter)" in src


def test_nhl_visar_bara_1_och_2():
    import pandas as pd
    from felodds.dashboard_matcher import oddsceller
    d = pd.DataFrame([dict(event_id="e", match="Minnesota Wild - Toronto Maple Leafs", start="2026-12-16T01:00:00Z",
                           outcome=u, odds=o, p_fair=p, ev=0.01, godkand=False, market="h2h_3_way")
                      for u, o, p in (("Minnesota Wild", 1.92, .48), ("Draw", 4.6, .21), ("Toronto Maple Leafs", 3.65, .31))])
    h = oddsceller(d, "Minnesota Wild", "Toronto Maple Leafs", nhl=True)
    assert "<i>X</i>" not in h and "<i>1</i>" in h and "<i>2</i>" in h
    assert "<i>X</i>" in oddsceller(d, "Minnesota Wild", "Toronto Maple Leafs")


def test_tom_matcherflik_visar_nasta_matchdag():
    from felodds import dashboard as D
    h = D._nasta_matchdag("2026-12-18T19:30:00Z")
    assert "Nästa matchdag" in h and "fredag 18 december" in h
    assert "Inga matcher" in D._nasta_matchdag(None)


def test_kommande_sparar_fotbollens_narmaste_avspark():
    from felodds import kommande as KO

    def events(key, sport):
        if sport == KO.NHL:
            return [dict(commence_time="2026-12-16T00:10:00Z", home_team="A", away_team="B")]
        if sport == "soccer_epl":
            return [dict(commence_time="2026-12-19T12:30:00Z", home_team="Brentford", away_team="Newcastle United")]
        return [dict(commence_time="2026-12-18T19:30:00Z", home_team="X", away_team="Y")] if sport == "soccer_germany_bundesliga" else []
    ut = KO.hamta("k", NU, events=events)
    assert ut["fotboll"] == {} and ut["fotboll_nasta"] == "2026-12-18T19:30:00Z"
