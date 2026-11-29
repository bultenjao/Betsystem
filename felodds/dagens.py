"""Dagens spel: oddsjämförelse mot skarpa referenser och val av högst 3 spel per dag.

Reglerna är förregistrerade i docs/utveckling-plan.md, avsnitt 11–15. Ändra dem inte utan att först
skriva in ändringen där (med datum), och räkna ändringen som en ny variant.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from .evaluate import benjamini_hochberg, p_value_positive_ev
from .flagging import Z80
from .odds import devig
from .oddsapi import BORSER, REFERENS, SKARPA, SPELBARA

SE_FAIR = 0.015         # osäkerhet i Pinnacles rättvisa sannolikhet
SE_HARLEDD = 0.020      # osäkerhet i en 1X2-sannolikhet härledd ur Pinnacles vinnarmarknad (avsnitt 14)
OAVGJORT_GRANS = (0.18, 0.26)   # vår modells chans för oavgjort efter 60 min begränsas hit (avsnitt 14)
OT_LUTNING = 0.4        # hemmalagets chans i förlängning = 0,5 + 0,4 x (p_hemma - 0,5)
MIN_EV = 0.03           # minsta väntevärde mot Pinnacle
FDR_Q = 0.20
MODELL_TOL = 0.03       # modellen får vara högst så mycket lägre än Pinnacle
INTERVALL_SINGEL = (1.20, 2.00)   # avsnitt 25 (användarens beslut 2026-11-28)
INTERVALL_DUBBEL = (2.00, 2.75)
FYLLNAD_ODDS = (1.20, 1.45)       # avsnitt 37: klar favorit som andra ben i en dubbel
FYLLNAD_MIN_EV = -0.01            # fyllnadsbenet får ligga högst 1,0 % under det rättvisa priset
STARKT_EV = 0.05                  # märkning "starkt" (ändrar inte vad som blir spel)
MIN_CHANS = 0.60        # speltips: värde och minst så hög chans; krävs för varje ben i systemets spel (plan avsnitt 38 E)
MAX_OVERROUND_BORS = 1.05   # en börs används bara om summan av 1/odds är högst så här (avsnitt 15)
MAX_SPRIDNING = 0.03        # referenserna får skilja sig högst så mycket åt
OFULLSTANDIG_SUMMA = 0.95   # h2h med summa 1/odds under detta saknar ett utfall (t.ex. oavgjort) och är ingen vinnarmarknad
MAX_SPEL = 3
MAX_ALDER_REF = 60      # minuter: Pinnacles pris får vara högst så gammalt vid hämtningen (avsnitt 12)
MAX_ALDER_BOLAG = 120   # minuter: det spelbara bolagets pris
FAMILJ = {"h2h": "ml", "h2h_3_way": "reg_1x2", "totals": "total_ot"}
UTAN_MODELLKONTROLL = ("totals", "spreads")   # våra modeller för totalmål och handikapp är inte godkända (avsnitt 19)


def _key(r) -> tuple:
    pt = None if r.point is None or (isinstance(r.point, float) and np.isnan(r.point)) else float(r.point)
    return (r.event_id, r.market, pt)


def klassa_marknader(rows: pd.DataFrame) -> pd.DataFrame:
    """En h2h-marknad med utfallet "Draw" är 1X2 i ordinarie tid och döps om till h2h_3_way (avsnitt 14).

    Svenska bolag (Kambi m.fl.) ger i The Odds API sin 1X2 under nyckeln h2h. Den får aldrig jämföras med
    Pinnacles h2h, som är vinnare inklusive förlängning.
    """
    if rows is None or rows.empty:
        return rows
    h2h = rows["market"] == "h2h"
    if not h2h.any():
        return rows
    med_draw = rows[h2h & (rows["outcome"] == "Draw")][["event_id", "bookmaker"]].drop_duplicates()
    nyckel = set(zip(med_draw["event_id"], med_draw["bookmaker"]))
    # En 1X2 där oavgjort tillfälligt saknas har två utfall vars summa av 1/odds ligger långt under 1.
    impl = (1 / rows.loc[h2h, "price"]).groupby([rows.loc[h2h, "event_id"], rows.loc[h2h, "bookmaker"]]).sum()
    nyckel |= set(impl[impl < OFULLSTANDIG_SUMMA].index)
    if not nyckel:
        return rows
    tre = h2h & pd.Series([(e, b) in nyckel for e, b in zip(rows["event_id"], rows["bookmaker"])], index=rows.index)
    out = rows.copy()
    out.loc[tre, "market"] = "h2h_3_way"
    return out


# Kalibrering mot Pinnacles egna 1X2-priser (avsnitt 36): {"d0", "d1", "k", "n"} eller None (då gäller avsnitt 14).
MARKNAD_1X2: dict | None = None
MIN_PAR = 6                 # så många olika matcher med både vinnarmarknad och direkt 1X2 krävs
GRANS_D1, GRANS_K = (0.0, 0.2), (0.2, 0.9)


def kalibrera_1x2(par: pd.DataFrame) -> dict | None:
    """Skattar D = d0 − d1·|p − 0,5| och q = 0,5 + k·(p − 0,5) ur par med kolumnerna ph (vinnarmarknaden), p1 och px.

    None om paren är för få. En rad per match (den senaste).
    """
    if par is None or len(par) < MIN_PAR:
        return None
    x, px = (par["ph"] - 0.5).abs().to_numpy(float), par["px"].to_numpy(float)
    sxx = float(((x - x.mean()) ** 2).sum())
    d1 = float(np.clip(-((x - x.mean()) * (px - px.mean())).sum() / sxx, *GRANS_D1)) if sxx > 1e-9 else 0.0
    d0 = float((px + d1 * x).mean())
    u = (par["ph"] - 0.5).to_numpy(float)
    q = ((par["ph"] - par["p1"]) / par["px"]).to_numpy(float) - 0.5
    k = float(np.clip((u * q).sum() / (u * u).sum(), *GRANS_K)) if float((u * u).sum()) > 1e-6 else OT_LUTNING
    return dict(d0=d0, d1=d1, k=k, n=int(len(par)))


def harled_1x2(p_hemma: float, p_borta: float, oavgjort: float, kal: dict | None = None) -> tuple[float, float, float]:
    """Rättvis 1X2 (hemma, borta, D) ur vinnarmarknaden (avsnitt 14).

    Med en kalibrering mot Pinnacles egna 1X2-priser (avsnitt 36) används marknadens samband; annars modellens
    chans för oavgjort och den antagna lutningen.
    """
    kal = kal if kal is not None else MARKNAD_1X2
    if kal:
        d = float(np.clip(kal["d0"] - kal["d1"] * abs(p_hemma - 0.5), *OAVGJORT_GRANS))
        q = 0.5 + kal["k"] * (p_hemma - 0.5)
    else:
        d = float(np.clip(oavgjort, *OAVGJORT_GRANS))
        q = 0.5 + OT_LUTNING * (p_hemma - 0.5)
    return p_hemma - d * q, p_borta - d * (1 - q), d


def fair_probs(rows: pd.DataFrame, ref: str = REFERENS, oavgjort: dict | None = None,
               max_overround: float = 1.5) -> pd.DataFrame:
    """Pinnacles odds utan marginal (Shin), per match, marknad och linje.

    oavgjort: {event_id: chans för oavgjort efter 60 min}. Då läggs härledd 1X2 (utan oavgjort-utfallet) till
    för matcher där Pinnacle saknar h2h_3_way; kolumnen harledd är True för dem.
    """
    out = []
    rows = klassa_marknader(rows)
    ref_rows = rows[rows["bookmaker"] == ref]
    for key, g in ref_rows.groupby([ref_rows["event_id"], ref_rows["market"], ref_rows["point"].fillna(-999.0)]):
        g = g.drop_duplicates("outcome")
        need = 3 if key[1] == "h2h_3_way" else 2
        implied = float((1 / g["price"]).sum())
        if len(g) != need or not 1.0 <= implied <= max_overround:
            continue
        try:
            p = devig(g["price"].to_numpy(), "shin")
        except ValueError:
            continue
        out.append(g.assign(p_fair=p, pinnacle_odds=g["price"], harledd=False)[
            ["event_id", "market", "point", "outcome", "p_fair", "pinnacle_odds", "harledd"]])
    cols = ["event_id", "market", "point", "outcome", "p_fair", "pinnacle_odds", "harledd"]
    direkt = pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=cols)
    if not oavgjort or direkt.empty:
        return direkt
    har_1x2 = set(direkt.loc[direkt["market"] == "h2h_3_way", "event_id"])
    hemma = ref_rows.drop_duplicates("event_id").set_index("event_id")["home"]
    extra = []
    for eid, g in direkt[direkt["market"] == "h2h"].groupby("event_id"):
        if eid in har_1x2 or eid not in oavgjort or oavgjort[eid] is None or eid not in hemma.index:
            continue
        h = hemma[eid]
        if h not in set(g["outcome"]) or len(g) != 2:
            continue
        ph = float(g.loc[g["outcome"] == h, "p_fair"].iloc[0])
        b = g[g["outcome"] != h].iloc[0]
        p1, p2, _ = harled_1x2(ph, float(b["p_fair"]), float(oavgjort[eid]))
        hr = g[g["outcome"] == h].iloc[0]
        for r, p in ((hr, p1), (b, p2)):
            extra.append(dict(event_id=eid, market="h2h_3_way", point=np.nan, outcome=r["outcome"], p_fair=p,
                              pinnacle_odds=float(r["pinnacle_odds"]), harledd=True))
    return pd.concat([direkt, pd.DataFrame(extra, columns=cols)], ignore_index=True) if extra else direkt


def rattvisa(rows: pd.DataFrame, oavgjort: dict | None = None, skarpa=SKARPA) -> pd.DataFrame:
    """Rättvist pris = medel av de skarpa referensernas skattningar; Pinnacle måste finnas med (avsnitt 15).

    Kolumner: p_fair, pinnacle_odds, harledd (ingen direkt skattning ingår), n_ref, spridning (max - min).
    """
    cols = ["event_id", "market", "point", "outcome", "p_fair", "pinnacle_odds", "harledd", "n_ref", "spridning"]
    delar = []
    for bok in skarpa:
        f = fair_probs(rows, ref=bok, oavgjort=oavgjort,
                       max_overround=MAX_OVERROUND_BORS if bok in BORSER else 1.5)
        if not f.empty:
            delar.append(f.assign(bok=bok))
    if not delar:
        return pd.DataFrame(columns=cols)
    alla = pd.concat(delar, ignore_index=True)
    alla["pt"] = alla["point"].astype(float).fillna(-999.0)
    out = []
    for (eid, mk, pt, oc), g in alla.groupby(["event_id", "market", "pt", "outcome"]):
        pin = g[g["bok"] == REFERENS]
        if pin.empty:
            continue
        out.append(dict(event_id=eid, market=mk, point=np.nan if pt == -999.0 else pt, outcome=oc,
                        p_fair=float(g["p_fair"].mean()), pinnacle_odds=float(pin["pinnacle_odds"].iloc[0]),
                        harledd=bool(g["harledd"].astype(bool).all()), n_ref=int(len(g)),
                        spridning=float(g["p_fair"].max() - g["p_fair"].min())))
    return pd.DataFrame(out, columns=cols)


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


def farska(rows: pd.DataFrame) -> pd.DataFrame:
    """Färskhetskravet (avsnitt 12): skarpa referenser högst 60 min gamla, övriga bolag högst 120 min."""
    if rows is None or rows.empty or "hamtad" not in rows.columns or "last_update" not in rows.columns:
        return rows
    ref = rows["bookmaker"].isin(SKARPA)
    return rows[(ref & _farsk(rows, MAX_ALDER_REF)) | (~ref & _farsk(rows, MAX_ALDER_BOLAG))]


def compare(rows: pd.DataFrame, model: dict | None = None, bettable=SPELBARA,
            modellkontroll: bool = True) -> pd.DataFrame:
    """Alla jämförda utfall: bästa odds hos spelbara bolag mot Pinnacles rättvisa sannolikhet.

    model: {event_id: {"ml": {lag: p}, "reg_1x2": {lag/Draw: p}}} från vår egen modell.
    Kolumnen godkand följer reglerna i avsnitt 11.
    """
    rows = farska(klassa_marknader(rows))
    oavgjort = {e: (v.get("reg_1x2") or {}).get("Draw") for e, v in (model or {}).items()}
    fair = rattvisa(rows, oavgjort=oavgjort)
    b = rows[rows["bookmaker"].isin(bettable)]
    if fair.empty or b.empty:
        return pd.DataFrame()
    b = b.assign(point=b["point"].astype(float))
    fair = fair.assign(point=fair["point"].astype(float))
    best = b.sort_values("price", ascending=False).drop_duplicates(["event_id", "market", "point", "outcome"])
    m = best.merge(fair, on=["event_id", "market", "point", "outcome"], how="inner")
    if m.empty:
        return m
    m["harledd"] = m["harledd"].fillna(False).astype(bool)
    m["se"] = np.where(m["harledd"], SE_HARLEDD, SE_FAIR)
    m["ev"] = m["price"] * m["p_fair"] - 1
    m["p_varde"] = [p_value_positive_ev(p, se, o) for p, se, o in zip(m["p_fair"], m["se"], m["price"])]
    m["bh_ok"] = benjamini_hochberg(m["p_varde"].to_numpy(), q=FDR_Q)
    pm = []
    for r in m.itertuples():
        mm = (model or {}).get(r.event_id, {}).get(FAMILJ.get(r.market, ""), {})
        pm.append(mm.get(r.outcome, np.nan) if r.market not in UTAN_MODELLKONTROLL else np.nan)
    m["p_modell"] = pm
    # modellkontroll=False: sporten har ingen egen modell (fotboll, plan avsnitt 20)
    model_ok = np.where(m["market"].isin(UTAN_MODELLKONTROLL) | (not modellkontroll), True,
                        m["p_modell"] >= m["p_fair"] - MODELL_TOL)
    m["modell_ok"] = model_ok
    m["ref_ok"] = m["spridning"].fillna(0) <= MAX_SPRIDNING
    # två nivåer (avsnitt 25): möjligt fynd = alla krav utom BH; fynd (godkänt) = även BH
    m["mojlig"] = (m["ev"] >= MIN_EV) & m["modell_ok"] & m["ref_ok"]
    m["godkand"] = m["mojlig"] & m["bh_ok"]
    # stoppade av modellen (avsnitt 29): allt klarat utom modellkontrollen; sparas och mäts för sig
    m["stoppad"] = (m["ev"] >= MIN_EV) & m["ref_ok"] & m["bh_ok"] & ~m["modell_ok"] & m["p_modell"].notna()
    skal = []
    for r in m.itertuples():
        s_ = []
        if r.ev < MIN_EV:
            s_.append(f"EV under {MIN_EV:.0%}")
        elif not r.bh_ok:
            s_.append("klarar inte korrigeringen för multipla tester")
        if not r.ref_ok:
            s_.append(f"referenserna är oense ({r.spridning * 100:.1f} pe)")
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
                pinnacle_odds=float(r.pinnacle_odds), ev=float(r.ev), harledd=bool(r.harledd), se=float(r.se),
                p_modell=None if pd.isna(r.p_modell) else float(r.p_modell))


def _spel(ben: list[dict], typ: str) -> dict:
    odds = float(np.prod([b["odds"] for b in ben]))
    p = float(np.prod([b["p_fair"] for b in ben]))
    se = p * float(np.sqrt(sum((b.get("se", SE_FAIR) / b["p_fair"]) ** 2 for b in ben)))
    return dict(typ=typ, ben=ben, odds=odds, p=p, ev=p * odds - 1, ev_lag=max(0.0, p - Z80 * se) * odds - 1)


def pick(comparisons: pd.DataFrame, max_spel: int = MAX_SPEL, upptagna=()) -> list[dict]:
    """Högst 3 spel av godkända ben (avsnitt 25): singel 1,20–2,00 eller dubbel 2,00–2,75.

    Varje ben ska dessutom ha minst MIN_CHANS sannolikhet att gå in (avsnitt 38 E): värde och hög chans.
    """
    if comparisons is None or comparisons.empty:
        return []
    comparisons = comparisons[comparisons["p_fair"] >= MIN_CHANS]
    legs = [_ben(r) for r in comparisons[comparisons["godkand"]].itertuples()]
    cands = []
    # avsnitt 37: ett fynd plus en klar favorit nära rättvist pris i en annan match. Fyllnadsbenet tillför inget
    # värde; dubbelns sammanlagda värde måste ändå vara minst +3 %.
    if legs and {"modell_ok", "ref_ok"} <= set(comparisons.columns):
        c = comparisons
        fyll = c[(~c["godkand"].astype(bool)) & c["price"].between(*FYLLNAD_ODDS) & (c["ev"] >= FYLLNAD_MIN_EV)
                 & c["modell_ok"].astype(bool) & c["ref_ok"].astype(bool)]
        for f in fyll.itertuples():
            fb = dict(_ben(f), fyllnad=True)
            for b in legs:
                if b["event_id"] == fb["event_id"]:
                    continue
                s = _spel([b, fb], "dubbel")
                if INTERVALL_DUBBEL[0] <= s["odds"] <= INTERVALL_DUBBEL[1] and s["ev"] >= MIN_EV:
                    cands.append(dict(s, fyllnad=True))
    for k in (1, 2):
        for combo in itertools.combinations(legs, k):
            if len({b["event_id"] for b in combo}) < k:
                continue
            odds = float(np.prod([b["odds"] for b in combo]))
            lo, hi = INTERVALL_SINGEL if k == 1 else INTERVALL_DUBBEL
            if lo <= odds <= hi:
                cands.append(_spel(list(combo), "singel" if k == 1 else "dubbel"))
    cands.sort(key=lambda s: (-round(s["ev_lag"], 6), len(s["ben"])))   # vid lika: singeln (lägre varians)
    chosen, used = [], set(upptagna)   # en match används i högst ett spel per dag (inte heller motsatta utfall)
    for s in cands:
        if len(chosen) >= max_spel:
            break
        ids = {b["event_id"] for b in s["ben"]}
        if ids & used:
            continue
        chosen.append(s)
        used |= ids
    return chosen


def beskrivning(s: dict) -> str:
    return " + ".join(f"{b['match']}: {b['val']} ({b['odds']:.2f}, {b['bolag']})" for b in s["ben"])
