"""Användarens beslut 2026-12-19: Serie A skrotas, och kombon räknas i stället för två visade singlar som bildar den."""
import json
from datetime import datetime, timezone

from felodds import dashboard, kommande as K, statistik as S, tips, vecka
from felodds import fotbollsfiler as FF


class _Mod:
    matchbild = False

    def __init__(self, liga):
        self.liga = liga

    def liga_och_lag(self, h, a):
        return self.liga, h, a


def test_serie_a_granskas_inte_och_visas_inte(tmp_path):
    fil = dict(home="Roma", away="Juventus", hemma="Roma", borta="Juventus", offers=[])
    bets, skal = FF.granska(fil, _Mod("I1"))
    assert bets == [] and "Serie A granskas inte" in skal
    assert FF.granska(fil, _Mod("SP1"))[1] is None
    assert "I1" not in K.FOTBOLL and all("serie_a" not in u for _, u in dashboard.FOTBOLLSLISTOR)
    (tmp_path / K.FIL).write_text(json.dumps(dict(nhl=[], fotboll={"I1": [dict(home="Roma", away="Juventus",
                                  start="2026-12-20T19:45:00Z")], "D1": []}, fotboll_startade={"I1": []})), encoding="utf-8")
    d = K.las(tmp_path)
    assert list(d["fotboll"]) == ["D1"] and d["fotboll_startade"] == {}
    assert FF.LIGANAMN["I1"] == "Serie A"        # äldre spel behåller sitt liganamn i statistiken


def _singel(match, val, status, kr):
    return dict(match=match, val=val, tips=True, status=status, vinst=kr, odds=1.8, p=0.65, insats=100,
                registrerad="2026-12-10T12:00:00Z", start="2026-12-10T19:00:00Z", liga="SP1", stat="kort")


def test_kombo_av_visade_singlar_raknas_inte_i_totalen(tmp_path):
    a = _singel("A - B", "Under 4.5 kort i matchen", "forlorade", -100.0)
    b = _singel("C - D", "Under 4.5 kort i matchen", "forlorade", -100.0)
    c = dict(_singel("E - F", "Över 9.5 hörnor", "vann", 80.0), tips=False)        # inte visad som singel
    dubbel = dict(id="k1", niva="kombo", tips=False, match="A - B + C - D", status="forlorade", vinst=-100.0, odds=3.2,
                  p=0.4, insats=100, registrerad=a["registrerad"], start=a["start"], ben=[dict(a), dict(b)])
    egen = dict(dubbel, id="k2", ben=[dict(a), dict(c)], match="A - B + E - F")
    bok = [a, b, c, dubbel, egen]
    singlar = tips.visade_singlar(bok)
    assert tips.ar_dubbel(dubbel, singlar) and not tips.ar_dubbel(egen, singlar) and not tips.ar_dubbel(a, singlar)
    FF.spara_bok(tmp_path, bok)
    rader = S.fotbollsrader(tmp_path, "prov")
    assert [r["dubbel"] for r in rader if r["kombo"]] == [False, False]
    assert [r["dubbel"] for r in rader if not r["kombo"]] == [True, True, False]    # a och b ingår i kombon av två singlar
    assert not tips.raknas_ej(c, tips.tackta_singlar(bok))
    import pandas as pd
    v = vecka.sammanfatta(rader, pd.Timestamp("2026-12-07", tz="UTC"), pd.Timestamp("2026-12-14", tz="UTC"))
    assert v["avgjorda"] == 3 and round(v["kr"]) == -120             # +80 −100 −100: kombon räknas, inte singlarna a och b
    assert "−120 kr" in S.kompakt_html(rader, "Fotboll", "", "fotboll")
    hist = dashboard._historik_fotboll(tmp_path, [])
    html = dashboard._historik_html(hist)
    assert html.count("data-dubbel=1") == 2 and "Kombos" in html     # singlarna står kvar i listan och redovisas för sig
