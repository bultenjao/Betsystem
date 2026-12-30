"""Spelarstatistik i hockeyns flik Lag (2026-12-15): hämtning, sammanställning, koppling till våra spel och sidan."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from felodds import spelarstats as SP
from felodds import lagsidor_webb as LW
from csshjalp import DATOR, MOBIL, css  # noqa: F401

NU = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def _ut(i, lag="EDM", pos="C", p=10):
    return dict(playerId=i, skaterFullName=f"Spelare {i}", teamAbbrevs=lag, positionCode=pos, gamesPlayed=30, goals=4,
                assists=p - 4, points=p, plusMinus=2, penaltyMinutes=6, ppPoints=3, ppGoals=1, shPoints=0,
                gameWinningGoals=1, shots=60, shootingPct=0.0667, timeOnIcePerGame=1100.4, faceoffWinPct=0.5)


def _falsk(antal_ut=350, antal_mv=40):
    anrop = []

    def hamta(url):
        q = parse_qs(urlsplit(url).query)
        vad, start, exp = urlsplit(url).path.split("/rest/en/")[1], int(q["start"][0]), q["cayenneExp"][0]
        anrop.append(vad)
        if vad == "goalie/summary":
            rader = [dict(playerId=9000 + i, goalieFullName=f"Målvakt {i}", teamAbbrevs="MIN", gamesPlayed=20,
                          gamesStarted=19, wins=10, losses=6, otLosses=3, savePct=0.91, goalsAgainstAverage=2.5,
                          shutouts=1, saves=500, shotsAgainst=550, goalsAgainst=50) for i in range(1, antal_mv + 1)]
        elif "isRookie" in exp:
            rader = [_ut(i) for i in range(1, 6)]
        elif vad == "skater/realtime":
            rader = [dict(playerId=i, hits=20, blockedShots=10, takeaways=5, giveaways=7) for i in range(1, antal_ut + 1)]
        else:
            rader = [_ut(i, lag="TOR,NYR" if i == 7 else "EDM") for i in range(1, antal_ut + 1)]
        return dict(total=len(rader), data=rader[start:start + SP.SIDA])
    return hamta, anrop


def test_hamtning_bladdrar_igenom_alla_sidor_och_sparar_kompakt(tmp_path):
    hamta, anrop = _falsk()
    assert SP.hamta(tmp_path, NU, hamta) is True
    d = json.loads((tmp_path / "data" / SP.FIL).read_text())
    assert d["sasong"] == "20262027" and len(d["ut"]) == 350 and len(d["mv"]) == 40
    assert anrop.count("skater/summary") == 4 + 1 and anrop.count("skater/realtime") == 4   # 100 per sida
    rad = next(dict(zip(d["ut_kol"], r)) for r in d["ut"] if r[0] == 7)
    assert rad["lag"] == "NYR" and rad["tackl"] == 20 and rad["istid"] == 1100 and rad["rookie"] == 0
    assert next(r for r in d["ut"] if r[0] == 3)[-1] == 1
    # högst var tredje timme
    assert SP.hamta(tmp_path, NU + timedelta(hours=1), hamta) is False
    assert SP.hamta(tmp_path, NU + timedelta(hours=4), hamta) is True


def test_halvt_svar_eller_fel_ersatter_aldrig_en_hel_fil(tmp_path):
    hamta, _ = _falsk()
    SP.hamta(tmp_path, NU, hamta)
    fore = (tmp_path / "data" / SP.FIL).read_text()
    halv, _ = _falsk(antal_ut=120)
    assert SP.hamta(tmp_path, NU + timedelta(hours=4), halv) is False

    def fel(url):
        raise OSError("nere")
    assert SP.hamta(tmp_path, NU + timedelta(hours=4), fel) is False
    assert (tmp_path / "data" / SP.FIL).read_text() == fore


def test_sidan_far_tomt_om_kolumnerna_inte_stammer(tmp_path):
    (tmp_path / SP.FIL).write_text(json.dumps(dict(tid="x", ut_kol=["id"], mv_kol=["id"], ut=[[1]], mv=[[2]])))
    assert SP.sida(tmp_path) == dict(ut=[], mv=[])


def test_spelbokens_namn_kopplas_till_nhl_spelare_bara_entydigt():
    lag = [[1, "J.J. Moser", "TBL"], [2, "Jake Guentzel", "TBL"], [3, "Brandon Hagel", "TBL"]]
    assert SP._koppla("Janis Jérôme Moser", lag) == 1
    assert SP._koppla("Jake Guentzel", lag) == 2
    tva = [[1, "Jack Hughes", "NJD"], [2, "Luke Hughes", "NJD"]]
    assert SP._koppla("Jack Hughes", tva) == 1
    assert SP._koppla("L. Hughes", tva) == 2
    lika = [[1, "Jack Hughes", "NJD"], [2, "Jake Hughes", "NJD"]]
    assert SP._koppla("J. Hughes", lika) is None           # samma efternamn och initial: ingen koppling
    assert SP._koppla("Okänd Spelare", lag) is None


def test_vara_spel_per_spelare(tmp_path):
    data = dict(ut=[[8482655, "J.J. Moser", "TBL"], [8, "Sidney Crosby", "PIT"]], mv=[])
    bok = dict(spel=[
        dict(tips=True, odds=1.34, status="vann", match="Tampa Bay Lightning - Pittsburgh Penguins",
             home="Tampa Bay Lightning", away="Pittsburgh Penguins", start="2026-12-12T20:30:00Z",
             familj="player_points", deltagare="Janis Jérôme Moser", utfallstyp="OT_NO", linje=1.0,
             val="Janis Jérôme Moser Spelare som gör minst 1 poäng - Inklusive förlängning Nej",
             marknad="Spelare som gör minst 1 poäng - Inklusive förlängning"),
        dict(tips=False, odds=2.0, status="oppen", home="Tampa Bay Lightning", away="Pittsburgh Penguins",
             familj="player_shots", deltagare="Sidney Crosby", start="2026-12-12T20:30:00Z"),      # inte visat tips
    ])
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps(bok))
    ut = SP.spel_per_spelare(tmp_path, data)
    assert list(ut) == ["8482655"] and ut["8482655"][0]["status"] == "vann"


def test_fliken_lag_har_vaxeln_lag_spelare_och_alla_listor():
    js = LW.LAG_JS
    for bit in ("data-lvy='spelare'", "Utespelare", "Backar", "Rookies", "Målvakter", "fetch('spelare.json'",
                "/player/${id}/game-log/", "data-ssort", "Visa fler", "Sök spelare"):
        assert bit in js, bit
    # dator: alla kolumner; mobil: grupper att välja mellan
    assert "--n:" in js and "--nm:" in js and css(".spr .c:not(.vis)", MOBIL, "display") == "none"
    for rub in ("'Istid'", "'Tackl'", "'Block'", "'PP-P'", "'Sk %'", "'Rädd %'", "'GAA'", "'Nollor'"):
        assert rub in js, rub


def test_molnet_hamtar_och_publicerar_spelarna():
    moln = (Path(__file__).resolve().parents[1] / "scripts" / "moln.py").read_text()
    assert "spelarstats.hamta(lage)" in moln and 'extra["spelare.json"]' in moln
    server = (Path(__file__).resolve().parents[1] / "felodds" / "server.py").read_text()
    assert '"/spelare.json"' in server and "self._inloggad(inst)" in server
