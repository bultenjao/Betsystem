"""DailyFaceoff-läsaren testas mot påhittade sidor i samma format (inget innehåll från sajten i repot)."""
import json
import sys
from pathlib import Path

import pytest

from felodds.dailyfaceoff import malvakts_indata, page_props, read_files, spelar_ej

ROOT = Path(__file__).resolve().parents[1]


def _page(tmp_path, name, props):
    html = ("<html><body><div>innehåll</div><script id=\"__NEXT_DATA__\" type=\"application/json\">"
            + json.dumps({"props": {"pageProps": props}}) + "</script></body></html>")
    p = tmp_path / name
    p.write_text(html, encoding="utf-8")
    return p


def _goalies(tmp_path, wsh_status="Confirmed"):
    return _page(tmp_path, "starting-goalies.html", {"date": "2026-11-27", "data": [dict(
        homeTeamName="Washington Capitals", homeGoalieName="Logan Thompson", homeNewsStrengthName=wsh_status,
        homeNewsDetails="Thompson startar.", awayTeamName="Florida Panthers", awayGoalieName="Sergei Bobrovsky",
        awayNewsStrengthName=None, dateGmt="2026-11-27T20:00:00.000Z")]})


def _lines(tmp_path):
    def pl(name, cat, grp, pos="c", inj=None, gtd=False):
        return dict(name=name, categoryIdentifier=cat, groupIdentifier=grp, positionIdentifier=pos,
                    injuryStatus=inj, gameTimeDecision=gtd)
    players = [pl("Dylan Strome", "ev", "f1"), pl("Dylan Strome", "pp", "pp1", "sk1"),
               pl("Tom Wilson", "ev", "f1", "rw", gtd=True), pl("John Carlson", "ev", "d1", "rd"),
               pl("Logan Thompson", "ev", "g", "g1"), pl("Alex Ovechkin", "oi", "ir", "ir1", inj="out"),
               pl("Nic Dowd", "oi", "ir", "ir2", inj="dtd")]
    return _page(tmp_path, "wsh-lines.html", {"combinations": dict(teamName="Washington Capitals",
                                                                     sourceName="Projected", players=players)})


def test_las_startmalvakter_och_kedjor(tmp_path):
    u = read_files([_goalies(tmp_path), _lines(tmp_path)])
    assert u.starter("WSH")["namn"] == "Logan Thompson" and u.starter("WSH")["status"] == "Confirmed"
    assert u.starter("FLA")["status"] == "okänd"
    assert u.roll("WSH", "Dylan Strome") == "kedja 1, PP1"
    assert u.roll("WSH", "Tom Wilson") == "kedja 1, osäker till matchstart"
    assert spelar_ej(u, "WSH", "Alex Ovechkin") == "skadad/borta (out)"
    assert spelar_ej(u, "WSH", "Nic Dowd") == "utanför uppställningen"          # dtd men inte i någon kedja
    assert spelar_ej(u, "WSH", "Okänd Spelare") == "inte med i DailyFaceoffs uppställning"
    assert spelar_ej(u, "WSH", "Dylan Strome") is None
    assert spelar_ej(u, "FLA", "Sam Reinhart") is None                          # ingen kedjesida för FLA


def test_fel_sida_ger_tydligt_fel(tmp_path):
    p = tmp_path / "x.html"
    p.write_text("<html>ingen data</html>")
    with pytest.raises(ValueError, match="endast HTML"):
        page_props(p)
    u = read_files([_page(tmp_path, "annan.html", {"foo": 1}), p])          # okända/trasiga sidor hoppas över
    assert not u.filer and not u.lag and not u.malvakter


def test_automatisk_hamtning_ar_varsam(tmp_path):
    import io
    from felodds import dfo_hamta as H
    anrop = []

    class Svar(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def oppna(req, timeout=0):
        anrop.append((req.full_url, req.get_header("User-agent")))
        if "boston" in req.full_url:
            raise H.urllib.error.URLError("nere")
        return Svar(b"<html></html>")
    filer = H.hamta(["Boston Bruins", "TOR", "Toronto Maple Leafs"], tmp_path, paus=0, oppna=oppna)
    urls = [u for u, _ in anrop]
    assert urls[0].endswith("/starting-goalies") and len(urls) == 3              # inga dubbletter, bara kvällens lag
    assert all("/teams/" in u and u.endswith("/line-combinations") for u in urls[1:])
    assert all("/api/" not in u and "/cms/" not in u for u in urls)              # spärrat i robots.txt
    assert all(ua.startswith("betsystem-privat-analys") for _, ua in anrop)
    assert len(filer) == 2                                                       # ett fel stoppar inte resten


def test_malvakts_indata():
    rows = [dict(teamAbbrev="WSH", goalieFullName="Logan Thompson", shotsAgainst=30, goalsAgainst=3),
            dict(teamAbbrev="WSH", goalieFullName="Logan Thompson", shotsAgainst=20, goalsAgainst=1),
            dict(teamAbbrev="WSH", goalieFullName="Charlie Lindgren", shotsAgainst=25, goalsAgainst=5),
            dict(teamAbbrev="FLA", goalieFullName="Sergei Bobrovsky", shotsAgainst=30, goalsAgainst=2)]
    sv, gp, team = malvakts_indata(rows, "WSH", "Logan Thompson")
    assert sv == pytest.approx(1 - 4 / 50) and gp == 2 and team == pytest.approx(1 - 9 / 75)
    assert malvakts_indata(rows, "WSH", "Okänd Målvakt") is None


@pytest.mark.skipif(not (ROOT / "data" / "raw" / "moneypuck").exists(), reason="kräver MoneyPuck-filer")
def test_matchdag_utesluter_skadad_spelare(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    import matchdag
    fix = ROOT / "tests" / "fixtures" / "kambi_sample.json"
    matchdag.main([str(fix), "--utdata", str(tmp_path / "ut"), "--ingen-registrering",
                   "--dailyfaceoff", str(_goalies(tmp_path)), str(_lines(tmp_path))])
    last = json.loads((tmp_path / "ut" / "data" / "senaste_matchdag.json").read_text())
    assert last["uppstallning"]["malvakter"].get("WSH") == "Logan Thompson"
    assert any(x.startswith("Alex Ovechkin (WSH)") for x in last["uppstallning"]["uteslutna"])
