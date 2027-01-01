"""Sidans nya ordning (plan avsnitt 45): spelen överst, luftigare singelkort, tidslinje, historik och dolda tomma rutor.

Allt här är visning. Vilka spel som väljs ändras inte.
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import dashboard  # noqa: E402
from felodds import fotbollsfiler as FF  # noqa: E402


def tips(start, **kw) -> dict:
    return dict(dict(id="1|fb_hornor_lag|5.5|away|OT_UNDER", liga="I1", home="Cagliari", away="Milan", match="Cagliari - AC Milan",
                     start=start.isoformat(), sida="away", stat="hornor", familj="fb_hornor_lag", linje=5.5, utfallstyp="OT_UNDER",
                     val="AC Milan under 5.5 hörnor", odds=1.71, p=0.76, ev=0.29, traff=8, matcher=10, oddschans=1 / 1.71,
                     tips=True, senaste=[2, 0, 3, 2, 8, 2, 5, 2, 7, 1], vantat=4.1, grans=5.5, over=False), **kw)


def test_rubriken_raknar_de_spel_som_visas():
    # ta, väntar på rättning, avgjorda, pågår (2026-12-30: kommande, pågående och avgjorda skiljs åt)
    assert dashboard._lagestext(0, 0, 0, 0, "Inget spel idag") == "Inget spel idag"
    assert dashboard._lagestext(1, 0, 0, 0, "x") == "1 spel att ta"
    assert dashboard._lagestext(3, 1, 2, 0, "x") == "3 spel att ta · 1 rättas · 2 avgjorda"
    assert dashboard._lagestext(0, 0, 1, 0, "x") == "Inga spel att ta · 1 avgjort"
    assert dashboard._lagestext(0, 0, 0, 2, "x") == ""          # bara det som pågår (visas bredvid)


def test_singelkortet_visar_bedomning_brickor_och_text_pa_hela_bredden():
    nu = datetime.now(timezone.utc)
    html = dashboard._listor_html([tips(nu + timedelta(hours=3))], [])
    assert "<span class='dom gron'>Jämnt underlag</span>" in html and "<article class='tk gron" in html
    # brickorna står äldst till vänster: senaste-listan är nyast först
    varden = re.findall(r"<i class='(in|ut)'>([\d,]+)</i>", html)
    assert [v for _, v in varden] == ["1", "7", "2", "5", "2", "8", "2", "3", "0", "2"]
    assert [k for k, _ in varden].count("ut") == 2                        # 7 och 8 hörnor gick emot ett under 5,5
    assert "<dt>Bedömning</dt><dd>Minst 8 av 10 har gått in</dd>" in html and "Ta inte under" in html and "Spelstopp" not in html
    # de tre talen står kvar (plan avsnitt 39): oddset och modellen på en stapel, träffen som text vid brickorna
    assert "Oddset <b>58 %</b>" in html and "Modellen <b>76 %</b>" in html and "8 av 10 senaste gick in · nyast till höger" in html
    assert "class='o' style='width:58.5%'" in html and "class='m' style='left:58.5%;width:17.5%'" in html
    utan_tal = dashboard._listor_html([tips(nu + timedelta(hours=3), oddschans=0.0)], [])
    assert "class='gap'" not in utan_tal and "8 av 10 senaste · modellen 76%" in utan_tal      # utan odds: talen som text
    assert "inte mot spelbolaget" not in html          # texten är borttagen på användarens begäran (2026-12-07)
    # startelvan osäker: bedömningen blir Avvakta och raden varnar
    osaker = dashboard._listor_html([tips(nu + timedelta(hours=3), startelva="Osäker: bara 7 av 11 ordinarie startar")], [])
    assert "<span class='dom rod'>Avvakta</span>" in osaker and "class='tke varn'" in osaker
    # en startad match ser aldrig ut som ett spel, och utan underlag ritas inga brickor
    assert dashboard._listor_html([tips(nu - timedelta(minutes=5))], []) == ""
    utan = dashboard._listor_html([tips(nu + timedelta(hours=1), senaste=None)], [])
    assert "class='brickor'" not in utan and "AC Milan under 5,5 hörnor" in utan
    kombo = dict(odds=2.4, p=0.5, ev=0.2, ben=[tips(nu + timedelta(hours=2)), tips(nu + timedelta(hours=4), match="A - B")])
    assert "<span class='dom '>Kombo · 2 spel</span>" in dashboard._listor_html([], [kombo])
    assert dashboard._listor_html([], [dict(kombo, ben=[tips(nu - timedelta(hours=1))])]) == ""


def test_spelen_ligger_fore_uppladdningen_som_falls_ihop_nar_filerna_ar_inne(tmp_path):
    nu = datetime.now(timezone.utc)
    (tmp_path / "fotboll_marknad.json").write_text(json.dumps(dict(
        tid=nu.isoformat(), granskade=120, kombos=[], tips=[tips(nu + timedelta(hours=3))],
        matcher=[dict(match="Cagliari - AC Milan", start=(nu + timedelta(hours=3)).isoformat(), marknader=120)])), encoding="utf-8")
    d = dashboard._fotbollsfiler(tmp_path)
    assert d["inne"] and len(d["tips"]) == 1 and "Spel att ta" in d["spel"] and "Spel att ta" not in d["uppladdning"]
    assert "<details class='uladd ett'" in d["uppladdning"] and "1 match granskade" in d["uppladdning"]
    assert "id='ulistaf'" in d["uppladdning"]                              # stegen finns kvar bakom raden
    hel = dashboard._fotbollsfiler_sektion(tmp_path)
    assert hel.index("Spel att ta") < hel.index("id='fotbollsfiler'")
    # när alla analyserade matcher har startat finns samma rad kvar, utan spel
    (tmp_path / "fotboll_marknad.json").write_text(json.dumps(dict(
        tid=nu.isoformat(), granskade=120, kombos=[], tips=[],
        matcher=[dict(match="Cagliari - AC Milan", start=(nu - timedelta(hours=1)).isoformat(), marknader=120)])), encoding="utf-8")
    d = dashboard._fotbollsfiler(tmp_path)
    assert not d["inne"] and "class='uladd ett'" in d["uppladdning"] and "Spel att ta" not in d["spel"]
    # hockeyn: samma uppdelning
    idag = "2026-12-01"
    (tmp_path / "senaste_matchdag.json").write_text(json.dumps(dict(
        datum=idag, antal_filer=6, antal_granskade=1163, felodds=[], granskad=nu.isoformat(),
        tips=[dict(match="A - B", marknad="Skott", val="Pastrnak över 2.5 skott", odds=1.65, p=0.68, ev=0.12, traff=8, matcher=10,
                   oddschans=1 / 1.65)])), encoding="utf-8")
    h = dashboard._hockeyfiler(tmp_path, idag)
    assert h["inne"] and len(h["tips"]) == 1 and "Pastrnak" in h["spel"] and "Pastrnak" not in h["uppladdning"]
    assert "class='uladd ett'" in h["uppladdning"] and "6 matcher granskade" in h["uppladdning"] and "1\u00a0tips" in h["uppladdning"]
    assert not dashboard._hockeyfiler(tmp_path, "2026-12-02")["inne"]      # ny speldag: stegen visas öppet


def test_tomma_matrutor_visas_inte_forran_det_finns_data():
    assert dashboard._slar_vi_marknaden(pd.DataFrame()) == ""
    assert dashboard._fynd_sektion(pd.DataFrame()) == ""
    html = dashboard._slar_vi_marknaden(pd.DataFrame(dict(clv=[0.01, -0.02, 0.03])))
    assert "Slår vi marknaden?" in html and "För tidigt att säga" in html and "Mätta ben: 3 av 300" in html


def test_tidslinjen_visar_bara_det_narmaste_dygnet_och_samlar_samtidiga_starter():
    nu = pd.Timestamp.now(tz="UTC")
    html = dashboard._tidslinje([(nu + pd.Timedelta(hours=1), "Avspark · A - B", "match"), (None, "saknar tid", ""),
                                 (nu - pd.Timedelta(hours=5), "för länge sedan", ""), (nu + pd.Timedelta(hours=30), "i övermorgon", ""),
                                 (nu - pd.Timedelta(minutes=30), "Startelvan <b>väntas</b>", "gor")])
    assert html.index("Startelvan") < html.index("Avspark") and "för länge sedan" not in html and "i övermorgon" not in html
    assert "&lt;b&gt;väntas" in html and html.count("class='tlh ") == 2 and "data-t='" in html
    assert dashboard._tidslinje([]) == ""
    start = nu + pd.Timedelta(hours=4)
    rader = dashboard._samlade_starter({start: {"NYR–CAR"}, start + pd.Timedelta(minutes=1): {"PIT–CBJ"},
                                        start + pd.Timedelta(hours=2): {"UTA–MTL"}}, "Nedsläpp")
    assert [(t, text) for t, text, _ in rader] == [(start, "Nedsläpp · 2 matcher"), (start + pd.Timedelta(hours=2), "Nedsläpp · UTA–MTL")]
    # fotboll: startelvan väntas en timme före avspark för matcher med spel, och uppladdningen föreslås före första oanalyserade
    filer = dict(tips=[tips(start.to_pydatetime())], kombos=[], matcher=[], forsta_oanalyserad=nu + pd.Timedelta(hours=6))
    fot = dashboard._tidslinje_fotboll(filer, pd.DataFrame())
    # avsparken som en ruta med matchen på en egen rad som fylls i live (2026-12-07, som hockeyns nedsläpp)
    assert "Startelvan väntas · Cagliari - AC Milan" in fot and "<span>Avspark</span>" in fot and "data-ftlm=" in fot
    assert "Ladda upp fotbollsfiler" in fot and fot.index("Startelvan väntas") < fot.index("data-ftlm=")
    hockey = dashboard._tidslinje_hockey([dict(home="New York Rangers", away="Carolina Hurricanes", start=start.isoformat())],
                                         dict(inne=False), (nu - pd.Timedelta(hours=10)).strftime("%Y-%m-%d"))
    assert "Nedsläpp" in hockey


def test_historiken_visar_hur_singlar_och_kombos_gick(tmp_path):
    nu = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    singel = tips(nu - timedelta(days=1), niva="felodds", registrerad="2026-12-01T10:00:00+00:00", insats=100.0, status="vann",
                  vinst=71.0, faktiskt=3.0)
    oppen = tips(nu + timedelta(days=1), id="2|x", val="Ipswich Town under 4.5 hörnor", match="Coventry City - Ipswich Town",
                 niva="mojligt", registrerad="2026-12-02T10:00:00+00:00", insats=100.0, status="oppen", vinst=None)
    inte_tips = tips(nu - timedelta(days=1), id="3|x", val="Visas <inte>", tips=False, niva="mojligt", insats=100.0, status="forlorade",
                     vinst=-100.0)
    kombo = dict(id="k1", niva="kombo", odds=2.4, insats=100.0, status="forlorade", vinst=-100.0, registrerad="2026-12-01T10:00:00+00:00",
                 ben=[tips(nu - timedelta(days=1), faktiskt=7.0), tips(nu - timedelta(days=1), match="A - B", val="A under 4.5 hörnor",
                                                                        faktiskt=2.0)])
    FF.spara_bok(tmp_path, [singel, oppen, inte_tips, kombo])
    rader = dashboard._historik_fotboll(tmp_path, [])
    assert sorted(r["typ"] for r in rader) == ["kombo", "singel", "singel"]          # bara det som visats som tips
    html = dashboard._historik_html(rader)
    assert "3 hörnor · odds" in html and "Kombo · 2 spel" in html and "<span>7 hörnor</span>" in html and "<span>2 hörnor</span>" in html and "slutade" not in html
    assert "Visas" not in html and html.index("Ipswich Town") < html.index("AC Milan under 5,5 hörnor")   # nyast först
    assert "1 av 1 gick in" in html and "0 av 1 gick in" in html and "+71 kr" in html and "−100 kr" in html.replace("-", "−")
    assert "För få avgjorda spel" not in html and "class='hrad pkrad1 vann'" in html and "class='hrad pkrad1 oppen'" in html
    assert "säkra" not in html.lower() and "garant" not in html.lower()
    assert "Ingen historik än" in dashboard._historik_html([])
    # systemets spel räknas med 100 kr per spel
    system = dashboard._historik_system([dict(id=1, datum="2026-12-01", typ="singel", odds=1.8, odds_eff=1.8, status="vann", start="",
                                              ben=[dict(match="NYR–CAR", val="Rangers vinner", bolag="Unibet", odds=1.8)])])
    assert system[0]["typ"] == "system" and abs(system[0]["kr"] - 80.0) < 1e-9 and system[0]["status"] == "vann"
    # hockeyns filbok: tips och kombos, inte övriga möjliga felodds
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps(dict(spel=[
        dict(tid="2026-12-01T19:30", beskrivning="x", odds=1.6, insats=100.0, utfall=60.0, status="vann", tips=True, match="BOS - NYR",
             val="Pastrnak över 2.5 skott", start="2026-12-02T00:00:00Z", forklaring="4 skott"),
        dict(tid="2026-12-01T19:30", beskrivning="y", odds=1.4, insats=100.0, utfall=None, status=None, tips=False, match="BOS - NYR",
             val="Ej tips"),
        dict(tid="2026-12-01T19:30", beskrivning="Kombo", odds=2.5, insats=100.0, utfall=None, status=None, niva="kombo",
             ben=[dict(match="BOS - NYR", val="Ben ett", start="2026-12-02T00:00:00Z"), dict(match="TOR - PHI", val="Ben två")])])),
        encoding="utf-8")
    hockey = dashboard._historik_html(dashboard._historik_hockey(tmp_path, []))
    assert "Pastrnak över 2,5 skott" in hockey and "4 skott" in hockey and "Ben ett + Ben två" in hockey and "Ej tips" not in hockey


def test_rattningen_sparar_det_faktiska_antalet(tmp_path):
    h = pd.DataFrame([dict(liga="I1", home="Cagliari", away="Milan", datum=pd.Timestamp("2026-12-01"), hc=6.0, ac=3.0,
                           hy=1.0, ay=2.0, hr=0.0, ar=0.0, hs=10.0, as_=8.0, hst=4.0, ast=3.0, hg=1.0, ag=1.0)])
    start = datetime(2026, 12, 1, 19, 45, tzinfo=timezone.utc)
    FF.spara_bok(tmp_path, [tips(start, insats=100.0, status="oppen", vinst=None),
                            tips(start, id="t", sida=None, familj="fb_hornor_total", linje=8.5, utfallstyp="OT_OVER",
                                 val="Över 8.5 hörnor", odds=1.9, insats=100.0, status="oppen", vinst=None)])
    assert FF.avgor(tmp_path, h, start + timedelta(days=1)) == 2
    bok = {s["id"]: s for s in FF.las_bok(tmp_path)}
    assert bok["1|fb_hornor_lag|5.5|away|OT_UNDER"]["faktiskt"] == 3.0 and bok["1|fb_hornor_lag|5.5|away|OT_UNDER"]["status"] == "vann"
    assert bok["t"]["faktiskt"] == 9.0 and bok["t"]["status"] == "vann"


def test_hela_sidan_har_historikflik_tidslinje_och_ratt_ordning(tmp_path):
    (tmp_path / "data").mkdir()
    nu = datetime.now(timezone.utc)
    (tmp_path / "data" / "fotboll_marknad.json").write_text(json.dumps(dict(
        tid=nu.isoformat(), granskade=120, kombos=[], tips=[tips(nu + timedelta(hours=3))],
        matcher=[dict(match="Cagliari - AC Milan", start=(nu + timedelta(hours=3)).isoformat(), marknader=120)])), encoding="utf-8")
    html = dashboard.build(ROOT, user_dir=tmp_path)
    assert "href='#historik'" in html and "<div class='flik' id='historik'>" in html and "id='fotbollhist' hidden" in html
    assert "'historik','lag'].includes(h)" in html and "ritaTidslinje" in html and "closest('.rmeny button')" in html
    assert "prefers-reduced-motion:reduce" in html and "function glid(" in html
    assert "Mätningen har inte börjat" not in html                          # tomma mätrutor är borta
    assert html.count("id='fotbollhist'") == 1 and html.count("id='unibet'") == 1


def test_alla_tider_visas_i_svensk_tid_aldrig_i_utc(tmp_path):
    """Användarens krav 2026-11-30: svensk tid överallt. Tider sparas i UTC och räknas om vid visning."""
    from felodds.dashboard_matcher import _tid
    assert dashboard._svensk("2026-12-01T19:45:00Z") == "2026-12-01 20:45"              # vintertid: en timme efter UTC
    assert dashboard._svensk("2026-12-01T19:45:00") == "2026-12-01 20:45"               # utan zon = sparad i UTC
    assert dashboard._svensk("2026-07-01T18:00:00+00:00", "%H:%M") == "20:00"            # sommartid: två timmar
    assert dashboard._svensk("2026-12-31T23:30:00Z", "%m-%d") == "01-01"                 # datumet byter i svensk tid
    assert dashboard._svensk(None) == "" and dashboard._svensk("inget datum") == "inget datum"
    assert _tid("2026-12-01T19:45:00Z") == ("20:45", "tis 1 dec") and _tid("2026-12-01T23:30:00")[1] == "ons 2 dec"
    (tmp_path / "data").mkdir()
    html = dashboard.build(ROOT, user_dir=tmp_path)
    assert " UTC" not in html                                                             # inget på sidan anges i UTC
    assert html.count("toLocaleTimeString(") + html.count("toLocaleDateString(") == html.count("Europe/Stockholm'}")


def test_matchkortet_visar_modell_och_marknad_som_tva_staplar_och_en_ruta_per_lag():
    """Plan avsnitt 48: bara visning. Målvaktsraderna står i lagrutan, inte som fyra gula brickor."""
    from felodds.dashboard_matcher import matchkort
    nu = datetime.now(timezone.utc)

    def lag(namn, start, forra, ettan, extra=None):
        return dict(lag=namn, sasong=dict(v=14, f=6, fo=6, poang_pct=0.654), vila_dagar=2, back_to_back=False, matcher_7d=3,
                    form=[dict(datum="2026-11-27", mot="STL", hemma=True, res="V", gm=3, im=1),
                          dict(datum="2026-11-28", mot="LAK", hemma=False, res="FO", gm=2, im=3)],
                    malvakter=[dict(namn=ettan, starter=18, raddning=0.914, raddning_5=0.9)],
                    senaste_starter=[dict(namn=start), dict(namn=forra)], skador=[], spelare=[],
                    signaler=[f"målvaktsbyte senaste matchen: {start} → {forra}", f"ny målvakt jämfört med förra matchen: {start} (Confirmed)"]
                    + (extra or []))
    m = dict(event_id="e1", home="Nashville Predators", away="Ottawa Senators", start=(nu + timedelta(hours=3)).isoformat(),
             lh=3.1, la=3.0, p_goal=0.48, p_elo=0.46, p_cal=0.47, reg_1x2={"1": 0.37, "X": 0.24, "2": 0.39}, over_55=0.52, over_65=0.42,
             p_marknad=0.40, malvakter={"NSH": dict(namn="Juuse Saros", status="Confirmed", raddning=0.914),
                                        "OTT": dict(namn="Samuel <Ersson>", status="Likely", raddning=0.9)},
             rapport=dict(hemma=lag("NSH", "Juuse Saros", "Justus Annunen", "Juuse Saros", ["spelade igår"]),
                          borta=lag("OTT", "Samuel <Ersson>", "Linus Ullmark", "Linus Ullmark"), inbordes=[]))
    html = matchkort(m, pd.DataFrame())
    assert html.count("class='vvrad'") == 2 and "Vår modell" in html and "Marknaden" in html
    assert "47 %" in html and "53 %" in html and "40 %" in html and "60 %" in html
    assert "tror mer på" not in html and "procentenheter)" not in html
    # en rad per lag: form (5 senaste), vila och målvakt (förenklat 2026-12-06)
    assert html.count("class='lrad'") == 2 and "2 dagars vila" in html and html.count("class='fr ") == 4
    assert "<b>Juuse Saros</b> <span class='mvs ok'>bekräftad</span> <small>91,4 %</small>" in html
    assert "<span class='mvs kanske'>trolig</span>" in html and "förra matchen stod" not in html
    assert "Samuel &lt;Ersson&gt;" in html and "<Ersson>" not in html                    # namn ur källan escapas
    assert "målvaktsbyte senaste matchen" not in html and "ny målvakt jämfört" not in html    # inga dubbla målvaktsbrickor
    assert "spelade igår" not in html and "startad" not in html            # back-to-back står i vilan, inte i Att notera
    # matchrapporten har en meny med en del i taget; bara den första visas från början
    # ordning 2026-12-07 kväll (användarens önskemål): Lag, Line up, Spelare, Målvakt, Notera (ej släppta kedjor: tonad knapp)
    assert re.findall(r"data-rd='(\w+)'>", html.split("role='tablist'", 1)[1])[:5] == ["lagen", "uppstallning", "spelare", "malvakter", "notera"]
    assert "class=' ejsl' data-rd='uppstallning'>Line up<small>ej släppt</small>" in html
    assert html.count("class='rdel'") == 5 and html.count("class='rdel' data-rd='lagen'>") == 1 and len(re.findall(r"class='rdel' data-rd='\w+' hidden>", html)) == 4
    assert "<summary>Matchrapport</summary>" in html and "<div class='rinnehall'>" in html and "role='tablist'" in html and "Inbördes i år" in html and "Så räknade vi" not in html and "data-rd='odds'" not in html
    nara = matchkort(dict(m, p_marknad=0.465, start=(nu - timedelta(hours=1)).isoformat()), pd.DataFrame())
    assert "nästan överens" not in nara and "class='nedr' data-start=" in nara
    utan = matchkort(dict(m, p_marknad=None, malvakter={}, rapport=dict(hemma={}, borta={})), pd.DataFrame())
    assert utan.count("class='vvrad'") == 1 and "Marknadens pris saknas." in utan and "class='lrad'" not in utan
    b2b = matchkort(dict(m, rapport=dict(m["rapport"], hemma=dict(m["rapport"]["hemma"], back_to_back=True, signaler=[],
                                                                    skador=[dict(namn="Roman Josi", status="ir")],
                                                                    spelare=[dict(namn="Roman Josi", pos="D", poang_10=6, skott_10=2.1, istid_10=24.0, poang=20)]))), pd.DataFrame())
    assert "Spelade igår" in b2b and "<b>Roman Josi</b><span class='anc ir' title='skadad (IR)'>IR</span>" in b2b and ">Notera<" in b2b
    assert "class='notera'" not in b2b                                       # inte längre en rad på kortet


def test_att_ladda_upp_visar_vilka_matcher_som_ar_inne_per_liga(tmp_path):
    """Plan avsnitt 50: listan över kommande matcher (gratis hos The Odds API) mot de uppladdade filerna. Bara visning."""
    from felodds import kommande as K
    nu = datetime.now(timezone.utc).replace(microsecond=0)
    iso = lambda t: t.isoformat().replace("+00:00", "Z")      # noqa: E731
    anrop = []
    # fotbollsfiler räknas bara på matchdagen (svensk tid): avsparken ska ligga samma svenska dag som nu
    F1, F2 = timedelta(minutes=20), timedelta(minutes=40)
    kvall = datetime.combine(nu.date() + timedelta(days=1), datetime.min.time(), timezone.utc) + timedelta(minutes=30)   # natt UTC

    def events(key, sport):
        anrop.append(sport)
        assert key == "nyckel"
        if sport == K.NHL:
            return [dict(commence_time=iso(kvall), home_team="New York Rangers", away_team="Carolina Hurricanes"),
                    dict(commence_time=iso(kvall + timedelta(hours=1)), home_team="Montréal Canadiens", away_team="Utah Mammoth"),
                    dict(commence_time=iso(nu + timedelta(hours=60)), home_team="A", away_team="B"),            # för långt fram
                    dict(commence_time=iso(nu - timedelta(hours=1)), home_team="C", away_team="D")]             # har startat
        if sport == "soccer_spain_la_liga":
            return [dict(commence_time=iso(nu + F1), home_team="Cagliari", away_team="AC Milan"),
                    dict(commence_time=iso(nu + F2), home_team="Bologna", away_team="AS Roma")]
        if sport == "soccer_epl":
            raise OSError("svarar inte")                                                                       # hoppas över
        return []
    data = tmp_path / "data"
    assert K.uppdatera(tmp_path, nu, events, "nyckel") is True and len(anrop) == 6
    assert K.uppdatera(tmp_path, nu + timedelta(minutes=30), events, "nyckel") is False and len(anrop) == 6   # högst varannan timme
    assert K.uppdatera(tmp_path, nu, events, "") is False
    d = json.loads((data / K.FIL).read_text(encoding="utf-8"))
    assert [m["home"] for m in d["nhl"]] == ["New York Rangers", "Montréal Canadiens"] and list(d["fotboll"]) == ["SP1"]

    def fil(mapp, namn, home, away, start, dag=None):   # fotbollens mapp har uppladdningsdagen, här matchdagen
        dag = dag or (K.svensk_dag(start) if mapp == "odds_fotboll" else f"{start:%Y-%m-%d}")
        (data / mapp / dag).mkdir(parents=True, exist_ok=True)
        skott = [dict(criterion=dict(label="Antal skott på mål av NY Rangers - Inklusive förlängning"))] if mapp == "odds" else []
        (data / mapp / dag / f"{namn}.json").write_text(json.dumps(dict(events=[dict(
            homeName=home, awayName=away, start=iso(start))], betOffers=skott)), encoding="utf-8")
    fil("odds", "1", "NY Rangers", "Carolina Hurricanes", kvall)          # Unibet skriver kortare namn
    fil("odds_fotboll", "2", "Cagliari", "Milan", nu + F1)
    fil("odds_fotboll", "3", "Bologna", "Lazio", nu + F2)                   # fel motståndare: inte samma match
    x = K.las(data)
    assert [m["inne"] for m in x["nhl"]] == [True, False] and [m["inne"] for m in x["fotboll"]["SP1"]] == [True, False]
    assert K.samma_nhl_lag("NY Rangers", "New York Rangers") and not K.samma_nhl_lag("NY Rangers", "New York Islanders")
    hockey = dashboard._att_ladda_upp(data, "hockey")
    assert "Att ladda upp" in hockey and "data-tillmal='unibet'" in hockey and hockey.count("class='alc") == 2
    assert hockey.count("class='alc klar'") == 1 and ">NYR</span>" in hockey and ">CAR</span>" in hockey and ("NHL ikväll" in hockey or "NHL i morgon" in hockey)
    fot = dashboard._att_ladda_upp(data, "fotboll")
    assert "La Liga" in fot and ">Cagliari</span>" in fot and ">AC Milan</span>" in fot and "data-tillmal='fotbollsfiler'" in fot and "Premier League" not in fot
    assert dashboard._att_ladda_upp(tmp_path / "saknas", "hockey") == ""
    # matchlänkarna ur den sparade Unibet-översikten står på raderna som saknas (2026-12-12; listan i uppladdningen är borta)
    (data / "unibet_matcher.json").write_text(json.dumps(dict(matcher=[
        dict(id=41, home="Montreal Canadiens", away="Utah Mammoth", start=iso(kvall + timedelta(hours=1))),
        dict(id=42, home="NY Rangers", away="Carolina Hurricanes", start=iso(kvall))])), encoding="utf-8")
    (data / "unibet_fotboll_matcher.json").write_text(json.dumps(dict(matcher=[
        dict(id=51, home="Bologna", away="Roma", start=iso(nu + F2)),
        dict(id=52, home="Bologna", away="Lazio", start=iso(nu + F2))])), encoding="utf-8")
    hockey = dashboard._att_ladda_upp(data, "hockey")
    assert "event/41.json" in hockey and "event/42.json" not in hockey and hockey.count("alopna") == 1    # inne: ingen länk
    fot = dashboard._att_ladda_upp(data, "fotboll")
    assert "event/51.json" in fot and "event/52.json" not in fot                                         # fel motståndare


def test_historiken_har_filter_och_veckor_och_nedrakning_pa_korten():
    nu = datetime.now(timezone.utc)
    rader = [dashboard._historikrad("singel", "A under 5.5 hörnor", "X - Y", 1.7, "vann", 70.0, nu - timedelta(days=1)),
             dashboard._historikrad("kombo", "B + C", "Z - W", 2.4, "oppen", None, nu + timedelta(hours=2))]
    html = dashboard._historik_html(rader)
    assert "<div class='hlada'>" in html and "class='lgseg htyp'" in html and "data-hf='singel'>Singlar" in html
    assert "data-hu='vann'>Vunna" in html and "data-hu='oppen'>Väntar" in html and "data-hu='forlorade'" not in html
    assert "data-hf='kombo'>Kombos" in html and "data-hf='system'" not in html and "class='hveckor'" in html
    assert "data-typ='singel' data-st='vann'" in html and "data-kr='70.0'" in html and "data-typ='kombo' data-st='oppen'" in html
    assert re.search(r"data-v='\d{4}-\d{2}'", html)
    en = dashboard._historik_html(rader[:1])
    assert "class='hfilter'" not in en and "htyp" not in en                    # en enda sort: inget filter
    kort = dashboard._listor_html([tips(nu + timedelta(hours=3))], [])
    assert "nedr stopp" not in kort and "class='tktid'" in kort    # spelstoppet borttaget, tiden står på lagraden (2026-12-12)


def test_sidan_har_ny_data_svep_och_kassans_fordelning(tmp_path):
    (tmp_path / "data").mkdir()
    html = dashboard.build(ROOT, user_dir=tmp_path)
    assert "<meta name='felodds-byggd' content='" in html and "aria-label='Uppdatera sidan'" in html
    assert "cache:'no-store'" in html and "touchstart" in html and "function ritaHist(" in html and "function ritaNedr(" in html
    assert "data-per='sport'" not in html and "<select name='bolag'" not in html     # Min kassa borttagen 2026-12-06
    assert "function ritaAttLadda(" in html and "function ritaPer(" not in html


def test_att_notera_i_matchrapporten_lag_mot_lag():
    """Att notera (2026-12-07 kväll): en rad per ämne, hemmalaget till vänster och bortalaget till höger, korta värden."""
    from felodds.dashboard_matcher import _att_notera, _notera_celler, _svit
    t = dict(lag="NYI", skador=[dict(namn="Anthony Duclair", status="out", matcher=26, poang=11, istid=12.83),
                                dict(namn="Ryan Pulock", status="dtd")],
             spelare=[dict(namn="Bo Horvat", poang_10=12, poang=20, matcher=25, istid_10=19.0)],
             malvakter=[dict(namn="Ilya Sorokin", starter=20, raddning=0.915, raddning_5=0.904)],
             signaler=["målvaktsbyte senaste matchen: Ilya Sorokin → Semyon Varlamov",
                       "ny målvakt jämfört med förra matchen: Ilya Sorokin (okänd)"], vila_dagar=3, matcher_7d=3, plats_namn="hemma",
             plats=dict(matcher=15, v=6, f=7, fo=2), senaste=dict(matcher=10, v=5, f=4, fo=1, gm=2.6, im=2.8, pp=0.30, bp=0.74),
             sasong=dict(gm=2.9, im=2.8, pp=0.21, bp=0.83),
             form=[dict(res="F"), dict(res="V"), dict(res="V"), dict(res="V")], trolig_start=dict(namn="Ilya Sorokin", status="okänd"))
    c = _notera_celler(t, None)
    assert "<b>Anthony Duclair</b><span class='anc out' title='borta'>borta</span><small>11 p/26</small>" in c["Frånvarande"]
    assert c["Frånvarande"].index("Duclair") < c["Frånvarande"].index("Pulock")            # borta före osäker
    assert "91,5 % · senaste 5: 90,4 %" in c["Målvakt"] and "annan än förra matchen" in c["Målvakt"]
    assert "Semyon Varlamov stod förra matchen" in c["Målvakt"] and "ny målvakt jämfört" not in c["Målvakt"]
    assert "<b>3 dagar</b>" in c["Vila"] and "3 matcher på 7 dagar" in c["Vila"]
    assert "<b>5–4–1</b><small>senaste 10</small>" in c["Form"] and "3 vinster i rad" in c["Form"]
    assert "<b>PP 30 %</b><small>säsong 21 %</small>" in c["Special"] and "<b>Horvat</b><small>12 p/10</small>" in c["I form"]
    html = _att_notera(dict(hemma=t, borta={}), {}, "NYI", "COL", "New York Islanders", "Colorado Avalanche")
    assert html.count("<div class='anr'>") == len(c) and "<div class='anl'>Frånvarande</div>" in html
    assert "Inbördes" not in html                                         # står redan under Lagen
    assert _svit([dict(res="V"), dict(res="F"), dict(res="FO")]) == ""
