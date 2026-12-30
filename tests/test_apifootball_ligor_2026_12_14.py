"""apifootball bara för Championship (2026-12-14, användarens beslut): provet för alla sex ligorna gick ut.

Övriga ligor får enkla matchkort utan livedata, inga anrop och rättning mot football-data som förut."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from felodds import apifootball_ligor as AF, dashboard as D, fotbollsfiler as FF  # noqa: E402
from felodds import livelage as LL, snabbrattning as SR, startelva_live as SL  # noqa: E402

START = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)


def test_standard_ar_championship_och_kan_slas_pa_igen(monkeypatch):
    monkeypatch.delenv("APIFOOTBALL_LIGOR", raising=False)
    assert AF.ligor() == set(AF.ALLA) and AF.har("E0") and not AF.har(None)   # köpt plan sedan 2026-12-19
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "E1")
    assert AF.ligor() == {"E1"} and AF.har("E1") and not AF.har("E0")
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "alla")
    assert AF.ligor() == set(AF.ALLA)
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "e1, E0")
    assert AF.ligor() == {"E1", "E0"}
    wf = (ROOT / ".github/workflows/dagens.yml").read_text(encoding="utf-8")
    assert "APIFOOTBALL_LIGOR: ${{ vars.APIFOOTBALL_LIGOR }}" in wf


def _spel(liga, **k):
    s = dict(id=f"1|{liga}", liga=liga, home="Hemma", away="Borta", match="Hemma FC - Borta FC", stat="hornor",
             familj="fb_hornor_lag", sida="away", linje=4.5, utfallstyp="OT_UNDER", odds=1.7, insats=100.0, status="oppen",
             tips=True, val="Borta FC under 4.5 hörnor", start=START.isoformat().replace("+00:00", "Z"))
    s.update(k)
    return s


def _anropare():
    anrop = []

    def anropa(nyckel, action, **p):
        anrop.append(action)
        return []
    return anropa, anrop


def test_ingen_snabbrattning_eller_startelva_utanfor_championship(tmp_path, monkeypatch):
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "E1")
    data = tmp_path / "data"
    data.mkdir()
    FF.spara_bok(data, [_spel("E0")])
    anropa, anrop = _anropare()
    assert SR.uppdatera(tmp_path, START + timedelta(minutes=130), anropa, "nyckel") == 0 and anrop == []
    (data / "fotboll_marknad.json").write_text(json.dumps(dict(tips=[_spel("E0")])), encoding="utf-8")
    assert SL.uppdatera(tmp_path, START - timedelta(minutes=50), anropa, "nyckel") is False and anrop == []
    FF.spara_bok(data, [_spel("E1")])                       # Championship rättas som förut
    SR.uppdatera(tmp_path, START + timedelta(minutes=130), anropa, "nyckel")
    assert anrop                                            # Championship frågar källan


def test_pagar_har_ingen_livedata_utanfor_championship(tmp_path, monkeypatch):
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "E1")
    FF.spara_bok(tmp_path, [_spel("E0"), _spel("E1", id="2|E1")])
    poster = {p["id"]: p for p in LL.poster(tmp_path, "fotboll", START + timedelta(minutes=30))}
    assert poster["1|E0"]["live"] is None and poster["2|E1"]["live"]
    assert len(LL.pagaende(tmp_path, START + timedelta(minutes=30))["fotboll"]) == 1
    html = D._livedel(dict(poster["1|E0"]))
    assert "Ingen livedata · rättas efter matchen" in html and "data-live" not in html


def test_matcher_ger_enkla_kort_utanfor_championship(tmp_path, monkeypatch):
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "E1")
    start = pd.Timestamp(datetime.now(timezone.utc) + timedelta(hours=3)).floor("min")
    fler = [dict(start=start, hemma="Arsenal", borta="Chelsea", p={"h": (0.5, 0.48), "x": (0.25, 0.26), "b": (0.25, 0.26)}, kod="E0"),
            dict(start=start, hemma="Derby County", borta="Hull City", p={}, kod="E1")]
    html = D._fotboll_matcher(tmp_path, None, {}, fler)
    pl = html[html.index("fmliga' data-liga='E0'"):]
    pl = pl[pl.index("<article"):pl.index("</article>")]
    assert "fmk mk utan" in pl and "data-utan='1'" in pl and "data-hn" not in pl and "fbstat" not in pl and "fmelva" not in pl
    assert "50 %" in pl and "Arsenal" in pl                                                  # 1X2 och lagen står kvar
    ch = html[html.index("fmliga' data-liga='E1'"):]
    ch = ch[ch.index("<article"):ch.index("</article>")]
    assert "data-hn" in ch and "fbstat" in ch                                                # Championship som förut
    assert "('start', 'Startade')" not in html and "data-g='start'" in html
    assert "k.dataset.utan" in D.KASSA_JS and "FBUTAN" in D.KASSA_JS


def test_bevakningen_och_tipskortet_utanfor_championship(monkeypatch):
    import startelva_vakt as V
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "E1")
    nu = START - timedelta(minutes=60)
    tips = [_spel("E0", id="pl"), _spel("E1", id="ch")]
    assert [t["id"] for t in V.kandidater(tips, {}, nu)] == ["ch"]


def test_tidslinjen_vantar_bara_startelva_i_championship(monkeypatch):
    monkeypatch.setenv("APIFOOTBALL_LIGOR", "E1")
    st = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    filer = dict(tips=[dict(start=st, match="Atalanta - Genoa", liga="I1")],
                 kombos=[dict(ben=[dict(start=st, match="Derby County - Hull City", liga="E1")])])
    html = D._tidslinje_fotboll(filer, pd.DataFrame())
    assert "Startelvan väntas · Derby County - Hull City" in html and "Startelvan väntas · Atalanta" not in html
