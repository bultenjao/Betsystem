import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import databas as DB  # noqa: E402
from felodds import fotboll as F  # noqa: E402
from felodds import oddsapi  # noqa: E402


def _ev(eid, home, away, start, books):
    return dict(id=eid, sport_key="x", commence_time=start, home_team=home, away_team=away,
                bookmakers=[dict(key=k, title=k, last_update=start, markets=[dict(key="h2h", outcomes=[
                    dict(name=home, price=o[0]), dict(name=away, price=o[1]), dict(name="Draw", price=o[2])])])
                            for k, o in books.items()])


@pytest.fixture
def utan_chanskrav(monkeypatch):
    """Testet gäller flödet, inte kravet på minst 60 % chans (plan avsnitt 38 E); det kravet har egna tester."""
    from felodds import dagens
    monkeypatch.setattr(dagens, "MIN_CHANS", 0.0)


@pytest.fixture
def api(monkeypatch):
    nu = datetime.now(timezone.utc)
    snart = (nu + timedelta(hours=6)).isoformat().replace("+00:00", "Z")
    langt = (nu + timedelta(hours=80)).isoformat().replace("+00:00", "Z")
    data = {
        # Leeds: Pinnacle rättvist ca 55 %, Unibet ger 2,00 -> tydligt värde inom singelintervallet. Övriga nära marknaden.
        "soccer_efl_champ": [_ev("c1", "Leeds", "Hull", snart, {
            "pinnacle": (1.76, 4.60, 3.90), "unibet_se": (2.00, 4.30, 3.70), "atg_se": (1.74, 4.50, 3.80)})],
        "soccer_france_ligue_one": [_ev("l1", "Lyon", "Nice", snart, {
            "pinnacle": (1.90, 4.20, 3.70), "unibet_se": (1.88, 4.10, 3.60), "atg_se": (1.87, 4.00, 3.60)})],
        "soccer_spain_la_liga": [_ev("s1", "Getafe", "Osasuna", langt, {
            "pinnacle": (2.50, 3.10, 3.00), "unibet_se": (2.45, 3.00, 2.95)})],
    }
    anrop = dict(events=[], fetch=[], kvar=400)
    monkeypatch.setattr(oddsapi, "load_key", lambda root: "nyckel")
    monkeypatch.setattr(oddsapi, "events", lambda key, sport=None: (anrop["events"].append(sport) or data[sport]))

    def fetch(key, markets=None, sport=None, **kw):
        anrop["fetch"].append((sport, tuple(markets)))
        anrop["kvar"] -= 1
        return data[sport], {"kvar": anrop["kvar"], "anvant": 500 - anrop["kvar"], "kostnad": 1}
    monkeypatch.setattr(oddsapi, "fetch", fetch)
    import fotboll as skript
    from felodds import databas as DB_

    def modell(con, udata, rows, now):   # modellen håller med marknaden i testerna (ingen nedladdning)
        ut = {}
        for r in rows.drop_duplicates("event_id").itertuples():
            ut[r.event_id] = {"reg_1x2": {r.home: 0.55, "Draw": 0.25, r.away: 0.20}}
        DB_.spara_match_analys(con, now.strftime("%Y-%m-%d"), [
            dict(event_id=r.event_id, home=r.home, away=r.away, start=r.start, reg_1x2={"1": 0.55, "X": 0.25, "2": 0.20},
                 p_cal=0.55) for r in rows.drop_duplicates("event_id").itertuples()])
        return ut
    monkeypatch.setattr(skript, "modell_for", modell)
    return anrop


@pytest.mark.usefixtures("utan_chanskrav")
def test_fotboll_analys_hamtar_bara_ligor_med_match_och_jamfor_alla_tre_utfall(api, tmp_path, monkeypatch):
    import fotboll as skript
    monkeypatch.setattr(skript, "analys_saknas", lambda con, today, now: False)
    assert skript.main(["--utdata", str(tmp_path)]) == 0
    assert len(api["events"]) == 3                                               # matchlistan kollas för alla (gratis)
    assert [s for s, _ in api["fetch"]] == ["soccer_efl_champ", "soccer_france_ligue_one"]   # La Liga: ingen match snart
    assert all(m == ("h2h",) for _, m in api["fetch"])
    con = DB.connect(tmp_path / "data" / F.DB_NAMN)
    idag = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    j = DB.jamforelser_for(con, idag)
    assert set(j["market"]) == {"h2h_3_way"} and "Draw" in set(j["outcome"])   # oavgjort jämförs i fotboll
    leeds = j[j.outcome == "Leeds"].iloc[0]
    assert leeds.ev > 0.05 and leeds.godkand == 1 and leeds.val == "Leeds vinner"
    spel = DB.spel_for_datum(con, idag)
    assert len(spel) == 1 and 1.20 <= spel[0]["odds"] <= 2.00 and spel[0]["ben"][0]["event_id"] == "c1"
    assert dict(con.execute("SELECT event_id, liga FROM matcher").fetchall()) == {"c1": "championship", "l1": "ligue1"}
    # skanning: inga nya spel, men CLV för spelets ben
    assert skript.main(["--utdata", str(tmp_path), "--skanning"]) == 0
    assert len(DB.spel_for_datum(con, idag)) == 1 and len(DB.alla_clv(con)) == 1
    assert len(DB.skanningar(con)) == 12                                          # analys + skanning, 6 utfall var


def test_fotboll_later_hockeyn_ga_fore_och_skanning_tar_ifatt_analysen(api, tmp_path, monkeypatch):
    import fotboll as skript
    nu = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    assert F.far_hamta(None, nu)[0] and F.far_hamta(500, nu)[0]
    assert not F.far_hamta(10 + 8 * 31, nu)[0] and F.far_hamta(10 + 8 * 31 + 1, nu)[0]      # hockeyns skyddade del: 8 per dag
    # budgeten räcker inte: inga odds hämtas
    monkeypatch.setattr(F, "senaste_kvot", lambda udata: 12)
    assert skript.main(["--utdata", str(tmp_path / "a")]) == 0 and api["fetch"] == []
    # skanning när analysen saknas: analysen körs i stället
    monkeypatch.setattr(F, "senaste_kvot", lambda udata: 400)
    monkeypatch.setattr(skript, "analys_saknas", lambda con, today, now: True)
    assert skript.main(["--utdata", str(tmp_path / "b"), "--skanning"]) == 0
    con = DB.connect(tmp_path / "b" / "data" / F.DB_NAMN)
    assert con.execute("SELECT COUNT(*) FROM dagens_analys").fetchone()[0] == 1


def test_sportnyckeln_kontrolleras():
    assert oddsapi._url("soccer_spain_la_liga", "odds/").endswith("/sports/soccer_spain_la_liga/odds/")
    assert oddsapi._url(None, "events").endswith("/icehockey_nhl/events")
    with pytest.raises(oddsapi.OddsApiFel):
        oddsapi._url("../../x", "odds/")


@pytest.mark.usefixtures("utan_chanskrav")
def test_fotbollssidan_har_en_del_per_liga(api, tmp_path, monkeypatch):
    import fotboll as skript
    from felodds import dashboard
    html0 = dashboard.build(ROOT, user_dir=tmp_path)                      # innan något hämtats: tom sida med ligorna
    assert "id='fotboll' hidden" in html0 and "Inte igång än" in html0 and "La Liga" in html0
    monkeypatch.setattr(skript, "analys_saknas", lambda con, today, now: False)
    assert skript.main(["--utdata", str(tmp_path)]) == 0
    html = dashboard.build(ROOT, user_dir=tmp_path)
    fot = html[html.index("id='fotboll'"):]
    matcher = fot[fot.index("id='fotbollmatch'"):fot.index("id='fotbollstat'")]
    for namn in ("Championship", "Ligue 1"):
        assert f"<h2 class='blkrub'>{namn}</h2>" in matcher              # oddsen står på matchkorten sedan 2026-12-30
    assert ">La Liga</h2>" not in matcher                               # ligor utan match döljs (plan avsnitt 53)
    assert "1 spel att ta" in fot and "Egen modell som kontroll" not in fot and "fo bra" in fot
    assert "Vår modell" in matcher         # modellen på matchkortet
    kort = fot[fot.index("fpick"):fot.index("</article>", fot.index("fpick"))]
    assert "pickfot" not in kort and "Leeds vinner" in kort and "data-id='f" in kort   # Min kassa borttagen 2026-12-06
    assert '"id": "f' in html                                             # och finns i papperskassans data


def test_principprovningen_raknar_clv_och_roi_ratt(tmp_path):
    import numpy as np
    import pandas as pd
    import fotboll_princip as P
    rader = []
    for i in range(40):   # Pinnacle 2,00/3,60/3,80 före match; Bet365 ger 2,30 på hemmalaget i var fjärde match
        rader.append(dict(Date=f"{1 + i % 28:02d}/09/2024", FTR="H" if i % 2 == 0 else "A",
                          PSH=2.00, PSD=3.60, PSA=3.80, PSCH=1.90, PSCD=3.70, PSCA=4.20,
                          B365H=2.60 if i % 4 == 0 else 1.95, B365D=3.50, B365A=3.70, BWH=1.95, BWD=3.50, BWA=3.60))
    pd.DataFrame(rader).to_csv(tmp_path / "E1_2425.csv", index=False)
    d = P.las(tmp_path)
    k = P.kandidater(d)
    assert len(d) == 40 and len(k) == 120
    hemma = k[(k.utfall == "H") & (k.odds == 2.60)]
    assert len(hemma) == 10 and (hemma["ev"] > 0.2).all() and hemma["godkand"].all()   # stort värde klarar även BH
    assert (hemma["clv"] > hemma["ev"]).all()                                          # slutpriset gick åt rätt håll
    m = P.matt(hemma, np.random.default_rng(1))
    assert m["n"] == 10 and m["clv_ki"][0] > 0 and abs(m["roi"] - 1.6) < 1e-9          # alla tio vinner till 2,60
    assert not k[k.odds < 2.0]["godkand"].any()


def test_lagnamn_och_liveprognos(tmp_path):
    import numpy as np
    import pandas as pd
    from felodds import fotbollsmodell as M
    lag = {"QPR", "Wolves", "Sheffield United", "Sheffield Weds", "Paris SG", "Ath Madrid", "Lens", "Alaves", "Leeds"}
    assert M.fd_namn("Queens Park Rangers", lag) == "QPR" and M.fd_namn("Wolverhampton Wanderers", lag) == "Wolves"
    assert M.fd_namn("Paris Saint Germain", lag) == "Paris SG" and M.fd_namn("Atlético Madrid", lag) == "Ath Madrid"
    assert M.fd_namn("RC Lens", lag) == "Lens" and M.fd_namn("Alavés", lag) == "Alaves" and M.fd_namn("Leeds United", lag) == "Leeds"
    assert M.fd_namn("Sheffield United", lag) == "Sheffield United"
    assert M.fd_namn("Sheffield", lag) is None and M.fd_namn("Okänt Lag", lag) is None      # tvetydigt eller okänt: ingen gissning
    from datetime import datetime
    assert M.sasongskod(datetime(2026, 11, 28)) == "2627" and M.sasongskod(datetime(2027, 3, 1)) == "2627"
    # liten påhittad historik: A är klart bäst, D klart sämst
    rng = np.random.default_rng(3)
    styrka = {"A": 2.2, "B": 1.5, "C": 1.2, "D": 0.7}
    rader, dag = [], pd.Timestamp("2024-08-01")
    for varv in range(30):
        for h in styrka:
            for a in styrka:
                if h == a:
                    continue
                hg, ag = rng.poisson(styrka[h] * 1.1), rng.poisson(styrka[a] * 0.9)
                rader.append(dict(Div="E1", Date=dag.strftime("%d/%m/%Y"), HomeTeam=h, AwayTeam=a, FTHG=hg, FTAG=ag,
                                  FTR="H" if hg > ag else "A" if ag > hg else "D", HS=10 + 3 * hg, AS=9 + 3 * ag,
                                  HST=3 + hg, AST=3 + ag, HC=5, AC=5))
                dag += pd.Timedelta(days=1)
    pd.DataFrame(rader).to_csv(tmp_path / "E1_2425.csv", index=False)
    d = M.bygg_indata(M.las_historik(tmp_path))
    assert d["elo_diff"].iloc[0] == M.ELO_HEMMA and d["n_h"].iloc[0] == 0          # första matchen: inget är känt
    p = M.live_prognoser(tmp_path, [dict(event_id="x", liga="championship", home="A", away="D"),
                                    dict(event_id="y", liga="championship", home="D", away="A"),
                                    dict(event_id="z", liga="championship", home="A", away="Okänd")])
    assert set(p) == {"x", "y"} and abs(sum(p["x"].values()) - 1) < 1e-9
    assert p["x"]["1"] > 0.5 > p["y"]["1"] and p["x"]["1"] > p["x"]["2"]


@pytest.mark.usefixtures("utan_chanskrav")
def test_fotbollsspel_rattas_mot_resultaten(api, tmp_path, monkeypatch):
    import pandas as pd
    import fotboll as skript
    from felodds import dashboard
    monkeypatch.setattr(skript, "analys_saknas", lambda con, today, now: False)
    assert skript.main(["--utdata", str(tmp_path)]) == 0
    con = DB.connect(tmp_path / "data" / F.DB_NAMN)
    spel = DB.alla_spel(con)
    assert len(spel) == 1 and con.execute("SELECT COUNT(*) FROM resultat").fetchone()[0] == 0
    start = pd.Timestamp(spel[0]["ben"][0]["start"]).tz_convert(None).normalize()
    def historik(res, dag=start):
        return pd.DataFrame([dict(liga="E1", sasong="2627", datum=dag, home="Leeds", away="Hull", res=res, hg=1, ag=0)])
    assert F.matchresultat(historik("H"), "championship", "Leeds", "Hull", spel[0]["ben"][0]["start"]) == "H"
    assert F.matchresultat(historik("H", start - pd.Timedelta(days=9)), "championship", "Leeds", "Hull",
                           spel[0]["ben"][0]["start"]) is None                      # en äldre match mellan lagen räknas inte
    assert F.matchresultat(historik("H"), "championship", "Okänt", "Hull", spel[0]["ben"][0]["start"]) is None
    assert F.avgor(con, historik("A"), "2026-11-29T10:00:00+00:00") == 1          # Leeds förlorade: spelet förlorat
    assert con.execute("SELECT status, vinst FROM resultat").fetchone() == ("forlorade", -100.0)
    assert F.avgor(con, historik("H"), "x") == 0                                    # rättas bara en gång
    con.execute("DELETE FROM resultat"); con.commit()
    assert F.avgor(con, historik("H"), "x") == 1
    status, vinst = con.execute("SELECT status, vinst FROM resultat").fetchone()
    assert status == "vann" and abs(vinst - 100 * (spel[0]["odds"] - 1)) < 1e-9
    html = dashboard.build(ROOT, user_dir=tmp_path)
    assert "Systemets fotbollsspel" in html and '"status": "vann"' in html


def test_fynd_just_nu_clv_och_notis(tmp_path):
    import pandas as pd
    from felodds import fynd
    def rad(t, godk, odds, p, eid="e1", utfall="A", start="2026-12-01T19:00:00Z"):
        return dict(hamtad=t, syfte="skanning", event_id=eid, match="A - B", start=start, market="h2h_3_way", outcome=utfall,
                    val=f"{utfall} vinner", bolag="unibet_se", odds=odds, p_fair=p, ev=odds * p - 1, godkand=godk,
                    harledd=0, n_ref=1)
    sk = pd.DataFrame([
        rad("2026-12-01T12:00:00+00:00", 0, 2.10, 0.47),
        rad("2026-12-01T15:00:00+00:00", 1, 2.30, 0.48),          # fyndet: 2,30
        rad("2026-12-01T18:30:00+00:00", 0, 2.10, 0.50),          # sista priset före start: 50 %
        rad("2026-12-01T20:00:00+00:00", 0, 2.00, 0.60),          # efter matchstart: räknas inte
        rad("2026-12-01T18:30:00+00:00", 1, 3.00, 0.36, eid="e2"),   # fynd utan senare hämtning: mäts inte än
    ])
    f = fynd.clv_fynd(sk)
    assert len(f) == 1 and abs(f["clv"].iloc[0] - (2.30 * 0.50 - 1)) < 1e-9 and f["odds"].iloc[0] == 2.30
    assert fynd.just_nu(sk, "2026-12-01T18:45:00Z").empty                       # senaste hämtningen (20:00) har inga fynd
    tidig = sk[sk.hamtad <= "2026-12-01T18:30:00+00:00"]
    assert list(fynd.just_nu(tidig, "2026-12-01T18:45:00Z", alla_odds=True)["event_id"]) == ["e2"]
    assert fynd.just_nu(tidig, "2026-12-01T18:45:00Z").empty                     # oddset 3,00 visas inte för användaren
    assert fynd.just_nu(tidig, "2026-12-01T19:30:00Z", alla_odds=True).empty      # matchen har startat
    # notis: skickas en gång per fynd, aldrig utan giltigt ämne
    con = DB.connect(tmp_path / "x.db")
    comp = pd.DataFrame([dict(event_id="e1", market="h2h_3_way", outcome="A", match="A - B", val="A vinner", price=1.9,
                              bookmaker="unibet_se", ev=0.1, godkand=True, p_fair=0.58, p_modell=0.6)])
    kvall = "2026-12-01T18:00:00Z"                                              # tisdag 19:00 svensk tid: inom notistiderna
    skickat = []
    class Svar:
        def __enter__(self): return self
        def __exit__(self, *a): return False
    def oppna(req, timeout=0):
        skickat.append((req.full_url, req.data.decode()))
        return Svar()
    import os
    os.environ["NTFY_TOPIC"] = "hemligt-amne-1234567890abc"
    try:
        assert fynd.avisera_nya(con, comp, "NHL", oppna, nu="2026-12-02T02:00:00Z") == 0   # natt: ingen notis, inget bokfört
        assert fynd.avisera_nya(con, comp, "NHL", oppna, nu=kvall) == 1 and fynd.avisera_nya(con, comp, "NHL", oppna, nu=kvall) == 0
        skrall = comp.assign(event_id="e5", price=3.4)                           # utanför användarens odds: aviseras aldrig
        assert fynd.avisera_nya(con, skrall, "NHL", oppna, nu=kvall) == 0
    finally:
        del os.environ["NTFY_TOPIC"]
    assert len(skickat) == 1 and skickat[0][0] == "https://ntfy.sh/hemligt-amne-1234567890abc" and "A vinner 1.90 hos Unibet" in skickat[0][1]
    assert "värde ned till 1.78" in skickat[0][1] and "modellen 60%" in skickat[0][1] and "pappersinsats 100 kr" in skickat[0][1]
    assert not fynd.skicka("../x", "t", "text", oppna) and not fynd.skicka("", "t", "text", oppna)
    # två nivåer (avsnitt 25): möjliga fynd visas och mäts för sig, och aviseras med nivån angiven
    sk2 = pd.DataFrame([
        dict(rad("2026-12-01T12:00:00+00:00", 0, 1.90, 0.55), mojlig=1),       # möjligt fynd: 1,90
        dict(rad("2026-12-01T15:00:00+00:00", 1, 1.95, 0.56), mojlig=1),       # blir fynd: 1,95
        dict(rad("2026-12-01T18:30:00+00:00", 0, 1.85, 0.57), mojlig=0),
        dict(rad("2026-12-01T18:30:00+00:00", 0, 1.70, 0.62, eid="e3"), mojlig=1),
    ])
    assert abs(fynd.clv_fynd(sk2)["clv"].iloc[0] - (1.95 * 0.57 - 1)) < 1e-9
    m = fynd.clv_fynd(sk2, "mojlig")
    assert len(m) == 1 and m["odds"].iloc[0] == 1.90 and abs(m["clv"].iloc[0] - (1.90 * 0.57 - 1)) < 1e-9
    assert list(fynd.just_nu(sk2, "2026-12-01T18:45:00Z")["event_id"]) == ["e3"]   # möjligt fynd visas under Just nu
    assert len(fynd.clv_fynd(sk, "mojlig")) == 1                                 # gammal data utan kolumnen: som godkänd
    comp2 = pd.DataFrame([dict(event_id="e9", market="h2h_3_way", outcome="A", match="A - B", val="A vinner", price=2.1,
                               bookmaker="betsson", ev=0.05, godkand=False, mojlig=True)])
    os.environ["NTFY_TOPIC"] = "hemligt-amne-1234567890abc"
    try:
        assert fynd.avisera_nya(con, comp2, "NHL", oppna, nu=kvall) == 1 and fynd.avisera_nya(con, comp2, "NHL", oppna, nu=kvall) == 0
        assert fynd.avisera_nya(con, comp2.assign(godkand=True), "NHL", oppna, nu=kvall) == 1   # blir det ett fynd sägs det till igen
    finally:
        del os.environ["NTFY_TOPIC"]
    assert skickat[1][1].startswith("Möjligt:") and skickat[2][1].startswith("FYND:")
    assert "bara i dubbel" in skickat[1][1] and "pappersinsats 100 kr" in skickat[1][1] and "pappersinsats 100 kr" in skickat[2][1]
    # användarens upplägg (avsnitt 29): odds, tider, lägsta odds och stoppade av modellen
    assert [fynd.inom_odds(o) for o in (1.19, 1.20, 2.00, 2.01, 2.29, 2.30)] == [None, "singel", "singel", "dubbel", "dubbel", None]
    assert abs(fynd.lagsta_odds(0.5) - 2.06) < 1e-9
    tider = {"2026-12-01T09:30:00Z": True, "2026-12-01T08:59:00Z": False, "2026-12-01T21:29:00Z": True,   # tisdag
             "2026-12-01T21:31:00Z": False, "2026-12-04T22:30:00Z": True, "2026-12-04T23:01:00Z": False}    # fredag till 24:00
    assert {t: fynd.notistid(t) for t in tider} == tider
    stopp = pd.DataFrame([dict(rad("2026-12-01T12:00:00+00:00", 0, 1.90, 0.56, eid="s1"), mojlig=0, stoppad=1),
                          dict(rad("2026-12-01T18:30:00+00:00", 0, 1.80, 0.58, eid="s1"), mojlig=0, stoppad=0)])
    st = fynd.clv_fynd(stopp, "stoppad")
    assert len(st) == 1 and abs(st["clv"].iloc[0] - (1.90 * 0.58 - 1)) < 1e-9 and fynd.clv_fynd(sk, "stoppad").empty
    assert fynd.just_nu(sk2.assign(odds=3.4), "2026-12-01T18:45:00Z").empty        # utanför oddsen: visas inte
    # databasen: äldre skanningar utan kolumnen får nivån möjlig = godkänd
    gammal = DB.connect(tmp_path / "gammal.db")
    DB._detaljer(gammal)
    assert "mojlig" in {r[1] for r in gammal.execute("PRAGMA table_info(skanningar)")}
    DB.spara_skanning(gammal, "2026-12-01T12:00:00+00:00", "skanning", comp2.assign(
        start="2026-12-01T19:00:00Z", p_fair=0.55, harledd=False, n_ref=1))
    assert gammal.execute("SELECT godkand, mojlig, stoppad, p_modell FROM skanningar").fetchone() == (0, 1, 0, None)


def test_shl_och_liiga_bevakas_utan_spel(tmp_path, monkeypatch):
    import fotboll as skript
    from felodds import dashboard
    nu = datetime.now(timezone.utc)
    snart = (nu + timedelta(hours=5)).isoformat().replace("+00:00", "Z")
    data = {"icehockey_sweden_hockey_league": [_ev("h1", "Frölunda HC", "Luleå HF", snart, {
                "pinnacle": (1.75, 4.20, 4.40), "unibet_se": (2.00, 4.00, 4.20), "atg_se": (1.72, 4.10, 4.30)})],
            "icehockey_liiga": []}
    hamtat = []
    monkeypatch.setattr(oddsapi, "load_key", lambda root: "nyckel")
    monkeypatch.setattr(oddsapi, "events", lambda key, sport=None: data[sport])
    monkeypatch.setattr(oddsapi, "fetch", lambda key, markets=None, sport=None, **kw: (
        hamtat.append(sport) or data[sport], {"kvar": 400, "anvant": 100, "kostnad": 1}))
    assert skript.main(["--utdata", str(tmp_path), "--hockeyligor"]) == 0
    assert hamtat == ["icehockey_sweden_hockey_league"]                      # Liiga hade ingen match: inget anrop
    con = DB.connect(tmp_path / "data" / F.HOCKEY_DB)
    assert con.execute("SELECT COUNT(*) FROM dagens_spel").fetchone()[0] == 0   # bevakning: aldrig egna spel
    sk = DB.skanningar(con)
    assert len(sk) == 3 and sk["godkand"].sum() == 1                          # Frölunda 2,00 är ett fynd (inom användarens odds)
    html = dashboard.build(ROOT, user_dir=tmp_path)
    # SHL och Liiga är borttagna från sidan och schemat (plan avsnitt 42); koden ovan ligger kvar oanvänd
    assert "<h2>SHL</h2>" not in html and "data-liga='shl'" not in html and "data-liga='liiga'" not in html
    assert "data-grupp='hockey'" not in html                          # bara NHL: ingen ligaväljare (2026-12-07)


def test_shl_kandidat_kontrolleras_mot_pinnacles_direkta_pris(tmp_path, monkeypatch):
    import fotboll as skript
    nu = datetime.now(timezone.utc)
    snart = (nu + timedelta(hours=5)).isoformat().replace("+00:00", "Z")
    def match(pin_marknad):
        ev = _ev("h1", "Frölunda HC", "Luleå HF", snart, {"unibet_se": (2.75, 2.90, 4.00), "atg_se": (2.15, 2.95, 4.00)})
        ev["bookmakers"].append(dict(key="pinnacle", title="p", last_update=snart, markets=[pin_marknad]))
        return ev
    tvavag = dict(key="h2h", outcomes=[dict(name="Frölunda HC", price=1.75), dict(name="Luleå HF", price=2.15)])
    trevag = dict(key="h2h_3_way", outcomes=[dict(name="Frölunda HC", price=2.25), dict(name="Luleå HF", price=2.95),
                                             dict(name="Draw", price=4.05)])
    direkt = []
    monkeypatch.setattr(oddsapi, "load_key", lambda root: "nyckel")
    monkeypatch.setattr(oddsapi, "events", lambda key, sport=None: [match(tvavag)] if "sweden" in sport else [])
    monkeypatch.setattr(oddsapi, "fetch", lambda key, markets=None, sport=None, **kw: ([match(tvavag)], {"kvar": 400, "kostnad": 1}))
    def fetch_event(key, eid, markets, sport=None, **kw):
        direkt.append((eid, sport, tuple(markets)))
        return match(trevag), {"kvar": 399, "kostnad": 1}
    monkeypatch.setattr(oddsapi, "fetch_event", fetch_event)
    assert skript.main(["--utdata", str(tmp_path / "a"), "--hockeyligor"]) == 0
    assert direkt == [("h1", "icehockey_sweden_hockey_league", ("h2h_3_way",))]          # kandidaten kontrollerades
    con = DB.connect(tmp_path / "a" / "data" / F.HOCKEY_DB)
    sk = DB.skanningar(con)
    fynd_ = sk[sk.godkand == 1]
    assert len(fynd_) == 1 and fynd_["outcome"].iloc[0] == "Frölunda HC" and fynd_["harledd"].iloc[0] == 0
    # utan direkt pris (tjänsten svarar utan Pinnacles 1X2): härledda priser godkänns aldrig
    monkeypatch.setattr(oddsapi, "fetch_event", lambda key, eid, markets, sport=None, **kw: (match(tvavag), {"kvar": 399, "kostnad": 1}))
    assert skript.main(["--utdata", str(tmp_path / "b"), "--hockeyligor"]) == 0
    sk2 = DB.skanningar(DB.connect(tmp_path / "b" / "data" / F.HOCKEY_DB))
    assert sk2["harledd"].sum() > 0 and sk2.loc[sk2["harledd"] == 1, "mojlig"].sum() == 0   # inte heller som möjligt fynd
    from felodds import pappersbok
    assert pappersbok.las(DB.connect(tmp_path / "b" / "data" / F.HOCKEY_DB)).empty            # och aldrig i fyndboken
    assert len(sk2) >= 1 and sk2["godkand"].sum() == 0 and sk2["harledd"].all()


def test_faktorbanken_anvander_bara_tidigare_matcher(tmp_path):
    """Plan avsnitt 27: ingen ny faktor får läcka matchens eget utfall eller statistik."""
    import numpy as np
    import pandas as pd
    from felodds import fotbollsmodell as M
    rng = np.random.default_rng(3)
    lag = ["A", "B", "C", "D"]

    def filer(andra_sista):
        for kod, start in (("2324", "2023-08-01"), ("2425", "2024-08-01")):
            rader, dag = [], pd.Timestamp(start)
            for varv in range(6):
                for h in lag:
                    for a in lag:
                        if h == a or (kod == "2324" and "D" in (h, a)):      # D kommer upp säsongen 2024/25
                            continue
                        hg, ag = int(rng.integers(0, 4)), int(rng.integers(0, 4))
                        rader.append(dict(Div="E1", Date=dag.strftime("%d/%m/%Y"), HomeTeam=h, AwayTeam=a, FTHG=hg, FTAG=ag,
                                          FTR="H" if hg > ag else "A" if ag > hg else "D", HS=10 + hg, AS=9 + ag, HST=3 + hg,
                                          AST=3 + ag, HC=5, AC=4, HF=11, AF=13, HY=2, AY=1, HR=0, AR=0))
                        dag += pd.Timedelta(days=3)
            if kod == "2425" and andra_sista:
                rader[-1].update(FTHG=9, FTAG=0, FTR="H", HST=20, AST=0, HY=0, AY=6, HR=0, AR=2, HF=1, AF=30)
            pd.DataFrame(rader).to_csv(tmp_path / f"E1_{kod}.csv", index=False)
        return M.bygg_indata(M.las_historik(tmp_path))
    rng = np.random.default_rng(3)
    d1 = filer(False)
    rng = np.random.default_rng(3)
    d2 = filer(True)
    kol = ["elo_diff", *M.ALLA_KOLUMNER]
    assert np.allclose(d1[kol].to_numpy(), d2[kol].to_numpy())             # sista matchens egna siffror påverkar ingenting
    assert d1[kol].iloc[0].drop("elo_diff").abs().sum() == 0 or d1["f_vila"].iloc[0] == 0   # första matchen: inget är känt
    forsta_d = d1[(d1.sasong == "2425") & ((d1.home == "D") | (d1.away == "D"))].iloc[0]
    assert abs(forsta_d.f_nykomling) == 1.0 and (d1[d1.sasong == "2324"]["f_nykomling"] == 0).all()
    assert d1["f_vila"].abs().max() <= M.MAX_VILA and d1["f_jamn"].min() >= 0
    assert set(M.NYA_GRUPPER) <= set(M.KOLUMNER) and len(M.NYA_GRUPPER) == 13
    par = M.trana(d1[M.anvandbara(d1)], ("sot", "skott", "anfall_forsvar", "jamnhet"))   # flerkolumnsgrupper går att träna
    assert np.allclose(M.prognos(par, d1.tail(5)).sum(axis=1), 1.0)


def test_fyndboken_lagger_100_kr_en_gang_och_rattas(tmp_path, monkeypatch):
    """Plan avsnitt 30: varje möjligt fynd inom användarens odds läggs en gång med 100 kr och rättas mot resultatet."""
    import pandas as pd
    from felodds import dashboard, pappersbok
    con = DB.connect(tmp_path / "felodds.db")
    start = "2026-12-02T00:10:00Z"
    def rad(eid, market, utfall, odds, p, godk, moj, home="Boston Bruins", away="Toronto Maple Leafs", st=start):
        return dict(event_id=eid, match=f"{home} - {away}", home=home, away=away, start=st, market=market, outcome=utfall,
                    val=f"{utfall} vinner", bookmaker="svenskaspel_se", price=odds, p_fair=p, ev=odds * p - 1, godkand=godk,
                    mojlig=moj, harledd=False, n_ref=3)
    comp = pd.DataFrame([
        rad("e1", "h2h", "Boston Bruins", 1.90, 0.56, True, True),                 # fynd
        rad("e1", "h2h_3_way", "Draw", 2.20, 0.48, False, True),                   # möjligt fynd, bara i dubbel
        rad("e2", "h2h", "Toronto Maple Leafs", 3.40, 0.32, False, True),          # utanför oddsen: läggs inte
        rad("e3", "h2h", "Boston Bruins", 1.80, 0.50, False, False),               # klarar ingen nivå
        rad("e4", "h2h", "Boston Bruins", 1.85, 0.58, True, True, st="2026-12-01T10:00:00Z"),   # matchen har startat
    ])
    DB.spara_skanning(con, "2026-12-01T18:00:00+00:00", "skanning", comp)
    DB.spara_skanning(con, "2026-12-01T22:00:00+00:00", "skanning", comp.assign(p_fair=0.60))   # senare rättvist pris
    bok = pappersbok.las(con)
    assert list(bok["event_id"]) == ["e1", "e1"] and set(bok["niva"]) == {"fynd", "mojligt"}      # läggs bara en gång
    assert (bok["insats"] == 100).all() and list(bok["odds"]) == [1.90, 2.20] and (bok["p_slut"] == 0.60).all()
    resultat = pd.DataFrame([dict(game_id=1, date="2026-12-01", home="BOS", away="TOR", hg_reg=2, ag_reg=2, outcome="OT",
                                  home_win=1)])
    assert pappersbok.avgor_nhl(con, resultat, "2026-12-02T08:00:00+00:00") == 2 and pappersbok.avgor_nhl(con, resultat, "x") == 0
    bok = pappersbok.las(con)
    assert dict(zip(bok["market"], bok["status"])) == {"h2h": "vann", "h2h_3_way": "vann"}        # 2–2 och seger i förlängning
    s = pappersbok.sammanfatta(bok)
    assert s["spel"] == 2 and s["avgjorda"] == 2 and abs(s["resultat"] - (90 + 120)) < 1e-9 and abs(s["roi"] - 1.05) < 1e-9
    assert abs(s["clv"] - ((1.90 * 0.60 - 1) + (2.20 * 0.60 - 1)) / 2) < 1e-9
    assert pappersbok.sammanfatta(pd.DataFrame())["roi"] is None
    pp = pappersbok.provperiod("2026-12-01T12:00:00Z")      # 30 november kl. 12:00 till och med 19 december, svensk tid
    assert pp["pagar"] and pp["dag"] == 2 and pp["start"] == "2026-11-30" and pp["slut"] == "2026-12-19"
    assert not pappersbok.provperiod("2026-12-19T23:30:00Z")["pagar"] and not pappersbok.provperiod("2026-11-30T10:30:00Z")["pagar"]
    assert pappersbok.provperiod("2026-12-19T12:00:00Z")["pagar"]
    assert pappersbok.provperiod("2026-11-30T11:30:00Z") == dict(start="2026-11-30", slut="2026-12-19", pagar=True, dag=1, dagar=20,
                                                                   namn="Provperioden", oppen=False)
    assert len(pappersbok.las(con, "2026-12-01T19:00:00+00:00")) == 0 and len(pappersbok.las(con, till="2026-12-01T19:00:00Z")) == 2
    monkeypatch.setattr(pappersbok, "PROVPERIOD_START", "2026-11-30")
    html = dashboard._provperiod_html(tmp_path, period="prov")
    assert "id='ulista'" in dashboard._unibet_sektion(tmp_path, "2026-12-01") and "FileReader" in dashboard.ULADDA_JS
    assert "Provperioden" in html and "Fyndboken" not in html and "Varav speltips" in html
    bok = dashboard._provperiod_html(tmp_path, fyndbok=True, period="prov")          # fyndbokens tre kort ligger under Teknik (2026-12-07)
    assert "Fyndboken" in bok and "+210 kr" in bok and "Mot slutpriset" in bok and "Varav" not in bok


def test_apifootball_com_testet_sparar_aldrig_nyckeln(tmp_path, monkeypatch):
    import io
    import apifootball_com_test as T
    nyckel = "hemlig-nyckel-1234567890"
    monkeypatch.setenv("APIFOOTBALL_KEY", nyckel)
    spelare = [dict(lineup_player=f"S{i}") for i in range(11)]
    svar = {"get_leagues": [dict(country_name="England", league_name="Championship", league_id="153", league_season="2026/2027"),
                            dict(country_name="France", league_name="Ligue 2", league_id="164", league_season="2026/2027")],
            "get_events": [dict(match_date="2026-11-28", match_status="Finished", match_hometeam_name="Leeds", match_awayteam_name="Hull",
                                lineup=dict(home=dict(starting_lineups=spelare), away=dict(starting_lineups=spelare)),
                                statistics=[dict(type="Shots Total", home="12", away="7")]),
                           dict(match_date="2099-01-01", match_status="", match_hometeam_name="A", match_awayteam_name="B", lineup={})]}
    adresser = []

    class Svar(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def oppna(req, timeout=0):
        adresser.append(req.full_url)
        return Svar(json.dumps(svar["get_leagues" if "get_leagues" in req.full_url else "get_events"]).encode())
    assert T.main(["--utdata", str(tmp_path)], oppna=oppna) == 0
    text = (tmp_path / "data" / "apifootball_com_test.json").read_text(encoding="utf-8")
    assert nyckel not in text and len(adresser) == 6 and "league_id=153" in adresser[1]   # ligor, matcher och fyra äldre säsonger
    ut = json.loads(text)
    m = ut["steg"][1]
    assert m["spelade"] == 1 and m["med_startelva"] == 1 and m["med_statistik"] == 1 and m["kommande"] == 1
    # tjänstens felmeddelande sparas utan nyckeln
    fel = T.anropa(nyckel, lambda req, timeout=0: Svar(json.dumps({"error": 404, "message": f"bad key {nyckel}"}).encode()), action="x")
    assert nyckel not in fel["fel"]
    monkeypatch.delenv("APIFOOTBALL_KEY")
    assert T.main(["--utdata", str(tmp_path)]) == 1


def test_startelvornas_historik_hamtas_manad_for_manad_och_gar_att_ateruppta(tmp_path, monkeypatch):
    import gzip
    import io
    import apifootball_historik as H
    nyckel = "hemlig-nyckel-1234567890"
    monkeypatch.setenv("APIFOOTBALL_KEY", nyckel)
    anrop = []

    class Svar(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def oppna(req, timeout=0):
        u = req.full_url
        anrop.append(u)
        if "get_leagues" in u:
            return Svar(json.dumps([dict(country_name="England", league_name="Championship", league_id="153"),
                                    dict(country_name="Spain", league_name="La Liga", league_id="302"),
                                    dict(country_name="France", league_name="Ligue 1", league_id="168")]).encode())
        if "from=2021-07" in u:
            return Svar(json.dumps({"error": 404, "message": "No event found (please check your plan)!"}).encode())
        manad = u.split("from=")[1][:7]
        return Svar(json.dumps([dict(match_id=f"{manad}-{u.split('league_id=')[1][:3]}", match_date=manad + "-15",
                                     team_home_badge="x", league_logo="y", statistics_1half=[1], lineup={"home": {}})]).encode())
    nu = datetime(2021, 10, 20, tzinfo=timezone.utc)
    assert H.main(["--utdata", str(tmp_path)], oppna=oppna, nu=nu, paus=0) == 0
    assert len(anrop) == 1 + 3 * 4                                              # ligor + juli–oktober för tre ligor
    idx = json.loads((tmp_path / "data" / "fotboll_lineups" / "index.json").read_text())
    assert idx["championship"] == {"2021-07": 0, "2021-08": 1, "2021-09": 1, "2021-10": 1}
    with gzip.open(tmp_path / "data" / "fotboll_lineups" / "laliga_2021.json.gz", "rt") as f:
        matcher = json.load(f)
    assert len(matcher) == 3 and "team_home_badge" not in matcher[0] and "lineup" in matcher[0]   # onödiga fält tas bort
    assert all(nyckel not in p.read_text(errors="ignore") for p in (tmp_path / "data" / "fotboll_lineups").glob("*.json"))
    anrop.clear()
    assert H.main(["--utdata", str(tmp_path)], oppna=oppna, nu=nu, paus=0) == 0
    assert len(anrop) == 1 + 3 * 2                                              # bara de två färskaste månaderna hämtas om
    assert H.sasongsar(2022, 3) == 2021 and H.sasongsar(2022, 8) == 2022


def test_startelvornas_faktorer_ser_bara_tidigare_matcher(tmp_path):
    """Plan avsnitt 35: en spelares historik får aldrig innehålla matchen själv."""
    import gzip
    import numpy as np
    import pandas as pd
    from felodds import startelvor as SE

    def match(i, dag, hem, bor, elva_h, elva_a, hg=1, ag=0, steg="Current", skytt=None):
        sp = lambda lag, elva: [dict(lineup_player=f"{lag}{n}", lineup_position=str(j + 1), player_key=f"{lag}{n}")
                                for j, n in enumerate(elva)]
        return dict(match_id=str(i), match_date=dag, stage_name=steg, match_hometeam_id=hem, match_awayteam_id=bor,
                    match_hometeam_name=hem, match_awayteam_name=bor, match_hometeam_ft_score=str(hg), match_awayteam_ft_score=str(ag),
                    lineup=dict(home=dict(starting_lineups=sp(hem, elva_h)), away=dict(starting_lineups=sp(bor, elva_a))),
                    goalscorer=[dict(home_scorer_id=skytt or f"{hem}{elva_h[-1]}", away_scorer_id="")] * hg)
    fast, matcher, dag = list(range(11)), [], pd.Timestamp("2022-08-01")
    for i in range(12):                                        # A och B möts varannan gång hemma, alltid samma elva
        h, a = ("A", "B") if i % 2 == 0 else ("B", "A")
        matcher.append(match(i, (dag + pd.Timedelta(days=7 * i)).strftime("%Y-%m-%d"), h, a, fast, fast))
    roterad = [20, 21, 22, 23, 24, 25, 6, 7, 8, 9, 10]         # A byter målvakt och fem utespelare; målskytten (10) startar
    matcher.append(match(12, "2022-11-01", "A", "B", roterad, fast))
    matcher.append(match(13, "2022-11-08", "A", "B", fast, fast, steg="Promotion Play-offs - Final"))   # kval räknas inte
    with gzip.open(tmp_path / "championship_2022.json.gz", "wt", encoding="utf-8") as f:
        json.dump(matcher, f)
    lu = SE.faktorer(SE.las(tmp_path))
    assert len(lu) == 13 and not lu["har_elva"].iloc[:5].any() and lu["har_elva"].iloc[5:].all()   # fem matcher krävs först
    sist = lu.iloc[-1]
    assert sist.f_ordinarie == pytest.approx(5 / 11 - 1.0) and sist.f_kontinuitet == -6.0 and sist.f_malvakt == -1.0
    assert sist.f_rutin < 0 and lu.iloc[10][[f"f_{k}" for k in SE.FAKTORER]].abs().sum() == 0      # samma elva: ingen skillnad
    # sista matchens egen elva och egna mål påverkar inte dess faktorer
    matcher[12] = match(12, "2022-11-01", "A", "B", roterad, fast, hg=5, skytt="A20")
    with gzip.open(tmp_path / "championship_2022.json.gz", "wt", encoding="utf-8") as f:
        json.dump(matcher, f)
    lu2 = SE.faktorer(SE.las(tmp_path))
    kol = [f"f_{k}" for k in SE.FAKTORER]
    assert np.allclose(lu[kol].to_numpy(), lu2[kol].to_numpy())
    # kopplingen till football-datas matcher går på datum och resultat, inte på lagnamn
    fd = pd.DataFrame([dict(liga="E1", sasong="2223", datum=pd.Timestamp(m["match_date"]),
                            home={"A": "Alfa", "B": "Beta"}[m["match_hometeam_id"]], away={"A": "Alfa", "B": "Beta"}[m["match_awayteam_id"]],
                            hg=float(m["match_hometeam_ft_score"]), ag=float(m["match_awayteam_ft_score"])) for m in matcher[:13]])
    assert SE.lagnamn(lu2, fd) == {("E1", "A"): "Alfa", ("E1", "B"): "Beta"}
    d = SE.koppla(fd, lu2)
    assert len(d) == len(fd) and d["har_elva"].sum() >= 1 and (d.loc[~d["har_elva"], kol] == 0).all().all()
