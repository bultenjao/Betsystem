"""Fynd vid hämtningarna (plan avsnitt 23): vad som klarar kraven just nu, om fynden höll, och pushnotiser.

Allt bygger på tabellen skanningar, där varje hämtning sparar alla jämförelser.
"""
from __future__ import annotations

import os
import re
import urllib.error
import urllib.request

import pandas as pd

NYCKEL = ["event_id", "market", "outcome"]


def just_nu(sk: pd.DataFrame, nu=None) -> pd.DataFrame:
    """Utfall som klarade kraven vid den senaste hämtningen och vars match inte har startat."""
    if sk is None or sk.empty:
        return pd.DataFrame()
    nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    senast = sk[sk["hamtad"] == sk["hamtad"].max()]
    start = pd.to_datetime(senast["start"], utc=True, errors="coerce")
    return senast[(senast["godkand"] == 1) & (start > nu)].sort_values("ev", ascending=False)


def clv_fynd(sk: pd.DataFrame) -> pd.DataFrame:
    """CLV per fynd: oddset första gången utfallet klarade kraven mot det rättvisa priset vid sista hämtningen före start.

    Bara fynd med minst en senare hämtning före matchstart räknas.
    """
    kol = ["event_id", "market", "outcome", "match", "val", "bolag", "hittad", "odds", "p_slut", "clv"]
    if sk is None or sk.empty:
        return pd.DataFrame(columns=kol)
    d = sk.assign(t=pd.to_datetime(sk["hamtad"], utc=True, errors="coerce"),
                  s=pd.to_datetime(sk["start"], utc=True, errors="coerce")).dropna(subset=["t", "s"])
    d = d[d["t"] < d["s"]].sort_values("t")
    ut = []
    for _, g in d.groupby(NYCKEL, sort=False):
        godk = g[g["godkand"] == 1]
        if godk.empty:
            continue
        forsta, sista = godk.iloc[0], g.iloc[-1]
        if sista["t"] <= forsta["t"]:
            continue
        ut.append(dict(event_id=forsta["event_id"], market=forsta["market"], outcome=forsta["outcome"],
                       match=forsta["match"], val=forsta["val"], bolag=forsta["bolag"], hittad=forsta["hamtad"],
                       odds=float(forsta["odds"]), p_slut=float(sista["p_fair"]),
                       clv=float(forsta["odds"]) * float(sista["p_fair"]) - 1))
    return pd.DataFrame(ut, columns=kol)


def _giltigt_amne(amne: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{6,64}", amne or ""))


def skicka(amne: str, titel: str, text: str, oppna=urllib.request.urlopen) -> bool:
    """Pushnotis via ntfy.sh till ämnet (hemligheten NTFY_TOPIC). Innehåller aldrig personuppgifter."""
    if not _giltigt_amne(amne):
        return False
    req = urllib.request.Request(f"https://ntfy.sh/{amne}", data=text.encode("utf-8"), method="POST",
                                 headers={"Title": titel.encode("ascii", "ignore").decode() or "Betsystem", "Tags": "hockey"})
    try:
        with oppna(req, timeout=15):
            return True
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def avisera_nya(con, comp: pd.DataFrame, sport: str, oppna=urllib.request.urlopen) -> int:
    """Skickar en notis för utfall som klarar kraven och inte har aviserats förut. Returnerar antal nya fynd.

    Fynden bokförs även utan NTFY_TOPIC, så att en senare inkopplad notis inte skickar gamla fynd.
    """
    con.execute("CREATE TABLE IF NOT EXISTS aviserat (nyckel TEXT PRIMARY KEY, tid TEXT)")
    if comp is None or comp.empty or "godkand" not in comp.columns:
        return 0
    nya = []
    for r in comp[comp["godkand"].astype(bool)].itertuples():
        nyckel = f"{r.event_id}|{r.market}|{r.outcome}"
        if con.execute("SELECT 1 FROM aviserat WHERE nyckel = ?", (nyckel,)).fetchone() is None:
            nya.append((nyckel, r))
    if not nya:
        return 0
    rader = [f"{r.match}: {r.val} {r.price:.2f} ({r.bookmaker}) {r.ev:+.1%}" for _, r in nya[:6]]
    skicka(os.environ.get("NTFY_TOPIC", "").strip(), f"Betsystem: {len(nya)} fynd ({sport})", "\n".join(rader), oppna)
    con.executemany("INSERT OR IGNORE INTO aviserat VALUES (?, datetime('now'))", [(k,) for k, _ in nya])
    con.commit()
    return len(nya)
