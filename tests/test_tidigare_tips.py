"""Kvällens tips ligger kvar när morgondagens filer analyseras, och båda dagarna räknas som analyserade (2026-12-02)."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from felodds import dashboard  # noqa: E402
from felodds.tips import behall_tidigare  # noqa: E402

NU = datetime(2026, 12, 2, 21, 50, tzinfo=timezone.utc)
PIT = dict(match="St Louis Blues - Pittsburgh Penguins", val="Över 27.5", start="2026-12-03T01:10:00Z", odds=1.92)
GAMMAL = dict(datum="2026-12-02", filer=["11", "12", "13"], tips=[PIT, dict(PIT, match="A - B", start="2026-12-02T20:00:00Z")],
              tipskombos=[dict(odds=2.4, ben=[PIT, dict(PIT, match="C - D", start="2026-12-03T02:00:00Z")])])


def test_kvallens_tips_foljer_med_och_dagarna_minns():
    ny = behall_tidigare(GAMMAL, dict(datum="2026-12-03", filer=["21", "22"], matcher=["E - F"], tips=[], tipskombos=[]), NU)
    assert [x["match"] for x in ny["tips"]] == ["St Louis Blues - Pittsburgh Penguins"]      # startade matcher följer inte med
    assert len(ny["tipskombos"]) == 1
    assert ny["analyserade"] == {"2026-12-02": ["11", "12", "13"], "2026-12-03": ["21", "22"]}
    # en ny analys av samma matcher ersätter de gamla raderna
    om = behall_tidigare(ny, dict(datum="2026-12-02", filer=["11", "12", "13"], matcher=["St Louis Blues - Pittsburgh Penguins"],
                                  tips=[], tipskombos=[]), NU)
    assert om["tips"] == [] and om["analyserade"]["2026-12-03"] == ["21", "22"]


def test_ingen_omanalys_fram_och_tillbaka(tmp_path):
    import inkorg
    for dag, ids in (("2026-12-02", ["11"]), ("2026-12-03", ["21"])):
        (tmp_path / "data" / "odds" / dag).mkdir(parents=True)
        for i in ids:
            (tmp_path / "data" / "odds" / dag / f"{i}.json").write_text(json.dumps(dict(
                events=[dict(id=int(i), homeName="Edmonton Oilers", awayName="Buffalo Sabres", start="2026-12-04T01:00:00Z",
                             state="NOT_STARTED")], betOffers=[dict(id=1, eventId=int(i), criterion=dict(label="x"), outcomes=[])])))
    last = behall_tidigare(dict(datum="2026-12-02", filer=["11"]), dict(datum="2026-12-03", filer=["21"], matcher=[], tipsformat=2), NU)
    (tmp_path / "data" / "senaste_matchdag.json").write_text(json.dumps(last))
    assert inkorg.ej_analyserade(tmp_path, NU) == {}


def test_sidan_visar_upp_till_tre_singlar_per_speldag():
    # datum framåt i tiden (matcher som startat visas aldrig), så att testet inte blir inaktuellt
    from datetime import datetime, timedelta, timezone
    d1 = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT01:00:00Z")
    d2 = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%dT01:00:00Z")
    tips = [dict(PIT, match=f"M{i} - X", start=d1) for i in range(4)] + \
           [dict(PIT, match=f"N{i} - X", start=d2) for i in range(2)]
    ts, _ = dashboard._visade(tips, [])
    assert [x["match"] for x in ts] == ["M0 - X", "M1 - X", "M2 - X", "N0 - X", "N1 - X"]
