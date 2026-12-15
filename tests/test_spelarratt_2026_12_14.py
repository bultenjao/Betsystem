"""Spelarspel rättas direkt efter matchen mot NHL:s officiella statistik, och nattbevakningen startar rättningen
när en match med öppet spel blivit officiell (2026-12-14, användarens önskemål: 15–20 minuter efter matchen)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import nhl_snabb as NS  # noqa: E402
from felodds.spelbok import Spelbok  # noqa: E402
import rattning_vakt as RV  # noqa: E402

START = datetime(2026, 12, 14, 1, 0, tzinfo=timezone.utc)
GID = 2026020540


def score(state="OFF"):
    return dict(games=[dict(id=GID, gameType=2, gameState=state, gameDate="2026-12-13", startTimeUTC="2026-12-14T00:50:00Z",
                            season=20262027, gameOutcome=dict(lastPeriodType="REG"),
                            homeTeam=dict(abbrev="TBL", score=4, name=dict(default="Lightning")),
                            awayTeam=dict(abbrev="PIT", score=2, name=dict(default="Penguins")))])


def boxscore(state="OFF"):
    def sp(pid, namn, sog, g, a):
        return dict(playerId=pid, name=dict(default=namn), sog=sog, goals=g, assists=a, points=g + a)
    return dict(gameState=state, homeTeam=dict(abbrev="TBL", sog=30), awayTeam=dict(abbrev="PIT", sog=25),
                playerByGameStats=dict(
                    homeTeam=dict(forwards=[sp(1, "N. Kucherov", 4, 1, 2)], defense=[]),
                    awayTeam=dict(forwards=[sp(2, "S. Crosby", 2, 0, 0)], defense=[sp(3, "J. Moser", 1, 0, 0)])))


PBP = dict(rosterSpots=[dict(playerId=1, firstName=dict(default="Nikita"), lastName=dict(default="Kucherov")),
                        dict(playerId=2, firstName=dict(default="Sidney"), lastName=dict(default="Crosby")),
                        dict(playerId=3, firstName=dict(default="J.J."), lastName=dict(default="Moser"))])


def hamtare(state="OFF"):
    anrop = []

    def hamta(url):
        anrop.append(url)
        if "/score/" in url:
            return score(state) if url.endswith("2026-12-13") else dict(games=[])
        if url.endswith("/play-by-play"):
            return PBP
        return boxscore(state)
    return hamta, anrop


def bok(tmp_path, *spel):
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    sb = Spelbok(path=data / "spelbok_mojliga.json")
    for s in spel:
        sb.spel.append(dict(dict(insats=100.0, utfall=None, home="Tampa Bay Lightning", away="Pittsburgh Penguins",
                                 match="Tampa Bay Lightning - Pittsburgh Penguins", start="2026-12-14T01:00:00Z"), **s))
    sb.save()
    return data / "spelbok_mojliga.json"


SKOTT = dict(familj="player_shots", deltagare="Nikita Kucherov", val="Över 2.5", odds=1.7, linje=2.5, utfallstyp="OT_OVER")
MOSER = dict(familj="player_points", deltagare="Janis Jérôme Moser", val="Nej", odds=1.6, linje=1.0, utfallstyp="OT_NO")
OKAND = dict(familj="player_shots", deltagare="Okänd Spelare", val="Över 1.5", odds=1.8, linje=1.5, utfallstyp="OT_OVER")


def test_spelarspel_rattas_mot_nhl_nar_matchen_ar_officiell(tmp_path):
    p = bok(tmp_path, SKOTT, MOSER)
    hamta, anrop = hamtare()
    assert NS.uppdatera(tmp_path, START + timedelta(hours=2), hamta) == 0 and anrop == []      # för tidigt: inga anrop
    assert NS.uppdatera(tmp_path, START + timedelta(hours=2, minutes=40), hamta) == 2
    s1, s2 = Spelbok.load(p).spel
    assert s1["status"] == "vann" and "Nikita Kucherov: 4 skott" in s1["forklaring"] and s1["forklaring"].endswith("; NHL)")
    assert s2["status"] == "vann" and "Moser: 0 poang" in s2["forklaring"]


def test_inte_officiell_vantar(tmp_path):
    p = bok(tmp_path, SKOTT)
    hamta, _ = hamtare(state="FINAL")
    assert NS.uppdatera(tmp_path, START + timedelta(hours=2, minutes=40), hamta) == 0
    assert Spelbok.load(p).spel[0]["utfall"] is None


def test_okand_spelare_vantar_till_morgonanalysen(tmp_path):
    p = bok(tmp_path, OKAND, dict(SKOTT, ben=[SKOTT, dict(OKAND, start="2026-12-14T01:00:00Z", home="Tampa Bay Lightning",
                                                             away="Pittsburgh Penguins")]))
    hamta, _ = hamtare()
    assert NS.uppdatera(tmp_path, START + timedelta(hours=2, minutes=40), hamta) == 0      # aldrig "ogiltigt" här
    assert all(s["utfall"] is None for s in Spelbok.load(p).spel)


# --- nattbevakningen ---

def _bocker(*spel):
    return {"spelbok_mojliga.json": json.dumps({"spel": [dict(dict(utfall=None, home="Tampa Bay Lightning",
                                                                   away="Pittsburgh Penguins", start="2026-12-14T01:00:00Z"), **s)
                                                         for s in spel]})}


def _kolla(filer, state="OFF", now=START + timedelta(hours=2, minutes=40), korningar=()):
    startade = []
    nhl = lambda url: score(state) if url.endswith("2026-12-13") else dict(games=[])
    api = lambda metod, sokvag, token, **k: (200, json.dumps(dict(workflow_runs=list(korningar))))
    svar = RV.kolla("o/r", "t", now, hamta_fil_=lambda repo, namn, token: filer.get(namn), hamta_nhl=nhl, api=api,
                    starta_=lambda repo, token, wf, inputs: startade.append((wf, inputs)) or True)
    return svar, startade


def test_vakten_startar_rattningen_nar_matchen_ar_officiell():
    svar, startade = _kolla(_bocker(SKOTT))
    assert startade == [("dagens.yml", {"lage": "inkorg"})] and "startade" in svar


def test_vakten_startar_inte_i_onodan():
    assert _kolla(_bocker(SKOTT), state="FINAL")[1] == []                                  # inte officiell än
    assert _kolla(_bocker(dict(SKOTT, utfall=70.0)))[1] == []                                # redan rättat
    assert _kolla(_bocker(SKOTT), now=START + timedelta(hours=1))[1] == []                   # matchen pågår
    assert _kolla(_bocker(SKOTT), now=START + timedelta(hours=8))[1] == []                   # morgonanalysen tar över
    assert _kolla({})[1] == []
    pagar = [dict(status="in_progress", created_at="2026-12-14T03:00:00Z")]
    assert _kolla(_bocker(SKOTT), korningar=pagar)[1] == []                                  # vanliga körningen pågår
    nyss = [dict(status="completed", created_at=(START + timedelta(hours=2, minutes=30)).isoformat())]
    assert _kolla(_bocker(SKOTT), korningar=nyss)[1] == []


def test_arbetsflodet_finns_och_kor_pa_natten():
    yml = (ROOT / ".github/workflows/rattning.yml").read_text()
    assert "5,25,45 1-9 * * *" in yml and "actions: write" in yml and "scripts/rattning_vakt.py" in yml


def test_vakten_fangar_sena_matcher_och_startar_inte_om_och_om_igen():
    # Natten till 2026-12-15 gick GitHubs schema 1–2 timmar sent: en match som blev officiell kl. 07 svensk tid
    # ska fortfarande fångas när bevakningen kommer fram fem–sex timmar efter nedsläpp.
    sent = START + timedelta(hours=5, minutes=45)
    assert _kolla(_bocker(SKOTT), now=sent)[1] == [("dagens.yml", {"lage": "inkorg"})]
    # Har rättningen redan startats två gånger efter matchen och spelet ändå är öppet tar morgonanalysen över.
    gjorda = [dict(event="workflow_dispatch", status="completed",
                   created_at=(START + timedelta(hours=m / 60)).isoformat()) for m in (160, 200)]
    svar, startade = _kolla(_bocker(SKOTT), now=sent, korningar=gjorda)
    assert startade == [] and "morgonanalysen" in svar
    # Schemalagda körningar och körningar före matchens slut räknas inte som försök.
    andra = [dict(event="schedule", status="completed", created_at=(START + timedelta(hours=3)).isoformat()),
             dict(event="workflow_dispatch", status="completed", created_at=(START + timedelta(hours=1)).isoformat())]
    assert _kolla(_bocker(SKOTT), now=sent, korningar=andra)[1] == [("dagens.yml", {"lage": "inkorg"})]
