"""Faktorbanken för fotbollsmodellen (plan avsnitt 27): varje ny faktor prövas som tillägg till dagens modell.

    python3 scripts/fotbollsfaktorer.py <mapp med football-data-filer>

Skriver data/fotbollsfaktorer.json. Data: football-data.co.uk.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import fotbollsmodell as V  # noqa: E402  (valideringsskriptet: log loss, KI, kalibrering, blandning)
from felodds import fotbollsmodell as M  # noqa: E402
from felodds.evaluate import benjamini_hochberg  # noqa: E402

TEST = V.TEST
ORORD = ("2627",)          # säsongen som inte använts i något tidigare test (rimlighetskontroll)
DAGENS = ("sot", "skott")  # modellen före faktorbanken
PK = ["p_H", "p_D", "p_A"]


def _y(x):
    return x["res"].map({u: i for i, u in enumerate(M.UTFALL)}).to_numpy()


def jamfor(d, sasonger, grupper, bas_grupper, rng) -> dict:
    """Förbättring i log loss (positivt = bättre) för modellen med `grupper` mot modellen med `bas_grupper`."""
    bas, ny = M.walk_forward(d, sasonger, grupper=bas_grupper), M.walk_forward(d, sasonger, grupper=grupper)
    if bas.empty:
        return dict(matcher=0)
    y, dagar = _y(bas), bas["datum"].to_numpy()
    diff = V.ll(ny[PK].to_numpy(), y) - V.ll(bas[PK].to_numpy(), y)
    lo, hi, p = V.ki(diff, dagar, rng)
    return dict(matcher=int(len(bas)), forbattring=float(-diff.mean()), ki=[-hi, -lo], p_varde=p)


def marknad_och_blandning(w, rng) -> dict:
    """Modellen mot Pinnacle, och om en blandning av marknad och modell slår marknaden (samma metod som avsnitt 22)."""
    p, y, dagar = w[PK].to_numpy(), _y(w), w["datum"].to_numpy()
    slut, fore = V.shin_kol(w, "PSC"), V.shin_kol(w, "PS")
    har = np.isfinite(slut).all(axis=1) & np.isfinite(fore).all(axis=1)
    lo, hi, _ = V.ki(V.ll(p[har], y[har]) - V.ll(slut[har], y[har]), dagar[har], rng)
    ut = dict(matcher=int(har.sum()), ll_modell=float(V.ll(p[har], y[har]).mean()),
              ll_pinnacle_slut=float(V.ll(slut[har], y[har]).mean()), ll_pinnacle_fore=float(V.ll(fore[har], y[har]).mean()),
              skillnad_mot_slut_ki=[lo, hi])
    sas, bl, bd, vikter = w["sasong"].to_numpy(), [], [], {}
    for s in TEST[1:]:
        tidigare, nu = har & (sas < s), har & (sas == s)
        if not tidigare.any() or not nu.any():
            continue
        rutnat = np.arange(0.0, 0.51, 0.02)
        vikt = float(rutnat[int(np.argmin([V.ll(V.blanda(fore[tidigare], p[tidigare], x), y[tidigare]).mean() for x in rutnat]))])
        vikter[s] = vikt
        bl.append(V.ll(V.blanda(fore[nu], p[nu], vikt), y[nu]) - V.ll(fore[nu], y[nu]))
        bd.append(dagar[nu])
    bl, bd = np.concatenate(bl), np.concatenate(bd)
    lo, hi, _ = V.ki(bl, bd, rng)
    ut["blandning"] = dict(matcher=int(len(bl)), vikter=vikter, skillnad=float(bl.mean()), ki=[lo, hi], tillfor_nagot=bool(hi < 0))
    return ut


def kalibrering(w, rng) -> dict:
    p, y, dagar = w[PK].to_numpy(), _y(w), w["datum"].to_numpy()
    bas = w[["bas_H", "bas_D", "bas_A"]].to_numpy()
    lo, hi, _ = V.ki(V.ll(p, y) - V.ll(bas, y), dagar, rng)
    avv = [float(abs(p[:, i].mean() - (y == i).mean())) for i in range(3)]
    e = V.ece(p, y)
    return dict(ll_modell=float(V.ll(p, y).mean()), ll_bas=float(V.ll(bas, y).mean()), ki_lag=lo, ki_hog=hi, avvikelse=avv,
                ece=e, godkand=bool(hi < 0 and max(avv) <= 0.010 and e <= 0.02))


def main(argv=None) -> int:
    mapp = Path((argv or sys.argv[1:])[0])
    d = M.bygg_indata(M.las_historik(mapp))
    rng = np.random.default_rng(20261128)
    faktorer = []
    for g in M.NYA_GRUPPER:
        r = jamfor(d, TEST, DAGENS + (g,), DAGENS, rng)
        faktorer.append(dict(grupp=g, **r))
    bh = benjamini_hochberg(np.array([f["p_varde"] for f in faktorer]), q=0.20)
    for f, ok in zip(faktorer, bh):
        f["behalls"] = bool(ok and f["ki"][0] > 0)
    behallna = tuple(f["grupp"] for f in faktorer if f["behalls"])
    ny = DAGENS + behallna
    res = dict(kalla="football-data.co.uk", testsasonger=list(TEST), dagens_modell=list(DAGENS), faktorer=faktorer,
               behallna=list(behallna), ny_modell=list(ny))
    w_ny, w_gammal = M.walk_forward(d, TEST, grupper=ny), M.walk_forward(d, TEST, grupper=DAGENS)
    res["matcher"] = int(len(w_ny))
    res["ny_mot_dagens"] = jamfor(d, TEST, ny, DAGENS, rng) if behallna else None
    res["kalibrering_ny"] = kalibrering(w_ny, rng)
    res["marknaden_ny"] = marknad_och_blandning(w_ny, rng)
    res["marknaden_dagens"] = marknad_och_blandning(w_gammal, rng)
    res["ororda_sasongen"] = dict(sasong=ORORD[0], **(jamfor(d, ORORD, ny, DAGENS, rng) if behallna else dict(matcher=0)))
    res["byter_modell"] = bool(behallna and res["kalibrering_ny"]["godkand"])
    (ROOT / "data" / "fotbollsfaktorer.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"Testmatcher: {res['matcher']} (säsongerna {TEST[0]}–{TEST[-1]}). Dagens modell: Elo + {list(DAGENS)}")
    print("Faktor (tillägg till dagens modell; positivt = bättre):")
    for f in faktorer:
        print(f"  {f['grupp']:15} {f['forbattring']:+.5f}  KI [{f['ki'][0]:+.5f}; {f['ki'][1]:+.5f}]  p={f['p_varde']:.3f}  "
              f"{'BEHÅLLS' if f['behalls'] else 'behålls inte'}")
    k = res["kalibrering_ny"]
    print(f"Ny modell: Elo + {list(ny)}")
    if behallna:
        j = res["ny_mot_dagens"]
        print(f"  mot dagens modell: {j['forbattring']:+.5f}  KI [{j['ki'][0]:+.5f}; {j['ki'][1]:+.5f}]")
    print(f"  mot basnivå: {k['ll_modell']:.4f} mot {k['ll_bas']:.4f}, största avvikelse {max(k['avvikelse']):.4f}, ECE {k['ece']:.4f} "
          f"-> {'godkänd' if k['godkand'] else 'INTE godkänd'}")
    for namn, m in (("ny", res["marknaden_ny"]), ("dagens", res["marknaden_dagens"])):
        b = m["blandning"]
        print(f"  {namn:6} mot marknaden ({m['matcher']} matcher): modell {m['ll_modell']:.4f}, Pinnacle före {m['ll_pinnacle_fore']:.4f}, "
              f"slut {m['ll_pinnacle_slut']:.4f}; blandning: vikter {b['vikter']}, skillnad {b['skillnad']:+.5f} "
              f"KI [{b['ki'][0]:+.5f}; {b['ki'][1]:+.5f}] -> {'TILLFÖR' if b['tillfor_nagot'] else 'tillför inget'}")
    o = res["ororda_sasongen"]
    if o.get("matcher"):
        print(f"  orörd säsong {o['sasong']} ({o['matcher']} matcher): ny mot dagens {o['forbattring']:+.5f} "
              f"KI [{o['ki'][0]:+.5f}; {o['ki'][1]:+.5f}]")
    print(f"Byter modell: {'ja' if res['byter_modell'] else 'nej'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
