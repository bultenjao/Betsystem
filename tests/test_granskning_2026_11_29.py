"""Rättningar efter granskningarna 2026-11-29 (säkerhet, robusthet och kvällens nya kod). Se docs/for-testperioden.md."""
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from felodds import fotbollsfiler as FF  # noqa: E402
from felodds import ingest, oddsapi  # noqa: E402
from test_fotbollsfiler import NU, historik, matchfil  # noqa: E402


def test_inget_sprak_om_sakra_spel_i_kod_eller_sidor():
    """Regeln i CLAUDE.md: inga garantier och inget språk om säkra spel eller säkrast."""
    forbjudet = re.compile(r"säkra spel|säkrast|garanter", re.I)
    traffar = []
    for f in [*ROOT.glob("felodds/*.py"), *ROOT.glob("scripts/*.py"), *ROOT.glob("felodds/webb/*")]:
        if f.is_file() and f.suffix in (".py", ".js", ".webmanifest", ".html"):
            for nr, rad in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if forbjudet.search(rad) and "inga garantier" not in rad.lower() and "inget språk" not in rad.lower():
                    traffar.append(f"{f.name}:{nr}: {rad.strip()[:80]}")
    assert traffar == []


def test_manchesterderbyt_forvaxlar_inte_lagen():
    """Lagnamn jämförs utan att ord stryks: bortalagets marknader får aldrig räknas som hemmalagets."""
    t = lambda namn: FF.tolka_marknad(dict(englishLabel=namn), "Manchester United", "Manchester City")
    assert t("Total Corners by Manchester City") == ("fb_hornor_lag", "hornor", "away")
    assert t("Total Corners by Manchester United") == ("fb_hornor_lag", "hornor", "home")
    assert t("Total Cards - Manchester") is None                       # tvetydigt namn granskas inte
    assert FF._lika("Atlético Madrid", "atletico  madrid") and not FF._lika("Sheffield United", "Sheffield Wednesday")
    assert FF.tolka_marknad(dict(englishLabel="Total Corners by X"), "X", "X") is None


def test_cupmatch_och_ombyggnad_lagger_inget_i_boken(tmp_path):
    h = historik()
    cup = matchfil(NU + timedelta(hours=6))
    cup["events"][0]["group"] = "Copa del Rey"
    f = tmp_path / "77.json"
    f.write_text(json.dumps(cup), encoding="utf-8")
    ut = FF.analysera(ROOT, tmp_path, [f], h, NU)
    assert ut["matcher"] == [] and FF.las_bok(tmp_path) == [] and "cupmatch" in ut["avvisade"][0]
    f.write_text(json.dumps(matchfil(NU + timedelta(hours=6))), encoding="utf-8")
    ut = FF.analysera(ROOT, tmp_path, [f], h, NU, lagg_i_bok=False)       # sidan byggs om: oddsen kan vara gamla
    assert ut["nya_i_boken"] == 0 and FF.las_bok(tmp_path) == [] and len(ut["felodds"]) + len(ut["mojliga"]) >= 1
    assert FF.analysera(ROOT, tmp_path, [f], h, NU)["nya_i_boken"] >= 1     # en riktig uppladdning lägger spelen


def test_en_match_ingar_i_hogst_en_oppen_kombo_over_flera_uppladdningar(tmp_path, monkeypatch):
    from felodds.flagging import Bet, Combo

    def ben(eid, match):
        return Bet(match, "m", "x", 1.55, 0.70, 0.05, meta=dict(event_id=eid, familj="fb_hornor_lag", marknadslinje=4.5,
                   sida="home", liga="E1", home=match, away="B", start="2026-12-02T18:00:00Z", utfallstyp="OT_OVER",
                   stat="hornor", traff=[8, 10]))
    a, b, c = ben(1, "A - X"), ben(2, "B - Y"), ben(3, "C - Z")
    monkeypatch.setattr(FF, "classify", lambda bets: dict(felodds=[], mojliga=[], bevakning=[], antal_granskade=0))
    monkeypatch.setattr(FF, "Modeller", lambda root, h: None)
    monkeypatch.setattr(FF, "tipskombos", lambda bets: [Combo((a, b))])
    FF.analysera(ROOT, tmp_path, [], pd.DataFrame(), NU)
    monkeypatch.setattr(FF, "tipskombos", lambda bets: [Combo((c, b)), Combo((b, a))])   # ny uppladdning, B är upptagen
    FF.analysera(ROOT, tmp_path, [], pd.DataFrame(), NU + timedelta(hours=1))
    kombos = [s for s in FF.las_bok(tmp_path) if s["niva"] == "kombo"]
    assert len(kombos) == 1 and {x["match"] for x in kombos[0]["ben"]} == {"A - X", "B - Y"}


def test_trasiga_erbjudanden_och_orimliga_odds_hoppas_over(tmp_path):
    fil = dict(events=[dict(id=1, homeName="A", awayName="B", start="2026-12-02T00:00:00Z")], betOffers=[
        dict(id=1, eventId=1, criterion=dict(label="Bra", englishLabel="Bra"), betOfferType=dict(id=2),
             outcomes=[dict(label="1", type="OT_ONE", odds=1850), dict(label="2", type="OT_TWO", odds=0),
                       dict(label="3", type="OT_X", odds=10 ** 9), dict(label="4", type="OT_Y", odds="text"),
                       dict(label="5", type="OT_Z", odds=1500, line=10 ** 9)]),
        dict(id=2, eventId=1, criterion="inte ett objekt", betOfferType=dict(id=2), outcomes=[dict(label="x", odds=2000)]),
        dict(id=3, eventId=1, criterion=dict(label="Utan utfall"), betOfferType=dict(id=2)),
        dict(id=4, eventId=1, criterion=dict(label="Utan typ"), outcomes=[dict(label="x", odds=2000)])])
    f = tmp_path / "f.json"
    f.write_text("﻿" + json.dumps(fil), encoding="utf-8")            # BOM ska inte stoppa inläsningen
    d = ingest.read_kambi(f)
    assert list(d["odds"]) == [1.85] and list(d["val_sv"]) == ["1"]


def test_snapshots_rensas_sa_att_filen_inte_vaxer_utan_grans(tmp_path):
    import inkorg
    nu = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    rader = pd.DataFrame(dict(event_id=[1, 2, 3], odds=[1.5, 1.6, 1.7],
                              hamtad=[(nu - timedelta(days=d)).isoformat(timespec="seconds") for d in (20, 11, 2)]))
    rader.to_csv(tmp_path / "odds_snapshots.csv", index=False)
    assert inkorg.rensa_snapshots(tmp_path, nu) == 2 and list(pd.read_csv(tmp_path / "odds_snapshots.csv")["event_id"]) == [3]
    assert inkorg.rensa_snapshots(tmp_path, nu) == 0 and inkorg.rensa_snapshots(tmp_path / "saknas", nu) == 0
    (tmp_path / "odds_snapshots.csv").write_text("trasig\x00fil", encoding="utf-8")
    assert inkorg.rensa_snapshots(tmp_path, nu) == 0                      # en trasig fil stoppar inte körningen


def _git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for k, v in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@t"), ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@t")):
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    remote, arbete = tmp_path / "remote.git", tmp_path / "arbete"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    _git(tmp_path, "clone", "-q", str(remote), str(arbete))
    (arbete / "inkorg").mkdir()
    for n in ("a.json", "b.json", "LÄS MIG.md"):
        (arbete / "inkorg" / n).write_text("{}", encoding="utf-8")
    _git(arbete, "add", "-A")
    _git(arbete, "commit", "-q", "-m", "start")
    _git(arbete, "push", "-q", "origin", "HEAD:main")
    return remote, arbete, tmp_path


def test_inkorgen_toms_aven_nar_main_har_rort_sig(repo):
    import moln
    remote, arbete, tmp = repo
    annan = tmp / "annan"                                     # användaren laddar upp en ny fil medan körningen pågår
    _git(tmp, "clone", "-q", str(remote), str(annan))
    (annan / "inkorg" / "ny.json").write_text("{}", encoding="utf-8")
    _git(annan, "add", "-A")
    _git(annan, "commit", "-q", "-m", "Add files via upload")
    _git(annan, "push", "-q", "origin", "HEAD:main")
    moln.tom_inkorg(arbete, dict(behandlade=[arbete / "inkorg" / "a.json", arbete / "inkorg" / "b.json"]))
    kvar = _git(remote, "ls-tree", "--name-only", "main", "inkorg/").splitlines()
    assert sorted(x.encode().decode("unicode_escape") if "\\" in x else x for x in kvar)[-1].endswith("ny.json")
    assert not any(x.endswith(("a.json", "b.json")) for x in kvar) and any("ny.json" in x for x in kvar)   # den nya filen ligger kvar


def test_sakerhetskopia_en_per_dygn_och_gamla_tas_bort(repo):
    import moln
    remote, arbete, _ = repo
    _git(arbete, "branch", "data")
    _git(arbete, "push", "-q", "origin", "data")
    _git(arbete, "push", "-q", "origin", "data:refs/heads/backup/2026-11-01")          # en gammal kopia
    nu = datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)
    moln.sakerhetskopia(arbete, nu)
    moln.sakerhetskopia(arbete, nu + timedelta(hours=3))                               # samma dygn: ingen ny kopia
    grenar = _git(remote, "branch", "--list", "backup/*").split()
    assert grenar == ["backup/2026-12-01"]
    assert _git(remote, "rev-parse", "backup/2026-12-01") == _git(remote, "rev-parse", "data")


def test_skadad_databas_sparas_inte(tmp_path):
    import sqlite3
    import moln
    (tmp_path / "data").mkdir()
    con = sqlite3.connect(tmp_path / "data" / "hel.db")
    con.execute("CREATE TABLE t (x)")
    con.commit()
    con.close()
    assert moln.databaser_hela(tmp_path)
    (tmp_path / "data" / "trasig.db").write_bytes(b"SQLite format 3\x00" + b"\xff" * 4000)
    assert not moln.databaser_hela(tmp_path)


def test_oddsklienten_ger_kontrollerat_fel_vid_tidsgrans_och_trasigt_svar(monkeypatch):
    import io
    import urllib.request

    def tidsgrans(req, timeout=0):
        raise TimeoutError("timed out")
    monkeypatch.setattr(urllib.request, "urlopen", tidsgrans)
    with pytest.raises(oddsapi.OddsApiFel) as fel:
        oddsapi._get("https://exempel.invalid/x", {}, "hemlig-nyckel-som-inte-far-synas")
    assert "hemlig-nyckel" not in str(fel.value)

    class Svar(io.BytesIO):
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: Svar(b"<html>inte json</html>"))
    with pytest.raises(oddsapi.OddsApiFel):
        oddsapi._get("https://exempel.invalid/x", {}, "hemlig-nyckel-som-inte-far-synas")


def test_notisamnet_maste_vara_langt():
    from felodds import fynd
    assert not fynd._giltigt_amne("kort-amne-123") and fynd._giltigt_amne("a" * 20) and not fynd._giltigt_amne("a" * 19 + "/")


def test_spelare_far_aldrig_en_liknande_namnes_data_fran_motstandarlaget():
    """Leo Carlsson (hemma) får inte Linus Karlssons (borta) sannolikheter: en exakt träff skrivs aldrig över."""
    from felodds.spelarlogg import match_names_tva_lag
    hemma, borta = ["Leo Carlsson", "Troy Terry"], ["Linus Karlsson", "Elias Pettersson"]
    ut = match_names_tva_lag(["Leo Carlsson", "Linus Karlsson", "Troy Terry", "Okänd Spelare"], hemma, borta)
    assert ut == {"Leo Carlsson": (0, "Leo Carlsson"), "Linus Karlsson": (1, "Linus Karlsson"), "Troy Terry": (0, "Troy Terry")}
    assert match_names_tva_lag(["L. Carlson"], hemma, borta) == {"L. Carlson": (0, "Leo Carlsson")}   # bara en rimlig kandidat
    assert match_names_tva_lag(["Josh Anderson"], ["Josh Anderson"], ["Jake Sanderson"]) == {"Josh Anderson": (0, "Josh Anderson")}
    assert match_names_tva_lag(["Sam Reinhart"], ["Sam Reinhart"], ["Sam Reinhart"]) == {}   # samma namn i båda lagen: tvetydigt


def simulera_december(uppladdning_per_dag=1, direkta_per_dag=5):
    """Kör en hel månad genom budgetvakterna (plan avsnitt 42). Returnerar per dag vad som fick köras."""
    from felodds import budget as B
    from felodds import fotboll as F
    kvar, dagar = B.KVOT, []
    for dag in range(1, 32):
        d = dict(analys=0, skanningar=0, fotboll=0, direkta=0, jamforelser=0)
        senaste = f"2026-12-{dag:02d}T05:00"
        steg = [("analys", 6, 30), ("fotboll", 8, 0), ("fotboll", 8, 1), ("fotboll", 8, 2)]
        steg += [("skanning", int(t[:2]), int(t[3:])) for t in sorted(B.SKANNINGAR) if int(t[:2]) >= 12]
        steg += [("uppdatering", 17, 0), ("fotboll", 17, 30), ("fotboll", 17, 31), ("jamforelse", 19, 0)]
        steg += [("direkt", 22, 30)] * direkta_per_dag
        steg += [("skanning", int(t[:2]), int(t[3:])) for t in sorted(B.SKANNINGAR) if int(t[:2]) < 12]
        for vad, h, m in steg:
            now = datetime(2026, 12, dag, h, m)
            if vad in ("analys", "uppdatering", "skanning"):
                if B.far_hamta(vad, kvar, senaste, now)[0]:
                    kvar -= 1
                    d["skanningar" if vad == "skanning" else "analys"] += 1
            elif vad == "fotboll":
                if F.far_hamta(kvar, now)[0]:
                    kvar -= 1
                    d["fotboll"] += 1
            elif vad == "jamforelse":
                if d["jamforelser"] < uppladdning_per_dag and B.direkt_tillatet(kvar, now, 3) >= 3:
                    kvar -= 3
                    d["jamforelser"] += 1
            elif B.direkt_tillatet(kvar, now, 1) >= 1:
                kvar -= 1
                d["direkta"] += 1
        dagar.append(d)
    return kvar, dagar


def test_budgeten_racker_hela_december_utan_shl_och_liiga():
    """Analys och uppdatering varje dag, minst sex skanningar och fotbollen hela månaden, och kvoten tar aldrig slut."""
    kvar, dagar = simulera_december()
    assert kvar >= 5
    assert all(d["analys"] == 2 for d in dagar)
    assert min(d["skanningar"] for d in dagar[:30]) >= 6 and dagar[30]["skanningar"] >= 4     # sista dagen går mot reserven
    assert all(d["skanningar"] == 8 for d in dagar[:19])                # hela provperioden: åtta skanningar per dag
    assert all(d["fotboll"] == 5 for d in dagar[:30]) and dagar[30]["fotboll"] >= 3
    extra = [d["direkta"] + 3 * d["jamforelser"] for d in dagar]
    assert 0 < sum(extra) <= 100       # det som blir över går till direkta 1X2 och jämförelsen mot Pinnacle
    assert sum(1 for x in extra[9:] if x) >= 5      # och det sprids över månaden i stället för att ta slut första veckan
    # en lugnare månad (fotbollen hämtar mindre): mer blir över till jämförelserna
    assert sum(d["jamforelser"] for d in simulera_december(direkta_per_dag=0)[1]) >= 5
