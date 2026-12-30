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
    # en ny analys av samma matcher tar inte bort ett visat tips (2026-12-09: linjen flyttad efter att spelet lagts)
    om = behall_tidigare(ny, dict(datum="2026-12-02", filer=["11", "12", "13"], matcher=["St Louis Blues - Pittsburgh Penguins"],
                                  tips=[], tipskombos=[]), NU)
    assert [x["val"] for x in om["tips"]] == ["Över 27.5"] and len(om["tipskombos"]) == 1
    assert om["analyserade"]["2026-12-03"] == ["21", "22"]


def test_ingen_omanalys_fram_och_tillbaka(tmp_path):
    import inkorg
    for dag, ids in (("2026-12-02", ["11"]), ("2026-12-03", ["21"])):
        (tmp_path / "data" / "odds" / dag).mkdir(parents=True)
        for i in ids:
            (tmp_path / "data" / "odds" / dag / f"{i}.json").write_text(json.dumps(dict(
                events=[dict(id=int(i), homeName="Edmonton Oilers", awayName="Buffalo Sabres", start="2026-12-04T01:00:00Z",
                             state="NOT_STARTED")], betOffers=[dict(id=1, eventId=int(i), criterion=dict(label="x"), outcomes=[])])))
    last = behall_tidigare(dict(datum="2026-12-02", filer=["11"]), dict(datum="2026-12-03", filer=["21"], matcher=[], tipsformat=7), NU)
    (tmp_path / "data" / "senaste_matchdag.json").write_text(json.dumps(last))
    assert inkorg.ej_analyserade(tmp_path, NU) == {}


def test_sidan_visar_hogst_tre_singlar_totalt_aven_over_tva_speldagar():   # 2026-12-20: inte längre per speldag
    # datum framåt i tiden (matcher som startat visas aldrig), så att testet inte blir inaktuellt
    from datetime import datetime, timedelta, timezone
    d1 = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT01:00:00Z")
    d2 = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%dT01:00:00Z")
    tips = [dict(PIT, match=f"M{i} - X", start=d1) for i in range(4)] + \
           [dict(PIT, match=f"N{i} - X", start=d2) for i in range(2)]
    ts, _ = dashboard._visade(tips, [])
    assert [x["match"] for x in ts] == ["M0 - X", "M1 - X", "M2 - X"]


def test_visat_tips_ligger_kvar_nar_linjen_flyttas():
    """New Jersey över 27,5 visades, Unibet flyttade linjen och filen laddades upp igen (2026-12-09)."""
    njd = dict(match="New Jersey Devils - Detroit Red Wings", marknad="Skott NJD", val="Över 27.5", odds=1.87,
               start="2026-12-03T00:00:00Z", linje=27.5, over=True)
    gammal = dict(datum="2026-12-02", filer=["8"], tips=[njd], tipskombos=[])
    # den nya filen ger ett annat spel i samma match: det först visade gäller
    ny = behall_tidigare(gammal, dict(datum="2026-12-02", filer=["8"], matcher=[njd["match"]],
                                      tips=[dict(njd, val="Över 28.5", odds=1.95)], tipskombos=[]), NU)
    assert [x["val"] for x in ny["tips"]] == ["Över 27.5"]
    # samma spel i den nya analysen ersätter raden (nyare fält; oddset när tipset gavs ligger kvar, dagens pris under nu)
    ny = behall_tidigare(gammal, dict(datum="2026-12-02", filer=["8"], matcher=[njd["match"]],
                                      tips=[dict(njd, odds=1.80, motst=[["DET", "h", "2026-12-01"]])], tipskombos=[]), NU)
    assert len(ny["tips"]) == 1 and ny["tips"][0]["odds"] == 1.87 and ny["tips"][0]["motst"]
    assert ny["tips"][0]["nu"]["odds"] == 1.80 and ny["tips"][0]["nu"]["hall"] == "vart"
    # en ny match läggs till efter
    ny = behall_tidigare(gammal, dict(datum="2026-12-02", filer=["8", "9"], matcher=[njd["match"], "E - F"],
                                      tips=[dict(njd, match="E - F")], tipskombos=[]), NU)
    assert [x["match"] for x in ny["tips"]] == [njd["match"], "E - F"]
    # efter nedsläpp följer det inte med längre (då står spelet under Pågår)
    senare = datetime(2026, 12, 3, 0, 5, tzinfo=timezone.utc)
    ny = behall_tidigare(gammal, dict(datum="2026-12-02", filer=["8"], matcher=[njd["match"]], tips=[], tipskombos=[]), senare)
    assert ny["tips"] == []


def test_kombo_ligger_kvar_och_ny_kombo_med_samma_match_visas_inte():
    from felodds.tips import behall_visade
    a = dict(match="A - B", marknad="m", val="Över 1.5", start="2026-12-03T01:00:00Z")
    c = dict(a, match="C - D")
    e = dict(a, match="E - F")
    g = dict(a, match="G - H")
    _, kombos = behall_visade([], [], [dict(odds=2.4, ben=[a, c])],
                              [dict(odds=2.2, ben=[a, e]), dict(odds=2.3, ben=[e, g])], NU)
    assert [[b["match"] for b in k["ben"]] for k in kombos] == [["A - B", "C - D"], ["E - F", "G - H"]]


def test_kombons_startodds_ligger_kvar_nar_unibet_andrar_oddset():
    """Kortet visar oddsen när kombon gavs, som i boken; en ny hämtning byter dem inte (2026-12-30)."""
    ben = [dict(PIT, marknad="Skott"), dict(PIT, marknad="Skott", match="C - D", start="2026-12-03T02:00:00Z")]
    gammal = dict(GAMMAL, tips=[], tipskombos=[dict(odds=2.4, ben=ben)])
    ny = dict(datum="2026-12-02", filer=["13"], matcher=[], tips=[], tipskombos=[dict(odds=2.1, ben=[dict(b, odds=1.45) for b in ben])])
    k = behall_tidigare(gammal, ny, NU)["tipskombos"]
    assert len(k) == 1 and k[0]["odds"] == 2.4 and k[0]["ben"][0]["odds"] == 1.92
