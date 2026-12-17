"""NHL-filer hör till matchens speldag, inte uppladdningens, och filer som inte analyserats görs om (plan avsnitt 52)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import inkorg  # noqa: E402

MORGON = datetime(2026, 12, 1, 8, 10, tzinfo=timezone.utc)      # 09:10 svensk tid, före speldagens byte kl. 10 UTC


def nhlfil(path: Path, eid: int, start: datetime, home="Edmonton Oilers", away="Buffalo Sabres"):
    path.write_text(json.dumps(dict(
        events=[dict(id=eid, homeName=home, awayName=away, start=start.isoformat().replace("+00:00", "Z"), state="NOT_STARTED")],
        betOffers=[dict(id=1, eventId=eid, criterion=dict(label="x", englishLabel="x"), outcomes=[])])), encoding="utf-8")
    return path


def test_filer_uppladdade_pa_morgonen_hamnar_pa_kvallens_speldag(tmp_path):
    ink, lage = tmp_path / "inkorg", tmp_path / "lage"
    ink.mkdir()
    nhlfil(ink / "1.json", 1, datetime(2026, 12, 2, 1, 0, tzinfo=timezone.utc))
    nhlfil(ink / "2.json", 2, datetime(2026, 12, 2, 0, 30, tzinfo=timezone.utc), "New Jersey Devils", "San Jose Sharks")
    assert inkorg.speldag(MORGON) == "2026-11-30"                       # uppladdningens speldag är gårdagens
    res = inkorg.behandla(ink, lage, MORGON)
    assert res["datum"] == "2026-12-01" and {f.parent.name for f in res["matchfiler"]} == {"2026-12-01"}
    assert (lage / "data" / "odds" / "2026-12-01" / "1.json").exists()


def test_felplacerade_filer_flyttas_och_oanalyserade_gors_om(tmp_path):
    odds = tmp_path / "data" / "odds"
    (odds / "2026-11-30").mkdir(parents=True)
    for i in range(3):          # som i morse: kvällens filer under gårdagens speldag, aldrig analyserade
        nhlfil(odds / "2026-11-30" / f"{10 + i}.json", 10 + i, datetime(2026, 12, 2, 0, 30 + i, tzinfo=timezone.utc))
    (tmp_path / "data" / "senaste_matchdag.json").write_text(json.dumps(dict(datum="2026-11-30", antal_filer=6)), encoding="utf-8")
    nu = MORGON + timedelta(hours=3)
    assert inkorg.ordna_speldagar(tmp_path, nu) == 3 and inkorg.ordna_speldagar(tmp_path, nu) == 0
    assert sorted(f.name for f in (odds / "2026-12-01").glob("*.json")) == ["10.json", "11.json", "12.json"]
    vantar = inkorg.ej_analyserade(tmp_path, nu)
    assert list(vantar) == ["2026-12-01"] and len(vantar["2026-12-01"]) == 3
    # när analysen har gjorts (fältet filer) finns inget kvar att göra
    (tmp_path / "data" / "senaste_matchdag.json").write_text(json.dumps(dict(datum="2026-12-01", antal_filer=3, tipsformat=3,
                                                                            filer=["10", "11", "12"])), encoding="utf-8")
    assert inkorg.ej_analyserade(tmp_path, nu) == {}
    # en ny fil samma speldag som inte ingick: görs om
    nhlfil(odds / "2026-12-01" / "13.json", 13, datetime(2026, 12, 2, 2, 0, tzinfo=timezone.utc))
    assert [f.name for f in inkorg.ej_analyserade(tmp_path, nu)["2026-12-01"]] == ["10.json", "11.json", "12.json", "13.json"]
    # gammal analys utan fältet filer räknas som gjord om antalet räcker
    (tmp_path / "data" / "senaste_matchdag.json").write_text(json.dumps(dict(datum="2026-12-01", antal_filer=4, tipsformat=3)), encoding="utf-8")
    assert inkorg.ej_analyserade(tmp_path, nu) == {}
    # analys i ett äldre tipsformat (utan motståndarna på brickorna) görs om en gång, sedan inte igen
    (tmp_path / "data" / "senaste_matchdag.json").write_text(json.dumps(dict(datum="2026-12-01", antal_filer=4,
                                                                            filer=["10", "11", "12", "13"])), encoding="utf-8")
    assert len(inkorg.ej_analyserade(tmp_path, nu)["2026-12-01"]) == 4
    (tmp_path / "data" / "senaste_matchdag.json").write_text(json.dumps(dict(datum="2026-12-01", antal_filer=4, tipsformat=3,
                                                                            filer=["10", "11", "12", "13"])), encoding="utf-8")
    assert inkorg.ej_analyserade(tmp_path, nu) == {}
    # startade matcher räknas aldrig
    assert inkorg.ej_analyserade(tmp_path, datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)) == {}


def test_sidan_visar_kommande_speldags_analys_fore_kl_10(tmp_path):
    from felodds import dashboard
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(dict(datum="2026-12-01", antal_filer=9, antal_granskade=783,
                                                                    felodds=[])), encoding="utf-8")
    assert dashboard._hockeyfiler(tmp_path, "2026-11-30")["inne"]                # morgonen före speldagens byte
    assert dashboard._hockeyfiler(tmp_path, "2026-12-01")["inne"]
    assert not dashboard._hockeyfiler(tmp_path, "2026-12-02")["inne"]


def test_molnet_cachar_nhl_datan_och_kan_analysera_med_den():
    import moln
    text = (ROOT / ".github" / "workflows" / "dagens.yml").read_text(encoding="utf-8")
    assert "actions/cache@v4" in text and "path: data/raw" in text and "restore-keys: nhl-raw-" in text
    assert callable(moln.har_sparad_nhl_data)
