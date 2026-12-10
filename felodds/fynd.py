"""Fynd vid hämtningarna (plan avsnitt 23): vad som klarar kraven just nu, om fynden höll, och pushnotiser.

Allt bygger på tabellen skanningar, där varje hämtning sparar alla jämförelser.
"""
from __future__ import annotations

import os
import re
import urllib.error
import http.client
import urllib.request

import pandas as pd
from zoneinfo import ZoneInfo

NYCKEL = ["event_id", "market", "outcome"]
# Användarens upplägg (plan avsnitt 29)
MIN_EV = 0.03
ODDS_SINGEL = (1.20, 2.00)
HOGSTA_BEN = 2.75 / 1.20          # högsta odds för ett ben som ryms i en dubbel på 2,75
STOCKHOLM = ZoneInfo("Europe/Stockholm")


def inom_odds(odds: float) -> str | None:
    """"singel", "dubbel" (kan bara ingå i en dubbel) eller None om oddset ligger utanför användarens intervall."""
    if ODDS_SINGEL[0] <= odds <= ODDS_SINGEL[1]:
        return "singel"
    return "dubbel" if ODDS_SINGEL[1] < odds <= HOGSTA_BEN else None


def lagsta_odds(p_fair: float) -> float:
    """Det lägsta odds där utfallet fortfarande har minst +3 % mot det rättvisa priset."""
    return (1 + MIN_EV) / p_fair


def pappersinsats(godkand: bool, ev: float) -> int:
    """100 kr rakt av (användarens beslut, avsnitt 30). Trappan i avsnitt 29 används inte."""
    return 100


def notistid(nu=None) -> bool:
    """Användarens tider (svensk tid): söndag–torsdag 10:00–22:30, fredag–lördag 10:00–24:00."""
    t = (pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC"))
    t = (t.tz_localize("UTC") if t.tzinfo is None else t).tz_convert(STOCKHOLM)
    minuter = t.hour * 60 + t.minute
    slut = 24 * 60 if t.weekday() in (4, 5) else 22 * 60 + 30
    return 10 * 60 <= minuter < slut


def just_nu(sk: pd.DataFrame, nu=None, alla_odds: bool = False) -> pd.DataFrame:
    """Utfall som klarade kraven vid den senaste hämtningen och vars match inte har startat."""
    if sk is None or sk.empty:
        return pd.DataFrame()
    nu = pd.Timestamp(nu) if nu is not None else pd.Timestamp.now(tz="UTC")
    senast = sk[sk["hamtad"] == sk["hamtad"].max()]
    start = pd.to_datetime(senast["start"], utc=True, errors="coerce")
    niva = (senast["godkand"] == 1) | (_mojlig(senast) == 1)       # fynd och möjliga fynd (avsnitt 25)
    ut = senast[niva & (start > nu)].sort_values(["godkand", "ev"], ascending=False)
    if alla_odds or ut.empty:
        return ut
    return ut[pd.Series([inom_odds(float(o)) is not None for o in ut["odds"]], index=ut.index)]   # bara användarens odds


def _mojlig(sk: pd.DataFrame) -> pd.Series:
    """Nivån möjliga fynd; i äldre data utan kolumnen är den lika med godkänd."""
    return sk["mojlig"].fillna(sk["godkand"]) if "mojlig" in sk.columns else sk["godkand"]


def _niva(sk: pd.DataFrame, kolumn: str) -> pd.Series:
    if kolumn == "mojlig":
        return _mojlig(sk)
    if kolumn == "stoppad":   # stoppade av modellen (avsnitt 29); äldre data saknar markeringen
        return sk["stoppad"].fillna(0) if "stoppad" in sk.columns else pd.Series(0, index=sk.index)
    return sk["godkand"]


def clv_fynd(sk: pd.DataFrame, kolumn: str = "godkand") -> pd.DataFrame:
    """CLV per fynd: oddset första gången utfallet klarade nivån mot det rättvisa priset vid sista hämtningen före start.

    kolumn: "godkand" (fynd) eller "mojlig" (möjliga fynd). Bara fynd med minst en senare hämtning före start räknas.
    """
    kol = ["event_id", "market", "outcome", "match", "val", "bolag", "hittad", "odds", "p_slut", "clv"]
    if sk is None or sk.empty:
        return pd.DataFrame(columns=kol)
    d = sk.assign(t=pd.to_datetime(sk["hamtad"], utc=True, errors="coerce"),
                  s=pd.to_datetime(sk["start"], utc=True, errors="coerce"),
                  niva=_niva(sk, kolumn)).dropna(subset=["t", "s"])
    d = d[d["t"] < d["s"]].sort_values("t")
    ut = []
    for _, g in d.groupby(NYCKEL, sort=False):
        godk = g[g["niva"] == 1]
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
    # ämnen på ntfy.sh är öppna: den som gissar ämnet kan läsa notiserna, så det ska vara långt och slumpat
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{20,64}", amne or ""))


def skicka(amne: str, titel: str, text: str, oppna=urllib.request.urlopen, taggar: str = "hockey") -> bool:
    """Pushnotis via ntfy.sh till ämnet (hemligheten NTFY_TOPIC). Innehåller aldrig personuppgifter."""
    if not _giltigt_amne(amne):
        return False
    import base64          # rubriker måste vara ASCII: å, ä och ö skickas som RFC 2047, som ntfy förstår
    t = titel or "Betsystem"
    rubriker = {"Title": t if t.isascii() else "=?UTF-8?B?" + base64.b64encode(t.encode("utf-8")).decode("ascii") + "?=",
                "Tags": taggar if re.fullmatch(r"[a-z0-9_,]{1,80}", taggar or "") else "hockey"}
    sida = os.environ.get("DASHBOARD_URL", "").strip()          # tryck på notisen öppnar sidan (valfritt)
    if re.fullmatch(r"https://[A-Za-z0-9.-]+(/[A-Za-z0-9._~/#-]*)?", sida):
        rubriker["Click"] = sida
    token = os.environ.get("NTFY_TOKEN", "").strip()          # konto hos ntfy.sh: gränsen räknas då på kontot, inte på
    if re.fullmatch(r"tk_[A-Za-z0-9]{20,64}", token):          # GitHubs delade IP-adresser (som ofta har nått dagens tak)
        rubriker["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"https://ntfy.sh/{amne}", data=text.encode("utf-8"), method="POST", headers=rubriker)
    global SENASTE_FEL
    SENASTE_FEL = ""
    try:
        with oppna(req, timeout=15):
            return True
    except urllib.error.HTTPError as e:
        SENASTE_FEL = f"HTTP {e.code}" + (" (dagens tak hos ntfy.sh är nått)" if e.code == 429 else "")
        return False
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as e:
        SENASTE_FEL = type(e).__name__
        return False


SENASTE_FEL = ""        # orsaken när senaste notisen inte gick fram (aldrig ämnet eller nyckeln)


def notisrad(r) -> str:
    """En rad per fynd: nivå, spel, bolag, värde, lägsta odds, modellen och förslag på pappersinsats (avsnitt 29)."""
    from .dashboard import _bolag
    strikt, odds, p = bool(r.godkand), float(r.price), float(getattr(r, "p_fair", float("nan")))
    from .dagens import MIN_CHANS, STARKT_EV
    delar = [f"{'FYND' if strikt else 'Möjligt'}: {r.match}: {r.val} {odds:.2f} hos {_bolag(r.bookmaker)} ({float(r.ev):+.0%})"]
    if p == p and p >= MIN_CHANS and inom_odds(odds) == "singel":
        delar.append(f"speltips, chans {p:.0%}")       # värde och hög chans (plan avsnitt 38 E)
    if float(r.ev) >= STARKT_EV:
        delar.append("starkt")
    if inom_odds(odds) == "dubbel":
        delar.append("bara i dubbel")
    if p == p and p > 0:
        delar.append(f"rättvist {1 / p:.2f}, värde ned till {lagsta_odds(p):.2f}")
    pm = getattr(r, "p_modell", None)
    if pm is not None and pm == pm:
        delar.append(f"modellen {float(pm):.0%}")
    delar.append(f"pappersinsats {pappersinsats(strikt, float(r.ev))} kr")
    return ". ".join(delar)


def avisera_nya(con, comp: pd.DataFrame, sport: str, oppna=urllib.request.urlopen, nu=None) -> int:
    """Skickar en notis för utfall som klarar kraven och inte har aviserats förut. Returnerar antal nya fynd.

    Bara utfall inom användarens odds och bara under användarens tider (avsnitt 29). Utanför tiderna bokförs
    ingenting, så att fyndet aviseras vid nästa hämtning inom tiderna om det fortfarande klarar kraven.
    Fynden bokförs även utan NTFY_TOPIC, så att en senare inkopplad notis inte skickar gamla fynd.
    """
    con.execute("CREATE TABLE IF NOT EXISTS aviserat (nyckel TEXT PRIMARY KEY, tid TEXT)")
    if comp is None or comp.empty or "godkand" not in comp.columns or not notistid(nu):
        return 0
    nya = []
    urval = comp["godkand"].astype(bool) | (comp["mojlig"].astype(bool) if "mojlig" in comp.columns else False)
    urval &= pd.Series([inom_odds(float(o)) is not None for o in comp["price"]], index=comp.index)
    for r in comp[urval].itertuples():
        # ett möjligt fynd som senare blir ett strikt fynd aviseras en gång till
        nyckel = f"{r.event_id}|{r.market}|{r.outcome}|{'fynd' if r.godkand else 'mojligt'}"
        if con.execute("SELECT 1 FROM aviserat WHERE nyckel = ?", (nyckel,)).fetchone() is None:
            nya.append((nyckel, r))
    if not nya:
        return 0
    amne = os.environ.get("NTFY_TOPIC", "").strip()
    if _giltigt_amne(amne):      # bokför bara det som faktiskt skickades, så att resten kommer vid nästa hämtning
        bokfor = nya[:6]
        rader = [notisrad(r) for _, r in bokfor]
        if not skicka(amne, f"Betsystem: {len(nya)} fynd ({sport})", "\n".join(rader), oppna):
            return 0
    else:                        # ingen notis inkopplad: bokför allt, så att en senare inkoppling inte skickar gamla fynd
        bokfor = nya
    con.executemany("INSERT OR IGNORE INTO aviserat VALUES (?, datetime('now'))", [(k,) for k, _ in bokfor])
    con.commit()
    return len(bokfor)
