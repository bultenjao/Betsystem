"""Dagens spel: oddsjämförelse mot Pinnacle och val av högst 3 spel per dag.

Reglerna är förregistrerade i docs/utveckling-plan.md, avsnitt 11. Ändra dem inte utan att först
skriva in ändringen där (med datum), och räkna ändringen som en ny variant.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from .evaluate import benjamini_hochberg, p_value_positive_ev
from .flagging import Z80
from .odds import devig
from .oddsapi import REFERENS, SPELBARA

SE_FAIR = 0.015         # osäkerhet i Pinnacles rättvisa sannolikhet
MIN_EV = 0.03           # minsta väntevärde mot Pinnacle
FDR_Q = 0.20
MODELL_TOL = 0.03       # modellen får vara högst så mycket lägre än Pinnacle
INTERVALL = (2.25, 3.00)
VOLATIL = (5.0, 6.0)
MAX_SPEL = 3
MAX_ALDER_REF = 60      # minuter: Pinnacles pris får vara högst så gammalt vid hämtningen (avsnitt 12)
MAX_ALDER_BOLAG = 120   # minuter: det spelbara bolagets pris
FAMILJ = {"h2h": "ml", "h2h_3_way": "reg_1x2", "totals": "total_ot"}


def _key(r) -> tuple:
    pt = None if r.point is None or (isinstance(r.point, float) and np.isnan(r.point)) else float(r.point)
    return (r.event_id, r.market, pt)


def fair_probs(rows: pd.DataFrame, ref: str = REFERENS) -> pd.DataFrame:
    """Pinnacles odds utan marginal (Shin), per match, marknad och linje."""
    out = []
    ref_rows = rows[rows["bookmaker"] == ref]
    for key, g in ref_rows.groupby([ref_rows["event_id"], ref_rows["market"], ref_rows["point"].fillna(-999.0)]):
        g = g.drop_duplicates("outcome")
        need = 3 if key[1] == "h2h_3_way" else 2
        implied = float((1 / g["price"]).sum())
        if len(g) != need or not 1.0 <= implied <= 1.5:
            continue
        try:
            p = devig(g["price"].to_numpy(), "shin")
        except ValueError:
            continue
        out.append(g.assign(p_fair=p, pinnacle_odds=g["price"])[["event_id", "market", "point", "outcome", "p_fair",
                                                                  "pinnacle_odds"]])
    cols = ["event_id", "market", "point", "outcome", "p_fair", "pinnacle_odds"]
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=cols)


def _val(market: str, outcome: str, point) -> str:
    if market == "h2h":
        return f"{outcome} vinner (inkl. förlängning)"
    if market == "h2h_3_way":
        return "Oavgjort i ordinarie tid" if outcome == "Draw" else f"{outcome} vinner i ordinarie tid"
    return f"{'Över' if outcome == 'Over' else 'Under'} {point:g} mål (inkl. förlängning)"


def _utfallstyp(market: str, outcome: str, home: str) -> str:
    if market == "totals":
        return "OT_OVER" if outcome == "Over" else "OT_UNDER"
    if outcome == "Draw":
        return "OT_CROSS"
    return "OT_ONE" if outcome == home else "OT_TWO"


def _farsk(rows: pd.DataFrame, max_min: float) -> pd.Series:
    """True om priset uppdaterats högst max_min minuter före hämtningen (saknas tid: räknas som färskt)."""
    lu = pd.to_datetime(rows["last_update"], utc=True, errors="coerce")
    h = pd.to_datetime(rows["hamtad"], utc=True, errors="coerce")
    alder = (h - lu).dt.total_seconds() / 60
    return alder.isna() | (alder <= max_min)


def compare(rows: pd.DataFrame, model: dict | None = None, bettable=SPELBARA) -> pd.DataFrame:
    """Alla jämförda utfall: bästa odds hos spelbara bolag mot Pinnacles rättvisa sannolikhet.

    model: {event_id: {"ml": {lag: p}, "reg_1x2": {lag/Draw: p}}} från vår egen modell.
    Kolumnen godkand följer reglerna i avsnitt 11.
    """
    if "hamtad" in rows.columns and "last_update" in rows.columns:   # färskhetskrav (avsnitt 12)
        ref = rows["bookmaker"] == REFERENS
        ok = (ref & _farsk(rows, MAX_ALDER_REF)) | (~ref & _farsk(rows, MAX_ALDER_BOLAG))
        rows = rows[ok]
    fair = fair_probs(rows)
    b = rows[rows["bookmaker"].isin(bettable)]
    if fair.empty or b.empty:
        return pd.DataFrame()
    b = b.assign(point=b["point"].astype(float))
    fair = fair.assign(point=fair["point"].astype(float))
    best = b.sort_values("price", ascending=False).drop_duplicates(["event_id", "market", "point", "outcome"])
    m = best.merge(fair, on=["event_id", "market", "point", "outcome"], how="inner")
    if m.empty:
        return m
    m["ev"] = m["price"] * m["p_fair"] - 1
    m["p_varde"] = [p_value_positive_ev(p, SE_FAIR, o) for p, o in zip(m["p_fair"], m["price"])]
    m["bh_ok"] = benjamini_hochberg(m["p_varde"].to_numpy(), q=FDR_Q)
    pm = []
    for r in m.itertuples():
        mm = (model or {}).get(r.event_id, {}).get(FAMILJ[r.market], {})
        pm.append(mm.get(r.outcome, np.nan) if r.market != "totals" else np.nan)
    m["p_modell"] = pm
    model_ok = np.where(m["market"] == "totals", True, m["p_modell"] >= m["p_fair"] - MODELL_TOL)
    m["modell_ok"] = model_ok
    m["godkand"] = (m["ev"] >= MIN_EV) & m["bh_ok"] & m["modell_ok"]
    skal = []
    for r in m.itertuples():
        s_ = []
        if r.ev < MIN_EV:
            s_.append(f"EV under {MIN_EV:.0%}")
        elif not r.bh_ok:
            s_.append("klarar inte korrigeringen för multipla tester")
        if not r.modell_ok:
            s_.append("vår modell saknas" if pd.isna(r.p_modell) else f"vår modell säger emot ({r.p_modell:.1%})")
        skal.append("; ".join(s_))
    m["skal"] = skal
    m["familj"] = m["market"].map(FAMILJ)
    m["val"] = [_val(r.market, r.outcome, r.point) for r in m.itertuples()]
    m["match"] = m["home"] + " - " + m["away"]
    return m.sort_values("ev", ascending=False).reset_index(drop=True)


def _ben(r) -> dict:
    return dict(event_id=r.event_id, match=r.match, home=r.home, away=r.away, start=r.start, familj=r.familj,
                market=r.market, outcome=r.outcome, point=None if pd.isna(r.point) else float(r.point),
                linje=None if pd.isna(r.point) else float(r.point), utfallstyp=_utfallstyp(r.market, r.outcome, r.home),
                val=r.val, bolag=r.bookmaker, odds=float(r.price), p_fair=float(r.p_fair),
                pinnacle_odds=float(r.pinnacle_odds), ev=float(r.ev),
                p_modell=None if pd.isna(r.p_modell) else float(r.p_modell))


def _spel(ben: list[dict], typ: str) -> dict:
    odds = float(np.prod([b["odds"] for b in ben]))
    p = float(np.prod([b["p_fair"] for b in ben]))
    se = p * float(np.sqrt(sum((SE_FAIR / b["p_fair"]) ** 2 for b in ben)))
    return dict(typ=typ, ben=ben, odds=odds, p=p, ev=p * odds - 1, ev_lag=max(0.0, p - Z80 * se) * odds - 1)


def pick(comparisons: pd.DataFrame) -> list[dict]:
    """Högst 3 spel av godkända ben (avsnitt 11): singel/dubbel 2,25–3,00 och högst ett volatilt 5–6."""
    if comparisons is None or comparisons.empty:
        return []
    legs = [_ben(r) for r in comparisons[comparisons["godkand"]].itertuples()]
    cands = []
    for k in (1, 2, 3):
        for combo in itertools.combinations(legs, k):
            if len({b["event_id"] for b in combo}) < k:
                continue
            odds = float(np.prod([b["odds"] for b in combo]))
            if INTERVALL[0] <= odds <= INTERVALL[1] and k <= 2:
                cands.append(_spel(list(combo), "singel" if k == 1 else "dubbel"))
            elif VOLATIL[0] <= odds <= VOLATIL[1] and k >= 2:
                cands.append(_spel(list(combo), "volatil"))
    cands.sort(key=lambda s: -s["ev_lag"])
    chosen, used, volatile = [], set(), 0
    for s in cands:
        ids = {(b["event_id"], b["market"], b["outcome"], b["point"]) for b in s["ben"]}
        if ids & used or (s["typ"] == "volatil" and volatile >= 1):
            continue
        chosen.append(s)
        used |= ids
        volatile += s["typ"] == "volatil"
        if len(chosen) == MAX_SPEL:
            break
    return chosen


def beskrivning(s: dict) -> str:
    return " + ".join(f"{b['match']}: {b['val']} ({b['odds']:.2f}, {b['bolag']})" for b in s["ben"])
