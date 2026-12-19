"""Statistiksidan (2026-12-06): träffar modellen, uppdelningar per marknad, över/under och liga, en per sport."""
import json

from felodds import dashboard, statistik as ST


def _fotbollsbok(tmp_path, spel):
    (tmp_path / "spelbok_fotboll.json").write_text(json.dumps({"spel": spel}), encoding="utf-8")


def _fspel(i, status, p=0.7, odds=1.6, stat="hornor", familj="fb_hornor_lag", over=False, liga="E0", niva="mojligt",
           registrerad="2026-12-02T10:00:00+00:00", tips=False):
    vinst = {"vann": 100 * (odds - 1), "forlorade": -100.0}.get(status)
    return dict(id=str(i), niva=niva, stat=stat, familj=familj, over=over, liga=liga, odds=odds, p=p, status=status,
                vinst=vinst, registrerad=registrerad, tips=tips, val="X under 4.5 hörnor", insats=100.0)


def test_traffbild_raknar_bara_avgjorda_singlar_i_provperioden(tmp_path):
    _fotbollsbok(tmp_path, [
        _fspel(1, "vann"), _fspel(2, "forlorade"), _fspel(3, None), _fspel(4, "ogiltigt"),
        _fspel(5, "vann", niva="kombo", stat=None, familj=None, over=None),
        _fspel(6, "vann", registrerad="2026-11-20T10:00:00+00:00"),     # före provperioden
    ])
    r = ST.fotbollsrader(tmp_path, "prov")
    assert len(r) == 5
    t = ST.traffbild(r)
    assert t["n"] == 2 and t["vunna"] == 1
    assert abs(t["modell"] - 1.4) < 1e-9 and abs(t["odds"] - 2 / 1.6) < 1e-9
    assert 0 <= t["lag"] < 0.5 < t["hog"] <= 1


def test_ingen_dom_med_fa_spel_och_dom_med_manga():
    lite = dict(n=10, vunna=7, modell=7.0, odds=6.0, lag=0.4, hog=0.9, klasser=[])
    assert ST.dom(lite)[0] == "För tidigt"
    k, n = 30, 100
    lo, hi = ST._wilson(k, n)
    assert ST.dom(dict(n=n, vunna=k, modell=70.0, odds=60.0, lag=lo, hog=hi, klasser=[]))[0] == "Modellen för optimistisk"
    k = 70
    lo, hi = ST._wilson(k, n)
    assert ST.dom(dict(n=n, vunna=k, modell=70.0, odds=60.0, lag=lo, hog=hi, klasser=[]))[0] == "I linje med modellen"


def test_uppdelning_per_marknad_sida_och_liga(tmp_path):
    _fotbollsbok(tmp_path, [
        _fspel(1, "vann", over=True, liga="I1"), _fspel(2, "forlorade", stat="kort", familj="fb_kort_total"),
        _fspel(3, None, liga="D1"), _fspel(4, "vann", niva="kombo", stat=None, familj=None, over=None, liga=None),
    ])
    r = ST.fotbollsrader(tmp_path, "prov")
    marknad = {g["namn"]: g for g in ST.uppdelning(r, lambda x: x["marknad"])}
    assert set(marknad) == {"Hörnor för laget", "Kort i matchen", "Kombos"}
    assert marknad["Hörnor för laget"]["spel"] == 2 and marknad["Hörnor för laget"]["avgjorda"] == 1
    assert marknad["Kort i matchen"]["kr"] == -100 and marknad["Kort i matchen"]["roi"] == -1
    sidor = {g["namn"]: g["spel"] for g in ST.uppdelning([x for x in r if x["over"] is not None], lambda x: x["over"])}
    assert sidor == {True: 1, False: 2}                       # kombon har ingen sida
    ligor = {g["namn"] for g in ST.uppdelning([x for x in r if x["liga"]], lambda x: x["liga"])}
    assert ligor == {"Serie A", "Premier League", "Bundesliga"}
    html = ST.uppdelning_html(r)
    assert "Per marknad" in html and "Över mot under" in html and "Per liga" in html and "Över" in html


def test_hockeyns_bocker_las(tmp_path):
    spel = [dict(tid="2026-12-02T18:00", odds=1.8, insats=100.0, p_modell=0.62, utfall=80.0, status="vann",
                 familj="shots_team", val="Under 27.5", utfallstyp="OT_UNDER", niva="mojligt"),
            dict(tid="2026-12-02T18:05", odds=1.7, insats=100.0, p_modell=0.66, utfall=None, status=None,
                 familj="shots_total", val="Över 58.5", utfallstyp="OT_OVER", niva="mojligt")]
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps({"spel": spel}), encoding="utf-8")
    r = ST.hockeyrader(tmp_path, "prov")
    assert [x["marknad"] for x in r] == ["Lagets skott på mål", "Skott på mål i matchen"]
    assert [x["over"] for x in r] == [False, True] and r[1]["status"] == "oppen"
    assert ST.traffbild(r)["n"] == 1
    assert "Per liga" not in ST.uppdelning_html(r)            # bara NHL: ingen ligatabell


def test_sidan_har_statistik_for_bada_sporterna_och_tekniken_hopfalld(tmp_path):
    (tmp_path / "data").mkdir()
    _fotbollsbok(tmp_path / "data", [_fspel(1, "vann"), _fspel(2, "forlorade")])
    html = dashboard.build(tmp_path, user_dir=tmp_path)
    hockey = html.split("<div class='flik' id='system'>", 1)[1].split("<div id='fotboll'", 1)[0]
    assert "Träffar modellen?" in hockey and "<summary>Teknik</summary>" in hockey
    assert hockey.index("Träffar modellen?") < hockey.index("<summary>Teknik</summary>") < hockey.index("Fyndboken")   # fyndboken under Teknik (2026-12-07)
    fot = html.split("<div id='fotbollstat' hidden>", 1)[1]
    assert "Träffar modellen?" in fot and "<b>1</b> av 2 gick in" in fot and "Fotbollsfilerna" in fot
    assert "Unibet-filerna" not in fot
    assert ".sp-fotboll nav a[href='#system']" not in html
