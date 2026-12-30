"""Molnet hade bara årets spelarfil, fast modellerna för spelare och lagens skott är prövade på tre säsonger (2026-12-30)."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import hamta_nhl  # noqa: E402
import moln  # noqa: E402


def test_molnet_hamtar_tre_sasonger_spelarloggar(monkeypatch, tmp_path):
    sett = {}
    monkeypatch.setattr(hamta_nhl, "main", lambda argv: sett.update(argv=argv))
    monkeypatch.setattr(moln, "nhl_status", lambda *a: None)
    (tmp_path / "lage" / "data").mkdir(parents=True)
    moln.hamta_nhl_data(tmp_path, tmp_path / "lage")
    y = int(moln.sasong(datetime.now(timezone.utc))[1])
    i = sett["argv"].index("--moneypuck-ar")
    assert sett["argv"][i + 1:i + 4] == [str(y - 2), str(y - 1), str(y)]
    assert len([a for a in sett["argv"][:i]]) == 3           # tre säsonger matcher


def test_saknade_spelarfiler(tmp_path):
    mp = tmp_path / "moneypuck"
    mp.mkdir()
    (mp / "skaters_2026.zip").write_bytes(b"x")
    assert moln.saknade_spelarfiler(tmp_path, "2026") == ["skaters_2024.zip", "skaters_2025.zip"]
    for a in ("2024", "2025"):
        (mp / f"skaters_{a}.zip").write_bytes(b"x")
    assert moln.saknade_spelarfiler(tmp_path, 2026) == []


def test_provet_och_molnet_anvander_samma_sasonger():
    from spelare_nhl import load
    assert [str(a) for a in load.__defaults__[0]] == moln.spelarsasonger(2026)


def test_en_fil_som_inte_gar_att_hamta_stoppar_inte_de_andra(monkeypatch, tmp_path):
    tagna = []

    def download(url, target, timeout=300):
        if "2024" in target.name:
            raise OSError("nere")
        tagna.append(target.name)
        target.write_bytes(b"x")
        return 1

    monkeypatch.setattr(hamta_nhl, "OUT", tmp_path)
    monkeypatch.setattr(hamta_nhl, "download", download)
    monkeypatch.setattr(hamta_nhl.time, "sleep", lambda s: None)
    with pytest.raises(OSError):
        hamta_nhl.hamta_moneypuck(["2024", "2025", "2026"], True)
    assert {"all_teams.csv", "skaters_2025.zip", "skaters_2026.zip"} <= set(tagna)
