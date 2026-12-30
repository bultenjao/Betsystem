"""Slår upp regler i felodds/stil.css på selektor, så att testerna inte beror på radbrytningar och ordning."""
import re

from felodds import dashboard


def _regler(css: str, media: str = ""):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    i = 0
    while (o := css.find("{", i)) >= 0:
        huvud, djup, j = css[i:o].strip(), 1, o + 1
        while djup:
            djup += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        kropp = css[o + 1:j - 1]
        if huvud.startswith("@media"):
            yield from _regler(kropp, re.sub(r"\s+", "", huvud[6:]))
        elif not huvud.startswith("@"):
            for sel in re.split(r",(?![^(]*\))", huvud):
                yield media, re.sub(r"\s+", " ", sel.strip()), kropp
        i = j


def css(selektor: str, media: str = "", egenskap: str | None = None):
    """Alla egenskaper för selektorn (senare regler vinner), eller en av dem. Tomt när regeln saknas."""
    ut: dict = {}
    for m, s, kropp in _regler(dashboard.CSS):
        if s == selektor and m == re.sub(r"\s+", "", media):
            ut.update(d.split(":", 1) for d in (x.strip() for x in kropp.split(";")) if ":" in d)
    return ut if egenskap is None else ut.get(egenskap, "")


MOBIL, DATOR = "(max-width:640px)", "(min-width:900px)"
