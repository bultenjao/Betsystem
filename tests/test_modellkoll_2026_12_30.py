"""Modellkollen: inget som modellerna är prövade med får falla bort utan att det syns (2026-12-30)."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import antalsmodell as A  # noqa: E402
from felodds import dashboard, notiser  # noqa: E402
from felodds import fotbollsfiler as FF  # noqa: E402
from felodds import modellkoll as MK  # noqa: E402
from felodds import snabbrattning as SR  # noqa: E402

NU = datetime(2026, 12, 30, 18, tzinfo=timezone.utc)


def _logs(ar):
    return pd.DataFrame(dict(season=ar, date=pd.Timestamp("2026-12-29")))


def _bets(version="v5"):
    m = dict(familj="shots_team", utfallstyp="OT_UNDER", modellversion=version, p_hojd=.5, p_unibet=.5)
    return [NS(meta=m)]


def _brist(p):
    return {x["namn"] for x in p if not x["ok"]}


def test_hockeyns_brister_syns():
    MK.nolla()
    ok = MK.hockey(_logs([2024, 2025, 2026]), 3200, [.1, -.1], True, (4, 4), 2, 2, 1, _bets())
    assert not _brist(ok)
    m = MK.hockey(_logs([2024, 2025, 2026]), 3200, [.1, -.1], True, (4, 4), 2, 2, 1, _bets(), saknas=["BOS - NJD 2026-12-19"])
    assert _brist(m) == {"Lagens skott"}
    b = MK.hockey(_logs([2026]), 636, [0.0, 0.0], False, (0, 4), 2, 1, 0, _bets("v1"))
    assert _brist(b) == {"Spelarloggar", "Lagens skott", "Istid i powerplay", "PP-poäng", "Match dagen efter match", "Kedjor",
                         "Skottmodellens version"}


def test_fotbollens_brister_syns():
    MK.nolla()
    m = [dict(odds={"ph": .5})]
    assert not _brist(MK.fotboll(m, 1, 1, [], "2026-12-28", _bets(), []))
    assert _brist(MK.fotboll(m, 3, 0, ["A - B"], "2026-12-20", _bets(), ["räddningar"])) == \
        {"Domaren", "Resultat och statistik", "Statistiker"}
    assert "Domaren" not in {p["namn"] for p in MK.fotboll(m, 0, 0, [], "2026-12-28", _bets(), [])}      # ingen sådan match


def test_fel_raknas_och_skrivs_ut(capsys):
    MK.nolla()
    MK.fel("domaren", ValueError("x"))
    MK.fel("domaren", ValueError("x"))
    assert capsys.readouterr().out.count("FEL i domaren") == 1
    p = MK.fotboll([dict(odds={})], 0, 0, [], "2026-12-28", [], [])
    assert "Fel under räkningen" in _brist(p) and "(2)" in p[-1]["text"]
    MK.nolla()


def test_brist_ger_notis_och_syns_under_teknik(tmp_path, monkeypatch):
    MK.spara(tmp_path, "hockey", [MK.punkt("Spelarloggar", False, "1 säsong"), MK.punkt("Kedjor", True, "10 av 10 lag")], NU)
    MK.spara(tmp_path, "fotboll", [MK.punkt("Domaren", False, "0 av 7 matcher")], datetime(2026, 12, 29, 12, tzinfo=timezone.utc))
    monkeypatch.setenv("UNIBET_HAMTNING", "nej")
    n = [h for h in notiser.handelser(tmp_path, NU) if h["nyckel"].startswith("modellkoll")]
    assert [h["titel"] for h in n] == ["Hockey: modellen saknar underlag"]        # bara dagens analys
    assert "Spelarloggar: 1 säsong" in n[0]["text"]
    html = dashboard._modellkoll_html(tmp_path, "hockey")
    assert "Modellkoll" in html and "Spelarloggar" in html and "19:00" in html      # svensk tid
    assert dashboard._modellkoll_html(tmp_path, "okand") == ""


def test_nhl_kallor_som_saknas_ger_notis(tmp_path):
    (tmp_path / "nhl_hamtning_status.json").write_text(json.dumps(
        dict(slut="2026-12-30T17:00:00+00:00", efter=["Målvaktsstarter"], saknade_spelarfiler=["skaters_2024.zip"])))
    t = " ".join(h["text"] for h in MK.handelser(tmp_path, NU))
    assert "skaters_2024.zip" in t and "Målvaktsstarter står still" in t


# ---------------------------------------------------------------- räddningarna rättas mot källans egen räkning
def _match(saves):
    st = [dict(type=t, home=str(h), away=str(a)) for t, h, a in (("Corners", 5, 4), ("Yellow Cards", 1, 1), ("Shots Total", 12, 9),
                                                                 ("Shots On Goal", 5, 3))]
    if saves:
        st.append(dict(type="Saves", home=str(saves[0]), away=str(saves[1])))
    return dict(match_status="Finished", match_date="2026-12-30", match_id="1", match_hometeam_score="1", match_awayteam_score="1",
                statistics=st, cards=[])


def _bok(tmp_path):
    x = dict(id="1", liga="E0", home="Coventry", away="Brentford", start="2026-12-30T19:30:00Z", stat="raddn", sida="away",
             familj="fb_raddn_lag", linje=3.5, utfallstyp="OT_OVER", odds=2.0, insats=100, status="oppen", niva="mojligt")
    FF.spara_bok(tmp_path, [x])
    return x


def test_raddningar_rattas_mot_kallans_rakning(tmp_path):
    x = _bok(tmp_path)
    r = SR.rad(_match((2, 3)), x)          # skott på mål minus mål = 4, källan räknade 3
    assert (r["rd_h"], r["rd_a"]) == (2.0, 3.0)
    FF.avgor(tmp_path, pd.DataFrame([r]), NU, kalla="apifootball")
    s = FF.las_bok(tmp_path)[0]
    assert s["status"] == "forlorade" and s["faktiskt"] == 3.0
    fd = pd.DataFrame([{k: v for k, v in r.items() if not k.startswith("rd_")}])          # football-data saknar räddningar
    FF.avgor(tmp_path, fd, NU)
    s = FF.las_bok(tmp_path)[0]
    assert s["status"] == "forlorade" and s["faktiskt"] == 3.0 and not s.get("omrattad") and s["kontrollerad"]


def test_raddningar_utan_kallans_rakning_raknas_ut(tmp_path):
    x = _bok(tmp_path)
    r = SR.rad(_match(None), x)
    FF.avgor(tmp_path, pd.DataFrame([r]), NU, kalla="apifootball")
    s = FF.las_bok(tmp_path)[0]
    assert s["status"] == "vann" and s["faktiskt"] == 4.0 and not s.get("raddn_raknade")


def test_en_match_utan_raknade_raddningar_bredvid_en_med():
    d = pd.DataFrame([dict(hy=0, hr=0, ay=0, ar=0, ast=3, ag=1, hst=5, hg=1, rd_h=float("nan"), rd_a=float("nan")),
                      dict(hy=0, hr=0, ay=0, ar=0, ast=3, ag=1, hst=5, hg=1, rd_h=1.0, rd_a=3.0)])
    u = A.las_statistik(d)
    assert u["rd_h"].tolist() == [2.0, 1.0] and u["rd_a"].tolist() == [4.0, 3.0]


# ---------------------------------------------------------------- kortets tal hör till samma räkning
def test_kvarliggande_tips_far_alla_tal_ur_samma_rakning(monkeypatch):
    from felodds import januari as JAN
    from felodds import tips as T
    from felodds.flagging import Bet
    monkeypatch.setattr(JAN, "PA", True)
    gam = dict(match="IPS - CHE", marknad="Kort", val="Över 4.5", odds=1.92, ev=0.192, p=0.621, p_unibet=0.4783, p_vagd=0.5507,
               lagsta_odds=1.85, linje=4.5, over=True, start="2026-12-30T20:15:00Z", senaste=[5.0] * 10, oddschans=1 / 1.92)
    b = Bet("IPS - CHE", "Kort", "Över 4.5", 1.90, 0.70, 0.03,
            meta=dict(traff=[15, 20], senaste_lag=dict(h=[5.0] * 10, a=[6.0] * 10), vantat=6.0, marknadslinje=4.5, utfallstyp="OT_OVER", familj="fb_kort_total",
                      p_unibet=0.4803, p_vagd=0.5902, start="2026-12-30T20:15:00Z"))
    kvar = T.behall_visade([gam], [T.rad(b)], [], [], NU)[0]
    assert (kvar[0]["p"], kvar[0]["p_vagd"], kvar[0]["lagsta_odds"]) == (0.621, 0.5507, 1.85)      # aldrig blandat
    x = T.uppdatera_underlag(kvar, [b])[0]
    assert (x["p"], x["p_unibet"], x["p_vagd"]) == (0.70, 0.4803, 0.5902) and x["odds"] == 1.92
    assert x["lagsta_odds"] == JAN.lagsta_odds(0.70, 0.5902) and abs(x["ev"] - (0.70 * 1.92 - 1)) < 1e-9
    # sjunker chansen stiger gränsen, så att kortet visar "Under gränsen" i stället för den gamla gränsen
    s = Bet("IPS - CHE", "Kort", "Över 4.5", 1.90, 0.52, 0.03, meta=dict(b.meta, p_vagd=0.50))
    assert T.uppdatera_underlag(kvar, [s])[0]["lagsta_odds"] > 1.92
