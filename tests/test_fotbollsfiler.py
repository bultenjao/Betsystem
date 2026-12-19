"""Fotbollens antalsmodeller och Unibet-filer för fotboll (plan avsnitt 38)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import antalsmodell as A  # noqa: E402
from felodds import fotbollsfiler as FF  # noqa: E402
from felodds import flagging  # noqa: E402

LAG = ["Leeds", "Hull", "Stoke", "Derby", "Luton", "Millwall"]
NU = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def historik(n: int = 240, seed: int = 3) -> pd.DataFrame:
    """Påhittad historik där Leeds tar många hörnor och Hull få."""
    rng = np.random.default_rng(seed)
    rader, dag = [], pd.Timestamp("2026-08-01")
    for i in range(n):
        h, a = rng.choice(LAG, 2, replace=False)
        hc = rng.poisson(9.0 if h == "Leeds" else 3.0 if h == "Hull" else 5.5)
        ac = rng.poisson(8.0 if a == "Leeds" else 2.5 if a == "Hull" else 4.5)
        hg, ag = rng.poisson(1.5), rng.poisson(1.1)
        rader.append(dict(liga="E1", sasong="2627", datum=dag + pd.Timedelta(days=i // 3), home=h, away=a, hg=hg, ag=ag,
                          res="H" if hg > ag else "A" if ag > hg else "D", hs=rng.poisson(13), as_=rng.poisson(11),
                          hst=rng.poisson(4.6), ast=rng.poisson(3.7), hc=hc, ac=ac, hf=11, af=12, hy=rng.poisson(1.9),
                          ay=rng.poisson(2.2), hr=0, ar=0))
    return pd.DataFrame(rader)


def erbjudande(oid, namn_en, namn_sv, utfall, lifetime="FULL_TIME"):
    return dict(id=oid, eventId=77, criterion=dict(label=namn_sv, englishLabel=namn_en, lifetime=lifetime),
                betOfferType=dict(id=6), outcomes=[dict(id=oid * 10 + i, label=lab, type=typ, odds=int(odds * 1000), status="OPEN",
                                                        **({} if linje is None else {"line": int(linje * 1000)}))
                                                   for i, (lab, typ, odds, linje) in enumerate(utfall)])


def matchfil(start: datetime, home="Leeds", away="Hull", state="NOT_STARTED") -> dict:
    ou = lambda o, u, linje: [("Över", "OT_OVER", o, linje), ("Under", "OT_UNDER", u, linje)]
    return dict(events=[dict(id=77, homeName=home, awayName=away, englishName=f"{home} - {away}", sport="FOOTBALL", state=state,
                             start=start.isoformat().replace("+00:00", "Z"))],
                betOffers=[erbjudande(1, f"Total Corners by {home}", f"Antal hörnor av {home}", ou(1.80, 1.95, 5.5)),
                           erbjudande(2, "Total Corners", "Antal hörnor", ou(1.90, 1.90, 9.5)),
                           erbjudande(3, "Total Corners - 1st Half", "Antal hörnor - 1:a halvlek", ou(1.90, 1.90, 4.5), "FIRST_HALF"),
                           erbjudande(4, "Total Goals", "Totalt antal mål", ou(1.90, 1.90, 2.5)),
                           erbjudande(5, "Both Teams To Score", "Båda lagen gör mål", [("Ja", "OT_YES", 1.80, None),
                                                                                        ("Nej", "OT_NO", 1.95, None)]),
                           erbjudande(6, "Asian Total", "Asiatisk total", ou(1.90, 1.90, 2.25)),
                           erbjudande(7, "Total Offsides", "Antal offside", ou(1.90, 1.90, 3.5)),
                           erbjudande(8, f"Total Cards - {away}", f"Antal kort - {away}", ou(1.70, 2.05, 1.5)),
                           # som i Unibets riktiga filer: skott finns bara som "över", ett utfall per linje
                           erbjudande(9, f"Total Shots by {home} (Settled using Opta data)", f"Antal skott av {home}",
                                      [("Över", "OT_OVER", 1.85, 12.5)]),
                           erbjudande(10, "Total Shots on Target (Settled using Opta data)", "Antal skott på mål",
                                      [("Över", "OT_OVER", 1.90, 7.5)]),
                           erbjudande(11, "Total Fouls conceded (Settled using Opta data)", "Antal fouls",
                                      [("Över", "OT_OVER", 1.90, 33.5)])])


def test_modellen_lar_sig_lagens_niva_och_anvander_bara_tidigare_matcher():
    d = A.las_statistik(historik())
    w = A.walk_forward(d, "hornor", 15.0, 10.0)
    sent = w[w["n_fore"] > 150]
    leeds, hull = sent[sent["home"] == "Leeds"]["mu_h"].mean(), sent[sent["home"] == "Hull"]["mu_h"].mean()
    assert leeds > 7.0 and hull < 4.2                                    # styrkorna följer datan
    d2 = d.copy()
    d2.loc[d2.index[-1], ["hc", "ac"]] = [30, 30]                        # sista matchens utfall får inte påverka dess prognos
    w2 = A.walk_forward(d2, "hornor", 15.0, 10.0)
    assert np.allclose(w[["mu_h", "mu_a"]].to_numpy(), w2[["mu_h", "mu_a"]].to_numpy())
    T = A.tillstand_efter(d, "hornor", 15.0, 10.0)["E1"]
    assert T.matcher("Leeds") > 50 and T.matcher("Okänt lag") == 0 and T.styrka("Okänt lag") == (1.0, 1.0)
    assert 0 < A.p_bada_gor_mal(1.5, 1.1, 1e6) < A.p_over(1.5, 1e6, 0.5)
    assert d["kort_h"].equals(d["hy"] + d["hr"])


def test_marknadsnamn_tolkas_och_delar_av_matchen_avvisas():
    t = lambda namn, lifetime="FULL_TIME": FF.tolka_marknad(dict(englishLabel=namn, lifetime=lifetime), "Leeds", "Hull")
    assert t("Total Corners") == ("fb_hornor_total", "hornor", None)
    assert t("Total Corners by Leeds") == ("fb_hornor_lag", "hornor", "home")
    assert t("Total Cards - Hull") == ("fb_kort_lag", "kort", "away")
    assert t("Total Shots on Target by Hull (Settled using Opta data)") == ("fb_sot_lag", "sot", "away")
    assert t("Total Shots") == ("fb_skott_total", "skott", None) and t("Total Goals by Leeds") == ("fb_mal_lag", "mal", "home")
    assert t("Both Teams To Score") == ("fb_mal_btts", "mal", None)
    for namn in ("Total Corners - 1st Half", "Total Goals - 2nd Half", "Total Corners by Arsenal", "Asian Total", "Total Offsides",
                 "Both Teams To Score - 1st Half"):
        assert t(namn) is None, namn
    assert t("Total Corners", "FIRST_HALF") is None


def test_godkanda_linjer_kommer_ur_valideringen_och_mal_ar_bara_bevakning():
    res = A.las_resultat(ROOT)
    godk = A.godkanda_linjer(ROOT)
    assert godk == flagging.VALIDATED_FOTBOLL and ("fb_hornor_lag", 4.5) in godk
    assert res["malprov"]["mal_far_ge_spel"] is False and not any(f.startswith("fb_mal") for f, _ in godk)   # avsnitt 38 D
    assert flagging.is_validated(dict(familj="fb_hornor_lag", marknadslinje=4.5))
    assert not flagging.is_validated(dict(familj="fb_mal_total", marknadslinje=2.5))
    assert not flagging.is_validated(dict(familj="fb_hornor_total", marknadslinje=9.5))     # klarade inte kraven
    for r in res["linjer"]:                                                                  # kraven i avsnitt 38 C
        if r["godkand"]:
            assert r["ki"][0] > 0 and r["avvikelse"] <= 0.02


def test_fil_granskas_laggs_i_boken_en_gang_och_rattas(tmp_path):
    h = historik()
    fil = tmp_path / "77.json"
    fil.write_text(json.dumps(matchfil(NU + timedelta(hours=6))), encoding="utf-8")
    ut = FF.analysera(ROOT, tmp_path, [fil], h, NU)
    assert len(ut["matcher"]) == 1 and ut["avvisade"] == []
    assert set(ut["okanda"]) == {"Total Offsides", "Asian Total", "Total Corners - 1st Half",
                                 "Total Fouls conceded (Settled using Opta data)"}             # sparas för felsökning
    assert ut["per_statistik"] == {"hornor": 4, "mal": 4, "kort": 2, "skott": 1, "sot": 1}   # ensidiga skottmarknader läses; halvlek inte
    spel = ut["felodds"] + ut["mojliga"]
    leeds = [x for x in spel if x["familj"] == "fb_hornor_lag" and x["utfallstyp"] == "OT_OVER"]
    assert len(leeds) == 1 and leeds[0]["p"] > 0.75 and leeds[0]["ev"] > 0.3 and leeds[0]["tips"] is True
    assert not any(x["stat"] == "mal" for x in spel)                                         # mål får aldrig ge spel
    assert not any(x["familj"] == "fb_hornor_total" for x in spel)                           # linjen är inte godkänd
    bok = FF.las_bok(tmp_path)
    assert len(bok) == ut["nya_i_boken"] >= 1 and all(s["insats"] == 100 and s["status"] == "oppen" for s in bok)
    assert FF.analysera(ROOT, tmp_path, [fil], h, NU + timedelta(hours=1))["nya_i_boken"] == 0   # samma utfall läggs inte igen
    assert FF.avgor(tmp_path, h, NU) == 0                                                    # matchen finns inte i historiken än
    rad = dict(h.iloc[-1], datum=pd.Timestamp("2026-12-01"), home="Leeds", away="Hull", hc=7, ac=2)
    h2 = pd.concat([h, pd.DataFrame([rad])], ignore_index=True)
    assert FF.avgor(tmp_path, h2, NU + timedelta(days=1)) == len(bok)
    bok = FF.las_bok(tmp_path)
    vann = [s for s in bok if s["id"] == leeds[0]["id"]][0]
    assert vann["status"] == "vann" and abs(vann["vinst"] - 80.0) < 1e-9                      # 7 hörnor över 5,5 till odds 1,80
    s = FF.sammanfatta(bok, "2026-11-30T00:00:00+00:00", "2026-12-20T00:00:00+00:00")
    assert s["spel"] == len(bok) and s["avgjorda"] == len(bok) and s["tips"]["spel"] >= 1 and "hornor" in s["per_statistik"]
    assert FF.sammanfatta(bok, "2026-12-05T00:00:00+00:00")["spel"] == 0


def test_startade_matcher_och_okanda_lag_blir_aldrig_spel(tmp_path):
    h = historik()
    startad, live, okand = tmp_path / "1.json", tmp_path / "2.json", tmp_path / "3.json"
    startad.write_text(json.dumps(matchfil(NU - timedelta(minutes=5))), encoding="utf-8")
    live.write_text(json.dumps(matchfil(NU + timedelta(hours=2), state="STARTED")), encoding="utf-8")
    okand.write_text(json.dumps(matchfil(NU + timedelta(hours=2), home="Arsenal", away="Chelsea")), encoding="utf-8")
    ut = FF.analysera(ROOT, tmp_path, [startad, live, okand], h, NU)
    assert ut["matcher"] == [] and ut["granskade"] == 0 and FF.las_bok(tmp_path) == []
    assert len(ut["avvisade"]) == 1 and "Arsenal" in ut["avvisade"][0]
    hockey = tmp_path / "4.json"
    hockey.write_text(json.dumps(dict(events=[dict(id=1, homeName="A", awayName="B", sport="ICE_HOCKEY", start="2026-12-02T00:00:00Z")],
                                      betOffers=[])), encoding="utf-8")
    assert FF.las_fil(hockey) is None and FF.las_fil(tmp_path / "saknas.json") is None


def test_inkorgen_tar_emot_fotbollsfiler_och_oversikter(tmp_path, monkeypatch):
    import inkorg
    ink, lage = tmp_path / "inkorg", tmp_path / "lage"
    ink.mkdir()
    (ink / "match.json").write_text(json.dumps(matchfil(NU + timedelta(hours=6))), encoding="utf-8")
    (ink / "startad.json").write_text(json.dumps(matchfil(NU - timedelta(hours=1))), encoding="utf-8")
    ev = lambda i, h, a, t, sport="FOOTBALL": dict(event=dict(id=i, homeName=h, awayName=a, sport=sport,
                                                              start=t.isoformat().replace("+00:00", "Z")), betOffers=[])
    (ink / "champ.json").write_text(json.dumps(dict(events=[ev(1, "Leeds", "Hull", NU + timedelta(hours=5)),
                                                            ev(2, "Stoke", "Derby", NU - timedelta(hours=1))])), encoding="utf-8")
    (ink / "ligue1.json").write_text(json.dumps(dict(events=[ev(3, "Lyon", "Nice", NU + timedelta(days=2))])), encoding="utf-8")
    assert inkorg.las(ink / "match.json", NU)[0] == "fotboll" and inkorg.las(ink / "champ.json", NU)[0] == "fotbollslista"
    res = inkorg.behandla(ink, lage, NU)
    assert len(res["fotbollsfiler"]) == 1 and res["matchfiler"] == [] and res["listor"] == 2
    assert res["avvisade"] == ["startad.json: matchen har redan startat"]
    lista = json.loads((lage / "data" / inkorg.FOTBOLLSLISTA).read_text(encoding="utf-8"))["matcher"]
    assert [m["id"] for m in lista] == [1, 3]                                 # båda ligornas kommande matcher, inga startade
    assert json.loads((lage / "data" / "inkorg_status.json").read_text(encoding="utf-8"))["fotbollsfiler"] == 1
    assert [f.name for f in inkorg.fotbollsfiler(lage, NU)] == ["77.json"]
    assert inkorg.fotbollsfiler(lage, NU + timedelta(days=1)) == []            # gårdagens filer har gamla odds: granskas inte om
    mapp = lage / "data" / "fotboll_historik"
    mapp.mkdir(parents=True)
    for kod in ("E1_2627", "E0_2627"):                                        # finns redan, även de nya ligorna: inget hämtas
        (mapp / f"{kod}.csv").write_text("Div\n", encoding="utf-8")
    from felodds import fotbollsmodell as M
    monkeypatch.setattr(M, "las_historik", lambda m, ligor=None: historik())
    monkeypatch.setattr(M, "hamta_historik", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ska inte hämtas")))
    ut = inkorg.analysera_fotboll(lage, NU)
    assert len(ut["matcher"]) == 1 and (lage / "data" / FF.RESULTAT).exists() and FF.las_bok(lage / "data")
    assert inkorg.analysera_fotboll(tmp_path / "tomt", NU) is None


def test_fotbollssidans_uppladdning_visar_lankar_resultat_och_forbehall(tmp_path):
    from felodds import dashboard
    h = historik()
    fil = tmp_path / "77.json"
    nu = datetime.now(timezone.utc)
    # avspark samma dag i svensk tid (bara dagens matcher granskas, 2026-12-12)
    start = next((nu + timedelta(minutes=m) for m in (360, 120, 30, 5)
                  if FF.svensk_dag(nu + timedelta(minutes=m)) == FF.svensk_dag(nu)), nu + timedelta(minutes=1))
    fil.write_text(json.dumps(matchfil(start)), encoding="utf-8")
    FF.analysera(ROOT, tmp_path, [fil], h, nu)
    (tmp_path / "unibet_fotboll_matcher.json").write_text(json.dumps(dict(matcher=[
        dict(id=5, home="Leeds", away="Hull", start=(nu + timedelta(hours=5)).isoformat()),
        dict(id=6, home="Stoke", away="Derby", start=(nu - timedelta(hours=1)).isoformat())])), encoding="utf-8")
    html = dashboard._fotbollsfiler_sektion(tmp_path)
    assert "the_championship" in html and "ligue_1" in html and "la_liga" in html and "id='ulistaf'" in html
    assert "betoffer/event/5.json" not in html and "betoffer/event/6.json" not in html      # länkarna står i Att ladda upp (2026-12-12)
    assert "Dagens singlar" in html and "inte mot spelbolaget" not in html and "Inga marknader kändes igen" not in html
    assert "senaste gick in" in html and "Modellen <b>" in html and "<b>1</b> singlar" in html
    assert "säkra" not in html.lower() and "garant" not in html.lower()
    tom = dashboard._fotbollsfiler_sektion(tmp_path / "saknas")
    assert "id='ulistaf'" in tom and "matcher lästa" not in tom


def test_speltips_kraver_stod_i_statistiken_och_hogst_ett_per_match():
    """Plan avsnitt 39: värde, minst 60 %, odds 1,20–2,00 och minst 60 % träff i de senaste matcherna."""
    from felodds import tips as T
    from felodds.flagging import Bet

    def bet(match, odds, p, traff, val="x"):
        return Bet(match, "m", val, odds, p, 0.05, meta=dict(traff=traff))
    assert T.traff([3, 1, 4, 5, 2, 6, 0, 7, 8, 9, 99, 99], 2.5, True) == [7, 10]          # bara de tio senaste räknas
    assert T.traff([3, 1, float("nan"), 2], 2.5, False) == [2, 3]
    assert T.har_stod([6, 10]) and not T.har_stod([5, 10]) and not T.har_stod([7, 7]) and not T.har_stod(None)
    bra = bet("A - B", 1.70, 0.70, [8, 10], "bra")
    kandidater = [bra, bet("A - B", 1.80, 0.66, [7, 10], "samma match"),               # samma match: bara det bästa
                  bet("C - D", 1.60, 0.72, [4, 10], "utan stöd"),                        # modellen säger ja, matcherna nej
                  bet("E - F", 1.90, 0.58, [9, 10], "låg chans"),                        # under 60 %
                  bet("G - H", 2.20, 0.62, [9, 10], "för högt odds"),
                  bet("I - J", 1.50, 0.75, None, "ingen statistik")]
    assert [b.val for b in T.valj(kandidater)] == ["bra"]
    manga = [bet(f"M{i} - N{i}", 1.70, 0.65 + i / 100, [8, 10], str(i)) for i in range(8)]
    assert len(T.valj(manga)) == T.MAX_TOTALT == 3 and T.valj(manga)[0].val == "7"      # högst tre singlar, bäst först
    # dagens kombos (avsnitt 40): två ben från olika matcher, odds 2,00–2,75, en match i högst en kombo, högst två
    assert T.kombos(manga) == []                                                          # 1,70 × 1,70 = 2,89: över 2,75
    k = T.kombos([bet(f"M{i} - N{i}", 1.55, 0.70 + i / 100, [8, 10], str(i)) for i in range(8)])
    assert len(k) == T.MAX_KOMBOS == 2 and all(len(c.ben) == 2 and 2.0 <= c.odds <= 2.75 for c in k)
    matcher = [b.match for c in k for b in c.ben]
    assert len(set(matcher)) == 4 and k[0].ben[0].val == "7"
    assert abs(k[0].p - k[0].ben[0].p * k[0].ben[1].p) < 1e-12 and T.komborad(k[0])["ben"][0]["traff"] == 8
    assert T.kombos([bra, bet("A - B", 1.60, 0.72, [9, 10])]) == []                       # samma match: ingen kombo
    assert T.kombos([bet("A - B", 1.30, 0.85, [9, 10]), bet("C - D", 1.25, 0.90, [9, 10])]) == []   # 1,63: under 2,00
    mal = Bet("K - L", "m", "gör mål", 1.70, 0.70, 0.05, meta=dict(traff=[8, 10], familj="player_goal"))
    assert T.valj([mal]) == [] and T.kombos([mal, bra]) == []                             # spelarmål ingår aldrig

    r = T.rad(bra)
    assert r["traff"] == 8 and r["matcher"] == 10 and abs(r["oddschans"] - 1 / 1.70) < 1e-9
    assert T.motivering(r) == "8 av 10 senaste · modellen 70% · oddset 59%"
    # visningen (ändrar inte urvalet): de senaste matcherna, väntat antal och när värdet tar slut
    rik = Bet("A - B", "m", "Milan under 5.5 hörnor", 1.71, 0.76, 0.05,
              meta=dict(traff=[10, 10], senaste=[2, 3, 0, 2, 4, 2, 5, 2, 5, 1, 9, 9], vantat=4.07, marknadslinje=5.5))
    x = T.rad(rik)
    assert x["senaste"] == [2, 3, 0, 2, 4, 2, 5, 2, 5, 1] and abs(x["lagsta_odds"] - 1.05 / 0.76) < 1e-9
    assert T.form(x) == "Senaste: 2 3 0 2 4 2 5 2 5 1 (snitt 2,6) · modellen väntar 4,1"
    assert T.kopvard(x) == "Värt att ta ned till odds 1,38"
    # motivering i ord och en kort bedömning (bara visning)
    x.update(grans=5.5, over=False)
    text, bed = T.i_ord(x)
    assert text.startswith("Har gått in i alla 10 senaste matcherna. De tre senaste (2, 3 och 0) låg alla på rätt sida om linjen.")
    assert "Modellen väntar 4,1 mot linjen 5,5." in text and "har spelbolaget oftare rätt" in text and bed == "Jämnt underlag"
    svang = dict(x, traff=7, p=0.69, oddschans=0.60, senaste=[5, 2, 8, 2, 8, 2, 8, 5, 3, 1])
    text, bed = T.i_ord(svang)
    assert "En av de tre senaste (5, 2 och 8) gick emot spelet." in text and "(8, 8 och 8): det svänger mycket" in text
    assert bed == "Svängigt underlag" and "spelbolaget oftare rätt" not in text
    assert T.i_ord(dict(svang, traff=6, senaste=[7, 6, 3, 2, 4, 2, 5, 2, 6, 7]))[1] == "Avvakta"       # två av tre senaste emot
    assert T.i_ord(dict(svang, traff=6, senaste=[3, 6, 3, 2, 4, 2, 5, 6, 6, 7]))[1] == "Blandat underlag"
    over = dict(x, over=True, grans=2.5, linje=2.5, traff=8, senaste=[4, 3, 1, 3, 5, 3, 3, 2, 4, 3], vantat=3.2, p=0.68, oddschans=0.61)
    assert "En av de tre senaste (4, 3 och 1) gick emot spelet." in T.i_ord(over)[0] and T.i_ord(over)[1] == "Jämnt underlag"
    assert T.i_ord(dict(traff=0, matcher=0)) == ("", "Blandat underlag")                              # utan underlag: ingen text
    assert T.kopvard(T.rad(bra)) == "Värt att ta ned till odds 1,50" and T.form(T.rad(bra)) == ""      # utan underlag: ingen rad


def test_jamforelselistan_visar_bara_fynd_och_filernas_tips(tmp_path):
    """Plan avsnitt 39 A: utfall som inte klarar kraven får aldrig se ut som spel."""
    from felodds import dashboard
    idag = "2026-12-01"
    (tmp_path / "unibet_marknad.json").write_text(json.dumps(dict(datum=idag, jamforda=12, fynd=1, rader=[
        dict(match="A - B", val="Fyndet", odds=1.80, rattvist=1.70, ev=0.06, godkand=True, skal=""),
        dict(match="A - B", val="Nästan", odds=2.12, rattvist=2.08, ev=0.017, godkand=False, skal="EV under 3%"),
        dict(match="C - D", val="Minus", odds=1.42, rattvist=1.47, ev=-0.031, godkand=False, skal="EV under 3%")])),
        encoding="utf-8")
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(dict(datum=idag, antal_filer=2, antal_granskade=377, felodds=[], granskad=datetime.now(timezone.utc).isoformat(),
        tips=[dict(match="A - B", marknad="Skott", val="Pastrnak över 2.5 skott", odds=1.65, p=0.68, ev=0.12, traff=8,
                   matcher=10, oddschans=1 / 1.65)])), encoding="utf-8")
    html = dashboard._unibet_sektion(tmp_path, idag)
    assert "Fyndet" in html and "Nästan" not in html and "Minus" not in html
    assert "Pastrnak över 2,5 skott" in html and "Oddset <b>61 %</b>" in html and "Modellen <b>68 %</b>" in html and "8 av 10 senaste gick in" in html
    assert "1\u00a0tips" in html and "kombo" not in html.split("Unibet</span>")[1][:200] and "Dagens singlar" in html
    assert "<span class='rang'>1</span><b>Pastrnak över 2,5 skott</b>" in html and "Ta inte under <b>1.54</b>" in html
    assert "<dt>Bedömning</dt><dd>Minst 8 av 10 har gått in</dd>" in html and "Jämnt underlag" in html
    assert "Dagens kombos" not in html and "Inget speltips i filerna" not in html
    d = json.loads((tmp_path / "senaste_matchdag.json").read_text(encoding="utf-8"))
    ben = [dict(match="A - B", val="Pastrnak över 2.5 skott", odds=1.50, p=0.72, traff=8, matcher=10, oddschans=1 / 1.5),
           dict(match="C - D", val="Under 27.5", odds=1.55, p=0.70, traff=7, matcher=10, oddschans=1 / 1.55)]
    d["tipskombos"] = [dict(odds=2.325, p=0.504, ev=0.172, ben=ben)]
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(d), encoding="utf-8")
    html = dashboard._unibet_sektion(tmp_path, idag)
    assert "Dagens kombos" in html and "2.33" in html and "Modellen <b>50 %</b>" in html and "1\u00a0kombo" in html
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(dict(datum=idag, antal_filer=2, antal_granskade=377, felodds=[])),
                                                    encoding="utf-8")
    assert "0\u00a0tips" in dashboard._unibet_sektion(tmp_path, idag)   # raden säger antalet (2026-12-07)


def test_nya_ligor_har_egna_godkanda_linjer_och_egen_historik(tmp_path):
    """Plan avsnitt 41: Premier League, Serie A och Bundesliga får bara ge spel på linjer som klarat provet där."""
    from felodds import fotbollsmodell as M
    extra, forsta = A.godkanda_linjer(ROOT, extra=True), A.godkanda_linjer(ROOT)
    res = A.las_resultat(ROOT, extra=True)
    assert res["ligor"] == ["E0", "I1", "D1"] and extra == flagging.VALIDATED_FOTBOLL_EXTRA and extra != forsta
    assert not any(f.startswith("fb_mal") for f, _ in extra)                               # mål ger aldrig spel
    for stat in A.STATISTIK:                                                               # inget nytt parameterval
        assert res["statistik"][stat]["halvering"] == A.las_resultat(ROOT)["statistik"][stat]["halvering"]
    bara_extra = sorted(extra - forsta)[0]                                                 # t.ex. matchens hörnor
    meta = dict(familj=bara_extra[0], marknadslinje=bara_extra[1])
    assert flagging.is_validated(dict(meta, liga="E0")) and not flagging.is_validated(dict(meta, liga="SP1"))
    assert not flagging.is_validated(dict(meta))                                           # okänd liga räknas som de första tre
    for kod in ("E1_2627", "E0_2627", "N1_2627"):
        (tmp_path / f"{kod}.csv").write_text("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,HC,AC,HF,AF,HY,AY,HR,AR\n"
                                             f"{kod[:2]},01/11/2026,A,B,1,0,H,10,8,4,3,5,4,11,12,2,1,0,0\n", encoding="utf-8")
    assert set(M.las_historik(tmp_path)["liga"]) == {"E1"}                                  # 1X2-modellen: bara de tre första
    assert set(M.las_historik(tmp_path, ligor=FF.ALLA_LIGOR)["liga"]) == {"E1", "E0"}
    assert FF.LIGANAMN["E0"] == "Premier League" and M.fd_namn("Borussia Dortmund", {"Dortmund", "Bayern Munich"}) == "Dortmund"
    from felodds import dashboard
    sek = dashboard._fotbollsfiler_sektion(tmp_path)
    assert all(x in sek for x in ("premier_league", "bundesliga")) and "serie_a" not in sek     # Serie A borttagen 2026-12-19


def test_matchbild_ur_filens_odds_justerar_lagens_vantade_antal(tmp_path):
    """Plan avsnitt 51: dominans och öppenhet ur filens 1X2 och över/under 2,5 mål, utan marginal."""
    fil = FF.las_fil(_skriv(tmp_path / "77.json", matchfil(NU + timedelta(hours=6))))
    assert FF.matchbild(fil) is None                                         # 1X2 saknas: dagens modell används
    d = matchfil(NU + timedelta(hours=6))
    d["betOffers"].append(erbjudande(20, "Full Time", "Fulltid", [("1", "OT_ONE", 4.80, None), ("X", "OT_CROSS", 3.90, None),
                                                                 ("2", "OT_TWO", 1.79, None)]))
    d["betOffers"].append(erbjudande(21, "3-Way Handicap", "3-vägshandicap", [("1", "OT_ONE", 2.0, 1.0), ("X", "OT_CROSS", 3.4, 1.0),
                                                                              ("2", "OT_TWO", 2.9, 1.0)]))      # inte 1X2: har linje
    fil = FF.las_fil(_skriv(tmp_path / "78.json", d))
    mb = FF.matchbild(fil)
    assert abs(mb["ph"] - 0.2036) < 1e-3 and abs(mb["pa"] - 0.5459) < 1e-3 and abs(mb["po"] - 0.5) < 1e-9 and mb["d"] < 0
    # parametrarna läses ur valideringens fil; bara del A som klarat kraven, och linjer som föll på kalibreringen tas bort
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / FF.MATCHBILD).write_text(json.dumps(dict(varianter=[
        dict(del_="A", statistik="hornor", klarar_krav=True, parametrar=dict(beta_hemma=0.3, beta_borta=0.3, gamma=0.0),
             linjer=[dict(familj="fb_hornor_lag", linje=5.5), dict(familj="fb_hornor_total", linje=9.5)],
             linjer_som_behalls=[["fb_hornor_lag", 5.5]]),
        dict(del_="A", statistik="kort", klarar_krav=False, parametrar=dict(beta_hemma=1, beta_borta=1, gamma=1), linjer=[]),
        dict(del_="B", statistik="skott", klarar_krav=True, parametrar=dict(delta=0.2), linjer=[])])), encoding="utf-8")
    par, bort = FF.matchbild_parametrar(tmp_path)
    assert par == {"hornor": (0.3, 0.3, 0.0)} and bort == {("fb_hornor_total", 9.5)}
    h = historik()
    utan = FF.Modeller(ROOT, h)
    utan.matchbild, utan.matchbild_bort = {}, set()
    med = FF.Modeller(ROOT, h)
    med.matchbild, med.matchbild_bort = par, bort
    b0, _ = FF.granska(fil, utan)
    b1, _ = FF.granska(fil, med)
    v0 = {(b.meta["familj"], b.meta["marknadslinje"], b.meta["utfallstyp"]): b for b in b0}
    v1 = {(b.meta["familj"], b.meta["marknadslinje"], b.meta["utfallstyp"]): b for b in b1}
    lag = ("fb_hornor_lag", 5.5, "OT_OVER")       # Leeds hemma är underdog här (d < 0): färre väntade hörnor
    assert v1[lag].meta["modell"] == "matchbild" and v0[lag].meta["modell"] == "v1"
    assert v1[lag].meta["vantat"] < v0[lag].meta["vantat"] and v1[lag].p < v0[lag].p
    assert ("fb_hornor_total", 9.5, "OT_OVER") in v0 and ("fb_hornor_total", 9.5, "OT_OVER") not in v1     # borttagen linje
    kort = ("fb_kort_lag", 1.5, "OT_OVER")
    assert v1[kort].meta["modell"] == "v1" and abs(v1[kort].p - v0[kort].p) < 1e-12      # kort klarade inte: oförändrat
    rad = FF._rad(v1[lag], "felodds")
    assert rad["modell"] == "matchbild" and abs(rad["matchbild"]["pa"] - 0.5459) < 1e-3
    s = FF.sammanfatta([dict(rad, registrerad="2026-12-01T10:00:00+00:00", insats=100.0, status="vann", vinst=80.0),
                        dict(FF._rad(v0[lag], "felodds"), registrerad="2026-12-01T10:00:00+00:00", insats=100.0, status="forlorade",
                             vinst=-100.0)])
    assert s["per_modell"]["matchbild"]["resultat"] == 80.0 and s["per_modell"]["v1"]["resultat"] == -100.0
    from felodds import dashboard
    kortet = dashboard._listor_html([dict(rad, match="Leeds - Hull", start=(datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
                                          traff=8, matcher=10, tips=True)], [])
    assert "Matchbild: Hull vinner 55 % enligt oddset, över 2,5 mål 50 %." in kortet


def _skriv(path, d):
    path.write_text(json.dumps(d), encoding="utf-8")
    return path


def test_championship_ar_ingen_cupmatch():
    """Fel rättat 2026-12-08: "champions" fick träff inuti "The Championship", så alla Championship-filer avvisades."""
    from felodds.fotbollsfiler import _RX_CUP
    for t in ("the championship football england the championship", "serie a", "la liga", "ligue 1", "premier league",
              "bundesliga"):
        assert not _RX_CUP.search(t), t
    for t in ("fa cup", "dfb-pokal", "uefa champions league", "copa del rey", "efl trophy", "club friendlies",
              "championship play-offs", "coupe de france", "uefa europa league", "coppa italia"):
        assert _RX_CUP.search(t), t


def test_visad_singel_ligger_kvar_nar_linjen_flyttas(tmp_path):
    """Samma match laddas upp igen med en annan linje: singeln från första uppladdningen står kvar (2026-12-09)."""
    h = historik()
    fil = tmp_path / "77.json"
    fil.write_text(json.dumps(matchfil(NU + timedelta(hours=6))), encoding="utf-8")
    forst = FF.analysera(ROOT, tmp_path, [fil], h, NU)["tips"]
    assert forst
    flyttad = json.dumps(matchfil(NU + timedelta(hours=6))).replace('"line": 5500', '"line": 7500')
    assert flyttad != json.dumps(matchfil(NU + timedelta(hours=6)))
    fil.write_text(flyttad, encoding="utf-8")
    ut = FF.analysera(ROOT, tmp_path, [fil], h, NU + timedelta(hours=1))
    assert [(x["match"], x["val"]) for x in ut["tips"][:len(forst)]] == [(x["match"], x["val"]) for x in forst]
    assert len({x["match"] for x in ut["tips"]}) == len(ut["tips"])                       # fortfarande ett per match
    assert FF.analysera(ROOT, tmp_path, [fil], h, NU + timedelta(hours=7))["tips"] == []   # efter avspark: borta


def test_bara_dagens_matcher_granskas_senare_dagar_tas_pa_matchdagen(tmp_path):
    """Användaren 2026-12-12: lördagens matcher granskas på lördagen, söndagens på söndagen med söndagens odds."""
    from felodds import dashboard  # noqa: F401
    h = historik()
    nu = datetime(2026, 12, 12, 11, 0, tzinfo=timezone.utc)
    idag, imorgon = tmp_path / "a.json", tmp_path / "b.json"
    idag.write_text(json.dumps(matchfil(nu + timedelta(hours=7))), encoding="utf-8")
    d = matchfil(nu + timedelta(hours=26), home="Hull", away="Leeds")
    d["events"][0]["id"] = 78
    imorgon.write_text(json.dumps(d), encoding="utf-8")
    # ett tidigare visat tips och en kombo för söndagen ligger inte kvar
    (tmp_path / FF.RESULTAT).write_text(json.dumps(dict(
        tips=[dict(id="x|1", match="Hull - Leeds", start=(nu + timedelta(hours=26)).isoformat(), val="v", marknad="m")],
        kombos=[dict(id="kombo|x", ben=[dict(start=(nu + timedelta(hours=7)).isoformat()),
                                        dict(start=(nu + timedelta(hours=26)).isoformat())])])), encoding="utf-8")
    ut = FF.analysera(ROOT, tmp_path, [idag, imorgon], h, nu)
    assert [m["match"] for m in ut["matcher"]] == ["Leeds - Hull"]
    assert any("i morgon eller senare" in a for a in ut["avvisade"])
    assert all(t["match"] != "Hull - Leeds" for t in ut["tips"]) and all(k["id"] != "kombo|x" for k in ut["kombos"])
    assert all("Hull - Leeds" not in s["match"] for s in FF.las_bok(tmp_path))       # inget läggs i boken för söndagen
    boken = {s["id"] for s in FF.las_bok(tmp_path)}
    assert all(k["id"] in boken for k in ut["kombos"])                               # en visad kombo finns i boken
    # på söndagen granskas söndagens fil
    ut2 = FF.analysera(ROOT, tmp_path, [imorgon], h, nu + timedelta(hours=20))
    assert [m["match"] for m in ut2["matcher"]] == ["Hull - Leeds"] and not any("i morgon" in a for a in ut2["avvisade"])
