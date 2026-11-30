"""Bevakningen av startelvan inför matcher med singlar (plan avsnitt 46). Bara information; inga spel ändras."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import startelva_vakt as V  # noqa: E402

NU = datetime(2026, 12, 1, 18, 55, tzinfo=timezone.utc)


def tips(minuter, id_="a", match="Coventry City - Ipswich Town"):
    return dict(id=id_, match=match, start=(NU + timedelta(minutes=minuter)).isoformat().replace("+00:00", "Z"))


def skriv_lage(mapp, tipsen, elvor=None):
    data = Path(mapp) / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "fotboll_marknad.json").write_text(json.dumps(dict(tips=tipsen)), encoding="utf-8")
    (data / "fotboll_startelva.json").write_text(json.dumps(dict(spel=elvor or {})), encoding="utf-8")


def test_kandidater_ar_singlar_med_avspark_snart_som_saknar_startelva():
    alla = [tips(65), tips(200, "b"), tips(-5, "c"), tips(1, "d"), tips(30, "e"), dict(id="trasig"), tips(40, "f")]
    elvor = dict(e=dict(lag=[dict(lag="X", ute=True)]), f=dict(lag=[dict(lag="X", ute=True), dict(lag="Y", ute=False)]),
                 a=dict(lag=[dict(lag="Ipswich", ute=False, brukar=["A"])]))
    assert [t["id"] for t in V.kandidater(alla, elvor, NU)] == ["f", "a"]          # närmast avspark först
    assert V.kandidater(alla, {}, NU, horisont=20) == []
    assert V.ute(dict(lag=[dict(ute=True)])) and not V.ute(dict(fel="x")) and not V.ute(None) and not V.ute(dict(lag=[]))


def test_utan_singel_gors_inget_och_filerna_las_fran_grenen_data(tmp_path, monkeypatch, capsys):
    anrop = []

    def api(metod, sokvag, token, kropp=None, ra=False, **kw):
        anrop.append((metod, sokvag, kropp))
        assert token == "hemlig-token"
        if "fotboll_marknad.json" in sokvag:
            return 200, json.dumps(dict(tips=[tips(300)]))
        return 404, ""
    assert V.hamta_fil("agare/repo", "fotboll_marknad.json", "hemlig-token", api) and V.hamta_fil("agare/repo", "saknas.json", "hemlig-token", api) is None
    assert anrop[0] == ("GET", "agare/repo/contents/data/fotboll_marknad.json?ref=data", None)
    tipsen, elvor = V.las_lage("agare/repo", "hemlig-token", tmp_path, lambda repo, namn, token: V.hamta_fil(repo, namn, token, api))
    assert len(tipsen) == 1 and elvor == {} and V.kandidater(tipsen, elvor, NU) == []
    # starten av ett arbetsflöde: rätt adress, och bara svaret 204 räknas
    assert V.starta("agare/repo", "hemlig-token", "dagens.yml", dict(lage="inkorg"),
                    lambda m, s, t, kropp=None, **kw: (anrop.append((m, s, kropp)), (204, ""))[1]) is True
    assert anrop[-1] == ("POST", "agare/repo/actions/workflows/dagens.yml/dispatches", dict(ref="main", inputs=dict(lage="inkorg")))
    assert V.starta("agare/repo", "hemlig-token", "startelva.yml", None, lambda *a, **kw: (403, "")) is False
    # utan token eller repo: ingen bevakning och inget fel
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert V.main(["kolla"]) == 0 and capsys.readouterr().out.strip() == "bevaka=nej"
    assert V.be_om_vakt(tmp_path, NU) is False


def test_den_vanliga_korningen_ber_om_bevakning_bara_nar_en_singel_ar_nara(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "agare/repo")
    monkeypatch.setenv("GH_TOKEN", "hemlig-token")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    skriv_lage(tmp_path, [tips(65)])
    assert V.be_om_vakt(tmp_path, NU, lambda *a, **kw: True) is False        # utanför GitHubs körningar startas inget
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    startade = []
    starta = lambda repo, token, flode, *a, **kw: (startade.append((repo, flode)), True)[1]   # noqa: E731
    skriv_lage(tmp_path, [tips(300)])
    assert V.be_om_vakt(tmp_path, NU, starta) is False and startade == []
    skriv_lage(tmp_path, [tips(65)])
    assert V.be_om_vakt(tmp_path, NU, starta) is True and startade == [("agare/repo", "startelva.yml")]
    skriv_lage(tmp_path, [tips(65)], dict(a=dict(lag=[dict(lag="Ipswich", ute=True, ordinarie=9, startar=8, saknas=["X"])])))
    assert V.be_om_vakt(tmp_path, NU, starta) is False and len(startade) == 1     # elvan finns redan: ingen bevakning


def test_bevakningen_vantar_in_matchen_och_startar_korningen_nar_elvan_kommer(tmp_path):
    skriv_lage(tmp_path, [tips(65)])                      # avspark 20:00, första frågan 19:28
    klocka = [NU]
    sovit, fragor, starter, logg = [], [], [], []

    def sov(s):
        sovit.append(s)
        klocka[0] += timedelta(seconds=s)

    def uppdatera(mapp, now):
        fragor.append(now)
        if len(fragor) >= 3:                              # källan har elvan vid tredje frågan
            skriv_lage(mapp, [tips(65)], dict(a=dict(lag=[dict(lag="Ipswich", ute=True, ordinarie=9, startar=8, saknas=["X"])])))
    n = V.vakta(tmp_path, uppdatera, lambda: (starter.append(klocka[0]), True)[1], nu=lambda: klocka[0], sov=sov, skriv=logg.append)
    assert n == 1 and len(starter) == 1 and len(fragor) == 3
    assert sovit[0] == 33 * 60 and fragor[0] == NU + timedelta(minutes=33)            # väntade till 32 minuter före avspark
    assert fragor[2] - fragor[0] == timedelta(seconds=2 * V.PAUS_S)                   # sedan var fjärde minut
    assert starter[0] == fragor[2] and any("Väntar till 19:28" in rad for rad in logg)
    assert "hemlig" not in " ".join(logg)


def test_bevakningen_slutar_vid_avspark_och_talar_fel_fran_kallan(tmp_path):
    skriv_lage(tmp_path, [tips(20), tips(500, "sen")])
    klocka, fragor, starter = [NU], [], []

    def sov(s):
        klocka[0] += timedelta(seconds=s)

    def uppdatera(mapp, now):
        fragor.append(now)
        raise OSError("källan svarar inte")
    assert V.vakta(tmp_path, uppdatera, lambda: (starter.append(1), True)[1], nu=lambda: klocka[0], sov=sov, skriv=lambda x: None) == 0
    assert starter == [] and 4 <= len(fragor) <= 5 and fragor[-1] < NU + timedelta(minutes=18)   # slutar två minuter före avspark
    # elvan kommer, men den vanliga körningen går inte att starta direkt: nytt försök
    skriv_lage(tmp_path, [tips(20)])
    klocka[0], forsok = NU, []

    def uppdatera2(mapp, now):
        skriv_lage(mapp, [tips(20)], dict(a=dict(lag=[dict(lag="Ipswich", ute=True)])))
    def starta():
        forsok.append(klocka[0])
        return len(forsok) >= 2
    assert V.vakta(tmp_path, uppdatera2, starta, nu=lambda: klocka[0], sov=sov, skriv=lambda x: None) == 1 and len(forsok) == 2


def test_arbetsflodet_hamtar_inga_odds_och_far_bara_starta_korningar():
    text = (ROOT / ".github" / "workflows" / "startelva.yml").read_text(encoding="utf-8")
    assert "ODDS_API_KEY" not in text and "contents: read" in text and "actions: write" in text
    assert "steps.kolla.outputs.bevaka == 'ja'" in text and "github.event." not in text
    huvud = (ROOT / ".github" / "workflows" / "dagens.yml").read_text(encoding="utf-8")
    assert "actions: write" in huvud and "GH_TOKEN: ${{ github.token }}" in huvud
