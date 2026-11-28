import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def test_sasong():
    import moln
    assert moln.sasong(datetime(2026, 11, 28)) == ("20262027", "2026")
    assert moln.sasong(datetime(2027, 3, 1)) == ("20262027", "2026")


def test_molnflode_sparar_och_aterstaller_lage(tmp_path, monkeypatch):
    import dagens
    import hamta_nhl
    import moln
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    repo = tmp_path / "repo"
    _git(tmp_path, "clone", "-q", str(remote), str(repo))
    (repo / "kod.py").write_text("x = 1\n")
    (repo / "felodds").mkdir()
    (repo / "felodds" / "server.py").write_text("# LOSENORD\n")
    _git(repo, "add", "kod.py", "felodds/server.py")
    _git(repo, "-c", "user.email=t@e", "-c", "user.name=T", "commit", "-q", "-m", "kod")
    _git(repo, "push", "-q", "origin", "HEAD:main")
    monkeypatch.setenv("ODDS_API_KEY", "test")
    monkeypatch.setattr(hamta_nhl, "main", lambda argv=None: None)
    monkeypatch.setattr(moln, "forfallet_lage", lambda lage, now: None)   # prövas i ett eget test
    korningar = []

    def fake_dagens(argv):
        ut = Path(argv[argv.index("--utdata") + 1])
        (ut / "data").mkdir(parents=True, exist_ok=True)
        (ut / "rapporter").mkdir(parents=True, exist_ok=True)
        f = ut / "data" / "spelbok.json"
        n = int(f.read_text()) if f.exists() else 0
        f.write_text(str(n + 1))                                        # läget växer för varje körning
        (ut / "rapporter" / "dashboard.html").write_text(f"<!DOCTYPE html>felodds {n + 1}")
        korningar.append(argv)
        return 0
    monkeypatch.setattr(dagens, "main", fake_dagens)
    lage = tmp_path / "lage1"
    assert moln.main(["analys"], root=repo, lage=lage) == 0
    assert "--om" in korningar[-1]                                  # morgonens analys ersätter nattens manuella
    assert _git(remote, "show", "dashboard:index.html") == "<!DOCTYPE html>felodds 1"
    assert _git(remote, "show", "data:data/spelbok.json") == "1"
    assert "LOSENORD" in _git(remote, "show", "dashboard:server.py")              # servern följer med till Render
    # ny körning i en helt ny kopia (som en ny GitHub Actions-körning): läget ska återställas
    repo2 = tmp_path / "repo2"
    _git(tmp_path, "clone", "-q", str(remote), str(repo2))
    assert moln.main(["stangning"], root=repo2, lage=tmp_path / "lage2") == 0
    assert _git(remote, "show", "data:data/spelbok.json") == "2"
    assert _git(remote, "rev-list", "--count", "data") == "1"                       # ingen historik på data-grenen
    assert "--skanning" in korningar[-1]
    assert moln.main(["uppdatering"], root=repo2, lage=tmp_path / "lage3") == 0
    assert "--om" in korningar[-1] and "--skanning" not in korningar[-1]
    assert _git(remote, "show", "dashboard:index.html").startswith("<!DOCTYPE html>felodds")


def test_molnflode_utan_nyckel(monkeypatch, tmp_path):
    import moln
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    assert moln.main(["analys"], root=tmp_path, lage=tmp_path / "l") == 1


def test_inkorg_sorterar_filer_och_visar_lankar(tmp_path):
    import json
    from datetime import datetime, timedelta, timezone
    import inkorg
    from felodds import dashboard
    ink, lage = tmp_path / "inkorg", tmp_path / "lage"
    ink.mkdir()
    start = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat().replace("+00:00", "Z")
    (ink / "oversikt.json").write_text(json.dumps({"events": [
        {"event": {"id": 111, "homeName": "Boston Bruins", "awayName": "Toronto Maple Leafs", "start": start}},
        {"event": {"id": 222, "name": "Stanley Cup 2027", "start": start}},                      # ingen match
        {"event": {"id": 333, "homeName": "A", "awayName": "B", "start": "2020-01-01T00:00:00Z"}}]}))  # gammal
    (ink / "match.txt").write_text(json.dumps({"betOffers": [], "events": [
        {"id": 111, "homeName": "Boston Bruins", "awayName": "Toronto Maple Leafs", "start": start}]}))
    (ink / "skrap.json").write_text("inte json")
    (ink / "LÄS MIG.md").write_text("x")
    res = inkorg.behandla(ink, lage)
    assert res["listor"] == 1 and len(res["matchfiler"]) == 1 and res["avvisade"] == ["skrap.json: gick inte att läsa"]
    assert len(res["behandlade"]) == 3                                              # LÄS MIG.md rörs inte
    m = json.loads((lage / "data" / "unibet_matcher.json").read_text())["matcher"]
    assert [x["id"] for x in m] == [111]
    assert inkorg.lag_i_filer(res["matchfiler"]) == {"Boston Bruins", "Toronto Maple Leafs"}
    (lage / "data" / "repo.txt").write_text("agare/repo")
    html = dashboard.build(ROOT, user_dir=lage)
    assert "Hela marknaden från Unibet" in html and "github.com/agare/repo/upload/main/inkorg" in html
    assert "analyserad" in html and "betoffer/event/111.json" not in html           # matchen är redan uppladdad
    (lage / "data" / "repo.txt").write_text("<script>")                             # ogiltigt namn ger ingen länk
    assert "<script>/upload" not in dashboard.build(ROOT, user_dir=lage)


def test_rollregeln():
    from felodds.dailyfaceoff import Uppstallning, offensiv_roll, rollregel
    u = Uppstallning()
    u.lag["BOS"] = dict(spelare={"A": dict(kedja="kedja 1", pp=None), "B": dict(kedja="kedja 4", pp="pp2"),
                                 "C": dict(kedja="kedja 3", pp=None), "D": dict(kedja="backpar 1", pp=None)})
    assert offensiv_roll(u, "BOS", "A") and offensiv_roll(u, "BOS", "B") and offensiv_roll(u, "BOS", "D")
    assert offensiv_roll(u, "BOS", "C") is False
    assert offensiv_roll(u, "BOS", "X") is None and offensiv_roll(u, "TOR", "A") is None
    assert rollregel("player_shots", "OT_UNDER", True) and rollregel("player_shots", "OT_OVER", False)
    assert rollregel("player_shots", "OT_UNDER", False) is None and rollregel("player_points", "OT_YES", True) is None
    assert rollregel("player_shots", "OT_OVER", None)                               # okänd roll: granskas inte
    assert rollregel("ml", "OT_ONE", None) is None                                  # lagspel berörs inte


def test_molnets_inkorg_tar_emot_oversikten_och_tommer_inkorgen(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timedelta, timezone
    import moln
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    repo = tmp_path / "repo"
    _git(tmp_path, "clone", "-q", str(remote), str(repo))
    _git(repo, "checkout", "-q", "-b", "main")
    (repo / "inkorg").mkdir()
    (repo / "inkorg" / "LÄS MIG.md").write_text("x")
    start = (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat().replace("+00:00", "Z")
    (repo / "inkorg" / "oversikt.json").write_text(json.dumps({"events": [
        {"event": {"id": 7, "homeName": "Boston Bruins", "awayName": "Toronto Maple Leafs", "start": start}}]}))
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.email=t@e", "-c", "user.name=T", "commit", "-q", "-m", "uppladdning")
    _git(repo, "push", "-q", "origin", "HEAD:main")
    for k, v in dict(GIT_AUTHOR_NAME="b", GIT_AUTHOR_EMAIL="b@e", GIT_COMMITTER_NAME="b", GIT_COMMITTER_EMAIL="b@e",
                     GITHUB_REPOSITORY="agare/repo").items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("ODDS_API_KEY", raising=False)                 # inkorgen behöver ingen nyckel
    assert moln.main(["inkorg"], root=repo, lage=tmp_path / "lage") == 0
    m = json.loads(_git(remote, "show", "data:data/unibet_matcher.json"))["matcher"]
    assert [x["id"] for x in m] == [7]
    html = _git(remote, "show", "dashboard:index.html")
    assert "betoffer/event/7.json" in html and "agare/repo/upload/main/inkorg" in html
    filer = _git(remote, "ls-tree", "-r", "--name-only", "main")
    assert "oversikt.json" not in filer and "inkorg/" in filer        # inkorgen tömd, LÄS MIG finns kvar


def test_forfallen_analys_kors_i_efterhand(tmp_path):
    import sqlite3
    from datetime import timezone
    import moln
    d = lambda h, m=0: datetime(2026, 11, 28, h, m, tzinfo=timezone.utc)
    lage = tmp_path / "lage"
    (lage / "data").mkdir(parents=True)
    assert moln.forfallet_lage(lage, d(5)) is None and moln.forfallet_lage(lage, d(7)) == "analys"
    con = sqlite3.connect(lage / "data" / "felodds.db")
    con.execute("CREATE TABLE hamtningar (id INTEGER PRIMARY KEY, hamtad TEXT, syfte TEXT)")
    con.execute("INSERT INTO hamtningar (hamtad, syfte) VALUES ('2026-11-28T06:41:00+00:00', 'analys')")
    con.execute("INSERT INTO hamtningar (hamtad, syfte) VALUES ('2026-11-28T16:00:00+00:00', 'skanning')")
    con.commit()
    assert moln.forfallet_lage(lage, d(16)) is None                    # morgonens analys är gjord
    assert moln.forfallet_lage(lage, d(18)) == "uppdatering"           # 17:00 trängdes undan: körs nu
    con.execute("INSERT INTO hamtningar (hamtad, syfte) VALUES ('2026-11-28T17:20:00+00:00', 'analys')")
    con.commit()
    assert moln.forfallet_lage(lage, d(21)) is None


def test_inkorgen_avvisar_startade_matcher_liveodds_och_trasiga_filer(tmp_path):
    import json
    from datetime import timedelta, timezone
    import inkorg
    nu = datetime(2026, 11, 28, 18, 0, tzinfo=timezone.utc)
    def fil(namn, **e):
        bas = dict(id=5, homeName="Boston Bruins", awayName="Toronto Maple Leafs",
                   start=(nu + timedelta(hours=3)).isoformat(), state="NOT_STARTED")
        bas.update(e)
        p = tmp_path / namn
        p.write_text(json.dumps({"betOffers": [{"eventId": 5, "criterion": {"label": "x"}}], "events": [bas]}))
        return p
    assert inkorg.las(fil("ok.json"), nu)[0] == "match"
    assert inkorg.las(fil("live.json", state="STARTED"), nu)[0] == "startad"
    assert inkorg.las(fil("sen.json", start=(nu - timedelta(hours=1)).isoformat()), nu)[0] == "startad"
    assert inkorg.las(fil("shl.json", homeName="Frölunda", awayName="Luleå"), nu)[0] == "ej_nhl"
    assert inkorg.las(fil("id.json", id="abc"), nu)[0] == "okand"
    assert inkorg.las(fil("naiv.json", start="2026-11-28T21:00:00"), nu)[0] == "match"        # utan tidszon = UTC
    (tmp_path / "bom.json").write_text("\ufeff" + (tmp_path / "ok.json").read_text())
    assert inkorg.las(tmp_path / "bom.json", nu)[0] == "match"
    (tmp_path / "trasig.json").write_text(json.dumps({"betOffers": [{"x": 1}], "events": ["text"]}))
    assert inkorg.las(tmp_path / "trasig.json", nu)[0] == "okand"
    assert inkorg.speldag(datetime(2026, 11, 29, 2, 0, tzinfo=timezone.utc)) == "2026-11-28"   # natten hör till kvällen


def test_flaggor_registreras_en_gang_och_nej_ar_under(tmp_path):
    import pandas as pd
    from felodds.clv import register_flags
    from felodds.dailyfaceoff import rollregel
    rad = dict(event_id=1, offer_id=77, match="A - B", marknad="m", val="Över 2.5", deltagare="X", linje=2.5,
               utfallstyp="OT_OVER", odds=2.0, p=0.55, se=0.03, ev=0.1, niva="felodds", start="2026-11-29T00:00:00Z",
               familj="player_shots", marknadslinje=2.5)
    f = tmp_path / "flaggor.csv"
    register_flags(f, [rad])
    register_flags(f, [rad, {**rad, "offer_id": 78}])
    assert len(pd.read_csv(f)) == 2
    assert rollregel("player_goal", "OT_NO", True) and rollregel("player_goal", "OT_NO", False) is None


def test_eftersyn_gor_inget_om_allt_ar_gjort_men_tar_ifatt_en_missad_analys(tmp_path, monkeypatch):
    import dagens
    import hamta_nhl
    import moln
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    repo = tmp_path / "repo"
    _git(tmp_path, "clone", "-q", str(remote), str(repo))
    (repo / "kod.py").write_text("x = 1\n")
    _git(repo, "add", "kod.py")
    _git(repo, "-c", "user.email=t@e", "-c", "user.name=T", "commit", "-q", "-m", "kod")
    _git(repo, "push", "-q", "origin", "HEAD:main")
    monkeypatch.setenv("ODDS_API_KEY", "test")
    monkeypatch.setattr(hamta_nhl, "main", lambda argv=None: None)
    korningar = []

    def fake_dagens(argv):
        ut = Path(argv[argv.index("--utdata") + 1])
        (ut / "rapporter").mkdir(parents=True, exist_ok=True)
        (ut / "rapporter" / "dashboard.html").write_text("<!DOCTYPE html>x")
        korningar.append(argv)
        return 0
    monkeypatch.setattr(dagens, "main", fake_dagens)
    monkeypatch.setattr(moln, "forfallet_lage", lambda lage, now: None)
    assert moln.main(["eftersyn"], root=repo, lage=tmp_path / "l1") == 0
    assert korningar == [] and "dashboard" not in _git(remote, "branch", "--list")      # inget hämtat, inget publicerat
    monkeypatch.setattr(moln, "forfallet_lage", lambda lage, now: "analys")
    assert moln.main(["eftersyn"], root=repo, lage=tmp_path / "l2") == 0
    assert len(korningar) == 1 and "--om" in korningar[0] and "--skanning" not in korningar[0]
    assert _git(remote, "show", "dashboard:index.html").startswith("<!DOCTYPE html>")


def test_push_till_kor_filen_startar_valt_lage(tmp_path):
    import moln
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    g = lambda *a: _git(repo, "-c", "user.email=t@e", "-c", "user.name=T", *a)
    (repo / "kor").mkdir()
    (repo / "kor" / "lage.txt").write_text("eftersyn\n")
    (repo / "annat.txt").write_text("1")
    g("add", "-A"); g("commit", "-q", "-m", "start")
    (repo / "annat.txt").write_text("2")
    g("add", "-A"); g("commit", "-q", "-m", "annat")
    assert moln.lage_fran_push(repo) == "inkorg"                       # kor-filen rördes inte: pushen gäller inkorgen
    (repo / "kor" / "lage.txt").write_text("fotboll 2026-11-28T12:30Z\n")
    g("add", "-A"); g("commit", "-q", "-m", "kör fotboll")
    assert moln.lage_fran_push(repo) == "fotboll"
    (repo / "kor" / "lage.txt").write_text("rm -rf / \n")
    g("add", "-A"); g("commit", "-q", "-m", "ogiltigt")
    assert moln.lage_fran_push(repo) == "inkorg"                       # okänt ord körs aldrig
