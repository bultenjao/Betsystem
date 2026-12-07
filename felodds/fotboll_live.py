"""Vinstchans live i fotboll (plan avsnitt 58). Bara visning: påverkar inga spel.

Lagens väntade mål före matchen tas ur marknadens 1X2 (och över/under 2,5 när det finns). Under matchen räknas
chansen för hemmaseger, oavgjort och bortaseger ur ställningen och tiden kvar. Samma räkning finns i webbläsaren
(`dashboard.KASSA_JS`, `fbVinst`), och parametrarna sparas i `data/fotboll_live.json`.
"""
from __future__ import annotations

import math

import numpy as np

MINUTER = 90
MAXMAL = 12          # mål per lag i räknenätet (fler är i praktiken omöjligt)
SEGMENT = 6          # kvartar; tilläggstid räknas till kvarten före


def _pois_cdf(k: int, lam: float) -> float:
    t, s = math.exp(-lam), 0.0
    for i in range(k + 1):
        s += t
        t *= lam / (i + 1)
    return s


def utfall_poisson(lh: float, la: float, n: int = 15) -> tuple[float, float, float]:
    """(hemma, oavgjort, borta) för två oberoende Poissonfördelningar."""
    ph = [math.exp(-lh) * lh ** i / math.factorial(i) for i in range(n)]
    pa = [math.exp(-la) * la ** i / math.factorial(i) for i in range(n)]
    h = sum(ph[i] * sum(pa[:i]) for i in range(n))
    d = sum(ph[i] * pa[i] for i in range(n))
    return h, d, max(0.0, 1 - h - d)


def utan_marginal(*odds: float) -> list[float]:
    inv = [1 / o for o in odds]
    s = sum(inv)
    return [x / s for x in inv]


def lambdas(ph: float, pa: float, p_over: float | None, total_snitt: float) -> tuple[float, float]:
    """Lagens väntade mål ur marknaden: totalen ur över 2,5 (annars ligans snitt), skillnaden ur hemma mot borta."""
    if p_over is not None and 0.02 < p_over < 0.98:
        lo, hi = 0.05, 9.0
        for _ in range(60):                       # P(minst 3 mål) växer med totalen
            mid = (lo + hi) / 2
            if 1 - _pois_cdf(2, mid) < p_over:
                lo = mid
            else:
                hi = mid
        T = (lo + hi) / 2
    else:
        T = total_snitt
    mal = ph - pa
    lo, hi = -T + 1e-6, T - 1e-6
    for _ in range(60):                           # hemma minus borta växer med skillnaden i väntade mål
        mid = (lo + hi) / 2
        h, _, a = utfall_poisson((T + mid) / 2, (T - mid) / 2)
        if h - a < mal:
            lo = mid
        else:
            hi = mid
    s = (lo + hi) / 2
    return (T + s) / 2, (T - s) / 2


def segment(minut: int) -> int:
    """Kvarten (0–5) för en målminut 1–90."""
    return min(SEGMENT - 1, max(0, (minut - 1) // 15))


def tau(lh: float, la: float, rho: float) -> np.ndarray:
    """Dixon–Coles-vikt per slutresultat (MAXMAL+1 × MAXMAL+1)."""
    w = np.ones((MAXMAL + 1, MAXMAL + 1))
    if rho:
        w[0, 0] = max(1e-6, 1 - lh * la * rho)
        w[0, 1] = max(1e-6, 1 + lh * rho)
        w[1, 0] = max(1e-6, 1 + la * rho)
        w[1, 1] = max(1e-6, 1 - rho)
    return w


def _steg(V: np.ndarray, ph: np.ndarray, pa: np.ndarray) -> np.ndarray:
    """Ett steg baklänges: V gäller efter minuten, ph/pa = sannolikhet för 0, 1, 2 mål (per ställning)."""
    n = MAXMAL + 1
    ut = np.zeros_like(V)
    for x in range(3):
        for y in range(3):
            # ställningen (h, a) går till (h+x, a+y); kanten fångar resten
            idx_h = np.minimum(np.arange(n) + x, MAXMAL)
            idx_a = np.minimum(np.arange(n) + y, MAXMAL)
            w = (ph[..., x] * pa[..., y])[..., None]
            ut += w * V[..., idx_h[:, None], idx_a[None, :], :]
    return ut


def _per_minut(r: np.ndarray) -> np.ndarray:
    """Takt per minut -> sannolikhet för 0, 1 och minst 2 mål."""
    p0 = np.exp(-r)
    p1 = r * p0
    return np.stack([p0, p1, np.clip(1 - p0 - p1, 0, 1)], axis=-1)


def baklanges(takt, rho: float, lh: float, la: float, punkter: list[tuple[int, int, int]]) -> dict:
    """Vinstchans för punkter (minut t, mål hemma, mål borta) under en match.

    takt(m) -> (rh, ra), två arrayer (MAXMAL+1 × MAXMAL+1) med takten per ställning under minut m (1–90).
    Svar: {(t, h, a): (hemma, oavgjort, borta)}.
    """
    n = MAXMAL + 1
    hh, aa = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    w = tau(lh, la, rho)
    V = np.zeros((n, n, 4))
    V[..., 0] = (hh > aa) * w
    V[..., 1] = (hh == aa) * w
    V[..., 2] = (hh < aa) * w
    V[..., 3] = w
    behov: dict[int, list] = {}
    for p in punkter:
        behov.setdefault(p[0], []).append(p)
    svar = {}
    for t in range(MINUTER, -1, -1):
        for (tt, h, a) in behov.get(t, []):
            v = V[min(h, MAXMAL), min(a, MAXMAL)]
            svar[(tt, h, a)] = tuple(float(x) for x in v[:3] / v[3])
        if t == 0:
            break
        rh, ra = takt(t)
        V = _steg(V, _per_minut(rh), _per_minut(ra))
    return svar


def vinst_a(lh: float, la: float, t: float, h: int, a: int) -> tuple[float, float, float]:
    """A: samma takt hela matchen; t = spelade minuter (0–90)."""
    r = max(0.0, (MINUTER - t) / MINUTER)
    xh, xa = lh * r, la * r
    n = 15
    ph = [math.exp(-xh) * xh ** i / math.factorial(i) for i in range(n)]
    pa = [math.exp(-xa) * xa ** i / math.factorial(i) for i in range(n)]
    H = D = 0.0
    for i in range(n):
        for j in range(n):
            p = ph[i] * pa[j]
            if h + i > a + j:
                H += p
            elif h + i == a + j:
                D += p
    return H, D, max(0.0, 1 - H - D)


# ---------- till sidan ----------
FEAT = ("kv0", "kv1", "kv2", "kv3", "kv4", "kv5", "leder1", "leder2", "under1", "under2", "farre", "fler")


def las_param(path) -> dict | None:
    """Det som sidan behöver ur data/fotboll_live.json, eller None om ingen modell klarade kravet."""
    import json
    from pathlib import Path
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if d.get("visas") not in ("A", "B", "C"):
        return None
    b = d.get("b") or {}
    total, bl = dict(d.get("total") or {}), {}
    for liga, x in (d.get("ligor") or {}).items():          # plan avsnitt 59: egna takter per liga
        if isinstance(x, dict) and x.get("visas") in ("A", "B") and x.get("total"):
            total[liga] = float(x["total"])
            bl[liga] = [float((x.get("b") or {}).get(k, 0.0)) for k in FEAT] if x["visas"] == "B" and x.get("b") else None
    return dict(visas=d["visas"], b=[float(b.get(k, 0.0)) for k in FEAT] if b else None,
                rho=float(d.get("rho") or 0.0), total=total, bl=bl)


def fore_match(param: dict | None, liga: str, ph: float | None, pa: float | None, po: float | None) -> tuple[float, float] | None:
    """Lagens väntade mål före matchen, bara i ligorna där modellen klarat kravet (avsnitt 58 och 59)."""
    if not param or liga not in (param.get("total") or {}) or ph is None or pa is None or not (0 < ph < 1 and 0 < pa < 1):
        return None
    lh, la = lambdas(ph, pa, po, float(param["total"][liga]))
    return round(lh, 4), round(la, 4)


def takter_for(param: dict | None, liga: str) -> dict:
    """Ligor med egen skattning (avsnitt 59) får sina takter med till sidan ({"b": lista eller None för A});
    övriga använder de gemensamma (tom dict)."""
    bl = (param or {}).get("bl") or {}
    return {"b": bl[liga]} if liga in bl else {}
