"""Fotbollens Matcher under "Alla": alla live överst, kommande per liga, alla avslutade sist (2026-12-19)."""
import re
from pathlib import Path

import pandas as pd
import pytest

from felodds import dashboard as D

SRC = Path(D.__file__).read_text(encoding="utf-8")


def _js(namn):
    i = SRC.index(f"function {namn}(")
    j = SRC.index("\nfunction ", i + 1) if "\nfunction " in SRC[i + 1:] else len(SRC)
    kod = SRC[i:j]
    return kod.split("\n//")[0].split("\ndocument.")[0]


def _html():
    nu = pd.Timestamp.now(tz="UTC").floor("min")
    fler = [dict(kod=k, hemma=h, borta=b, start=nu + pd.Timedelta(minutes=t), p=None)
            for k, h, b, t in (("E1", "Derby County", "Bristol City", -60), ("SP1", "Getafe", "Valencia", -50),
                               ("E1", "Hull City", "Stoke City", 120), ("SP1", "Sevilla", "Betis", 150),
                               ("E1", "Millwall", "Watford", -170))]
    return D._fotboll_matcher(Path("/nonexistent"), None, {}, fler)


def test_gemensamma_delar_finns():
    html = _html()
    assert "id='fmalla-live'" in html and "id='fmalla-slut'" in html and "fmligtag" in html
    assert html.index("fmalla-live") < html.index("class='sektion fmliga'") < html.index("fmalla-slut")


def test_alla_ordnar_live_och_avslutade_oavsett_liga():
    pw = pytest.importorskip("playwright.sync_api")
    js = "const FBLV='betsystem-fbliga';function fbKalla(k){return {};}\n" + "\n".join(
        _js(n) for n in ("fbSvDag", "fbLigaVal", "fbGrupp", "fbOrdna"))
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        sida = b.new_page()
        sida.set_content(f"<body>{_html().replace(' hidden>', '>', 1)}</body>")
        sida.add_script_tag(content=js + "\ndocument.querySelectorAll('.fmk').forEach(k=>{if(k.textContent.includes('Millwall'))k.classList.add('slut');});fbOrdna();")
        lag = lambda sel: sida.eval_on_selector_all(sel + " .fmk", "e=>e.map(x=>x.querySelector('.fmln b').textContent)")
        assert lag("#fmalla-live") == ["Derby County", "Getafe"]
        assert lag("#fmalla-slut") == ["Millwall"]
        assert lag(".fmliga[data-liga='E1']") == ["Hull City"] and lag(".fmliga[data-liga='SP1']") == ["Sevilla"]
        # en vald liga: allt tillbaka i ligans egna delar
        sida.evaluate("localStorage.setItem(FBLV,'E1');fbOrdna()")
        assert lag("#fmalla-live") == [] and lag("#fmalla-slut") == []
        assert sorted(lag(".fmliga[data-liga='E1']")) == ["Derby County", "Hull City", "Millwall"]
        assert sida.eval_on_selector("#fmalla-live", "e=>e.hidden")
        b.close()
