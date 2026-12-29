"""Översynen före januaristarten (plan avsnitt 70): visade tips låses, högst två singlar per dag, modellversion 5."""
import json
import math

import pandas as pd
import pytest

from felodds import antalsmodell as A
from felodds import fotbollsfiler as FF
from felodds import januari as JAN
from felodds import kalibrering as KAL
from felodds import skottmodell as S
from felodds import tips as T
from felodds.flagging import Bet

START = "2027-01-05T19:00:00Z"


@pytest.fixture
def jan(monkeypatch):
    monkeypatch.setattr(JAN, "PA", True)
    monkeypatch.setattr(JAN, "START", "2026-12-30T07:00:00+00:00")


def bet(match, val, familj="fb_hornor_lag", typ="OT_UNDER", p=.70, odds=1.7, start=START):
    return Bet(match, "M", val, odds, p, .05, [], meta=dict(familj=familj, utfallstyp=typ, start=start, traff=[8, 10], p_vagd=.65, p_unibet=.6))


def rad(b, reg="2027-01-05T08:00:00+00:00", **k):
    return dict(match=b.match, val=b.val, marknad=b.marknad, tips=True, start=b.meta["start"], registrerad=reg, status="oppen",
                familj=b.meta["familj"], utfallstyp=b.meta["utfallstyp"], **k)


def test_hogst_tva_singlar_per_dag_over_alla_hamtningar(jan):
    a, b, c = bet("A - B", "x"), bet("C - D", "y", "fb_kort_lag"), bet("E - F", "z", "fb_skott_lag", "OT_OVER", p=.8)
    assert len(T.valj([a, b, c])) == 2
    bok = [rad(a), rad(b)]
    assert T.valj([c], bok) == []                                  # ett bättre spel senare tar inte platsen
    assert [x.val for x in T.valj([a, c], bok[:1])] == ["x", "z"]   # en ledig plats fylls
    avgjord = [dict(rad(a), status="forlorade", start="2027-01-05T14:00:00Z"), rad(b)]
    assert T.valj([c], avgjord) == []                              # dagens startade och avgjorda tips räknas
    assert len(T.valj([bet("E - F", "z", start="2027-01-06T19:00:00Z")], bok)) == 1       # nästa dag börjar om


def test_ett_annat_spel_pa_samma_match_blir_inte_nytt_tips(jan):
    a = bet("A - B", "x")
    assert T.valj([bet("A - B", "annat", odds=1.9)], [rad(a)]) == []


def test_visat_tips_raknas_alltid(jan, monkeypatch):
    x = rad(bet("A - B", "x"))
    spel = [dict(x)]
    assert not T.synka_bokflagga(spel, [], "2027-01-05T12:00:00Z") and spel[0]["tips"]
    monkeypatch.setattr(JAN, "PA", False)
    assert T.synka_bokflagga(spel, [], "2027-01-05T12:00:00Z") and not spel[0]["tips"]       # som förut före starten


def test_undantrangda_aterstalls_en_gang(jan, tmp_path, monkeypatch):
    x = dict(id="1", match="Hull - Leeds", val="Hull över 2.5 skott på mål", tips=False, start="2026-12-29T19:30:00Z", status="oppen")
    FF.spara_bok(tmp_path, [x])
    monkeypatch.setattr(JAN, "PA", False)
    assert T.aterstall_visade(tmp_path) == 0
    monkeypatch.setattr(JAN, "PA", True)
    assert T.aterstall_visade(tmp_path) == 1 and FF.las_bok(tmp_path)[0]["tips"]
    assert T.aterstall_visade(tmp_path) == 0


def test_snabbare_ligasnitt_foljer_med():
    d = pd.DataFrame([dict(datum=pd.Timestamp("2025-08-01") + pd.Timedelta(days=i), liga="E1", sasong="2526", home=f"L{i % 20}",
                           away=f"L{(i + 7) % 20}", hs=10.0 if i < 400 else 14.0, as_=10.0 if i < 400 else 14.0) for i in range(520)])
    langsam = A.tillstand_efter(d, "skott", 15.0, 10.0)["E1"].snitt()[0]
    snabb = A.tillstand_efter(d, "skott", 15.0, 10.0, KAL.LIGA_HALV5["skott"])["E1"].snitt()[0]
    assert langsam < snabb < 14.0


def test_back2back_och_dagen_fore():
    assert KAL.back2back(False, False) == 1.0
    assert KAL.back2back(True, False) < 1.0 < KAL.back2back(False, True)
    schema = [dict(gameDate="2026-12-29", gameType=2, homeTeamId=1, visitingTeamId=2), dict(gameDate="2026-12-28", gameType=2, homeTeamId=3, visitingTeamId=4)]
    assert KAL.spelade_dagen_fore(schema, "2026-12-30") == {1, 2}


def test_niva_ar_ett_nar_ligan_star_still():
    T_ = S.Tillstand(norm=True)
    for i in range(400):
        T_.uppdatera(f"L{i % 32}", f"L{(i + 5) % 32}", 30.0, 28.5)
    assert math.isclose(T_.niva(), 1.0, abs_tol=.02)


def test_siffrorna_stammer_med_resultatfilen():
    r = json.loads((A.Path(__file__).resolve().parents[1] / "data" / "oversyn_modeller.json").read_text(encoding="utf-8"))
    for stat, h in KAL.LIGA_HALV5.items():
        x = r[f"170 {stat}"]
        assert x["klarar_krav"] and x["halvering"] == h
        for fam, ab in x["ab"].items():
            assert KAL.FOTBOLL5[fam] == pytest.approx(ab, abs=1e-5)
    assert r["167"]["klarar_krav"] and KAL.NHL_BACK2BACK == pytest.approx(r["167"]["b"], abs=1e-5)
    assert KAL.NIVA5 == ()
