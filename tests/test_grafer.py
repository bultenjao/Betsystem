from datetime import datetime
from pathlib import Path

from felodds import grafer as G
from felodds.dashboard import datakontroll

ROOT = Path(__file__).resolve().parents[1]
FARLIG = "<script>x</script>"


def test_diagram_ritas_och_escapar():
    out = [G.linje([("a", 1.0), (FARLIG, 2.0), ("c", 1.5)], ref=1.0, ref_text="start"),
           G.staplar([("d1", 100.0), (FARLIG, -50.0)]),
           G.histogram([0.01, -0.02, 0.03, 0.0, 0.05]),
           G.hantel([(FARLIG, 0.55, 0.50), ("B–C", 0.40, None)]),
           G.ev_staplar([(FARLIG, 0.08, True), ("x", -0.04, False)]),
           G.kalibrering([dict(bin="0.4–0.5", n=300, modell=0.46, utfall=0.47, ki_lag=0.42, ki_hog=0.52)])]
    for svg in out:
        assert "<svg" in svg and "Visa som tabell" in svg
        assert FARLIG not in svg
    assert "class='lc'" in out[0] and "data-pts" in out[0]


def test_tomma_diagram_visar_text():
    assert "<svg" not in G.linje([("a", 1.0)], tom="För få")
    for svg in (G.staplar([]), G.histogram([0.1]), G.hantel([]), G.ev_staplar([]), G.kalibrering([])):
        assert "class='tomt'" in svg


def test_formatering():
    assert G._fmt(0.0, "pct+") == "0 %" and G._fmt(0.123, "pct+") == "+12 %" and G._fmt(12345, "kr") == "12 345" and G._fmt(-200, "kr") == "−200"
    lo, hi, ticks = G._ticks(-3.2, 17.0)
    assert lo <= -3.2 and hi >= 17.0 and ticks[0] == lo and ticks[-1] == hi


def test_datakontroll_saknad_data(tmp_path):
    rows = datakontroll(tmp_path, tmp_path / "data", datetime(2026, 11, 28))
    d = {namn: niva for namn, niva, _ in rows}
    assert d["NHL-resultat"] == "saknas" and d["Odds (Pinnacle, Unibet, ATG)"] == "saknas"
