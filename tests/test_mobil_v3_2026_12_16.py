"""Mobil v3 (2026-12-16): tätare Matcher-flik, historikrader över hela bredden och kombobenens antal i hockeyn."""
import json

import pandas as pd

from felodds import dashboard, livelage


def _mobil_v3() -> str:
    css = dashboard.CSS
    i = css.index("/* Mobil v3")
    return css[i:]


def test_mobil_v3_finns_och_galler_bara_mobilen():
    v3 = _mobil_v3()
    assert v3.lstrip().splitlines()[1].startswith("@media (max-width:640px)")
    for regel in (".nlv .nlk{", "details.rapport .rmeny,.kvstat .rmeny{", ".nllagval{", ".mvkort{",
                  ".hrad .hmid{display:contents}", ".pkben .pkm,.pkben .pkl{margin-left:0}", ".lgseg button{flex:1 1 0"):
        assert regel in v3, regel


def test_historikraden_har_marken_utanfor_rubriken():
    import inspect
    kod = inspect.getsource(dashboard)
    assert "<div class='hmid'>{_hmarken(r)}<b>{E(r['titel'])}</b>" in kod


def test_kombobenen_far_antal_och_lage_fran_singeln(tmp_path):
    ben1 = dict(match="Pittsburgh Penguins - Tampa Bay Lightning", home="Pittsburgh Penguins", away="Tampa Bay Lightning",
                marknad="Spelare som gör minst 1 poäng - Inklusive förlängning",
                val="Janis Jérôme Moser Spelare som gör minst 1 poäng - Inklusive förlängning Nej", odds=1.33,
                utfallstyp="OT_NO", deltagare="Janis Jérôme Moser", linje=1.0, start="2026-12-16T00:00:00Z",
                familj="player_points")
    ben2 = dict(match="Nashville Predators - Seattle Kraken", home="Nashville Predators", away="Seattle Kraken",
                marknad="Antal skott på mål av Seattle Kraken - Inklusive förlängning", val="Under 25.5", odds=1.8,
                utfallstyp="OT_UNDER", linje=25.5, start="2026-12-16T01:00:00Z", familj="shots_team", lag="away")
    singel1 = dict(ben1, tips=True, status="forlorade", utfall=-100.0,
                   forklaring="J.J. Moser: 1 poang (TBL 2–6 PIT (REG, ordinarie tid 2–6); NHL)")
    singel2 = dict(ben2, tips=True, status="forlorade", utfall=-100.0, forklaring="31 skott på mål (SEA 8–2 NSH (REG, ordinarie tid 8–2); NHL)")
    kombo = dict(niva="kombo", kalla="filkombo", status="forlorade", utfall=-100.0, odds=2.39, ben=[ben1, ben2],
                 forklaring="Janis Jérôme Moser Spelare som gör minst 1 poäng - Inklusive förlängning Nej: forlorade")
    (tmp_path / "spelbok_mojliga.json").write_text(json.dumps({"spel": [singel1, singel2, kombo]}), encoding="utf-8")
    poster = livelage.poster(tmp_path, "hockey", nu=pd.Timestamp("2026-12-16T08:00Z"))
    k = next(p for p in poster if p["typ"] == "kombo")
    fakta = {b["titel"]: (b["faktiskt"], b["status"]) for b in k["ben"]}
    assert all(st == "forlorade" for _, st in fakta.values())
    assert sorted(f for f, _ in fakta.values()) == [1.0, 31.0]
