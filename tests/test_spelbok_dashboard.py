import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

from felodds import dashboard
from felodds.avgorande import find_game, settle
from felodds.clv import LEDGER_COLS, register_flags
from felodds.spelbok import Spelbok, kelly_simulering

ROOT = Path(__file__).resolve().parents[1]

RESULTS = pd.DataFrame([
    # COL-VGK: 3–2 efter förlängning, 2–2 i ordinarie tid
    dict(game_id=2026020400, date=pd.Timestamp("2026-11-27"), home="COL", away="VGK", hg=3, ag=2, hg_reg=2, ag_reg=2,
         outcome="OT", home_win=True),
    # LAK-ANA: 1–4
    dict(game_id=2026020401, date=pd.Timestamp("2026-11-27"), home="LAK", away="ANA", hg=1, ag=4, hg_reg=1, ag_reg=4,
         outcome="REG", home_win=False),
])
LOGS = pd.DataFrame([
    dict(gameId=2026020400, namn="Nathan MacKinnon", skott=5.0, poang=1.0, assist=0.0, mal=1.0),
    dict(gameId=2026020400, namn="Shea Theodore", skott=1.0, poang=0.0, assist=0.0, mal=0.0),
])
COLVGK = dict(home="Colorado Avalanche", away="Vegas Golden Knights", start="2026-11-28T02:00:00Z")  # UTC: dagen efter


def test_find_game_tal_utc_datum():
    g = find_game(RESULTS, **COLVGK)
    assert g is not None and g["game_id"] == 2026020400
    assert find_game(RESULTS, "Colorado Avalanche", "Vegas Golden Knights", "2026-12-05T02:00:00Z") is None


@pytest.mark.parametrize("spel,status", [
    (dict(familj="ml", utfallstyp="OT_ONE"), "vann"),
    (dict(familj="ml", utfallstyp="OT_TWO"), "forlorade"),
    (dict(familj="reg_1x2", utfallstyp="OT_CROSS"), "vann"),
    (dict(familj="reg_1x2", utfallstyp="OT_ONE"), "forlorade"),
    (dict(familj="dnb_reg", utfallstyp="OT_ONE"), "ogiltigt"),
    (dict(familj="player_shots", utfallstyp="OT_OVER", deltagare="Nathan MacKinnon", marknadslinje=3.5), "vann"),
    (dict(familj="player_shots", utfallstyp="OT_UNDER", deltagare="Shea Théodore", marknadslinje=1.5), "vann"),
    (dict(familj="player_points", utfallstyp="OT_YES", deltagare="Nathan MacKinnon", marknadslinje=2.0), "forlorade"),
    (dict(familj="player_goal", utfallstyp="OT_NO", deltagare="Nathan MacKinnon", marknadslinje=1.0), "forlorade"),
    (dict(familj="player_goal", utfallstyp="OT_YES", deltagare="Cale Makar", marknadslinje=1.0), "ogiltigt"),
])
def test_settle(spel, status):
    assert settle({**COLVGK, **spel}, RESULTS, LOGS)[0] == status


def test_settle_vantar_och_hand():
    later = dict(home="Boston Bruins", away="Toronto Maple Leafs", start="2026-11-29T00:00:00Z")
    assert settle({**later, "familj": "ml", "utfallstyp": "OT_ONE"}, RESULTS, LOGS)[0] is None
    assert settle({**COLVGK, "familj": "total_reg"}, RESULTS, LOGS)[0] is None           # avgörs för hand
    lak = dict(home="Los Angeles Kings", away="Anaheim Ducks", start="2026-11-27T21:00:00Z", familj="player_goal",
               utfallstyp="OT_YES", deltagare="Adrian Kempe", marknadslinje=1.0)
    assert settle(lak, RESULTS, LOGS)[0] is None                                          # MoneyPuck saknar matchen än


def _ledger():
    return pd.DataFrame([dict(registrerad="2026-11-27T18:00:00+00:00", event_id=1, offer_id=11,
                              match="Colorado Avalanche - Vegas Golden Knights", marknad="Moneyline", val="Colorado",
                              deltagare=None, linje=None, utfallstyp="OT_ONE", odds=1.80, p=0.60, se=0.02, ev=0.08,
                              niva="felodds", start=COLVGK["start"], familj="ml", marknadslinje=None),
                         dict(registrerad="2026-11-27T18:00:00+00:00", event_id=1, offer_id=12,
                              match="Colorado Avalanche - Vegas Golden Knights", marknad="Skott", val="Över 3.5",
                              deltagare="Nathan MacKinnon", linje=3.5, utfallstyp="OT_OVER", odds=2.40, p=0.48, se=0.05,
                              ev=0.15, niva="felodds", start=COLVGK["start"], familj="player_shots", marknadslinje=3.5)])


def test_spelbok_fran_flaggor_avgor_och_sammanfattning(tmp_path):
    sb = Spelbok(tmp_path / "sb.json", forlustgrans=500)
    added = sb.lagg_till_fran_flaggor(_ledger(), 50)
    assert len(added) == 2
    assert sb.lagg_till_fran_flaggor(_ledger(), 50) == []          # inga dubbletter
    sb.lagg_till("<script>alert(1)</script> manuellt", 3.0, 20, 0.30)
    done = sb.avgor_automatiskt(RESULTS, LOGS)
    assert [d[1] for d in done] == ["vann", "vann"] and len(sb.oppna()) == 1
    sb.avgor(2, None, status="ogiltigt")
    s = Spelbok.load(tmp_path / "sb.json").sammanfattning()
    assert s["resultat"] == pytest.approx(50 * 0.8 + 50 * 1.4)
    assert s["ogiltiga"] == 1 and s["oppna"] == 0 and "roi_ki" not in s    # för få spel för ett KI
    assert [v for _, v in sb.kurva()] == pytest.approx([40.0, 110.0, 110.0])
    k = kelly_simulering(sb.spel)
    assert k["antal"] == 2 and k["slutbank"] > 1000 and "Simulering" in k["varning"]


def test_register_flags_skriver_om_gammalt_huvud(tmp_path):
    p = tmp_path / "flaggor.csv"
    pd.DataFrame([dict(registrerad="x", event_id=1, offer_id=2, odds=2.0)]).to_csv(p, index=False)
    register_flags(p, [dict(offer_id=3, odds=1.9, familj="ml")])
    d = pd.read_csv(p)
    assert list(d.columns) == LEDGER_COLS and len(d) == 2 and d["familj"].iloc[1] == "ml"


def test_dashboard_bygger_och_escapar(tmp_path):
    (tmp_path / "data").mkdir()
    sb = Spelbok(tmp_path / "data" / "spelbok.json", budget=1000, forlustgrans=300)
    sb.lagg_till_fran_flaggor(_ledger(), 50)
    sb.lagg_till("<script>alert(1)</script>", 3.0, 20, 0.30)
    sb.avgor_automatiskt(RESULTS, LOGS)
    html = dashboard.build(ROOT, user_dir=tmp_path)
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    assert "class='lc'" in html and "Visa som tabell" in html            # kassakurva med hårkors + tabellvy
    assert "Spelpaus" in html and "Stödlinjen" in html and "ingen fördel mot marknaden är bevisad" in html
    assert "Datakontroll" in html and "Kalibrering" in html and "Betsystem dashboard" in html
    assert "start:10000" not in html and "Mitt resultat" in html          # kassan visar plus/minus från 0
    assert "sportknapp" in html and "data-sport='fotboll'" in html and "id='fotboll' hidden" in html   # sportväljare
    assert not re.search(r"(?<!o)\bsäkr(a|ast|aste)\b", html.lower())   # inget språk om "säkra spel"


def test_matchdag_hela_flodet(tmp_path):
    """Kör matchdagen på testfilen mot en tom utdatamapp (rör inte repots data)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import matchdag
    fix = ROOT / "tests" / "fixtures" / "kambi_sample.json"
    matchdag.main([str(fix), "--utdata", str(tmp_path), "--ingen-registrering"])
    assert (tmp_path / "rapporter" / "dashboard.html").exists()
    assert any((tmp_path / "rapporter").glob("20*.html"))
    last = json.loads((tmp_path / "data" / "senaste_matchdag.json").read_text())
    assert last["antal_granskade"] > 0 and "antal_mojliga" in last["combo_stats"]
    assert (tmp_path / "data" / "odds_snapshots.csv").exists()


def test_closing_hoppar_over_overlappande_marknader():
    from felodds.clv import closing_fair_probs
    base = dict(hamtad="2026-11-27T19:00:00+00:00", start="2026-11-27T21:00:00Z", deltagare="", linje=float("nan"))
    rows = [dict(base, offer_id=1, utfallstyp=t, odds=o) for t, o in (("OT_ONE", 2.0), ("OT_TWO", 1.9))]
    # dubbelchans: 1X, 12, X2 överlappar (implicit summa ~2,1)
    rows += [dict(base, offer_id=2, utfallstyp=t, odds=o) for t, o in (("OT_ONE_OR_CROSS", 1.30), ("OT_ONE_OR_TWO", 1.25),
                                                                        ("OT_CROSS_OR_TWO", 1.45))]
    c = closing_fair_probs(pd.DataFrame(rows))
    assert set(c["offer_id"]) == {1} and c["stangning_p"].sum() == pytest.approx(1.0)
    assert not closing_fair_probs(pd.read_csv(ROOT / "data" / "odds_snapshots.csv")).empty   # kvällens riktiga fil
