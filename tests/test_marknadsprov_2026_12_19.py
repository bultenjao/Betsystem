import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import marknadsprov as MP  # noqa: E402


def test_utan_marginal_ar_proportionell():
    assert abs(MP.utan_marginal(1.80, 2.00) - (1 / 1.8) / (1 / 1.8 + 1 / 2.0)) < 1e-12
    assert abs(MP.utan_marginal(1.9, 1.9) - 0.5) < 1e-12


def test_korsvalidering_anvander_aldrig_samma_dag():
    rng = np.random.default_rng(0)
    n = 400
    d = pd.DataFrame(dict(dag=np.repeat([f"d{i}" for i in range(8)], n // 8), pm=rng.uniform(0.2, 0.8, n),
                          pu=rng.uniform(0.2, 0.8, n)))
    d["y"] = (rng.uniform(size=n) < d["pu"]).astype(float)
    p = MP.korsvalidera(d, ["pm", "pu"])
    assert p.shape == (n,) and np.all((p > 0) & (p < 1))
    # en dag med avvikande utfall påverkar inte sin egen prognos
    d2 = d.copy()
    d2.loc[d2["dag"] == "d0", "y"] = 1.0
    p2 = MP.korsvalidera(d2, ["pm", "pu"])
    assert np.allclose(p[d["dag"] == "d0"], p2[d["dag"] == "d0"])
    assert not np.allclose(p[d["dag"] != "d0"], p2[d["dag"] != "d0"])


def test_resultatet_ar_sparat_och_inget_godkant():
    import json
    r = json.loads((Path(__file__).resolve().parents[1] / "data" / "marknadsprov.json").read_text(encoding="utf-8"))
    assert r["avsnitt"] == "63"
    assert {v["variant"] for v in r["varianter"]} == {137, 138, 139, 140, 141}
    assert not any(v["klarar_krav"] for v in r["varianter"])
