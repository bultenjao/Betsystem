import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import moln  # noqa: E402


def test_nyanalys_slapper_ej_startade_tips(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    (d / "senaste_matchdag.json").write_text(json.dumps({
        "datum": "2026-12-17", "tipsformat": 6, "filer": ["1"],
        "tips": [{"match": "A - B", "start": "2026-12-18T01:00:00Z"},
                 {"match": "C - D", "start": "2026-12-17T10:00:00Z"}],
        "tipskombos": [{"ben": [{"start": "2026-12-18T01:00:00Z"}, {"start": "2026-12-18T02:00:00Z"}]}],
    }), encoding="utf-8")
    n = moln.glom_visade_nhl(tmp_path, nu="2026-12-17T12:00:00Z")
    ut = json.loads((d / "senaste_matchdag.json").read_text(encoding="utf-8"))
    assert n == 2
    assert [t["match"] for t in ut["tips"]] == ["C - D"]
    assert ut["tipskombos"] == [] and ut["tipsformat"] == 0


def test_nyanalys_ar_ett_lage():
    assert "nyanalys" in moln.LAGEN
