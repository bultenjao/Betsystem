"""Modellversion 2 och testperioden (2026-12-19, plan avsnitt 61): bara nya matcher räknas med de nya kalibreringarna."""
import json
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from felodds import fotbollsfiler as FF  # noqa: E402
from felodds import kalibrering as KAL  # noqa: E402
from felodds import pappersbok  # noqa: E402
from felodds import statistik as ST  # noqa: E402
from test_fotbollsfiler import NU, erbjudande, historik, matchfil  # noqa: E402


class FalskDomare:
    def faktor(self, liga, h, a):
        return (1.3, "A Domare") if liga == "E1" else None


def _bets(monkeypatch, tmp_path, gamla: bool, domare=None):
    monkeypatch.setattr(KAL, "GAMLA", frozenset({"77"}) if gamla else frozenset())
    d = matchfil(NU + timedelta(hours=5))
    ou = lambda o, u, linje: [("Över", "OT_OVER", o, linje), ("Under", "OT_UNDER", u, linje)]
    d["betOffers"].append(erbjudande(12, "Total Cards", "Antal kort", ou(1.85, 1.95, 4.5)))
    f = tmp_path / ("g.json" if gamla else "n.json")
    f.write_text(json.dumps(d), encoding="utf-8")
    mod = FF.Modeller(ROOT, historik())
    mod.matchbild, mod.matchbild_bort = {}, set()
    mod.domare = domare
    b, _ = FF.granska(FF.las_fil(f), mod)
    return {(x.meta["familj"], x.meta["marknadslinje"], x.meta["utfallstyp"]): x for x in b}


def test_bara_nya_matcher_far_kalibreringen(monkeypatch, tmp_path):
    gammal, ny = _bets(monkeypatch, tmp_path, True), _bets(monkeypatch, tmp_path, False)
    kort = ("fb_kort_total", 4.5, "OT_OVER")
    assert gammal[kort].meta["modellversion"] == "v1" and ny[kort].meta["modellversion"] == "v2"
    assert abs(ny[kort].p - KAL.kalibrera(gammal[kort].p, KAL.FOTBOLL["fb_kort_total"])) < 1e-12
    assert ny[kort].p > gammal[kort].p                            # över-chansen höjs något (modellen låg lågt på över)
    horn = ("fb_hornor_lag", 5.5, "OT_OVER")                      # hörnorna klarade inte kraven: oförändrade
    assert abs(ny[horn].p - gammal[horn].p) < 1e-12
    assert FF._rad(ny[kort], "felodds")["modellversion"] == "v2"


def test_domaren_anvands_bara_for_kort_i_england_och_nya_matcher(monkeypatch, tmp_path):
    utan = _bets(monkeypatch, tmp_path, False)
    med = _bets(monkeypatch, tmp_path, False, FalskDomare())
    gammal = _bets(monkeypatch, tmp_path, True, FalskDomare())
    kort = ("fb_kort_total", 4.5, "OT_OVER")
    assert med[kort].p > utan[kort].p and med[kort].meta["domare"] == "A Domare"       # sträng domare: fler kort
    assert gammal[kort].meta["domare"] is None
    horn = ("fb_hornor_lag", 5.5, "OT_OVER")
    assert abs(med[horn].p - utan[horn].p) < 1e-12


def test_domartabellen_ur_historik_och_fixtures(tmp_path):
    rad = "Div,Date,HomeTeam,AwayTeam,Referee,HY,AY,HR,AR\n"
    (tmp_path / "E1_2627.csv").write_text(rad + "".join(f"E1,01/09/2026,A,B,{'Strang' if i < 10 else 'Snall'},"
                                                         f"{4 if i < 10 else 1},{3 if i < 10 else 1},0,0\n" for i in range(40)),
                                          encoding="utf-8")
    (tmp_path / KAL.FIXTURES_FIL).write_text("\ufeffDiv,Date,HomeTeam,AwayTeam,Referee\nE1,20/12/2026,Leeds,Hull,Strang\n"
                                             "E1,20/12/2026,Stoke,Derby,Okänd\nD1,20/12/2026,X,Y,Z\n", encoding="utf-8")
    d = KAL.Domare(tmp_path)
    f, namn = d.faktor("E1", "Leeds", "Hull")
    assert namn == "Strang" and f > 1.2                          # 7 kort per match mot snittet 3
    assert abs(d.faktor("E1", "Stoke", "Derby")[0] - 1.0) < 1e-12   # okänd domare: ligans snitt
    assert d.faktor("E1", "Derby", "Luton") is None and d.faktor("D1", "X", "Y") is None


def test_testperioden_tre_veckor_utan_gamla_matcher(monkeypatch, tmp_path):
    t0, t1 = pappersbok.granser("test")
    assert (t1 - t0).days == 21 and t0 == pappersbok.granser("prov")[1] + (t0 - pappersbok.granser("prov")[1])
    assert t0 >= pappersbok.granser("prov")[1]
    monkeypatch.setattr(KAL, "GAMLA", frozenset({"111"}))
    efter = (t0 + timedelta(hours=1)).isoformat()
    gammal = dict(id="111|fb_kort_total|4.5||OT_UNDER", tips=True, status="vann", vinst=60.0, odds=1.6, p=0.7, insats=100,
                  registrerad=efter, start=efter, liga="E1", stat="kort", familj="fb_kort_total", match="A - B", val="Under")
    ny = dict(gammal, id="222|fb_kort_total|4.5||OT_UNDER", match="C - D")
    fore = dict(ny, id="333|x", match="E - F", registrerad="2026-12-10T12:00:00Z")
    FF.spara_bok(tmp_path, [gammal, ny, fore])
    assert [r["vinst_kr"] if "vinst_kr" in r else r["kr"] for r in ST.fotbollsrader(tmp_path)] == [60.0]       # bara den nya
    assert len(ST.fotbollsrader(tmp_path, "prov")) == 1 and len(ST.fotbollsrader(tmp_path, "alla")) == 3
    assert pappersbok.gammal_match(dict(niva="kombo", ben=[dict(id="5|a"), dict(id="111|b")]))
    assert pappersbok.provperiod(t0 + timedelta(days=1), "test")["namn"] == "Testperioden"


def test_spelarens_skott_kalibreras_bara_for_nya_matcher(monkeypatch):
    import pandas as pd
    from felodds import live
    from felodds.players import PlayerInput
    pin = PlayerInput(namn="A B", position="F", season_count=60, season_toi_min=400.0, recent_counts=[3, 2, 4, 1, 3],
                      recent_toi_min=[18.0] * 5, opp_factor=1.0)
    g = live.GameInput(home="EDM", away="DAL", lh=3.1, la=2.9, players={"A B": ({"skott": pin}, "PP1")})
    rad = dict(offer_id=1, utfallstyp="OT_OVER", deltagare="A B", linje=2.5, event_id=999, start="2026-12-20T01:00:00Z",
               kriterium_en="Player's shots on goal - Including Overtime", kriterium="Skott", val="Över", val_sv="över", odds=1.9)
    monkeypatch.setattr(KAL, "GAMLA", frozenset({"999"}))
    monkeypatch.setattr(KAL, "GAMLA_V3", frozenset({"999"}))
    p_gammal = [b.p for b in live.evaluate_game(g, pd.DataFrame([rad]))]
    monkeypatch.setattr(KAL, "GAMLA", frozenset())
    p_ny = [b.p for b in live.evaluate_game(g, pd.DataFrame([rad]))]
    assert len(p_gammal) == 1 and abs(p_ny[0] - KAL.kalibrera(p_gammal[0], KAL.SPELARE["player_shots"])) < 1e-12
    # version 3 (plan avsnitt 62): istiden i powerplay, för filer uppladdade efter införandet
    monkeypatch.setattr(KAL, "GAMLA_V3", frozenset())
    pin.pp_x = 0.08
    b3 = live.evaluate_game(g, pd.DataFrame([rad]))
    assert abs(b3[0].p - KAL.kalibrera3(p_gammal[0], 0.08, KAL.PP_SKOTT)) < 1e-12 and b3[0].meta["modellversion"] == "v3"
