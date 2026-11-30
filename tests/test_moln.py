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


def test_unibetfil_mot_pinnacle_vinnare_totalmal_och_handikapp(tmp_path):
    import json
    import pandas as pd
    from felodds import dagens as D
    from felodds import oddsapi
    from felodds import unibetjamforelse as U
    fil = tmp_path / "match.json"
    start = "2026-12-01T00:00:00Z"
    def erbjudande(oid, etikett, utfall):
        return dict(id=oid, eventId=9, criterion=dict(label=etikett, englishLabel=etikett), betOfferType=dict(id=1),
                    outcomes=[dict(label=l, englishLabel=l, type=t, odds=int(o * 1000), status="OPEN",
                                   **({"line": int(li * 1000)} if li is not None else {}),
                                   **({"participant": p} if p else {})) for l, t, o, li, p in utfall])
    wsh, fla = "Washington Capitals", "Florida Panthers"
    fil.write_text(json.dumps({"events": [dict(id=9, homeName=wsh, awayName=fla, start=start, state="NOT_STARTED")], "betOffers": [
        erbjudande(1, "Moneyline - Including Overtime and penalty shootout", [(wsh, "OT_ONE", 2.40, None, wsh), (fla, "OT_TWO", 1.62, None, fla)]),
        erbjudande(2, "Total Goals - Including Overtime and Penalty Shootout", [("Over", "OT_OVER", 2.25, 6.5, None), ("Under", "OT_UNDER", 1.66, 6.5, None),
                                                                              ("Over", "OT_OVER", 1.60, 5.5, None), ("Under", "OT_UNDER", 2.35, 5.5, None)]),
        erbjudande(3, "Puck Line - Including Overtime and Penalty Shootout", [(wsh, "OT_ONE", 1.55, 1.5, wsh), (fla, "OT_TWO", 2.45, -1.5, fla),
                                                                            (wsh, "OT_ONE", 3.90, -1.5, wsh), (fla, "OT_TWO", 1.25, 1.5, fla)])]}))
    def bok(marknader):
        return dict(key="pinnacle", title="p", last_update=start, markets=marknader)
    api = [dict(id="e9", commence_time=start, home_team=wsh, away_team=fla, bookmakers=[bok([
        dict(key="h2h", outcomes=[dict(name=wsh, price=2.30), dict(name=fla, price=1.68)]),
        dict(key="totals", outcomes=[dict(name="Over", price=1.95, point=6.5), dict(name="Under", price=1.93, point=6.5)]),
        dict(key="spreads", outcomes=[dict(name=wsh, price=1.57, point=1.5), dict(name=fla, price=2.50, point=-1.5)])])])]
    rows = oddsapi.to_rows(api, "2026-11-30T23:30:00+00:00")
    modell = {"e9": {"ml": {wsh: 0.44, fla: 0.56}}}
    c = U.jamfor([fil], rows, modell, "2026-11-30T23:30:00+00:00")
    assert set(c["market"]) == {"h2h", "totals", "spreads"} and len(c) == 6       # bara linjer som finns hos båda
    over = c[(c.market == "totals") & (c.outcome == "Over")].iloc[0]
    assert over.point == 6.5 and over.price == 2.25 and over.ev > 0.10 and over.godkand   # 2,25 mot rättvist ca 1,98
    assert "Över 6.5 mål" in over.val
    sp = c[c.market == "spreads"]
    assert set(sp["outcome"]) == {f"{wsh} +1.5", f"{fla} -1.5"} and not sp["godkand"].any()
    assert not c[c.market == "h2h"]["godkand"].any()                             # 2,40 mot 2,30: under +3 % efter marginal
    assert U.jamfor([fil], rows.assign(home="Boston Bruins"), modell, "x").empty   # matchen finns inte hos Pinnacle
    assert D.FAMILJ.get("spreads") is None and "spreads" in D.UTAN_MODELLKONTROLL


def test_tat_skanning_anvander_bara_overskottet():
    """Plan avsnitt 26: bara överskottet, bara i fönstret, och i en takt som räcker månaden ut."""
    from datetime import datetime, timezone
    from felodds import budget as B
    nu = datetime(2026, 11, 28, 14, 30, tzinfo=timezone.utc)
    assert B.overskott(477, nu) == 477 - 10 - 16 * 3
    assert B.fonsterminuter_kvar(nu) == (9 * 60 + 30) + 4 * 60 + 12 * 60 + 4 * 60 + 12 * 60   # lör, sön och mån till midnatt
    ok, _ = B.tat_tillaten(477, "2026-11-28T13:40:00+00:00", nu)
    assert ok
    assert not B.tat_tillaten(477, "2026-11-28T14:20:00+00:00", nu)[0]                 # för tätt inpå förra hämtningen
    assert not B.tat_tillaten(100, "2026-11-28T13:00:00+00:00", nu)[0]                 # 100 kvar: allt behövs till det planerade
    assert not B.tat_tillaten(None, None, nu)[0] and not B.tat_tillaten(477, "2026-10-31T23:00:00+00:00", nu)[0]   # okänd kvot
    assert not B.tat_tillaten(477, "2026-11-28T03:00:00+00:00", nu.replace(hour=8))[0]   # utanför fönstret
    assert not B.tat_tillaten(500, "2026-12-01T00:10:00+00:00", datetime(2026, 12, 1, 13, 0, tzinfo=timezone.utc))[0]   # månadens början
    # litet överskott ger gles takt: 20 över och 2 490 minuter kvar -> en runda var 498:e minut
    assert not B.tat_tillaten(120, "2026-11-28T12:30:00+00:00", nu)[0]
    assert B.tat_tillaten(120, "2026-11-28T04:00:00+00:00", nu)[0]


def test_tat_lage_kor_alla_sporter_eller_ingenting(tmp_path, monkeypatch):
    import dagens
    import fotboll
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
    monkeypatch.setattr(moln, "forfallet_lage", lambda lage, now: None)
    hockey, fot = [], []

    def fake_dagens(argv):
        ut = Path(argv[argv.index("--utdata") + 1])
        (ut / "rapporter").mkdir(parents=True, exist_ok=True)
        (ut / "rapporter" / "dashboard.html").write_text("<!DOCTYPE html>x")
        hockey.append(argv)
        return 0
    monkeypatch.setattr(dagens, "main", fake_dagens)
    monkeypatch.setattr(fotboll, "main", lambda argv: fot.append(argv) or 0)
    monkeypatch.setattr(moln, "tat_runda", lambda lage, now: (False, False))
    monkeypatch.setattr(moln, "missat_ordinarie", lambda lage, now: None)   # annars beror testet på klockan (har eget test)
    assert moln.main(["tat"], root=repo, lage=tmp_path / "l1") == 0
    assert hockey == [] and fot == [] and "dashboard" not in _git(remote, "branch", "--list")   # inget överskott: inga anrop
    monkeypatch.setattr(moln, "tat_runda", lambda lage, now: (True, True))
    assert moln.main(["tat"], root=repo, lage=tmp_path / "l2") == 0
    assert len(hockey) == 1 and "--skanning" in hockey[0] and "--om" not in hockey[0]              # aldrig nya spel
    assert [a[-1] for a in fot] == ["--skanning"] and all("--horisont" in a for a in fot)      # SHL och Liiga är borttagna
    assert _git(remote, "show", "dashboard:index.html").startswith("<!DOCTYPE html>")
    hockey.clear(), fot.clear()
    monkeypatch.setattr(moln, "tat_runda", lambda lage, now: (True, False))            # NHL har ingen match snart
    assert moln.main(["tat"], root=repo, lage=tmp_path / "l3") == 0
    assert hockey == [] and len(fot) == 1


def test_granskningens_rattningar_2026_11_29(tmp_path, monkeypatch):
    """Tredje oberoende granskningen: undanträngda körningar, Just nu per databas, notiser och stoppade spel."""
    import os
    import sqlite3
    from datetime import datetime, timezone
    import numpy as np
    import pandas as pd
    import moln
    from felodds import budget, dashboard, fynd
    from felodds import dagens as D
    from felodds import databas as DB
    # 1. en ordinarie körning som trängts undan av en tät körning upptäcks och körs
    data = tmp_path / "lage" / "data"
    data.mkdir(parents=True)
    def hamtning(db, tid):
        con = sqlite3.connect(data / db)
        con.execute("CREATE TABLE IF NOT EXISTS hamtningar (id INTEGER PRIMARY KEY, hamtad TEXT)")
        con.execute("INSERT INTO hamtningar (hamtad) VALUES (?)", (tid,))
        con.commit()
        con.close()
    hamtning("felodds.db", "2026-11-29T23:00:10+00:00")
    hamtning("hockeyligor.db", "2026-11-29T16:31:00+00:00")
    hamtning("fotboll.db", "2026-11-29T17:31:00+00:00")
    nu = lambda h, m: datetime(2026, 11, 29, h, m, tzinfo=timezone.utc)
    assert moln.missat_ordinarie(tmp_path / "lage", nu(23, 47)) == "skanning"          # 23:45 har inte gått: senaste 23:00
    hamtning("felodds.db", "2026-11-29T23:45:30+00:00")
    assert moln.missat_ordinarie(tmp_path / "lage", nu(23, 47)) is None                # nu har den gått
    assert moln.missat_ordinarie(tmp_path / "lage", nu(17, 47)) is None                # fotbollsskanningen 17:30 gjordes 17:31
    assert moln.missat_ordinarie(tmp_path / "tomt", nu(12, 47)) is None                # SHL och Liiga körs inte längre
    assert moln.missat_ordinarie(tmp_path / "tomt", nu(17, 47)) == "fotbollsskanning"  # inget hämtat alls sedan 17:30
    assert moln.missat_ordinarie(tmp_path / "lage", nu(14, 27)) is None                # ingen ordinarie tid inom 40 minuter
    # 2. spärren för en tät runda räknar med rundans högsta kostnad
    sen = datetime(2026, 11, 30, 14, 0, tzinfo=timezone.utc)
    assert budget.overskott(37, sen) == 11 and not budget.tat_tillaten(37, "2026-11-30T10:00:00+00:00", sen)[0]
    assert budget.tat_tillaten(52, "2026-11-30T10:00:00+00:00", sen)[0]
    # 3. Just nu räknas per databas: en senare hämtning i en annan liga döljer inte fyndet
    start = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(hours=5)).isoformat()
    rad = lambda tid, eid, godk: dict(hamtad=tid, syfte="skanning", event_id=eid, match="A - B", start=start, market="h2h",
                                      outcome="A", val="A vinner", bolag="unibet_se", odds=1.9, p_fair=0.56, ev=0.064,
                                      godkand=godk, mojlig=1, harledd=0, n_ref=3)
    nhl = pd.DataFrame([rad("2026-11-29T16:00:00+00:00", "n1", 1)])
    shl = pd.DataFrame([rad("2026-11-29T16:30:00+00:00", "s1", 0)]).assign(mojlig=0)
    html = dashboard._just_nu_html(nhl, shl)
    assert "Just nu" in html and "A vinner" in html and dashboard._just_nu_html(shl) == ""
    assert fynd.just_nu(pd.concat([nhl, shl])).empty                                   # det gamla sättet tappade fyndet
    # 4. en notis som inte gick fram bokförs inte; utan ämne bokförs allt
    con = DB.connect(tmp_path / "n.db")
    comp = pd.DataFrame([dict(event_id="e1", market="h2h", outcome="A", match="A - B", val="A vinner", price=1.9, bookmaker="unibet_se",
                              ev=0.06, godkand=True, mojlig=True, p_fair=0.56)])
    kvall = "2026-12-01T18:00:00Z"
    def trasig(req, timeout=0):
        raise OSError("nätet nere")
    class Svar:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setenv("NTFY_TOPIC", "hemligt-amne-1234567890abc")
    assert fynd.avisera_nya(con, comp, "NHL", trasig, nu=kvall) == 0
    assert fynd.avisera_nya(con, comp, "NHL", lambda req, timeout=0: Svar(), nu=kvall) == 1   # skickas vid nästa hämtning
    monkeypatch.delenv("NTFY_TOPIC")
    assert fynd.avisera_nya(con, comp.assign(event_id="e2"), "NHL", trasig, nu=kvall) == 1     # inget ämne: bara bokfört
    # 5. "stoppad av modellen" kräver att modellen finns och säger emot
    c = D.compare(_rader_for_stopp(), {"e1": {"ml": {"Bortalaget": 0.30}}})
    r = c[c.outcome == "Bortalaget"].iloc[0]
    assert r.stoppad and not r.mojlig
    c0 = D.compare(_rader_for_stopp(), None)
    assert not c0["stoppad"].any()                                                     # modellen saknas: inte "stoppad"


def _rader_for_stopp():
    import pandas as pd
    from datetime import datetime, timedelta, timezone
    nu = datetime.now(timezone.utc)
    start, tid = (nu + timedelta(hours=5)).isoformat(), nu.isoformat()
    rad = lambda bok, utfall, pris: dict(event_id="e1", start=start, home="Hemmalaget", away="Bortalaget", bookmaker=bok, market="h2h",
                                         outcome=utfall, point=float("nan"), price=pris, last_update=tid, hamtad=tid)
    return pd.DataFrame([rad("pinnacle", "Hemmalaget", 1.80), rad("pinnacle", "Bortalaget", 2.10),
                         rad("unibet_se", "Hemmalaget", 1.75), rad("unibet_se", "Bortalaget", 2.60)])


def test_matchlankarna_visar_det_narmaste_dygnet_varje_dag(tmp_path):
    """Översikten sparas med flera dagars matcher; sidan visar bara de som startar inom ett dygn och aldrig startade."""
    import json
    from datetime import datetime, timedelta, timezone
    import inkorg
    from felodds import dashboard
    nu = datetime.now(timezone.utc)
    tid = lambda h: (nu + timedelta(hours=h)).isoformat().replace("+00:00", "Z")
    ev = lambda i, h, a, t: {"event": {"id": i, "homeName": h, "awayName": a, "start": tid(t)}}
    ink, lage = tmp_path / "inkorg", tmp_path / "lage"
    ink.mkdir()
    (ink / "oversikt.json").write_text(json.dumps({"events": [
        ev(1, "Boston Bruins", "Toronto Maple Leafs", 5), ev(2, "Seattle Kraken", "Edmonton Oilers", 50),
        ev(3, "Dallas Stars", "Utah Mammoth", 24 * 9), ev(4, "Calgary Flames", "Vancouver Canucks", 24 * 12),
        ev(5, "Colorado Avalanche", "Vegas Golden Knights", -2)]}))
    inkorg.behandla(ink, lage)
    m = json.loads((lage / "data" / "unibet_matcher.json").read_text())
    assert [x["id"] for x in m["matcher"]] == [1, 2, 3]                       # alla kommande inom tio dagar sparas
    m["datum"] = "2020-01-01"                                                  # listan är från en tidigare dag
    (lage / "data" / "unibet_matcher.json").write_text(json.dumps(m))
    html = dashboard._unibet_sektion(lage / "data", "2026-11-29")
    assert "betoffer/event/1.json" in html and "betoffer/event/2.json" in html and "event/5.json" not in html
    rad = lambda i: html[:html.index(f"betoffer/event/{i}.json")].rsplit("<div class='urad dagens'", 1)[1]
    assert " hidden" not in rad(1) and " hidden" in rad(2)                      # i dag syns, om två dagar är dold
    assert "har startat" not in html and "setInterval(dagens" in html
