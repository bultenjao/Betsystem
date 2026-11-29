"""Startelvor i fotbollsmodellen (plan avsnitt 35): fem faktorer prövas som tillägg till dagens modell.

    python3 scripts/fotboll_startelvor.py <mapp med football-data-filer> <mapp med startelvor>

Skriver data/fotboll_startelvor.json. Data: apifootball.com (startelvor) och football-data.co.uk.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import fotbollsfaktorer as FF  # noqa: E402  (jämförelse, kalibrering, marknad och blandning)
import fotbollsmodell as V  # noqa: E402
from felodds import fotbollsmodell as M  # noqa: E402
from felodds import startelvor as SE  # noqa: E402
from felodds.evaluate import benjamini_hochberg  # noqa: E402

TEST = ("2223", "2324", "2425", "2526")     # 2021/22 bygger bara upp spelarnas historik
DAGENS = FF.DAGENS


def main(argv=None) -> int:
    argv = argv or sys.argv[1:]
    fd = M.bygg_indata(M.las_historik(Path(argv[0])))
    lu = SE.faktorer(SE.las(Path(argv[1])))
    d = SE.koppla(fd, lu)
    d = d[d["har_elva"]].reset_index(drop=True)          # samma matcher för dagens modell och för varje tillägg
    for k in SE.FAKTORER:
        M.KOLUMNER[k] = (f"f_{k}",)
    rng = np.random.default_rng(20261129)
    FF.TEST = TEST
    rader = [dict(grupp=k, **FF.jamfor(d, TEST, DAGENS + (k,), DAGENS, rng)) for k in SE.FAKTORER]
    bh = benjamini_hochberg(np.array([r["p_varde"] for r in rader]), q=0.20)
    for r, ok in zip(rader, bh):
        r["behalls"] = bool(ok and r["ki"][0] > 0)
    behallna = tuple(r["grupp"] for r in rader if r["behalls"])
    ny = DAGENS + behallna
    tackning = d.groupby(["liga", "sasong"]).size().unstack(fill_value=0)
    res = dict(kalla="apifootball.com och football-data.co.uk", testsasonger=list(TEST), dagens_modell=list(DAGENS),
               matcher=int(rader[0]["matcher"]), tackning={l: {s: int(n) for s, n in rad.items()} for l, rad in tackning.iterrows()},
               faktorer=rader, behallna=list(behallna))
    if behallna:
        w_ny, w_gammal = M.walk_forward(d, TEST, grupper=ny), M.walk_forward(d, TEST, grupper=DAGENS)
        res["ny_mot_dagens"] = FF.jamfor(d, TEST, ny, DAGENS, rng)
        res["kalibrering_ny"] = FF.kalibrering(w_ny, rng)
        res["marknaden_ny"] = FF.marknad_och_blandning(w_ny, rng)
        res["marknaden_dagens"] = FF.marknad_och_blandning(w_gammal, rng)
    (ROOT / "data" / "fotboll_startelvor.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Testmatcher med startelva: {res['matcher']} (säsongerna {TEST[0]}–{TEST[-1]}). Dagens modell: Elo + {list(DAGENS)}")
    print(tackning.to_string())
    print("Faktor ur startelvan (tillägg till dagens modell; positivt = bättre):")
    for r in rader:
        print(f"  {r['grupp']:12} {r['forbattring']:+.5f}  KI [{r['ki'][0]:+.5f}; {r['ki'][1]:+.5f}]  p={r['p_varde']:.3f}  "
              f"{'BEHÅLLS' if r['behalls'] else 'behålls inte'}")
    if behallna:
        j, k = res["ny_mot_dagens"], res["kalibrering_ny"]
        print(f"Ny modell: Elo + {list(ny)}: mot dagens {j['forbattring']:+.5f} KI [{j['ki'][0]:+.5f}; {j['ki'][1]:+.5f}]; "
              f"största avvikelse {max(k['avvikelse']):.4f}, ECE {k['ece']:.4f}")
        for namn, m in (("ny", res["marknaden_ny"]), ("dagens", res["marknaden_dagens"])):
            b = m["blandning"]
            print(f"  {namn:6} mot marknaden ({m['matcher']} matcher): modell {m['ll_modell']:.4f}, Pinnacle före "
                  f"{m['ll_pinnacle_fore']:.4f}, slut {m['ll_pinnacle_slut']:.4f}; blandning: vikter {b['vikter']}, "
                  f"skillnad {b['skillnad']:+.5f} KI [{b['ki'][0]:+.5f}; {b['ki'][1]:+.5f}] -> "
                  f"{'TILLFÖR' if b['tillfor_nagot'] else 'tillför inget'}")
    print(f"Behållna: {list(behallna) or 'inga'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
