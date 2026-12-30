"""Putsning av Dagens spel (2026-12-14, användarens val): färdiga matcher i 1X2, felodds vid start, Väntar på
rättning under Avgjort, NHL:s officiella tid och inget "bästa värde"-chip på matchkorten. Bara visning."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import dashboard as D, nhl_tider as NT  # noqa: E402


def _jf(start):
    return pd.DataFrame([dict(event_id="e", match="Arsenal - Chelsea", start=start, outcome=o, odds=2.5, p_fair=0.33,
                              ev=0.0, godkand=False, market="h2h_3_way") for o in ("Arsenal", "Draw", "Chelsea")])


def test_fardiga_matcher_doljs_i_1x2():
    nu = pd.Timestamp.now(tz="UTC")
    gammal = _jf((nu - pd.Timedelta(hours=6)).isoformat())
    ny = _jf((nu + pd.Timedelta(hours=2)).isoformat())
    assert D._ej_fardiga(gammal, "fotboll").empty and len(D._ej_fardiga(ny, "fotboll")) == 3
    assert len(D._ej_fardiga(_jf((nu - pd.Timedelta(hours=5.2)).isoformat()), "hockey")) == 3     # hockeyn 5,5 h
    rad = D._x12_rader(ny, fotboll=True)
    assert "data-x12slut=" in rad and "function ritaX12()" in D.KASSA_JS and ".ligadel.x12tom" in D.CSS


def test_vantar_pa_rattning_ligger_under_avgjort():
    nu = datetime.now(timezone.utc)
    bas = dict(typ="singel", titel="Hull under 4,5 hörnor", match="Hull City - Tottenham Hotspur", odds=1.7, linje=4.5,
               over=False, faktiskt=None, enhet="hörnor", live=None, berattelse=None, vantar=False, kr=None, sport="fotboll")
    slut = dict(bas, id="a", status="oppen", start=(nu - timedelta(hours=4)).isoformat(), forst=(nu - timedelta(hours=4)).isoformat())
    pagar = dict(bas, id="b", status="oppen", start=(nu - timedelta(hours=1)).isoformat(), forst=(nu - timedelta(hours=1)).isoformat())
    p = D._pagar_html([slut, pagar], delar="pagar")
    a = D._pagar_html([slut, pagar], delar="avgjort")
    assert p.count("<article") == 1 and "Väntar på rättning" not in p
    assert a.count("<details class='pk oppen") == 1 and "Väntar på rättning" in a


def test_nhl_officiell_tid(tmp_path):
    (tmp_path / "nhl_teams.json").write_text(json.dumps(dict(data=[dict(id=1, triCode="SJS"), dict(id=2, triCode="VAN")])))
    ost = (datetime.now() + timedelta(days=1)).replace(hour=19, minute=0, second=0, microsecond=0)
    (tmp_path / "nhl_games_20262027.json").write_text(json.dumps([dict(easternStartTime=ost.isoformat(), homeTeamId=1,
                                                                          visitingTeamId=2)]))
    assert NT.ladda(tmp_path) == 1
    t = pd.Timestamp(ost, tz="America/New_York").tz_convert("UTC")
    odds_api = (t + pd.Timedelta(minutes=10)).isoformat()
    assert pd.Timestamp(NT.officiell(odds_api, "San Jose Sharks", "Vancouver Canucks")) == t
    assert NT.officiell(odds_api, "Vancouver Canucks", "San Jose Sharks") == odds_api                  # fel ordning: orört
    assert NT.officiell((t + pd.Timedelta(hours=3)).isoformat(), "SJS", "VAN") != t.isoformat()        # för långt bort
    NT._START.clear()


def test_felodds_doljs_vid_start():
    assert "function ritaFelodds()" in D.KASSA_JS and "data-felstart" in D.KASSA_JS


def test_inget_basta_varde_chip():
    src = (ROOT / "felodds" / "dashboard_matcher.py").read_text()
    assert "bästa värde hos bolagen" not in src.replace('chipet "bästa värde hos bolagen"', "")
