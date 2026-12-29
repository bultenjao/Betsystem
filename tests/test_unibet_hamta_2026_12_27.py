"""Automatisk hämtning av Unibets matchfiler kl. 10, 12 och 19 (plan avsnitt 65, 2026-12-27)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import moln  # noqa: E402
import unibet_hamta as U  # noqa: E402

from felodds import dashboard as D  # noqa: E402

T = lambda h, m=0: datetime(2026, 12, 27, h, m, tzinfo=timezone.utc)     # noqa: E731  svensk tid = UTC + 1


def test_klockslagen_ar_svensk_tid_aven_pa_sommaren():
    assert U.klockslag(T(7, 59)) is None and U.klockslag(T(8)) == "2026-12-27 9"
    assert U.klockslag(T(8, 59), "nhl") is None and U.klockslag(T(9), "nhl") == "2026-12-27 10"
    assert U.klockslag(T(11, 5)) == "2026-12-27 12" and U.klockslag(T(18, 40)) == "2026-12-27 19"
    assert U.klockslag(T(15, 30)) is None                                   # mer än tre timmar efter kl. 12
    assert U.klockslag(datetime(2026, 7, 1, 8, 0, tzinfo=timezone.utc)) == "2026-07-01 10"


def test_sporterna_har_egna_tider():
    """Användaren 2026-12-29: hockeyn 10, 12, 19 och 21, fotbollen 9, 12, 17 och 19."""
    d = lambda h, m=2: {k: int(v.split()[1]) for k, v in U.dags({}, T(h, m)).items()}      # noqa: E731
    assert d(8) == {"fotboll": 9} and d(9) == {"nhl": 10, "fotboll": 9} and d(11) == {"nhl": 12, "fotboll": 12}
    assert d(16) == {"fotboll": 17} and d(18) == {"nhl": 19, "fotboll": 19} and d(20) == {"nhl": 21, "fotboll": 19}
    kort = dict(omgangar=[dict(klockslag="2026-12-27 9", sporter={"fotboll": "2026-12-27 9"}, status="ok", tid=T(8, 2).isoformat())])
    assert U.dags(kort, T(8, 32)) == {} and list(U.dags(kort, T(9, 2))) == ["nhl"]
    yml = (ROOT / ".github/workflows/unibet.yml").read_text(encoding="utf-8")
    assert "2,32 " + ",".join(str(h - 1) for h in U.KLOCKSLAG) + " * * *" in yml
    for sport, tider in U.TIDER.items():
        assert D.AUTO_TIDER[sport].replace(" och", ",").split(", ") == [str(h) for h in tider]


def test_bara_sportens_listor_hamtas(tmp_path):
    anrop = []
    o = U.omgang(tmp_path / "ut", tmp_path, T(8, 2), hamta=_kalla(anrop), sov=lambda s: None)
    assert o["sporter"] == {"fotboll": "2026-12-27 9"} and o["av"] == 5 and not any("ice_hockey" in u for u in anrop)
    anrop.clear()
    o = U.omgang(tmp_path / "ut", tmp_path, T(9, 2), hamta=_kalla(anrop), sov=lambda s: None)
    assert o["sporter"] == {"nhl": "2026-12-27 10"} and len(anrop) == 2 and "ice_hockey" in anrop[0]
    assert "10, 12, 19 och 21" in D._auto_rad(tmp_path, "nhl") and "9, 12, 17 och 19" in D._auto_rad(tmp_path, "fotboll")


def test_en_omgang_per_klockslag_och_inget_nytt_forsok_efter_nej():
    o = lambda s: dict(omgangar=[dict(klockslag="2026-12-27 10", status=s, tid=T(9).isoformat())])      # noqa: E731
    assert U.dags({}, T(9, 5)) and U.dags(o("fel"), T(9, 5))
    assert not U.dags(o("ok"), T(9, 5)).get("nhl") and not U.dags(o("nej"), T(9, 5)).get("nhl")
    assert U.dags(o("nej"), T(11, 5)) == {"nhl": "2026-12-27 12", "fotboll": "2026-12-27 12"}


def _ev(i, start, **kw):
    return dict(id=i, homeName="Chicago Blackhawks", awayName="New York Rangers", start=start, state="NOT_STARTED", sport="ICE_HOCKEY", **kw)


def _kalla(anrop, nej_efter=None):
    def hamta(url):
        anrop.append(url)
        if nej_efter is not None and len(anrop) > nej_efter:
            raise U.Nej("429")
        if "ice_hockey" in url:
            return json.dumps(dict(events=[dict(event=_ev(1, "2026-12-27T20:00:00Z")), dict(event=_ev(2, "2026-12-29T20:00:00Z"))])).encode()
        if "listView" in url:
            return b'{"events": []}'
        return json.dumps(dict(events=[_ev(1, "2026-12-27T20:00:00Z")], betOffers=[dict(eventId=1, criterion={})])).encode()
    return hamta


def test_omgangen_hamtar_bara_nara_matcher_och_gar_genom_inkorgen(tmp_path):
    anrop = []
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "inkorg_status.json").write_text(json.dumps(dict(hockey_tid="2026-12-26T21:40+00:00")))
    res = dict(listor=0, matchfiler=[], fotbollsfiler=[], avvisade=[], behandlade=[], datum="x")
    assert moln.unibet_omgang(tmp_path, res, now=T(9, 5), hamta=_kalla(anrop))
    assert len(anrop) == len(U.LISTOR) + 1 and "/event/1.json" in anrop[-1]
    assert [f.name for f in res["matchfiler"]] == ["1.json"] and res["matchfiler"][0].exists()
    assert res["datum"] == "2026-12-27" and res["behandlade"] == []          # inget att ta bort ur inkorg/ på main
    st = json.loads((tmp_path / "data" / "inkorg_status.json").read_text())
    assert st["hockey_tid"] == "2026-12-26T21:40+00:00"                      # Avgjort töms bara vid egen uppladdning
    assert not moln.unibet_omgang(tmp_path, res, now=T(9, 50), hamta=_kalla(anrop))     # samma klockslag: inget mer
    assert "senast" in D._auto_rad(tmp_path / "data", "nhl") and "UTC" not in D._auto_rad(tmp_path / "data")


def test_ingen_hamtning_utanfor_molnet(tmp_path, monkeypatch):
    monkeypatch.setattr(U, "omgang", lambda *a, **k: pytest.fail("får inte hämta"))
    for v in (None, "nej"):
        monkeypatch.delenv("UNIBET_HAMTNING", raising=False) if v is None else monkeypatch.setenv("UNIBET_HAMTNING", v)
        assert moln.unibet_omgang(tmp_path, {}, tvinga=True) is False


def test_ett_nej_avbryter_direkt(tmp_path):
    anrop = []
    o = U.omgang(tmp_path / "ut", tmp_path, T(9, 5), hamta=_kalla(anrop, 2), sov=lambda s: None)
    assert o["status"] == "nej" and len(anrop) == 3
    assert U.omgang(tmp_path / "ut", tmp_path, T(9, 50), tvinga=True, hamta=_kalla(anrop), sov=lambda s: None) is None
    assert len(anrop) == 3 and "ladda upp filerna själv" in D._auto_rad(tmp_path)


def test_paus_mellan_filerna_och_bara_kand_adress(tmp_path):
    pauser = []
    U.omgang(tmp_path / "ut", tmp_path, T(9, 5), hamta=_kalla([]), sov=pauser.append)
    assert len(pauser) == len(U.LISTOR) and min(pauser) >= 2
    with pytest.raises(ValueError):
        U._hamta("https://example.com/x.json")
    assert U.LISTOR[0][1] == D.LISTLANK and {u for s, u in U.LISTOR[1:]} == {u for _, u in D.FOTBOLLSLISTOR}
    assert U.MATCH == D.MATCHLANK


def test_bevakningen_startar_bara_nar_det_ar_dags(monkeypatch):
    import rattning_vakt
    import startelva_vakt
    startade = []
    monkeypatch.setattr(startelva_vakt, "starta", lambda *a: startade.append(a) or True)
    monkeypatch.setattr(rattning_vakt, "korningar", lambda *a: [])
    logg = {"omgangar": []}
    monkeypatch.setattr(startelva_vakt, "hamta_fil", lambda *a: json.dumps(logg))
    assert "startade" in U.kolla("r", "t", T(9, 5)) and startade[0][3] == dict(lage="unibet")
    logg["omgangar"].append(dict(klockslag="2026-12-27 10", status="ok", sporter=dict(nhl="2026-12-27 10", fotboll="2026-12-27 9"), tid=(T(9) + timedelta(minutes=2)).isoformat()))
    assert "redan" in U.kolla("r", "t", T(9, 40)) and len(startade) == 1
    assert "inget klockslag" in U.kolla("r", "t", T(6)) and "unibet" in moln.LAGEN


def test_bara_dagens_matcher_hamtas():
    """Användaren 2026-12-29: fotboll på matchdagen (svensk tid), NHL för kvällen och natten."""
    from felodds import kommande as K
    nu = datetime(2026, 12, 29, 9, 2, tzinfo=timezone.utc)                                     # 10:02 svensk tid
    fall = [("fotboll", "2026-12-29T22:30:00Z", True), ("fotboll", "2026-12-29T23:30:00Z", False),
            ("fotboll", "2026-12-30T19:30:00Z", False), ("nhl", "2026-12-29T18:00:00Z", True),
            ("nhl", "2026-12-30T03:30:00Z", True), ("nhl", "2026-12-30T18:00:00Z", False)]
    for sport, start, ja in fall:
        assert bool(U._kommande(dict(events=[dict(event=_ev(7, start))]), sport, nu)) is ja, (sport, start)
        assert K.pa_matchdagen(start, sport, nu) is ja, (sport, start)
    natt = datetime(2026, 12, 29, 23, 30, tzinfo=timezone.utc)                                 # 00:30: resten av natten räknas med
    assert K.pa_matchdagen("2026-12-30T03:30:00Z", "nhl", natt) and K.pa_matchdagen("2026-12-31T00:00:00Z", "nhl", natt)


def test_nhl_filer_for_senare_speldag_vantar(tmp_path):
    import inkorg
    nu = datetime(2026, 12, 29, 9, 2, tzinfo=timezone.utc)
    assert inkorg.nhl_ikvall("2026-12-28", nu) and inkorg.nhl_ikvall("2026-12-29", nu) and not inkorg.nhl_ikvall("2026-12-30", nu)
