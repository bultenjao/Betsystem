"""Fotbollsfiler uppladdade strax efter midnatt räknas till matchdagen i svensk tid (fel som rättats 2026-12-13).

Användaren laddade upp söndagens filer kl. 00:20–00:30 svensk tid. Mappen fick UTC-datumet (lördag), så kortet
Att ladda upp visade de granskade matcherna som saknade.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import inkorg  # noqa: E402
from felodds import kommande as K  # noqa: E402

EFTER_MIDNATT = datetime(2026, 12, 12, 23, 30, tzinfo=timezone.utc)     # 00:30 svensk tid den 13 december


def _ev(i, h, a, t):
    return dict(events=[dict(id=i, homeName=h, awayName=a, start=t.isoformat().replace("+00:00", "Z"),
                             group="Premier League", path=[dict(englishName="England"), dict(englishName="Premier League")])],
                betOffers=[])


def test_svensk_dag():
    assert inkorg.svensk_dag(EFTER_MIDNATT) == "2026-12-13" == K.svensk_dag(EFTER_MIDNATT)
    assert inkorg.svensk_dag(datetime(2026, 12, 13, 22, 59, tzinfo=timezone.utc)) == "2026-12-13"


def test_fotbollsfiler_valjer_svensk_dag(tmp_path):
    mapp = tmp_path / "data" / inkorg.FOTBOLLSMAPP / "2026-12-13"
    mapp.mkdir(parents=True)
    (mapp / "5.json").write_text("{}", encoding="utf-8")
    assert [f.name for f in inkorg.fotbollsfiler(tmp_path, EFTER_MIDNATT)] == ["5.json"]
    assert inkorg.fotbollsfiler(tmp_path, EFTER_MIDNATT - timedelta(hours=1)) == []     # 23:30 svensk tid: lördag


def test_uppladdad_efter_midnatt_ar_inne(tmp_path):
    start = datetime(2026, 12, 13, 14, 0, tzinfo=timezone.utc)
    m = dict(home="Arsenal", away="Bournemouth", start="2026-12-13T14:00:00Z")
    nu_mapp = [("Arsenal", "Bournemouth", start, "2026-12-13")]
    assert K.ar_inne(m, nu_mapp, matchdag=True)
    assert not K.ar_inne(m, [("Arsenal", "Bournemouth", start, "2026-12-12")], matchdag=True)   # lördagens odds
    # filer från före rättelsen (mapp i UTC): matchen är inne om den granskades på matchdagen
    data = tmp_path / "data"
    (data / "odds_fotboll" / "2026-12-12").mkdir(parents=True)
    (data / "odds_fotboll" / "2026-12-12" / "9.json").write_text(json.dumps(_ev(9, "Arsenal", "Bournemouth", start)), encoding="utf-8")
    (data / "fotboll_marknad.json").write_text(json.dumps(dict(tid="2026-12-12T23:30+00:00", matcher=[
        dict(match="Arsenal - Bournemouth", start="2026-12-13T14:00:00Z")])), encoding="utf-8")
    (data / K.FIL).write_text(json.dumps(dict(nhl=[], fotboll=dict(E0=[m, dict(home="Sunderland", away="Nottingham Forest",
                                                                                start="2026-12-13T14:00:00Z")]))), encoding="utf-8")
    d = K.las(data)
    assert [x["inne"] for x in d["fotboll"]["E0"]] == [True, False]
    # granskad dagen före räknas inte: matchen granskas på matchdagen (användaren 2026-12-29)
    (data / "fotboll_marknad.json").write_text(json.dumps(dict(tid="2026-12-12T14:00+00:00", matcher=[
        dict(match="Arsenal - Bournemouth", start="2026-12-13T14:00:00Z")])), encoding="utf-8")
    assert [x["inne"] for x in K.las(data)["fotboll"]["E0"]] == [False, False]
