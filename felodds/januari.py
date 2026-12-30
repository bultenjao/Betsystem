"""Januarimodellen (plan avsnitt 66–68): hårdare krav på vad som får bli tips från 2026-12-30 kl. 08:00 svensk tid.

Skottmodellerna får samtidigt modellversion 5 (kalibrering.py, plan avsnitt 70); övriga sannolikheter är oförändrade. Kraven bygger på den sammanvägda chansen: hälften modellen, hälften Unibets
pris utan marginal (på logitskalan). Därefter är modellen låst till 300 avgjorda visade tips; bara fel rättas.
Kraven gör urvalet försiktigare. De visar inte att modellen slår spelbolaget.
"""
from __future__ import annotations

import math
import os
from datetime import datetime, timedelta, timezone

import pandas as pd

START = os.environ.get("FELODDS_JANUARI_START") or "2026-12-30T07:00:00+00:00"      # variabeln används bara av testerna
PA = pd.Timestamp.now(tz="UTC") >= pd.Timestamp(START)
MIN_VARDE = 0.02            # lägsta värde på den sammanvägda chansen (variant 158)
MIN_KOMBOBEN = 0.60         # lägsta sammanvägda chans för kombons ben (användarens önskemål)
MAX_SAMMA_TYP = 1           # singlar per sport och speldag på samma typ av spel (plan avsnitt 69, skärpt i avsnitt 70)
MAX_KOMBOS = 1              # per sport och speldag
MAX_SINGLAR = 2             # per sport och speldag, över alla hämtningar (plan avsnitt 70)
SKOTTLYFT = 0.85            # skott per match som hockeymodellen ligger för lågt 2026/27 (plan avsnitt 70 och 71)
KORTLYFT = 0.075            # kort per lag som fotbollsmodellen ligger för lågt 2026/27 (variant 173, plan avsnitt 72)
LASMAL = 300                # avgjorda spel innan låset öppnas (användarens beslut, plan avsnitt 71)
ENSIDIG = 0.95              # bara ena sidan hos Unibet: antagen marginal 5 %
SENARE = timedelta(minutes=30)       # så lång tid efter registreringen räknas en analys som en senare hämtning
_PAR = ({"OT_OVER", "OT_UNDER"}, {"OT_YES", "OT_NO"})


def vag(p: float, u: float) -> float:
    """Sammanvägd chans: medelvärdet av modellens och Unibets logit."""
    lo = lambda x: math.log(min(max(x, .001), .999) / (1 - min(max(x, .001), .999)))      # noqa: E731
    return 1 / (1 + math.exp(-(lo(p) + lo(u)) / 2))


def satt_pris(bets: list) -> list:
    """Lägger Unibets chans utan marginal (p_unibet) och den sammanvägda (p_vagd) i meta för över/under och ja/nej."""
    grupper: dict = {}
    for b in bets:
        m = b.meta
        if any(m.get("utfallstyp") in par for par in _PAR):
            linje = m.get("marknadslinje", m.get("linje"))
            grupper.setdefault((str(m.get("event_id")), str(m.get("offer_id")), m.get("deltagare") or "", str(linje)), {})[m["utfallstyp"]] = b
    for g in grupper.values():
        summa = sum(1 / b.odds for b in g.values()) if set(g) in _PAR else None
        for b in g.values():
            u = (1 / b.odds) / summa if summa else ENSIDIG / b.odds
            b.meta["p_unibet"], b.meta["p_vagd"] = round(u, 4), round(vag(b.p, u), 4)
    return bets


NIVAFEL = ("shots_team", "shots_total", "fb_kort_lag", "fb_kort_total")      # marknader där modellen väntar sig för få i år


def ar_nivafel(m: dict) -> bool:
    """Under i en marknad där modellen ligger för lågt i år: hockeyns lag- och matchskott, fotbollens kort."""
    return m.get("familj") in NIVAFEL and m.get("utfallstyp") == "OT_UNDER"


def forsiktig(b) -> tuple[float, float | None]:
    """(chans, sammanvägd chans) som kraven räknas på. Hockeyns skott under räknas med modellen höjd SKOTTLYFT skott per
    match (p_hojd sätts i live.py) och fotbollens kort under med KORTLYFT kort per lag (fotbollsfiler.py), eftersom modellen
    ligger för lågt i år. En försiktighetsregel (användaren 2026-12-30; korten variant 173)."""
    m = b.meta
    u, v = m.get("p_unibet"), m.get("p_vagd")
    if not PA or not ar_nivafel(m):
        return float(b.p), v
    p = float(m.get("p_hojd") or 0.0)            # saknas räkningen blir spelet inte tips
    return p, vag(p, u) if u is not None and p else None


def tal_nivafelet(b) -> bool:
    """Hockeyns skott under och fotbollens kort under måste klara alla krav även när modellen höjs."""
    from .dagens import MIN_CHANS
    from .flagging import FELODDS_EV, Z80
    if not ar_nivafel(b.meta):
        return True
    p, _ = forsiktig(b)
    return p >= MIN_CHANS and p * b.odds - 1 >= FELODDS_EV and (p - Z80 * b.se) * b.odds - 1 > 0


def far_bli_tips(b) -> bool:
    """Kraven från januari (varianterna 151 och 158, avsnitt 71). Saknas Unibets pris blir spelet inte tips."""
    m = b.meta
    if m.get("familj") == "player_shots" and m.get("utfallstyp") == "OT_UNDER":
        return False
    if not tal_nivafelet(b):
        return False
    v = forsiktig(b)[1]
    return v is not None and v * b.odds - 1 >= MIN_VARDE


def far_bli_komboben(b) -> bool:
    return (forsiktig(b)[1] or 0) >= MIN_KOMBOBEN


def vagt_varde(b) -> float:
    """Värdet på den sammanvägda chansen: rangordningen från januari (variant 161). Utan Unibets pris hamnar spelet sist."""
    v = b.meta.get("p_vagd")
    return float("-inf") if v is None else v * float(b.odds) - 1


def lagsta_odds(p: float, v: float | None, ev: float = 0.05) -> float:
    """Lägsta odds där spelet fortfarande klarar värdekraven."""
    return max((1 + ev) / p, (1 + MIN_VARDE) / v if PA and v else 0.0)


def _utc(x) -> datetime | None:
    try:
        t = pd.Timestamp(x)
    except (TypeError, ValueError):
        return None
    if t is pd.NaT or t != t:
        return None
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def speldag(start) -> str | None:
    """Kvällen matchen hör till (byter kl. 10 UTC), så att nattens NHL-matcher räknas till kvällen före."""
    t = _utc(start)
    return None if t is None else (t - pd.Timedelta(hours=10)).strftime("%Y-%m-%d")


def _dag(ben) -> str | None:
    return min((d for d in (speldag(b.get("start")) for b in ben) if d), default=None)


def nya_kombos(kombos: list, bok: list[dict], ben_av) -> list:
    """Högst en kombo per sport och speldag, även över flera hämtningar. ben_av(c) ger benen som dictar (match, val, start)."""
    if not PA:
        return kombos
    nyckel = lambda ben: {(b.get("match"), b.get("val")) for b in ben}      # noqa: E731
    finns: dict = {}
    for x in bok:
        t = _utc(x.get("registrerad") or x.get("tid"))
        if x.get("niva") == "kombo" and t is not None and t >= pd.Timestamp(START):
            finns.setdefault(_dag(x.get("ben") or []), nyckel(x.get("ben") or []))
    ut = []
    for c in kombos:
        ben = ben_av(c)
        if finns.setdefault(_dag(ben), nyckel(ben)) == nyckel(ben):
            ut.append(c)
    return ut


def i_boken(kombos: list, bok: list[dict]) -> list:
    """Kombos (Combo) som är registrerade i hockeyns bok sedan starten."""
    finns = {frozenset((b.get("match"), b.get("val")) for b in x.get("ben") or []) for x in bok
             if x.get("niva") == "kombo" and (_utc(x.get("registrerad") or x.get("tid")) or pd.Timestamp(0, tz="UTC")) >= pd.Timestamp(START)}
    return [c for c in kombos if frozenset((b.match, b.val) for b in c.ben) in finns]


_SKOTT = {"shots_team": "skott", "shots_total": "skott", "fb_skott": "skott", "fb_sot": "skott", "fb_raddn": "skott"}


def speltyp(familj, utfallstyp) -> tuple[str, str]:
    """(statistik, håll): lagets och matchens linjer räknas ihop, liksom fotbollens skott, skott på mål och räddningar."""
    f = str(familj or "")
    if f.startswith("fb_"):
        f = f.rsplit("_", 1)[0]
    return _SKOTT.get(f, f), "under" if utfallstyp in ("OT_UNDER", "OT_NO") else "over"


def sprid(kand: list, bok: list[dict]) -> list:
    """Kandidaterna (bäst först) som får plats bredvid dagens tips i boken: högst MAX_SINGLAR per speldag, högst ett per match
    och högst MAX_SAMMA_TYP av samma typ. Ett tips som visats tidigare under dagen håller sin plats, även när matchen startat
    eller ett bättre spel hittas senare (plan avsnitt 70)."""
    if not PA:
        return kand
    finns: dict = {}
    dag: dict = {}             # speldag -> {match: val} för dagens visade tips
    for x in bok:
        t = _utc(x.get("registrerad") or x.get("tid"))
        if x.get("tips") and x.get("niva") != "kombo" and t is not None and t >= pd.Timestamp(START):
            finns.setdefault((speldag(x.get("start")), speltyp(x.get("familj"), x.get("utfallstyp"))), set()).add((x.get("match"), x.get("val")))
            dag.setdefault(speldag(x.get("start")), {}).setdefault(x.get("match"), x.get("val"))
    ut = []
    for b in kand:
        idag = dag.setdefault(speldag(b.meta.get("start")), {})
        if b.match in idag:
            if idag[b.match] == b.val:       # samma spel som redan visas
                ut.append(b)
            continue
        if len(idag) >= MAX_SINGLAR:
            continue
        g = finns.setdefault((speldag(b.meta.get("start")), speltyp(b.meta.get("familj"), b.meta.get("utfallstyp"))), set())
        if (b.match, b.val) not in g and len(g) >= MAX_SAMMA_TYP:
            continue
        g.add((b.match, b.val))
        idag[b.match] = b.val
        ut.append(b)
    return ut


def folj_pris(spel: list[dict], bets: list, nu=None) -> bool:
    """Unibets senaste chans utan marginal på samma linje, för öppna singlar i boken före start (mätningen i avsnitt 68)."""
    nu = _utc(nu) if nu is not None else pd.Timestamp(datetime.now(timezone.utc))
    per = {(b.match, b.marknad, b.val): b for b in bets if b.meta.get("p_unibet") is not None}
    andrat = False
    for x in spel:
        if x.get("niva") == "kombo" or x.get("p_unibet") is None or x.get("status") not in (None, "oppen") or x.get("utfall") is not None:
            continue
        b = per.get((x.get("match"), x.get("marknad"), x.get("val")))
        reg, start = _utc(x.get("tips_sedan") or x.get("registrerad") or x.get("tid")), _utc(x.get("start"))
        if b is None or reg is None or start is None or nu >= start or nu - reg < SENARE:
            continue
        x["p_unibet_sist"], x["odds_sist"], x["sist_tid"] = b.meta["p_unibet"], float(b.odds), nu.isoformat(timespec="minutes")
        andrat = True
    return andrat
