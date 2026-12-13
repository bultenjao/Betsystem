"""En NHL-fil utan skott på mål räknas inte som inne i Att ladda upp (2026-12-13, användaren: "Allt är inne" fast
filerna från strax efter midnatt bara hade mål, handikapp och vinnare). Bara visning."""
import json
from datetime import datetime, timedelta, timezone

from felodds import dashboard
from felodds import kommande as K


def _fil(data, namn, home, away, start, etiketter):
    d = data / "odds" / f"{start:%Y-%m-%d}"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{namn}.json").write_text(json.dumps(dict(
        events=[dict(homeName=home, awayName=away, start=start.isoformat())],
        betOffers=[dict(criterion=dict(label=x)) for x in etiketter])), encoding="utf-8")


def test_fil_utan_skott_ar_inte_inne(tmp_path):
    nu = datetime.now(timezone.utc).replace(microsecond=0)
    t1, t2 = nu + timedelta(hours=2), nu + timedelta(hours=3)
    (tmp_path / K.FIL).write_text(json.dumps(dict(nhl=[
        dict(home="Carolina Hurricanes", away="Boston Bruins", start=t1.isoformat()),
        dict(home="New York Rangers", away="Columbus Blue Jackets", start=t2.isoformat())])), encoding="utf-8")
    _fil(tmp_path, "1", "Carolina Hurricanes", "Boston Bruins", t1, ["Målskytt - Inklusive förlängning", "Antal mål - Ordinarie tid"])
    _fil(tmp_path, "2", "NY Rangers", "Columbus Blue Jackets", t2, ["Antal skott på mål av NY Rangers - Inklusive förlängning"])
    nhl = K.las(tmp_path)["nhl"]
    assert [(m["inne"], m["tidig"]) for m in nhl] == [(False, True), (True, False)]
    html = dashboard._att_ladda_upp(tmp_path, "hockey")
    assert html.count("class='alc klar'") == 1 and "Utan skott" in html
    # en ny fil med skottlinjerna gör matchen inne
    _fil(tmp_path, "3", "Carolina Hurricanes", "Boston Bruins", t1, ["Antal skott på mål av Boston Bruins - Inklusive förlängning"])
    assert all(m["inne"] for m in K.las(tmp_path)["nhl"])


def test_tiden_far_plats_for_veckodag():
    assert ".alc{display:grid;grid-template-columns:5.6em minmax(0,1fr) auto;" in dashboard.CSS
