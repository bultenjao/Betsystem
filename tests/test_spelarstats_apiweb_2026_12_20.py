"""Spelarstatistiken hämtas lag för lag ur api-web när NHL:s statistik-API inte svarar (2026-12-20)."""
import gzip
import json
from datetime import datetime, timezone

from felodds import spelarstats as SP
from felodds.dfo_hamta import SLUG

NU = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def _klubb(url):
    if "/stats/rest/" in url:
        raise RuntimeError("Unsupported request (SEASON)")
    lag = url.split("/club-stats/")[1].split("/")[0]
    bas = 100 * list(SLUG).index(lag)
    ut = [dict(playerId=bas + i, firstName={"default": "F"}, lastName={"default": f"{lag}{i}"},
               positionCode="C" if i == 1 else "D", gamesPlayed=10, goals=2, assists=3, points=5, plusMinus=1,
               penaltyMinutes=4, powerPlayGoals=1, gameWinningGoals=0, shots=20, avgTimeOnIcePerGame=1000.0,
               faceoffWinPctg=0.5 if i == 1 else 0.0) for i in range(1, 13)]
    if lag == "TOR":      # spelare 5000 bytte från EDM till TOR
        ut.append(dict(ut[0], playerId=5000, gamesPlayed=5, goals=1, points=2, shots=10, avgTimeOnIcePerGame=800.0))
    if lag == "EDM":
        ut.append(dict(ut[0], playerId=5000, gamesPlayed=15, goals=3, points=6, shots=30, avgTimeOnIcePerGame=1200.0))
    mv = [dict(playerId=9000 + bas + i, firstName={"default": "M"}, lastName={"default": f"{lag}{i}"}, gamesPlayed=8,
               gamesStarted=8, wins=4, losses=3, overtimeLosses=1, shotsAgainst=200, saves=180, goalsAgainst=20,
               shutouts=1, timeOnIce=8 * 3600) for i in range(1, 3)]
    return dict(skaters=ut, goalies=mv)


def test_reserv_via_api_web_summerar_bytt_lag_och_raknar_pp_poang(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    (d / SP.FIL).write_text(json.dumps(dict(tid="2026-12-17T07:38+00:00", ut_kol=list(SP.UT_KOL), mv_kol=list(SP.MV_KOL),
                                            ut=[[5000] + [0] * (len(SP.UT_KOL) - 2) + [1]], mv=[])))
    match = dict(id=1, datum="2026-12-18", h=dict(id=10, ab="TOR"), a=dict(id=22, ab="EDM"),
                 trupp=[[5000, 10, "F", "TOR7", "C"]],
                 mal=[dict(p=1, pt="REG", sit="1451", lag=10, s=5000, a1=None, a2=None),     # PP-mål hemma
                      dict(p=2, pt="REG", sit="1541", lag=10, s=5000, a1=None, a2=None)])    # SH-mål hemma
    with gzip.open(d / "nhl_ppmal_20262027.jsonl.gz", "wt") as f:
        f.write(json.dumps(match) + "\n")
    assert SP.hamta(tmp_path, NU, _klubb) is True
    ut = json.loads((d / SP.FIL).read_text())
    assert ut["kalla"] == "api-web" and len(ut["mv"]) == 64
    r = next(dict(zip(ut["ut_kol"], x)) for x in ut["ut"] if x[0] == 5000)
    assert r["lag"] == "TOR" and r["m"] == 20 and r["mal"] == 4 and r["p"] == 8 and r["skott"] == 40
    assert r["istid"] == round((800 * 5 + 1200 * 15) / 20) and r["ppp"] == 1 and r["shp"] == 1 and r["rookie"] == 1
    assert r["tackl"] is None and r["block"] is None
    back = next(dict(zip(ut["ut_kol"], x)) for x in ut["ut"] if x[0] == 2)
    assert back["tekn"] is None and back["ppp"] == 0
    g = dict(zip(ut["mv_kol"], ut["mv"][0]))
    assert g["rpct"] == 0.9 and g["gaa"] == 2.5


def test_ingen_reservfil_om_api_web_ocksa_fallerar(tmp_path):
    def fel(url):
        raise RuntimeError("nere")
    assert SP.hamta(tmp_path, NU, fel) is False and not (tmp_path / "data" / SP.FIL).exists()
