"""Högst tre singlar och två kombos totalt, de bästa (användarens beslut 2026-12-20)."""
from felodds import tips as T
from felodds import dashboard as D

NU = "2026-12-20T10:00:00Z"


def _t(m, ev, start="2026-12-20T16:00:00Z", **k):
    return dict(match=m, marknad="hornor", val=f"{m} under", ev=ev, ev_lag=ev - 0.05, start=start, odds=1.8, **k)


def test_kvarliggande_och_nya_tips_blir_hogst_tre_de_basta():
    gamla = [_t("A", 0.19, "2026-12-21T20:00:00Z"), _t("B", 0.14), _t("C", 0.11)]
    nya = [_t("D", 0.13)]
    tips, _ = T.behall_visade(gamla, nya, [], [], NU)
    assert [x["match"] for x in tips] == ["A", "B", "D"]


def test_sidan_visar_hogst_tre_singlar_aven_over_tva_dagar():
    rader = [_t(m, ev, s) for m, ev, s in (("A", .2, "2099-01-02T20:00:00Z"), ("B", .1, "2099-01-01T16:00:00Z"),
                                           ("C", .15, "2099-01-01T16:00:00Z"), ("D", .12, "2099-01-01T17:00:00Z"))]
    k = [dict(ev=.3, ben=[_t("A", .2, "2099-01-01T16:00:00Z")]), dict(ev=.1, ben=[_t("B", .1, "2099-01-01T16:00:00Z")]),
         dict(ev=.2, ben=[_t("C", .1, "2099-01-01T16:00:00Z")])]
    ts, ks = D._visade(rader, k)
    assert [x["match"] for x in ts] == ["A", "C", "D"] and [c["ev"] for c in ks] == [.3, .2]


def test_undanträngt_tips_markeras_inte_som_tips_i_boken():
    spel = [dict(_t("C", 0.11), tips=True, status="oppen"), dict(_t("B", 0.14), tips=True, status="oppen"),
            dict(_t("E", 0.1, "2026-12-19T16:00:00Z"), tips=True, status="oppen")]   # startad: rörs inte
    assert T.synka_bokflagga(spel, [_t("B", 0.14)], NU) is True
    assert [x["tips"] for x in spel] == [False, True, True]
    assert T.synka_bokflagga(spel, [_t("C", 0.11)], NU) is True     # tillbaka bland de tre: märks igen
    assert [x["tips"] for x in spel] == [True, False, True]


def test_aldre_tips_far_nedre_grans_ur_dagens_analys():
    class B:
        match, marknad, val, ev_lag = "C", "hornor", "C under", 0.01
    gammal = dict(match="C", marknad="hornor", val="C under", ev=0.3)
    assert T.fyll_rang([gammal], [B()])[0]["ev_lag"] == 0.01


def test_hockeyns_oppna_spel_har_status_none_och_synkas(tmp_path):
    """2026-12-29: C. Koepke stod i Historik men visades aldrig, eftersom hockeyns öppna spel har status None."""
    import json
    spel = [dict(_t("C", 0.11), tips=True, status=None, utfall=None), dict(_t("B", 0.14), tips=True, status=None, utfall=None)]
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps(dict(budget=0, forlustgrans=0, startkassa=0, spel=spel)))
    assert T.synka_filbok(tmp_path, NU) == 0            # ingen analys: inget ändras
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(dict(tips=[_t("B", 0.14)])))
    assert T.synka_filbok(tmp_path, NU) == 1
    assert [x["tips"] for x in json.loads((tmp_path / "spelbok_mojliga.json").read_text())["spel"]] == [False, True]
    assert T.synka_filbok(tmp_path, NU) == 0


def test_molnkorningen_pekar_pa_datamappen():
    from pathlib import Path
    kod = (Path(__file__).parents[1] / "scripts" / "moln.py").read_text(encoding="utf-8")
    assert '_tips.synka_filbok(Path(lage) / "data")' in kod      # böckerna ligger i lage/data, inte i lage
