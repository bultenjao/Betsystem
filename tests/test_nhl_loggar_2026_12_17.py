"""MoneyPucks fil stod still efter 2026-12-03: matcher som saknas där hämtas ur NHL:s matchstatistik."""
import json

import pandas as pd

from felodds import nhl_loggar as NL
from felodds.skottmodell import skottmatcher


def _box(gid, datum, hemma="EDM", borta="DAL", state="OFF"):
    def sp(pid, sog, pts, toi="18:30"):
        return dict(playerId=pid, sog=sog, points=pts, assists=pts, goals=0, toi=toi)
    return dict(id=gid, gameDate=datum, season=20262027, gameState=state,
                homeTeam=dict(abbrev=hemma), awayTeam=dict(abbrev=borta),
                playerByGameStats=dict(homeTeam=dict(forwards=[sp(1, 4, 1), sp(2, 3, 0)], defense=[sp(3, 2, 0)]),
                                       awayTeam=dict(forwards=[sp(4, 5, 2), sp(5, 0, 0, "00:00")], defense=[])))


PBP = dict(rosterSpots=[dict(playerId=i, firstName=dict(default=f"F{i}"), lastName=dict(default=f"E{i}")) for i in range(1, 6)])


def _matcher():
    return [dict(id=2026020400, gameDate="2026-12-02", gameType=2, gameStateId=7),
            dict(id=2026020500, gameDate="2026-12-10", gameType=2, gameStateId=7),
            dict(id=2026020600, gameDate="2026-12-16", gameType=2, gameStateId=6),
            dict(id=2026020700, gameDate="2026-12-17", gameType=2, gameStateId=1)]


def test_rader_ur_match_har_samma_form_som_moneypuck():
    r = NL.rader_ur_match(_box(2026020500, "2026-12-10"), PBP)
    assert {x["namn"] for x in r} == {"F1 E1", "F2 E2", "F3 E3", "F4 E4"}     # spelare utan istid räknas inte
    edm = [x for x in r if x["team"] == "EDM"]
    assert sum(x["skott"] for x in edm) == 9 and all(x["opp"] == "DAL" for x in edm)
    assert [x["position"] for x in r if x["playerId"] == 3] == ["D"] and r[0]["season"] == 2026


def test_bara_saknade_och_fardiga_matcher_hamtas():
    s = NL.saknade_matcher(_matcher(), mp_ids={2026020400}, sparade=set(), idag="2026-12-17")
    assert [g["id"] for g in s] == [2026020500, 2026020600]


def test_hamta_sparar_och_hamtar_inte_om(tmp_path):
    (tmp_path / "nhl_games_20262027.json").write_text(json.dumps(_matcher()))
    anrop = []

    def h(url):
        anrop.append(url)
        gid = int(url.split("/")[-2])
        return PBP if url.endswith("play-by-play") else _box(gid, "2026-12-10")
    assert NL.hamta(tmp_path, "20262027", "2026-12-17", hamta=h, paus=0) == 3
    assert len(anrop) == 6
    assert NL.hamta(tmp_path, "20262027", "2026-12-17", hamta=h, paus=0) == 0 and len(anrop) == 6


def test_misslyckad_match_provas_igen(tmp_path):
    (tmp_path / "nhl_games_20262027.json").write_text(json.dumps(_matcher()[1:2]))

    def fel(url):
        raise TimeoutError
    assert NL.hamta(tmp_path, "20262027", "2026-12-17", hamta=fel, paus=0) == 0
    assert not NL.fil(tmp_path, "2026").exists()


def test_komplettera_ger_lagens_skott_efter_moneypucks_sista_dag(tmp_path):
    NL.fil(tmp_path, "2026").write_text(json.dumps(dict(matcher={
        "2026020500": NL._packa(NL.rader_ur_match(_box(2026020500, "2026-12-10"), PBP)),
        "2026020400": NL._packa(NL.rader_ur_match(_box(2026020400, "2026-12-02"), PBP))})))
    mp = pd.DataFrame([dict(playerId=1, namn="F1 E1", gameId=2026020400, season=2026, date=pd.Timestamp("2026-12-02"),
                            team="EDM", opp="DAL", position="F", toi=18.0, skott=7.0, poang=0.0, assist=0.0, mal=0.0)])
    logs = NL.komplettera(mp, tmp_path)
    assert logs[logs["gameId"] == 2026020400]["skott"].tolist() == [7.0]      # MoneyPuck går före vid samma match
    games = pd.DataFrame([dict(game_id=2026020500, date=pd.Timestamp("2026-12-10"), home="EDM", away="DAL")])
    s = skottmatcher(games, logs)
    assert s.iloc[0]["hsog"] == 9 and s.iloc[0]["asog"] == 5


def test_komplettera_utan_sparat_lamnar_loggarna(tmp_path):
    mp = pd.DataFrame([dict(playerId=1, gameId=1, skott=1.0)])
    assert NL.komplettera(mp, tmp_path) is mp


def test_flytt_till_grenen_data_skriver_inte_over_storre(tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import moln
    raw, data = tmp_path / "raw", tmp_path / "data"
    raw.mkdir()
    (raw / "nhl_loggar_2026.json").write_text('{"matcher":{"1":1,"2":2}}')
    moln.flytta_nhl_loggar(raw, data)
    assert (data / "nhl_loggar_2026.json").read_text() == '{"matcher":{"1":1,"2":2}}'
    (raw / "nhl_loggar_2026.json").write_text('{"matcher":{}}')
    moln.flytta_nhl_loggar(raw, data)
    assert (data / "nhl_loggar_2026.json").read_text() == '{"matcher":{"1":1,"2":2}}'


def test_status_visar_senaste_datum_utan_adresser(tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import moln
    raw = tmp_path / "raw"
    (raw / "moneypuck").mkdir(parents=True)
    (raw / "nhl_games_20262027.json").write_text(json.dumps(_matcher()))
    pd.DataFrame(dict(gameDate=[20261201, 20261203])).to_csv(raw / "moneypuck" / "skaters_2026.zip", index=False,
                                                              compression="zip")
    ut = tmp_path / "status.json"
    moln.nhl_status(raw, "20262027", "2026", dict(ok=True), ut)
    s = json.loads(ut.read_text())
    assert s["matcher_senaste"] == "2026-12-16" and s["moneypuck_utespelare"] == "20261203" and "http" not in ut.read_text()


def test_ett_fel_i_lagstatistiken_stoppar_inte_moneypuck(monkeypatch):
    import sys
    import urllib.error
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import hamta_nhl as H
    gjort = []

    def fel(*a):
        raise urllib.error.HTTPError("u", 400, "Bad", None, None)
    monkeypatch.setattr(H, "hamta_matcher", lambda *a: gjort.append("matcher"))
    monkeypatch.setattr(H, "hamta_lagstatistik", fel)
    monkeypatch.setattr(H, "hamta_malvakter", lambda *a: gjort.append("malvakter"))
    monkeypatch.setattr(H, "hamta_moneypuck", lambda *a: gjort.append("moneypuck"))
    monkeypatch.setattr(NL, "hamta", lambda *a: gjort.append("loggar"))
    H.main(["20262027", "--forny"])
    assert gjort == ["matcher", "malvakter", "moneypuck", "loggar"]
    assert H.STEG["lagstatistik"] == "HTTPError 400" and H.STEG["moneypuck"] == "ok"


def test_utan_matchlista_rapporteras_fel(monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import pytest
    import hamta_nhl as H

    def fel(*a):
        raise TimeoutError
    for f in ("hamta_lagstatistik", "hamta_malvakter", "hamta_moneypuck"):
        monkeypatch.setattr(H, f, lambda *a: None)
    monkeypatch.setattr(H, "hamta_matcher", fel)
    monkeypatch.setattr(NL, "hamta", lambda *a: None)
    with pytest.raises(RuntimeError):
        H.main(["20262027"])


def test_kvarliggande_tips_far_nya_brickor_men_behaller_oddset():
    from felodds import tips as T
    from felodds.flagging import Bet
    gam = dict(match="EDM - DAL", marknad="Skott EDM", val="Under 26.5", odds=1.74, ev=0.18, p=0.70, traff=8, matcher=10,
               senaste=[20.0] * 10, motst=[["TBL", "b", "2026-12-03"]] * 10)
    b = Bet("EDM - DAL", "Skott EDM", "Under 26.5", 1.80, 0.66, 0.03,
            meta=dict(traff=[5, 10], senaste=[30.0] * 10, motst=[["SEA", "h", "2026-12-16"]] * 10, vantat=24.1))
    x = T.uppdatera_underlag([gam], [b])[0]
    assert x["odds"] == 1.74 and x["p"] == 0.70 and x["ev"] == 0.18
    assert x["traff"] == 5 and x["senaste"][0] == 30.0 and x["motst"][0][2] == "2026-12-16" and x["vantat"] == 24.1
    assert T.uppdatera_underlag([gam], [])[0] is gam
