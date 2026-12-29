"""Notis när den automatiska Unibet-hämtningen nekas, misslyckas eller uteblir (2026-12-27)."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import moln  # noqa: E402
import unibet_hamta as U  # noqa: E402

from felodds import notiser as N  # noqa: E402

T = lambda h, m=0, d=27: datetime(2026, 12, d, h, m, tzinfo=timezone.utc)     # noqa: E731  svensk tid = UTC + 1
AMNE = "felodds-test-abcdefghijklmnop"


def _o(k, status, tid, listor=6, **kw):
    return dict(klockslag=k, status=status, tid=tid.isoformat(), listor=listor, matcher=3, **kw)


def _titlar(omg, now, pa=True):
    return [x["titel"] for x in U.problem(dict(omgangar=omg), now, pa)]


def test_vad_som_ger_notis():
    ok = _o("2026-12-27 10", "ok", T(9, 5))
    fel = _o("2026-12-27 12", "fel", T(11, 5), 0)
    assert _titlar([], T(20)) == [] and _titlar([ok], T(9, 10)) == []
    assert _titlar([ok], T(13, 50)) == []                                   # kl. 12 kan fortfarande köras
    assert _titlar([ok], T(14, 30)) == ["Hämtningen kl. 12 blev inte av"]
    assert _titlar([ok], T(14, 30), pa=False) == []                         # avstängd av användaren
    assert _titlar([ok, fel], T(11, 10)) == []                              # ett försök kvar
    assert _titlar([ok, fel, dict(fel, tid=T(11, 40).isoformat())], T(11, 41)) == ["Hämtningen kl. 12 misslyckades"]
    assert _titlar([ok, fel], T(14, 30)) == ["Hämtningen kl. 12 misslyckades"]
    assert _titlar([ok, _o("2026-12-27 12", "nej", T(11, 5), 1, kod="429")], T(14, 30)) == ["Unibet nekade hämtningen"]
    assert _titlar([dict(ok, listor=5)], T(9, 10)) == ["Unibet: allt kom inte med"]


def test_nya_klockslag_ger_notis_forst_efter_bytet():
    k = lambda kl, sp, tid: dict(klockslag=kl, status="ok", tid=tid.isoformat(), listor=6, sporter=sp)      # noqa: E731
    bas = [_o("2026-12-29 12", "ok", T(12, 30, 29)), k("2026-12-29 19", dict(nhl="2026-12-29 19", fotboll="2026-12-29 19"), T(18, 10, 29))]
    assert _titlar(bas, T(22, 0, 29)) == []                                 # kl. 17 fanns inte än, kl. 21 kan fortfarande köras
    assert _titlar(bas, T(23, 30, 29)) == ["Hämtningen kl. 21 blev inte av"]
    sen = k("2026-12-30 10", dict(nhl="2026-12-30 10", fotboll="2026-12-30 9"), T(9, 40, 30))
    assert "Hämtningen kl. 9 blev inte av" not in _titlar(bas + [sen], T(12, 0, 30))


def test_notisen_skickas_en_gang_och_i_svensk_tid(tmp_path):
    (tmp_path / "notiser.json").write_text('{"skickat": []}')
    (tmp_path / U.FIL).write_text(json.dumps(dict(omgangar=[_o("2026-12-27 12", "nej", T(11, 5), 1, kod="403")])))
    skickat = []

    class Svar:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    oppna = lambda req, timeout=0: skickat.append(req) or Svar()          # noqa: E731
    assert N.kor(tmp_path, T(11, 6), AMNE, oppna) == 1 and N.kor(tmp_path, T(11, 30), AMNE, oppna) == 0
    assert len(skickat) == 1 and "Kl. 12:05, felkod 403" in skickat[0].data.decode()


def test_filer_som_inte_kan_tas_emot_raknas_som_misslyckade(tmp_path, monkeypatch):
    import inkorg
    monkeypatch.setattr(inkorg, "behandla", lambda *a, **k: 1 / 0)
    assert not moln.unibet_omgang(tmp_path, {}, now=T(9, 5), hamta=lambda url: b'{"events": []}')
    logg = U.las_logg(tmp_path / "data")
    assert logg["omgangar"][-1]["status"] == "fel" and U.dags(logg, T(9, 40))
