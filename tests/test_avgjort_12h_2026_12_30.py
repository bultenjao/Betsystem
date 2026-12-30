"""Ett rättat spel försvinner från Avgjort 12 timmar efter att matchen är klar (användarens önskemål 2026-12-30)."""
from datetime import datetime, timedelta, timezone

from felodds import dashboard as D

NU = datetime(2026, 12, 31, 18, 0, tzinfo=timezone.utc)


def _p(sport, timmar, status="vann", **kw):
    start = (NU - timedelta(hours=timmar)).isoformat()
    x = dict(typ="singel", sport=sport, status=status, start=start, forst=start, odds=1.8, titel=f"Spel {timmar}", match="A - B",
             kr=80.0 if status == "vann" else -100.0 if status == "forlorade" else None, id=f"{sport}{timmar}", linje=None, over=None,
             faktiskt=None, enhet="", live=None)
    return dict(x, **kw)


def test_hockey_och_fotboll_forsvinner_tolv_timmar_efter_slutet():
    h = D._pagar_html([_p("hockey", 14.5), _p("hockey", 15, "forlorade")], delar="avgjort", nu=NU)      # klar efter 2 h 45 min
    assert "Spel 14.5" in h and "Spel 15" not in h and "1 av 1 gick in" in h and "+80 kr" in h
    f = D._pagar_html([_p("fotboll", 13.5), _p("fotboll", 14.5)], delar="avgjort", nu=NU)               # klar efter 2 h
    assert "Spel 13.5" in f and "Spel 14.5" not in f
    assert D._pagar_html([_p("fotboll", 14.5)], delar="avgjort", nu=NU) == ""


def test_kombon_raknas_fran_sista_benet_och_orattade_ligger_kvar():
    ben = [dict(_p("hockey", t), berattelse=None) for t in (19, 13)]
    k = _p("hockey", 19, typ="kombo", ben=ben)
    assert "Kombo · 2 spel" in D._pagar_html([k], delar="avgjort", nu=NU)
    assert "Väntar på rättning" in D._pagar_html([_p("hockey", 18, "oppen")], delar="avgjort", nu=NU)


def test_webblasaren_gor_samma_sak():
    h = D._pagar_html([_p("fotboll", 5, dubbel=True)], delar="avgjort", nu=NU)
    assert f"data-bort='{(NU + timedelta(hours=9)).isoformat()}'" in h and "data-kr='80'" in h and "data-dubbel" in h
    assert "class='klardel'" in h and "rensaAvgjort();doljStartade()" in D.KASSA_JS
