"""Lagens skott på mål rättas mot NHL:s officiella matchstatistik tidigast tre timmar efter nedsläpp (2026-12-03)."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import felodds.avgorande as AV  # noqa: E402

RES = pd.DataFrame([dict(game_id=2026020446, date=pd.Timestamp("2026-12-02"), home="STL", away="PIT", hg=2, ag=3, hg_reg=2,
                         ag_reg=3, outcome="REG", home_win=False)])
SPEL = dict(familj="shots_team", home="St Louis Blues", away="Pittsburgh Penguins", lag="away", marknadslinje=27.5,
            utfallstyp="OT_OVER", start="2026-12-03T01:00:00Z",
            marknad="Antal skott på mål av Pittsburgh Penguins - Inklusive förlängning")


def test_nhl_statistik_forst_och_moneypuck_som_reserv(monkeypatch):
    anrop = []
    monkeypatch.setattr(AV, "BOXSKOTT", lambda gid: anrop.append(gid) or (22.0, 28.0))
    status, why = AV.settle(SPEL, RES, None)
    assert status == AV.VANN and "28 skott på mål" in why and why.endswith("; NHL)") and anrop == [2026020446]
    # för tidigt efter nedsläpp: NHL tillfrågas inte, och utan MoneyPuck väntar spelet
    monkeypatch.setattr(AV, "VANTA_EFTER_START", pd.Timedelta(days=10000))
    assert AV.settle(SPEL, RES, None)[0] is None and len(anrop) == 1
    # NHL svarar inte eller matchen är inte officiell: MoneyPucks spelare används
    monkeypatch.setattr(AV, "VANTA_EFTER_START", pd.Timedelta(hours=3))
    monkeypatch.setattr(AV, "BOXSKOTT", lambda gid: None)
    logs = pd.DataFrame([dict(gameId=2026020446, team="STL", skott=22, namn="a"), dict(gameId=2026020446, team="PIT", skott=27, namn="b")])
    status, why = AV.settle(SPEL, RES, logs)
    assert status == AV.FORLORADE and why.endswith("; MoneyPuck)")


def test_nhl_lagskott_kraver_officiell_match(monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import io
    import json
    import matchdag

    class Svar(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    svar = {"OFF": dict(gameState="OFF", homeTeam=dict(sog=22), awayTeam=dict(sog=28)),
            "FINAL": dict(gameState="FINAL", homeTeam=dict(sog=22), awayTeam=dict(sog=28))}
    for tillstand, vantat in (("OFF", (22.0, 28.0)), ("FINAL", None)):
        monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=None, t=tillstand: Svar(json.dumps(svar[t]).encode()))
        assert matchdag.nhl_lagskott(2026020446) == vantat
