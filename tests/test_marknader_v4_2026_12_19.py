"""Nya marknader med gratis historik (plan avsnitt 64, varianterna 143–149): fotbollens målvaktsräddningar och
spelarens PP-poäng i NHL är godkända mot basnivån; fouls (Opta räknar fler än football-data) och lagens PP-mål är det inte."""
import gzip
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import antalsmodell as A  # noqa: E402
from felodds import avgorande as AV  # noqa: E402
from felodds import flagging as F  # noqa: E402
from felodds import fotbollsfiler as FF  # noqa: E402
from felodds import ppmodell as PP  # noqa: E402
from felodds.ingest import classify_market  # noqa: E402
from felodds.live import GameInput, evaluate_game  # noqa: E402


def test_raddningar_tolkas_och_fouls_godkanns_aldrig():
    t = lambda namn: FF.tolka_marknad(dict(englishLabel=namn, lifetime="FULL_TIME"), "Leeds", "Hull")
    assert t("Goalkeeper Saves") == ("fb_raddn_total", "raddn", None)
    assert t("Goalkeeper Saves - Hull") == ("fb_raddn_lag", "raddn", "away")
    assert t("Total Fouls Conceded by Leeds") is None and t("Total Fouls conceded (Settled using Opta data)") is None
    v4 = json.loads((ROOT / "data" / "fotboll_antal_v4.json").read_text())
    alla = {tuple(x) for g in v4["godkanda"].values() for x in g}
    assert alla and all(f.startswith("fb_raddn") for f, _ in alla)
    for fam, linje in [*F.VALIDATED_FOTBOLL, *F.VALIDATED_FOTBOLL_EXTRA]:
        assert "fouls" not in fam
    assert ("fb_raddn_lag", 2.5) in F.VALIDATED_FOTBOLL


def test_raddningar_raknas_ur_skott_pa_mal_minus_mal():
    d = pd.DataFrame(dict(hst=[5.0], ast=[4.0], hg=[2.0], ag=[1.0], hy=[1.0], ay=[2.0], hr=[0.0], ar=[0.0]))
    s = A.las_statistik(d)
    assert (s["rd_h"].iloc[0], s["rd_a"].iloc[0]) == (3.0, 3.0)      # hemmamålvakten räddar bortalagets skott


def test_ar_pp():
    # situationCode: bortamålvakt, bortautespelare, hemmautespelare, hemmamålvakt
    assert PP.ar_pp("1451", True) and not PP.ar_pp("1451", False)
    assert not PP.ar_pp("1551", True)                       # fem mot fem
    assert not PP.ar_pp("0651", False)                      # tom kasse: bortalaget sex mot fem är inget powerplay
    assert PP.ar_pp("0631", False)                          # två fler även med tom kasse


def _match(gid, datum, mal):
    return dict(id=gid, datum=datum, h=dict(id=1, ab="EDM"), a=dict(id=2, ab="DAL"), mal=mal,
                trupp=[[97, 1, "Connor", "McDavid", "C"], [91, 2, "Tyler", "Seguin", "C"], [30, 1, "G", "G", "G"]])


def test_lage_och_ppp_per_spelare():
    pp_mal = dict(pt="REG", sit="1451", lag=1, s=97, a1=None, a2=None)
    jamnt = dict(pt="REG", sit="1551", lag=2, s=91, a1=None, a2=None)
    m = [_match(1, "2026-12-01", [pp_mal, jamnt]), _match(2, "2026-12-03", []), _match(3, "2026-12-05", [pp_mal])]
    assert PP.ppp_per_spelare(m[0]) == {97: 1}
    L = PP.Lage(m, 40, 5, fore="2026-12-05")                # bara matcher före dagen räknas
    assert [v for _, v, _ in L.senaste[97]] == [0, 1] and L.senaste[97][0][2] == "DAL"
    assert L.p(97) > L.p(91) and L.p(30) is None            # målvakter ingår inte


def test_hamtning_borjar_fran_startfilen_och_hamtar_bara_nya(tmp_path, monkeypatch):
    fast = tmp_path / "fast"
    fast.mkdir()
    with gzip.open(fast / "20262027.jsonl.gz", "wt") as f:
        f.write(json.dumps(_match(2026020001, "2026-10-08", [])) + "\n")
    monkeypatch.setattr(PP, "FAST_MAPP", fast)
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "nhl_games_20262027.json").write_text(json.dumps([
        dict(id=2026020001, gameType=2, gameStateId=7, gameDate="2026-10-08"),
        dict(id=2026020002, gameType=2, gameStateId=7, gameDate="2026-10-09"),
        dict(id=2026020003, gameType=2, gameStateId=1, gameDate="2026-12-30")]))
    anrop = []

    def hamta(url):
        anrop.append(url)
        return dict(gameState="OFF", id=2026020002, gameDate="2026-10-09", homeTeam=dict(id=1, abbrev="EDM"),
                    awayTeam=dict(id=2, abbrev="DAL"), plays=[], rosterSpots=[])
    assert PP.hamta(raw, "20262027", "2026-12-19", hamta, paus=0) == 1
    assert len(anrop) == 1 and "2026020002" in anrop[0]
    assert {g["id"] for g in PP._las_fil(PP.raw_fil(raw, "20262027"))} == {2026020001, 2026020002}
    assert PP.hamta(raw, "20262027", "2026-12-19", hamta, paus=0) == 0 and len(anrop) == 1


def _offers(event_id="999999999"):
    rad = lambda val, typ, odds: dict(offer_id=1, utfallstyp=typ, deltagare="Connor McDavid", linje=1.0, event_id=event_id,
                                      start="2026-12-20T02:00:00Z", odds=odds, val=val, val_sv="Ja" if val == "Yes" else "Nej",
                                      kriterium_en="Player To score at least 1 Power Play Points -  Including Overtime",
                                      kriterium="Spelare som gör Åtminstone 1 poäng i numerärt överläge")
    return pd.DataFrame([rad("Yes", "OT_YES", 2.6), rad("No", "OT_NO", 1.45)])


def test_pp_poang_granskas_som_godkand_marknad():
    assert classify_market("Player To score at least 1 Power Play Points -  Including Overtime")[0] == PP.FAMILJ
    assert (PP.FAMILJ, 0.5) in F.VALIDATED_PP
    pin = dict(p=0.45, lam=0.6, version="v4", senaste=[1, 0, 1, 1, 0, 1, 0, 1, 1, 0], motst=[])
    g = GameInput("Edmonton Oilers", "Dallas Stars", 3.2, 2.8, players={"Connor McDavid": ({"pppoang": pin}, "PP1")})
    ja, nej = evaluate_game(g, _offers())
    assert round(ja.p, 2) == 0.45 and round(nej.p, 2) == 0.55
    assert ja.meta["traff"] == [6, 10] and nej.meta["traff"] == [4, 10] and ja.meta["modellversion"] == "v4"
    assert F.is_validated(ja.meta) and ja.val == "Connor McDavid minst 1 PP-poäng Ja"


def test_pp_poang_bara_for_nya_matcher(monkeypatch):
    from felodds import kalibrering as K
    monkeypatch.setattr(K, "GAMLA_V3", frozenset({"123"}))
    pin = dict(p=0.45, lam=0.6, senaste=[], motst=[])
    g = GameInput("Edmonton Oilers", "Dallas Stars", 3.2, 2.8, players={"Connor McDavid": ({"pppoang": pin}, "PP1")})
    assert evaluate_game(g, _offers("123")) == []


def test_pp_poang_rattas_bara_mot_nhl():
    res = pd.DataFrame([dict(home="EDM", away="DAL", date="2026-12-19", game_id=7, hg=3, ag=2, hg_reg=3, ag_reg=2,
                             outcome="REG", home_win=True)])
    spel = dict(familj=PP.FAMILJ, home="Edmonton Oilers", away="Dallas Stars", start="2026-12-20T02:00:00Z",
                deltagare="Connor McDavid", utfallstyp="OT_NO", val="No", linje=1.0, marknadslinje=0.5)
    mp = pd.DataFrame([dict(gameId=7, namn="Connor McDavid", skott=3.0, poang=1.0, assist=1.0, mal=0.0)])
    assert AV.settle(spel, res, mp)[0] is None                               # MoneyPuck har inga PP-poäng: vänta
    nhl = mp.assign(ppp=[1.0])
    st, why = AV.settle(spel, res, nhl)
    assert st == AV.FORLORADE and "1 PP-poäng" in why
    assert AV.settle(dict(spel, utfallstyp="OT_YES", val="Yes"), res, nhl)[0] == AV.VANN
