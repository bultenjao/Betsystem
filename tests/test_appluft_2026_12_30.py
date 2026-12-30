"""Som app på hemskärmen: luft under klockan och över hemstrecket, och inget innehåll bakom menyn (2026-12-30)."""
from felodds import dashboard
from csshjalp import MOBIL, css


def test_topp_meny_och_innehall_raknar_med_klockan_och_hemstrecket():
    assert "@media (display-mode:standalone){:root{--appluft:8px}}" in dashboard.CSS.replace(" {", "{")
    assert "safe-area-inset-top" in css(".topp", "", "padding-top") and "--appluft" in css(".topp", "", "padding-top")
    for valjare in ("nav", ".wrap"):
        v = css(valjare, MOBIL, "padding")
        assert "safe-area-inset-bottom" in v and "--appluft" in v
