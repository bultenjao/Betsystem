"""Vinstchans live och momentum i fotboll, och samma liveläge som hockeyn (plan avsnitt 58, 2026-12-07)."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from felodds import dashboard as D
from felodds import fotboll_live as FL

ROT = Path(__file__).resolve().parents[1]


def test_lambdas_ateskapar_marknaden():
    lh, la = FL.lambdas(0.50, 0.25, 0.52, 2.6)
    h, _, a = FL.utfall_poisson(lh, la)
    assert abs(h - a - 0.25) < 1e-4
    assert abs((1 - FL._pois_cdf(2, lh + la)) - 0.52) < 1e-4
    # utan över/under används ligans snitt för totalen
    lh2, la2 = FL.lambdas(0.50, 0.25, None, 2.6)
    assert abs(lh2 + la2 - 2.6) < 1e-6


def test_a_ar_poisson_pa_tiden_kvar():
    p = FL.vinst_a(1.5, 1.1, 0, 0, 0)
    q = FL.utfall_poisson(1.5, 1.1)
    assert np.allclose(p, q, atol=1e-6)
    assert FL.vinst_a(1.5, 1.1, 90, 2, 1) == pytest.approx((1.0, 0.0, 0.0), abs=1e-9)


def test_baklanges_med_konstant_takt_ger_samma_som_a():
    n = FL.MAXMAL + 1
    rh, ra = np.full((n, n), 1.4 / 90), np.full((n, n), 1.0 / 90)
    s = FL.baklanges(lambda m: (rh, ra), 0.0, 1.4, 1.0, [(0, 0, 0), (60, 1, 0)])
    assert np.allclose(s[(0, 0, 0)], FL.vinst_a(1.4, 1.0, 0, 0, 0), atol=2e-3)
    assert np.allclose(s[(60, 1, 0)], FL.vinst_a(1.4, 1.0, 60, 1, 0), atol=2e-3)


def test_sparade_parametrar_och_krav():
    d = json.loads((ROT / "data" / "fotboll_live.json").read_text(encoding="utf-8"))
    m = d["matt"]
    assert d["visas"] == "B" and m["A_mot_bas"][2] < 0 and m["B_mot_A"][2] < 0
    p = FL.las_param(ROT / "data" / "fotboll_live.json")
    assert p["visas"] == "B" and len(p["b"]) == len(FL.FEAT)
    # avsnitt 59: Premier League, Serie A och Bundesliga klarade kraven var för sig och har egna takter
    for liga in ("E0", "I1", "D1"):
        x = d["ligor"][liga]
        assert x["visas"] == "B" and x["matt"]["A_mot_bas"][2] < 0 and x["matt"]["B_mot_A"][2] < 0
        assert len(p["bl"][liga]) == len(FL.FEAT) and FL.takter_for(p, liga)["b"] == p["bl"][liga]
    assert set(p["total"]) == {"E1", "F1", "SP1", "E0", "I1", "D1"}
    # bara de prövade ligorna får en vinstchans
    assert FL.fore_match(p, "E1", 0.45, 0.28, None) is not None
    assert FL.fore_match(p, "I1", 0.45, 0.28, None) is not None
    assert FL.fore_match(p, "N1", 0.45, 0.28, None) is None
    assert FL.takter_for(p, "E1") == {}
    v = json.loads((ROT / "data" / "varianter.json").read_text(encoding="utf-8"))
    assert set(range(116, 125)) <= {x.get("parametrar", {}).get("nr") for x in v}


def test_sidans_skript_har_fbl_och_fliken():
    js = D._kassa_js()
    assert "const FBL={" in js and "@@FBL@@" not in js
    for namn in ("function fbBak", "function fbVinstSerie", "function fbMomentum", "function fbMomSpara",
                 "function fbRitaAndra", "function fbVisa", "function fbUpdRubrik"):
        assert namn in js
    assert "data-rd='mom'" in D.FBSTAT_HTML and "Momentum &amp; Live bet" in D.FBSTAT_HTML
    assert "\\" not in D.KASSA_JS.split("function fbSeg")[1].split("function fbRitaDet")[0]


def test_fotbollens_x12_och_tidslinje_har_liveattribut():
    import pandas as pd
    t = pd.Timestamp.now(tz="UTC") + pd.Timedelta(hours=2)
    filer = {"matcher": [{"match": "Sevilla - Malaga", "start": t.isoformat()}]}
    h = D._tidslinje_fotboll(filer, None)
    assert "data-ftlm=" in h and "Avspark" in h
    j = json.loads(D._fnamn_json("Sevilla", "Malaga", t.isoformat()))
    assert j[0] == ["sevilla"] and j[2] == t.isoformat() and len(j) == 8      # + skiljande ord och liga (2026-12-08)


@pytest.mark.skipif(shutil.which("node") is None, reason="node saknas")
def test_webblasarens_rakning_stammer_med_python(tmp_path):
    js = D._kassa_js()
    start = js.index("function fbSeg")
    slut = js.index("function fbMinut")
    kod = ("const FBL=" + json.dumps(D._fbl_param()) + ";\n" + js[start:slut]
           + "\nconst s=fbBak(1.55,1.05,-1,[[66,2,1]]);console.log(JSON.stringify(s.get('66|2|1')));")
    f = tmp_path / "t.js"
    f.write_text(kod, encoding="utf-8")
    ut = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    import sys
    sys.path.insert(0, str(ROT / "scripts"))
    import fotboll_live_modell as F
    p = FL.las_param(ROT / "data" / "fotboll_live.json")
    s = FL.baklanges(F.takt_b(np.array(p["b"]), 1.55, 1.05, -1), 0.0, 1.55, 1.05, [(66, 2, 1)])
    assert np.allclose(ut, s[(66, 2, 1)], atol=1e-6)


def test_egna_takter_per_liga_avsnitt_59(tmp_path):
    d = json.loads((ROT / "data" / "fotboll_live.json").read_text(encoding="utf-8"))
    d["ligor"] = {"E0": {"visas": "B", "total": 2.9, "b": {k: 0.1 for k in FL.FEAT}},
                  "I1": {"visas": "A", "total": 2.6, "b": None},
                  "D1": {"visas": None, "total": 3.1, "b": None}}
    f = tmp_path / "fl.json"
    f.write_text(json.dumps(d), encoding="utf-8")
    p = FL.las_param(f)
    assert {"E0", "I1"} <= set(p["total"]) and "D1" not in p["total"]
    assert FL.takter_for(p, "E0") == {"b": [0.1] * len(FL.FEAT)} and FL.takter_for(p, "I1") == {"b": None}
    assert FL.takter_for(p, "SP1") == {} and FL.fore_match(p, "D1", 0.45, 0.28, None) is None
    assert FL.fore_match(p, "I1", 0.45, 0.28, None) is not None
    assert "function fbBak(lh,la,rd,punkter,bb)" in D._kassa_js()
