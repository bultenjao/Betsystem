"""Gamla matcher som laddas upp på nytt efter testperiodens start räknas med nya modellen och i testperioden (2026-12-19)."""
import json
from datetime import datetime, timezone

import pandas as pd

from felodds import kalibrering as K
from felodds import pappersbok as PB
from felodds.spelbok import Spelbok


def test_omladdad_match_far_ny_modell_och_raknas(tmp_path):
    eid = sorted(K.GAMLA_V3 - K.GAMLA)[0]
    K.OMLADDADE.clear()
    assert not K.ny_modell3(eid) and PB.gammal_match(dict(event_id=eid))
    fore = datetime(2026, 12, 19, 15, 0, tzinfo=timezone.utc)
    assert K.spara_omladdade(tmp_path, [eid], fore) == 0          # före start: ingenting
    efter = datetime(2026, 12, 19, 16, 0, tzinfo=timezone.utc)
    assert K.spara_omladdade(tmp_path, [eid, "999"], efter) == 1   # bara gamla matcher bokförs
    K.OMLADDADE.clear()
    assert K.las_omladdade(tmp_path) == {eid}
    assert K.ny_modell3(eid) and K.ny_modell(eid) and not PB.gammal_match(dict(event_id=eid))
    assert PB.i_period(dict(event_id=eid), "2026-12-19T16:00:00+00:00", "test")
    assert not PB.i_period(dict(event_id=eid), "2026-12-19T14:00:00+00:00", "test")
    K.OMLADDADE.clear()


def test_filboken_registrerar_omladdad_match_pa_nytt(tmp_path):
    sb = Spelbok.load(tmp_path / "bok.json")
    rad = dict(match="A - B", marknad="Skott", val="Över", odds=1.8, p=0.6, offer_id=1, utfallstyp="OT_OVER", linje=27.5,
               event_id="E1", registrerad="2026-12-19")
    sb.lagg_till_fran_flaggor(pd.DataFrame([rad]), 100)
    sb.spel[0]["tid"] = "2026-12-19T14:00"
    assert sb.lagg_till_fran_flaggor(pd.DataFrame([rad]), 100, fran=PB.TESTPERIOD_START) == []      # inte omladdad
    nya = sb.lagg_till_fran_flaggor(pd.DataFrame([rad]), 100, fran=PB.TESTPERIOD_START, omladdade={"E1"})
    assert len(nya) == 1
    assert sb.lagg_till_fran_flaggor(pd.DataFrame([rad]), 100, fran=PB.TESTPERIOD_START, omladdade={"E1"}) == []
