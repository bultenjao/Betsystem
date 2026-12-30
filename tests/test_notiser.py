"""Notiser till telefonen och sidans nya delar (plan avsnitt 53). Bara information."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from felodds import dashboard, notiser  # noqa: E402

AMNE = "testamne_" + "x" * 20
NU = datetime(2026, 12, 2, 18, 30, tzinfo=timezone.utc)          # onsdag 19:30 svensk tid: inom användarens tider


def iso(t):
    return t.isoformat().replace("+00:00", "Z")


def lage(tmp_path):
    d = tmp_path
    (d / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[dict(
        id="1|fb_hornor_lag|4.5|away|OT_UNDER", match="Coventry City - Ipswich Town", val="Ipswich Town under 4.5 hörnor",
        odds=1.68, lagsta_odds=1.49, start=iso(NU + timedelta(hours=2)))], kombos=[])), encoding="utf-8")
    (d / "senaste_matchdag.json").write_text(json.dumps(dict(tips=[dict(
        match="Anaheim Ducks - Minnesota Wild", val="Under 27.5", marknad="Antal skott på mål av Minnesota Wild - Inklusive förlängning",
        odds=1.77, lagsta_odds=1.59, start=iso(NU + timedelta(hours=8)))], tipskombos=[])), encoding="utf-8")
    return d


def test_forsta_gangen_skickas_inget_gammalt_och_sedan_bara_nytt(tmp_path):
    d, skickade = lage(tmp_path), []

    def oppna(req, timeout=None):
        skickade.append((dict(req.header_items()), req.data.decode("utf-8")))
        class Svar:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        return Svar()
    assert notiser.kor(d, NU, AMNE, oppna) == 0 and skickade == []                 # första gången: bokförs bara
    (d / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[dict(
        id="2|fb_kort_total|4.5||OT_UNDER", match="Manchester City - Leeds", val="Under 4.5 kort i matchen", odds=1.62,
        lagsta_odds=1.53, start=iso(NU + timedelta(hours=3)))], kombos=[])), encoding="utf-8")
    assert notiser.kor(d, NU, AMNE, oppna) == 1
    rubriker, text = skickade[-1]
    assert text.startswith("1.62 · Manchester City–Leeds · avspark") and "ta inte under 1.53" in text
    assert rubriker["Title"].startswith("=?UTF-8?B?") or rubriker["Title"].startswith("Ny singel")
    assert rubriker["Tags"] == "dart,soccer" and AMNE not in text
    assert notiser.kor(d, NU, AMNE, oppna) == 0                                      # redan skickad
    # utanför användarens tider väntar notisen
    (d / "senaste_matchdag.json").write_text(json.dumps(dict(tips=[dict(match="A - B", val="Pastrnak över 2.5 skott", marknad="x",
                                                                        odds=1.6, lagsta_odds=1.5, start=iso(NU + timedelta(hours=9)))])),
                                             encoding="utf-8")
    natt = datetime(2026, 12, 3, 1, 0, tzinfo=timezone.utc)
    assert notiser.kor(d, natt, AMNE, oppna) == 0 and notiser.kor(d, NU, AMNE, oppna) == 1
    # ingen notis inkopplad: händelserna bokförs så att en senare inkoppling inte skickar gamla
    (d / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[dict(id="3", match="C - D", val="Över 3.5 hörnor", odds=1.5,
                                                                       lagsta_odds=1.4, start=iso(NU + timedelta(hours=1)))])),
                                            encoding="utf-8")
    n = len(skickade)
    assert notiser.kor(d, NU, "", oppna) == 1 and len(skickade) == n and notiser.kor(d, NU, AMNE, oppna) == 0


def test_avgjorda_tips_paminnelse_och_morgonsammanfattning(tmp_path):
    d = lage(tmp_path)
    assert notiser.handelser(d, NU)                         # nya singlar finns
    (d / "spelbok_fotboll.json").write_text(json.dumps(dict(spel=[
        dict(id="1", tips=True, val="Ipswich Town under 4.5 hörnor", status="vann", vinst=68.0, start=iso(NU - timedelta(hours=20))),
        dict(id="2", tips=False, val="Inte tips", status="forlorade", vinst=-100.0, start=iso(NU - timedelta(hours=20)))])), encoding="utf-8")
    (d / "kommande.json").write_text(json.dumps(dict(tid=iso(NU), nhl=[
        dict(home="Anaheim Ducks", away="Minnesota Wild", start=iso(datetime(2026, 12, 3, 3, 0, tzinfo=timezone.utc)))], fotboll={})),
        encoding="utf-8")
    h = {x["nyckel"].split("|")[0]: x for x in notiser.handelser(d, NU)}
    assert h["avgjord"]["titel"] == "Gick in · Ipswich Town under 4,5 hörnor" and h["avgjord"]["text"] == "+68 kr"
    assert h["avgjord"]["taggar"] == "white_check_mark" and "Inte tips" not in json.dumps(h)
    assert "1 av kvällens 1 NHL-matcher" in h["paminn"]["text"]                       # 19:30 svensk tid, inget uppladdat
    assert "I går: 1 av 1 tips gick in (+68 kr)" in h["morgon"]["text"]
    tidigt = datetime(2026, 12, 2, 7, 0, tzinfo=timezone.utc)                          # 08:00 svensk tid
    assert not {x["nyckel"].split("|")[0] for x in notiser.handelser(d, tidigt)} & {"paminn", "morgon"}


def test_titeln_skickas_med_svenska_tecken(monkeypatch):
    from felodds import fynd
    fangat = []

    def oppna(req, timeout=None):
        fangat.append(dict(req.header_items()))
        class Svar:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        return Svar()
    assert fynd.skicka(AMNE, "Startelvan är ute", "text", oppna)
    assert fangat[-1]["Title"].startswith("=?UTF-8?B?")
    assert fynd.skicka(AMNE, "Betsystem", "text", oppna) and fangat[-1]["Title"] == "Betsystem"


def test_sidan_rubriker_elva_ligor_och_morgonrad(tmp_path):
    x = dict(val="Under 27.5", marknad="Antal skott på mål av Minnesota Wild - Inklusive förlängning")
    assert dashboard._rubrik(x) == "Minnesota Wild under 27,5 skott på mål"
    assert dashboard._rubrik(dict(val="Över 58.5", marknad="Antal skott på mål - Inklusive förlängning")) == "Över 58,5 skott på mål i matchen"
    assert dashboard._rubrik(dict(val="Ipswich Town under 4.5 hörnor")) == "Ipswich Town under 4,5 hörnor"
    elva = dashboard._elvarad("Ipswich: startelvan inte ute än. Brukar starta: A, B, C")
    assert "startelvan inte ute än</summary>" in elva and "Brukar starta: A, B, C" in elva and "<details class='elva'>" in elva and "A, B, C" in elva
    assert dashboard._elvarad("Osäker: bara 7 av 11 ordinarie startar") == "<div>Osäker: bara 7 av 11 ordinarie startar</div>"
    nu = datetime.now(timezone.utc)
    rader = [dashboard._historikrad("singel", "X", "A - B", 1.7, "vann", 70.0, nu - timedelta(days=1)),
             dashboard._historikrad("singel", "Y", "C - D", 1.6, "forlorade", -100.0, nu - timedelta(days=1))]
    rad = dashboard._morgonrad(rader, tmp_path, "fotboll")
    assert "I går: <b>1 av 2</b> tips gick in" in rad and "−30 kr" in rad.replace("-", "−")
    (tmp_path / "data").mkdir()
    html = dashboard.build(ROOT, user_dir=tmp_path)
    assert "Allsvenskan" not in html and "Ingen match inom 24 timmar" not in html
    assert "al.dataset.sport==='hockey'?tim>=18" in html


def test_fotbollssidan_sager_inte_att_modellen_saknas_nar_inget_jamforts(tmp_path):
    from felodds import databas as DB
    from felodds.fotboll import DB_NAMN
    con = DB.connect(tmp_path / DB_NAMN)
    con.execute("INSERT INTO dagens_analys VALUES (?,?,?,?,?,?)", ("2026-12-01", 1, 0, 0, 0, ""))
    con.commit()
    con.close()
    html, _ = dashboard._fotboll_html(tmp_path)
    assert "Modellen saknas" not in html and "<h1>Inget spel idag</h1>" in html


def test_testnotisen_skickas_utan_att_amnet_skrivs_ut(capsys):
    sys.path.insert(0, str(ROOT / "scripts"))
    import moln
    fangat = []

    def oppna(req, timeout=None):
        fangat.append(req.data.decode("utf-8"))
        class Svar:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        return Svar()
    assert "notistest" in moln.LAGEN
    assert moln.notistest(AMNE, oppna) == 0 and "Notiserna fungerar" in fangat[-1]
    assert moln.notistest("kort", oppna) == 1 and len(fangat) == 1
    assert AMNE not in capsys.readouterr().out


def test_ntfy_konto_och_tak_syns_i_resultatet(tmp_path, monkeypatch, capsys):
    import io
    import urllib.error
    from felodds import fynd
    sys.path.insert(0, str(ROOT / "scripts"))
    import moln
    rubriker = []

    def tak(req, timeout=None):
        rubriker.append(dict(req.header_items()))
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b""))
    token = "tk_" + "a" * 29
    monkeypatch.setenv("NTFY_TOKEN", token)
    fil = tmp_path / "notistest.json"
    assert moln.notistest(AMNE, tak, spara=fil) == 1
    assert rubriker[-1]["Authorization"] == f"Bearer {token}"
    sparat = json.loads(fil.read_text(encoding="utf-8"))
    assert sparat["ok"] is False and "429" in sparat["orsak"] and sparat["token"] is True and sparat["langd"] == len(AMNE)
    assert AMNE not in fil.read_text(encoding="utf-8") and token not in fil.read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert AMNE not in out and token not in out
    monkeypatch.setenv("NTFY_TOKEN", "inte en nyckel")
    assert moln.notistest(AMNE, tak) == 1 and "Authorization" not in rubriker[-1]
    assert moln.notistest("", tak, spara=fil) == 1 and json.loads(fil.read_text())["orsak"] == "NTFY_TOPIC saknas"


def test_exempel_pa_varje_sorts_notis():
    sys.path.insert(0, str(ROOT / "scripts"))
    import moln
    titlar = [t for t, _ in notiser.exempel()]
    for t in ("Ny singel · Minnesota Wild", "Ny kombo · ", "Ny singel · Ipswich", "Startelvan är ute · ", "Gick in · ",
              "Gick inte in · ", "Dags att ladda upp", "God morgon"):
        assert any(x.startswith(t) for x in titlar), t
    assert any("fynd" in t for t in titlar) and any("nyheter" in t for t in titlar)
    fangat = []

    def oppna(req, timeout=None):
        fangat.append(dict(req.header_items()))
        class Svar:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        return Svar()
    assert moln.notisexempel(AMNE, oppna) == 0 and len(fangat) == len(titlar) and "notisexempel" in moln.LAGEN


def test_nedslapp_i_hockeyn_och_avspark_i_fotbollen():
    texter = dict(notiser.exempel())
    hock = next(v for k, v in texter.items() if k.startswith("Ny singel · Minnesota"))
    fot = next(v for k, v in texter.items() if k.startswith("Ny singel · Ipswich"))
    assert "nedsläpp 03:30" in hock and "avspark" not in hock and "avspark 21:30" in fot


def test_bedomningen_far_ett_skal_i_ord():
    from felodds.tips import i_ord, varfor
    pit = dict(traff=7, matcher=10, senaste=[41, 29, 28, 33, 27, 33, 17, 36, 33, 19], grans=27.5, over=True)
    _, bed = i_ord(pit)
    assert bed == "Blandat underlag"
    assert varfor(pit, bed) == ("Blandat underlag: 7 av 10 senaste gick in, och jämnt underlag kräver minst 8 av 10. "
                                "Missarna: 27, 17 och 19. 17 och 19 låg långt under linjen.")
    jamn = dict(traff=9, matcher=10, senaste=[4, 6, 2, 3, 4, 1, 3, 2, 4, 3], grans=4.5, over=False)
    assert varfor(jamn, i_ord(jamn)[1]).startswith("Jämnt underlag: 9 av 10")
    sv = dict(traff=7, matcher=10, senaste=[30, 31, 29, 35, 20, 18, 33, 40, 19, 32], grans=27.5, over=True)
    assert varfor(sv, i_ord(sv)[1]).startswith("Svängigt underlag: tre av missarna (20, 18 och 19)")
    assert varfor(pit, "Avvakta", elva_osaker=True) == "Avvakta: flera ordinarie spelare saknas i startelvan."
    kort = dashboard._tipskort(1, dict(pit, match="St Louis Blues - Pittsburgh Penguins", odds=1.92, p=0.64, oddschans=0.52,
                                       val="Över 27.5", marknad="Antal skott på mål av Pittsburgh Penguins - Inklusive förlängning"))
    # en sak per rad med etikett (2026-12-08): bedömningen och skälet, sedan träffen, de tre senaste, missarna
    assert "<dl class='tkdl'><div><dt>Bedömning</dt><dd>Jämnt underlag kräver minst 8 av 10, här 7 av 10</dd></div>" in kort
    assert "<dt>Tre senaste</dt><dd>28, 29 och 41 · alla på rätt sida</dd>" in kort      # äldst först, som brickorna
    assert "<dt>Missarna</dt><dd>19, 17 och 27 (två långt under linjen)</dd>" in kort
    assert "Senaste matcherna</dt>" not in kort      # träffen står redan under brickorna
    assert "Har gått in i" not in kort and "tkv" not in kort


def test_fotbollens_matchtotal_far_kravet_i_sin_egen_skala_och_ny_data_syns():
    from felodds.tips import i_ord, varfor
    kort = dict(traff=14, matcher=20, senaste=[], grans=4.5, over=False)
    assert varfor(kort, i_ord(kort)[1]) == "Blandat underlag: 14 av 20 senaste gick in, och jämnt underlag kräver minst 16 av 20."
    rs = dict(traff=8, matcher=10, senaste=[2, 14, 7, 8, 2, 5, 7, 5, 9, 7], grans=3.5, over=True)
    assert varfor(rs, i_ord(rs)[1]).startswith("Jämnt underlag: 8 av 10")
    html = dashboard.build(ROOT, user_dir=ROOT / "tests" / "_finns_inte")
    assert "class='laddaom'" in html and "knapp.classList.add('ny')" in html and "setInterval(kolla,12e4)" in html and "nydata" not in html
